"""The ship's voice: Qwen3-TTS cloning voices/<name>.wav. A sentence starts to
play while its end is still being made; lines the ship needs at once are ready."""
import hashlib
import os
import queue
import random
import threading
import time
import wave

import numpy as np

from persona import CLIPS, STYLE


class Voice:
    def __init__(self, cfg, folder, name, log):
        self.log, self.volume = log, cfg.getfloat("voice", "volume", fallback=0.8)
        self.wav = os.path.join(folder, name + ".wav")
        with open(os.path.join(folder, name + ".txt"), encoding="utf-8") as f:
            self.ref = f.read().strip()
        self.dir = os.path.join(folder, "clips", name)
        import sounddevice                              # noqa: F401  fail now, not at the first word
        import torch
        from faster_qwen3_tts import FasterQwen3TTS
        torch.set_num_threads(2)
        log("loading the voice...")
        self.model = FasterQwen3TTS.from_pretrained(cfg.get("paths", "tts_model"), device="cuda")
        self.rate = 0.6                                 # seconds of work per second of speech, measured
        self.stop = threading.Event()
        self.busy = threading.Event()                   # speaking, or about to
        self.pending, self.lock = 0, threading.Lock()
        self.texts, self.sounds, self.turn = queue.Queue(), queue.Queue(), {}
        self.silent, self.spoken = False, []            # tests
        self.on_start = None
        os.makedirs(self.dir, exist_ok=True)
        self.clips = {k: [(self._clip(t), t) for t in v] for k, v in CLIPS.items()}
        for _ in self.pieces("All systems ready."):     # warm-up
            pass
        threading.Thread(target=self._make, daemon=True).start()
        threading.Thread(target=self._play, daemon=True).start()

    def pieces(self, text):
        for a, sr, _ in self.model.generate_voice_clone_streaming(text=text, language="English", ref_audio=self.wav, ref_text=self.ref,
                                                                  chunk_size=6, instruct=STYLE):
            yield np.asarray(a, dtype=np.float32).reshape(-1), sr

    def _clip(self, text):
        path = os.path.join(self.dir, hashlib.md5((text + self.ref).encode()).hexdigest()[:12] + ".wav")
        if not os.path.isfile(path):
            got = list(self.pieces(text))
            x, sr = np.concatenate([a for a, _ in got]), got[0][1]
            loud = np.flatnonzero(np.abs(x) > 0.02)
            if len(loud):
                x = x[max(0, loud[0] - 600):loud[-1] + 2400]
            with wave.open(path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sr)
                w.writeframes((np.clip(x * 0.8 / max(0.05, float(np.abs(x).max())), -1, 1) * 32767).astype("<i2").tobytes())
        with wave.open(path, "rb") as w:
            return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32767, w.getframerate()

    def _add(self, n):
        with self.lock:
            self.pending += n
            (self.busy.set if self.pending > 0 else self.busy.clear)()

    def say(self, text):
        self._add(1)
        self.texts.put(text)

    def clip(self, kind):
        """A ready line, at once. Returns its words."""
        self.turn[kind] = self.turn.get(kind, random.randrange(9)) + 1
        (x, sr), text = self.clips[kind][self.turn[kind] % len(self.clips[kind])]
        q = queue.Queue()
        q.put(x)
        q.put(None)
        self._add(1)
        self.sounds.put((q, sr, text))
        return text

    def hush(self):
        """Stop talking and forget what was still to be said."""
        self.stop.set()
        for q in (self.texts, self.sounds):
            while True:
                try:
                    q.get_nowait()
                    self._add(-1)
                except queue.Empty:
                    break

    def _make(self):
        while True:
            text = self.texts.get()
            q, t0, held, secs, first, gain = queue.Queue(), time.time(), [], 0.0, None, None
            want, sr = max(0.8, len(text) / 14.0), 24000      # seconds of speech, roughly
            try:
                self.sounds.put((q, 24000, text))
                for a, sr in self.pieces(text):
                    if self.stop.is_set():
                        break
                    if first is None:
                        first = time.time()
                        loud = np.flatnonzero(np.abs(a) > 0.02)
                        a = a[max(0, loud[0] - 700):] if len(loud) else a
                        lead = len(a) / sr
                    secs += len(a) / sr
                    held.append(a)
                    if gain is None and secs >= max(0.0, want - secs) * self.rate * 1.15:
                        gain = 0.8 / max(0.25, max(float(np.abs(x).max()) for x in held))
                        self.log("(voice after %.1fs)" % (time.time() - t0))
                    if gain is not None:
                        q.put(np.concatenate(held) * gain)
                        held = []
                if held:
                    q.put(np.concatenate(held) * (gain or 1.0))
                if first and secs - lead > 0.5:
                    self.rate = 0.5 * self.rate + 0.5 * (time.time() - first) / (secs - lead)
            except Exception as e:
                self.log("voice error: %r" % e)
            q.put(None)

    def _play(self):
        import sounddevice as sd
        while True:
            q, sr, text = self.sounds.get()
            out = None
            try:
                while True:
                    a = q.get()
                    if a is None:
                        break
                    if self.stop.is_set():
                        continue
                    if out is None:
                        self.spoken.append((time.time(), text))
                        if self.on_start:
                            self.on_start()
                        out = True if self.silent else sd.OutputStream(samplerate=sr, channels=1, dtype="float32")
                        if out is not True:
                            out.start()
                    a = np.clip(a * self.volume, -0.98, 0.98)
                    for i in range(0, len(a), sr // 20):
                        if self.stop.is_set():
                            break
                        if out is True:
                            time.sleep(len(a[i:i + sr // 20]) / sr)
                        else:
                            out.write(np.ascontiguousarray(a[i:i + sr // 20]).reshape(-1, 1))
                if out not in (None, True):
                    (out.abort if self.stop.is_set() else out.stop)()
            except Exception as e:
                self.log("playback error: %s" % e)
            finally:
                if out not in (None, True):
                    out.close()
                self._add(-1)
