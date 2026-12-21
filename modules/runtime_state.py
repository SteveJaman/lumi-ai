"""Runtime state: one description of what Lumi or Lux is doing right now, shared by the web app and
the Island (they both render the same snapshot, so they can't disagree).

A turn is a trail of stages that actually happened, in order:
  voice command   Listening -> Transcribing -> Intent recognized -> Executing -> Complete
  chat            Listening -> Transcribing -> Local inference (model) -> Speaking -> Complete
  agent           ... -> Planning -> Executing (Firefox / desktop) -> Screen analysis -> Complete
Nothing is added for a step that didn't run: a deterministic command has no "Local inference".

Sources of truth: the mic (listening, transcribing), the prompter (route, model, tools, finish), the
approval gate, and signals.AI_speaking / AI_tool read live when a snapshot is taken. Clients get
`seq` (drop anything older than what they've shown) and `now`/`finished_at` (server clock, so they
don't depend on their own). A turn that stopped reporting for STALE_S with nothing running is shown
as idle, so a dropped utterance can't leave the interface stuck on "Listening".

LUMI_RUNTIME_STATE=0 turns the feed off (the interfaces then fall back to lumi_status only).
"""
from __future__ import annotations

import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional

STAGE_LABELS = {
    "listening": "Listening",
    "transcribing": "Transcribing",
    "intent": "Intent recognized",
    "executing": "Executing",
    "firefox": "Using Firefox",
    "browser": "Using browser",
    "desktop": "Controlling desktop",
    "inference": "Local inference",
    "planning": "Planning",
    "screen": "Screen analysis",
    "verifying": "Verifying",
    "approval": "Awaiting approval",
    "speaking": "Speaking",
    "complete": "Complete",
    "error": "Error",
    "cancelled": "Cancelled",
}
TERMINAL = ("complete", "error", "cancelled")
ROUTES = ("command", "chat", "agent", "vision")
STALE_S = 45.0              # nothing reported and nothing running: show idle
LINGER_S = 6.0              # how long a finished trail stays on screen (clients use finished_at)
MAX_STAGES = 12


def enabled() -> bool:
    return os.environ.get("LUMI_RUNTIME_STATE", "1") != "0"


