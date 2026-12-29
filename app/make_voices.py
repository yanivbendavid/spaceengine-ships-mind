"""Design the ship's voices once with Qwen3-TTS VoiceDesign (1.7B) and save
voices/<key>.wav + .txt for the fast 0.6B model to clone.

  make_voices.py [key ...] [--force]
"""
import os
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main():
    sys.path.insert(0, HERE)
    import settings
    cfg = settings.load()
    os.environ["HF_HUB_OFFLINE"] = "1"
    sys.path.insert(0, HERE)
    import numpy as np
    from faster_qwen3_tts import FasterQwen3TTS
    from persona import VOICE_DESIGN

    force = "--force" in sys.argv
    keys = [a for a in sys.argv[1:] if not a.startswith("--")] or list(VOICE_DESIGN)
    out_dir = os.path.join(ROOT, "voices")
    os.makedirs(out_dir, exist_ok=True)
    todo = [k for k in keys if force or not os.path.isfile(os.path.join(out_dir, k + ".wav"))]
    if not todo:
        print("all voices exist (use --force to redo)")
        return
    model = FasterQwen3TTS.from_pretrained(
        cfg.get("paths", "design_model", fallback="Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"), device="cuda")
    for k in todo:
        desc, line = VOICE_DESIGN[k]
        print("designing", k, "...", flush=True)
        wavs, sr = model.generate_voice_design(text=line, instruct=desc, language="English")
        audio = np.asarray(wavs[0], dtype=np.float32).reshape(-1)
        audio = audio / max(1e-6, float(np.abs(audio).max())) * 0.9
        pcm = (audio * 32767).astype("<i2")
        with wave.open(os.path.join(out_dir, k + ".wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(pcm.tobytes())
        with open(os.path.join(out_dir, k + ".txt"), "w", encoding="utf-8") as f:
            f.write(line)
        print("  saved %s.wav (%.1fs)" % (k, len(audio) / sr), flush=True)


if __name__ == "__main__":
    main()
