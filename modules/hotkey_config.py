"""
Central hotkey config (Settings -> Hotkeys). Defaults live here; the user's overrides live in
data/hotkeys.json. A bad or missing file falls back to the defaults, never to nothing.

Format: pynput style, modifiers in angle brackets and fixed order: "<ctrl>+<alt>+m", "<alt>+<shift>+c".
A bare key is "\\" (mic toggle) or a named key ("<space>", "<esc>", "<f1>"). Normalized once here, so the
UI, the JSON file and the pynput listeners all agree.
"""

from __future__ import annotations

import json
import os
import re
import threading
from typing import Dict, List, Optional, Tuple

from constants import WORKSPACE_ROOT

PATH = os.path.join(WORKSPACE_ROOT, "data", "hotkeys.json")
_lock = threading.Lock()

MODIFIERS = ("ctrl", "alt", "shift")
NAMED = {"space", "esc", "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12"}
BANNED_BARE = {"enter", "tab", "backspace", "space", "esc"}

# Actions the user can change. `live` = applied without a restart. `readonly` = shown, not changed.
ACTIONS: Dict[str, dict] = {
    "mute_and_stop": {"label": "Stop and mute", "desc": "Cuts her off mid-sentence and toggles the mic.",
                      "default": "<ctrl>+<alt>+m", "live": True},
    "swap_persona": {"label": "Swap Lux on or off", "desc": "Switches Lux on or off in the chat.",
                     "default": "<ctrl>+<alt>+s", "live": True},
    "push_to_talk": {"label": "Push to talk", "desc": "Hold to let the PC mic hear you.",
                     "default": "<ctrl>+<alt>+p", "live": True, "toggle": True},
    "mic_toggle": {"label": "Mic on or off", "desc": "Turns the PC mic on or off. The \\ key works on its own here.",
                   "default": "\\", "live": True, "bare_ok": True},
    "screen_lasso": {"label": "Circle to ask", "desc": "Draw a loop on the screen and ask her about it.",
                     "default": "<alt>+<shift>+c", "live": True},
    "pc_control": {"label": "PC control", "desc": "Opens the bar to tell her what to do on your PC. Press again to stop her.",
                   "default": "<ctrl>+<alt>+c", "live": True},
    "voice_call": {"label": "Voice call", "desc": "Press both together to start or end a call.",
                   "default": "<alt_l>+<alt_r>", "readonly": True},
    "double_esc": {"label": "Emergency halt", "desc": "Press Esc twice to stop her while she controls your PC.",
                   "default": "<esc>+<esc>", "readonly": True, "locked": True},
    "island_shortcut": {"label": "Open the Island", "desc": "Shows or hides Lumi Island. Change it in the Island app.",
                        "default": "<alt>+<space>", "readonly": True},
    "local_shortcut": {"label": "Get her attention", "desc": "Has her speak up right away, with no new message.",
                       "default": "<ctrl>+<shift>+<space>", "readonly": True},
}

_TOKEN = re.compile(r"^<([a-z0-9_]+)>$")


def defaults() -> Dict[str, str]:
    return {k: v["default"] for k, v in ACTIONS.items()}


def normalize(combo: str) -> Optional[str]:
    """'Ctrl+Alt+M', '<ctrl>+<alt>+m', 'alt+shift+c' -> '<ctrl>+<alt>+m' (or None when unreadable)."""
    if not isinstance(combo, str):
        return None
    raw = combo.strip()
    if raw == "\\":
        return "\\"
    parts = [p.strip().strip("<>").lower() for p in raw.replace("+", " + ").split("+")]
    parts = [p for p in parts if p]
    if not parts:
        return None
    if parts == ["alt_l", "alt_r"]:
        return "<alt_l>+<alt_r>"
    *mods, key = parts
    if any(m not in MODIFIERS for m in mods) or len(set(mods)) != len(mods):
        return None
    if key in ("alt_l", "alt_r") or key in MODIFIERS:
        return None
    if not (len(key) == 1 and (key.isalnum() or key == "\\") or key in NAMED):
        return None
    ordered = [f"<{m}>" for m in MODIFIERS if m in mods]
    key_tok = f"<{key}>" if key in NAMED else key
    return "+".join(ordered + [key_tok])


def tokens(combo: str) -> Tuple[List[str], str]:
    """Normalized combo -> (modifier names, key name): ('<ctrl>+<alt>+m') -> (['ctrl','alt'], 'm')."""
    parts = combo.split("+")
    key = parts[-1].strip("<>")
    mods = [p.strip("<>") for p in parts[:-1]]
    return mods, key


