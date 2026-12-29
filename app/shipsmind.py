"""Ship's Mind: a ship for SpaceEngine that sees, talks, flies and remembers.

  shipsmind.py              wait for SpaceEngine and come alive
  shipsmind.py --text       type instead of talking, no voice
  shipsmind.py --feel       only the bass shakers: no voice, no AI
  shipsmind.py --list-mics
"""
import os
import queue
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import facts  # noqa: E402
import orders  # noqa: E402
import settings  # noqa: E402
import sky  # noqa: E402
from persona import ARRIVE, QUIET  # noqa: E402

THAT = re.compile(r"(?:to )?(?:it|that|this|there|over there|that (?:one|thing|place|planet|star|moon|object)|this (?:one|thing)|the selected (?:one|object)|what i selected)")
TAGS = {"LAND": ("land", None), "ORBIT": ("orbit", None), "CLOSER": ("closer", None), "FARTHER": ("farther", None), "UP": ("up", None),
        "STOP": ("stop", None), "BACK": ("back", None), "FAST": ("speed", "faster"), "SLOW": ("speed", "slower"),
        "STEADY": ("still", None), "MENUS": ("menus", None), "TIMEFAST": ("time", "faster"), "TIMESLOW": ("time", "slower"),
        "TIMENORMAL": ("time", "normal"), "SURPRISE": ("surprise", None)}


HELP = re.compile(r"\b(?:menus?|buttons?|controllers?|controls|joysticks?|thumbsticks?|toolbars?|triggers?|settings|how (?:do|can) (?:i|we))\b", re.I)
CONTROLS = ("\nHow the Captain works SpaceEngine with the Touch controllers: B on the right controller shows or hides the menus; right trigger selects what "
            "the ray points at and clicks in menus; X on the left flies to the selected object; left trigger flies forward; left thumbstick up or down changes "
            "the flight speed; right thumbstick left or right changes the speed of time, pressing it pauses time. The Captain can also just say: close the menus, "
            "faster, slower, stop, stop spinning.")
ORDER = re.compile(r"^(?:(?:can|could|will|would) you |please |now |okay,? |then )*(?:stop|turn|make|set|open|close|change|switch|put|fix|get|give|increase|decrease|lower|"
                   r"raise|disable|enable|zoom|go|fly|move|look|do|start|shut|play|show|hide|bring)\b", re.I)
CLAIM = re.compile(r"\bi(?:'ve| have|'m| am)? (?:just |now )?(?:stopp|turn|lock|clos|open|chang|switch|adjust|speed|increas|fix|disabl|enabl|set )|\bno more\b|"
                   r"\bwe(?:'re| are) (?:now |already )?(?:speeding|accelerating|picking up|cutting|moving|pushing|going|flying|turning)|\bis (?:now )?(?:closed|open|off|on|done)\b", re.I)


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    with open(os.path.join(ROOT, "shipsmind.log"), "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d ") + line + "\n")


def orders_words(t):
    return set(re.findall(r"[a-z0-9]{2,}", (t or "").lower()))


