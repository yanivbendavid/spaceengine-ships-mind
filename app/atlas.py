"""Where the ship can go: names from SpaceEngine's own catalogs, matched to what was
heard ("trappist one e" -> TRAPPIST-1 e), plus a list of wonders worth the trip."""
import difflib
import os
import pickle
import random
import re
import zipfile

NUM = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
       "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12"}
SPOKEN = [(r"\bsagittarius a(?: ?star| ?\*)?(?! \w)", "sgr a*"), (r"\bmessier\b", "m"), (r"\bn ?g ?c\b", "ngc"),
          (r"\bpsr\b|\bpulsar psr\b", "psr"), (r"\bthe\b", " "), (r"\b(?:planet|star|moon|dwarf planet) (?=\w)", " ")]
HEAD = re.compile(r'^\s*(\w+)\s+"([^"]+)"', re.M)
PARENT = re.compile(r'^\s*ParentBody\s+"([^"]+)"', re.M)
DULL = re.compile(r"^(gaia|2mass|wise|tyc|sao|usno|ucac|sdss|epic|tic|hip|hd|hr|bd|cd|cpd|cpc|ag|gc|wds|ads|ccdm|ltt|lhs|nltt|ppm|irc|iras|"
                  r"mcg|ugc|ic|pgc|eso|cgcg|leda|ugca|kic|lp|lspm|ross|g|gsc|2m|apmpm|denis|cwise|ulas|vhs|wisea|wisep|wiseu)\b", re.I)
GREEK = dict(zip("ALF BET GAM DEL EPS ZET ETA TET IOT KAP LAM MU NU KSI OMI PI RHO SIG TAU UPS PHI CHI PSI OME".split(),
                 "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau upsilon phi chi "
                 "psi omega".split()))
OF = dict(x.split(":") for x in (
    "And:andromedae,Aqr:aquarii,Aql:aquilae,Ara:arae,Ari:arietis,Aur:aurigae,Boo:bootis,Cnc:cancri,CMa:canis majoris,"
    "CMi:canis minoris,Cap:capricorni,Car:carinae,Cas:cassiopeiae,Cen:centauri,Cep:cephei,Cet:ceti,Col:columbae,Com:comae berenices,"
    "CrB:coronae borealis,Crv:corvi,Cru:crucis,Cyg:cygni,Del:delphini,Dor:doradus,Dra:draconis,Eri:eridani,For:fornacis,"
    "Gem:geminorum,Gru:gruis,Her:herculis,Hya:hydrae,Hyi:hydri,Ind:indi,Leo:leonis,Lep:leporis,Lib:librae,Lup:lupi,Lyr:lyrae,"
    "Men:mensae,Mon:monocerotis,Oph:ophiuchi,Ori:orionis,Pav:pavonis,Peg:pegasi,Per:persei,Phe:phoenicis,Pic:pictoris,"
    "Psc:piscium,PsA:piscis austrini,Pup:puppis,Ret:reticuli,Sgr:sagittarii,Sco:scorpii,Scl:sculptoris,Sct:scuti,Ser:serpentis,"
    "Tau:tauri,Tri:trianguli,Tuc:tucanae,UMa:ursae majoris,UMi:ursae minoris,Vel:velorum,Vir:virginis,Vul:vulpeculae").split(","))
# asked for by kind instead of by name: the best examples
SORTS = [
    (r"black hole", ["Cygnus X-1", "Sagittarius A*"], ["Powehi: The First Black Hole to Be Imaged", "Dual Black Holes",
                                                      "Intermediate-mass Black Hole", "Microquasar SS 433"]),
    (r"pulsar|neutron star", ["the Crab Pulsar", "the Vela Pulsar"], []),
    (r"white dwarf", ["Sirius B"], ["White Dwarf's Planet"]),
    (r"nebula", ["the Orion Nebula", "the Ring Nebula"], ["The Pillars of Creation", "Wispy Nebula", "Cat's Eye"]),
    (r"galaxy|galaxies", ["the Andromeda Galaxy", "the Whirlpool Galaxy"], ["M74: A Perfect Spiral", "M82: The ''Exploding Galaxy''"]),
    (r"life|alive|living|inhabited|habitable|like earth|earth ?like|second earth|earth twin", [],
     ["Earth Twin", "An Island Terra", "A Massive Living Terra"]),
    (r"volcan|lava", ["Io"], ["Volcano Sunset", "Kepler-444 c: Lava Planet"]),
    (r"red (?:super)?giant|(?:super)?giant star|biggest star|largest star|huge star", ["Betelgeuse"],
     ["WOH G64: One of the Largest Known Stars", "Binary Red Supergiants"]),
    (r"two suns|double sun|tatooine", ["Kepler-16 b"], ["Binary-Facing Binary"]),
    (r"sunset|sunrise", [], ["Volcano Sunset", "Endless Sunset", "Four Rising Suns"]),
    (r"ring", ["Saturn"], ["In Saturn's Rings", "Ringed Planet", "Shadow of the Silver Ring"]),
    (r"eclipse", [], ["Triple Eclipse on Jupiter", "Double Eclipse and Ring Shadow"]),
    (r"star cluster", [], ["h Persei Star Cluster", "Star Cluster Within A Super Dense Nebula"]),
]
KINDS = {"Planet": 5, "DwarfPlanet": 5, "Moon": 5, "DwarfMoon": 3, "Star": 4, "Asteroid": 2, "Comet": 3, "Galaxy": 4, "Nebula": 4,
         "Cluster": 4, "Barycenter": 2, "StarBarycenter": 4, "Remove": 0}

