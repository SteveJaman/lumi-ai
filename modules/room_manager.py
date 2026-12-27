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
  After the other sister has spoken it's 50/50: you, or her.
- The stream room: `current_topic` (shown as `[Current Topic: ...]`; set by what you said, or by
  an explicit pivot), `ai_streak` (lines since you last spoke; `desire_to_speak` falls to 0 at
  WIND_DOWN_AFTER, the last of those lines is a closing punchline, then the room is locked), and
  the urge to speak (UrgeScorer): each sister's score (0..1) rises URGE_RISE a second in quiet
  (a third as fast once locked), jumps URGE_KEYWORD when you mention one of her interests (her
  name, Minecraft, Spotify..., LUMI.md / LUX.md `## Interests`), falls URGE_DECAY a second while
  you type or talk, and goes to 0 when she speaks. dead_air_monitor() lets the one whose urge
  passes URGE_FIRE start a proactive exchange; never while you type or talk, never after "stop"
  (HUSH_S), only while you're around (PRESENCE_S), at most MAX_UNANSWERED times in a row.

Nothing here calls a model (dead_air_monitor only calls back). State lives in memory for this run only.
"""

from __future__ import annotations

import asyncio
import collections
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
    SNIPE: "One quick sentence. Finish it, in your own words.",
    MONOLOGUE: ("You are assigned a MONOLOGUE. You MUST write between 3 and 6 sentences. Even if you are "
                "refusing the user's request, you must explain WHY in a rambling, 3-6 sentence monologue."),
    REPLY: "Reply naturally. You can use 1 to 3 sentences depending on how much you have to say. Only your line.",
}
TOO_SHORT = ("Your response was too short. Expand on your thought to at least 3 sentences. "
             "Carry on from where you stopped; don't repeat what you already said.")
TOO_SHORT_REPLY = ("That was very short. Say a little more: a sentence or two, in your own voice. "
                   "Don't repeat what you said.")
SOLO_HOLD_S = 60.0        # after a message to one of them by name: the other doesn't fill the quiet
BACKCHANNEL_SHARE = 0.1   # of the turns with no question to answer: a 1-3 word reaction
SNIPE_SHARE = 0.4         # a one-sentence snipe; the rest (about half) are 1-3 sentence replies
MIN_MONOLOGUE = 3
CLAPBACKS = 3          # direct clap-backs per message from you: they can argue a few rounds before it's your turn
# (max sentences, max words) kept of each turn type. REPLY keeps 3 sentences, matching its prompt.
LIMITS = {BACKCHANNEL: (1, 3), SNIPE: (1, 35), MONOLOGUE: (6, 180), REPLY: (3, 60)}
SHORT_REPLY_WORDS = 5  # a REPLY under this many words is asked once for a little more; anything longer stands
MIN_MONOLOGUE_RETRY = 2  # a MONOLOGUE is sent back only when it's a single sentence

# ---- the stream room ----
# Neuro-and-Evil sized: a reply, then they bounce off each other for a few lines, then it's
# your turn. A shot at the other sister always earns an answer (CLAPBACKS a message from you).
DEAD_AIR_S = 20.0       # nobody has said anything for this long: one of them starts talking
RELOCK_S = 60.0         # after a wound-down exchange, this much quiet before the next
WIND_DOWN_AFTER = 8     # lines without you at most (Lumi's reply + a few each): the last is a closer
CONTINUE_CHANCE = 0.7   # past two lines, the chance each next one comes when nobody was provoked
TYPING_HOLD_S = 6.0     # you typed or started talking this recently: nobody starts a line
MAX_UNANSWERED = 2      # dead-air exchanges in a row you didn't answer: then they wait for you
PRESENCE_S = 900.0      # dead air only within this long of your last message (and never before one)
URGE_RISE = 0.05        # each sister's urge to speak grows this much a second while it's quiet
URGE_KEYWORD = 0.3      # you mentioned one of her interests
URGE_DECAY = 0.1        # a second, while you're typing or talking
URGE_FIRE = 0.8         # past this she starts talking on her own
DEFAULT_INTERESTS = {
    "lumi": ("lumi", "minecraft", "spotify", "music", "song", "code", "coding", "stars", "space", "book"),
    "shadow": ("lux", "minecraft", "spotify", "game", "gaming", "win", "winning", "drama", "snack", "ledger"),
}
HUSH_S = 300.0          # "stop" / "enough" / "be quiet": no dead air for this long (Lux sits that reply out)
HUSH_TEXT = ("{host} just asked you both to stop. Acknowledge it in a few words and drop the "
             "argument; don't keep it going.")
_QUIET = re.compile(
    r"^\W*(?:(?:ok(?:ay)?|alright|guys|hey|lumi|lux|both of you|you two|please|ugh|seriously|just|"
    r"(?:can|could|would|will) you(?: (?:two|both|guys|all))?)[\s,!.]*)*"
    r"(?:stop|enough|that'?s enough|quiet|be quiet|shut up|sh+|hush|chill|calm down|knock it off|"
    r"cut it out|give it a rest|cool it)"
    r"(?:[\s,!.]*(?:it|now|please|already|talking|arguing|fighting|bickering|both of you|you two|guys|"
    r"lol|seriously|out|(?:to|with) each other|for (?:now|a (?:bit|while|sec|second|minute))|a (?:bit|sec|second|minute)))*\W*$", re.I)


def wants_quiet(text: str) -> bool:
    """A short "stop" / "enough" / "be quiet" aimed at them (not "stop the music")."""
    text = (text or "").strip()
    return bool(text) and len(text.split()) <= 10 and bool(_QUIET.match(text))
# The hidden counter (never shown to the model or the chat): no rapid fire.
MAX_LINES_PER_MIN = 8   # extra lines (Lux chiming in, comebacks, dead air) in any 60 s
LINE_GAP_S = (0.2, 0.8) # pause after a line has been spoken before the next one starts
BEAT_S = (-0.5, 0.45)       # ...when both have a voice: from talking over the last word to a short breath (beat())
HOT_BEAT_S = (-0.65, 0.05)
SLOW_BEAT_S = (0.7, 1.6)     # a new subject, or something that hurts
CHIME_COOLDOWN_S = 15.0 # after an exchange, this long before Lux chimes in on Lumi's reply again
USER_SHARE = 0.5        # after the other sister spoke: aim at you half the time, at her the rest
STREAM_TEXT = ("You are on a stream. Talk the way people talk: one quick thought, not a speech. You don't have to win, "
               "agree or be funny every time; be interested. Never repeat a joke, word or point already made "
               "above; if the bit is used up, drop it or move on.")
DEAD_AIR_TEXT = ("The user ({host}) is quiet. You are live on stream. Talk to {other} about what just "
                 "happened, or bring up a new topic to keep the stream entertaining: name something specific "
                 "(a thing {host} did or said, a game, food, a hot take), not small talk. Now and then pull "
                 "{host} back in by calling out their silence, in your own words.")
WIND_DOWN_TEXT = "The conversation is winding down. Deliver a final punchline and wait for {host} to speak."
# Explicit pivots first ("Speaking of X, let's talk about Y" is about Y).
_PIVOTS = [re.compile(p + r"\s+([^.!?]{3,80})", re.I) for p in (
    r"let'?s talk about", r"changing the subject[:,]?", r"new topic[:,]?", r"more importantly[:,]?", r"speaking of")]


def wind_down_after() -> int:
    """Lines without you before they leave you the floor, from your initiative setting."""
    from modules import duo_settings
    return max(2, round(WIND_DOWN_AFTER * duo_settings.chosen().lines / 8))


def max_unanswered() -> int:
    from modules import duo_settings
    return round(MAX_UNANSWERED * duo_settings.chosen().unanswered / 2)


def pivot_topic(text: str) -> str:
    for pat in _PIVOTS:
        m = pat.search(text or "")
        if m:
            return m.group(1).strip(" ,;:")
    return ""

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
        self.last_target = ""           # who the last line was aimed at ("User", "Lumi", "Lux")
        self.heard = {"lumi": "", "shadow": ""}   # what each has heard of the other's line so far
        self.clapbacks = 0              # direct clap-backs since you last spoke
        self.current_topic = ""
        self.ai_streak = 0              # their lines since you last spoke
        self.locked = False             # wound down: they wait for you (or RELOCK_S of quiet)
        self.last_activity = time.time()
        self.user_active_at = 0.0       # you typed or started talking
        self.unanswered = 0             # dead-air exchanges since you last spoke
        self.extra_said = collections.deque(maxlen=50)   # when each extra line was said (the counter)
        self.user_spoke_at = 0.0        # your last message (dead air needs you around: PRESENCE_S)
        self.urge = UrgeScorer()        # each sister's urge to speak
        self.hush_until = 0.0           # you asked them to stop: quiet until then (HUSH_S)
        self.solo_until = 0.0           # you talked to one of them by name: no dead air until then
        self.quiet_asked = False        # your latest message was a "stop"

    # ---- what happened ----
    def note_line(self, speaker: str, text: str, turn: str = "", overlapped: bool = False,
                  now: Optional[float] = None, target: str = "") -> None:
        """A line was said (by "user", "lumi" or "shadow") with this turn type."""
        from modules import autonomy                 # how the one who heard it feels (Milestone 4)
        autonomy.observe(speaker, text, target)
        now = time.time() if now is None else now
        with self.lock:
            self.heat = min(1.0, self.heat * 0.6 + hostility(text))
            self.last_speaker, self.last_text, self.last_turn = speaker, text or "", turn
            self.last_target = target
            self.last_activity = now
            self.urge.note_line(speaker, text, now)
            if speaker == "user":
                self.clapbacks = 0
                self.ai_streak, self.locked, self.unanswered = 0, False, 0
                self.user_active_at = 0.0          # sent: you're not typing any more
                self.user_spoke_at = now
                self.quiet_asked = wants_quiet(text)
                if self.quiet_asked:               # "okay, stop": Lumi answers, then they hush
                    self.hush_until = now + HUSH_S
                    self.locked = True
                if (text or "").strip():
                    self.current_topic = f'what the user just said: "{" ".join(text.split())[:120]}"'
                return
            self.ai_streak += 1
            if self.ai_streak >= wind_down_after():
                self.locked = True
            pivot = pivot_topic(text)
            if pivot:
                self.current_topic = pivot
            elif not self.current_topic and (text or "").strip():
                self.current_topic = f"what {NAMES[speaker]} brought up: {' '.join(text.split())[:100]}"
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
        weights = None
        if roll is None:                             # her feelings and prosody weight a free choice
            from modules import autonomy
            weights = autonomy.turn_weights(speaker)
        return decide_turn_type(self.heat, self.banter_budget, self.last_text, speaker=speaker,
                                last_speaker=self.last_speaker, last_turn=self.last_turn,
                                since_monologue=(time.time() if now is None else now) - self.last_monologue_at,
                                roll=roll, weights=weights)

    def decide_target(self, speaker: str, roll: Optional[float] = None) -> str:
        """User right after you spoke; after the other sister, a stream's attention span: you
        (USER_SHARE of the time) or her."""
        last = self.last_speaker
        if last in ("", "user") or last == speaker:
            return "User"
        other = "Lux" if speaker == "lumi" else "Lumi"
        share = USER_SHARE
        if roll is None:                             # provoke/comfort aims at her sister, ignore at you
            from modules import autonomy
            share = autonomy.user_share(speaker, USER_SHARE)
        return "User" if (random.random() if roll is None else roll) < share else other

    # ---- the stream room ----
    @property
    def desire_to_speak(self) -> float:
        """1.0 right after you speak, falling to 0 after WIND_DOWN_AFTER lines between them."""
        return max(0.0, 1.0 - self.ai_streak / wind_down_after())

    # ---- the hidden counter ----
    def note_extra(self, now: Optional[float] = None) -> None:
        """An extra line was said (not Lumi's own reply to you)."""
        with self.lock:
            self.extra_said.append(time.time() if now is None else now)

    def extras_in(self, window_s: float = 60.0, now: Optional[float] = None) -> int:
        now = time.time() if now is None else now
        return sum(1 for t in list(self.extra_said) if now - t < window_s)

    def over_budget(self, now: Optional[float] = None) -> bool:
        """MAX_LINES_PER_MIN extra lines in the last minute: no more for now."""
        return self.extras_in(60.0, now) >= MAX_LINES_PER_MIN

    def may_chime_in(self, now: Optional[float] = None) -> bool:
        """Lux may jump in on Lumi's reply: under budget and CHIME_COOLDOWN_S since the last extra line."""
        now = time.time() if now is None else now
        if self.quiet_asked:                   # your "stop" gets Lumi's short answer only
            return False
        last = self.extra_said[-1] if self.extra_said else 0.0
        return not self.over_budget(now) and now - last >= CHIME_COOLDOWN_S

    def beat(self, speaker: str, want: float = 0.5, slow: bool = False, rng: Optional[random.Random] = None) -> float:
        """Seconds from the end of the last line to her first word. Below zero: she's in before it's over. People leave
        about a fifth of a second, come in early often, and take their time after something heavy (docs/natural-talk.md)."""
        r = rng or random
        if slow:
            return r.uniform(*SLOW_BEAT_S)
        low, high = HOT_BEAT_S if self.pacing_state in (RAPID, CHAOTIC) or self.heat > 0.6 else BEAT_S
        b = r.triangular(low, high, low + (high - low) * (0.75 - 0.5 * min(1.0, max(0.0, want))))
        if b > 0:
            from modules import autonomy
            b *= autonomy.gap_scale(speaker)
        return b

    def line_gap(self, rng: Optional[random.Random] = None, speaker: str = "") -> float:
        """The beat before the next line; her own prosody pause stretches or shortens it."""
        gap = (rng or random).uniform(*LINE_GAP_S)
        if speaker:
            from modules import autonomy
            gap *= autonomy.gap_scale(speaker)
        return gap

    def wraps_up_early(self, roll: Optional[float] = None) -> bool:
        """Past two lines without you an exchange may end (1 - CONTINUE_CHANCE each line): the
        room locks and waits for you. Not while the last line was a shot at the other sister and
        clap-backs are left (CLAPBACKS): she gets to answer it."""
        if self.ai_streak < 2 or self.locked:
            return False
        if self.last_speaker in ("lumi", "shadow") and self.clapbacks < CLAPBACKS:
            other = "shadow" if self.last_speaker == "lumi" else "lumi"
            if aims_at(self.last_text, self.last_target, other):
                with self.lock:
                    self.clapbacks += 1
                return False
        if (random.random() if roll is None else roll) < CONTINUE_CHANCE:
            return False
        with self.lock:
            self.locked = True
        return True

    def winding_down(self) -> bool:
        """The next line is the last before they wait for you: a closing punchline."""
        return self.ai_streak >= wind_down_after() - 1

    def note_user_activity(self, now: Optional[float] = None) -> None:
        """You're typing or started talking: nobody starts a new line for a while."""
        now = time.time() if now is None else now
        with self.lock:
            self.user_active_at = self.last_activity = now

    def user_active(self, now: Optional[float] = None) -> bool:
        return (time.time() if now is None else now) - self.user_active_at < TYPING_HOLD_S

    def tick_urge(self, now: Optional[float] = None, frozen: bool = False) -> None:
        """Once a second (dead_air_monitor): urges rise in quiet, fall while you type or talk."""
        now = time.time() if now is None else now
        self.urge.tick(now, talking=self.user_active(now), slow=self.locked, frozen=frozen)

    def may_fill(self, now: Optional[float] = None) -> bool:
        """Nothing stops a proactive line: you're not typing or talking, you haven't ignored
        MAX_UNANSWERED of these, you didn't say stop, and you've been here lately."""
        now = time.time() if now is None else now
        if self.user_active(now) or self.unanswered >= max_unanswered() or self.over_budget(now):
            return False
        if now < self.hush_until or not self.user_spoke_at or now - self.user_spoke_at > PRESENCE_S:
            return False                       # asked to stop, or you haven't been here lately
        return True

    def hold_solo(self, now: Optional[float] = None) -> None:
        """You talked to one of them by name: no dead-air line for SOLO_HOLD_S."""
        self.solo_until = (time.time() if now is None else now) + SOLO_HOLD_S

    def dead_air_due(self, now: Optional[float] = None) -> Optional[str]:
        """Who starts talking now ("lumi" or "shadow"): the one whose urge passed URGE_FIRE,
        if may_fill(). None otherwise."""
        if not self.may_fill(now) or TURN.held() or (time.time() if now is None else now) < self.solo_until:
            return None
        return self.urge.leader()

    def start_fill(self, now: Optional[float] = None) -> None:
        """A dead-air exchange begins: a fresh WIND_DOWN_AFTER lines."""
        with self.lock:
            self.unanswered += 1
            self.ai_streak, self.locked = 0, False
            self.last_activity = time.time() if now is None else now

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
                     since_monologue: float = 1e9, roll: Optional[float] = None,
                     weights: Optional[dict] = None) -> str:
    """BACKCHANNEL (1-3 words), SNIPE (1 sentence), MONOLOGUE (3-6 sentences) or REPLY (normal)."""
    if heat > 0.7:
        return SNIPE
    if last_turn == MONOLOGUE and last_speaker not in ("", speaker, "user"):
        return SNIPE                                   # answer the ending of the other's speech
    if banter_budget == 2 and since_monologue > 60:
        return MONOLOGUE
    if _is_question_to(last_message, speaker, last_speaker):
        return REPLY
    # Mostly real replies (1-3 sentences); a one-line snipe now and then, a grunt rarely.
    r = random.random() if roll is None else roll
    b, s = BACKCHANNEL_SHARE, SNIPE_SHARE
    if weights:                                      # autonomy.turn_weights: her intent and prosody
        b, s = b * weights.get("backchannel", 1.0), s * weights.get("snipe", 1.0)
        rep = (1.0 - BACKCHANNEL_SHARE - SNIPE_SHARE) * weights.get("reply", 1.0)
        total = b + s + rep
        if total > 0:
            b, s = b / total, s / total
        else:
            b, s = BACKCHANNEL_SHARE, SNIPE_SHARE
    return BACKCHANNEL if r < b else SNIPE if r < b + s else REPLY