class Ship:
    """One thread that listens to orders, watches the flight and speaks."""
    def __init__(self, cfg, sky, atlas, helm, brain, voice, book, ears=None, library=None):
        self.library = library
        self.cfg, self.sky, self.atlas, self.helm = cfg, sky, atlas, helm
        self.brain, self.voice, self.book, self.ears = brain, voice, book, ears
        self.heard = queue.Queue()
        self.cut = threading.Event()              # the captain speaks: stop talking
        self.chatter = cfg.getfloat("ship", "chatter", fallback=4) * 60
        self.quiet_since = time.time()
        self.tour = False
        self.known = None                         # the place already talked about
        self.new, self.new_since = None, 0.0      # flown to by hand: talk when it holds still
        self.lately, self.ready = [], None        # last things said; facts read ahead of time
        self.looked = self.braked = 0.0
        self.running = True

    # ---- speaking -----------------------------------------------------------------
    def say(self, text):
        self.lately = (self.lately + [text])[-6:]
        log("%s: %s" % (self.cfg.get("ship", "name", fallback="Ship"), text))
        if self.voice:
            self.voice.say(text)

    def clip(self, kind):
        if self.voice:
            text = self.voice.clip(kind)
            self.lately = (self.lately + [text])[-6:]
            log("%s: %s" % (self.cfg.get("ship", "name", fallback="Ship"), text))

    def hush(self):
        """The captain starts to speak: be quiet, and read the sensors while they talk."""
        self.cut.set()
        if self.voice:
            self.voice.hush()
        if self.brain and not (self.ready and time.time() - self.ready[0] < 3):
            def read():
                f = self.facts()
                self.ready = (time.time(), f)
                self.brain.prime(f)
            threading.Thread(target=read, daemon=True).start()

    def facts(self, heard=""):
        try:
            text = facts.sensors(self.sky, self.atlas, self.helm.scale, self.library, self.helm.motion())[0]
        except Exception as e:
            log("sensor error: %r" % e)
            text = "SENSORS: disturbed, nothing certain."
        return self.book.recall(heard) + "\n" + text

    def look_up(self, heard=None):
        """True sentences for this question, or (without one) something new about where we are."""
        if not self.library:
            return ""
        got, v = [], self.sky.where()
        for r in (v and v["here"], self.sky.selected()):
            if r and r["name"]:
                names = (r["body"].names if r["body"] else []) + r["names"]
                got.append(self.library.fresh(names) if heard is None else self.library.about(names, heard))
                if heard is None:
                    break
        found = heard and self.atlas.mentioned(heard)
        if found:
            got.append(self.library.intro([found], 2))
        got = " ".join(dict.fromkeys(x for x in got if x))
        return "\nEncyclopedia, for this: " + got if got else ""

    def own_words(self, heard):
        """The microphone picked up the ship itself."""
        w = set(re.findall(r"[a-z']{3,}", heard.lower()))
        return len(w) > 2 and any(len(w & set(re.findall(r"[a-z']{3,}", x.lower()))) / len(w) > 0.7 for x in self.lately)

    # ---- orders ----------------------------------------------------------------------
    def go(self, where, then=None):
        """True if under way, None if the place is unknown."""
        h, name, sel, close = self.sky.here(), None, None, 0
        w = re.sub(r"^(?:over |back )?(?:to )?", "", where.strip().lower())
        if THAT.fullmatch(w):
            s = self.sky.selected()
            if not s or not s["name"] or (h and s["name"] == h["name"]):
                return None
            name = s["name"]
            sel = "%s|%s" % (s["in"], s["name"]) if s["in"] and s["kind"] == "body" else s["name"]
        else:
            bodies = self.sky.system(h) if h else []
            v = self.sky.where() if h else None
            b = orders.around(w, bodies, v and v["here"])
            if b:
                name, sel = b.name, self.sky.path(h, b)
            elif sky.NUMBER.fullmatch(where.strip().upper()):
                name = sel = where.strip().upper()
            else:
                got = self.atlas.find(w)
                if got:
                    name, sel = got
                else:
                    got = self.atlas.sort_of(w)
                    if not got:
                        return None
                    return self.wonder(got, then)
        ok = self.helm.fly_to(name, sel, close, then)
        log("(course: %s = %s%s)" % (name, sel, "" if ok else ", not found"))
        return True if ok else None

    def wonder(self, got, then=None):
        if got[0] == "place":
            log("(place: %s)" % got[1])
            self.helm.place(got[1])
            return True
        log("(course: %s)" % got[1])
        return True if self.helm.fly_to(got[1], got[2], got[3], then) else None

    def surprise(self):
        for _ in range(4):
            if self.wonder(self.atlas.surprise()):
                return True
        return None

    def act(self, action, arg, spoken=False):
        """Do it. True = done; a text = why not; None = not understood.
        spoken: the AI already says something fitting."""
        if action not in ("log", "show", "hide", "time"):
            self.tour = action == "tour"
        done = None
        if action in ("go", "orbit", "land") and arg:
            done, kind = self.go(arg, None if action == "go" else action), "aye"
        elif action == "land":
            done, kind = self.helm.land(), "land"
        elif action == "orbit":
            done, kind = self.helm.orbit(), "orbit"
        elif action in ("surprise", "tour"):
            done, kind = self.surprise(), "aye"
        elif action == "back":
            done, kind = (True if self.helm.go_back() else "there is nowhere to go back to"), "aye"
        elif action in ("closer", "farther"):
            done, kind = self.helm.distance(0.4 if action == "closer" else 2.5), "done"
        elif action == "up":
            done, kind = self.helm.up(), "done"
        elif action == "speed":
            was = self.helm.speed
            done = self.helm.cruise({"go": 1, "fast": 5, "faster": 5, "slower": 0.2}[arg])
            kind = "slower" if arg == "slower" else "faster" if was else "ahead"
        elif action == "still":
            self.clip("steady")
            done = self.helm.still()
            log("(spin: %s)" % done)
            done, kind, spoken = (True, "still", False) if done == "stopped" else (True, "locked", False) if done == "locked" else (done, "", spoken)
        elif action == "steer":
            done, kind = self.helm.steering(True), "steer"
        elif action == "menus":
            done, kind = self.helm.menus_off(), "menus"
        elif action == "stop":
            self.helm.stop()
            done, kind = True, "stop"
        elif action == "time":
            done, kind = self.helm.time(arg), "done"
        elif action in ("show", "hide"):
            done, kind = self.helm.show(arg, action == "show"), "done"
        elif action == "log" and arg:
            h = self.sky.here()
            self.book.note(arg, h["name"] if h else "")
            done, kind = True, "noted"
        if done is True and not spoken:
            self.clip(kind)
        return done if done is True or isinstance(done, str) else None

    def answer(self, heard):
        self.cut.clear()
        if self.voice:
            self.voice.stop.clear()
        action, arg = orders.parse(heard)
        extra = ""
        if action:
            done = self.act(action, arg)
            self.ready = None                 # what was read before the order is no longer true
            if done is True:
                return
            if isinstance(done, str):
                extra = " (You can't do that: %s. Tell the Captain, no tag.)" % done
        order = not extra and bool(ORDER.match(heard.strip()))
        hint = " (If this is an order that none of your tags can do, say plainly that you can't.)" if order else ""
        t0, spoke, acted = time.time(), [], False
        if self.voice:
            def think():                                      # only when the answer takes long
                if not spoke and not self.cut.is_set() and not self.voice.busy.is_set():
                    self.clip("think")
            timer = threading.Timer(1.6, think)
            timer.start()
        fresh = self.ready and time.time() - self.ready[0] < 25
        f = self.ready[1] if fresh else self.facts(heard)
        self.ready = None
        help_ = CONTROLS if HELP.search(heard) else ""
        for kind, a, *rest in self.brain.talk(f + self.look_up(heard) + help_, heard + extra + hint, stop=self.cut):
            if kind == "say":
                if order and not acted and CLAIM.search(a):          # she only thinks she did it
                    log("(claimed without doing it: %s)" % a)
                    if not spoke:
                        a = "I can't do that one, Captain."
                        spoke.append(a)
                        self.say(a)
                    break
                if not spoke:
                    log("(words after %.1fs)" % (time.time() - t0))
                spoke.append(a)
                self.say(a)
            elif not extra:
                acted = True
                done = self._tag(a, rest[0])
                if done is None and a == "GO" and not (orders_words(rest[0]) & orders_words(heard)):
                    done = self.act("surprise", None, True)       # she made the place up: go somewhere real
                if done is not True:
                    spoke.append("")
                    self.say(("I'm afraid not: %s." % done) if isinstance(done, str) else
                             "I can't find %s in my charts." % rest[0] if rest[0] else "I can't do that here.")
                    break
        if not spoke and not self.cut.is_set():
            self.say("Forgive me, my mind wandered. Say that again?")

    def _tag(self, tag, arg):
        if tag == "GO":
            return self.act("go", arg, True) if arg else None
        if tag == "LOG":
            return self.act("log", arg, True) if arg else True
        return self.act(*TAGS[tag], True)

    # ---- by itself -------------------------------------------------------------------
    def remark(self, why):
        self.cut.clear()
        if self.voice:
            self.voice.stop.clear()
        for kind, a, *_ in self.brain.talk(self.facts() + self.look_up(), why, note=True, stop=self.cut):
            if kind == "say":
                self.say(a)

    def arrived(self, extra=""):
        v = self.sky.where()
        if not v:
            return
        h, b = v["here"], v["here"]["body"]
        name = b.name if b else h["name"]
        spoken = "an unnamed %s nobody ever charted" % (b.what() if b else h["kind"]) if sky.NUMBER.match(name) or sky.bare(name) else name
        landed = v["landed"]
        if not name or self.known == (name, landed):
            return
        self.known = (name, landed)
        before = self.book.times(name)
        self.book.visit(name, b.what() if b else h["kind"], b.life if b else None, landed)
        feel = {"neutron star": " You feel its spin beating through the hull.", "black hole": " You feel it growl deep in the hull."
                }.get(b.compact if b else None, "")
        self.remark(ARRIVE.format(landed=" and landed: you stand on the ground and look at the horizon" if landed else
                                 ": you see it through the window, %s away" % facts.sky.say_km(v["alt"] if b else v["dist"]), name=spoken, why=feel + extra + (
            " You have been here before." if before and not landed else "")))

    def by_hand(self, now):
        """The captain flew somewhere without asking."""
        if now - self.looked < 0.8:
            return
        self.looked = now
        v = self.sky.where()
        b = v and v["here"]["body"]
        if not b or not b.name or b.kind in ("asteroid", "comet") or v["dist"] is None or v["dist"] > 25 * b.radius:
            self.new = None
            return
        key = (b.name, v["landed"])
        if self.known and key[0] == self.known[0] and not key[1]:
            if self.known[1]:
                self.known = key                             # took off again: nothing to say
            return
        if key == self.known:
            return
        if key != self.new:
            self.new, self.new_since = key, now
        elif now - self.new_since > 4:
            self.new = None
            self.arrived()

    def step(self):
        """One round; returns after at most a tenth of a second when nothing happens."""
        try:
            text = self.heard.get(timeout=0.1)
            self.answer(text)
            self.quiet_since = time.time()
            return
        except queue.Empty:
            pass
        now, talking = time.time(), bool(self.voice and self.voice.busy.is_set())
        event = self.helm.poll()
        if self.helm.speed and now - self.braked > 0.25:
            self.braked = now
            if self.helm.brake():
                self.clip("brake")
                self.quiet_since = now
                return
        if event == "night":
            self.clip("dawn")
        elif event == "arrived":
            self.arrived()
        elif event and event.startswith("arrived, but"):
            self.arrived(" The Captain asked to land, but you can't: %s. Say that first." % event.split(": ", 1)[1])
        elif event == "sunrise":
            self.arrived(" You let time run through the night and the sun has just risen.")
        elif event == "no sunrise":
            self.arrived(" The sun does not rise here.")
        elif talking or self.helm.flying() or self.helm.dawn or (self.ears and self.ears.talking.is_set()):
            self.quiet_since = now
            return
        elif self.tour and now - self.quiet_since > 20:
            self.surprise()
        elif self.chatter and now - self.quiet_since > self.chatter and not self.tour:
            self.remark(QUIET)
        else:
            return self.by_hand(now)
        self.quiet_since = time.time()

    def loop(self):
        while self.running:
            try:
                self.step()
            except Exception as e:
                log("error: %r" % e)
                time.sleep(0.5)


