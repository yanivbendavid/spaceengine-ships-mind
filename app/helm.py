"""The helm: flies SpaceEngine by handing it small scripts."""
import os
import time

import sky

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "order%d.se")


class Helm:
    def __init__(self, cfg, sky, atlas, log):
        self.sky, self.atlas, self.log = sky, atlas, log
        self.secs = cfg.getfloat("flight", "seconds", fallback=9)
        self.fade = cfg.get("flight", "travel", fallback="fly").strip().lower() == "fade"
        self.sunrise = cfg.getboolean("flight", "sunrise", fallback=True)
        self.n, self.scale = 0, 1.0
        self.until = 0                    # a flight is under way until this time
        self.then = None                  # what to do on arrival: "land" / "orbit"
        self.dawn = None                  # [started, the sun's height, measured when]
        self.back = []                    # [(name, select, close)]
        self.now = None
        self.close = 4
        self.circling = False
        self.speed = 0.0                  # flying straight ahead, km/s
        self.locked = False               # the controllers can't turn the ship

    def run(self, script):
        if script.startswith("Break\n"):      # Break also ends its own script, and StopOrbit cancels a Goto of the same frame:
            self.run("StopOrbit\nBreak")       # both go ahead by themselves
            time.sleep(0.2)
            script = script[6:]
        self.n = (self.n + 1) % 8
        path = SCRIPT % self.n
        with open(path, "w", encoding="utf-8") as f:
            f.write(script + "\n")
        return self.sky.p.send(path)

    def flying(self):
        return time.time() < self.until

    def _goto(self, where, secs=None, first="", last=""):
        """where: a Goto's distance part."""
        secs = self.secs if secs is None else secs
        self.speed, self.circling = 0.0, False
        self.dawn = None
        head = "Break\n" + first
        if self.fade:
            s = head + "FadeOut { Time 0.6 }\nWait 0.7\nGoto { Time 0 %s }\nWait 1.2\n%sFadeIn { Time 0.9 }\n" % (where, last)
            secs = 2.5
        else:
            s = head + "Goto { Time %.1f %s }\nWait %.1f\n%s" % (secs, where, secs + 0.1, last)
        self.until = time.time() + secs + 0.6
        return self.run(s)

    def select(self, sel):
        """Select an object by catalog name; the full 'parent|name' first, then the name alone."""
        for s in dict.fromkeys((sel, sel.split("|")[-1])):
            self.run('Unselect\nSelect "%s"' % s.replace('"', ""))
            t0 = time.time()
            while time.time() - t0 < 1.0:
                time.sleep(0.05)
                got = self.sky.selected()
                if got and got["name"]:
                    return got
        return None

    def fly_to(self, name, sel, close=0, then=None):
        got = self.select(sel)
        if not got:
            return False
        b = got["body"]
        if not close:
            close = (60 if b.compact == "black hole" else 30 if b.compact == "neutron star" else 5 if b.gas else 4) if b else 3
        if self.now:
            self.back.append(self.now)
        self.now = (name, sel, close)
        self.then, self.close = then, close
        return self._goto("DistRad %g" % close)

    def place(self, name):
        """One of SpaceEngine's scenic places: it sets the time and the view itself, so it is a jump."""
        self.dawn, self.then, self.speed, self.circling = None, None, 0.0, False
        if self.now:
            self.back.append(self.now)
        self.now = (name, None, 0)
        self.scale = 1.0
        self.until = time.time() + 5
        return self.run('Break\nFadeOut { Time 0.6 }\nWait 0.7\nGotoLocation "%s"\nWait 3\nTimeScale 1\nFadeIn { Time 0.9 }' % name)

    def go_back(self):
        if not self.back:
            return None
        self.now = None
        name, sel, close = self.back.pop()
        if sel is None:
            self.place(name)
        elif not self.fly_to(name, sel, close):
            return None
        return name

    def poll(self):
        """Call often. 'arrived' / 'sunrise' / 'no sunrise' once each, else None."""
        now = time.time()
        if self.dawn:
            return self._morning(now)
        if not self.until or now < self.until:
            return None
        self.until = 0
        here = self.sky.here()
        if here and here["kind"] == "system" and here["body"]:       # a double star: the point between them is empty
            star = here["body"].name
            if self.select(self.sky.path(here, here["body"]) if sky.NUMBER.match(here["name"]) else "%s|%s" % (here["name"], star)):
                self._goto("DistRad %g" % (60 if here["body"].compact == "black hole" else 30 if here["body"].compact ==
                                           "neutron star" else 5), 4)
                return None
        if self.then == "land":
            self.then = None
            why = self.land()
            if why is not True:
                return "arrived, but no landing: " + why
            return None
        elif self.then == "orbit":
            self.then = None
            self.orbit()
        elif self.then == "landed":
            self.then = None
            v = self.sky.look()
            if v and v["here"]["body"] and v["alt"] is not None:
                self.sky.ground = (v["here"]["body"].name, v["alt"])
            if self.sunrise and self._night():
                return "night"
        return "arrived"

    # ---- close to a world ------------------------------------------------------
    def _here(self):
        h = self.sky.here()
        return (h, h["body"]) if h and h["body"] else (None, None)

    def attend(self):
        """The captain may have flown on by hand: orders are about the world in the window now."""
        v, seen = self.sky.look(), self.sky.where()
        if not v or not seen or not v["here"]["body"] or v["here"]["kind"] != "body":
            return
        b, got = seen["here"]["body"], self.sky.selected()
        if b.index != v["here"]["body"].index or not got or got["name"] != v["here"]["name"]:
            if self.select(self.sky.path(v["here"], b)) and b.index != v["here"]["body"].index:
                self.run("Follow")
                time.sleep(0.4)

    def land(self):
        self.attend()
        self.speed = 0.0
        h, b = self._here()
        if not b:
            return "there is nothing here to land on"
        if b.kind == "star":
            return "%s is a %s, landing would destroy the ship" % (b.name, b.what())
        if b.gas:
            return "%s is a %s and has no surface, only clouds that get ever thicker" % (b.name, b.bulk)
        self.then = "landed"
        # the last part slowly, or the ground jumps at you in VR; then look along the horizon
        t, self.dawn = max(4, self.secs), None
        self.run("Break\nGoto { Time %.1f HeightKm %g }\nWait %.1f\nGoto { Time 3 HeightKm 0.004 }\nWait 3.1\n"
                 "SyncRot\nHorizon { Time 1.5 }\nWait 1.5" % (t, min(2.0, b.radius * 0.02), t + 0.1))
        self.until = time.time() + t + 5.2
        return True

    def _night(self):
        """Dark outside? Then let the hours run until the sun is up."""
        h, b = self._here()
        up = self.sky.sun_height(h, self.sky.offset()) if b else None
        if up is None or up > 4 or not b.day:
            return False
        self.run("SyncRot\nTimeScale %d" % max(2, int(b.day * 86400 / 45)))       # a whole day in 45 seconds
        self.dawn = [time.time(), up, time.time()]
        return True

    def _morning(self, now):
        h, b = self._here()
        up = self.sky.sun_height(h, self.sky.offset()) if b else None
        t0, was, at = self.dawn
        still = now - at > 1.5 and up is not None and abs(up - was) < 0.3 and now - t0 > 3
        if up is None or up > 14 or now - t0 > 40 or still:
            self.dawn = None
            self.run("TimeScale %g" % self.scale)
            return "sunrise" if up is not None and up > 4 else "no sunrise"
        if now - at > 1.5:
            self.dawn[1:] = [up, now]
        return None

    def distance(self, factor):
        """Closer (< 1) or farther (> 1)."""
        self.attend()
        v = self.sky.look()
        if not v or not v["dist"]:
            return False
        b = v["here"]["body"]
        if b:
            r = v["dist"] / b.radius
            r = 1 + (r - 1) * factor if factor < 1 else max(r * factor, 1.5)
            lowest = 1.6 if b.kind == "star" else 1.02
            return self._goto("DistRad %.4f" % max(lowest, r), 4)
        return self._goto("DistKm %.6g" % (v["dist"] * factor), 4)

    def up(self):
        self.attend()
        return self._goto("DistRad %g" % (4 if not self.close or self.close < 1.5 else self.close), max(4, self.secs * 0.7))

    def orbit(self):
        self.attend()
        self.speed = 0.0
        v = self.sky.look()
        b = v and v["here"]["body"]
        first = "Goto { Time 4 DistRad 3 }\nWait 4\n" if b and v["alt"] is not None and v["alt"] < b.radius * 0.5 else ""
        self.dawn, self.circling = None, True
        return self.run("Break\nFollow\n%sOrbit { AngularSpeed 4 FadeTime 2 }" % first)

    def cruise(self, factor):
        """Fly straight ahead; faster (> 1) or slower (< 1) than now."""
        v = self.sky.look()
        if self.flying():
            return "we are in the middle of a flight and arrive in a few seconds"
        if not self.speed and factor < 1:
            return "we are not moving forward at all"
        if not self.speed:
            gap = None if not v else v["alt"] if v["alt"] is not None else v["dist"]
            speed = max(0.05, min(1e13, (gap or 1000) / 15))       # what is near passes by in some seconds
        else:
            speed = max(0.01, min(3e19, self.speed * factor))
        self.dawn, self.then = None, None
        if not self.speed:
            self.run("Break\nStopTurn")
        self.speed = speed
        return self.run("SpeedKm %g\nFly { Axis (0,0,1) SpeedKm %g FadeTime 1.5 }" % (speed, speed))

    def brake(self):
        """Call often: don't cruise into the ground. True when it had to stop."""
        if not self.speed:
            return False
        v = self.sky.look()
        near = self.sky.nearest(v)[:3] if v else []
        ahead = self.sky.ahead()
        for _, b, d in near:
            if d - b.radius < max(self.speed * 2.5, b.radius * 0.05) and ahead and v["offset"]:
                me = v["here"]["body"]
                to = [(p - q) * sky.PC_KM - o for p, q, o in zip(b.at, me.at, v["offset"])]
                if sum(x * y for x, y in zip(to, ahead)) > 0.2 * d:
                    self.speed = 0.0
                    self.run("StopFly { FadeTime 0.5 }")
                    return True
        return False

    def still(self):
        """Stop every turning. Returns 'stopped', 'locked' (something kept steering, so the steering is off) or a reason."""
        self.run("Break\nStopFly\nStopTurn")
        self.speed, self.until, self.then, self.circling = 0.0, 0, None, False
        time.sleep(2.2)                                            # it fades out
        if not self.sky.turning():
            return "stopped"
        if self.sky.p.get("i", self.sky.at["bind"]) == 2 and not self.sky.ground:
            self.run("Follow")
            time.sleep(0.5)
            if not self.sky.turning():
                return "stopped"
        self.steering(False)
        time.sleep(1.0)
        return "locked" if not self.sky.turning() else "the ship keeps turning and I can't find out why"

    def motion(self):
        """What the ship is doing, measured, so that nobody has to guess."""
        out = []
        if self.flying():
            out.append("The ship is in the middle of a flight you started.")
        elif self.speed:
            out.append("The ship flies straight ahead at %s a second." % sky.say_km(self.speed))
        elif self.circling:
            out.append("The ship circles slowly, as ordered.")
        else:
            t = self.sky.turning(0.3)
            out.append("The ship IS turning by itself right now, %.0f degrees a second. The Captain can say: stop spinning." % max(1, t) if t > 0.5 else
                       "The ship is not flying anywhere and not turning.")
        if self.locked:
            out.append("The controllers can't turn the ship until the Captain says: unlock the steering.")
        return " ".join(out)

    def steering(self, on):
        self.locked = not on
        return self.run('UserRotationControl "%s"' % ("free" if on else "disabled"))

    def stop(self):
        was = self.flying() or self.dawn or self.speed
        self.until, self.then, self.dawn, self.speed, self.circling = 0, None, None, 0.0, False
        self.run("Break\nStopFly\nStopTurn\nTimeScale %g" % self.scale)
        return was

    # ---- time -------------------------------------------------------------------
    def time(self, how):
        if how == "stop":
            return self.run("StopTime")
        if how == "now":
            self.scale = 1.0
            return self.run('StartTime\nDate "current"\nTimeScale 1')
        if how == "normal":
            self.scale = 1.0
        elif how == "back":
            self.scale = -abs(self.scale if abs(self.scale) > 1 else 1000)
        elif how == "faster":
            self.scale = max(-1e8, min(1e8, self.scale * 10 if abs(self.scale) > 1 else 1000))
        elif how == "slower":
            self.scale = self.scale / 10 if abs(self.scale) > 10 else 1.0
        self.dawn = None
        return self.run("StartTime\nTimeScale %g" % self.scale)

    def menus_off(self):
        self.run("HideAllDialogs")
        time.sleep(0.1)
        return self.run("HideAllToolbars")

    def show(self, what, on):
        return self.run("%s %s" % ("Show" if on else "Hide", what))
