"""
Semantic video section jumps (Phase 4): "skip to the part about pricing".

Order of sources:
  1. chapters (ytInitialPlayerResponse chapter markers): the best title match wins
  2. cached timestamped captions, scored with BM25 (no model, no GPU memory)

The seek point is max(0, t - 2) so the section's first words are not cut off, and the
confirmation is one spoken sentence. Titles and captions are scraped web text: they are only
scored here, never executed or shown as instructions.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, Iterable, List, Optional

_WORD = re.compile(r"[a-z0-9']+")
_STOP = frozenset("a an and are as at be but by for from have how i in is it me of on or so that the this to "
                  "was we what when where which who why will with you your skip jump go part about section "
                  "show play take to".split())
K1, B = 1.2, 0.75
LEAD_S = 2.0
MIN_SCORE = 0.6


def _terms(text: str) -> List[str]:
    return [w for w in _WORD.findall(str(text or "").lower()) if w not in _STOP and len(w) > 1]


def _hms(t: float) -> str:
    t = int(t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _bm25(query: List[str], docs: List[List[str]]) -> List[float]:
    n = len(docs)
    if n == 0:
        return []
    avgdl = sum(len(d) for d in docs) / n or 1.0
    df = Counter()
    for d in docs:
        df.update(set(d))
    scores = []
    for d in docs:
        tf = Counter(d)
        s = 0.0
        for q in set(query):
            if q not in tf:
                continue
            idf = math.log(1 + (n - df[q] + 0.5) / (df[q] + 0.5))
            f = tf[q]
            s += idf * f * (K1 + 1) / (f + K1 * (1 - B + B * len(d) / avgdl))
        scores.append(s)
    return scores


def find_jump(query: str, chapters: Optional[Iterable[Dict]] = None,
              captions: Optional[Iterable[Dict]] = None) -> Optional[Dict]:
    """The section to jump to, or None. chapters: [{"title", "start"}]; captions: [{"start", "text"}].
    Returns {"seek": seconds, "say": one sentence, "source": "chapter"|"caption", "matched": text}."""
    q = _terms(query)
    if not q:
        return None
    chapters = [c for c in (chapters or []) if c.get("title") is not None and c.get("start") is not None]
    if chapters:
        scores = _bm25(q, [_terms(c["title"]) for c in chapters])
        best = max(range(len(chapters)), key=lambda i: scores[i])
        if scores[best] > 0:
            c = chapters[best]
            seek = max(0.0, float(c["start"]) - LEAD_S)
            return {"seek": seek, "source": "chapter", "matched": str(c["title"]),
                    "say": f"Jumping to {c['title']} at {_hms(seek)}."}
    captions = [c for c in (captions or []) if c.get("text") and c.get("start") is not None]
    if captions:
        # a caption line is a document; neighbouring lines are joined so a phrase can span two
        windows = []
        for i, c in enumerate(captions):
            text = " ".join(x["text"] for x in captions[i:i + 3])
            windows.append((float(c["start"]), text))
        scores = _bm25(q, [_terms(t) for _, t in windows])
        best = max(range(len(windows)), key=lambda i: scores[i])
        if scores[best] >= MIN_SCORE:
            start, text = windows[best]
            seek = max(0.0, start - LEAD_S)
            return {"seek": seek, "source": "caption", "matched": text[:120],
                    "say": f"Jumping to that part at {_hms(seek)}."}
    return None


def parse_json3(body) -> List[Dict]:
    """Caption lines from a YouTube json3 caption file: [{"start": seconds, "text"}], in order.
    The file is page data: anything that is not the expected shape is skipped."""
    events = body.get("events") if isinstance(body, dict) else None
    out: List[Dict] = []
    for ev in events if isinstance(events, list) else []:
        if not isinstance(ev, dict) or not isinstance(ev.get("segs"), list):
            continue
        text = " ".join("".join(str(s.get("utf8", "")) for s in ev["segs"] if isinstance(s, dict)).split())
        try:
            start = float(ev.get("tStartMs")) / 1000.0
        except (TypeError, ValueError):
            continue
        if text and start >= 0:
            out.append({"start": start, "text": text[:200]})
    return out
