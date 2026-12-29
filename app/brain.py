"""The ship's thoughts: a small AI on the CPU, told the facts of the moment."""
import json
import re

import requests

from llm_server import Server, core_mask, full_speed
from persona import EXAMPLES, SYSTEM
from sky import NUMBER

TAG = re.compile(r"^\s*\[\s*([A-Za-z]+)\s*:?\s*([^\]]*)\]\s*")
KNOWN = {"GO", "LAND", "ORBIT", "CLOSER", "FARTHER", "UP", "STOP", "BACK", "FAST", "SLOW", "STEADY", "MENUS",
         "TIMEFAST", "TIMESLOW", "TIMENORMAL", "SURPRISE", "LOG"}


def tidy(s):
    s = NUMBER.sub("this uncharted system", s)
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)|[*_#`\"“”]", "", s)
    s = re.sub(r"°\s?C\b", " degrees Celsius", s).replace("°", " degrees").replace("—", ", ").replace("–", "-")
    s = re.sub(r"\bkm/s\b", "kilometres a second", s)
    s = re.sub(r"\bkm\b", "kilometres", s)
    return re.sub(r"\s+([,.!?])", r"\1", re.sub(r"\s+", " ", s)).strip()


def words(s):
    return set(re.findall(r"[a-z']{3,}", s.lower()))


class Brain:
    def __init__(self, cfg, name, log, log_path):
        self.log = log
        self.temp = cfg.getfloat("brain", "temperature", fallback=0.7)
        full_speed()
        self.server = Server(cfg.get("brain", "model", fallback="qwen3:4b-instruct"), cfg.getint("brain", "cpu_threads", fallback=6), 1, 4096,
                             log, log_path, core_mask(cfg.get("brain", "cpu_cores", fallback="")))
        self.head = [{"role": "system", "content": SYSTEM.format(name=name)}]
        for facts, q, a in EXAMPLES:
            self.head += [{"role": "user", "content": "%s\n\nCaptain: %s" % (facts, q)}, {"role": "assistant", "content": a}]
        self.chat = []

    def _post(self, last, tokens, stream):
        chat = self.chat[-(8 + len(self.chat) % 6 // 2 * 2):]      # the start stays the same for a few turns: that part is remembered
        r = requests.post(self.server.url + "/v1/chat/completions", stream=stream, timeout=60, json={
            "messages": self.head + chat + [{"role": "user", "content": last}], "temperature": self.temp, "max_tokens": tokens,
            "cache_prompt": True, "id_slot": 0, "stream": stream, "chat_template_kwargs": {"enable_thinking": False}})
        r.raise_for_status()
        return r

    def prime(self, facts):
        """Read the facts already while the captain is still speaking."""
        try:
            self._post(facts + "\n\nCaptain:", 1, False)
        except requests.RequestException as e:
            self.log("AI error: %s" % type(e).__name__)

    def talk(self, facts, heard, note=False, stop=None):
        """Yields ('tag', name, argument) at most once, then ('say', sentence)..."""
        last = "%s\n\n%s" % (facts, heard if note else "Captain: " + heard)
        text, said, tagged = "", [], False
        lately = [words(s) for m in self.chat[-10:] if m["role"] == "assistant" for s in re.split(r"(?<=[.!?])\s+", m["content"])]

        def stale(s):
            w = words(s)
            return len(w) > 2 and any(len(w & o) / len(w) > 0.75 for o in lately)

        try:
            with self._post(last, 110, True) as r:
                r.encoding = "utf-8"
                for raw in r.iter_lines():
                    if stop is not None and stop.is_set():
                        break
                    if not raw.startswith(b"data: ") or raw == b"data: [DONE]":
                        continue
                    text += (json.loads(raw[6:]).get("choices") or [{}])[0].get("delta", {}).get("content") or ""
                    if text.lstrip().startswith("[") and "]" not in text and len(text) < 200:
                        continue
                    m = TAG.match(text)
                    if m:
                        text = text[m.end():]
                        if not tagged and not note and m.group(1).upper() in KNOWN:
                            tagged = True
                            yield "tag", m.group(1).upper(), m.group(2).strip()
                    while len(said) < 3:
                        m = re.search(r"(?<!\bDr)(?<!\bSt)[.!?…]+[\"'”]?\s+", text)
                        if not m:
                            break
                        s, text = tidy(text[:m.end()]), text[m.end():]
                        if s and not ((said or note) and stale(s)):
                            said.append(s)
                            yield "say", s
        except requests.RequestException as e:
            self.log("AI error: %s" % type(e).__name__)
        s = tidy(text)
        if s and s[-1] in ".!?…" and len(said) < 3 and not (note and stale(s)) and not (stop is not None and stop.is_set()):
            said.append(s)
            yield "say", s
        if said:
            self.remember("" if note else heard, " ".join(said))

    def remember(self, heard, said):
        """Things the ship said unasked count too, so it doesn't repeat them."""
        self.chat += [{"role": "user", "content": "Captain: " + heard if heard else "(quiet)"}, {"role": "assistant", "content": said}]
        self.chat = self.chat[-40:]
