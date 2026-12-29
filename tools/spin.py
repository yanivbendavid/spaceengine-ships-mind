"""Finds which memory next to the camera changes while SpaceEngine turns the view."""
import math, os, struct, sys, time
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(R, "app"))
import sky
s = sky.Sky(); a = s.at["camera"]
def run(t):
    p = os.path.join(R, "data", "probe.se"); open(p, "w").write(t + "\n"); return s.p.send(p)
def snap(): return s.p.read(a - 0x200, 0x600)
def quats(b): return {o: q for o in range(0, len(b) - 16, 4) for q in [struct.unpack_from("<4f", b, o)] if all(x == x and abs(x) <= 1.01 for x in q) and abs(sum(x * x for x in q) - 1) < 1e-4 and max(map(abs, q)) < .99999}
def dq(b): return {o: q for o in range(0, len(b) - 32, 8) for q in [struct.unpack_from("<4d", b, o)] if all(x == x and abs(x) <= 1.01 for x in q) and abs(sum(x * x for x in q) - 1) < 1e-6 and max(map(abs, q)) < .99999}
def ang(p, q): return 2 * math.degrees(math.acos(min(1, abs(sum(x * y for x, y in zip(p, q))))))
v = s.look(); print("here", v["here"]["name"], v["bind"], v["move"])
for what in ("StopTurn", "Turn { AngularSpeed 20 Axis (0,1,0) FadeTime 0.1 }"):
    run(what); time.sleep(1); b1 = snap(); time.sleep(1); b2 = snap(); print(what)
    for nm, f in (("float", quats), ("double", dq)):
        x, y = f(b1), f(b2)
        for o in sorted(set(x) & set(y)): print("  %s camera%+#x %.2f deg/s" % (nm, o - 0x200, ang(x[o], y[o])))
run("StopTurn")
