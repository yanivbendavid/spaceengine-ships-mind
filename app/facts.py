"""Turns the sensors into sentences a small AI can't misread."""
import sky


def num(x):
    if x >= 1e6:
        return "%.3g million" % (x / 1e6)
    if x >= 100:
        return "{:,}".format(int(round(x, -max(0, len(str(int(x))) - 3))))
    return "%.2g" % x if x < 10 else "%.0f" % x


def celsius(k):
    c = k - 273.15
    return "%s%s degrees Celsius" % ("minus " if c < -0.5 else "", num(abs(c)) if abs(c) >= 1 else "0")


def length(days):
    s = days * 86400
    for size, unit in ((86400 * 2, "days"), (5400, "hours"), (90, "minutes"), (1, "seconds")):
        if s >= size:
            return "%s %s" % (num(s / {"days": 86400, "hours": 3600, "minutes": 60, "seconds": 1}[unit]), unit)
    return "%.3g milliseconds" % (s * 1000)


def light(km):
    s = km / 299792.458
    for size, unit in ((3.156e7, "years"), (86400, "days"), (3600, "hours"), (60, "minutes"), (0, "seconds")):
        if s >= size * 1.0:
            return "%s %s" % (num(s / (size or 1)), unit)


def outside(b):
    """What would happen to someone without a suit. Worked out here, so the AI can't get it wrong."""
    t, p = b.temp - 273.15, b.pressure
    if b.gas:
        return "you would fall for hours into ever thicker, hotter clouds and be crushed; there is nothing to stand on"
    if p < 0.06:
        return ("there is %s, so you would pass out within about fifteen seconds and be dead in two minutes; a vacuum takes heat away "
                "slowly, so you would not freeze at once" % ("no air" if p < 1e-4 else "almost no air"))
    heat = ("you would burn to death at once" if t > 150 else "the heat would kill you in minutes" if t > 60 else
            "you would freeze solid quickly in this dense cold air" if t < -90 else "you would freeze to death in minutes" if t < -30 else "")
    air = "the pressure alone would crush your lungs" if p > 20 else ""
    if b.name == "Earth":
        return "you would be home, and fine"
    breathe = "" if heat or air else ("the temperature is bearable, but nobody knows if the air can be breathed" if b.life else
                                      "the temperature is bearable, but the air has no free oxygen to breathe")
    return "; ".join(x for x in (heat, air, breathe) if x)


def body(b, by=None):
    out = ["%s is a %s" % (b.name, b.what())]
    par = by.get(b.parent) if by else None
    if par and par.name and par.kind != "barycenter" and b.kind != "planet":
        out[0] += " of " + par.name if "moon" in b.kind else " orbiting " + par.name
    if b.kind == "star":
        suns = b.mass * 3.0035e-6
        out.append("mass %s times the Sun" % num(suns))
        if b.compact == "black hole":
            out.append("event horizon %s kilometres in radius" % num(b.radius))
        elif b.compact == "neutron star":
            out.append("only about %s kilometres across" % num(b.radius * 2))
            if 0 < b.day < 1e-3:
                out.append("it spins %s times a second" % num(1 / (b.day * 86400)))
        else:
            out.append("%s times as wide as the Sun" % num(b.radius / 696000))
            out.append("surface %s degrees" % num(b.temp))
        return ", ".join(out) + "."
    out.append("%s times as wide as Earth" % num(b.radius / 6371))
    if b.gravity:
        out.append("gravity %s percent of Earth's" % num(100 * b.gravity / 9.81))
    if b.gas:
        out.append("no solid surface, cloud tops at %s" % celsius(b.temp))
    else:
        out.append("ground temperature about %s" % celsius(b.temp))
        p = b.pressure
        out.append("no air worth mentioning" if p < 1e-4 else "very thin air, %s percent of Earth's pressure" % num(p * 100) if p < 0.1
                   else "air pressure %s times Earth's" % num(p))
        if b.water:
            out.append({"dry": "no open water or other liquid"}.get(b.water, "surface " + b.water))
    if b.wind > 20:
        out.append("winds of %s kilometres an hour" % num(b.wind * 3.6))
    if b.volcanic >= 1:
        out.append("active volcanoes")
    if b.day:
        out.append("one turn takes %s" % length(b.day))
    out[-1] += ". Outside without a suit: " + outside(b)
    if b.life:
        out.append("LIFE: %s" % b.life)
    elif not b.gas:
        out.append("no known life")
    return ", ".join(out) + "."


def label(b):
    return "number %s" % b.name if sky.bare(b.name) else b.name