def topic_line(topic: str) -> str:
    return f"[Current Topic: {topic}] Stay on it unless you're asked to change the subject."


class TurnLock:
    """Only one sister is active at a time: held from the start of her line's generation until it
    has been spoken. While it's held the urges don't move and dead air can't start a line."""

    _NAMES = {"lumi": "Lumi", "shadow": "Lux"}

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.owner = ""

    def acquire(self, speaker: str, timeout: float = 90.0) -> bool:
        if not self._lock.acquire(timeout=timeout):
            print(f"\033[90m[Duo] {self._NAMES.get(speaker, speaker)} waited too long for the lock\033[0m")
            return False
        self.owner = speaker
        print(f"\033[90m[Duo] Lock acquired by {self._NAMES.get(speaker, speaker)}\033[0m")
        return True

    def release(self, speaker: str) -> None:
        if self.owner != speaker or not self._lock.locked():
            return
        self.owner = ""
        self._lock.release()
        print(f"\033[90m[Duo] Lock released by {self._NAMES.get(speaker, speaker)}\033[0m")

    def held(self) -> bool:
        return self._lock.locked()


TURN = TurnLock()


class UrgeScorer:
    """Each sister's urge to speak, 0..1 (see the module notes). Thread-safe."""

    def __init__(self, interests: Optional[dict] = None) -> None:
        self.lock = threading.Lock()
        self.score = {"lumi": 0.0, "shadow": 0.0}
        self.last_tick: Optional[float] = None
        self._interests = interests

    def interests(self, speaker: str) -> Tuple[str, ...]:
        if self._interests is not None:
            return tuple(self._interests.get(speaker, ()))
        return load_interests(speaker)

    def mentions(self, speaker: str, text: str) -> int:
        low = (text or "").lower()
        return sum(1 for w in self.interests(speaker) if re.search(rf"\b{re.escape(w.lower())}s?\b", low))

    def tick(self, now: float, talking: bool = False, slow: bool = False, frozen: bool = False) -> None:
        with self.lock:
            dt = 0.0 if self.last_tick is None else max(0.0, min(5.0, now - self.last_tick))
            self.last_tick = now
            if frozen and not talking:
                return                     # someone is speaking: nobody's urge builds meanwhile
            from modules import duo_settings
            step = -URGE_DECAY * dt if talking else URGE_RISE * duo_settings.chosen().urge * dt * (DEAD_AIR_S / RELOCK_S if slow else 1.0)
            for k in self.score:
                self.score[k] = min(1.0, max(0.0, self.score[k] + step))

    def note_line(self, speaker: str, text: str, now: Optional[float] = None) -> None:
        """You spoke: both start over, plus URGE_KEYWORD for each interest of hers you mentioned.
        She spoke: hers goes to 0."""
        with self.lock:
            if speaker == "user":
                for k in self.score:
                    self.score[k] = min(1.0, URGE_KEYWORD * self.mentions(k, text))
            elif speaker in self.score:
                self.score[speaker] = 0.0

    def leader(self) -> Optional[str]:
        with self.lock:
            who = max(self.score, key=self.score.get)
            return who if self.score[who] >= URGE_FIRE else None

    def reset(self, speaker: str) -> None:
        with self.lock:
            self.score[speaker] = 0.0

    def reset_all(self) -> None:
        with self.lock:
            for k in self.score:
                self.score[k] = 0.0


