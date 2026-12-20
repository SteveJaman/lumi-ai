"""
Runs the trigger bus (modules/trigger_bus.py) for the app: a 30-second stdlib tick and a dispatcher.

Off unless LUMI_TRIGGERS=1 (the safe default). Sources are read from data/tasks/triggers.json:

    {
      "schedules": [{"name": "morning", "time": "08:00", "text": "Give me my morning brief"}],
      "folders":   [{"name": "Downloads", "path": "C:/Users/you/Downloads"}],
      "idle_return_min": 15
    }

Missing file = no sources. A bad file is reported and ignored.

Dispatch, for each trigger that passes the bus's gates (injection, Gaming Yield Gate):
  - a request that reads as an agent goal (modules/intent.py) is QUEUED as a run
    (autonomous_queue, source "trigger"). Nothing starts it by itself; the user starts it.
  - anything else is shown as a notice in the activity feed.
  - while the halt flag is set (automation_stop.halted), nothing is dispatched and items wait.
No tool runs from here. A queued run's tools go through the policy gate when it is started.
"""

from __future__ import annotations

import json
import os
from typing import Dict, Optional

from modules import automation_stop, intent
from modules.trigger_bus import TriggerBus

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "data", "tasks", "triggers.json")
ENV_SWITCH = "LUMI_TRIGGERS"
TICK_S = 30.0


def enabled() -> bool:
    return os.getenv(ENV_SWITCH, "0").strip() == "1"


def load_config(path: Optional[str] = None) -> Dict:
    path = path or CONFIG_PATH
    if not os.path.exists(path):
        return {"schedules": [], "folders": [], "idle_return_min": None}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("the file must hold a JSON object")
        return data
    except (OSError, ValueError) as e:
        print(f"[triggers] {path} ignored: {e}")
        return {"schedules": [], "folders": [], "idle_return_min": None}


def _idle_seconds() -> float:
    try:
        from lumi_platform import idle_seconds
        v = idle_seconds()
        return float(v) if v is not None else 0.0
    except Exception:
        return 0.0


def make_dispatch(signals=None):
    def dispatch(text: str) -> bool:
        if automation_stop.halted():
            return False
        if intent.classify(text) == "agent_goal":
            from modules import autonomous_queue
            autonomous_queue.enqueue(text, source="trigger")
            _notice("Queued for you", text, "info")
            return True
        _notice("Lumi", text, "info")
        return True
    return dispatch


def _notice(title: str, body: str, kind: str) -> None:
    try:
        from modules import activity_feed
        activity_feed.notify(title, body[:200], kind)
    except Exception as e:
        print(f"[triggers] notice not shown: {e}")


def make_bus(signals=None, config: Optional[Dict] = None, db_path: Optional[str] = None,
             should_yield=None) -> TriggerBus:
    cfg = config if config is not None else load_config()
    bus = TriggerBus(db_path=db_path, dispatch=make_dispatch(signals), should_yield=should_yield,
                     idle_fn=_idle_seconds)
    for s in cfg.get("schedules") or []:
        try:
            bus.add_schedule(str(s["name"]), str(s["time"]), str(s["text"]))
        except (KeyError, ValueError, TypeError) as e:
            print(f"[triggers] schedule skipped: {e}")
    for f in cfg.get("folders") or []:
        try:
            bus.watch_folder(str(f["name"]), os.path.expandvars(os.path.expanduser(str(f["path"]))))
        except (KeyError, TypeError) as e:
            print(f"[triggers] folder skipped: {e}")
    idle_min = cfg.get("idle_return_min")
    if idle_min:
        bus.arm_idle_return(min_idle_s=float(idle_min) * 60)
    return bus


_bus: Optional[TriggerBus] = None


def start(signals=None) -> Optional[TriggerBus]:
    """Start the bus when LUMI_TRIGGERS=1. Returns the bus, or None when off."""
    global _bus
    if not enabled():
        return None
    if _bus is None:
        _bus = make_bus(signals)
        _bus.start(TICK_S)
        print("[triggers] trigger bus on (LUMI_TRIGGERS=1)")
    return _bus


def stop() -> None:
    global _bus
    if _bus is not None:
        _bus.stop()
        _bus = None
