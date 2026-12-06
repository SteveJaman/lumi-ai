"""
Attitude layer for Lumi's avatar: her persistent mood (modules/mood_engine.py) shows in how she
holds her face between and during sentences.

    smug       head tilted, side-eye, one brow up, lids a little low, a knowing smirk
    annoyed    head down a touch, brows pulled in, narrowed eyes, no smile
    sleepy     heavy lids, head drooping, brows soft
    curious    head tilt the other way, brows up, eyes open
    neutral    nothing

The mood is polled about once a second (snapshot() is an in-memory read) and turned into an
attitude and a strength 0..1. Each frame the offsets ease toward that target, so a mood change
blends in over about a second. Smug and annoyed moods also get "mischief flicks": now and then a
quick, sharp head tilt with narrowed eyes and a smirk that snaps in (~0.1 s) and fades (~1.5 s).

compute_frame (modules/vtubeStudio.py) adds the offsets on top of the idle sway, gaze, brows,
lids and smile; while an explicit emotion tag or speech is playing the attitude is scaled down,
so the sentence's emotion reads first. Pure Python, deterministic with a seeded rng, no I/O.
"""

from __future__ import annotations

import math
import random
from typing import Callable, Dict, Optional, Tuple

CHANNELS = ("head_z", "head_y", "gaze_x", "bly", "bry", "eye_open", "smile")

# Offsets at full strength. head_* in degrees, gaze -1..1, brows / lids / smile in their own units.
ATTITUDES: Dict[str, Dict[str, float]] = {
    "neutral": {},
    "smug":    {"head_z": 6.0, "head_y": 1.5, "gaze_x": 0.35, "bly": 0.25, "bry": -0.1,
                "eye_open": -0.15, "smile": 0.35},
    "annoyed": {"head_z": -3.0, "head_y": -3.0, "gaze_x": -0.2, "bly": -0.3, "bry": -0.3,
                "eye_open": -0.2, "smile": -0.4},
    "sleepy":  {"head_z": 2.0, "head_y": -4.0, "bly": -0.05, "bry": -0.05, "eye_open": -0.3,
                "smile": -0.05},
    "curious": {"head_z": -5.0, "head_y": 2.0, "bly": 0.2, "bry": 0.2, "eye_open": 0.1},
}
FLICK = {"head_z": 9.0, "eye_open": -0.35, "smile": 0.3, "gaze_x": 0.4}
MISCHIEF = ("smug", "annoyed")

POLL_S = 1.0           # mood read interval
BLEND_TAU = 0.6        # seconds for the attitude to ease in or out
FLICK_ATTACK = 0.12
FLICK_DECAY = 1.5
FLICK_GAP = (8.0, 20.0)
BUSY_SCALE = 0.4       # attitude strength while speaking / an emotion tag plays


def attitude_from_mood(s: Dict[str, float]) -> Tuple[str, float]:
    """(attitude, strength 0..1) for a mood_engine snapshot. The strongest feeling wins."""
    def ramp(v, lo, hi):
        return max(0.0, min(1.0, (float(v) - lo) / (hi - lo)))

    cands = [
        ("annoyed", max(ramp(s.get("annoyance", 0), 40, 85),
                        ramp(s.get("interruption_streak", 0), 1, 4))),
        ("smug", ramp(s.get("smugness", 0), 50, 90)),
        ("sleepy", ramp(100 - float(s.get("energy", 60)), 65, 90)),
        ("curious", ramp(s.get("curiosity", 0), 65, 95)),
    ]
    name, strength = max(cands, key=lambda c: c[1])
    return (name, round(strength, 3)) if strength > 0.05 else ("neutral", 0.0)


class PersonalityAnimator:
    def __init__(self, mood: Optional[Callable[[], Dict[str, float]]] = None,
                 rng: Optional[random.Random] = None):
        self._mood = mood if mood is not None else _shared_mood
        self.rng = rng or random.Random()
        self.attitude, self.strength = "neutral", 0.0
        self.cur: Dict[str, float] = {c: 0.0 for c in CHANNELS}
        self._next_poll = 0.0
        self._flick_start: Optional[float] = None
        self._next_flick: Optional[float] = None

    def _poll(self, now: float) -> None:
        if now < self._next_poll:
            return
        self._next_poll = now + POLL_S
        try:
            self.attitude, self.strength = attitude_from_mood(self._mood() or {})
        except Exception:                       # a mood read must never stop the face
            self.attitude, self.strength = "neutral", 0.0

    def _flick(self, now: float) -> float:
        """0..1 envelope of the current mischief flick."""
        if self.attitude not in MISCHIEF or self.strength < 0.3:
            self._next_flick = None
            return self._decay(now)
        if self._next_flick is None:
            self._next_flick = now + self.rng.uniform(*FLICK_GAP)
        if now >= self._next_flick and self._flick_start is None:
            self._flick_start = now
            self._next_flick = now + self.rng.uniform(*FLICK_GAP)
        return self._decay(now)

    def _decay(self, now: float) -> float:
        if self._flick_start is None:
            return 0.0
        age = now - self._flick_start
        if age < FLICK_ATTACK:
            return age / FLICK_ATTACK
        k = math.exp(-(age - FLICK_ATTACK) / (FLICK_DECAY / 3))
        if k < 0.02:
            self._flick_start = None
            return 0.0
        return k

    def update(self, now: float, dt: float, busy: bool = False) -> Dict[str, float]:
        """The offsets for this frame, by channel."""
        self._poll(now)
        scale = self.strength * (BUSY_SCALE if busy else 1.0)
        target = ATTITUDES.get(self.attitude, {})
        k = 1.0 - math.exp(-max(0.0, dt) / BLEND_TAU) if dt > 0 else 0.0
        for c in CHANNELS:
            self.cur[c] += (target.get(c, 0.0) * scale - self.cur[c]) * k
        f = self._flick(now) * (0.5 if busy else 1.0)
        sign = 1.0 if self.attitude == "smug" else -1.0
        out = dict(self.cur)
        if f:
            for c, v in FLICK.items():
                out[c] = out.get(c, 0.0) + v * f * (sign if c in ("head_z", "gaze_x") else 1.0)
        return out


def _shared_mood() -> Dict[str, float]:
    from modules import mood_engine
    return mood_engine.shared().snapshot()