# (what to fly to, how close in radii, why) - said in the ship's own words by the AI
WONDERS = [
    ("Saturn", "Sun|Saturn", 5, "ringed giant, its rings are wide as the way to the Moon but only metres thick"),
    ("Io", "Jupiter|Io", 4, "most volcanic world known, squeezed by Jupiter's gravity"),
    ("Europa", "Jupiter|Europa", 4, "ice shell over a hidden salt ocean, a candidate for life"),
    ("Titan", "Saturn|Titan", 4, "moon with thick orange air and lakes of liquid methane"),
    ("Enceladus", "Saturn|Enceladus", 5, "tiny ice moon that sprays its ocean into space"),
    ("Miranda", "Uranus|Miranda", 4, "patchwork moon with a cliff around twenty kilometres high"),
    ("Triton", "Neptune|Triton", 4, "moon that orbits backwards, probably captured"),
    ("Pluto", "Pluto-Charon|Pluto", 4, "small world with a heart of nitrogen ice"),
    ("Cygnus X-1", "Cygnus X-1|Cygnus X-1 A", 60, "first black hole widely accepted, feeding on a giant blue star"),
    ("Sagittarius A*", "Sgr A*|Sagittarius A*", 40, "the giant black hole at the centre of our galaxy, four million Suns"),
    ("the Crab Pulsar", "Crab Pulsar", 30, "city sized dead star spinning thirty times a second, its birth was seen in the year 1054"),
    ("the Vela Pulsar", "Vela Pulsar", 30, "neutron star spinning eleven times a second"),
    ("Betelgeuse", "Betelgeuse", 4, "red supergiant that will one day explode"),
    ("Sirius B", "Sirius|Sirius B", 5, "white dwarf, the mass of a sun in the size of a planet"),
    ("TRAPPIST-1 e", "TRAPPIST-1|TRAPPIST-1 e", 4, "one of seven rocky worlds huddled around a dim red star"),
    ("Proxima b", "Proxima|Proxima b", 4, "nearest known planet outside our solar system"),
    ("Kepler-16 b", "Kepler-16|Kepler-16 b", 4, "a planet with two suns"),
    ("55 Cancri e", "Copernicus|Janssen", 4, "scorching super Earth whose year lasts eighteen hours"),
    ("the Orion Nebula", "M 42", 2, "nearest great nursery of stars"),
    ("the Ring Nebula", "M 57", 3, "last breath of a dying star"),
    ("the Andromeda Galaxy", "M 31", 3, "neighbour galaxy, on its way towards ours"),
    ("the Whirlpool Galaxy", "M 51", 3, "spiral galaxy caught up with a smaller companion"),
]


def spoken_out(name):
    """'ALF Cen A' -> 'alpha centauri a', the way people say it; None if it isn't such a name."""
    w = name.split()
    if len(w) < 2:
        return None
    i = 1 if w[1] in OF else 2 if len(w) > 2 and w[2] in OF else 0
    if not i:
        return None
    return " ".join([GREEK.get(re.sub(r"\d+$", "", w[0]), w[0]).title() if w[0][:3].isupper() else w[0]] + w[1:i] + [OF[w[i]].title()] + w[i + 1:])


def norm(t):
    t = " " + t.lower().replace("’", "'") + " "
    t = re.sub(r"\b(%s)\b" % "|".join(NUM), lambda m: NUM[m.group(1)], t)
    t = re.sub(r"[-_,.!?'\"():]+", " ", t)
    t = re.sub(r"\s+", " ", t)
    for a, b in SPOKEN:
        t = re.sub(a, b, t)
    t = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", t)
    return re.sub(r"\s+", " ", t).strip()