def validate(bindings: Dict[str, str]) -> Tuple[Dict[str, str], List[dict]]:
    """Returns (normalized bindings, problems). A problem is {action, code, message}; code is 'invalid',
    'bare', 'duplicate' or 'locked'. Problems block saving when they are errors (not warnings)."""
    out: Dict[str, str] = {}
    problems: List[dict] = []
    for action, raw in bindings.items():
        meta = ACTIONS.get(action)
        if meta is None:
            problems.append({"action": action, "code": "invalid", "message": "Unknown action."})
            continue
        if meta.get("readonly"):
            problems.append({"action": action, "code": "locked",
                             "message": f"{meta['label']} can't be changed here."})
            continue
        combo = normalize(raw)
        if combo is None:
            problems.append({"action": action, "code": "invalid",
                             "message": f"'{raw}' isn't a shortcut Lumi understands."})
            continue
        mods, key = tokens(combo) if combo != "\\" else ([], "\\")
        if combo != "\\" and not mods and (key in BANNED_BARE or key.isalnum()):
            problems.append({"action": action, "code": "bare",
                             "message": f"'{raw}' would catch everything you type. Add Ctrl or Alt."})
            continue
        if combo == "\\" and not meta.get("bare_ok"):
            problems.append({"action": action, "code": "bare",
                             "message": "A bare key would catch everything you type."})
            continue
        out[action] = combo
    # Duplicates across enabled actions, including the read-only ones.
    seen: Dict[str, str] = {}
    for action, meta in ACTIONS.items():
        combo = out.get(action) or (meta["default"] if meta.get("readonly") else None)
        if combo is None:
            continue
        norm = normalize(combo) or combo
        if norm in seen:
            problems.append({"action": action, "code": "duplicate",
                             "message": f"{combo} is already used by {ACTIONS[seen[norm]]['label']}."})
        else:
            seen[norm] = action
    return out, problems


def _read() -> dict:
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load() -> Dict[str, object]:
    """Effective bindings: the saved ones where valid, else the default, per action. Never raises."""
    saved = _read()
    combos = dict(defaults())
    enabled = {}
    for action, meta in ACTIONS.items():
        if meta.get("readonly"):
            continue
        val = saved.get(action)
        if isinstance(val, str):
            norm = normalize(val)
            if norm and not any(p["action"] == action for p in validate({action: norm})[1]):
                combos[action] = norm
        if meta.get("toggle"):
            flag = saved.get(f"{action}_enabled")
            enabled[action] = bool(flag) if isinstance(flag, bool) else _push_to_talk_env()
    # the saved file may have duplicates: drop the later ones back to their default
    clean, problems = validate({a: combos[a] for a in combos if not ACTIONS[a].get("readonly")})
    for p in problems:
        if p["code"] in ("duplicate", "bare", "invalid"):
            combos[p["action"]] = ACTIONS[p["action"]]["default"]
    for a in combos:
        if a in clean:
            combos[a] = clean[a]
    return {"bindings": combos, "enabled": enabled}


def _push_to_talk_env() -> bool:
    return os.environ.get("LUMI_PUSH_TO_TALK", "0").strip().lower() in ("1", "on", "true", "yes")


def save(bindings: Dict[str, str], enabled: Optional[Dict[str, bool]] = None) -> Tuple[bool, List[dict]]:
    """Validate, then write data/hotkeys.json. Returns (ok, problems). Nothing is written on errors."""
    current = load()["bindings"]
    merged = {a: current[a] for a in current if not ACTIONS[a].get("readonly")}
    merged.update(bindings)
    clean, problems = validate(merged)
    problems = [p for p in problems if p["action"] in bindings or p["code"] == "duplicate"]
    if problems:
        return False, problems
    clean = {a: clean[a] for a in bindings if a in clean}
    before, data = _read(), {}
    for action in ACTIONS:
        if ACTIONS[action].get("readonly"):
            continue
        data[action] = clean.get(action, current[action])
        flag = before.get(f"{action}_enabled")           # a switch you set earlier stays as it was
        if ACTIONS[action].get("toggle") and isinstance(flag, bool):
            data[f"{action}_enabled"] = flag
    for action, flag in (enabled or {}).items():
        if action in ACTIONS and ACTIONS[action].get("toggle"):
            data[f"{action}_enabled"] = bool(flag)
    with _lock:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        tmp = PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, PATH)
    return True, problems


def reset(actions: Optional[List[str]] = None) -> None:
    """Reset the named unlocked actions (or all) to their defaults; keeps the rest of the file."""
    saved = _read()
    for action, meta in ACTIONS.items():
        if meta.get("readonly") or (actions and action not in actions):
            continue
        saved.pop(action, None)
        saved.pop(f"{action}_enabled", None)
    with _lock:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        with open(PATH, "w", encoding="utf-8") as f:
            json.dump(saved, f, indent=2)


def pretty(combo: str) -> str:
    """'<ctrl>+<alt>+m' -> 'Ctrl+Alt+M' for log lines."""
    if combo == "\\":
        return "\\"
    names = {"alt_l": "Left Alt", "alt_r": "Right Alt", "esc": "Esc", "space": "Space"}
    out = []
    for part in combo.split("+"):
        t = part.strip("<>")
        out.append(names.get(t) or (t.upper() if len(t) == 1 or t.startswith("f") else t.capitalize()))
    return "+".join(out)


def saved(action: str) -> Optional[str]:
    """The user's own saved value for one action, or None when they never changed it."""
    val = _read().get(action)
    return normalize(val) if isinstance(val, str) and normalize(val) else None


def describe() -> List[dict]:
    """Rows for the UI and GET /api/settings/hotkeys."""
    eff = load()
    rows = []
    for action, meta in ACTIONS.items():
        combo = eff["bindings"].get(action, meta["default"])
        rows.append({
            "action": action, "label": meta["label"], "desc": meta["desc"],
            "binding": combo, "default": meta["default"],
            "enabled": eff["enabled"].get(action, True),
            "toggle": bool(meta.get("toggle")), "locked": bool(meta.get("locked")),
            "readonly": bool(meta.get("readonly")), "live": bool(meta.get("live")),
            "bare_ok": bool(meta.get("bare_ok")),
        })
    return rows