def load_interests(speaker: str) -> Tuple[str, ...]:
    """Her interests: the `## Interests` list in LUMI.md / LUX.md (commas or bullets), else defaults."""
    from constants import WORKSPACE_ROOT
    path = os.path.join(WORKSPACE_ROOT, "LUX.md" if speaker == "shadow" else "LUMI.md")
    try:
        from modules.harness.config import section
        body = section("Interests", path)
    except Exception:
        body = ""
    words = [w.strip(" -*\t").lower() for w in re.split(r"[,\n]", body or "") if w.strip(" -*\t")]
    own = "lux" if speaker == "shadow" else "lumi"
    return tuple(dict.fromkeys([own, *words])) if words else DEFAULT_INTERESTS.get(speaker, (own,))


async def dead_air_monitor(signals, ready, on_dead_air, tick: float = 1.0, room: Optional["RoomState"] = None) -> None:
    """Background task, once a tick: the urges move (RoomState.tick_urge); when one sister's
    passes URGE_FIRE (RoomState.dead_air_due) and ready(signals) says nothing else is going on,
    she starts a proactive exchange (on_dead_air(signals, first), run off the event loop).
    Stops with signals.terminate."""
    loop = asyncio.get_running_loop()
    while not getattr(signals, "terminate", False):
        await asyncio.sleep(tick)
        r = room or ROOM
        try:
            # Paused while anyone is generating or speaking (the turn lock, or ready() says busy).
            busy = TURN.held() or not ready(signals)
            r.tick_urge(frozen=busy)
            first = None if busy else r.dead_air_due()
            if first:
                r.start_fill()
                r.urge.reset_all()         # both: the other one mustn't fire the moment this ends
                print(f"\033[90m[Duo] urge to speak: {'Lux' if first == 'shadow' else 'Lumi'} goes first\033[0m")
                await loop.run_in_executor(None, on_dead_air, signals, first)
        except Exception as e:
            print(f"\033[90m[Duo] dead air: {type(e).__name__}: {e}\033[0m")


def target_line(target: str) -> str:
    if target == "User":
        from constants import HOST
        if ROOM.last_speaker not in ("", "user"):     # you didn't ask anything: they're turning to you
            return (f"[Target: User] Say this one to {getattr(HOST, 'name', 'the user')}, as \"you\": about what was "
                    "just said, something they can answer.")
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
