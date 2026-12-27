"""
Full-duplex-style turn taking on top of the cascaded voice pipeline
(RealtimeSTT -> LLM -> Fish Audio). Pure logic, no audio I/O: mic_input.py
feeds it the mic chunks and partial transcripts it already gets, and tts.py
tells it how loud she is right now.

1. Smart end of turn: end_of_turn_silence(partial) is how much silence ends
   your turn. A finished sentence ends after TURN_SILENCE_FAST; one that
   trails off ("and...", "um", a comma) waits TURN_SILENCE_SLOW. mic_input
   sets it on the recorder live (RealtimeSTT reads post_speech_silence_duration
   on every loop). Replaces the fixed 2.2 s.

2. Echo guard (EchoGuard): with speakers, the mic hears her. A mic chunk
   only counts as *your* voice while she's talking if it's clearly louder
   than the echo of what she's playing (a learned mic/playback ratio times
   ECHO_MARGIN). And a transcript that matches what she just said is her own
   echo, not a turn (is_echo). v1.0.1: loudness alone misjudges loud
   speakers, so a chunk loud enough to pass is also checked against her
   playback reference (correlates): when the mic's loudness envelope over the
   last ECHO_CORR_WINDOW_S rises and falls with hers (at a lag of up to
   ECHO_CORR_MAX_LAG_S, Pearson >= ECHO_CORR), it's her echo. This is echo
   *suppression*, not acoustic echo cancellation: with headphones it simply
   never triggers.

3. Barge-in that knows a backchannel (BargeIn): starting to talk while she
   speaks or writes no longer stops her at once. It commits once you've
   talked for BARGE_IN_COMMIT_MS (v1.0.1, default 1200; sustained speech, so
   a cough or a short noise doesn't cut her off) and the words aren't just
   "yeah / mm-hm / right", right away on a word like "wait" or "stop", and
   always after BARGE_IN_FORCE_MS. A backchannel, or a short final transcript
   of SHORT_WORDS words or fewer (often a noise Whisper turned into words),
   is dropped: she carries on and it isn't sent as a message.
   BARGE_IN_CONFIRM_MS = 0 is the old instant barge-in.

4. "Wait" over loud speakers (EchoCanceller): her voice can bury a short word, so the
   recogniser never hears it. While she plays, her own playback is fitted to the last
   seconds of the mic (delay, then a least-squares room filter) and taken away. If a voice
   is left, mic_input transcribes just that and stops her on a stop word (STOP_NOW). It
   only listens for those words: messages still come from the untouched mic.
   LUMI_ECHO_CANCEL=0 turns it off.
"""

from __future__ import annotations

import difflib
import re
import threading
import time
from collections import deque
from typing import Deque, Iterable, Optional, Tuple

import os

import constants

SPEECH_RMS = 350              # 16-bit mic RMS that counts as talking at all
LEVEL_WINDOW_S = 0.35         # her playback level is the max over this window (echo arrives late)
ECHO_RECENT_S = 30            # transcripts are compared with what she said in this window
ECHO_MATCH = 0.6              # ...and dropped at this similarity
ECHO_CORR = 0.75              # mic envelope this correlated with her playback = echo
ECHO_CORR_WINDOW_S = 0.6      # compared over this long
ECHO_CORR_BIN_S = 0.04        # in bins this wide
ECHO_CORR_MAX_LAG_S = 0.24    # echo arrives up to this late (output + input buffers)
SHORT_WORDS = 2               # a pending barge-in's final this short and quick is dropped


def commit_ms() -> float:
    """BARGE_IN_COMMIT_MS: LUMI_BARGE_IN_COMMIT_MS, else constants, else 1200."""
    try:
        return max(0.0, float(os.environ["LUMI_BARGE_IN_COMMIT_MS"]))
    except (KeyError, ValueError):
        return float(_cfg("BARGE_IN_COMMIT_MS", 1200))


def _cfg(name, default):
    return getattr(constants, name, default)


def _words(text: str):
    return re.sub(r"[^a-z0-9' ]+", " ", (text or "").lower().replace("-", "")).split()


# ── 1. end of turn ─────────────────────────────────────────────
CONTINUATION_WORDS = frozenset("""
and but or so because cause cuz um uh er erm like the a an to of with for if then that which
my your his her our their is was were are am i we you they about in on at when while just also
maybe well actually basically gonna wanna
""".split())
# ...but a final transcript that ends on one of these with a period is a finished sentence
# ("...the code I gave you.", "Remember that."), so it isn't held.
ENDS_A_SENTENCE = frozenset("that i we you they".split())


