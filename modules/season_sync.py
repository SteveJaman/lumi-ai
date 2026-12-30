"""The web app's seasonal choice, for an Island set to "Same as the web app" (docs/seasonal-experiences.md).

The web app keeps the choice in its own browser. When you change it on this PC it sends the part an Island needs: which look,
on which days (web/seasonal.js sharedPrefs); never a birthday or a region. Kept in data/tasks/season_sync.json and told to every
UI as "season_update". The Island works out the day by itself, so midnight needs nobody."""

from __future__ import annotations

import json
import os
import re
import threading
from typing import Any, Dict, Optional

from constants import DATA_ROOT, WORKSPACE_ROOT

PATH = os.path.join(DATA_ROOT, "tasks", "season_sync.json")
CALENDAR = os.path.join(WORKSPACE_ROOT, "web", "art", "seasonal", "calendar.json")
_SEEN = re.compile(r"[a-z][a-z0-9-]{0,39}:\d{4}")
_DAY = re.compile(r"(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])")
_lock = threading.Lock()


def _looks() -> Dict[str, bool]:
    """{id: does it have fixed dates}"""
    try:
        with open(CALENDAR, encoding="utf-8") as f:
            return {t["id"]: isinstance(t.get("window"), list) for t in json.load(f)["themes"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def clean(raw: Any) -> Optional[Dict[str, Any]]:
    """The choice with only the fields an Island uses, or None when it isn't one."""
    if not isinstance(raw, dict) or raw.get("version") != 1:
        return None
    if not all(isinstance(raw.get(k), bool) for k in ("enabled", "characterArt")) or raw.get("mode") not in ("auto", "manual"):
        return None
    looks = _looks()
    if raw.get("manualId") not in looks:
        return None
    ranges, out = raw.get("ranges"), raw.get("excludedIds")
    seen = raw.get("suppressed")
    return {
        "version": 1, "enabled": raw["enabled"], "characterArt": raw["characterArt"], "mode": raw["mode"], "manualId": raw["manualId"],
        "excludedIds": sorted({x for x in out if isinstance(x, str) and x in looks}) if isinstance(out, list) else [],
        "suppressed": seen if isinstance(seen, str) and _SEEN.fullmatch(seen) else "",
        "ranges": {k: list(v) for k, v in ranges.items() if looks.get(k) and isinstance(v, list) and len(v) == 2
                   and all(isinstance(d, str) and _DAY.fullmatch(d) for d in v)} if isinstance(ranges, dict) else {},
    }


def current() -> Optional[Dict[str, Any]]:
    try:
        with open(PATH, encoding="utf-8") as f:
            return clean(json.load(f))
    except (OSError, ValueError):
        return None


def set_choice(raw: Any) -> Dict[str, Any]:
    choice = clean(raw)
    if choice is None:
        raise ValueError("That isn't a seasonal choice.")
    with _lock:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        tmp = PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(choice, f)
        os.replace(tmp, PATH)
    from modules import ui_sync
    ui_sync.broadcast("season_update", {"season": choice})
    return choice
