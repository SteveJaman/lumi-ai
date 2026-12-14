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