class Atlas:
    def __init__(self, game_dir, cache, log=print):
        pak = os.path.join(game_dir, "data", "catalogs", "Catalogs.pak")
        key = (6, os.path.getsize(pak), int(os.path.getmtime(pak)))
        self.names = None
        try:
            with open(cache, "rb") as f:
                k, self.names = pickle.load(f)
            if k != key:
                self.names = None
        except (OSError, ValueError, EOFError, pickle.UnpicklingError):
            pass
        if self.names is None:
            log("reading SpaceEngine's star catalogs (first run only)...")
            self.names = self._read(pak)
            with open(cache, "wb") as f:
                pickle.dump((key, self.names), f)
        for nm, sel, *_ in WONDERS:
            self.names[norm(nm)] = (nm, sel, 9)
        self.by_first = {}
        for k in self.names:
            self.by_first.setdefault(k[:1], []).append(k)
        with open(os.path.join(game_dir, "save", "places-def.cfg"), encoding="utf-8-sig", errors="replace") as f:
            self.places = re.findall(r'^Place\s+"([^"]+)"', f.read(), re.M)
        self.unseen, self.turn = [], {}

    @staticmethod
    def _read(pak):
        out = {}
        with zipfile.ZipFile(pak) as z:
            for n in z.namelist():
                if not n.endswith(".sc"):
                    continue
                text = re.sub(r"//.*", "", z.read(n).decode("utf-8-sig", "replace"))
                heads = [m for m in HEAD.finditer(text) if m.group(1) in KINDS]
                for i, m in enumerate(heads):
                    rank = KINDS[m.group(1)]
                    end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
                    par = PARENT.search(text, m.end(), min(end, m.end() + 600))
                    par = par.group(1).split("/")[0] if par else ""
                    al = m.group(2).split("/")
                    for a in al + [x for x in map(spoken_out, al) if x]:
                        k = norm(a)
                        r = rank - 3 * bool(DULL.match(a))
                        if k and len(k) > 1 and r > 0 and r > out.get(k, ("", "", 0))[2]:
                            # inside our solar system the parent is needed ("Jupiter|Io")
                            out[k] = (a, "%s|%s" % (par, al[0]) if par else al[0], r)
        return out

    def find(self, heard, close=0.84):
        """(name, what to select) or None. Every word heard should belong to the name."""
        k = norm(heard)
        for x in (k, re.sub(r"\b(system|galaxy|nebula|please|now|again|there)\b", "", k).strip()):
            if x in self.names:
                return self.names[x][:2]
        if len(k) < 4:
            return None
        num = re.findall(r"\d+", k)
        best, top = None, close
        for c in self.by_first.get(k[:1], []):          # speech recognition rarely gets the first letter wrong
            if abs(len(c) - len(k)) > 4 or re.findall(r"\d+", c) != num:
                continue
            m = difflib.SequenceMatcher(None, k, c, False)
            if m.quick_ratio() > top:
                r = m.ratio() + 0.004 * self.names[c][2]
                if r > top:
                    best, top = c, r
        return self.names[best][:2] if best else None

    def sort_of(self, heard):
        """'a black hole', 'somewhere with life' -> like surprise(), a different one each time."""
        t = heard.lower()
        for pat, wonders, places in SORTS:
            if re.search(pat, t):
                pick = [("wonder",) + w for w in WONDERS if w[0] in wonders] + [("place", p) for p in places if p in self.places]
                self.turn[pat] = self.turn.get(pat, -1) + 1
                return pick[self.turn[pat] % len(pick)] if pick else None
        return None

    def surprise(self):
        """A wonder or a scenic place, none twice until all were seen."""
        if not self.unseen:
            self.unseen = [("wonder",) + w for w in WONDERS] + [("place", p) for p in self.places if "Solar Eclipse" not in p]
            random.shuffle(self.unseen)
        return self.unseen.pop()

    def mentioned(self, heard):
        """A well known object named somewhere in a sentence."""
        w = norm(heard).split()
        for n in (3, 2, 1):
            for i in range(len(w) - n + 1):
                k = " ".join(w[i:i + n])
                if len(k) > 1 and k in self.names and self.names[k][2] >= 5:
                    return self.names[k][1].split("|")[-1]
        return None

    def why(self, name):
        return next((w[3] for w in WONDERS if norm(w[0]) == norm(name)), "")
