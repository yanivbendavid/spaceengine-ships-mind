"""With SpaceEngine open: can every wonder really be selected? Doesn't fly anywhere."""
import os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app")); sys.stdout.reconfigure(encoding="utf-8")
import atlas, sky
S = sky.Sky(); bad = 0
f = os.path.join(ROOT, "data", "select.se")
extra = [(a, a) for a in sys.argv[1:]]
for nm, sel in [(w[0], w[1]) for w in atlas.WONDERS] + extra:
    open(f, "w", encoding="utf-8").write('Unselect\nSelect "%s"\n' % sel); S.p.send(f)
    s = None
    for _ in range(12):
        time.sleep(0.1); s = S.selected()
        if s and s["name"]: break
    got = s and s["name"]
    bad += not got
    print("ok  " if got else "FAIL", nm, "<-", sel, "=", s and s["kind"], s and s["names"][:4])
print("failed:", bad)
