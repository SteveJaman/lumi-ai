"""
Accessory toggles for Lumi's VTube Studio model (hat, jacket, a frog hat you add later...).

A toggle is a friendly name mapped to a VTube Studio hotkey that switches part of the model on
or off. VTS hotkeys only *toggle*, so Lumi tracks each one's state and fires the hotkey only
when the state has to change. Some hotkeys hide an item (`remove_jacket`), so a toggle has a
sense: +1 "hotkey on = item on", -1 "hotkey on = item off".

    Defaults     DEFAULT_TOGGLES (the ariu model's outfit hotkeys)
    Your own     LUMI.md `## VTube Studio Toggles`, one per line:
                     - frog_hat: ToggleFrogHat @ ctrl+shift+1
                     - jacket: not remove_jacket
                 `not` = the hotkey hides the item; `@ combo` = the key combo bound to the
                 hotkey in VTS (Lumi fires hotkeys by keyboard, see modules/vtubeStudio.py).
                 A line overrides the default of the same name.

Pure Python, no VTS connection: modules/vtubeStudio.py plans a change here, fires the hotkey,
and commits the new state only if firing worked.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, Optional, Tuple

# friendly name -> (VTS hotkey name, sense)
DEFAULT_TOGGLES: Dict[str, Tuple[str, int]] = {
    "hat":             ("hat",                +1),
    "jacket":          ("remove_jacket",      -1),
    "bag":             ("jk_bag",             +1),
    "skirt":           ("skirt",              +1),
    "ponytail_l":      ("hide_ponytail_l",    -1),
    "ponytail_r":      ("hide_ponytail_r",    -1),
    "controller":      ("controller",         +1),
    "heart_eyes":      ("heart_eyes",         +1),
    "spiral_eyes":     ("spiral_eyes",        +1),
    "darkened":        ("darkened",           +1),
}
SECTION = "VTube Studio Toggles"

_NAME = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_LINE = re.compile(r"^\s*[-*]\s+`?([A-Za-z][\w]*)`?\s*:\s*(.+?)\s*$")     # list items only
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_COMBO = re.compile(r"^(?:(?:ctrl|shift|alt|win)\+)*[a-z0-9]$|^(?:(?:ctrl|shift|alt|win)\+)*f\d{1,2}$")


class ToggleError(ValueError):
    pass


def parse_toggles(text: str) -> Tuple[Dict[str, Tuple[str, int]], Dict[str, str]]:
    """({name: (hotkey, sense)}, {hotkey: combo}) from the section's list items. Prose, HTML
    comments and bad lines are skipped."""
    text = _COMMENT.sub("", text or "")
    toggles: Dict[str, Tuple[str, int]] = {}
    combos: Dict[str, str] = {}
    for line in text.splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        name = m.group(1).lower()
        rest = m.group(2).strip().strip("`")
        combo = None
        if "@" in rest:
            rest, combo = (s.strip().strip("`") for s in rest.split("@", 1))
        sense = +1
        if rest.lower().startswith("not "):
            sense, rest = -1, rest[4:].strip()
        hotkey = rest.strip("\"'` ")
        if not _NAME.match(name) or not hotkey or len(hotkey) > 64:
            continue
        toggles[name] = (hotkey, sense)
        if combo and _COMBO.match(combo.lower().replace(" ", "")):
            combos[hotkey.lower()] = combo.lower().replace(" ", "")
    return toggles, combos


def load_config(path: Optional[str] = None) -> Tuple[Dict[str, Tuple[str, int]], Dict[str, str]]:
    """Defaults merged with LUMI.md's toggle section (missing file or section = defaults)."""
    try:
        from modules.harness import config
        text = config.section(SECTION, path)
    except Exception:
        text = ""
    extra, combos = parse_toggles(text)
    return {**DEFAULT_TOGGLES, **extra}, combos


@dataclass
class Plan:
    name: str
    hotkey: str
    combo: Optional[str]
    want_on: bool          # the item's requested state
    hotkey_on: bool        # the hotkey's state that gives it
    fire: bool             # False: already there, nothing to do


