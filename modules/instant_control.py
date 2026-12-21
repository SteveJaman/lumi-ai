"""Instant control settings: how Lumi and Lux act on simple computer-control commands.

  instant_actions    clear commands ("pause", "go back ten seconds", "scroll down") run at once, with no model
  silent_success     a command that worked says nothing (no chat line, no voice); a failure always speaks
  acknowledge        say a short "Done." after a command that worked (off: silent)
  control_window_s   after a command, bare follow-ups ("pause", "play") keep working for this long without
                     naming the video or Firefox again (the continuous control session)
  command_silence_s  how long the mic waits after a recognised command before ending your turn (the speech
                     endpoint); other sentences keep their own waits (modules/duplex.py)
  local_only         computer control uses local models only (no cloud escalation for these turns)
  vision_fallback    when no direct method works, the screen reader (vision) may try, with approval

Stored in data/tasks/instant_control.json; environment variables LUMI_INSTANT_ACTIONS, LUMI_SILENT_SUCCESS,
LUMI_ACKNOWLEDGE, LUMI_CONTROL_WINDOW_S, LUMI_COMMAND_SILENCE_S override a saved value (so a test or a launcher
can pin one). Safety is not in here: approvals, the policy gate and the kill switch run for every action.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from typing import Any, Dict, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "tasks", "instant_control.json")
_lock = threading.Lock()

DEFAULTS: Dict[str, Any] = {
    "instant_actions": True,
    "silent_success": True,
    "acknowledge": False,
    "control_window_s": 120,
    "command_silence_s": 0.35,
}
_BOOL = ("instant_actions", "silent_success", "acknowledge")
_RANGES = {"control_window_s": (10, 3600), "command_silence_s": (0.15, 1.5)}
_ENV = {"instant_actions": "LUMI_INSTANT_ACTIONS", "silent_success": "LUMI_SILENT_SUCCESS",
        "acknowledge": "LUMI_ACKNOWLEDGE", "control_window_s": "LUMI_CONTROL_WINDOW_S",
        "command_silence_s": "LUMI_COMMAND_SILENCE_S"}


def _saved() -> Dict[str, Any]:
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _coerce(key: str, value: Any):
    """The value as the right type, or None when it is not acceptable."""
    if key in _BOOL:
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lower() in ("0", "1", "true", "false", "on", "off"):
            return value.strip().lower() in ("1", "true", "on")
        return None
    if key in _RANGES:
        try:
            num = float(value)
        except (TypeError, ValueError):
            return None
        lo, hi = _RANGES[key]
        if not lo <= num <= hi:
            return None
        return int(num) if key == "control_window_s" else round(num, 2)
    return None


def get(key: str):
    """One setting: environment override, else the saved value, else the default."""
    env = os.environ.get(_ENV.get(key, ""))
    if env is not None and env != "":
        v = _coerce(key, env)
        if v is not None:
            return v
    v = _coerce(key, _saved().get(key))
    return DEFAULTS[key] if v is None else v


def all_settings() -> Dict[str, Any]:
    return {k: get(k) for k in DEFAULTS}


def save(patch: Dict[str, Any]) -> Tuple[bool, str, Dict[str, Any]]:
    """Apply a partial update. All of it or none: (ok, error, settings after)."""
    if not isinstance(patch, dict) or not patch:
        return False, "Nothing to change.", all_settings()
    clean: Dict[str, Any] = {}
    for key, raw in patch.items():
        if key not in DEFAULTS:
            return False, f"Unknown setting: {key}.", all_settings()
        v = _coerce(key, raw)
        if v is None:
            return False, f"Invalid value for {key}.", all_settings()
        clean[key] = v
    with _lock:
        merged = {**_saved(), **clean}
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(PATH), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(merged, f, indent=2)
            os.replace(tmp, PATH)
        except OSError as e:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return False, f"Could not save: {e}", all_settings()
    return True, "", all_settings()


def reset() -> Dict[str, Any]:
    with _lock:
        try:
            os.unlink(PATH)
        except OSError:
            pass
    return all_settings()


def enabled() -> bool:
    return bool(get("instant_actions"))


def silent_success() -> bool:
    return bool(get("silent_success")) and not bool(get("acknowledge"))


def acknowledge() -> bool:
    return bool(get("acknowledge"))


def control_window_s() -> float:
    return float(get("control_window_s"))


def command_silence_s() -> float:
    return float(get("command_silence_s"))


# ---- the control session: after a command worked, bare follow-ups keep working for control_window_s ----
_session_until = 0.0


def touch(now: float = None) -> None:
    """A command just worked: bare follow-ups ("pause", "play") are accepted for the control window."""
    global _session_until
    _session_until = (time.time() if now is None else now) + control_window_s()


def session_open(now: float = None) -> bool:
    return (time.time() if now is None else now) < _session_until


def end_session() -> None:
    global _session_until
    _session_until = 0.0
