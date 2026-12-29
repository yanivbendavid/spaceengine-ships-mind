"""What the hull feels: levels for the bass shakers, handed to the SimHub plugin
through shared memory (Local\\ShipsMind), about 30 times a second."""
import math
import mmap
import os
import random
import struct
import time

LAYERS = ("flight", "air", "giant", "star", "hole", "pulsar")
FMT = "<4I" + "ff" * len(LAYERS) + "IIf64s"          # magic, version, pid, beat, (level, Hz)..., event no., event kind, strength, place
MAGIC = 0x4D494853                                    # 'SHIM'
EVENTS = {"touchdown": 1, "arrive": 2, "quake": 3, "test": 9}


def near(x, full, none):
    """1 when closer than full, 0 beyond none, even steps in between per factor of distance."""
    if x is None or x >= none:
        return 0.0
    return 1.0 if x <= full else math.log(none / x) / math.log(none / full)


class Feel:
    def __init__(self, cfg, link=True):
        self.on = cfg.getboolean("haptics", "enabled", fallback=True)
        self.mem = mmap.mmap(-1, 4096, tagname="ShipsMind") if link and self.on else None
        self.beat = self.event = self.kind = 0
        self.power = 0.0
        self.last = None                              # (time, offset, name)
        self.v = self.rate = 0.0
        self.lastv, self.place = [], ""
        self.fast, self.warp, self.touched, self.quake = 0.0, 0.0, False, 0.0
        self.levels = dict.fromkeys(LAYERS, 0.0)
        self.hz = dict.fromkeys(LAYERS, 30.0)

    def bump(self, kind, strength):
        self.event = (self.event + 1) & 0xFFFFFFFF
        self.kind, self.power = EVENTS[kind], strength

    def _speed(self, now, v, b, scale):
        """km/s relative to the body, without the ground's own turning."""
        o, name = v["offset"], b.name if b else v["here"]["name"]
        last, self.last = self.last, (now, o, name) if o else None
        if not o or not last or last[2] != name or not 0 < now - last[0] < 0.5:
            return None
        dt = now - last[0]
        move = math.sqrt(sum((x - y) ** 2 for x, y in zip(o, last[1]))) / dt
        out = abs(math.sqrt(sum(x * x for x in o)) - math.sqrt(sum(x * x for x in last[1]))) / dt
        turn = 2 * math.pi * v["dist"] / (b.day * 86400) * abs(scale) if b and b.day else 0
        if v["bind"] == 2:                            # standing on it: only count what the turning can't explain
            return move if move > 3 * turn + 0.02 else out
        return move

    def update(self, v, scale=1.0, now=None, dawn=False, landing=False):
        now = time.time() if now is None else now
        lv = dict.fromkeys(LAYERS, 0.0)
        if v and v["dist"] is not None:
            b, alt = v["here"]["body"], v["alt"]
            sp = self._speed(now, v, b, scale)
            if sp is not None:                        # one odd value is a misreading, not a jolt
                self.lastv = (self.lastv + [sp])[-3:]
                sp = sorted(self.lastv)[len(self.lastv) // 2]
            if sp is not None:
                self.v = 0.0 if dawn else sp
                d = max(alt if alt is not None else v["dist"], 0.02)
                self.rate = 0.6 * self.rate + 0.4 * (self.v / d)
            r = self.rate
            lv["flight"] = min(1.0, max(0.0, math.log10(1 + 9 * max(0.0, r - 0.08))))
            self.hz["flight"] = 26 + 30 * lv["flight"]
            if v.get("landed"):
                self.warp = 0.0
            if self.warp > 0.6 and lv["flight"] < 0.12:
                if not landing:
                    self.bump("arrive", min(1.0, self.warp))
                self.warp = 0.0
            self.warp = max(self.warp * 0.985, lv["flight"])
            if b:
                rad = v["dist"] / max(b.radius, 1e-3)
                if b.compact == "black hole":
                    lv["hole"], self.hz["hole"] = near(rad, 4, 400), 19
                elif b.compact == "neutron star":
                    lv["pulsar"] = near(rad, 60, 3e4)
                    self.hz["pulsar"] = 1 / max(b.day * 86400, 1e-3) if b.day else 1.0
                elif b.kind == "star":
                    lv["star"] = near(rad, 1.8, 25)
                    # real stars ring; their pitch falls with size and heat (Sun: 0.0031 Hz, here 34 Hz)
                    pitch = (b.mass * 3.0035e-6) / (b.radius / 696000) ** 2 / math.sqrt(max(b.temp, 500) / 5772)
                    self.hz["star"] = max(16.0, min(75.0, 34 * max(pitch, 1e-9) ** 0.12))
                elif b.gas:
                    lv["giant"], self.hz["giant"] = near(rad, 1.3, 9), 22 if b.bulk == "gas giant" else 27
                p = 1.0 if b.gas else b.pressure
                if p > 1e-5 and alt is not None:
                    g = b.gravity or 1.0
                    scale_h = 8.5 * (max(b.temp, 30) / 288) * (9.81 / g) * (12 if b.gas else 1)
                    thick = p * math.exp(-max(alt, 0) / scale_h)
                    rush = min(1.0, (thick ** 0.35) * min(1.0, (self.v / 2.0) ** 0.5)) if thick > 1e-6 else 0
                    gust = min(0.6, b.wind / 120 * min(1.5, math.sqrt(thick))) * (0.6 + 0.4 * math.sin(now * 0.9) * math.sin(now * 0.37)) if alt < 60 else 0
                    lv["air"], self.hz["air"] = max(rush, gust if gust > 0.03 else 0), 32
                if not b.gas and b.kind != "star" and alt is not None:
                    if not landing:
                        self.touched = False
                    elif not self.touched and alt < 30:
                        self.fast = max(self.fast * 0.97, self.v)
                        if self.fast > 0.01 and self.v < 0.0005:
                            self.touched, self.fast, self.warp = True, 0.0, 0.0
                            self.bump("touchdown", 1.0)
                    if b.volcanic >= 1 and alt < 30 and now > self.quake:
                        if self.quake:
                            self.bump("quake", min(1.0, 0.35 + 0.25 * b.volcanic * random.random()))
                        self.quake = now + random.uniform(5, 20)
            self.place = b.name if b else v["here"]["name"]
        else:
            self.last, self.rate, self.place = None, 0.0, ""
        self.levels = lv
        self.write()
        return lv

    def write(self):
        if self.mem:
            self.beat = (self.beat + 1) & 0xFFFFFFFF
            flat = [x for k in LAYERS for x in (self.levels[k], self.hz[k])]
            name = self.place.encode("utf-8")[:60]
            self.mem[:struct.calcsize(FMT)] = struct.pack(FMT, MAGIC, 1, os.getpid(), self.beat, *flat, self.event, self.kind, self.power, name)