def command_silence(text: str):
    """The short wait for a message that is already a complete browser command ("pause", "go back ten
    seconds"), or None. A command is the whole message, so nothing more is expected: waiting 0.9-2 s for a
    sentence that is not coming is the biggest fixed delay on a spoken command (modules/instant_control.py)."""
    try:
        from modules import firefox_control, instant_control
        if not instant_control.enabled():
            return None
        bare = instant_control.session_open() or firefox_control.firefox_in_front()
        if firefox_control.direct_action(text, bare=bare) is None:
            return None
        return instant_control.command_silence_s()
    except Exception:
        return None


def end_of_turn_silence(partial: str) -> float:
    """Seconds of silence that end the user's turn, given what they've said."""
    fast = float(_cfg("TURN_SILENCE_FAST", 0.6))
    default = float(_cfg("TURN_SILENCE_DEFAULT", 1.0))
    slow = float(_cfg("TURN_SILENCE_SLOW", 1.8))
    text = (partial or "").strip()
    if not text:
        return default
    quick = command_silence(text)
    if quick is not None:
        return quick
    words = _words(text)
    if not words:
        return default
    if text.endswith((",", "...", "…", "-", "—")) or words[-1] in CONTINUATION_WORDS:
        return slow                              # trailing off: they're not done
    if text[-1] in ".?!" and len(words) >= 3:
        return min(fast, float(_cfg("TURN_SILENCE_QUESTION", fast))) if text[-1] == "?" else fast    # a finished sentence
    return default


# ── word classes ───────────────────────────────────────────────
BACKCHANNEL_WORDS = frozenset("""
yeah yea ya yes yep yup mm mmm mhm mmhm mmhmm hm hmm uh uhhuh uhuh huh right ok okay sure true
nice cool wow oh ah aha haha hah lol totally exactly really yeah yeah got it i see gotcha
""".split())
INTERRUPT_PHRASES = ("wait", "stop", "hold on", "hang on", "actually", "hey",
                     "excuse me", "listen", "shut up", "enough", "lumi")
_INTERRUPT = re.compile(r"\b(?:" + "|".join(re.escape(p) for p in INTERRUPT_PHRASES) + r")\b", re.I)


def is_backchannel(text: str) -> bool:
    """Only listener noises ("yeah", "mm-hm", "oh wow", "got it"), at most 4 words."""
    words = _words(text)
    return 0 < len(words) <= 4 and all(w in BACKCHANNEL_WORDS for w in words)


def has_interrupt_word(text: str) -> bool:
    return bool(_INTERRUPT.search(text or ""))


# Inside the continuation window only these stop her: no names ("Duluth" heard
# as "Lumi"), no "hey" or "listen", which turn up in the middle of a thought.
STRONG_INTERRUPT_PHRASES = ("wait", "stop", "hold on", "hang on", "actually",
                            "excuse me", "shut up", "enough")
_STRONG = re.compile(r"\b(?:" + "|".join(re.escape(p) for p in STRONG_INTERRUPT_PHRASES) + r")\b", re.I)


def has_strong_interrupt(text: str) -> bool:
    return bool(_STRONG.search(text or ""))


