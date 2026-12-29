"""Always-on listening: the mic is cut into utterances by loudness, each one is
transcribed with faster-whisper on the GPU, and handed on with the text.
Deciding whether the companion was addressed happens in companion.py."""
import collections
import queue
import threading
import time

import numpy as np

RATE = 16000
FRAME = 480                 # 30 ms


class Guess:
    """What was said so far, recognised while waiting to see if they go on."""
    def __init__(self):
        self.text, self.order = "", False
        self.done = threading.Event()


class Ears:
    GUESS_AFTER = 0.27          # seconds of silence before recognising ahead

    def __init__(self, cfg, models_dir, log):
        self.cfg = cfg
        self.log = log
        self.models_dir = models_dir
        self.out = queue.Queue()
        self.muted_until = 0.0
        self.paused = threading.Event()   # set while the companion speaks
        self.level_db = -90.0
        self.talking = threading.Event()  # someone is talking, or it is still being understood
        self.model = None
        self.device = cfg.get("listen", "mic_device", fallback="").strip()
        self.sensitivity = cfg.getfloat("listen", "sensitivity_db", fallback=12.0)
        self.end_silence = cfg.getfloat("listen", "end_silence", fallback=0.8)
        self.hint = ""
        self.is_order = None              # text -> True when it is a complete plain order
        self.gpu = threading.Lock()
        self.on_speech = None             # called when someone starts talking

    def local_model(self, name):
        """Folder of the Whisper model in models/, downloading it the first time
        (in a fresh process: huggingface_hub fixes offline mode at import)."""
        import os
        import subprocess
        import sys
        folder = os.path.join(self.models_dir, "faster-whisper-" + name)
        if os.path.isfile(os.path.join(folder, "model.bin")):
            return folder
        self.log("downloading speech recognition model %s (first run only)..." % name)
        env = dict(os.environ, HF_HUB_OFFLINE="0")
        code = ("import sys; sys.path += sys.argv[3:]; from faster_whisper.utils import download_model; "
                "download_model(sys.argv[1], output_dir=sys.argv[2])")
        pylib = self.cfg.get("paths", "pylib", fallback="")
        subprocess.run([sys.executable, "-c", code, name, folder] + [pylib] * bool(pylib), env=env, check=True)
        return folder

    def load(self):
        from faster_whisper import WhisperModel
        name = self.cfg.get("listen", "whisper_model", fallback="large-v3-turbo")
        path = self.local_model(name)
        self.log("loading speech recognition (%s)..." % name)
        self.model = WhisperModel(path, device="cuda", compute_type="int8_float16")
        # warm up
        list(self.model.transcribe(np.zeros(RATE, dtype=np.float32), language="en")[0])

    def mute_for(self, seconds):
        self.muted_until = max(self.muted_until, time.time() + seconds)

    def start(self):
        threading.Thread(target=self._capture, daemon=True, name="mic").start()

    def transcribe(self, audio):
        with self.gpu:
            segs, _ = self.model.transcribe(
                audio, language="en", beam_size=1, vad_filter=True, condition_on_previous_text=False,
                initial_prompt=self.hint or None, no_speech_threshold=0.5)
            text = " ".join(s.text.strip() for s in segs
                            if s.no_speech_prob < 0.6 and s.avg_logprob > -1.2).strip()
        return text

    def _capture(self):
        import sounddevice as sd
        dev = None
        if self.device:
            dev = int(self.device) if self.device.isdigit() else self.device
        frames = queue.Queue()

        def cb(indata, n, t, status):
            frames.put(indata[:, 0].copy())

        try:
            stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32",
                                    blocksize=FRAME, device=dev, callback=cb)
        except Exception as e:
            self.log("MIC ERROR: %s (set mic_device in config.ini; run with --list-mics)" % e)
            return
        name = sd.query_devices(stream.device)["name"]
        self.log("listening on: %s" % name)
        floor, first = None, []                     # room noise, measured in the first second
        pre = collections.deque(maxlen=10)          # 300 ms before speech starts
        buf, levels, speaking, loud, quiet, voiced = [], [], False, 0, 0, 0
        guess = None
        with stream:
            while True:
                f = frames.get()
                db = 20 * np.log10(np.sqrt(np.mean(f * f)) + 1e-9)
                self.level_db = db
                if floor is None:
                    first.append(db)
                    if len(first) >= 33:
                        floor = max(-60.0, float(np.percentile(first, 30)))
                        self.log("room noise %.0f dB, you count as speaking above %.0f dB" % (floor, floor + self.sensitivity))
                    continue
                if self.paused.is_set() or time.time() < self.muted_until:
                    guess = None
                    buf, speaking, loud, quiet = [], False, 0, 0
                    pre.clear()
                    continue
                if not speaking:
                    # noise floor follows the room slowly (faster down than up)
                    floor = max(-60.0, floor + (db - floor) * (0.05 if db < floor else 0.005))
                    pre.append(f)
                    loud = loud + 1 if db > floor + self.sensitivity else 0
                    if loud >= 3:
                        speaking, quiet, voiced = True, 0, 0
                        buf, levels = list(pre), []
                else:
                    buf.append(f)
                    voiced += db > floor + self.sensitivity
                    if voiced == 8:                  # a quarter second: more than a click or a cough
                        self.talking.set()
                        if self.on_speech:
                            self.on_speech()
                    levels.append(db)
                    if len(levels) >= 200:           # 6 s without a pause: the room got louder
                        floor = max(floor, float(np.percentile(levels, 20)))
                        levels = []
                    quiet = quiet + 1 if db < floor + self.sensitivity * 0.6 else 0
                    dur = len(buf) * FRAME / RATE
                    if not quiet:
                        guess = None                 # they went on talking
                    elif guess is None and dur >= 0.5 and quiet * FRAME / RATE >= self.GUESS_AFTER:
                        guess = Guess()
                        threading.Thread(target=self._guess, args=(guess, np.concatenate(buf)), daemon=True).start()
                    order = guess is not None and guess.done.is_set() and guess.order
                    if order or quiet * FRAME / RATE >= self.end_silence or dur > 20:
                        speaking, loud = False, 0
                        if dur < 0.5:
                            self.talking.clear()
                        audio = np.concatenate(buf)
                        buf = []
                        pre.clear()
                        if dur >= 0.5:
                            threading.Thread(target=self._handle, args=(audio, guess), daemon=True).start()
                        guess = None

    def _guess(self, guess, audio):
        try:
            guess.text = self.transcribe(audio)
            guess.order = bool(guess.text and self.is_order and self.is_order(guess.text))
        except Exception as e:
            self.log("speech recognition error: %s" % e)
        guess.done.set()

    def _handle(self, audio, guess=None):
        try:
            self._understand(audio, guess)
        finally:
            self.talking.clear()

    def _understand(self, audio, guess=None):
        t0 = time.time()
        try:
            if guess:
                guess.done.wait(10)
            text = guess.text if guess else self.transcribe(audio)
        except Exception as e:
            self.log("speech recognition error: %s" % e)
            return
        if text and not is_noise(text):
            self.out.put((text, time.time() - t0))
        else:
            self.log("(heard a sound, but no words)")


# only what Whisper makes out of silence: everything really said gets an answer
NOISE = {"you", "thanks for watching", "thank you for watching", "the"}


def is_noise(text):
    t = text.lower().strip(" .!?,")
    return not t or t in NOISE or len(t) < 2
