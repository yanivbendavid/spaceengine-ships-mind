import configparser, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.join(ROOT, "app"))
from feel import Feel
import settings; c = settings.load(); F = Feel(c); F.place = "start"
def run(name, secs, bump=None, **lv):
    F.place = name; F.levels = dict.fromkeys(F.levels, 0.0)
    for k, (x, hz) in lv.items(): F.levels[k], F.hz[k] = x, hz
    if bump: F.bump(bump, 1.0)
    t = time.time()
    while time.time() - t < secs: F.write(); time.sleep(1 / 30)
run("start", 2); run("crab", 3, pulsar=(1, 29.8)); run("vela", 3, pulsar=(1, 11.2)); run("slow pulsar", 3, pulsar=(1, 1.4)); run("silence", 2.5)
run("sun", 3, star=(1, 34)); run("supergiant", 3, star=(1, 16)); run("hole", 3, hole=(1, 19)); run("air", 3, air=(1, 32)); run("flight", 3, flight=(1, 56))
run("landing", 1, "touchdown"); run("quake", 1, "quake"); run("all", 2, flight=(1, 50), air=(1, 32), hole=(1, 19), star=(1, 34), giant=(1, 22), pulsar=(1, 30)); run("end", 1); F.place = ""; F.write()