# ── 2. echo ────────────────────────────────────────────────────
class EchoGuard:
    """Learns how loud her voice is in the mic (mic RMS / playback RMS) and
    only counts louder-than-echo chunks as the user's voice while she plays."""

    def __init__(self):
        self.gain = 0.0
        self.heard = 0                 # chunks measured while she played
        self._lock = threading.Lock()
        self._mic: Deque[Tuple[float, float]] = deque(maxlen=128)
        self._ratios: Deque[float] = deque(maxlen=150)      # about 5 s of her playing

    def note_mic(self, mic_rms: float, now: Optional[float] = None) -> None:
        """Every mic chunk's loudness, for the playback-reference check."""
        with self._lock:
            self._mic.append((time.time() if now is None else now, float(mic_rms)))

    def correlates(self, playback: "PlaybackLevel", now: Optional[float] = None) -> float:
        """Best correlation (-1..1) of the mic's recent loudness envelope with her playback's,
        over lags 0..ECHO_CORR_MAX_LAG_S; 0.0 when there isn't enough of either."""
        now = time.time() if now is None else now
        nbins = int(round(ECHO_CORR_WINDOW_S / ECHO_CORR_BIN_S))
        with self._lock:
            mic = list(self._mic)
        mic_env = _envelope(mic, now - ECHO_CORR_WINDOW_S, nbins)
        if mic_env is None:
            return 0.0
        play = playback.samples() if playback is not None else []
        best = 0.0
        for k in range(int(round(ECHO_CORR_MAX_LAG_S / ECHO_CORR_BIN_S)) + 1):
            lag = k * ECHO_CORR_BIN_S
            env = _envelope(play, now - ECHO_CORR_WINDOW_S - lag, nbins)
            if env is not None:
                best = max(best, _pearson(mic_env, env))
        return best

    def observe(self, mic_rms: float, play_rms: float, user_active: bool) -> None:
        """While she plays and nobody is (known to be) talking over her."""
        if user_active or play_rms < 200:
            return
        ratio = mic_rms / play_rms
        with self._lock:
            self.heard += 1
            self._ratios.append(ratio)
            if self.gain == 0.0:
                self.gain = ratio
            elif ratio < self.gain:
                self.gain = 0.7 * self.gain + 0.3 * ratio       # quiet room: drop fast
            elif ratio < self.gain * 3:
                self.gain = 0.97 * self.gain + 0.03 * ratio     # louder: rise slowly, ignore spikes

    def silent(self) -> bool:
        """Headphones: the mic doesn't hear her, so everything in a transcript is yours. Her louder
        moments decide: `gain` falls to nothing in the pauses between her words, speakers or not."""
        with self._lock:
            ratios = sorted(self._ratios)
        return self.heard >= 5 and ratios[int(len(ratios) * 0.8)] < 0.02

    def threshold(self, play_rms: float) -> float:
        if not _cfg("ECHO_GUARD_ENABLED", True) or play_rms <= 0:
            return SPEECH_RMS
        return max(SPEECH_RMS, float(_cfg("ECHO_MARGIN", 2.0)) * self.gain * play_rms)

    def is_user_voice(self, mic_rms: float, play_rms: float,
                      playback: "Optional[PlaybackLevel]" = None, now: Optional[float] = None) -> bool:
        """Louder than her echo, and (when her playback reference is given and she's
        playing) not just following her own loudness."""
        if mic_rms < self.threshold(play_rms):
            return False
        if (playback is None or play_rms < 200 or not _cfg("ECHO_GUARD_ENABLED", True)):
            return True
        return self.correlates(playback, now) < float(_cfg("ECHO_CORR", ECHO_CORR))


def _envelope(samples, start: float, nbins: int):
    """Mean loudness per bin from `start`, or None if under 2/3 of the bins have data."""
    sums = [0.0] * nbins
    counts = [0] * nbins
    for t, v in samples:
        i = int((t - start) / ECHO_CORR_BIN_S)
        if 0 <= i < nbins:
            sums[i] += v
            counts[i] += 1
    if sum(1 for c in counts if c) < nbins * 2 / 3:
        return None
    out, last = [], 0.0
    for s, c in zip(sums, counts):
        last = s / c if c else last
        out.append(last)
    return out


def _pearson(a, b) -> float:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va <= 1e-9 or vb <= 1e-9:
        return 0.0
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (va * vb) ** 0.5


def is_echo(transcript: str, recent: Iterable[Tuple[float, str]], now: Optional[float] = None) -> bool:
    """Is this transcript just her own recent words picked up by the mic?"""
    if not _cfg("ECHO_GUARD_ENABLED", True):
        return False
    now = time.time() if now is None else now
    said = [re.sub(r"\[[^\]]*\]", " ", t) for ts, t in recent if now - ts <= ECHO_RECENT_S]
    if not said or len(_words(transcript)) < 3:
        return False
    heard = " ".join(_words(transcript))
    joined = " ".join(_words(" ".join(said)))
    if heard and heard in joined:
        return True
    candidates = [" ".join(_words(s)) for s in said]
    candidates.append(" ".join(_words(" ".join(said[-2:]))))
    return any(difflib.SequenceMatcher(None, heard, c).ratio() >= ECHO_MATCH for c in candidates if c)


