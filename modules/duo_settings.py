"""How much Lumi and Lux talk on their own, and for how long (the chat's Duo menu, `!duo ...`).

`talk`         the chat's "Talk to each other" switch. Off: they only answer you, whatever `initiative` says.
`initiative`   off: only when you talk to them; low; normal; high: they start more and carry on longer.
`reach_out`    may Lumi or Lux start talking to you when it has been quiet (modules/heartbeat.py). On its own: turning
               `talk` off doesn't turn this off, and the other way round.
`own_memory`   they may keep their own opinions, plans and jokes, without asking each time (modules/inner_life.py).
`curiosity`    they may look something up on the web while you're away (modules/curiosity.py). Off until you turn it on.
`glance`       they may look at the window in front now and then (modules/ambient_perception.py). Off until you turn it on.
`minutes`      how long "Pick a topic" runs (1-180). You can join or stop them at any point.

Kept in data/tasks/duo_settings.json. LUMI_DUO_STREAM=0 forces initiative off.
"""

from __future__ import annotations

import json
import os
import time
import threading
from typing import Any, Dict, NamedTuple

from constants import DATA_ROOT

PATH = os.path.join(DATA_ROOT, "tasks", "duo_settings.json")
DEFAULTS = {"initiative": "normal", "minutes": 10, "talk": True, "reach_out": True, "own_memory": True, "curiosity": False, "glance": False}
SWITCHES = ("talk", "reach_out", "own_memory", "curiosity", "glance")
MAX_MINUTES = 180


class Level(NamedTuple):
    urge: float          # how fast the wish to say something builds in quiet
    eager: float         # added to every bid to speak
    lines: int           # lines in a row without you before they leave you the floor
    unanswered: int      # exchanges they start in a row that you didn't answer


LEVELS = {"off": Level(0.0, -0.08, 2, 0), "low": Level(0.4, -0.05, 4, 1),
          "normal": Level(1.0, 0.0, 8, 2), "high": Level(1.8, 0.07, 14, 4)}
_lock = threading.Lock()


_last: Dict[str, Any] = {"path": "", "raw": None}


def _read(strict: bool = False) -> Any:
    """What's in the file. Busy for a moment (Windows) isn't empty: what you switched off must not come back on over it."""
    for again in (0.01, 0.03, 0.1, 0):
        try:
            with open(PATH, encoding="utf-8") as f:
                raw = json.load(f)
            _last.update(path=PATH, raw=raw)
            return raw
        except (FileNotFoundError, ValueError):
            return {}
        except OSError:
            if again:
                time.sleep(again)
            elif strict:
                raise
    return _last["raw"] if _last["path"] == PATH else {}


def load(strict: bool = False) -> Dict[str, Any]:
    raw = _read(strict)
    out = dict(DEFAULTS)
    if isinstance(raw, dict):
        if raw.get("initiative") in LEVELS:
            out["initiative"] = raw["initiative"]
        for k in SWITCHES:
            if isinstance(raw.get(k), bool):
                out[k] = raw[k]
        if isinstance(raw.get("minutes"), int) and not isinstance(raw["minutes"], bool):
            out["minutes"] = max(1, min(MAX_MINUTES, raw["minutes"]))
    return out


def save(**change: Any) -> Dict[str, Any]:
    """Change any of them; ValueError on anything else."""
    with _lock:
        cur = load(strict=True)
        for k, v in change.items():
            if k == "initiative" and v in LEVELS:
                cur[k] = v
            elif k == "minutes" and isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= MAX_MINUTES:
                cur[k] = v
            elif k in SWITCHES and isinstance(v, bool):
                cur[k] = v
            elif k in SWITCHES:
                raise ValueError(f"{k} must be true or false.")
            elif k == "initiative":
                raise ValueError("initiative must be off, low, normal or high.")
            elif k == "minutes":
                raise ValueError(f"minutes must be a whole number from 1 to {MAX_MINUTES}.")
            else:
                raise ValueError(f"unknown setting: {k}.")
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        tmp = PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cur, f)
        for again in (0.02, 0.05, 0.1, 0.2, 0.4, 0):        # Windows refuses while somebody is reading it
            try:
                os.replace(tmp, PATH)
                break
            except PermissionError:
                if not again:
                    raise
                time.sleep(again)
        _last.update(path=PATH, raw=dict(cur))
        return cur


def talking() -> bool:
    """May they talk to each other at all?"""
    return load()["talk"]


def level() -> Level:
    if os.environ.get("LUMI_DUO_STREAM", "1") == "0":
        return LEVELS["off"]
    return LEVELS[load()["initiative"]]


def chosen() -> Level:
    """Your setting itself (the urges and exchange lengths follow it)."""
    return LEVELS[load()["initiative"]]
