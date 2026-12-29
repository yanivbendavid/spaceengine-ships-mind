"""config.ini, then config.local.ini (this PC only) on top. Folders under [paths] count from the program folder."""
import configparser
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(path=None):
    cfg = configparser.ConfigParser()
    cfg.read([os.path.join(ROOT, "config.ini"), os.path.join(ROOT, "config.local.ini")] + ([path] if path else []), encoding="utf-8")
    if not cfg.has_section("paths"):
        cfg.add_section("paths")
    for key, usual in (("hf_home", "models\\hf"), ("whisper", "models"), ("pylib", "")):
        v = cfg.get("paths", key, fallback="").strip() or usual
        cfg.set("paths", key, (os.path.join(ROOT, v) if v else "").replace("%", "%%"))
    os.environ.setdefault("HF_HOME", cfg.get("paths", "hf_home"))
    if cfg.get("paths", "pylib") and cfg.get("paths", "pylib") not in sys.path:
        sys.path.append(cfg.get("paths", "pylib"))
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    return cfg
