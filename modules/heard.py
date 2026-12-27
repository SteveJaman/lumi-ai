"""What you actually heard of her reply, so a barge-in leaves her memory matching it.

The prompter opens a reply (`begin`), and every sentence it sends to the voice is noted
(`pushed`). TTS reports each line whose audio finished playing (`played`, not called for a
line cut off part way). When you talk over her (TTS.interrupt), the reply's history entry is
cut down to the sentences that finished (`heard_text`) and marked "[Interrupted by user]".

Matching is on letters and digits only, in order, so TTS splitting a chunk into smaller
lines (or cleaning it further) still lines up; a sentence counts once all of it has played.
Lines that aren't this reply (Duo, Lux, a backchannel) don't match and are ignored.
"""

from __future__ import annotations

import re
import threading
from typing import Any, Dict, List, Optional

INTERRUPTED = "[Interrupted by user]"
_NORM = re.compile(r"[^0-9a-z]+")


def _norm(text: str) -> str:
    return _NORM.sub("", (text or "").lower())


class HeardLog:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.begin()

    def begin(self) -> None:
        """A new reply starts: nothing sent or heard yet."""
        with getattr(self, "_lock", threading.Lock()):
            self.sentences: List[str] = []      # what was sent to the voice, in order
            self.ends: List[int] = []           # where each one ends in `joined`
            self.joined = ""                    # all of them, letters and digits only
            self.cursor = 0                     # how much of `joined` has played
            self.entry: Optional[Dict[str, Any]] = None

    def pushed(self, text: str) -> None:
        n = _norm(text)
        if not n:
            return
        with self._lock:
            self.sentences.append(text.strip())
            self.joined += n
            self.ends.append(len(self.joined))

    def played(self, text: str) -> None:
        """A line finished playing. It counts if it's the next part of this reply."""
        n = _norm(text)
        if not n:
            return
        with self._lock:
            at = self.joined.find(n, self.cursor)
            if at != -1 and at - self.cursor <= 40:    # the next words, not something said later
                self.cursor = at + len(n)

    def attach(self, entry: Dict[str, Any]) -> None:
        """The reply's history entry, so a barge-in after it was written can shorten it."""
        with self._lock:
            self.entry = entry

    def heard_text(self) -> str:
        with self._lock:
            return " ".join(s for s, end in zip(self.sentences, self.ends) if end <= self.cursor)

    def unheard(self) -> bool:
        """Something sent to the voice hasn't finished playing."""
        with self._lock:
            return bool(self.ends) and self.cursor < self.ends[-1]

    def cut(self, full: str) -> str:
        """The reply as you heard it: the finished sentences, then the note."""
        with self._lock:
            spoken = bool(self.sentences)
        if not spoken:                           # nothing went to the voice (muted, text only)
            return f"{(full or '').strip()} {INTERRUPTED}".strip()
        heard = self.heard_text()
        return f"{heard} {INTERRUPTED}" if heard else INTERRUPTED

    def cut_attached(self) -> Optional[Dict[str, Any]]:
        """Barge-in after the reply was written: shorten its entry if you didn't hear all of it.
        Returns the entry when it changed."""
        entry = self.entry
        if entry is None or entry.get("interrupted") or not self.unheard():
            return None
        entry["content"] = self.cut(entry.get("content") or "")
        entry["interrupted"] = True
        with self._lock:
            self.entry = None
        return entry


LOG = HeardLog()


