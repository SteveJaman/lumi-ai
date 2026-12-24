"""The single live-event payload contract (Milestone 4). Pure stdlib, deterministic.

Anything that happens around the sisters (the user speaks, VTube Studio fires a hotkey, a
game event, a Discord message, a system notice) is a ``LiveEvent``. ``fan_out`` turns one event
into a per-persona prompt note, each persona applying her own filter.
"""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, Iterable, Optional, Tuple, Union

from modules import persona_registry

SOURCES = ("user", "vts", "game", "discord", "system", "screen", "app", "music")
TEXT_CAP = 500
ADDRESSED_SALIENCE = 0.5     # unaddressed events below this are dropped

# Per persona: {source: minimum salience below which she ignores it}.
IGNORE_BELOW: Dict[str, Dict[str, float]] = {
    "lux": {"system": 0.7},
    "lumi": {},
}


def _clamp01(v) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    if f != f:
        return 0.0
    return max(0.0, min(1.0, f))


def _norm_to(to) -> Union[str, Tuple[str, ...]]:
    if to is None or to == "all":
        return "all"
    if isinstance(to, str):
        to = (to,)
    out = []
    for p in to:
        e = persona_registry.get(str(p))
        if e is None:
            raise ValueError(f"unknown persona id {p!r}.")
        if e.id not in out:
            out.append(e.id)
    return tuple(out)


@dataclass
class LiveEvent:
    id: str
    ts: float
    source: str
    kind: str
    text: str = ""
    tags: Tuple[str, ...] = ()
    to: Union[str, Tuple[str, ...]] = "all"
    salience: float = 0.5

    def __post_init__(self) -> None:
        if self.source not in SOURCES:
            raise ValueError(f"source must be one of {', '.join(SOURCES)}.")
        self.kind = str(self.kind or "").strip()
        if not self.kind:
            raise ValueError("kind is required.")
        self.text = str(self.text or "")[:TEXT_CAP]
        self.tags = tuple(str(t) for t in (self.tags or ()))
        self.to = _norm_to(self.to)
        self.salience = _clamp01(self.salience)
        self.ts = float(self.ts)

    def addressed_to(self, pid: str) -> bool:
        return self.to == "all" or pid in self.to

    def to_dict(self) -> dict:
        return {"id": self.id, "ts": self.ts, "source": self.source, "kind": self.kind,
                "text": self.text, "tags": list(self.tags),
                "to": self.to if self.to == "all" else list(self.to), "salience": self.salience}

    @classmethod
    def from_dict(cls, d: dict) -> "LiveEvent":
        if not isinstance(d, dict):
            raise ValueError("event must be a dict.")
        return cls(id=str(d.get("id") or uuid.uuid4().hex),
                   ts=d.get("ts") if d.get("ts") is not None else time.time(),
                   source=d.get("source", ""), kind=d.get("kind", ""), text=d.get("text", ""),
                   tags=tuple(d.get("tags") or ()), to=d.get("to", "all"),
                   salience=d.get("salience", 0.5))


def make(source: str, kind: str, text: str = "", tags: Iterable[str] = (),
         to: Union[str, Iterable[str]] = "all", salience: float = 0.5,
         ts: Optional[float] = None) -> LiveEvent:
    """Validated constructor: fresh uuid4-hex id, ``ts`` now, text capped at 500, salience
    clamped to 0..1, ``to`` = "all" or persona ids. Raises ValueError on bad input."""
    return LiveEvent(id=uuid.uuid4().hex, ts=time.time() if ts is None else ts,
                     source=source, kind=kind, text=text, tags=tuple(tags or ()),
                     to=to if isinstance(to, str) else tuple(to), salience=salience)


def _flavour(event: LiveEvent, pid: str, state: dict) -> str:
    """How she'd lean into the event, from her mood and theory-of-mind rows."""
    state = state or {}
    mood = str(state.get("mood") or "").lower()
    rows = [r for r in (state.get("tom") or {}).values() if isinstance(r, dict)]
    ann = max([_clamp01(r.get("annoyance")) for r in rows] or [0.0])
    jea = max([_clamp01(r.get("jealousy")) for r in rows] or [0.0])
    trust = max([_clamp01(r.get("trust")) for r in rows] or [0.0])
    if "annoy" in mood or ann > 0.6:
        base = "a clipped, irritated edge"
    elif jea > 0.6:
        base = "a possessive, attention-seeking edge"
    elif "sleep" in mood or "tired" in mood:
        base = "low-energy, brief"
    elif trust > 0.7:
        base = "warmth"
    else:
        base = "dry sarcasm" if pid == "lux" else "easy cheer"
    if event.salience >= 0.8:
        base = "strong, immediate emphasis, " + base
    return base


def reaction_line(event: LiveEvent, pid: str, state: Optional[dict] = None) -> str:
    """One prompt note for ``pid``, or "" when she filters it out: not addressed to her and
    salience < 0.5, or her ignore set (e.g. Lux ignores "system" below 0.7). Example:
    "[Event from game: boss defeated — you'd react with dry sarcasm]"."""
    pid = persona_registry.require(pid).id
    if not event.addressed_to(pid) and event.salience < ADDRESSED_SALIENCE:
        return ""
    floor = IGNORE_BELOW.get(pid, {}).get(event.source)
    if floor is not None and event.salience < floor:
        return ""
    what = re.sub(r"[\[\]\r\n]+", " ", event.text or event.kind).strip()
    return f"[Event from {event.source}: {what} — you'd react with {_flavour(event, pid, state or {})}]"


def fan_out(event: LiveEvent, pids: Optional[Iterable[str]] = None,
            states: Optional[Dict[str, dict]] = None) -> Dict[str, str]:
    """{pid: line} for every persona in ``pids`` (all by default) whose filter lets the event
    through. ``states`` optionally maps pid -> persona_state dict (else neutral)."""
    out: Dict[str, str] = {}
    for pid in (pids if pids is not None else persona_registry.ids()):
        line = reaction_line(event, pid, (states or {}).get(pid))
        if line:
            out[persona_registry.require(pid).id] = line
    return out
