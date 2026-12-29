"""Quality and speed of the answers, no game needed. --8b for the bigger model."""
import configparser, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app")); sys.stdout.reconfigure(encoding="utf-8")
from brain import Brain
from persona import ARRIVE
from library import Library
L = Library(os.environ.get("SPACEENGINE", r"D:\SteamLibrary\steamapps\common\SpaceEngine"))
import settings; cfg = settings.load()
cfg.set("brain", "model", "qwen3:8b" if "--8b" in sys.argv else "qwen3:4b-instruct")
B = Brain(cfg, "Iris", print, os.path.join(ROOT, "data", "llm-talk%s.log" % ("8" if "--8b" in sys.argv else "4")))
titan = ("CAPTAIN'S LOG (2 places so far; oldest first): Yesterday: Reached Io, a cold rocky moon. Today: Reached Saturn, a gas giant.\nSENSORS: We are at Titan, 7,700 kilometres "
  "from its surface. Titan is a cold icy moon of Saturn, 0.4 times as wide as Earth, gravity 14 percent of Earth's, ground temperature about minus 179 degrees Celsius, air pressure 1.5 times Earth's, "
  "one turn takes 16 days. Outside without a suit: you would freeze solid quickly in this dense cold air, no known life. The sun here: Sun, a yellow star. Life elsewhere in this system: Earth. We are in the home solar "
  "system. The Sun is 9.6 times the distance from Earth to the Sun away, its light takes 80 minutes to get here; from here Earth is a bright dot close to it, about the same distance. Selected by the Captain (what 'that' means): Rhea is a frozen icy moon of Saturn, "
  "0.12 times as wide as Earth, gravity 2.7 percent of Earth's, no air worth mentioning. Encyclopedia: " + L.intro(["Titan"]))
for q in [ARRIVE.format(landed="", name="Titan", why=""), "Is there life here?", "What would happen if I stepped outside?", "I'd like to have a look at Enceladus.", "Could you put us on the ground, I want to walk around?",
          "Where were we yesterday?", "What's that over there?", "I had a rough day.", "How far is Earth?", "Take me somewhere nobody has ever been."]:
    B.prime(titan); t = time.time(); first = None; out = []
    for x in B.talk(titan + "\nEncyclopedia, for this: " + (L.fresh(["Titan"]) if q[0] == "(" else L.about(["Titan", "Rhea"], q)), q, note=q.startswith("(")):
        first = first or time.time() - t; out.append(x[1] if x[0] == "say" else "[%s %s]" % x[1:])
    print("Q:", q[:70], "\n   A (%.1fs / %.1fs): %s" % (first or 0, time.time() - t, " ".join(out)))
