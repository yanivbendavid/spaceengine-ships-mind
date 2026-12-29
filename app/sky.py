"""What the ship senses: turns SpaceEngine's memory into plain facts.

The places in memory are found by the look of the code around them (find), so a
SpaceEngine update normally doesn't matter. Offsets inside a planet's record come
from SpaceEngine's own export function."""
import math
import os
import re
import struct
import time

import link

PC_KM = 3.0856775814913673e13
LY_KM = 9.4607304725808e12
AU_KM = 1.495978707e8
UNIT = PC_KM / 2.0 ** 80                 # one step of the 128-bit coordinates, in km
NUMBER = re.compile(r"R(?:SC?|G|N|C) [\d-]+")     # catalogue numbers of systems nobody named
NONE = -9e37                             # SpaceEngine's "not set"
STRIDE = 0x37A0

KIND = {0: "?", 1: "?", 2: "barycenter", 3: "star", 4: "planet", 5: "moon", 6: "dwarf planet", 7: "dwarf moon",
        8: "asteroid", 9: "comet", 10: "structure", 11: "artifact"}
REF = {1: "galaxy", 2: "star cluster", 3: "nebula", 4: "star", 5: "system", 6: "body"}
BULK = {1: "iron", 2: "rocky", 3: "carbon", 4: "icy", 5: "ice giant", 6: "gas giant"}
WATER = {1: "dry", 2: "with lakes", 3: "with seas", 4: "covered by an ocean", 5: "covered by a very deep ocean",
         6: "glacial", 7: "covered in thick ice"}
CLIMATE = {1: "scorching", 2: "warm", 3: "temperate", 4: "cool", 5: "cold", 6: "frozen"}

R4 = rb"(....)"
# name -> (code pattern with the 4-byte distance in brackets, bytes that follow it inside the instruction)
CODE = {
    "camera": (rb"\x0f\x28\x05" + R4 + rb"\x0f\x11\x47\x50\x0f\x28\x0d....\x0f\x11\x4f\x60", 0),
    "move": (rb"\x8b\x05" + R4 + rb"\xb9\x04\x00\x00\x00\x85\xdb\x0f\x45\xc1\x89\x47\x04", 0),
    "bind": (rb"\x89\x47\x04\x8b\x05" + R4 + rb"\x89\x47\x08", 0),
    "speed": (rb"\x89\x47\x08\xf2\x0f\x10\x05" + R4 + rb"\x83\x3d....\x01", 0),
    "selected": (rb"\x48\x8d\x15" + R4 + rb"\x48\x8d\x0d....\xe8....\xb2\x01\x48\x8d\x0d....\xe8", 0),
    "here": (rb"\x48\x8d\x15....\x48\x8d\x0d" + R4 + rb"\xe8....\xb2\x01\x48\x8d\x0d....\xe8", 0),
}


def find(exe):
    """{name: address relative to the program's start}"""
    with open(exe, "rb") as f:
        d = f.read()
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    opt = struct.unpack_from("<H", d, pe + 20)[0]
    _, rva, size, off = struct.unpack_from("<IIII", d, pe + 24 + opt + 8)
    text, out = d[off:off + size], {}
    for name, (pat, tail) in CODE.items():
        got = {m.end(1) + rva + struct.unpack("<i", m.group(1))[0] + tail
               for m in re.finditer(pat, text, re.S)}
        if len(got) != 1:
            raise LookupError("SpaceEngine changed: '%s' found %d times" % (name, len(got)))
        out[name] = got.pop()
    return out


def big(six):
    """Three 128-bit numbers, high half first."""
    out = []
    for i in (0, 2, 4):
        v = six[i] << 64 | six[i + 1]
        out.append(v - (1 << 128) if v >> 127 else v)
    return out


def ok(v):
    return v is not None and v == v and v > NONE and abs(v) < 1e37


def bare(name):
    """'2a', '5.5': only a number inside a system nobody named."""
    return bool(re.fullmatch(r"\d+[a-z]?(?:\.\d+[a-z]?)*", name))


def names(text):
    return [x for x in (text or "").split("/") if x]


