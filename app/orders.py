"""Plain orders are understood here at once, without the AI: 'take me to Saturn',
'land', 'stop', 'faster'. Anything else gets (None, None) and goes to the AI."""
import re

GO = re.compile(r"\b(?:take (?:me|us)(?: back)?(?: to)?|(?:go|fly|travel|head|jump|warp|get|bring (?:me|us)|move|steer|navigate)(?: back| over| out)? (?:to|towards?|for|into)|"
                r"set (?:a )?course (?:for|to)|(?:let'?s|let us|i want to|i'?d like to|can we|could we|we should) (?:go |fly )?(?:visit|see|to)|"
                r"show (?:me|us)|visit|next stop|destination|^see)\s+(.+)", re.I)
TAIL = re.compile(r"[\s,.!?]*(?:\b(?:please|now|then|instead|again|for me|right away|if you can|captain|ship|okay|ok|up close|from close up)\b[\s,.!?]*)+$", re.I)
SHOW = {"orbit": "Orbits", "label": "Labels", "name": "Labels", "constellation": "Constellations", "grid": "Grids", "cloud": "Clouds",
        "atmosphere": "Atmospheres"}
POLITE = re.compile(r"^(?:(?:hey|okay|ok|so|well|now|right|alright|please|computer|ship|iris|and|then|yes|yeah|can you|could you|would you|will you|"
                    r"let'?s|i want (?:you )?to|i'?d like (?:you )?to)\b[\s,.!?]*)+", re.I)


