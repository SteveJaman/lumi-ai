"""
Quick timers (after Cove's QuickTimer): "set a 10 minute timer for the pasta".

Timers live in memory (a restart clears them), count down on the dashboard, and when one
ends an "attention" notice pops up in the activity feed (and on the phone, if phone pings are
on). One thread sleeps until the next timer is due; no polling.

Tools: timer_start, timer_list, timer_cancel.
"""

from __future__ import annotations

import itertools
import threading
import time
from typing import Callable, Dict, List, Optional

AGENT = "operate"
CONFIRM_TOOLS: frozenset = frozenset()
TASKS = {"timer_start": "Setting a timer", "timer_list": "Checking timers", "timer_cancel": "Cancelling a timer"}
MAX_TIMERS = 10
MAX_SECONDS = 24 * 3600

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "timer_start",
        "description": "Start a countdown timer that alerts the user when it ends.",
        "parameters": {"type": "object", "properties": {
            "minutes": {"type": "number", "description": "length in minutes (0.1-1440)"},
            "label": {"type": "string", "description": "what it's for, e.g. 'pasta'"}},
            "required": ["minutes"]}}},
    {"type": "function", "function": {
        "name": "timer_list",
        "description": "List running timers with the time left on each.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {
        "name": "timer_cancel",
        "description": "Cancel a running timer by its label or number; with neither, cancel the newest.",
        "parameters": {"type": "object", "properties": {
            "which": {"type": "string", "description": "the timer's label or number"}},
            "required": []}}},
]


def available(ctx=None) -> bool:
    return True


def fmt_left(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    if s >= 3600:
        return f"{s // 3600}h {s % 3600 // 60:02d}m"
    return f"{s // 60}:{s % 60:02d}"


class Timers:
    def __init__(self, on_done: Optional[Callable[[dict], None]] = None, clock=time.time):
        self._cv = threading.Condition()
        self._timers: Dict[int, dict] = {}
        self._ids = itertools.count(1)
        self._on_done = on_done
        self._clock = clock
        self._thread: Optional[threading.Thread] = None

    def start(self, seconds: float, label: str = "") -> dict:
        seconds = float(seconds)
        if not 1 <= seconds <= MAX_SECONDS:
            raise ValueError("A timer runs from 1 second to 24 hours.")
        with self._cv:
            if len(self._timers) >= MAX_TIMERS:
                raise ValueError(f"There are already {MAX_TIMERS} timers running.")
            tid = next(self._ids)
            now = self._clock()
            t = {"id": tid, "label": " ".join(str(label or "").split())[:60] or f"Timer {tid}",
                 "seconds": seconds, "started": now, "ends_at": now + seconds}
            self._timers[tid] = t
            self._cv.notify_all()
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="quick-timers", daemon=True)
                self._thread.start()
        return dict(t)

    def list(self) -> List[dict]:
        now = self._clock()
        with self._cv:
            rows = sorted(self._timers.values(), key=lambda t: t["ends_at"])
            return [{**t, "left": max(0.0, t["ends_at"] - now)} for t in rows]

    def cancel(self, which: str = "") -> Optional[dict]:
        w = str(which or "").strip().lower().lstrip("#")
        with self._cv:
            if not self._timers:
                return None
            if not w:
                tid = max(self._timers)
            elif w.isdigit() and int(w) in self._timers:
                tid = int(w)
            else:
                hits = [t["id"] for t in self._timers.values() if w in t["label"].lower()]
                if not hits:
                    return None
                tid = hits[0]
            t = self._timers.pop(tid)
            self._cv.notify_all()
            return t

    def due(self) -> List[dict]:
        """Pop and return timers that have ended (the thread calls this; tests call it directly)."""
        now = self._clock()
        with self._cv:
            done = [t for t in self._timers.values() if t["ends_at"] <= now]
            for t in done:
                self._timers.pop(t["id"], None)
        return done

    def _run(self) -> None:
        while True:
            for t in self.due():
                if self._on_done:
                    try:
                        self._on_done(t)
                    except Exception:
                        pass
            with self._cv:
                nxt = min((t["ends_at"] for t in self._timers.values()), default=None)
                wait = None if nxt is None else max(0.05, nxt - self._clock())
                self._cv.wait(wait)


def _ring(t: dict) -> None:
    from modules import activity_feed
    activity_feed.notify(f"⏱ {t['label']}", f"Time's up ({fmt_left(t['seconds'])}).", "attention", f"timer-{t['id']}")


_timers: Optional[Timers] = None


def shared() -> Timers:
    global _timers
    if _timers is None:
        _timers = Timers(on_done=_ring)
    return _timers


def snapshot_extra() -> List[dict]:
    return [{"id": t["id"], "label": t["label"], "ends_at": t["ends_at"], "seconds": t["seconds"]}
            for t in shared().list()]


def _changed() -> None:
    try:
        from modules import activity_feed
        activity_feed.touch()
    except Exception:
        pass


async def run_tool(name: str, args, ctx=None) -> str:
    args = args if isinstance(args, dict) else {}
    tm = shared()
    if name == "timer_start":
        try:
            minutes = float(args.get("minutes"))
            t = tm.start(minutes * 60, str(args.get("label") or ""))
        except (TypeError, ValueError) as e:
            return f"Error: {e if 'timer' in str(e).lower() else 'minutes must be a number from 0.1 to 1440.'}"
        _changed()
        return f"Timer #{t['id']} '{t['label']}' set for {fmt_left(t['seconds'])}."
    if name == "timer_list":
        rows = tm.list()
        return "\n".join(f"#{t['id']} {t['label']}: {fmt_left(t['left'])} left" for t in rows) or "No timers running."
    if name == "timer_cancel":
        t = tm.cancel(str(args.get("which") or ""))
        _changed()
        return f"Cancelled timer #{t['id']} '{t['label']}'." if t else "No matching timer is running."
    return f"Error: unknown timer tool {name}."