class Body:
    """One star, planet or moon of the current system."""
    def __init__(self, raw, name, index):
        def f(o, fmt="f"):
            return struct.unpack_from("<" + fmt, raw, o)[0]
        self.index, self.names = index, names(name)
        self.name = self.names[0] if self.names else ""
        self.parent = f(0x1D08, "i")
        self.at = struct.unpack_from("<3d", raw, 0x12B8)   # where it is, in parsecs
        self.kind = KIND.get(f(0x20, "i"), "?")
        self.radius = f(0x1110)
        self.mass = f(0x11F8)                              # Earth masses
        star = self.kind == "star"
        self.bulk = None if star else BULK.get(f(0x3C, "i"))
        self.gas = self.bulk in ("gas giant", "ice giant")
        t, hot, green = f(0x1248), f(0x1850), f(0x183C)
        cold = f(0x1854)
        self.temp = (t if star else (hot + cold) / 2 if ok(hot) and hot > 0 and ok(cold) and cold > 0
                     else hot if ok(hot) and hot > 0 else t + (green if ok(green) else 0))
        p = f(0x1828)
        self.pressure = p if not star and not self.gas and ok(p) and p > 1e-6 else 0.0        # atmospheres
        g = f(0x1848)
        self.gravity = g if ok(g) and g > 0 else 0.0                                          # m/s2
        w = f(0x184C)
        self.wind = w if ok(w) and w > 0 else 0.0                                             # m/s
        self.day = abs(f(0x164C, "d"))                                                        # days
        self.water = None if star or self.gas else WATER.get(f(0x34, "i"))
        self.climate = None if star or self.gas else CLIMATE.get(f(0x28, "i"))
        self.volcanic = f(0x15C) if self.kind in ("planet", "moon", "dwarf planet") and not self.gas and ok(f(0x15C)) else 0.0
        life = f(0x11BE, "H")
        self.life = None
        if not star and life & 0xFC3F & 0x0FFF:
            org, exo = life & 0x3F, (life >> 6) & 0x3F
            part = org or exo
            homes = [n for b, n in ((4, "under the ice"), (8, "in the water"), (16, "on land"), (32, "in the air")) if part & b]
            self.life = "%s, %s, %s" % ("organic" if org else "exotic, unlike anything on Earth",
                                        "multicellular" if part & 2 else "single-celled", " and ".join(homes) or "hidden")
        # density in units of Earth's tells a black hole or a neutron star from an ordinary star
        self.compact = None
        if star and self.mass > 0 and self.radius > 0:
            rs = self.mass * 8.87e-6                       # Schwarzschild radius in km
            self.compact = ("black hole" if self.radius < rs * 1.3 else "neutron star" if self.radius < 60
                            else "white dwarf" if self.radius < 25000 and self.mass > 3e4 else None)

    def what(self):
        if self.kind == "star":
            if self.compact:
                return self.compact
            t = self.temp
            col = ("deep red" if t < 3700 else "orange" if t < 5200 else "yellow" if t < 6000 else "white" if t < 7500
                   else "blue-white" if t < 10000 else "blue")
            size = "giant " if self.radius > 7e6 else ""
            return ("supergiant " if self.radius > 7e7 else size) + col + " star" if size else col + " star"
        parts = [self.climate if not self.gas else None, self.bulk, self.kind]
        return " ".join(p for p in parts if p and not (p == "planet" and self.bulk in ("gas giant", "ice giant")))