def windows(v, ahead):
    """What can be seen, so the ship never argues with the captain's eyes."""
    out = []
    for wide, b, d in v.get("near", [])[:4]:
        if wide > 0.4 and b.name:
            out.append("%s (%s, %s away, %s)" % (label(b), b.what(), sky.say_km(d - b.radius).replace("times the distance from Earth to the Sun", "Earth-Sun distances"), "fills the view" if wide > 70 else "huge" if wide > 30 else
                                                "large" if wide > 8 else "small" if wide > 2 else "a tiny disc"))
    return "In the windows, biggest first: %s." % "; ".join(out) if out else "Nothing near enough to be more than a point of light."


def sensors(s, atlas=None, scale=1.0, library=None, motion=""):
    """The text for the AI. s: a Sky."""
    v = s.where()
    if not v:
        return "SENSORS: we are in open space, nothing near.", None
    h, b, out = v["here"], v["here"]["body"], []
    bodies = s.system(h) if h.get("sys") else []
    by = {x.index: x for x in bodies}
    name = b.name if b else h["name"]
    unnamed = bool(sky.NUMBER.match(h["name"]) or b and sky.bare(b.name) or sky.NUMBER.match(h["in"]))
    near = v.get("near", [])
    lost = b and not v["landed"] and near and near[0][0] < 0.02 and not b.compact
    if lost:
        out.append("We are in open space. We left %s behind, it is %s away and can't be seen any more. Nothing is close." % (
            "an unnamed %s" % b.what() if unnamed else name, sky.say_km(v["dist"])))
    elif not b:
        if unnamed:
            name = "an uncharted %s without a name" % h["kind"]
        out.append("We are near %s, a %s, %s away." % (name or "nothing", h["kind"], sky.say_km(v["dist"])))
    else:
        alt = v["alt"]
        if v["landed"]:
            up = s.sun_height(h, v["offset"])
            out.append("We have landed on %s%s." % (name, "" if up is None else ", it is %s" % (
                "night" if up < -6 else "dusk or dawn" if up < 3 else "day, the sun is %d degrees above the horizon" % up)))
        else:
            out.append("We are at %s, %s from its %s." % (name, sky.say_km(alt), "centre region" if b.compact else "clouds" if b.gas else "surface"))
        text = body(b, by)
        if unnamed:
            text = "It has no name, nobody ever charted it; in this system it is just number %s. " % name + text
        out.append(text)
        out.append(windows(v, None))
        moons = [x.name for x in bodies if x.parent == b.index and "moon" in x.kind and x.name]
        if b.kind in ("planet", "dwarf planet") and moons:
            out.append("It has %d %s%s." % (len(moons), "moon" if len(moons) == 1 else "moons",
                                           ", among them " + ", ".join(moons[:4]) if len(moons) > 1 else ", " + moons[0]))
        stars = [x for x in bodies if x.kind == "star"]
        planets = [x for x in bodies if x.kind == "planet"]
        if stars and b.kind != "star":
            out.append("The sun here: %s, a %s." % (stars[0].name, stars[0].what()))
        elif len(stars) > 1:
            out.append("Other stars in this system: %s." % ", ".join("%s (%s)" % (x.name, x.what()) for x in stars if x.name != b.name)[:200])
        if planets:
            out.append("Planets here: %s." % ", ".join("%s (%s)" % (x.name, x.bulk or "?") for x in planets[:10]))
        alive = [x.name for x in bodies if x.life and x.name != b.name]
        out.append("Life elsewhere in this system: %s." % ", ".join(alive[:5]) if alive else "No other life in this system." if bodies else "")
    far = s.from_earth()
    if far and far > sky.LY_KM * 0.5:
        out.append("Earth is %s away; the light from there that reaches us now left %s ago." % (sky.say_km(far), light(far)))
    elif far and name != "Earth" and far > 1e6:
        out.append("We are in the home solar system. The Sun is %s away, its light takes %s to get here; from here Earth is a bright dot close to it, about the same distance." % (sky.say_km(far), light(far))
                   if far > 5e8 else "We are in the home solar system.")
    sel = s.selected()
    if sel and sel["name"] and sel["name"] != name:
        sb = sel["body"]
        out.append("Selected by the Captain (what 'that' means): %s" % (body(sb, by) if sb else "%s, a %s." % (sel["name"], sel["kind"])))
    if motion:
        out.append(motion)
    if abs(scale) > 1.5 or scale < 0:
        out.append("Time is running %s %s times faster than normal." % ("BACKWARDS," if scale < 0 else "", num(abs(scale))))
    why = library.intro(b.names if b else h["names"]) if library else ""
    why = why or (atlas.why(name) if atlas else "")
    if why:
        out.append("Encyclopedia: %s" % why)
    return "SENSORS: " + " ".join(x for x in out if x), v
