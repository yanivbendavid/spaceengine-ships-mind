"""Talk to the ship in the real, running SpaceEngine. No sound; prints what it says and does.
  test_live.py "Take me to Titan" "Is there life here?" ...      ("~6" waits 6 seconds,
  "+turn" / "-turn" holds a turn key like a controller that keeps steering)"""
import configparser, os, sys, time, tempfile, threading
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app")); sys.stdout.reconfigure(encoding="utf-8")
import shipsmind as M
from atlas import Atlas
from brain import Brain
from feel import Feel
from logbook import Logbook
from library import Library
import settings; cfg = settings.load()
if "--8b" in sys.argv: cfg.set("brain", "model", "qwen3:8b")
cfg.set("flight", "seconds", "4")
M.log = lambda m: print("   ", m, flush=True)
s, helm = M.connect(cfg, None)
A = Atlas(os.path.dirname(os.path.dirname(s.p.path)), os.path.join(ROOT, "data", "atlas.bin"), M.log)
helm.atlas = A
B = Brain(cfg, "Iris", M.log, os.path.join(ROOT, "data", "llm-test.log")); B.prime("SENSORS: starting.")
tmp = tempfile.mkdtemp()
ship = M.Ship(cfg, s, A, helm, B, None, Logbook(tmp, os.path.join(tmp, "log.md")), library=Library(os.path.dirname(os.path.dirname(s.p.path))))
v = s.look(); ship.known = v and (v["here"]["name"], False)
feel, on, kinds = Feel(cfg), True, []
bump = feel.bump
feel.bump = lambda k, x: (kinds.append(k), bump(k, x))
peak = {}
def feeling():
    while on:
        for k, x in feel.update(s.look(), helm.scale, dawn=bool(helm.dawn), landing=helm.then == "landed").items(): peak[k] = max(peak.get(k, 0), x)
        time.sleep(1 / 30)
threading.Thread(target=feeling, daemon=True).start()
def idle(secs):
    t = time.time()
    while time.time() - t < secs or helm.until or helm.dawn: ship.step()
for said in [a for a in sys.argv[1:] if not a.startswith("--")]:
    if said[0] == "~": idle(float(said[1:])); continue
    if said in ("+turn", "-turn"):
        import ctypes; u = ctypes.windll.user32
        for w in s.p.windows(): u.PostMessageW(w, 0x100 if said[0] == "+" else 0x101, 0x64, 1 | u.MapVirtualKeyW(0x64, 0) << 16 | (0 if said[0] == "+" else 0xC0000000))
        time.sleep(0.6); print("   ", said, "-> turning %.1f deg/s" % s.turning()); continue
    kinds.clear(); peak.clear()
    print("CAPTAIN:", said); ship.hush(); time.sleep(1.0); t = time.time()
    ship.answer(said); print("    (%.1fs)" % (time.time() - t)); idle(1)
    v = s.look(); b = v["here"]["body"]
    print("    at %s, %s | %s shakers %s | bumps %s" % (v["here"]["name"], M.facts.sky.say_km(v["alt"] if b else v["dist"]),
          "" if not b else "R=%.3g" % (v["dist"] / b.radius), {k: "%.2f@%.0f" % (x, feel.hz[k]) for k, x in peak.items() if x > .02}, kinds))
on = False
if os.path.exists(os.path.join(tmp, "log.md")): print(open(os.path.join(tmp, "log.md"), encoding="utf-8").read())
