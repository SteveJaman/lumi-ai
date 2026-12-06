"""
Attitude layer for Lumi's avatar: her persistent mood (modules/mood_engine.py) shows in how she
holds her face between and during sentences.

    bratty     her resting face: a small head tilt, one brow up, a little smirk, bright eyes
    smug       head tilted, side-eye, one brow up, lids a little low, a knowing smirk
    annoyed    a pout: head turned away, side-eye, brows slightly in, mouth down a touch
    sleepy     heavy lids, head drooping, brows soft
    curious    head tilt the other way, brows up, eyes open
    neutral    nothing (only when the mood can't be read)

The mood is polled about once a second (snapshot() is an in-memory read) and turned into an
attitude and a strength 0..1; with no strong feeling she is bratty. Each frame the offsets ease
toward that target, so a mood change blends in over about a second.

Mischief flicks keep her lively: now and then a quick move snaps in (~0.1 s) and fades (~1.5 s).
    smirk   sharp head tilt, narrowed eyes, smirk         (smug, bratty)
    tease   brows up, eyes wide, grin, chin up             (bratty)
    hmph    head turned away, eyes shut, little pout       (annoyed, bratty)
Bratty flicks come every 5-12 s in a random direction; smug and annoyed every 8-20 s.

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
    "bratty":  {"head_z": 3.5, "head_y": 1.0, "gaze_x": 0.12, "bly": 0.15, "bry": -0.02,
                "eye_open": 0.04, "smile": 0.22},
    "smug":    {"head_z": 6.0, "head_y": 1.5, "gaze_x": 0.35, "bly": 0.25, "bry": -0.1,
                "eye_open": -0.15, "smile": 0.4},
    "annoyed": {"head_z": -5.0, "head_y": -1.0, "gaze_x": -0.4, "bly": -0.12, "bry": -0.08,
                "eye_open": -0.08, "smile": -0.12},
    "sleepy":  {"head_z": 2.0, "head_y": -4.0, "bly": -0.05, "bry": -0.05, "eye_open": -0.3,
                "smile": -0.05},
    "curious": {"head_z": -5.0, "head_y": 2.0, "bly": 0.2, "bry": 0.2, "eye_open": 0.1},
}
FLICKS: Dict[str, Dict[str, float]] = {
    "smirk": {"head_z": 9.0, "eye_open": -0.35, "smile": 0.3, "gaze_x": 0.4},
    "tease": {"head_y": 2.5, "bly": 0.35, "bry": 0.35, "eye_open": 0.15, "smile": 0.35},
    "hmph":  {"head_z": 8.0, "head_y": 2.0, "gaze_x": 0.5, "eye_open": -0.5, "smile": -0.1},
}
FLICK = FLICKS["smirk"]
MISCHIEF: Dict[str, Tuple[str, ...]] = {"smug": ("smirk",), "annoyed": ("hmph",),
                                        "bratty": ("smirk", "tease", "hmph")}
SIDED = ("head_z", "gaze_x")          # channels a flick mirrors when it goes the other way

POLL_S = 1.0           # mood read interval
BLEND_TAU = 0.6        # seconds for the attitude to ease in or out
FLICK_ATTACK = 0.12
FLICK_DECAY = 1.5
FLICK_GAP = (8.0, 20.0)
LIVELY_GAP = (5.0, 12.0)   # bratty flicks come more often
BUSY_SCALE = 0.4       # attitude strength while speaking / an emotion tag plays
FEELING_MIN = 0.35     # below this the feeling doesn't show and she's just bratty


def attitude_from_mood(s: Dict[str, float]) -> Tuple[str, float]:
    """(attitude, strength 0..1) for a mood_engine snapshot. The strongest feeling wins; with no
    strong feeling she is bratty."""
    def ramp(v, lo, hi):
        return max(0.0, min(1.0, (float(v) - lo) / (hi - lo)))

    cands = [
        ("annoyed", max(ramp(s.get("annoyance", 0), 55, 95),
                        ramp(s.get("interruption_streak", 0), 2, 5))),
        ("smug", ramp(s.get("smugness", 0), 50, 90)),
        ("sleepy", ramp(100 - float(s.get("energy", 60)), 65, 90)),
        ("curious", ramp(s.get("curiosity", 0), 65, 95)),
    ]
    name, strength = max(cands, key=lambda c: c[1])
    return (name, round(strength, 3)) if strength >= FEELING_MIN else ("bratty", 1.0)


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
        self._flick_kind, self._flick_sign = "smirk", 1.0

    def _poll(self, now: float) -> None:
        if now < self._next_poll:
            return
        self._next_poll = now + POLL_S
        try:
            self.attitude, self.strength = attitude_from_mood(self._mood() or {})
        except Exception:                       # a mood read must never stop the face
            self.attitude, self.strength = "neutral", 0.0

    def _gap(self) -> float:
        return self.rng.uniform(*(LIVELY_GAP if self.attitude == "bratty" else FLICK_GAP))

    def _flick(self, now: float) -> float:
        """0..1 envelope of the current mischief flick."""
        kinds = MISCHIEF.get(self.attitude)
        if not kinds or self.strength < 0.3:
            self._next_flick = None
            return self._decay(now)
        if self._next_flick is None:
            self._next_flick = now + self._gap()
        if now >= self._next_flick and self._flick_start is None:
            self._flick_start = now
            self._next_flick = now + self._gap()
            self._flick_kind = kinds[0] if len(kinds) == 1 else self.rng.choice(kinds)
            self._flick_sign = {"smug": 1.0, "annoyed": -1.0}.get(self.attitude) or self.rng.choice((1.0, -1.0))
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
        out = dict(self.cur)
        if f:
            for c, v in FLICKS[self._flick_kind].items():
                out[c] = out.get(c, 0.0) + v * f * (self._flick_sign if c in SIDED else 1.0)
        return out


def _shared_mood() -> Dict[str, float]:
    from modules import mood_engine
    return mood_engine.shared().snapshot()