def parse(text):
    """(action, argument)"""
    t = text.strip().lower().replace("’", "'")
    core = TAIL.sub("", POLITE.sub("", t)).strip(" ,.!?")
    words = len(core.split())
    if re.fullmatch(r"(?:stop|halt|wait|hold|freeze|cancel|abort|all stop|full stop|brake)(?: (?:here|it|that|there|moving|flying|orbiting|the ship|the tour|the flight|everything|position))?", core):
        return "stop", None
    if re.search(r"\b(?:unlock|free|release|give me back|turn on) (?:the |my )?(?:steering|controls?|controllers?|rotation)\b|\blet me (?:turn|steer)\b", core):
        return "steer", None
    if words <= 12 and not re.match(r"(?:what|which|how (?:fast|long|much)|does|do|did|is (?:it|this|that|the)|why (?:does|do|is (?:it|the|this|that)))\b", core) and \
            re.search(r"\b(?:spin(?:s|ning)?|rotat(?:e|es|ing|ion)|turning around|tumbling)\b", core) and \
            (re.search(r"\b(?:stop|still|no more|keeps?|always|i'?m|am i|we'?re|are we|camera|view|don'?t|end|kill|cancel|quit|without)\b", core) or words == 1):
        return "still", None
    if words <= 9 and re.search(r"\b(?:close|hide|remove|dismiss|exit|clear|get rid of|turn off)\b.*\b(?:menus?|windows?|panels?|dialogs?|interface|toolbars?|ui|hud)\b", core):
        return "menus", None
    if words <= 9:
        if re.fullmatch(r"(?:(?:go|fly|move|even|much|a (?:lot|bit|little)|way|let'?s go|but|speed) )*(?:faster|quicker|speed up|really fast|very fast|super fast|fast|full speed(?: ahead)?|"
                        r"(?:more|maximum|max|top) speed|accelerate|step on it|floor it|punch it|hit it)(?: (?:faster|and faster|more|again|very fast|really fast))*", re.sub(r"[,.]", "", core)):
            return "speed", "faster"
        if re.fullmatch(r"(?:(?:go|fly|move|a (?:lot|bit|little)|much|too fast) )*(?:slower|slow down|slow|less speed|not so fast|too fast)(?: (?:a (?:bit|little)|please))*", re.sub(r"[,.]", "", core)):
            return "speed", "slower"
        if re.fullmatch(r"(?:(?:just|keep) )?(?:fly|flying|go|move)(?: (?:forward|forwards|ahead|straight|straight ahead|on|around|through space))+|(?:just )?(?:fly|start flying|full ahead|forward|engage)|"
                        r"(?:just )?fly (?:let'?s )?(?:fly )?(?:very |really |super )*fast", re.sub(r"[,.]", "", core)):
            return "speed", "fast" if core.endswith("fast") else "go"
        if re.fullmatch(r"(?:just )?(?:(?:go|fly|take (?:me|us)|bring (?:me|us)|travel|jump|navigate|show (?:me|us)) )?(?:to )?(?:somewhere(?: else| nice| far(?: away)?)?|someplace(?: else)?|some ?where different|"
                        r"another (?:place|world|planet|star|system)|a (?:different|new|random) (?:place|world|planet|star|system)|the next (?:place|stop|destination)|elsewhere)", core):
            return "surprise", None
        if re.search(r"\b(?:freeze|pause|stop) (?:the )?time\b", core):
            return "time", "stop"
        if re.search(r"\b(?:normal (?:time|speed)|real ?time|time (?:to|back to) normal|(?:resume|start|continue) (?:the )?time|unfreeze)\b", core):
            return "time", "normal"
        if re.search(r"\b(?:reverse|rewind|turn back) (?:the )?time\b|\btime backwards?\b", core):
            return "time", "back"
        if re.search(r"\b(?:today|present (?:day|time)|current (?:time|date))\b", core) and re.search(r"\b(?:back to|go to|return|set)\b", core):
            return "time", "now"
        if re.search(r"\b(?:speed (?:up )?(?:the )?time|speed up time|time faster|faster time|accelerate time|fast forward)\b", core):
            return "time", "faster"
        if re.search(r"\bslow(?:er)?(?: down)? (?:the )?time\b|\btime slower\b", core):
            return "time", "slower"
        m = re.match(r"(show|hide|turn on|turn off|switch on|switch off|remove)(?: me| us)?(?: all)?(?: the)? (\w+?)s?(?: (?:lines|names|paths))?$", core)
        if m and m.group(2) in SHOW:
            return ("show" if m.group(1) in ("show", "turn on", "switch on") else "hide"), SHOW[m.group(2)]
        if re.search(r"\b(?:surprise (?:me|us)|somewhere (?:new|interesting|random|amazing|beautiful|cool)|(?:you|your) (?:choose|pick|choice)|anywhere)\b", core):
            return "surprise", None
    if words <= 12 and re.search(r"\b(?:give|start|take|begin|show)\b.*\btour\b|^(?:a )?(?:grand )?tour\b", core):
        return "tour", None
    m = re.match(r"(?:captain'?s log|log entry|(?:make a )?note(?: this| that)?|(?:add|write|put)(?: this| that)? (?:to|in) (?:the|my) log|remember(?: this| that)?)\b[\s,.:]*(.+)", t)
    if m and len(m.group(1).split()) >= 2 and not re.match(r"(?:when|the time|how|what|where|who)\b", m.group(1)):
        return "log", text.strip()[-len(m.group(1)):].strip()
    m = re.fullmatch(r"(?:touch down|land|set (?:it|us|her) down|take (?:me|us) down|go down|landing)(?: (?:on|at|there|here|the surface)?(?: the)? ?(.*))?", core)
    if m:
        w = (m.group(1) or "").strip()
        return ("land", None) if w in ("", "surface", "it", "that", "here", "there", "this", "planet", "ground", "down", "this planet",
                                       "that planet", "this moon", "to the surface", "surface of it") else ("land", w)
    m = re.fullmatch(r"(?:go |fly |start )?(?:into |in )?(?:an? )?orbit(?:ing)?(?: around)?(?: (.*))?", core)
    if m and words <= 6:
        w = (m.group(1) or "").strip()
        return ("orbit", None) if w in ("", "it", "this", "that", "here", "planet", "the planet", "this planet") else ("orbit", w)
    if re.fullmatch(r"(?:(?:go|get|move|fly|bring us|take us|take me|come) )?(?:a (?:bit|little) |even |much )?(?:closer|nearer|in close|close in)(?: to it| in)?", core):
        return "closer", None
    if re.fullmatch(r"(?:(?:go|get|move|fly|back|pull|bring us|take us|zoom) )?(?:a (?:bit|little) |even |much )?(?:further|farther|away|back up|back off|back out|off|out)(?: away| out| back| a (?:bit|little))?", core) and words >= 1 and core not in ("off", "out"):
        return "farther", None
    if re.fullmatch(r"(?:take ?off|lift ?off|launch|(?:go|take us|take me|bring us|fly|back) (?:back )?(?:up|to (?:orbit|space))|leave(?: the)?(?: surface| planet| this place)?|get (?:us|me) out of here)", core):
        return "up", None
    if re.fullmatch(r"(?:(?:go|take (?:me|us)|fly|get) )?(?:back|to where we were|to the last place|to the previous (?:place|planet|one))|(?:go |fly )?back (?:to where we were|there)", core):
        return "back", None
    m = re.fullmatch(r"(?:(?:go|take (?:me|us)|fly|bring (?:me|us)|get (?:me|us)) )?(?:back )?home", core)
    if m:
        return "go", "earth"
    if re.match(r"(?:somewhere|something|some place|a place|a planet|a world) (?:with|that|where)\b", core):
        return "go", core
    m = GO.search(core)
    if m and not re.match(r"(?:why|how|what|when|who|did|do|does|have|is|are|if)\b", core):
        w = TAIL.sub("", m.group(1)).strip(" ,.!?")
        w = re.sub(r"\b(?:and|then) (?:land|touch down)(?: on it| there| on the surface)?$", "", w).strip(" ,")
        land = w != TAIL.sub("", m.group(1)).strip(" ,.!?")
        w = re.sub(r"^the surface of ", "", w)
        return ("land" if land or "the surface of " in m.group(1) else "go"), w
    return None, None


