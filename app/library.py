"""SpaceEngine's own encyclopedia, read from the installed game, so the ship tells
true things about famous places. Only the few sentences that fit are handed on."""
import os
import random
import re

COMMON = set("what that this there here with from have does would could about tell know which when where they them your you're into over "
             "more some like just look looks much many very than then been were will near name called planet moon star galaxy nebula captain "
             "take show ship going see seen are and the for how why who its it's was our can".split())


def words(t):
    return {re.sub(r"(?:ies|es|s)$", "", w) for w in re.findall(r"[a-z]{4,}", t.lower())} - COMMON


def sentences(t):
    t = re.sub(r"\[big\].*?\[/big\]|\[small\].*?\[/small\]", " ", t, flags=re.S)
    t = re.sub(r"\[/?\w+[^\]]*\]", "", t).replace("\\n", " ")
    t = re.sub(r"\s+", " ", t)
    return [s.strip() for s in re.split(r"(?<=[a-z0-9)%\"][.!?]) +(?=[A-Z\"'])", t) if 40 < len(s.strip()) < 330]


class Library:
    def __init__(self, game_dir):
        self.pages, self.told = {}, set()
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge.txt"), encoding="utf-8") as f:
            for line in f:
                name, _, text = line.partition(": ")
                if text and line[0] != "#":
                    for n in name.split(","):
                        self.pages[n.strip().lower()] = [x for x in re.split(r"(?<=[.!?]) +(?=[A-Z0-9])", text.strip()) if x]
        try:
            with open(os.path.join(game_dir, "data", "locale", "eng-db.cfg"), encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
        except OSError:
            return
        for m in re.finditer(r"^RObject\s*\{(.*?)^\}", text, re.S | re.M):
            name = re.search(r'^\s*Name\s+"([^"]+)"', m.group(1), re.M)
            page = re.search(r'^\s*Descr\s+"(.*)"', m.group(1), re.S | re.M)
            if name and page:
                for n in name.group(1).split("/"):
                    self.pages[n.lower()] = sentences(page.group(1))

    def page(self, names):
        return next((self.pages[n.lower()] for n in names if n.lower() in self.pages), [])

    def intro(self, names, n=3):
        """The start of the page: what it is."""
        return " ".join(self.page(names)[:n])

    def fresh(self, names, n=2):
        """Something not told yet, for remarks."""
        left = [s for s in self.page(names) if s not in self.told]
        pick = random.sample(left[:14], min(n, len(left[:14])))
        self.told.update(pick)
        return " ".join(pick)

    def about(self, names, heard, n=2):
        """The sentences that fit the question best."""
        w = words(heard)
        scored = sorted(((len(w & words(s)), -i, s) for i, s in enumerate(self.page(names)) if w & words(s)), reverse=True)
        return " ".join(s for _, _, s in scored[:n])