class Sky:
    def __init__(self, proc=None):
        self.p = proc or link.Process()
        self.at = {k: v + self.p.base for k, v in find(self.p.path).items()}
        self.good = 0.0                   # last believable distance
        self.ground = None                # (name, height) where we landed: heights count from the average ground, not the hills

    def offset(self):
        """Camera minus the body it is bound to, in km. While SpaceEngine draws, the camera can be
        somewhere else for some milliseconds: a value far from the last one must hold for a while."""
        found, prev, held = None, None, 0
        for _ in range(16):
            b, c = self.p.get("6Q", self.at["here"] + 0x108), self.p.get("6Q", self.at["camera"])
            if c is None or b is None:
                return None
            if self.p.get("6Q", self.at["here"] + 0x108) != b or self.p.get("6Q", self.at["camera"]) != c:
                continue                           # the next picture began in between: worlds move kilometres per frame
            v = [(x - y) * UNIT for x, y in zip(big(c), big(b))]
            r = math.sqrt(sum(x * x for x in v))
            if self.good and 0.5 * self.good < r < 2 * self.good:
                found = v
                break
            held = held + 1 if prev and 0.33 * prev < r < 3 * prev else 0
            prev = r
            if held >= 3:
                found = v
                break
            time.sleep(0.004)
        if found:
            self.good = r
        return found

    def _ref(self, at):
        kind = self.p.get("i", at + 8)
        if kind not in REF:
            return None
        nm = names(self.p.string(at + 0x200, True))
        path = names(self.p.string(at + 0x280, True))
        out = {"kind": REF[kind], "names": nm, "name": nm[0] if nm else "", "in": path[0] if path else "", "body": None}
        if kind == 6:
            ptr = self.p.get("Q", at + 0x90)
            raw = self.p.read(ptr, STRIDE)
            if raw:
                out["ptr"], out["sys"] = ptr, self.p.get("Q", at + 0x98)
                out["body"] = Body(raw, self.p.string(ptr, True), -1)
        elif kind == 5:
            out["sys"] = self.p.get("Q", at + 0x98)
            out["body"] = self.main_star(out)
        return out

    def here(self):
        return self._ref(self.at["here"])

    def main_star(self, ref):
        """What a system's name stands for: its black hole or neutron star, else its heaviest star."""
        stars = [b for b in self.system(ref, 60) if b.kind == "star"]
        return max(stars, key=lambda b: ((b.compact or "") in ("black hole", "neutron star"), b.mass), default=None)

    def selected(self):
        return self._ref(self.at["selected"])

    def system(self, ref, limit=400):
        """All stars, planets and moons around here (no asteroids), nearest record first."""
        if not ref or not ref.get("sys"):
            return []
        n, arr = self.p.get("i", ref["sys"] + 0xA8), self.p.get("Q", ref["sys"] + 0xE0)
        if not n or not arr or not 0 < n < 200000:
            return []
        if ref["body"] and ref.get("ptr"):
            if not arr <= ref["ptr"] < arr + n * STRIDE:
                return []
            ref["body"].index = (ref["ptr"] - arr) // STRIDE
        out = []
        for i in range(min(n, limit)):
            raw = self.p.read(arr + i * STRIDE, STRIDE)
            if raw is None:
                break
            b = Body(raw, self.p.string(arr + i * STRIDE, True), i)
            if b.kind in ("star", "planet", "moon", "dwarf planet", "dwarf moon", "barycenter"):
                out.append(b)
        return out

    def sun_height(self, ref, offset):
        """Degrees the main star stands above the horizon right below the ship, or None."""
        star = self.main_star(ref) if ref and ref["body"] and offset else None
        if not star or star.name == ref["body"].name:
            return None
        d = [a - b for a, b in zip(star.at, ref["body"].at)]
        n = math.sqrt(sum(x * x for x in d)) * math.sqrt(sum(x * x for x in offset))
        return math.degrees(math.asin(max(-1, min(1, sum(x * y for x, y in zip(d, offset)) / n)))) if n else None

    def path(self, ref, b):
        """What SpaceEngine calls this body: 'Jupiter|Io', but 'RSC 0-8-1-9 2a' in systems nobody named."""
        me, full = ref["body"], ref["name"]
        if ref["kind"] == "body" and me and me.names and me.index == b.index:
            return "%s|%s" % (ref["in"], full) if ref["in"] and not NUMBER.match(full) else full
        if NUMBER.match(full):
            root = full if ref["kind"] != "body" else NUMBER.match(full).group(0)
            return "%s %s" % (root, b.name)
        par = next((x for x in self.system(ref) if x.index == b.parent), None)
        return "%s|%s" % (par.name, b.name) if par and par.name else b.name

    def nearest(self, v):
        """[(degrees wide in the window, body, km to its centre)], widest first: what is really out there."""
        h, me = v["here"], v["here"]["body"]
        if not me or not v["offset"]:
            return []
        cam = [a * PC_KM + o for a, o in zip(me.at, v["offset"])]
        out = []
        for b in self.system(h):
            if b.radius > 0 and b.kind != "barycenter":
                d = math.dist(cam, [x * PC_KM for x in b.at]) if b.index != me.index else v["dist"]
                out.append((2 * math.degrees(math.asin(min(1, b.radius / d))) if d else 180, b, d))
        return sorted(out, key=lambda x: -x[0])

    def where(self):
        """look(), but about the world that really fills the window: SpaceEngine keeps counting from the last
        place it flew to, even when the captain has long gone on by hand."""
        v = self.look()
        near = self.nearest(v) if v else []
        if v:
            v["near"] = near
        if not near or v["landed"]:
            return v
        me = v["here"]["body"]
        own = next((w for w, b, _ in near if b.index == me.index), 0)
        wide, b, d = near[0]
        moon = next((x for x in near if x[1].parent == me.index and me.kind != "star"), None)
        if moon and moon[0] > 5 and moon[0] > 0.7 * own:         # close to one of its moons: that is where we are
            wide, b, d = moon
        elif b.index == me.index or own > 14 or wide < 1.5 * own or wide < 0.3 or b.kind == "star" and own > 0.1:
            return v                                             # (beside a small moon its planet may well look bigger)
        here = dict(v["here"], body=b, name=b.name, names=b.names)
        off = [(p - q) * PC_KM + o for p, q, o in zip(me.at, b.at, v["offset"])]
        return dict(v, here=here, offset=off, dist=d, alt=d - b.radius)

    def ahead(self):
        """The direction the ship points to."""
        q = self.p.get("4d", self.at["camera"] + 0x78)
        if not q or abs(sum(x * x for x in q) - 1) > 1e-3:
            return None
        w, x, y, z = q
        return (-2 * (x * z + w * y), -2 * (y * z - w * x), -(1 - 2 * (x * x + y * y)))

    def turning(self, secs=0.6):
        """Degrees a second the ship turns, if it turns steadily (a head that looks around doesn't); else 0."""
        q, parts = [], 5
        for i in range(parts + 1):
            q.append(self.p.get("4d", self.at["camera"] + 0x78))
            if i < parts:
                time.sleep(secs / parts)
        if any(x is None or abs(sum(a * a for a in x) - 1) > 1e-3 for x in q):
            return 0.0
        rates = [2 * math.degrees(math.acos(min(1, abs(sum(a * b for a, b in zip(m, n)))))) / (secs / parts) for m, n in zip(q, q[1:])]
        return sum(rates) / parts if min(rates) > 0.3 and max(rates) < 2 * min(rates) else 0.0

    def from_earth(self):
        """Distance to the Sun's corner of the galaxy, in km."""
        c = self.p.get("6Q", self.at["camera"])
        return math.sqrt(sum(float(x * UNIT) ** 2 for x in big(c))) if c else None

    def look(self):
        """Everything about this moment, cheap enough to call many times a second."""
        here = self.here()
        if not here:
            return None
        v = self.offset()
        dist = math.sqrt(sum(x * x for x in v)) if v else None
        b = here["body"]
        alt = dist - b.radius if b and dist is not None else None
        g = self.ground
        if g and alt is not None and (not b or b.name != g[0] or abs(alt - g[1]) > 0.1):
            g = self.ground = None
        return {"here": here, "offset": v, "dist": dist, "alt": alt, "landed": bool(g),
                "bind": self.p.get("i", self.at["bind"]), "move": self.p.get("i", self.at["move"])}


def say_km(km):
    """A distance the way a person says it."""
    if km is None:
        return "unknown"
    if km < 1:
        return "%d metres" % max(1, round(km * 1000))
    for size, unit in ((LY_KM * 0.1, "light years"), (AU_KM * 0.1, "times the distance from Earth to the Sun"),
                       (1e6, "million kilometres"), (1, "kilometres")):
        if km >= size:
            x = km / {"light years": LY_KM, "times the distance from Earth to the Sun": AU_KM,
                      "million kilometres": 1e6, "kilometres": 1}[unit]
            return "%s %s" % (("%.1f" % x) if x < 10 and unit != "kilometres" else "{:,}".format(
                int(round(x, -max(0, len(str(int(x))) - 2)))), unit)