ORDINAL = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "sixth": 5, "seventh": 6, "eighth": 7, "ninth": 8, "tenth": 9,
           "innermost": 0, "closest": 0, "nearest": 0, "last": -1, "outermost": -1, "furthest": -1, "farthest": -1}


def around(text, bodies, here):
    """'its biggest moon', 'the third planet', 'the next planet', 'planet c', 'the star' -> a body of this system."""
    t = re.sub(r"[^\w\s'-]", " ", text.lower())
    me = here["body"] if here else None
    if not bodies or not me:
        return None
    by = {b.index: b for b in bodies}
    main = max((b for b in bodies if b.kind == "star"), key=lambda b: b.mass, default=None)
    planets = [b for b in bodies if b.kind == "planet" and b.name]
    for b in bodies:                                       # by its own name
        if any(t == n.lower() or t == "the " + n.lower() for n in b.names):
            return b
    m = re.fullmatch(r"(?:the )?planet ([b-z])", t.strip())
    if m:
        return next((b for b in planets if b.name.lower().endswith(" " + m.group(1))), None)
    if re.search(r"\b(?:its|the|this|that|our|local|nearest|central|main|system'?s) (?:\w+ )?(?:star|sun)\b", t):
        return main
    if re.search(r"\bmoons?\b", t):
        host = me if me.kind in ("planet", "dwarf planet") else by.get(me.parent)
        ids = {host.index} if host else set()
        if host and by.get(host.parent) and by[host.parent].kind == "barycenter":
            ids.add(host.parent)
        moons = [b for b in bodies if b.parent in ids and b.kind in ("moon", "dwarf moon") and b.name and b is not me and b.index != me.index]
        if not moons:
            return None
        if re.search(r"smallest|tiniest", t):
            return min(moons, key=lambda b: b.radius)
        for w, i in ORDINAL.items():
            if w in t and i < len(moons):
                return moons[i]
        return max(moons, key=lambda b: b.radius)
    if re.search(r"\bplanets?\b", t) and planets:
        ids = [b.index for b in planets]
        at = ids.index(me.index) if me.index in ids else ids.index(me.parent) if me.parent in ids else None
        if re.search(r"\bnext\b", t):
            return planets[(at + 1) % len(planets) if at is not None else 0]
        if re.search(r"\bprevious\b", t) and at is not None:
            return planets[at - 1]
        if re.search(r"biggest|largest", t):
            return max(planets, key=lambda b: b.radius)
        if re.search(r"smallest", t):
            return min(planets, key=lambda b: b.radius)
        if re.search(r"hottest", t):
            return max(planets, key=lambda b: b.temp)
        if re.search(r"coldest", t):
            return min(planets, key=lambda b: b.temp)
        for w, i in ORDINAL.items():
            if re.search(r"\b%s\b" % w, t) and i < len(planets):
                return planets[i]
        if at is None or me.kind != "planet":
            p = by.get(me.parent)
            return p if p and p.kind == "planet" else None
    if re.search(r"\blife\b|\balive\b", t):
        return next((b for b in bodies if b.life and b.index != me.index), None)
    return None
