"""The captain's log: every place visited and everything the captain wants kept.
data/log.json is the memory, captains-log.md the same for reading."""
import json
import os
import time


class Logbook:
    def __init__(self, folder, readable=None):
        self.path, self.md = os.path.join(folder, "log.json"), readable
        self.items = []
        try:
            with open(self.path, encoding="utf-8") as f:
                self.items = json.load(f)
        except FileNotFoundError:
            pass
        except ValueError:                             # keep a damaged one instead of writing over it
            os.replace(self.path, self.path + ".damaged-%d" % time.time())

    def _save(self, item):
        self.items.append(item)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.items, f, ensure_ascii=False, indent=0)
        os.replace(tmp, self.path)
        if self.md:
            new = not os.path.isfile(self.md)
            day = time.strftime("%Y-%m-%d", time.localtime(item["t"]))
            first = new or len(self.items) < 2 or time.strftime("%Y-%m-%d", time.localtime(self.items[-2]["t"])) != day
            with open(self.md, "a", encoding="utf-8") as f:
                f.write(("# Captain's log\n" if new else "") + ("\n## %s\n\n" % day if first else ""))
                f.write("- **%s** %s\n" % (time.strftime("%H:%M", time.localtime(item["t"])), self.line(item)))

    @staticmethod
    def line(i):
        if "note" in i:
            return ("at %s: " % i["at"] if i.get("at") else "") + "“%s”" % i["note"]
        return "%s %s, %s %s%s" % ("Landed on" if i.get("landed") else "Reached", i["name"], "an" if i["what"][:1] in "aeiou" else "a", i["what"],
                                  ". Life: " + i["life"] if i.get("life") else "")

    def times(self, name):
        return sum(1 for i in self.items if i.get("name") == name)

    def visit(self, name, what, life=None, landed=False):
        last = next((i for i in reversed(self.items) if "name" in i), None)
        if last and last["name"] == name and bool(last.get("landed")) == landed and time.time() - last["t"] < 3600:
            return
        self._save({"t": int(time.time()), "name": name, "what": what, "life": life, "landed": landed})

    def note(self, text, at=""):
        self._save({"t": int(time.time()), "note": text, "at": at})

    def recall(self, heard=""):
        """What the AI is told about the past: the latest entries, and older ones that were just mentioned."""
        if not self.items:
            return "CAPTAIN'S LOG: empty, this is our first journey together."
        words = {w for w in "".join(c if c.isalnum() else " " for c in heard.lower()).split() if len(w) > 3}
        old, new = self.items[:-8], self.items[-8:]
        hit = [i for i in old if words & set((i.get("name", "") + " " + i.get("note", "")).lower().split())][-5:]
        places = len({i["name"] for i in self.items if "name" in i})

        def when(t):
            d = (time.mktime(time.localtime()[:3] + (0,) * 6) - time.mktime(time.localtime(t)[:3] + (0,) * 6)) / 86400
            return "today" if d < 0.5 else "yesterday" if d < 1.5 else "%d days ago" % round(d)
        def many(items):
            return " ".join("%s: %s." % (when(i["t"]).capitalize(), self.line(i)) for i in items)
        notes = [i for i in self.items if "note" in i]
        notes = [i for i in notes if i in hit or i in notes[-3:]]
        return "CAPTAIN'S LOG, places (%d so far; oldest first): %s%s" % (
            places, many([i for i in hit + new if "name" in i]),
            " Notes the Captain dictated: " + many(notes) if notes else "")