# ---- a Duo line: what was written, what was really said ----
class Delivery:
    """One Duo line on its way to the voice, sentence by sentence.

    TTS reports each sentence (`playing`, `played`, `dropped`); her sister may cut the rest
    (`cancel`), and a barge-in from you does too (`cut_open`). Either way the chat entry keeps
    only the sentences that were heard, so neither of them remembers a line nobody heard."""

    def __init__(self, entry: Optional[Dict[str, Any]] = None) -> None:
        self.entry = entry
        self.parts: List[str] = []
        self.state: List[str] = []              # waiting | playing | played | dropped
        self.cancelled = False
        self.lock = threading.Lock()

    def add(self, sentence: str) -> int:
        with self.lock:
            self.parts.append(sentence)
            self.state.append("dropped" if self.cancelled else "waiting")
            return len(self.parts) - 1

    def _set(self, i: int, state: str) -> None:
        with self.lock:
            if 0 <= i < len(self.state):
                self.state[i] = state

    def skip(self, i: int) -> bool:
        """The voice asks before fetching or playing sentence i."""
        with self.lock:
            return self.cancelled and 0 <= i < len(self.state) and self.state[i] in ("waiting", "dropped")

    def playing(self, i: int) -> None:
        self._set(i, "playing")

    def played(self, i: int) -> None:
        self._set(i, "played")

    def dropped(self, i: int) -> None:
        self._set(i, "dropped")

    def count(self, *states: str) -> int:
        with self.lock:
            return sum(s in states for s in self.state)

    def done(self) -> bool:
        return self.count("waiting", "playing") == 0

    def cancel(self) -> int:
        """Drop the sentences she hasn't started (the one playing finishes). How many were dropped."""
        with self.lock:
            self.cancelled = True
            n = 0
            for i, s in enumerate(self.state):
                if s == "waiting":
                    self.state[i] = "dropped"
                    n += 1
            return n

    def heard_text(self, with_playing: bool = True) -> str:
        ok = ("played", "playing") if with_playing else ("played",)
        with self.lock:
            return " ".join(p for p, s in zip(self.parts, self.state) if s in ok)

    def trim(self, note: str, with_playing: bool = True) -> bool:
        """Shorten the chat entry to what was heard, with `note` at the end. True if it changed."""
        e = self.entry
        if e is None or e.get("interrupted"):
            return False
        kept = self.heard_text(with_playing)
        with self.lock:
            whole = all(s in ("played", "playing") if with_playing else s == "played" for s in self.state)
        if whole or not kept and note != INTERRUPTED:          # nothing of it sounded (no voice for it): the text stays
            return False
        e["content"] = f"{kept} {note}".strip()
        e["interrupted"] = True
        return True


def cut_short(signals, message: Any, share: float) -> None:
    """Her sister talked over this sentence after `share` of it: the chat keeps the words that came out."""
    d = getattr(message, "delivery", None)
    if d is None:
        return
    i = getattr(message, "part", 0)
    with d.lock:
        words = d.parts[i].split() if 0 <= i < len(d.parts) else []
        if len(words) < 3:
            return
        kept = " ".join(words[:max(1, min(len(words) - 1, round(len(words) * share) + 1))]).rstrip(",.;:!?…")
        if not kept:
            return
        d.parts[i] = kept + "—"
        d.state[i] = "played"
    e = d.entry
    if e is None or INTERRUPTED in str(e.get("content") or ""):
        return
    e["content"], e["interrupted"] = d.heard_text(), True
    tell(signals, e)


_open: List[Delivery] = []
_open_lock = threading.Lock()


def track(d: Delivery) -> Delivery:
    with _open_lock:
        _open[:] = [x for x in _open if not x.done()][-8:]
        _open.append(d)
    return d


def cut_open(signals, keep_playing: bool = False) -> int:
    """You talked over them: every Duo line not finished yet keeps only what you heard."""
    with _open_lock:
        mine, _open[:] = list(_open), []
    n = 0
    for d in mine:
        if d.done():
            continue
        d.cancel()
        if d.trim(INTERRUPTED, with_playing=keep_playing):
            n += 1
            tell(signals, d.entry)
    return n


def tell(signals, entry) -> None:
    """The chat windows and the saved history follow a changed entry."""
    try:
        touched = getattr(getattr(signals, "history", None), "touched", None)
        if touched:
            touched(entry)
        save = getattr(signals, "save_history", None)
        if save:
            save()
    except Exception:
        pass


def report(message: Any, what: str) -> None:
    """TTS: this sentence is "playing", "played" or "dropped". Lines without a Delivery are ignored."""
    d = getattr(message, "delivery", None)
    if d is not None:
        getattr(d, what)(getattr(message, "part", 0))


def skipped(message: Any) -> bool:
    d = getattr(message, "delivery", None)
    return d is not None and d.skip(getattr(message, "part", 0))
