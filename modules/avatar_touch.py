"""
Touch reactions for Lumi's avatar and desktop pet (Phase 3).

A tap or drag on a zone of the avatar (head, cheek, ear, body) makes her flinch,
change expression and sometimes speak. This module is only the logic: it turns
(zone, action) into a Reaction the caller applies. The island and the web Stage
send the input; modules/vts_motion.py's EmotionState takes the tag, and the
prompter writes any line (so the words stay in her persona, not here).

    on_avatar_interact(zone, action, now) -> Reaction | None
        None: unknown input, or that zone is still cooling down.
    Reaction.emotion   a tag EmotionState knows (vts_motion.EMOTION_VAD), or None
    Reaction.flinch    impulse per body channel, e.g. {"head_tilt": 0.5}
    Reaction.say       True when she may say something short about it

Limits (v1.2 touch policy): one reaction per avatar every LUMI_TOUCH_COOLDOWN_S
(default 20 s), so rapid taps give one reaction; `LUMI_TOUCH_COOLDOWN_S=0` goes back
to the old one-per-zone-every-ZONE_COOLDOWN_S rule. At most one spoken reaction
every SPEECH_COOLDOWN_S either way, and a drag only leans her and never makes her
speak. While a reply is playing (speaking=True) a touch is ignored and uses no
cooldown: a tap never interrupts her line.

Each avatar ("lumi", "lux") has one gate (gate_for), shared by her VTube Studio
controller and her web fallback face, so the two can't double-react.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

ZONES = ("head", "cheek", "ear", "body")
ACTIONS = ("pat", "poke", "drag")

ZONE_COOLDOWN_S = 2.0            # the old per-zone rule (LUMI_TOUCH_COOLDOWN_S=0)
SPEECH_COOLDOWN_S = 20.0
TOUCH_COOLDOWN_S = 20.0          # default per-avatar cooldown
MAX_TOUCH_COOLDOWN_S = 600.0
IMPULSE_TAU_S = 0.35             # how fast a flinch dies away


@dataclass(frozen=True)
class Reaction:
    emotion: Optional[str]
    flinch: Dict[str, float] = field(default_factory=dict)
    say: bool = False


# (zone, action) -> reaction. Drags are handled separately (any zone).
RULES: Dict[Tuple[str, str], Reaction] = {
    ("head", "pat"):   Reaction("embarrassed", {"head_tilt": 0.5}, say=True),
    ("cheek", "poke"): Reaction("embarrassed", {"head_tilt": -0.2}, say=True),
    ("head", "poke"):  Reaction("surprised", {"head_tilt": -0.4}, say=True),
    ("body", "poke"):  Reaction("surprised", {"body_bounce": 0.6}, say=True),
    ("body", "pat"):   Reaction("happy", {"body_bounce": 0.2}, say=False),
    ("ear", "poke"):   Reaction("scared", {"head_tilt": 0.8}, say=True),
}
DRAG = Reaction(None, {"lean": 0.3}, say=False)


class Impulse:
    """A flinch that starts at `amount` and decays exponentially to zero."""

    def __init__(self):
        self.amount = 0.0
        self.start = 0.0

    def start_at(self, amount: float, now: float) -> None:
        self.amount, self.start = float(amount), float(now)

    def value(self, now: float) -> float:
        return self.amount * math.exp(-max(0.0, now - self.start) / IMPULSE_TAU_S)


def touch_cooldown_s() -> float:
    """LUMI_TOUCH_COOLDOWN_S (0-600, default 20). 0 = the old per-zone 2 s rule."""
    raw = os.environ.get("LUMI_TOUCH_COOLDOWN_S", "").strip()
    try:
        value = float(raw) if raw else TOUCH_COOLDOWN_S
    except ValueError:
        return TOUCH_COOLDOWN_S
    if value != value:                       # NaN
        return TOUCH_COOLDOWN_S
    return max(0.0, min(MAX_TOUCH_COOLDOWN_S, value))


class TouchGate:
    """The avatar's touch cooldown and speech cooldown. One instance per avatar (gate_for).
    cooldown_s None reads LUMI_TOUCH_COOLDOWN_S on every touch."""

    def __init__(self, cooldown_s: Optional[float] = None):
        self.cooldown_s = cooldown_s
        self._zone_at: Dict[str, float] = {}
        self._any_at: Optional[float] = None
        self._speech_at: Optional[float] = None

    def cooldown(self) -> float:
        return touch_cooldown_s() if self.cooldown_s is None else max(0.0, float(self.cooldown_s))

    def remaining(self, now: float) -> float:
        """Seconds until the avatar reacts again (0 when she would now)."""
        cd = self.cooldown()
        if cd <= 0 or self._any_at is None:
            return 0.0
        return max(0.0, cd - (now - self._any_at))

    def allow(self, zone: str, now: float) -> bool:
        cd = self.cooldown()
        if cd > 0:
            if self._any_at is not None and now - self._any_at < cd:
                return False
            self._any_at = now
            self._zone_at[zone] = now
            return True
        last = self._zone_at.get(zone)
        if last is not None and now - last < ZONE_COOLDOWN_S:
            return False
        self._zone_at[zone] = now
        return True

    def speech_allowed(self, now: float) -> bool:
        if self._speech_at is not None and now - self._speech_at < SPEECH_COOLDOWN_S:
            return False
        self._speech_at = now
        return True


_gate = TouchGate()
_gates: Dict[str, TouchGate] = {}


def gate_for(avatar: str) -> TouchGate:
    """The one gate of this avatar ("lumi", "lux"), shared by her VTS face and her web face."""
    key = (avatar or "lumi").strip().lower() or "lumi"
    if key not in _gates:
        _gates[key] = TouchGate()
    return _gates[key]


def reset_gates() -> None:
    """Forget every avatar's cooldowns (tests)."""
    _gates.clear()
    global _gate
    _gate = TouchGate()


def on_avatar_interact(zone: str, action: str, now: float, gate: Optional[TouchGate] = None,
                       speaking: bool = False) -> Optional[Reaction]:
    """speaking: a reply is playing. The touch is then ignored (no reaction, no cooldown used)."""
    g = gate or _gate
    if zone not in ZONES or action not in ACTIONS:
        return None
    base = DRAG if action == "drag" else RULES.get((zone, action))
    if base is None or speaking or not g.allow(zone, now):
        return None
    say = base.say and g.speech_allowed(now)
    return Reaction(base.emotion, dict(base.flinch), say=say)