def connect(cfg, atlas, idle=None):
    """(sky, helm) as soon as SpaceEngine runs. idle: called while waiting."""
    from helm import Helm
    from sky import Sky
    told = False
    while True:
        try:
            s = Sky()
            if s.look():
                return s, Helm(cfg, s, atlas, log)
            s.p.close()
            why = "SpaceEngine is still loading..."
        except ProcessLookupError:
            why = "waiting for SpaceEngine..."
        except LookupError as e:
            why = "%s. Ship's Mind has to be updated for this version." % e
        if why != told:
            log(why)
            told = why
        for _ in range(15):
            if idle:
                idle()
            time.sleep(0.1)


def main():
    cfg = settings.load(sys.argv[sys.argv.index("--config") + 1] if "--config" in sys.argv else None)
    os.environ["HF_HUB_OFFLINE"] = "1"
    if "--list-mics" in sys.argv:
        import sounddevice as sd
        for i, m in enumerate(sd.query_devices()):
            if m["max_input_channels"] > 0:
                print("%3d  %s" % (i, m["name"]))
        return
    from feel import Feel
    feel = Feel(cfg)
    typed, only = "--text" in sys.argv, "--feel" in sys.argv
    brain = voice = ears = None
    if not only:
        from brain import Brain
        from logbook import Logbook
        brain = Brain(cfg, cfg.get("ship", "name", fallback="Iris"), log, os.path.join(ROOT, "data", "llm-server.log"))
        warm = threading.Thread(target=brain.prime, args=("SENSORS: starting up.",), daemon=True)
        warm.start()
        if not typed:
            from voice import Voice
            voice = Voice(cfg, os.path.join(ROOT, "voices"), cfg.get("ship", "voice", fallback="iris").strip(), log)
            if cfg.getboolean("listen", "enabled", fallback=True):
                from ears import Ears
                ears = Ears(cfg, cfg.get("paths", "whisper"), log)
                ears.hint = ("Iris, take me to Saturn, Titan, Enceladus, Europa, Io, TRAPPIST-1 e, Proxima b, Betelgeuse, Cygnus X-1, "
                             "Sagittarius A*, the Crab Pulsar, Andromeda. Captain's log.")
                ears.is_order = lambda t: orders.parse(t)[0] in ("stop", "land", "closer", "farther", "back", "time", "up", "speed", "still", "menus", "steer",
                                                                          "surprise")
                ears.load()
                ears.start()
        warm.join()
    ship = None

    def idle():
        """Without the game she can't do much, but she must not seem deaf."""
        while ears and not ears.out.empty():
            heard, secs = ears.out.get()
            log("You: %s  [heard in %.1fs]" % (heard, secs))
            if not voice.busy.is_set():
                voice.stop.clear()
                log("(answered: %s)" % voice.clip("waiting"))

    atlas = library = None
    while True:
        import sky as sky_module
        if atlas is None:
            from atlas import Atlas
            s0, _ = connect(cfg, None, idle)
            game = os.path.dirname(os.path.dirname(s0.p.path))
            atlas = Atlas(game, os.path.join(ROOT, "data", "atlas.bin"), log)
            from library import Library
            library = Library(game)
        s, helm = connect(cfg, atlas, idle)
        log("connected to SpaceEngine")
        if brain:
            ship = Ship(cfg, s, atlas, helm, brain, voice, Logbook(os.path.join(ROOT, "data"), os.path.join(ROOT, "captains-log.md")), ears, library)
            if ears and cfg.getboolean("listen", "interrupt", fallback=True):
                ears.on_speech = ship.hush
            threading.Thread(target=ship.loop, daemon=True).start()
            if typed:
                def keys(ship=ship):
                    for line in sys.stdin:
                        if line.strip():
                            ship.heard.put(line.strip())
                threading.Thread(target=keys, daemon=True).start()
            log("ready. Talk to me, Captain." if ears else "ready")
        checked = 0
        while True:
            t = time.time()
            feel.update(s.look(), helm.scale, dawn=bool(helm.dawn), landing=helm.then == "landed")
            if ears and ship:
                if ears.on_speech is None and voice:
                    (ears.paused.set if voice.busy.is_set() else ears.paused.clear)()
                while not ears.out.empty():
                    heard, secs = ears.out.get()
                    if ship.own_words(heard):
                        log("(heard myself: %s) - use headphones, or set interrupt = 0" % heard)
                        continue
                    log("You: %s  [heard in %.1fs]" % (heard, secs))
                    ship.hush()
                    ship.heard.put(heard)
            if t - checked > 1:
                checked = t
                if not s.p.alive():
                    break
            time.sleep(max(0.002, 1 / 30 - (time.time() - t)))
        log("SpaceEngine closed")
        feel.update(None)
        s.p.close()
        if ship:
            ship.running = False
            if voice:
                voice.hush()
        ship = None


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