class RuntimeState:
    def __init__(self, clock: Callable[[], float] = time.time):
        self._clock = clock
        self._lock = threading.Lock()
        self._listeners: List[Callable[[Dict[str, Any]], None]] = []
        self._seq = 0
        self._turn: Optional[Dict[str, Any]] = None
        self._approvals = 0

    # ---- subscribers ----
    def subscribe(self, fn: Callable[[Dict[str, Any]], None]) -> None:
        if fn not in self._listeners:
            self._listeners.append(fn)

    def unsubscribe(self, fn) -> None:
        if fn in self._listeners:
            self._listeners.remove(fn)

    def notify(self, signals=None) -> None:
        """Tell subscribers the state may have changed (they get the new snapshot). Never raises."""
        if not enabled() or not self._listeners:
            return
        snap = self.snapshot(signals)
        for fn in list(self._listeners):
            try:
                fn(snap)
            except Exception:
                pass

    # ---- the turn ----
    def begin(self, source: str = "typed", route: Optional[str] = None, character: str = "") -> None:
        """A new turn (replaces the previous trail)."""
        if not enabled():
            return
        with self._lock:
            self._seq += 1
            self._turn = {"source": source, "route": route, "character": character, "stages": [],
                          "model": None, "tool": None, "outcome": None, "finished_at": None,
                          "touched": self._clock(), "seq": self._seq}
        self.notify()

    def begin_if_idle(self, source: str = "typed") -> None:
        """Start a turn unless one is already running (a voice turn began at the mic)."""
        with self._lock:
            t = self._turn
            running = t is not None and t["outcome"] is None and self._clock() - t["touched"] < STALE_S
        if not running:
            self.begin(source)

    def stage(self, stage_id: str, detail: str = "", model: Optional[str] = None,
              tool: Optional[str] = None, route: Optional[str] = None, character: Optional[str] = None) -> None:
        """Record that a stage is happening now. The same stage twice in a row just updates its detail."""
        if not enabled() or stage_id not in STAGE_LABELS:
            return
        with self._lock:
            t = self._turn
            if t is None or (t["outcome"] is not None and stage_id not in ("speaking",)):
                return
            now = self._clock()
            t["touched"] = now
            if route in ROUTES:
                t["route"] = route
            if character:
                t["character"] = character
            if model:
                t["model"] = str(model)[:60]
            if tool is not None:
                t["tool"] = str(tool)[:60] or None
            stages = t["stages"]
            last_idx = len(stages) - (2 if stages and stages[-1]["id"] in TERMINAL else 1)
            if 0 <= last_idx < len(stages) and stages[last_idx]["id"] == stage_id:
                if detail:
                    stages[last_idx]["detail"] = str(detail)[:80]
            else:
                entry = {"id": stage_id, "label": STAGE_LABELS[stage_id], "detail": str(detail)[:80], "t": now}
                if stages and stages[-1]["id"] in TERMINAL:      # speech after "finished": keep the end last
                    stages.insert(len(stages) - 1, entry)
                else:
                    stages.append(entry)
                del stages[:-MAX_STAGES]
            self._seq += 1
            t["seq"] = self._seq
        self.notify()

    def finish(self, outcome: str = "complete", detail: str = "") -> None:
        """The turn ended: complete, error or cancelled. A turn that already ended keeps its first outcome."""
        if not enabled() or outcome not in TERMINAL:
            return
        with self._lock:
            t = self._turn
            if t is None or t["outcome"] is not None:
                return
            now = self._clock()
            t["outcome"] = outcome
            t["finished_at"] = now
            t["touched"] = now
            t["tool"] = None
            t["stages"].append({"id": outcome, "label": STAGE_LABELS[outcome], "detail": str(detail)[:80], "t": now})
            del t["stages"][:-MAX_STAGES]
            self._seq += 1
            t["seq"] = self._seq
        self.notify()

    def approval(self, pending: bool) -> None:
        """An approval request opened (True) or was answered (False)."""
        with self._lock:
            self._approvals = max(0, self._approvals + (1 if pending else -1))
        if pending:
            self.stage("approval")
        else:
            self.notify()

    # ---- the snapshot ----
    def snapshot(self, signals=None) -> Dict[str, Any]:
        now = self._clock()
        speaking = bool(getattr(signals, "AI_speaking", False)) if signals is not None else False
        tool_flag = str(getattr(signals, "AI_tool", "") or "") if signals is not None else ""
        with self._lock:
            t = self._turn
            if t is None:
                return {"v": 1, "seq": self._seq, "now": now, "active": False, "route": None, "source": None,
                        "character": self._character(signals, ""), "stages": [], "model": None, "tool": None,
                        "approval": self._approvals > 0, "speaking": speaking, "outcome": None,
                        "finished_at": None}
            stages = [dict(s) for s in t["stages"]]
            running = t["outcome"] is None
            stale = running and now - t["touched"] > STALE_S and not speaking and not tool_flag \
                and self._approvals == 0
            if speaking and (not stages or all(s["id"] != "speaking" for s in stages)):
                entry = {"id": "speaking", "label": STAGE_LABELS["speaking"], "detail": "", "t": now}
                if stages and stages[-1]["id"] in TERMINAL:
                    stages.insert(len(stages) - 1, entry)
                else:
                    stages.append(entry)
            lingering = t["outcome"] is not None and t["finished_at"] is not None \
                and now - t["finished_at"] < LINGER_S
            return {"v": 1, "seq": self._seq, "now": now,
                    "active": bool((running and not stale) or speaking or self._approvals > 0 or lingering),
                    "route": t["route"], "source": t["source"],
                    "character": self._character(signals, t["character"]),
                    "stages": [] if stale else stages, "model": t["model"], "tool": t["tool"] or (tool_flag or None),
                    "approval": self._approvals > 0, "speaking": speaking, "outcome": t["outcome"],
                    "finished_at": t["finished_at"]}

    @staticmethod
    def _character(signals, recorded: str) -> str:
        """Who is acting: whoever's voice is playing, else whoever is writing a Duo line, else the turn's own."""
        if signals is not None:
            if getattr(signals, "AI_speaking", False):
                who = getattr(signals, "speaking_as", "") or ""
                if who:
                    return str(who)
            who = getattr(signals, "duo_thinking", "") or ""
            if who:
                return str(who)
        return recorded or "lumi"


_DESKTOP_TOOLS = ("click_button", "focus_window", "vision_click", "type_text", "press_key", "open_application",
                  "desktop_", "uia_")
_SCREEN_TOOLS = ("capture_screen", "read_window_text", "get_active_window_info", "look_at_minecraft")


def stage_for_tool(name: str):
    """(stage id, detail) for a tool by its name only (never its arguments)."""
    n = str(name or "")
    if n.startswith("browser_firefox"):
        return "firefox", "Using Firefox"
    if n.startswith(("browser_", "browse_url", "web_search")):
        return "browser", "Using the web"
    if n.startswith(_SCREEN_TOOLS):
        return "screen", "Looking at the screen"
    if n.startswith(_DESKTOP_TOOLS):
        return "desktop", "Controlling the desktop"
    return "executing", ""


state = RuntimeState()


def begin(source="typed", route=None, character=""):
    state.begin(source, route, character)


def begin_if_idle(source="typed"):
    state.begin_if_idle(source)


def stage(stage_id, detail="", model=None, tool=None, route=None, character=None):
    state.stage(stage_id, detail, model, tool, route, character)


def finish(outcome="complete", detail=""):
    state.finish(outcome, detail)


def approval(pending):
    state.approval(pending)


def snapshot(signals=None):
    return state.snapshot(signals)


def notify(signals=None):
    state.notify(signals)


def subscribe(fn):
    state.subscribe(fn)