class VTSToggleManager:
    """Tracks toggle states and decides when a hotkey has to fire."""

    def __init__(self, toggles: Optional[Dict[str, Tuple[str, int]]] = None,
                 combos: Optional[Dict[str, str]] = None, raw: Optional[Dict[str, bool]] = None):
        if toggles is None:
            toggles, loaded = load_config()
            combos = {**loaded, **(combos or {})}
        self.toggles: Dict[str, Tuple[str, int]] = dict(toggles)
        self.combos: Dict[str, str] = dict(combos or {})
        # hotkey name -> is the hotkey on. Pass the caller's dict to share it (vtubeStudio's
        # emotion hotkeys flip the same hotkeys).
        self._raw: Dict[str, bool] = raw if raw is not None else {}

    # ---- reading ----
    def names(self):
        return list(self.toggles)

    def is_on(self, name: str) -> bool:
        hotkey, sense = self.toggles[name]
        raw = self._raw.get(hotkey, False)
        return raw if sense > 0 else not raw

    def states(self) -> Dict[str, bool]:
        return {n: self.is_on(n) for n in self.toggles}

    def combo(self, hotkey: str, fallback: Optional[Dict[str, str]] = None) -> Optional[str]:
        key = (hotkey or "").lower()
        return self.combos.get(key) or (fallback or {}).get(key)

    # ---- changing ----
    def plan(self, name: str, state: Optional[bool] = None,
             known_hotkeys: Optional[Iterable[str]] = None,
             fallback_combos: Optional[Dict[str, str]] = None) -> Plan:
        """What it takes to put `name` in `state` (None = flip it). Raises ToggleError for an
        unknown name, or a hotkey the loaded model doesn't have and no key combo can reach."""
        key = (name or "").strip().lower()
        if key not in self.toggles:
            raise ToggleError(f"unknown toggle '{name}'. Valid: {', '.join(self.toggles)}")
        hotkey, sense = self.toggles[key]
        combo = self.combo(hotkey, fallback_combos)
        known = {k.lower() for k in known_hotkeys} if known_hotkeys else None
        if known is not None and hotkey.lower() not in known and not combo:
            raise ToggleError(f"the VTube Studio model has no hotkey named '{hotkey}' for '{key}'")
        want = (not self.is_on(key)) if state is None else bool(state)
        hotkey_on = want if sense > 0 else not want
        return Plan(key, hotkey, combo, want, hotkey_on, self._raw.get(hotkey, False) != hotkey_on)

    def commit(self, plan: Plan) -> None:
        """Record that the plan's hotkey fired (call only when firing worked)."""
        self._raw[plan.hotkey] = plan.hotkey_on

    def set(self, name: str, state: Optional[bool], fire: Callable[[Plan], bool],
            known_hotkeys: Optional[Iterable[str]] = None,
            fallback_combos: Optional[Dict[str, str]] = None) -> Tuple[bool, bool, Optional[str]]:
        """Plan, fire if needed, commit. (changed, item state now, error or None)."""
        try:
            p = self.plan(name, state, known_hotkeys, fallback_combos)
        except ToggleError as e:
            return False, False, str(e)
        if not p.fire:
            return False, p.want_on, None
        if not fire(p):
            return False, self.is_on(p.name), f"firing hotkey '{p.hotkey}' failed"
        self.commit(p)
        return True, p.want_on, None

    def resync(self, states: Dict[str, bool]) -> None:
        """Take the user's word for what is on now (the web panel's resync)."""
        for name, on in (states or {}).items():
            key = (name or "").strip().lower()
            if key in self.toggles:
                hotkey, sense = self.toggles[key]
                self._raw[hotkey] = bool(on) if sense > 0 else not bool(on)


_names_cache: Optional[Tuple[str, ...]] = None


def toggle_names() -> Tuple[str, ...]:
    """Every configured toggle name (defaults + LUMI.md), read once per process."""
    global _names_cache
    if _names_cache is None:
        _names_cache = tuple(load_config()[0])
    return _names_cache
