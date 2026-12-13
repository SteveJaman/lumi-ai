"""The Duo room: what Lumi and Lux both know about the conversation's pace (modules/duo.py).

- heat: how hostile and quick the last few lines were (0..1). Insults, "no, you", short lines and
  "!" raise it; it fades by 40% a line. Above 0.7 every turn is a one-line snipe.
- banter_budget: lines left in a `!duo` talk (None outside one).
- pacing_state: NORMAL, REFLECTIVE (a monologue was just told: the next speaker waits until it has
  been spoken to the end, and Lumi takes 500-800 ms before answering you), RAPID (three snipes in a
  row: the next snipe is written while the last is still being spoken), CHAOTIC (a line was written
  over the other one's voice like that).
- Reply delay before answering you ("VAD skip"): each persona's `skip_threshold_ms` in the
  `## Duo Pacing` section of LUMI.md and LUX.md (Lumi 500-800 ms, only while REFLECTIVE; Lux 0).
- Target: who a line is aimed at (User, Lumi or Lux), shown to the model as `[Target: ...]`.

Nothing here calls a model. State lives in memory for this run only.
"""

from __future__ import annotations

import os
import random
import re
import threading
import time
from typing import Optional, Tuple

BACKCHANNEL, SNIPE, MONOLOGUE, REPLY = "BACKCHANNEL", "SNIPE", "MONOLOGUE", "REPLY"
NORMAL, RAPID, REFLECTIVE, CHAOTIC = "NORMAL", "RAPID", "REFLECTIVE", "CHAOTIC"
NAMES = {"user": "User", "lumi": "Lumi", "shadow": "Lux"}

# How each turn type is asked for, and how much of a reply is kept (sentences, words).
TURN_TEXT = {
    BACKCHANNEL: "React in one to three words only, like \"mm\", \"oh?\", \"ha, fair\" or \"ugh, fine\".",
    SNIPE: "One short, sharp sentence only.",
    MONOLOGUE: ("You are assigned a MONOLOGUE. You MUST write between 3 and 6 sentences. Even if you are "
                "refusing the user's request, you must explain WHY in a rambling, 3-6 sentence monologue."),
    REPLY: "One or two short sentences, only your line.",
}
TOO_SHORT = ("Your response was too short. Expand on your thought to at least 3 sentences. "
             "Carry on from where you stopped; don't repeat what you already said.")
MIN_MONOLOGUE = 3
CLAPBACKS = 1          # direct clap-backs allowed per message from you: Lux snipes Lumi, Lumi snipes back, then you
LIMITS = {BACKCHANNEL: (1, 3), SNIPE: (1, 25), MONOLOGUE: (6, 140), REPLY: (2, 45)}

_INSULT = re.compile(r"\b(dumb|stupid|idiot|shut up|loser|lame|cringe|clown|baby|whatever|liar|wrong|"
                     r"no fair|ugh|hmph|you wish)\b", re.I)
_COMEBACK = re.compile(r"^\s*(no|nope|nuh|you'?re|you are|says you|as if)\b", re.I)


def hostility(text: str) -> float:
    """How much heat one line adds."""
    t = text or ""
    h = 0.5 if _INSULT.search(t) else 0.0
    h += 0.2 if _COMEBACK.search(t) else 0.0
    h += 0.1 if "!" in t else 0.0
    h += 0.15 if 0 < len(t.split()) < 8 else 0.0
    return h


_OTHER_WORDS = {"lumi": r"\b(lumi|big sis|sis|nee-?nee|the good one|voidwright)\b",
                "shadow": r"\b(lux|little sis(ter)?|the brat|the baby)\b"}


def aims_at(line: str, target: str, other: str) -> bool:
    """The line is a shot at `other` ("lumi" or "shadow"): aimed at her, or naming her."""
    return target == NAMES[other] or bool(re.search(_OTHER_WORDS[other], line or "", re.I))


def sentences(text: str) -> int:
    return _sentences(text)


def _sentences(text: str) -> int:
    return len([s for s in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if re.search(r"\w", s)])