def without_her(transcript: str, recent: Iterable[Tuple[float, str]], now: Optional[float] = None) -> str:
    """You talked over her on speakers, so one recording holds the end of her line and then yours: the
    transcript without her part at the front. Unchanged when it doesn't start with her words; "" when
    there's nothing but her."""
    if not _cfg("ECHO_GUARD_ENABLED", True):
        return transcript
    now = time.time() if now is None else now
    hers = _her_words(recent, now)
    owner = [(_same(w), m) for m in re.finditer(r"\S+", transcript or "") for w in _words(m.group(0))]
    end = 0
    for i, _j, n in difflib.SequenceMatcher(None, [w for w, _ in owner], hers, autojunk=False).get_matching_blocks():
        if n < 2 or i - end > 2:           # a word or two misheard in between is still her
            if n >= 2:
                break
            continue
        end = i + n
    cut = owner[end - 1][1].end() if end else 0
    if end < 4 and not (end >= 2 and transcript[cut - 1] in ".!?…"):       # "I think the..." may open your sentence too
        return transcript
    rest = transcript[cut:].lstrip(" ,.;:!?-…")
    if len(_words(rest)) < 2:
        rest = _your_stop(transcript[:cut], hers) or rest       # "...every single night. Stop. In the rain."
    stub = re.match(r"((?:[\w']+ ){0,1}[\w']+)[.!?…]+\s+(?=\S+ \S+ \S)", rest)     # "...every day. I think we" -> her last word, misheard
    if transcript[cut - 1] not in ".!?…" and stub and not has_interrupt_word(stub.group(1)) and not _YES_NO.search(stub.group(1)):
        rest = rest[stub.end():]
    return rest


def _your_stop(transcript: str, hers: Iterable[str]) -> str:
    """A "stop" or "wait" heard more often than she said it: you, talking over her."""
    said, heard = f" {'  '.join(hers)} ", f" {_plain(transcript).replace(' ', '  ')} "
    for m in _STRONG.finditer(transcript or ""):
        word = f" {_plain(m.group(0)).replace(' ', '  ')} "
        if heard.count(word) > said.count(word):
            return m.group(0)
    return ""


def new_word(word: str, recent: Iterable[Tuple[float, str]], now: Optional[float] = None) -> bool:
    """One word after her line that isn't one of hers."""
    hers = _her_words(recent, time.time() if now is None else now)
    return bool(hers) and len(word) > 1 and all(_same(w) not in hers for w in _words(word))


_YES_NO = re.compile(r"\b(?:no|nope|nah|not|never|yes|yeah|yep|sure|okay|ok)\b", re.I)


def _plain(text: str) -> str:
    return " ".join(_same(w) for w in _words(text))


def only_her(partial: str, recent: Iterable[Tuple[float, str]], now: Optional[float] = None) -> bool:
    """So far the mic has heard nothing but her own line (a partial transcript, perhaps with its last word misheard)."""
    now = time.time() if now is None else now
    if _your_stop(partial, _her_words(recent, now)):
        return False
    heard, hers = [_same(w) for w in _words(partial)], " ".join(_her_words(recent, now))
    if not heard or not hers or not _cfg("ECHO_GUARD_ENABLED", True):
        return False
    if f" {' '.join(heard)} " in f" {hers} ":
        return True
    if len(heard) >= 3 and f" {' '.join(heard[:-1])} " in f" {hers} ":     # "Every winter the Lumi" for "...the lake"
        return True
    rest = without_her(partial, recent, now)
    return len(_words(rest)) <= 1 if rest != partial else is_echo(partial, recent, now)


