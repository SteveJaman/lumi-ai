"""Milestone 4 glue: the sisters' own state steering Duo, without extra model calls.

- Theory of mind (modules/persona_state.py): every Duo line nudges how the listener
  feels about the speaker (trust, annoyance, jealousy); her intent (provoke, comfort,
  ignore) then weights her next turn type and target, and one line goes in her prompt.
- Live events (modules/live_events.py): a game moment becomes a LiveEvent, and the
  commentator's prompt gets the speaking sister's own reaction note.
- Prosody (modules/prosody.py, `## Prosody` in LUMI.md / LUX.md): her pause length
  stretches the beat before her Duo lines and her backchannel rate weights 1-3 word
  reactions.

Everything here is best effort: when it's off (LUMI_TOM=0, off in tests) or anything
fails, callers get the neutral answer and behave as before.
"""
from __future__ import annotations

import os
from typing import Dict, Optional

from modules import persona_registry as _reg

_PAIR = ("lumi", "lux")
_BASE_BACKCHANNEL = 0.25        # Lumi's default rate: weights are relative to it
_BASE_PAUSE_MS = 250.0


def on() -> bool:
    return os.environ.get("LUMI_TOM", "1") != "0"


def _pid(speaker: str) -> str:
    return _reg.persona_of(speaker)


def _partner(pid: str) -> str:
    return "lux" if pid == "lumi" else "lumi"


def turn_weights(speaker: str) -> Optional[Dict[str, float]]:
    """{"backchannel", "snipe", "reply", "monologue"} multipliers for her next turn, or None."""
    if not on():
        return None
    try:
        from modules import persona_state, prosody
        pid = _pid(speaker)
        w = dict(persona_state.turn_bias(pid, _partner(pid))["turn_type_weights"])
        rate = prosody.profile(pid).backchannel_rate
        w["backchannel"] = w.get("backchannel", 1.0) * max(0.0, rate) / _BASE_BACKCHANNEL
        return w
    except Exception:
        return None


def user_share(speaker: str, base: float) -> float:
    """How often she aims at you rather than her sister, after her sister spoke."""
    if not on():
        return base
    try:
        from modules import persona_state
        pid = _pid(speaker)
        partner = _partner(pid)
        tw = persona_state.turn_bias(pid, partner)["target_weights"]
        u = base * float(tw.get("User", 1.0))
        p = (1.0 - base) * float(tw.get(_reg.display(partner), 1.0))
        return u / (u + p) if (u + p) > 0 else base
    except Exception:
        return base


def observe(speaker: str, text: str, target: str = "") -> None:
    """A line was said: each sister who heard it updates how she feels about the other.
    speaker is "user", "lumi" or "shadow"; target "User", "Lumi" or "Lux" (or "")."""
    if not on() or not (text or "").strip():
        return
    try:
        from modules import persona_state
        if speaker == "user":
            for pid in _PAIR:
                aimed = target or ("" if not _reg.first_named(text, (pid,)) else _reg.display(pid))
                persona_state.nudge_from_line(pid, _partner(pid), text, aimed or "User", speaker="user")
            return
        sp = _pid(speaker)
        listener = _partner(sp)
        persona_state.nudge_from_line(listener, sp, text, target or "User", speaker="partner")
    except Exception:
        pass


def prompt_lines(speaker: str) -> str:
    """Her feelings about her sister, for her Duo prompt, or ""."""
    if not on():
        return ""
    try:
        from modules import persona_state
        pid = _pid(speaker)
        return persona_state.prompt_line(pid, _partner(pid))
    except Exception:
        return ""


def gap_scale(speaker: str) -> float:
    """Her beat before a Duo line, relative to Lumi's default pause."""
    if not on() or not speaker:
        return 1.0
    try:
        from modules import prosody
        return max(0.2, min(4.0, prosody.profile(_pid(speaker)).pause_ms / _BASE_PAUSE_MS))
    except Exception:
        return 1.0


_PRIORITY_SALIENCE = {"low": 0.3, "normal": 0.55, "high": 0.85}


def game_reaction(ev: dict, speaker: str = "lumi") -> str:
    """A normalized game event (modules/game_events.normalize) as a LiveEvent, filtered
    through the speaking sister's own state: her reaction note, or ""."""
    if not on():
        return ""
    try:
        from modules import live_events, persona_state
        pid = _pid(speaker)
        event = live_events.make("game", str(ev.get("game") or "game"), str(ev.get("event") or ""),
                                 tags=(str(ev.get("priority") or "normal"),), to="all",
                                 salience=_PRIORITY_SALIENCE.get(ev.get("priority"), 0.5))
        return live_events.reaction_line(event, pid, persona_state.load(pid))
    except Exception:
        return ""
