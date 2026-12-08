"""How hard Lumi thinks: low, medium or high.

One setting for everyone, saved in data/tasks/thinking_level.json and changed from the web
chat's 🧠 chip (POST /api/thinking), `!think low|medium|high` in the chat, or `!think` /
`/think` on Discord (people who can manage the server). It trades speed for depth:

    low     fastest: no model "thinking" pass, puzzles stay on the chat model, and photos
            get a short read at a smaller size
    medium  the usual routing (default)
    high    puzzles, math and photo questions go to the Professor model (LUMI.md
            ## Model Roster) with thinking on, and photos are read at full size in detail

Small talk is never slowed down by "high": only the turns that need reasoning change.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Optional, Tuple

from constants import DATA_ROOT

LEVELS = ("low", "medium", "high")
DEFAULT = "medium"
STATE_PATH = os.path.join(DATA_ROOT, "tasks", "thinking_level.json")

_ALIASES = {"l": "low", "lo": "low", "fast": "low", "quick": "low",
            "m": "medium", "med": "medium", "mid": "medium", "normal": "medium", "default": "medium",
            "h": "high", "hi": "high", "deep": "high", "max": "high"}
_ICON = {"low": "⚡", "medium": "🧠", "high": "🔬"}
_WHAT = {
    "low": "fastest replies; photos get a quick read",
    "medium": "the usual balance of speed and care",
    "high": "puzzles, math and photos get the Professor model with thinking on (slower)",
}

_lock = threading.Lock()
_cache: Optional[str] = None


def normalize(level) -> Optional[str]:
    """'Med', 'HIGH', 'fast'… -> one of LEVELS, or None."""
    s = str(level or "").strip().lower()
    return s if s in LEVELS else _ALIASES.get(s)


def get() -> str:
    """The current level."""
    global _cache
    if _cache is not None:
        return _cache
    level = DEFAULT
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            level = normalize(json.load(f).get("level")) or DEFAULT
    except (OSError, ValueError, AttributeError):
        pass
    _cache = level
    return level


def set_level(level) -> str:
    """Save a new level; ValueError for anything that isn't low, medium or high."""
    global _cache
    lv = normalize(level)
    if lv is None:
        raise ValueError("Thinking level must be low, medium or high.")
    with _lock:
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        tmp = STATE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"level": lv}, f)
        os.replace(tmp, STATE_PATH)
        _cache = lv
    return lv


def describe(level: Optional[str] = None) -> str:
    lv = normalize(level) or get()
    return f"{_ICON[lv]} Thinking: {lv} ({_WHAT[lv]})"


def command(arg: str) -> str:
    """The reply to `!think [low|medium|high]`."""
    arg = (arg or "").strip()
    if not arg:
        return describe() + ". Change it with !think low, !think medium or !think high."
    try:
        lv = set_level(arg)
    except ValueError as e:
        return str(e)
    return "Set. " + describe(lv) + "."


def vision_options(level: Optional[str] = None) -> Tuple[int, int]:
    """(longest image side in pixels, most words the vision model may write) for a photo."""
    lv = normalize(level) or get()
    return {"low": (1024, 700), "medium": (1600, 1500), "high": (2048, 2500)}[lv]


def adjust(level: Optional[str], *, category: Optional[str], has_image: bool, model: str,
           think, mouth_model: Optional[str], professor_model: Optional[str]):
    """(model, think) for a chat turn once the level is applied.

    category is the router's (None when it didn't run); has_image is a photo on this turn."""
    lv = normalize(level) or get()
    if lv == "low":
        if category == "REASONING" and mouth_model:
            model = mouth_model
        return model, False
    if lv == "high" and (has_image or category == "REASONING"):
        return (professor_model or model), True
    return model, think
