"""The whole talk chain without speakers: a second voice plays the captain, Whisper hears it,
the ship understands and answers aloud (silent). Speed of each step. SpaceEngine must run."""
import configparser, os, sys, time, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app")); sys.stdout.reconfigure(encoding="utf-8")
import settings; cfg = settings.load()
os.environ["HF_HUB_OFFLINE"] = "1"
import numpy as np
import shipsmind as M, orders
from atlas import Atlas
from brain import Brain
from ears import Ears
from library import Library
from logbook import Logbook
from voice import Voice
T0 = time.time(); M.log = lambda m: print("    %5.1f %s" % (time.time() - T0, m), flush=True)
cfg.set("flight", "seconds", "4")
s, helm = M.connect(cfg, None); game = os.path.dirname(os.path.dirname(s.p.path))
helm.atlas = A = Atlas(game, os.path.join(ROOT, "data", "atlas.bin"), M.log)
B = Brain(cfg, "Iris", M.log, os.path.join(ROOT, "data", "llm-test.log")); B.prime("SENSORS: starting.")
V = Voice(cfg, os.path.join(ROOT, "voices"), "iris", M.log); V.silent = True
E = Ears(cfg, cfg.get("paths", "whisper"), M.log); E.load()
E.hint = "Iris, take me to Saturn, Titan, Enceladus, Europa, Io, TRAPPIST-1 e, Proxima b, Betelgeuse, Cygnus X-1, Sagittarius A*, the Crab Pulsar, Andromeda. Captain's log."
tmp = tempfile.mkdtemp(); ship = M.Ship(cfg, s, A, helm, B, V, Logbook(tmp), None, Library(game))
v = s.look(); ship.known = v and (v["here"]["name"], False)
iris = V.wav, V.ref
captain = os.path.join(ROOT, "voices", "atlas.wav"), open(os.path.join(ROOT, "voices", "atlas.txt"), encoding="utf-8").read()
said = [] if "--cut" in sys.argv else ["Take me to Enceladus.", "Where does all that water come from?", "Okay, fly to TRAPPIST one E please.", "Could anything live down there?", "Stop."]
clips = []
V.wav, V.ref = captain
for t in said:
    x = np.concatenate([a for a, sr in V.pieces(t)]); n = int(len(x) * 16000 / 24000)
    clips.append(np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32))
V.wav, V.ref = iris
n = len(V.spoken)
for t, x in zip(said, clips) if "--cut" not in sys.argv else []:
    t1 = time.time(); heard = E.transcribe(x); print("CAPTAIN said: %s | heard: %s (%.2fs)" % (t, heard, time.time() - t1))
    ship.hush(); time.sleep(0.6); t1 = time.time(); n = len(V.spoken)
    ship.answer(heard)
    while V.busy.is_set() or helm.until: ship.step() if not V.busy.is_set() else time.sleep(.02)
    for at, x in V.spoken[n:]: print("      %.1fs after the captain: %s" % (at - t1, x))
# being interrupted
ship.heard.put("Tell me a long story about this place."); 
import threading; th = threading.Thread(target=ship.step); th.start()
while not V.busy.is_set() or len(V.spoken) == n: time.sleep(.02)
time.sleep(1); t1 = time.time(); ship.hush(); 
while V.busy.is_set() and time.time() - t1 < 8: time.sleep(.01)
print("silent %.2fs after being interrupted" % (time.time() - t1))