def _same(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _her_words(recent: Iterable[Tuple[float, str]], now: float) -> list:
    said = " ".join(re.sub(r"\[[^\]]*\]", " ", t) for ts, t in recent if now - ts <= ECHO_RECENT_S)
    return [_same(w) for w in _words(said)]


# ── 3. barge-in ────────────────────────────────────────────────
class BargeIn:
    """Pending -> confirmed (she's stopped) or resolved at the final transcript."""

    def __init__(self):
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        self.pending = False
        self.confirmed = False
        self.mode = ""                 # "speaking" | "generating"
        self.voiced_ms = 0.0
        self.partial = ""
        self.only_her = False          # the partial is just her own line coming back through the mic
        self.armed_at = 0.0
        self.continuation = False      # you're finishing a thought: only strong words stop her

    def arm(self, mode: str, now: Optional[float] = None, continuation: bool = False) -> None:
        with self._lock:
            self.reset()
            self.pending = True
            self.mode = mode
            self.armed_at = time.time() if now is None else now
            self.continuation = continuation

    def _should_confirm(self) -> bool:
        if self.only_her:
            return False
        if self.continuation:
            return has_strong_interrupt(self.partial)
        if has_interrupt_word(self.partial):
            return True
        commit = max(float(_cfg("BARGE_IN_CONFIRM_MS", 500)), commit_ms())
        if self.voiced_ms >= max(float(_cfg("BARGE_IN_FORCE_MS", 1500)), commit):
            return True
        return (self.voiced_ms >= commit
                and bool(self.partial) and not is_backchannel(self.partial))

    def confirm(self) -> None:
        """She was stopped by something heard outside the partials."""
        with self._lock:
            self.confirmed = self.confirmed or self.pending

    def _confirm_if_ready(self) -> bool:
        if self.pending and not self.confirmed and self._should_confirm():
            self.confirmed = True
            return True
        return False

    def on_chunk(self, user_voice: bool, chunk_ms: float) -> bool:
        """True exactly once: when this chunk confirms the barge-in."""
        with self._lock:
            if not self.pending or self.confirmed:
                return False
            if user_voice:
                self.voiced_ms += chunk_ms
            return self._confirm_if_ready()

    def on_partial(self, text: str, only_her: bool = False) -> bool:
        with self._lock:
            if not self.pending or self.confirmed:
                return False
            self.partial, self.only_her = text or "", only_her
            return self._confirm_if_ready()

    def resolve_final(self, text: str) -> Optional[str]:
        """At the final transcript of a pending (unconfirmed) barge-in:
        "drop" (a backchannel, or a short noise: she keeps going), "interrupt"
        (real words: stop her now and take the turn), or None (nothing pending)."""
        with self._lock:
            if not self.pending or self.confirmed:
                return None
            if is_backchannel(text):
                return "drop"
            if self.continuation:
                # The rest of what you were saying: she yields, it isn't a barge-in.
                return "interrupt" if has_strong_interrupt(text) else "continue"
            if (not has_interrupt_word(text) and len(_words(text)) <= SHORT_WORDS
                    and self.voiced_ms < commit_ms()):
                return "drop"
            return "interrupt"


# ── 5. split speech: continuation window and reply hold ────────
def _seconds(env: str, name: str, default: float) -> float:
    try:
        return max(0.0, float(os.environ[env]))
    except (KeyError, ValueError):
        return float(_cfg(name, default))


def continuation_s() -> float:
    """CONTINUATION_S: speech starting this soon after your last final is the
    rest of that turn (LUMI_CONTINUATION_S, else constants, else 2.5)."""
    return _seconds("LUMI_CONTINUATION_S", "CONTINUATION_S", 2.5)


def hold_reply_s() -> float:
    """HOLD_REPLY_S: how long a final that trails off holds her reply
    (LUMI_HOLD_REPLY_S, else constants, else 1.5)."""
    return _seconds("LUMI_HOLD_REPLY_S", "HOLD_REPLY_S", 1.5)


def trails_off(text: str) -> bool:
    """You aren't done: it ends in a comma, "...", a dash, or a word like "and" / "um".
    A question or an exclamation is finished, whatever its last word."""
    text = (text or "").strip()
    words = _words(text)
    if not words or text.endswith(("?", "!")):
        return False
    if text.endswith(".") and not text.endswith("...") and words[-1] in ENDS_A_SENTENCE:
        return False
    return text.endswith((",", "...", "…", "-", "—")) or words[-1] in CONTINUATION_WORDS


class TurnHold:
    """One spoken turn made of several finals. A final that trails off is held
    (no message, so no model call) for hold_reply_s(); speech that starts while
    it's held, or within continuation_s() of the last final, joins it. The hold
    restarts from each new final and waits while you're talking."""

    def __init__(self):
        self._lock = threading.Lock()
        self.pending = ""
        self.hold_until = 0.0
        self.recording = False
        self.last_final_at: Optional[float] = None

    def _in_window(self, now: float) -> bool:
        return bool(self.pending) or (
            self.last_final_at is not None and now - self.last_final_at <= continuation_s())

    def start(self, now: float) -> bool:
        """You started talking. True if it continues the last turn."""
        with self._lock:
            self.recording = True
            return self._in_window(now)

    def end(self, now: float) -> None:
        with self._lock:
            self.recording = False
            if self.pending:                       # no final came (a noise): hold again
                self.hold_until = max(self.hold_until, now + hold_reply_s())

    def final(self, text: str, now: float) -> str:
        """A final transcript: returns it joined to a held one (and clears that)."""
        with self._lock:
            self.last_final_at = now
            merged = f"{self.pending} {text}".strip() if self.pending else text
            self.pending = ""
            return merged

    def hold(self, text: str, now: float) -> None:
        with self._lock:
            self.pending = text
            self.hold_until = now + hold_reply_s()

    def due(self, now: float) -> Optional[str]:
        """The held turn once its hold is over and you're not talking, else None."""
        with self._lock:
            if self.pending and not self.recording and now >= self.hold_until:
                text, self.pending = self.pending, ""
                return text
            return None


# ── 4. a stop word under her voice ─────────────────────────────
MIC_RATE = 16000
AEC_WINDOW_S = 2.0            # the room is fitted on this much sound
AEC_MIN_S = 0.8               # less than this can't be fitted
AEC_TAPS = 2048               # 128 ms of room
AEC_LEAD = 256                # the filter starts this many samples before the loudest path
AEC_LAG_S = (-0.15, 0.45)     # where her sound can turn up after it was handed to the speakers
AEC_LISTEN_S = 1.6            # what is transcribed
AEC_FRAME = 512
AEC_LEFT = 0.35               # a frame is you when this much of her echo's loudness is left over
AEC_FRAMES = 4                # and this many frames of the last AEC_LISTEN_S are

_STOP_NOW = re.compile(r"\b(?:wait|stop|hold on|hang on|shut up)\b", re.I)


def echo_cancel_on() -> bool:
    return os.environ.get("LUMI_ECHO_CANCEL", "1") != "0" and bool(_cfg("ECHO_GUARD_ENABLED", True))


def from_stop_word(text: str) -> str:
    """What you said from the stop word on ("Please. Wait, what was that?" -> "Wait, what was that?")."""
    found = _STOP_NOW.search(text or "")
    return text[found.start():].strip() if found else ""


def says_stop(text: str, recent: Iterable[Tuple[float, str]] = (), now: Optional[float] = None) -> bool:
    """A stop word that isn't just a piece of her own line ("I kept trying to stop the kettle")."""
    if not _STOP_NOW.search(text or ""):
        return False
    return not _words(_STOP_NOW.sub(" ", text)) or not only_her(text, recent, now)


class EchoCanceller:
    """The mic without her, for finding a stop word (numpy and scipy, both there with the voice extra)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._mic: Deque[Tuple[float, bytes]] = deque()
        self._lag = 0                  # samples; the last delay found with confidence

    def note_mic(self, data: bytes, now: Optional[float] = None) -> None:
        now = time.time() if now is None else now
        with self._lock:
            if self._mic and now - self._mic[-1][0] > 0.5:         # the mic was off: not one piece of sound
                self._mic.clear()
            self._mic.append((now, bytes(data)))
            while len(self._mic) > AEC_WINDOW_S * MIC_RATE / AEC_FRAME + 1:
                self._mic.popleft()

    def clear(self) -> None:
        with self._lock:
            self._mic.clear()

    def your_voice(self, playback: "PlaybackLevel"):
        """The last moments of the mic with her taken out (float32, 16-bit scale), or None when nobody
        else is talking."""
        import numpy as np
        with self._lock:
            chunks = list(self._mic)
        if not chunks:
            return None
        mic = np.frombuffer(b"".join(c for _, c in chunks), np.int16).astype(np.float32)
        ends = np.cumsum([len(c) // 2 for _, c in chunks]) / MIC_RATE
        start = min(t - e for (t, _), e in zip(chunks, ends))      # chunks are only ever late
        segments = playback.audio(start - 1.0)
        if not segments:
            return None
        skip = max(0, int((segments[0][0] - start) * MIC_RATE))    # before she started, it's all you
        mic, start = mic[skip:], start + skip / MIC_RATE
        if len(mic) < AEC_MIN_S * MIC_RATE:
            return None
        her = np.zeros(len(mic), np.float32)
        for at, sound in segments:
            self._place(np, her, mic, int(round((at - start) * MIC_RATE)), sound)
        left = mic - self._echo(np, mic, her)
        n = min(len(mic), int(AEC_LISTEN_S * MIC_RATE)) // AEC_FRAME * AEC_FRAME
        loud = lambda a: np.sqrt((a[-n:].reshape(-1, AEC_FRAME) ** 2).mean(1))
        yours = loud(left) > np.maximum(SPEECH_RMS, AEC_LEFT * loud(mic - left))
        return left[-n:] if yours.sum() >= AEC_FRAMES else None

    def _place(self, np, her, mic, at, sound):
        """Add one piece of her playback to `her` where the mic heard it."""
        lo, hi = (int(s * MIC_RATE) for s in AEC_LAG_S)
        size = 1 << int(np.ceil(np.log2(len(mic) + len(sound) + hi - lo)))
        cross = np.fft.rfft(mic, size) * np.conj(np.fft.rfft(sound, size))
        cross /= np.abs(cross) ** 0.7 + 1e-6                       # sharpens the peak: speech is periodic
        found = np.abs(np.fft.irfft(cross, size)[np.arange(at + lo, at + hi) % size])
        best = int(found.argmax())
        if found[best] > 6 * found.mean():
            self._lag = best + lo
        a = at + self._lag - AEC_LEAD
        s, e = max(0, a), min(len(her), a + len(sound))
        if e > s:
            her[s:e] += sound[s - a:e - a]

    @staticmethod
    def _echo(np, mic, her):
        """Her voice as the mic heard it: the room filter that explains the mic best."""
        from scipy.linalg import solve_toeplitz
        size = 1 << int(np.ceil(np.log2(len(mic) + AEC_TAPS)))
        spectrum = np.fft.rfft(her, size)
        own = np.fft.irfft(np.abs(spectrum) ** 2, size)[:AEC_TAPS]
        if own[0] < 1.0:
            return np.zeros_like(mic)
        own[0] = own[0] * 1.0005 + 1.0                             # keeps silence and pure tones solvable
        room = solve_toeplitz(own, np.fft.irfft(np.fft.rfft(mic, size) * np.conj(spectrum), size)[:AEC_TAPS])
        return np.fft.irfft(spectrum * np.fft.rfft(room, size), size)[:len(mic)].astype(np.float32)


class PlaybackLevel:
    """Her output loudness over the last moments (tts.py writes, the echo guard reads)."""

    def __init__(self):
        self._levels: Deque[Tuple[float, float]] = deque(maxlen=64)
        self._audio: Deque[Tuple[float, int, bytes]] = deque(maxlen=512)      # (start, rate, 16-bit mono)
        self._lock = threading.Lock()

    def note(self, rms: float, now: Optional[float] = None) -> None:
        with self._lock:
            self._levels.append((time.time() if now is None else now, float(rms)))

    def note_audio(self, chunk: bytes, rate: int, now: Optional[float] = None) -> None:
        """What she's playing, for the echo canceller. A chunk follows the one before it unless there was a gap."""
        now = time.time() if now is None else now
        with self._lock:
            if self._audio:
                at, r, last = self._audio[-1]
                end = at + len(last) / 2 / r
                if r == rate and now - end < 0.15:
                    now = end
                while self._audio and self._audio[0][0] < now - AEC_WINDOW_S - 1.5:
                    self._audio.popleft()
            self._audio.append((now, rate, bytes(chunk)))

    def audio(self, since: float):
        """[(start time, samples at MIC_RATE)] of her playback since then, one entry per unbroken stretch."""
        import numpy as np
        with self._lock:
            chunks = [c for c in self._audio if c[0] + len(c[2]) / 2 / c[1] >= since]
        out, end, last = [], None, 0
        for at, rate, chunk in chunks:
            if end is None or rate != last or abs(at - end) > 0.001:
                out.append((at, rate, []))
            out[-1][2].append(chunk)
            end, last = at + len(chunk) / 2 / rate, rate
        return [(at, _to_mic_rate(np, np.frombuffer(b"".join(c), np.int16).astype(np.float32), rate))
                for at, rate, c in out]

    def samples(self):
        """(time, rms) of her recent playback chunks: the echo guard's reference."""
        with self._lock:
            return list(self._levels)

    def current(self, now: Optional[float] = None) -> float:
        now = time.time() if now is None else now
        with self._lock:
            recent = [r for t, r in self._levels if now - t <= LEVEL_WINDOW_S]
        return max(recent) if recent else 0.0


def _to_mic_rate(np, sound, rate):
    if rate == MIC_RATE:
        return sound
    from math import gcd
    from scipy.signal import resample_poly
    g = gcd(MIC_RATE, rate)
    return resample_poly(sound, MIC_RATE // g, rate // g).astype(np.float32)
