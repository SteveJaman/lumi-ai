"""Temporal context ("Reservoir"): the rhythm of the last few exchanges, not just facts.

ChromaDB memory answers "what do I know about Anthony?". This answers "how has the last
little while gone?": a sliding window of the last WINDOW user messages, each with the
mood_engine snapshot taken the moment it arrived, a rough read of the user's tone and
how she answered. `summary()` turns it into one line for the prompt, e.g.

    Over the last 9 minutes Anthony seemed frustrated, and you answered with annoyance.

No model call: tone comes from a few word and punctuation cues, her side from her mood
numbers and the emotion tags she put on her replies. Kept in memory, and saved to
data/tasks/temporal_buffer.json so a restart doesn't forget the last few minutes.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import zlib
from collections import deque
from typing import Callable, Deque, Dict, List, Optional

from constants import DATA_ROOT

WINDOW = 5                       # user messages kept
STALE_S = 30 * 60                # older than this, an entry no longer counts as "recent"
PATH = os.path.join(DATA_ROOT, "tasks", "temporal_buffer.json")

_FRUSTRATED = re.compile(
    r"\b(ugh+|argh+|wtf|ffs|damn|dammit|hate|annoying|broken|still (not|doesn'?t|won'?t|isn'?t)|"
    r"why (is|isn'?t|won'?t|doesn'?t|does)|not working|doesn'?t work|stupid|useless|again\?|seriously)\b", re.I)
_HAPPY = re.compile(r"\b(thanks?|thank you|love|awesome|great|nice|cool|lol|lmao|haha+|yay|perfect|works now)\b"
                    r"|[:;]-?\)|<3", re.I)
_SAD = re.compile(r"\b(sad|tired|exhausted|lonely|bad day|stressed|sick|depressed|rough day)\b", re.I)
_CURIOUS = re.compile(r"\b(how|what|why|when|where|who|which|can you|could you|explain)\b", re.I)
_TAG = re.compile(r"^\s*\[([a-z_ -]{3,20})\]", re.I)


def user_tone(text: str) -> str:
    """frustrated / happy / down / curious / neutral, from cues in one message."""
    t = text or ""
    letters = [c for c in t if c.isalpha()]
    shouting = len(letters) >= 8 and sum(c.isupper() for c in letters) / len(letters) > 0.7
    if _FRUSTRATED.search(t) or shouting or "!!!" in t or "?!" in t:
        return "frustrated"
    if _SAD.search(t):
        return "down"
    if _HAPPY.search(t):
        return "happy"
    if t.strip().endswith("?") or _CURIOUS.match(t.strip()):
        return "curious"
    return "neutral"


def her_side(mood: Dict[str, float], reply: str = "") -> str:
    """How she answered: annoyance / smugness / tiredness / curiosity / her usual deadpan."""
    tag = _TAG.match(reply or "")
    if tag:
        word = tag.group(1).strip().lower()
        if word in ("annoyed", "irritated", "angry", "pouting"):
            return "annoyance"
        if word in ("smug", "teasing", "mischievous"):
            return "smugness"
    if mood.get("annoyance", 0) >= 55 or mood.get("interruption_streak", 0) >= 3:
        return "annoyance"
    if mood.get("energy", 100) <= 25:
        return "tiredness"
    if mood.get("smugness", 0) >= 70:
        return "smugness"
    if mood.get("curiosity", 0) >= 75:
        return "curiosity"
    return "your usual deadpan"


class Reservoir:
    def __init__(self, path: Optional[str] = PATH, clock: Callable[[], float] = time.time,
                 mood_fn: Optional[Callable[[], Dict[str, float]]] = None):
        self.path = path
        self.clock = clock
        self.mood_fn = mood_fn
        self._lock = threading.Lock()
        self.entries: Deque[Dict] = deque(maxlen=WINDOW)
        self._load()

    # ---- persistence ----
    def _load(self):
        if not self.path:
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                for e in json.load(f)[-WINDOW:]:
                    if isinstance(e, dict) and "at" in e:
                        self.entries.append(e)
        except (OSError, ValueError, TypeError):
            pass

    def _save(self):
        if not self.path:
            return
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(list(self.entries), f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def _mood(self) -> Dict[str, float]:
        try:
            if self.mood_fn:
                return dict(self.mood_fn())
            from modules import mood_engine
            return mood_engine.shared().snapshot()
        except Exception:
            return {}

    # ---- recording ----
    def observe(self, history: List[Dict]) -> None:
        """Catch up with the chat history: each new user message is recorded with the
        mood right now (this runs as her reply is being prepared, i.e. the moment it
        arrived), and her reply is attached to it once it exists."""
        from modules import company
        with self._lock:
            changed = False
            known = {e["key"] for e in self.entries}
            msgs = [m for m in (history or [])[-(WINDOW * 4):] if isinstance(m, dict) and company.about_you(m)]
            for i, m in enumerate(msgs):
                if m.get("role") != "user" or not str(m.get("content") or "").strip():
                    continue
                text = str(m["content"])
                key = f"{len(text)}:{zlib.crc32(text.encode('utf-8')):x}:{m.get('time', '')}"
                reply = next((str(n.get("content") or "") for n in msgs[i + 1:]
                              if n.get("role") == "assistant" and n.get("content")), "")
                if key in known:
                    e = next(x for x in self.entries if x["key"] == key)
                    if reply and not e.get("reply"):
                        e["reply"] = reply[:160]
                        e["her"] = her_side(e.get("mood") or {}, reply)
                        changed = True
                    continue
                if i < len(msgs) - 4 and self.entries:
                    continue                      # old history seen for the first time: skip
                mood = self._mood()
                self.entries.append({"key": key, "at": self.clock(), "tone": user_tone(text),
                                     "gist": " ".join(text.split())[:80], "mood": mood,
                                     "reply": reply[:160], "her": her_side(mood, reply)})
                known.add(key)
                changed = True
            if changed:
                self._save()

    # ---- the prompt line ----
    def summary(self) -> str:
        now = self.clock()
        recent = [e for e in self.entries if now - e.get("at", 0) <= STALE_S]
        if len(recent) < 2:
            return ""
        from constants import HOST
        who = getattr(HOST, "name", "the user")
        span = max(1, round((now - recent[0]["at"]) / 60))
        tones = [e["tone"] for e in recent]
        # the most common tone; ties go to a real feeling over "neutral", then the latest
        top = max(set(tones), key=lambda t: (tones.count(t), t != "neutral", -tones[::-1].index(t)))
        mood_word = {"frustrated": "frustrated", "happy": "in a good mood", "down": "a bit down",
                     "curious": "curious, asking a lot", "neutral": "relaxed"}[top]
        hers = [e.get("her") or "your usual deadpan" for e in recent]
        her = max(set(hers), key=hers.count)
        line = f"Over the last {span} minute{'s' if span != 1 else ''} {who} seemed {mood_word}, and you answered with {her}."
        if tones[-1] != top and tones[-1] != "neutral":
            line += f" Just now they sound {mood_word_for(tones[-1])}."
        return "[RECENT RHYTHM] " + line


def mood_word_for(tone: str) -> str:
    return {"frustrated": "frustrated", "happy": "happier", "down": "down",
            "curious": "curious", "neutral": "calmer"}.get(tone, tone)


_shared: Optional[Reservoir] = None
_shared_lock = threading.Lock()


def shared() -> Reservoir:
    global _shared
    with _shared_lock:
        if _shared is None:
            _shared = Reservoir()
        return _shared


def prompt_line(history: List[Dict]) -> str:
    """Record what's new in the history and return the one-line summary ("" if too little).
    LUMI_TEMPORAL=0 turns it off (tests/conftest.py does)."""
    if os.environ.get("LUMI_TEMPORAL", "1") == "0":
        return ""
    try:
        r = shared()
        r.observe(history)
        return r.summary()
    except Exception:
        return ""
