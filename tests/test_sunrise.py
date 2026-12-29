"""With SpaceEngine open: land on Mars, wait for night, and see if the ship brings up the sun."""
import configparser, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import shipsmind as M
import settings; cfg = settings.load(); cfg.set("flight", "seconds", "3")
s, h = M.connect(cfg, None)
up = lambda: s.sun_height(s.here(), s.offset())
def wait(limit=60):
    t = time.time()
    while time.time() - t < limit:
        e = h.poll()
        if e: print("  %s after %.1fs, sun at %.0f degrees" % (e, time.time() - t, up())); 
        if e and e != "night": return
        time.sleep(.05)
h.fly_to("Mars", "Sun|Mars", 4); wait(); h.land(); wait()
print("landed:", s.look()["landed"], "sun at %.0f" % up())
if up() > -10:
    h.run("TimeScale 4000"); t = time.time()
    while up() > -12 and time.time() - t < 25: time.sleep(.05)
    h.run("TimeScale 1"); print("made it night: sun at %.0f" % up()); time.sleep(.3)
    h.land(); wait()
h.run("Screenshot"); time.sleep(1.5)
