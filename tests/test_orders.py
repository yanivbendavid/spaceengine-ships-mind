"""What is understood without the AI. No game needed."""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app")); sys.stdout.reconfigure(encoding="utf-8")
import atlas, orders
A = atlas.Atlas(os.environ.get("SPACEENGINE", r"D:\SteamLibrary\steamapps\common\SpaceEngine"), os.path.join(ROOT, "data", "atlas.bin"))
bad = 0
for said, want in [("Take me to Saturn.", ("go", "saturn")), ("Let's go to the Crab Pulsar, please.", ("go", "the crab pulsar")),
                   ("Stop.", ("stop", None)), ("Okay, stop here.", ("stop", None)), ("Land.", ("land", None)), ("Can you land on Titan?", ("land", "titan")),
                   ("Fly to Mars and land.", ("land", "mars")), ("Take us down to the surface", ("land", None)), ("Orbit it", ("orbit", None)),
                   ("Go into orbit around Jupiter", ("orbit", "jupiter")), ("A bit closer", ("closer", None)), ("Get closer.", ("closer", None)),
                   ("Back off a little", ("farther", None)), ("Take off", ("up", None)), ("Go back.", ("back", None)), ("Take me home.", ("go", "earth")),
                   ("Surprise me!", ("surprise", None)), ("Take me somewhere beautiful.", ("surprise", None)), ("Give me a grand tour", ("tour", None)),
                   ("Speed up time", ("time", "faster")), ("Freeze time", ("time", "stop")), ("Back to normal time", ("time", "normal")),
                   ("Show me the orbits", ("show", "Orbits")), ("Hide the labels.", ("hide", "Labels")), ("Show me a black hole", ("go", "a black hole")),
                   ("Captain's log: this place gives me the creeps.", ("log", "this place gives me the creeps.")),
                   ("I want to see its biggest moon", ("go", "its biggest moon")), ("Take me to that", ("go", "that")),
                   ("Somewhere with life, please", ("go", "somewhere with life")), ("Take me somewhere with life", ("go", "somewhere with life")), ("What is that?", (None, None)), ("How long would it take to go to Mars?", (None, None)), ("Is there life here?", (None, None)),
                   ("Why did we stop?", (None, None)), ("Do you remember when we saw Titan?", (None, None)), ("Tell me about black holes", (None, None)),
                   ("What did we see yesterday?", (None, None)), ("It's beautiful out here.", (None, None)), ("Are you afraid of dying?", (None, None))]:
    got = orders.parse(said)
    if got != want:
        bad += 1; print("FAIL", said, "->", got, "wanted", want)
for said, want in [("alpha centauri", "ALF Cen"), ("tau ceti", "Tau Cet"), ("epsilon eridani", "Ran"), ("proxima centauri b", None), ("proxima centauri", "Proxima Cen"),
                   ("trappist one e", "TRAPPIST-1|TRAPPIST-1 e"), ("the crab pulsar", "Crab Pulsar"), ("io", "Jupiter|Io"), ("uy scuti", None),
                   ("55 cancri e", "Copernicus|Janssen"), ("halley", "Halley"), ("a banana", None), ("that", None), ("the kitchen", None), ("vega", None)]:
    got = A.find(said)
    print("%-22s -> %s" % (said, got))
    if want and (not got or not got[1].endswith(want)):
        bad += 1; print("FAIL wanted", want)
for s in ("a black hole", "somewhere with life", "a black hole", "a planet with two suns"): print(s, "->", A.sort_of(s)[:2])
print("failed:", bad)
