"""The Game Room's switches (data/tasks/gameroom.json).

autonomous  may the sisters start matches by themselves?  off until you say so; off, nothing ever starts in the background
invites     may they ask you to play?                     off until you say so
commentary  do they talk at the table?                    quiet | some | lots
voice       is what they say at the table spoken?
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any, Dict

from constants import DATA_ROOT

PATH = os.path.join(DATA_ROOT, "tasks", "gameroom.json")
DEFAULTS: Dict[str, Any] = {"autonomous": False, "invites": False, "commentary": "some", "voice": True, "skill": "pro"}
CHOICES = {"commentary": ("quiet", "some", "lots"), "skill": ("pro", "own")}      # skill: how the sisters play unless you pick it for a match
_lock = threading.Lock()


def load(strict: bool = False) -> Dict[str, Any]:
    """Unreadable counts as everything off, not as the defaults."""
    raw: Any = {}
    for wait in (0.02, 0.1, 0):
        try:
            with open(PATH, encoding="utf-8") as f:
                raw = json.load(f)
            break
        except (FileNotFoundError, ValueError):
            break
        except OSError:
            if wait:
                time.sleep(wait)
            elif strict:
                raise
            else:
                return {**DEFAULTS, "autonomous": False, "invites": False, "voice": False}
    out = dict(DEFAULTS)
    for k, v in (raw.items() if isinstance(raw, dict) else ()):
        if (k in CHOICES and v in CHOICES[k]) or (isinstance(DEFAULTS.get(k), bool) and isinstance(v, bool)):
            out[k] = v
    return out


def save(change: Dict[str, Any]) -> Dict[str, Any]:
    with _lock:
        cur = load(strict=True)
        for k, v in change.items():
            if k in CHOICES and v in CHOICES[k] or isinstance(DEFAULTS.get(k), bool) and isinstance(v, bool):
                cur[k] = v
            else:
                raise ValueError(f"I can't set {str(k)[:30]} to that.")
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        tmp = f"{PATH}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cur, f)
        for wait in (0.02, 0.1, 0.3, 0):
            try:
                os.replace(tmp, PATH)
                break
            except PermissionError:
                if not wait:
                    raise
                time.sleep(wait)
        return cur