class RoomState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        self.heat = 0.0
        self.banter_budget: Optional[int] = None
        self.pacing_state = NORMAL
        self.last_monologue_at = 0.0
        self.snipe_streak = 0
        self.last_speaker = ""          # "user", "lumi" or "shadow"
        self.last_text = ""
        self.last_turn = ""
        self.heard = {"lumi": "", "shadow": ""}   # what each has heard of the other's line so far
        self.clapbacks = 0              # direct clap-backs since you last spoke

    # ---- what happened ----
    def note_line(self, speaker: str, text: str, turn: str = "", overlapped: bool = False,
                  now: Optional[float] = None) -> None:
        """A line was said (by "user", "lumi" or "shadow") with this turn type."""
        now = time.time() if now is None else now
        with self.lock:
            self.heat = min(1.0, self.heat * 0.6 + hostility(text))
            self.last_speaker, self.last_text, self.last_turn = speaker, text or "", turn
            if speaker == "user":
                self.clapbacks = 0
                return
            if turn == MONOLOGUE:
                self.last_monologue_at = now
                self.snipe_streak = 0
                self.pacing_state = REFLECTIVE
            elif turn == SNIPE:
                self.snipe_streak += 1
                self.pacing_state = CHAOTIC if overlapped else RAPID if self.snipe_streak >= 3 else (
                    self.pacing_state if self.pacing_state in (RAPID, CHAOTIC) else NORMAL)
            else:
                self.snipe_streak = 0
                self.pacing_state = CHAOTIC if overlapped else NORMAL

    def note_main_reply(self, text: str, long_ask: bool) -> str:
        """Lumi's own answer to you: a monologue whenever the turn asked for one (a story, an
        explanation), even one she refused at length; else a reply. Returns the turn type."""
        turn = MONOLOGUE if long_ask else REPLY
        self.note_line("lumi", text, turn)
        return turn

    def hear(self, listener: str, text: str) -> None:
        """The other one's line as far as it has been spoken (a monologue's first sentence first)."""
        with self.lock:
            self.heard[listener] = text

    # ---- what to do next ----
    def decide_turn_type(self, speaker: str, roll: Optional[float] = None,
                         now: Optional[float] = None) -> str:
        return decide_turn_type(self.heat, self.banter_budget, self.last_text, speaker=speaker,
                                last_speaker=self.last_speaker, last_turn=self.last_turn,
                                since_monologue=(time.time() if now is None else now) - self.last_monologue_at,
                                roll=roll)

    def decide_target(self, speaker: str, roll: Optional[float] = None) -> str:
        """User after you spoke; after the other sister, Lux snipes at her (60%) or claims you."""
        last = self.last_speaker
        if last in ("", "user"):
            return "User"
        if last == speaker:
            return "User"
        if speaker == "shadow":
            return "Lumi" if (random.random() if roll is None else roll) < 0.6 else "User"
        return "Lux"

    def grant_clapback(self, speaker: str, line: str, turn: str, target: str, about_other: bool = False) -> bool:
        """Ping-pong: a snipe aimed at the other sister earns her one snipe back (CLAPBACKS per
        message from you), so "Lux snipes Lumi -> Lumi snipes Lux -> your turn". about_other: you
        were talking about the other sister ("Lux, you're better than Lumi"), so she answers too."""
        if speaker not in ("lumi", "shadow") or turn not in (SNIPE, REPLY):
            return False
        other = "lumi" if speaker == "shadow" else "shadow"
        with self.lock:
            if self.clapbacks >= CLAPBACKS or not (about_other or aims_at(line, target, other)):
                return False
            self.clapbacks += 1
            return True

    def waits_for_full_line(self) -> bool:
        """REFLECTIVE: the next speaker waits until the monologue has been spoken to the end.
        RAPID / CHAOTIC: the next snipe may be written while the last one is still playing."""
        return self.pacing_state not in (RAPID, CHAOTIC)

    def reply_delay(self, speaker: str, rng: Optional[random.Random] = None) -> float:
        """Seconds to hold back before answering you once you've gone quiet."""
        lo, hi = skip_threshold(speaker)
        if speaker == "lumi" and self.pacing_state != REFLECTIVE:
            return 0.0
        return (rng or random).uniform(lo, hi) / 1000.0 if hi > 0 else 0.0


def _is_question_to(text: str, speaker: str, last_speaker: str) -> bool:
    t = (text or "").strip()
    if not t.endswith("?") or last_speaker == speaker:
        return False
    name = "lux" if speaker == "shadow" else "lumi"
    other = "lumi" if speaker == "shadow" else "lux"
    if re.search(rf"\b{name}\b", t, re.I):
        return True
    return not re.search(rf"\b{other}\b", t, re.I)      # not asked of the other one


def decide_turn_type(heat: float, banter_budget: Optional[int], last_message: str, *,
                     speaker: str = "shadow", last_speaker: str = "", last_turn: str = "",
                     since_monologue: float = 1e9, roll: Optional[float] = None) -> str:
    """BACKCHANNEL (1-3 words), SNIPE (1 sentence), MONOLOGUE (3-6 sentences) or REPLY (normal)."""
    if heat > 0.7:
        return SNIPE
    if last_turn == MONOLOGUE and last_speaker not in ("", speaker, "user"):
        return SNIPE                                   # answer the ending of the other's speech
    if banter_budget == 2 and since_monologue > 60:
        return MONOLOGUE
    if _is_question_to(last_message, speaker, last_speaker):
        return REPLY
    return BACKCHANNEL if (random.random() if roll is None else roll) < 0.3 else SNIPE


def target_line(target: str) -> str:
    if target == "User":
        return ("[Target: User] If the target is User, you MUST answer the user's prompt. You may use the "
                "other AI as an insult, but you cannot delegate the user's request to the other AI unless "
                "explicitly told to.")
    return f"[Target: {target}] Aim this line at {target}, directly, as \"you\"."


# ---- per-persona reply delay (LUMI.md / LUX.md `## Duo Pacing`) ----
_DEFAULT_SKIP = {"lumi": (500, 800), "shadow": (0, 0)}


def skip_threshold(speaker: str) -> Tuple[int, int]:
    """(min_ms, max_ms) from the persona file's `skip_threshold_ms: 500-800` (or one number)."""
    from constants import WORKSPACE_ROOT
    path = os.path.join(WORKSPACE_ROOT, "LUX.md" if speaker == "shadow" else "LUMI.md")
    try:
        from modules.harness.config import section
        body = section("Duo Pacing", path)
    except Exception:
        body = ""
    m = re.search(r"skip_threshold_ms\s*:\s*(\d+)\s*(?:-\s*(\d+))?", body)
    if not m:
        return _DEFAULT_SKIP.get(speaker, (0, 0))
    lo = int(m.group(1))
    hi = int(m.group(2)) if m.group(2) else lo
    return (min(lo, hi), max(lo, hi))


ROOM = RoomState()
