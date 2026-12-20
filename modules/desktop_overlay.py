"""
Desktop overlay annotations (Phase 5), the Python side: boxes and status labels drawn over the
screen during a desktop action (the preview box of modules/vision_actor.py, the Circle-to-Ask
crop, a "working on it" label). Annotations expire after their TTL and are pushed to Island as
`overlay_annotation` events through the listeners the app attaches.

The Tauri window itself (click-through, WS_EX_NOACTIVATE so it never takes focus) is a Rust change
and is NOT in this module; until it lands, listeners render to the existing Island surface only.
"""

from __future__ import annotations

import itertools
import os
import threading
import time
from dataclasses import asdict, dataclass
from typing import Callable, Dict, List, Optional

DEFAULT_TTL_S = 8.0
KINDS = ("box", "status")
_ids = itertools.count(1)


@dataclass
class Annotation:
    id: int
    kind: str
    label: str
    x: int = 0
    y: int = 0
    w: int = 0
    h: int = 0
    expires_at: float = 0.0

    def as_event(self) -> Dict:
        d = asdict(self)
        d.pop("expires_at")
        return {"type": "overlay_annotation", **d}


class Overlay:
    def __init__(self, clock: Callable[[], float] = time.time):
        self.clock = clock
        self._items: Dict[int, Annotation] = {}
        self._listeners: List[Callable[[Dict], None]] = []
        self._lock = threading.Lock()

    def attach(self, fn: Callable[[Dict], None]) -> None:
        """Island (or a test) receives every add and remove as a plain dict."""
        self._listeners.append(fn)

    def _emit(self, event: Dict) -> None:
        for fn in list(self._listeners):
            try:
                fn(event)
            except Exception as e:
                print(f"[overlay] listener failed: {e}")

    def box(self, x: int, y: int, w: int, h: int, label: str = "", ttl_s: float = DEFAULT_TTL_S) -> int:
        return self._add("box", label, x, y, w, h, ttl_s)

    def status(self, label: str, ttl_s: float = DEFAULT_TTL_S) -> int:
        return self._add("status", label, 0, 0, 0, 0, ttl_s)

    def _add(self, kind, label, x, y, w, h, ttl_s) -> int:
        if kind not in KINDS:
            raise ValueError("kind must be box or status")
        with self._lock:
            a = Annotation(next(_ids), kind, " ".join(str(label).split())[:120],
                           int(x), int(y), int(w), int(h), self.clock() + float(ttl_s))
            self._items[a.id] = a
        self._emit(a.as_event())
        return a.id

    def remove(self, ann_id: int) -> bool:
        with self._lock:
            a = self._items.pop(int(ann_id), None)
        if a is None:
            return False
        self._emit({"type": "overlay_annotation_clear", "id": a.id})
        return True

    def sweep(self) -> List[int]:
        """Remove the annotations past their TTL. Returns their ids."""
        now = self.clock()
        with self._lock:
            gone = [a.id for a in self._items.values() if now >= a.expires_at]
            for i in gone:
                self._items.pop(i)
        for i in gone:
            self._emit({"type": "overlay_annotation_clear", "id": i})
        return gone

    def active(self) -> List[Dict]:
        self.sweep()
        with self._lock:
            return [a.as_event() for a in self._items.values()]


# ---------------------------------------------------------------- wiring (off by default)
ENV_SWITCH = "LUMI_DESKTOP_OVERLAY"
_default = Overlay()


def enabled() -> bool:
    """LUMI_DESKTOP_OVERLAY=1 turns the overlay on. Off by default: nothing is drawn or sent."""
    return os.getenv(ENV_SWITCH, "0").strip() == "1"


def default() -> Overlay:
    return _default


def attach_to_island(overlay: Optional[Overlay] = None, send: Optional[Callable[[Dict], None]] = None) -> bool:
    """Send the overlay's events to Island over the approval socket. Returns False when the switch is off."""
    if not enabled():
        return False
    if send is None:
        from modules import hitl_server
        send = hitl_server.broadcast_threadsafe
    (overlay or _default).attach(send)
    return True
