"""
Live subtitles for what plays on this PC (web/subtitles.js), all local and on the processor.

    ear       this PC's sound without Lumi's own voice, or one program's (modules/app_audio.py). Kept in memory only.
    phrases   Silero VAD finds speech; silence, music and noise go no further.
    language  Whisper base looks at a few seconds of speech, less and less often while the answer stays the same. A new
              language needs several seconds of its own (Language), so one foreign word changes nothing.
    hear      a quick model for English, Japanese, Mandarin and Korean, a streaming one for Vietnamese, Spanish, French and
              German (modules/subtitle_models.py). Only the one in use is loaded; both write a line while it is being said.
    voices    in a collab each voice is numbered and keeps its own language (Speakers); a phrase is cut where the voice changes.
              Voice prints stay in memory, never saved or sent, and go when the subtitles stop.
    tracker   optional and off by default: a second process names who spoke each line, a moment after the line; the voice
              prints go on choosing languages, and take over the labels in games, without room on the card or if it fails.
    translate Hy-MT3 in Ollama, off the graphics card, with the last lines as context.

Modes: auto (lines only while a language you don't understand is spoken; until then only the language check runs), always,
original, translated, bilingual, off. During a game everything uses fewer threads and lines come whole instead of growing;
the page is told ("light"), and also when lines had to be skipped ("behind").

What was heard is data: it goes to the translator as the text to translate, never to Lumi's chat, tools or memory. Nothing is
saved unless you switch on "Keep a transcript" (data/tasks/subtitles/, never memory). Off until you start it; stops by itself
after IDLE_STOP_S without speech. LUMI_TRANSLATE=0 removes it, LUMI_TRANSLATE_MODEL picks another Ollama translator.
"""
from __future__ import annotations

import json
import os
import queue
import re
import threading
import time
from collections import OrderedDict, deque
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from modules import subtitle_models as models

RATE = 16000
WIN = 512                       # Silero's window (32 ms)
SPEECH, QUIET = 0.5, 0.35       # probability that counts as speech / as a pause
PAUSE_S = 0.4
MIN_SPEECH_S = 0.35
MAX_S = 7.0                     # a phrase without a pause is cut here, at its quietest moment
LEAD_S = 0.25
SILENT = 3e-4                   # quieter than this is not worth a look
GROW_S = 0.6                    # a line is heard again after this much more speech
IDLE_STOP_S = 20 * 60
REST_S = 180                    # nobody spoke this long: the speech model leaves memory until someone does
CLUE_S, LOOK_GAP_S, WIDE_LOOK_S = 2.5, 4.0, 6.0           # a phrase that sounds like another language: how long it must be, and how often to ask
TURN_S, TURN_STEP_S, TURN_SIDE_S = 1.5, 0.5, 0.8      # a change of voice: how much is compared, how often, the least on a side
LOOK_BACK_S = 4.0                               # no print is taken of more than this while a phrase grows: its cost stays flat
TURN = 0.3                      # voice prints less alike than this are two people
KEPT_S = 60                     # after a stop the models stay this long, for a quick restart
MAX_WAITING = 3                 # further behind than this, the oldest line stays untranslated
CONTEXT_LINES, CONTEXT_GAP_S = 6, 20       # full: the older half goes, so the rest stays what Ollama has already read
STATE = os.path.join("data", "tasks", "subtitles.json")
KEEP_DIR = os.path.join("data", "tasks", "subtitles")
MODES = ("auto", "always", "original", "translated", "bilingual", "off")
DEFAULTS = {"mode": "off", "understand": ["en"], "to": "en", "spoken": "auto", "source": "", "own_voice": False, "keep": False, "card": False, "sharp": False, "tracker": False}
LABEL_WAIT_S, LABEL_GIVE_UP_S = 3.0, 60.0       # then half a phrase names its speaker; then the line stays unnamed
# What speech models write over music and silence.
_GHOSTS = re.compile(r"^(ご視聴ありがとうございました|チャンネル登録.*|最後までご視聴.*|字幕.*|おやすみなさい)[。.!！]*$")
_GHOSTS_EN = re.compile(r"^(thanks? (you )?(so much |very much )?for watching.*|please (like and )?subscribe.*|subtitles by.*|you|bye\.?( bye)?|thank you)\W*$", re.I)
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")


def enabled() -> bool:
    return os.environ.get("LUMI_TRANSLATE", "1") != "0"


# ═══════════════ your choices ═══════════════
_settings_lock = threading.Lock()


def _clean(d: Any) -> Dict[str, Any]:
    d = d if isinstance(d, dict) else {}
    out = dict(DEFAULTS)
    if d.get("mode") in MODES:
        out["mode"] = d["mode"]
    if d.get("to") in models.LANGUAGES:
        out["to"] = d["to"]
    if isinstance(d.get("understand"), list):
        out["understand"] = [x for x in models.LANGUAGES if x in d["understand"]]
    if d.get("spoken") in models.LANGUAGES:
        out["spoken"] = d["spoken"]
    if re.fullmatch(r"[\w .()+-]{1,60}\.exe", str(d.get("source") or "")):
        out["source"] = d["source"]
    for k in ("own_voice", "keep", "card", "sharp", "tracker"):
        out[k] = d.get(k) is True
    return out


def settings() -> Dict[str, Any]:
    try:
        with open(STATE, encoding="utf-8") as f:
            return _clean(json.load(f))
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save_settings(change: Dict[str, Any]) -> Dict[str, Any]:
    with _settings_lock:
        now = _clean({**settings(), **{k: v for k, v in change.items() if k in DEFAULTS}})
        os.makedirs(os.path.dirname(STATE) or ".", exist_ok=True)
        tmp = f"{STATE}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(now, f, indent=1)
        os.replace(tmp, STATE)
        return now


def kept() -> List[str]:
    try:
        return sorted(n for n in os.listdir(KEEP_DIR) if re.fullmatch(r"\d{4}-\d\d-\d\d\.txt", n))
    except OSError:
        return []


def forget_kept() -> int:
    names = kept()
    for n in names:
        os.remove(os.path.join(KEEP_DIR, n))
    return len(names)


# ═══════════════ deciding ═══════════════
class Language:
    """What is being spoken. One word or a chorus proves little, so a new language needs several seconds of its own."""
    SURE, FIRST_S, CHANGE_S = 0.7, 1.8, 6.0

    def __init__(self, now: str = ""):
        self.now, self.rival, self.seconds = now, "", 0.0

    def heard(self, lang: str, sure: float, seconds: float) -> str:
        if sure < self.SURE:
            return self.now
        if lang == self.now:
            self.rival, self.seconds = "", 0.0
            return self.now
        self.seconds = seconds + (self.seconds if lang == self.rival else 0.0)
        self.rival = lang
        if self.seconds >= (self.CHANGE_S if self.now else self.FIRST_S):
            self.now, self.rival, self.seconds = lang, "", 0.0
        return self.now

    def phrase(self, lang: str, sure: float, seconds: float) -> str:
        """The same for one phrase that already looked like another language: 2.5 seconds of it are enough when it's very sure."""
        if sure >= 0.85 and seconds >= CLUE_S:
            self.now, self.rival, self.seconds = lang, "", 0.0
        return self.now


class Checks:
    """When to look at the language again: soon while it's unclear, then after 8, 16 and 30 seconds of speech."""
    FIRST, SOON, LONGEST = 2.0, 4.0, 30.0

    def __init__(self):
        self.gap, self.need = 8.0, self.FIRST
        self.clips: deque = deque()
        self.since = 0.0

    def add(self, clip: np.ndarray) -> None:
        self.clips.append(clip)
        self.since += len(clip) / RATE
        while len(self.clips) > 1 and sum(map(len, self.clips)) - len(self.clips[0]) >= self.SOON * RATE:
            self.clips.popleft()

    def due(self, slower: float = 1.0) -> bool:
        return self.since >= self.need * (slower if self.need > self.SOON else 1.0)

    def take(self) -> np.ndarray:
        self.since = 0.0
        return np.concatenate(list(self.clips))[-int(8 * RATE):]

    def result(self, clear: bool) -> None:
        if clear:
            self.need, self.gap = self.gap, min(self.LONGEST, self.gap * 2)
        else:
            self.need, self.gap = self.SOON, 8.0

    def soon(self) -> None:
        self.need = min(self.need, self.SOON)


class Speaker:
    def __init__(self, n: int, total: np.ndarray):
        self.n, self.total, self.name = n, total, ""
        self.lang: Optional[Language] = None          # their own, once they've been heard
        self.own = False                              # False: still the language of whoever spoke before
        self.checks: Optional[Checks] = None
        self.slots: set = set()                       # which of the tracker's voices are this one


class Speakers:
    """Who is talking, by voice print (unit vectors). Numbered as they are first heard; in memory only."""
    SAME, NEW, NEAR = 0.55, 0.45, 0.1            # surely them, surely somebody else, two voices too close to choose
    MEET_S, MOST = 1.5, 12                      # speech needed to number a new voice; no more voices than this

    def __init__(self):
        self.all: List[Speaker] = []
        self.count = 0                                # numbers are never handed out twice
        self.limit = 0                                # how many you said are talking; 0: as many as are heard
        self.last = None                              # the newest phrase heard: (weighted print, was it learned from)

    def add(self, total: np.ndarray) -> Speaker:
        if len(self.all) >= self.MOST:
            raise ValueError(f"Lumi keeps at most {self.MOST} voices apart. Merge or remove one first.")
        if self.limit:
            self.limit = max(self.limit, len(self.all) + 1)       # one you add yourself counts too
        self.count += 1
        self.all.append(Speaker(self.count, total))
        return self.all[-1]

    def get(self, voice: Any) -> Speaker:
        who = next((s for s in list(self.all) if str(s.n) == str(voice)), None)
        if who is None:
            raise ValueError("That speaker is gone. Names last while the subtitles run.")
        return who

    def relabel(self, print_: tuple, was: Any, to: Any) -> Speaker:
        """You say a phrase was somebody else: its print leaves the one and teaches the other. "new" is a voice of its own."""
        vec, learned = print_
        old = next((s for s in self.all if s.n == was), None)
        who = self.add(np.zeros_like(vec)) if str(to) == "new" else self.get(to)
        if who is old:
            return who
        if old is not None and learned:
            old.total = old.total - vec
        who.total = who.total + vec
        return who

    def merge(self, voice: Any, into: Any) -> None:
        a, b = self.get(voice), self.get(into)
        if a is b:
            raise ValueError("Those are the same speaker.")
        b.total, b.name = b.total + a.total, b.name or a.name
        b.slots |= a.slots
        self.remove(a.n)

    def remove(self, voice: Any) -> None:
        gone = self.get(voice)
        self.all = [s for s in self.all if s is not gone]

    def clear(self) -> None:
        """Every voice goes and numbering starts over; how many are talking stays."""
        self.all, self.count, self.last = [], 0, None

    def _closest(self, v: np.ndarray) -> List[tuple]:
        return sorted(((float(np.dot(v, s.total)) / (float(np.linalg.norm(s.total)) or 1.0), s) for s in self.all if s.total.shape == v.shape),
                      key=lambda x: -x[0])                   # a voice the tracker met with no print yet has nothing to compare

    def tracked(self, slot: int, print_: Optional[tuple]) -> Optional[Speaker]:
        """The voice in this place of the tracker's. A place not met yet is the voice its print surely is (the tracker was
        started again), else a new one; None when there is no room for one."""
        who = next((s for s in self.all if slot in s.slots), None)
        if who is None:
            v = None if print_ is None else print_[0] / (float(np.linalg.norm(print_[0])) or 1.0)
            who = None if v is None else self.match(v)
            if who is None or who.slots:
                if len(self.all) >= (self.limit or self.MOST):
                    return None
                who = self.add(np.zeros(1, np.float32) if v is None else np.zeros_like(v))
            who.slots.add(slot)
        if print_ is not None and print_[1]:
            who.total = who.total + print_[0]
        return who

    def match(self, v: np.ndarray) -> Optional[Speaker]:
        """The voice this surely is, learning nothing from it."""
        near = self._closest(v)
        if not near or near[0][0] < self.SAME or (len(near) > 1 and near[1][0] >= self.NEW and near[0][0] - near[1][0] < self.NEAR):
            return None
        return near[0][1]

    def hear(self, v: np.ndarray, seconds: float) -> tuple:
        """(speaker or None, unsure). Unsure, such as two people at once, is not learned from."""
        near = self._closest(v)
        best = near[0][0] if near else -1.0
        sure = self.match(v)
        self.last = (v * min(seconds, 5.0), False)
        if sure:
            self.last = (self.last[0], True)
            sure.total = sure.total + v * min(seconds, 5.0)
            return sure, False
        if best < self.NEW and seconds >= self.MEET_S and len(self.all) < (self.limit or self.MOST):
            self.last = (self.last[0], True)
            return self.add(self.last[0]), False
        if not near or seconds < self.MEET_S:
            return None, False
        return near[0][1], True

    def names(self) -> Dict[str, str]:
        return {str(s.n): s.name for s in list(self.all)}


class Segmenter:
    """Feed 16 kHz mono float32; returns finished phrases as (audio, how sure it was speech). `probs(audio)` gives one speech
    probability per WIN samples. `open()` is the phrase being said right now."""
    BEFORE = 16                 # windows heard again before the new ones, so the model has its run-up

    def __init__(self, probs: Callable[[np.ndarray], np.ndarray]):
        self.probs = probs
        self.clear()

    def clear(self) -> None:
        self.buf, self.p = np.zeros(0, dtype=np.float32), np.zeros(0, dtype=np.float32)

    def _drop(self, windows: int) -> None:
        self.buf, self.p = self.buf[windows * WIN:], self.p[windows:]

    def open(self) -> Optional[np.ndarray]:
        loud = np.flatnonzero(self.p >= SPEECH)
        if len(loud) * WIN < 0.25 * RATE:
            return None
        return self.buf[max(0, int(loud[0] - LEAD_S * RATE / WIN)) * WIN:len(self.p) * WIN]

    def cut(self, samples: int) -> tuple:
        """End the open phrase after `samples` of it, as (audio, how sure); the rest stays open."""
        loud = np.flatnonzero(self.p >= SPEECH)
        start = max(0, int(loud[0] - LEAD_S * RATE / WIN))
        end = start + samples // WIN
        clip, said = self.buf[start * WIN:end * WIN], self.p[start:end][self.p[start:end] >= SPEECH]
        self._drop(end)
        return clip, float(said.mean()) if len(said) else 0.0

    def feed(self, audio: np.ndarray) -> List[tuple]:
        self.buf = np.concatenate([self.buf, audio.astype(np.float32)])
        n, had = len(self.buf) // WIN, len(self.p)
        if n > had:
            before = min(had, self.BEFORE)
            new = self.buf[had * WIN:n * WIN]
            if float(np.abs(new).max()) < SILENT:
                fresh = np.zeros(n - had, dtype=np.float32)
            else:
                fresh = np.asarray(self.probs(self.buf[(had - before) * WIN:n * WIN].copy()), dtype=np.float32).reshape(-1)[before:]
            self.p = np.concatenate([self.p, fresh])
        if not n:
            return []
        p, per_s = self.p, RATE / WIN
        loud = np.flatnonzero(p >= SPEECH)
        if not len(loud):
            self._drop(max(0, n - int(np.ceil(LEAD_S * per_s))))      # nothing yet: keep a little run-up
            return []
        last, end = np.flatnonzero(p >= QUIET)[-1], None
        if (n - 1 - last) / per_s >= PAUSE_S:
            end = min(n, int(last + 0.15 * per_s) + 1)
        elif n / per_s >= MAX_S:
            tail = int(2 * per_s)
            end = n - tail + int(np.argmin(p[-tail:])) + 1
        if end is None:
            return []
        start = max(0, int(loud[0] - LEAD_S * per_s))
        clip, said = self.buf[start * WIN:end * WIN], p[:end][p[:end] >= SPEECH]
        self._drop(end)
        return [(clip, float(said.mean()))] if len(said) / per_s >= MIN_SPEECH_S else []


def is_ghost(text: str, lang: str = "ja") -> bool:
    if lang == "en" and _GHOSTS_EN.match(str(text or "").strip()):
        return True
    t = re.sub(r"\s+", "", str(text or ""))
    if len(re.sub(r"\W", "", t)) < 2 or _GHOSTS.match(t):
        return True
    return bool(re.match(r"^(.{1,6}?)\1{5,}", t))            # "ああああああ…" over music


def wrong_script(text: str, to: str) -> bool:
    """Characters of another language in the answer: the translator drifted."""
    if to in ("ja", "zh", "ko"):
        return bool(text) and not _CJK.search(text) and len(text) > 12
    return len(_CJK.findall(str(text or ""))) >= 2


def odd(text: str, lang: str, now: str) -> bool:
    """The quick model knows four languages and forces the rest into them: another language than so far, or one line in two scripts."""
    if now == "vi":                                          # hardly a Vietnamese sentence goes without its marks
        return len(text) >= 25 and not re.search(r"[ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ]", text.lower())
    letters = len(re.findall(r"[A-Za-z]", text))
    return lang != now or (len(_CJK.findall(text)) >= 2 and letters >= 6 and lang == "en")


def too_long(text: str, source: str) -> bool:
    """It explained itself, or ran on."""
    return len(text) > 60 + 6 * len(source)


def playing(signals=None) -> bool:
    from modules import gaming_mode, resource_governor
    return gaming_mode.is_enabled() or resource_governor.in_game()


# ═══════════════ the subtitles ═══════════════
class Translator:
    def __init__(self, signals=None, emit: Callable[[str, dict], None] = lambda e, p: None):
        self.signals, self.emit = signals, emit
        self._lock = threading.Lock()
        self._wish = 0                  # the newest start or stop wins
        self._stop = threading.Event()
        self._threads: List[threading.Thread] = []
        self.state, self.error = "off", ""      # off | loading | on | error
        self.pace, self.note = "full", ""       # full | light | behind; note: waiting | other
        self.lang = Language()
        self.speakers = Speakers()              # this session's voices, as the page shows them
        self.ears = self.speakers               # the same by voice print; another list only while the tracker names the lines
        self._tracked = Speakers()              # the tracker's
        self.tracker: Any = None
        self.no_tracker = 0.0                   # not before this time: it failed, or the card had no room
        self.waiting: Dict[int, tuple] = {}             # line id -> (start, end, since, print): the tracker hasn't named it yet
        self._by_print: Dict[int, tuple] = {}           # line id -> (voice, print) as the voice prints had it
        self._no_voices = False
        self.lines: deque = deque(maxlen=40)
        self._prints: Dict[int, tuple] = {}             # line id -> the voice print of its phrase, for your corrections
        self.set = settings()
        self.listeners: List[Callable[[dict], None]] = []        # finished lines, for something you switched on (Watch Together)
        self._n = 0
        self._heard_at = 0.0
        self._cache: "OrderedDict[tuple, str]" = OrderedDict()
        self._models: Dict[str, Any] = {}
        self._keep: Optional[threading.Timer] = None
        self._no_card = 0.0
        self.took: deque = deque(maxlen=200)                     # (first words, whole line) in ms, for the performance page

    # ── switch ──
    def snapshot(self) -> Dict[str, Any]:
        return {"enabled": enabled(), **self._now(), "lines": list(self.lines), "settings": self.set, "languages": models.LANGUAGES, "kept": len(kept())}

    def _now(self) -> Dict[str, Any]:
        return {"state": self.state, "error": self.error, "pace": self.pace, "note": self.note, "lang": self.lang.now, "voices": self.speakers.names(), "people": self.speakers.limit}

    def _tell(self) -> None:
        self.emit("translate_state", self._now())

    def _set(self, state: str, error: str = "") -> None:
        self.state, self.error = state, error
        if state != "on":
            self.pace, self.note = "full", ""
        self._tell()

    def _mark(self, **now) -> None:
        if any(getattr(self, k) != v for k, v in now.items()):
            for k, v in now.items():
                setattr(self, k, v)
            self._tell()

    def change(self, d: Dict[str, Any]) -> None:
        old, self.set = self.set, save_settings(d)
        if self.set["mode"] == "off":
            self.stop()
        elif self.state == "on" and any(old[k] != self.set[k] for k in ("source", "own_voice")):
            self.stop()
            self.start()
        if old["tracker"] != self.set["tracker"]:
            self.no_tracker = 0.0                               # switched on again: another try
        if old["spoken"] != self.set["spoken"]:
            fixed = self.set["spoken"]
            self.lang = Language(fixed) if fixed != "auto" else Language()      # a named language counts at once

    def start(self) -> None:
        if self.set["mode"] == "off":
            raise ValueError("Subtitles are switched off. Pick a mode first.")
        with self._lock:
            if self.state in ("loading", "on"):
                return
            self._wish += 1
            mine = self._wish
        for t in list(self._threads):                   # the last one is still finishing
            t.join(20)
        with self._lock:
            if mine != self._wish:                      # switched off again, or another tab was first
                return
            if any(t.is_alive() for t in self._threads):
                raise ValueError("Still stopping. Try again in a few seconds.")
            self._stop = threading.Event()
            if self._keep:
                self._keep.cancel()
            self._set("loading")
            t = threading.Thread(target=self._run, args=(self._stop,), name="live-subtitles", daemon=True)
            self._threads = [t]
            t.start()

    def stop(self) -> None:
        self._wish += 1
        self._stop.set()
        if self.state in ("loading", "on"):
            self._set("off")

    def rename(self, voice: Any, name: Any) -> None:
        """A name for a voice, for this session only; empty goes back to its number."""
        who = self.speakers.get(voice)
        who.name = "".join(c for c in str(name or "") if c.isprintable()).strip()[:24]
        self._tell()

    def fix_line(self, line: Any, to: Any) -> None:
        """One tap: this line was said by somebody else."""
        row = next((r for r in list(self.lines) if str(r["id"]) == str(line)), None)
        print_ = self._prints.get(row["id"]) if row else None
        if print_ is None:
            raise ValueError("That line can no longer be changed.")
        who = self.speakers.relabel(print_, row["voice"], to)
        self._prints[row["id"]] = (print_[0], True)
        self.waiting.pop(row["id"], None)                       # your word beats the tracker's
        row.update(voice=who.n, unsure=False)
        self.emit("translate_line", dict(row))
        self._tell()

    def merge_voices(self, voice: Any, into: Any) -> None:
        self.speakers.merge(voice, into)
        self._moved(int(voice), int(into))

    def remove_voice(self, voice: Any) -> None:
        self.speakers.remove(voice)
        self._moved(int(voice), 0)

    def clear_voices(self) -> None:
        had = [s.n for s in self.speakers.all]
        for voices in (self.speakers, self.ears, self._tracked):
            voices.clear()
        self.waiting.clear()
        self._by_print.clear()
        for n in had:
            self._moved(n, 0)
        self._tell()

    def _moved(self, was: int, now: int) -> None:
        for row in list(self.lines):
            if row["voice"] == was:
                row["voice"] = now
                self.emit("translate_line", dict(row))
        self._tell()

    def set_people(self, n: Any) -> None:
        """How many are talking, when you know: no new voice is made past it. 0 goes back to detecting it."""
        try:
            n = int(n or 0)
        except (TypeError, ValueError):
            raise ValueError("Pick a number of people.")
        if not 0 <= n <= Speakers.MOST:
            raise ValueError(f"Pick between 1 and {Speakers.MOST} people, or auto detect.")
        self.speakers.limit = self.ears.limit = n
        self._tell()

    def follow(self, tracker: bool) -> None:
        """Whose labels the page shows: the tracker's, or the voice prints' (which go on choosing languages either way)."""
        if tracker == (self.speakers is not self.ears):
            return
        shown = self._tracked if tracker else self.ears
        shown.limit, self.speakers = self.speakers.limit, shown
        self.waiting.clear()
        self._prints.clear()
        for row in list(self.lines):                            # the two lists number people differently
            voice, print_ = (0, None) if tracker else self._by_print.get(row["id"], (0, None))
            if str(voice) not in shown.names():
                voice = 0
            if print_ is not None:
                self._prints[row["id"]] = print_
            if row["voice"] != voice:
                row["voice"] = voice
                self.emit("translate_line", {"id": row["id"], "voice": voice})
        self._tell()

    def drop_tracker(self) -> None:
        had, self.tracker = self.tracker, None
        self.waiting.clear()
        if had is not None:
            had.close()

    def voices(self):
        """The voice model, or None: then nobody is told apart and everything else is as before."""
        if self._no_voices or not models.has("voices"):
            return None
        try:
            return self._model("voices")
        except Exception as e:
            print(f"[subtitles] voices not told apart: {type(e).__name__}: {str(e)[:120]}")
            self._no_voices = True
            return None

    # ── the models in use ──
    def _model(self, name: str):
        """light, wide, which or voices: loaded when first needed. Light and wide are never both in memory."""
        low = playing(self.signals)
        have = self._models.get(name)
        if have and have[1] == low:
            return have[0]
        self._models.pop(name, None)
        if name in ("light", "wide"):
            self._models.pop("wide" if name == "light" else "light", None)
        make = {"light": models.Light, "wide": models.Wide, "which": models.Which, "voices": models.Voices}[name]
        got = make(threads=(1 if name != "wide" else 2) if low else (2 if name != "wide" else 3))
        self._models[name] = (got, low)
        return got

    def sharper(self, clip: np.ndarray, lang: str, text: str) -> str:
        """The finished line, heard once more by the graphics card when you allow that and it has room; else `text`."""
        if not self.set["sharp"] or playing(self.signals):
            self._models.pop("sharp", None)                  # its memory goes back at once
            return text
        if time.time() < self._no_card:
            return text
        try:
            if "sharp" not in self._models:
                self._models["sharp"] = (models.Sharp(), False)
            better = self._models["sharp"][0].hear(clip, lang)
        except Exception as e:                               # no room, no driver: the processor's words are there already
            print(f"[subtitles] graphics card not used: {type(e).__name__}: {str(e)[:120]}")
            self._models.pop("sharp", None)
            self._no_card = time.time() + 300
            return text
        return text if not better or is_ghost(better, lang) or wrong_script(better, lang) else better

    def _rest(self) -> None:
        self._models.clear()
        import gc
        gc.collect()

    # ── work ──
    def _run(self, stop) -> None:
        heard: "queue.Queue" = queue.Queue(maxsize=150)              # 30 s of sound
        said: "queue.Queue" = queue.Queue()
        try:
            from modules import speech_workers
            speech_workers.light_whisper()
            from faster_whisper.vad import get_vad_model
            if not models.has("light"):
                raise models.NotSetUp("They need a one-time download: open the subtitle settings, beside the subtitles button.")
            vad = get_vad_model()
            if self.set["spoken"] != "auto":
                self.lang = Language(self.set["spoken"])
            if not (self.set["mode"] == "auto" and self.lang.now in self.set["understand"]):
                self._model("wide" if self.lang.now in models.WIDE and self.lang.now not in models.LIGHT else "light")
            if stop.is_set():
                return
            for fn, args in ((self._listen, (stop, heard)), (self._translate, (stop, said))):
                t = threading.Thread(target=fn, args=args, name="live-subtitles", daemon=True)
                self._threads.append(t)
                t.start()
            self._heard_at = time.time()
            self.speakers, self._no_voices = Speakers(), False
            self.ears, self._tracked, self.no_tracker = self.speakers, Speakers(), 0.0
            self._set("on")
            hearing = Hearing(self, Segmenter(vad), said)
            while not stop.is_set():
                try:
                    at, chunk = heard.get(timeout=0.5)
                except queue.Empty:
                    hearing.quiet()
                    if time.time() - self._heard_at > IDLE_STOP_S:
                        self.stop()
                    continue
                if heard.qsize() > 100:                      # far behind (the PC is busy): newer speech matters more
                    self._mark(pace="behind")
                    while heard.qsize() > 10:
                        at, chunk = heard.get_nowait()
                    hearing.seg.clear()
                hearing.feed(at, chunk)
        except Exception as e:
            stop.set()
            self._set("error", str(e)[:240] if isinstance(e, models.NotSetUp) else f"{type(e).__name__}: {e}"[:240])
        finally:
            models.rest_words()
            self.drop_tracker()
            had, self.speakers = self.speakers.all, Speakers()      # the voice prints and names go with the session
            self.ears, self._tracked = self.speakers, Speakers()
            self._prints.clear()
            self._by_print.clear()
            if had:
                self._tell()
            self._keep = threading.Timer(KEPT_S, self._rest)
            self._keep.daemon = True
            self._keep.start()

    def _listen(self, stop, heard) -> None:
        from modules import app_audio
        cap, quiet = None, 0.0
        try:
            while not stop.is_set():
                if cap is None:
                    try:
                        cap = app_audio.open_source(self.set["source"], self.set["own_voice"])
                    except app_audio.NoLoopback:                 # that program isn't playing anything yet
                        self._mark(note="program")
                        stop.wait(3)
                        continue
                    if self.note == "program":
                        self._mark(note="")
                chunk = cap.read(0.2)
                if not len(chunk):
                    quiet += 0.2
                    # A browser that Lumi's own process started counts as hers for Windows, and stays silent here.
                    if quiet > 6 and not self.set["source"] and cap.own_voice_left_out and not self._hers() and app_audio.speaker_level() > 0.01:
                        cap.close()
                        cap, quiet = app_audio.SpeakerLoopback(), 0.0
                    elif quiet > 30 and self.set["source"]:       # it may have been closed and opened again
                        cap.close()
                        cap, quiet = None, 0.0
                    continue
                quiet = 0.0
                if not cap.own_voice_left_out and not self.set["own_voice"] and self._hers():
                    chunk = np.zeros(len(chunk), dtype=np.float32)      # her own voice, not the video
                try:
                    heard.put_nowait((time.time(), chunk))
                except queue.Full:
                    pass
        except Exception as e:
            if not stop.is_set():
                stop.set()
                self._set("error", f"Couldn't listen to this PC's sound: {e}"[:240])
        finally:
            if cap is not None:
                cap.close()

    def _hers(self) -> bool:
        return bool(getattr(self.signals, "AI_speaking", False))

    # ── lines ──
    def new_row(self, lang: str, text: str, voice: int = 0) -> dict:
        self._n += 1
        row = {"id": self._n, "voice": voice, "lang": lang, "text": text, "out": "", "to": "", "done": False, "ms": None, "unsure": False}
        self.lines.append(row)
        self.emit("translate_line", dict(row))
        return row

    def drop_row(self, row: dict) -> None:
        if row in self.lines:
            self.lines.remove(row)
        self.emit("translate_line", {"id": row["id"], "gone": True})

    def wants(self, lang: str) -> bool:
        s = self.set
        return s["mode"] != "original" and lang != s["to"] and lang not in s["understand"]

    def finish(self, row: dict, ended: float) -> None:
        row.update(done=True, ms=int((time.time() - ended) * 1000))
        self.emit("translate_line", dict(row))
        if self.set["keep"]:
            self._write(row)
        for fn in list(self.listeners):
            try:
                fn(dict(row))
            except Exception as e:
                print(f"[subtitles] {type(e).__name__}: {e}")

    def _write(self, row: dict) -> None:
        os.makedirs(KEEP_DIR, exist_ok=True)
        with open(os.path.join(KEEP_DIR, time.strftime("%Y-%m-%d") + ".txt"), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} [{row['lang']}] {row['text']}" + (f"\n         [{row['to']}] {row['out']}" if row["out"] else "") + "\n")

    def _translate(self, stop, said) -> None:
        context: List[tuple] = []
        last = ("", 0.0)
        while not stop.is_set():
            try:
                row, ended = said.get(timeout=0.5)
            except queue.Empty:
                continue
            while said.qsize() >= MAX_WAITING:              # too far behind: this one stays in its own language
                self._mark(pace="behind")
                self.finish(row, ended)
                row, ended = said.get_nowait()
            if last[0] != row["lang"] or time.time() - last[1] > CONTEXT_GAP_S:
                context.clear()
            try:
                self._line(row, ended, context, stop)
            except Exception as e:                          # Ollama away: the words as they were said are still worth reading
                self._mark(note="words")
                print(f"[subtitles] couldn't translate: {type(e).__name__}: {str(e)[:120]}")
                self.finish(row, ended)
            else:
                if self.note == "words":
                    self._mark(note="")
            last = (row["lang"], time.time())

    def _line(self, row: dict, ended: float, context: list, stop=None) -> None:
        text, to = row["text"], self.set["to"]
        row["to"] = to
        key = (text, row["lang"], to)
        if key in self._cache:
            self._cache.move_to_end(key)
            row["out"] = self._cache[key]
            return self.finish(row, ended)
        shown = [0.0]

        def grow(t):
            if time.time() - shown[0] > 0.12 and not wrong_script(t, to) and not too_long(t, text):
                if not shown[0]:
                    self.took.append(("translated", int((time.time() - ended) * 1000)))
                shown[0] = time.time()
                self.emit("translate_line", {**row, "out": t})
        threads, card = 2 if self.pace == "light" else 4, self.set["card"] and self.pace != "light"
        bad = lambda t: not t or wrong_script(t, to) or too_long(t, text)
        out = models.translate(text, to, context, grow, threads, stop, card)
        if stop is not None and stop.is_set():
            return
        if bad(out) and context:
            context.clear()                                 # earlier lines can pull it off course
            out = models.translate(text, to, [], grow, threads, stop, card)
        if bad(out):
            row.update(out="", unsure=True)
        else:
            row["out"] = out
            if len(context) >= CONTEXT_LINES:
                del context[:CONTEXT_LINES // 2]
            context.append((text, out))
            self._cache[key] = out
            while len(self._cache) > 256:
                self._cache.popitem(last=False)
        self.finish(row, ended)


class Hearing:
    """Sound in, lines out. One phrase at a time; its line is written while it is being said."""

    def __init__(self, tr: Translator, seg: Segmenter, said: "queue.Queue"):
        self.tr, self.seg, self.said = tr, seg, said
        self.checks = Checks()
        self.looked, self.asking = 0.0, None
        self.speaker: Optional[Speaker] = None          # whose language and checks are in use
        self.said_by = (0, False)                       # the finished phrase: voice number, unsure
        self.samples, self.base, self.span = 0, 0, (0, 0)    # sound so far, where the tracker began, where the phrase was
        self.looked_at_card = 0.0
        self.next()

    def next(self) -> None:
        self.row, self.fed, self.at, self.cost, self.streaming = None, 0, 0, 0.0, False
        self.guess, self.compared = 0, 0                # the growing phrase: voice number, how much of it was compared

    # ── who ──
    def _switch(self, who: Speaker) -> None:
        """Their language and their checks, at once. (With a fixed spoken language there is nothing to switch.)"""
        tr = self.tr
        if tr.set["spoken"] != "auto":
            return
        if who.lang is None:                            # just met: the first voice owns what was found so far
            first = len(tr.ears.all) == 1
            who.lang, who.own = (tr.lang, True) if first else (Language(tr.lang.now), False)
            who.checks = self.checks if first else Checks()
        if self.speaker is who and tr.lang is who.lang:
            return
        if self.speaker:
            self.speaker.checks = self.checks
        old = tr.lang.now
        self.speaker, tr.lang, self.checks, self.asking = who, who.lang, who.checks, None
        if old != who.lang.now:
            self.streaming, self.fed = False, 0         # the streaming model was told the other language
            tr._tell()

    def _who(self, clip: np.ndarray) -> None:
        self.said_by = (0, False)
        self.tr.ears.last = None                       # a phrase too short to print can't teach anyone
        m = self.tr.voices()
        v = m.of(clip) if m else None
        if v is None:
            return
        tr, seconds, had = self.tr, len(clip) / RATE, len(self.tr.ears.all)
        who, unsure = tr.ears.hear(v, seconds)
        if who is None:
            return
        self.said_by = (who.n, unsure)
        if len(tr.ears.all) != had:
            tr._tell()
        if unsure:
            return
        self._switch(who)
        if tr.set["spoken"] == "auto" and not who.own and tr.lang.now and seconds >= Language.FIRST_S:
            lang, sure = tr._model("which").tell(clip[:8 * RATE])
            if sure >= Language.SURE:
                who.own = True
                if lang != who.lang.now:
                    who.lang.now = lang
                    self.streaming, self.fed = False, 0
                    tr._tell()

    def _turn(self, m, audio: np.ndarray) -> int:
        """Where in the open phrase another voice took over, in samples; 0 when it didn't."""
        wide, side, step = int(TURN_S * RATE), int(TURN_SIDE_S * RATE), int(0.2 * RATE)
        if len(audio) < 2 * wide:
            return 0

        def alike(a, b) -> float:
            x, y = m.of(a), m.of(b)
            return 1.0 if x is None or y is None else float(np.dot(x, y))
        if alike(audio[-wide - int(LOOK_BACK_S * RATE):-wide], audio[-wide:]) >= TURN:
            return 0
        at = range(max(side, len(audio) - 2 * wide), len(audio) - side + 1, step)
        return min(at, key=lambda t: alike(audio[max(0, t - wide):t], audio[t:t + wide])) // WIN * WIN

    def _voice(self, at: float, audio: np.ndarray) -> bool:
        """While a phrase grows: cut it where the voice changes (True), or switch to a voice already known."""
        tr = self.tr
        if len(audio) - self.compared < TURN_STEP_S * RATE * (1 if tr.pace == "full" else 2) or len(audio) < TURN_S * RATE:
            return False
        m = tr.voices()
        if not m:
            return False
        self.compared = len(audio)
        turn = self._turn(m, audio)
        if turn:
            clip, sure = self.seg.cut(turn)
            if self.fed > len(clip):                    # the streaming model already heard some of the next voice
                self.streaming, self.fed = False, 0
            self._phrase(at, clip, sure)
            return True
        v = m.of(audio[-int(LOOK_BACK_S * RATE):]) if len(tr.ears.all) > 1 else None
        who = tr.ears.match(v) if v is not None else None
        if who:
            self.guess = who.n if tr.speakers is tr.ears else 0
            self._switch(who)
        return False

    # ── which language ──
    def _check(self) -> None:
        tr = self.tr
        if tr.set["spoken"] != "auto" or not self.checks.due(2.0 if tr.pace == "light" else 1.0):
            return
        audio = self.checks.take()
        if not tr.lang.now:                                  # nothing can be written before this answer
            return self._told(audio, *tr._model("which").tell(audio))
        if self.asking is None:                              # it takes up to a second: the words don't wait for it
            answer: List[tuple] = []

            def ask():
                try:
                    answer.append((audio, *tr._model("which").tell(audio)))
                except Exception as e:
                    print(f"[subtitles] language check: {type(e).__name__}: {str(e)[:120]}")
            t = threading.Thread(target=ask, name="live-subtitles-language", daemon=True)
            self.asking = (t, answer, tr.lang.now)
            t.start()

    def _answered(self) -> None:
        if self.asking and not self.asking[0].is_alive():
            (_, answer, then), self.asking = self.asking, None
            if answer and then == self.tr.lang.now:          # else the language changed meanwhile: an old answer
                self._told(*answer[0])

    def _told(self, audio: np.ndarray, lang: str, sure: float) -> None:
        tr = self.tr
        old, now = tr.lang.now, tr.lang.heard(lang, sure, min(4.0, len(audio) / RATE))
        self.checks.result(bool(now) and lang == now and sure >= Language.SURE)
        if self.checks.need >= 16 and now in models.LIGHT:   # settled: 200 MB the next check can load again
            tr._models.pop("which", None)
        if now != old:
            tr._cache.clear()
            tr._tell()

    def _look(self, clip: np.ndarray) -> bool:
        """This phrase didn't sound like the language so far: ask about it alone, now. True when the language changed."""
        tr, seconds = self.tr, len(clip) / RATE
        if tr.set["spoken"] != "auto" or seconds < CLUE_S or time.time() - self.looked < LOOK_GAP_S:
            return False
        old = tr.lang.now
        now = tr.lang.phrase(*tr._model("which").tell(clip[:8 * RATE]), seconds)
        self.looked = time.time()                            # a talk that mixes languages doesn't ask at every phrase
        if now == old:
            return False
        self.checks = Checks()
        self.checks.need = Checks.SOON * 2
        tr._cache.clear()
        tr._tell()
        return True

    def _engine(self) -> str:
        """light, wide, or "" for nothing to write right now."""
        tr, lang = self.tr, self.tr.lang.now
        if not lang:
            tr._mark(note="")
            return ""
        if lang not in models.LANGUAGES:
            tr._mark(note="other")
            return ""
        if tr.set["mode"] == "auto" and lang in tr.set["understand"]:
            tr._mark(note="waiting")
            return ""
        if tr.note in ("other", "waiting"):
            tr._mark(note="")
        return "light" if lang in models.LIGHT else "wide"

    # ── the tracker ──
    def _track(self, chunk: np.ndarray) -> None:
        """Start it, feed it, or let it go. In a game, without room on the card or once it has failed, the labels are the
        voice prints' again."""
        tr, now = self.tr, time.time()
        self.samples += len(chunk)
        want = tr.set["tracker"] and not playing(tr.signals) and now >= tr.no_tracker and models.has_tracker()
        if want and tr.tracker is not None:
            if tr.tracker.failed:
                print(f"[subtitles] speaker tracker off: {tr.tracker.failed}")
                tr.no_tracker, want = float("inf"), False
            elif now - self.looked_at_card >= 5:
                from modules import resource_governor
                self.looked_at_card, free = now, resource_governor.vram_free_gb()
                if free is not None and free < models.TRACKER_KEEP_GB:
                    tr.no_tracker, want = now + 300, False
        if not want:
            tr.drop_tracker()
            tr.follow(False)
            return
        if tr.tracker is None:
            if now - tr._heard_at > REST_S and self.seg.open() is None:     # nobody is talking: it waits, like the other models
                return
            try:
                from modules import resource_governor
                free = resource_governor.vram_free_gb()
                if free is not None and free < models.TRACKER_GB:
                    raise MemoryError(f"{free:.1f} GB free on the graphics card")
                tr.tracker = models.Tracker()
            except Exception as e:
                print(f"[subtitles] speaker tracker not used: {type(e).__name__}: {str(e)[:120]}")
                tr.no_tracker = now + 300
                tr.follow(False)
                return
            self.base, self.looked_at_card = self.samples - len(chunk) - len(self.seg.buf), now
            tr.tracker.feed(self.seg.buf)
            for who in tr._tracked.all:                              # a new run numbers its voices anew
                who.slots.clear()
            tr.follow(True)
        tr.tracker.feed(chunk)

    def _label(self) -> None:
        """Name the lines the tracker has got to."""
        tr = self.tr
        if tr.tracker is None:
            return
        for line, (start, end, since, print_) in list(tr.waiting.items()):
            late = time.time() - since
            slot = tr.tracker.who(start, end, late > LABEL_WAIT_S)
            if slot is None and late <= LABEL_GIVE_UP_S:
                continue
            tr.waiting.pop(line, None)
            row = next((r for r in list(tr.lines) if r["id"] == line), None)
            if row is None or slot is None or slot < 0:
                continue
            had = len(tr.speakers.all)
            who = tr.speakers.tracked(slot, print_)
            if who is None:
                continue
            tr._prints[line] = print_ or (np.zeros_like(who.total), False)
            row["voice"] = who.n
            tr.emit("translate_line", {"id": line, "voice": who.n})       # only the name: a translation may be arriving
            if len(tr.speakers.all) != had:
                tr._tell()

    # ── sound ──
    def quiet(self) -> None:
        self._label()
        if time.time() - self.tr._heard_at > REST_S:
            if self.tr.tracker is not None and self.seg.open() is None:     # not while somebody has just begun again
                self.tr.drop_tracker()
            if self.tr._models:
                self.tr._rest()

    def feed(self, at: float, chunk: np.ndarray) -> None:
        tr = self.tr
        if tr.pace != "behind" or not self.said.qsize():
            tr._mark(pace="light" if playing(tr.signals) else "full")
        self._answered()
        self._track(chunk)
        done = self.seg.feed(chunk)
        for clip, sure in done:
            self._phrase(at, clip, sure)
        if not done:
            self._grow(at)
            self.quiet()
        else:
            self._label()

    def _phrase(self, at: float, clip: np.ndarray, sure: float) -> None:
        tr = self.tr
        tr._heard_at = time.time()
        end = self.samples - len(self.seg.buf) - self.base          # the segmenter still holds what came after it
        self.span = (max(0, end - len(clip)), max(0, end))
        self._who(clip)
        if not self.said_by[1]:                          # two voices at once prove nothing about a language
            self.checks.add(clip)
        if not tr.lang.now:                              # nothing can be written before the first answer
            self._check()
        self._finish(at, clip, sure)
        self._check()

    def _grow(self, at: float) -> None:
        audio, tr = self.seg.open(), self.tr
        if audio is None or self._voice(at, audio):
            return
        if not tr.lang.now and len(audio) >= Checks.FIRST * RATE and self.checks.need <= Checks.FIRST:   # the very first words
            self.checks.add(audio)
            self._check()
        kind = self._engine()
        if not kind:
            return
        if kind == "wide":
            new = audio[self.fed:]
            if len(new) < 0.3 * RATE:
                return
            m = tr._model("wide")
            if not self.streaming:
                m.begin(tr.lang.now)
                self.streaming = True
            text, self.fed = m.feed(new), len(audio)
            lang = tr.lang.now
        else:
            if tr.pace != "full" or len(audio) - self.at < max(GROW_S, 4 * self.cost) * RATE:
                return
            t = time.perf_counter()
            text, lang, _ = tr._model("light").hear(audio)
            self.cost, self.at = time.perf_counter() - t, len(audio)
            lang = lang if lang in models.LIGHT else tr.lang.now
        if is_ghost(text, lang) or (self.row and self.row["text"] == text):
            return
        if self.row is None:
            self.row = tr.new_row(lang, text, self.guess)
            tr.took.append(("first", int((time.time() - at + len(audio) / RATE - LEAD_S) * 1000)))
        else:
            self.row.update(text=text, lang=lang)
            tr.emit("translate_line", dict(self.row))

    def _finish(self, at: float, clip: np.ndarray, sure: float) -> None:
        tr, row, kind = self.tr, self.row, self._engine()
        event = "speech"
        if not kind:
            text = ""
            if tr.note == "waiting" and tr.lang.now in models.LIGHT and len(clip) >= CLUE_S * RATE:       # you know this language; is it still that one?
                heard, lang, _ = tr._model("light").hear(clip[:4 * RATE])
                if odd(heard, lang, tr.lang.now) and self._look(clip):
                    self.next()
                    self._finish(at, clip, sure)
                    return
        elif kind == "wide":
            m, lang = tr._model("wide"), tr.lang.now
            if not self.streaming:
                m.begin(lang)
            if self.fed < len(clip):
                m.feed(clip[self.fed:])
            text = m.end()
            # this model writes whatever it hears in the language it was told, so its words give little away: ask every few seconds
            if (time.time() - self.looked >= WIDE_LOOK_S or not text or odd(text, lang, lang)) and self._look(clip):
                if row:
                    tr.drop_row(row)
                self.next()
                self._finish(at, clip, sure)
                return
        else:
            text, lang, event = tr._model("light").hear(clip)
            if odd(text, lang, tr.lang.now):                 # another language, or one the quick model doesn't know
                if self._look(clip) and self._engine() != "light":
                    if row:
                        tr.drop_row(row)
                    self.next()
                    self._finish(at, clip, sure)
                    return
                self.checks.soon()
            lang = lang if lang in models.LIGHT else tr.lang.now
        self.next()
        if not text or is_ghost(text, lang):
            if row:
                tr.drop_row(row)
            return
        if row is None:
            row = tr.new_row(lang, text)
        text = tr.sharper(clip, lang, text)
        voice, doubt = self.said_by
        print_ = tr.ears.last
        tr._by_print[row["id"]] = (voice, print_)
        if tr.speakers is not tr.ears:                  # the tracker names it, a moment from now
            voice, doubt = 0, False
            tr.waiting[row["id"]] = (*self.span, time.time(), print_)
            tr._prints[row["id"]] = print_ or (np.zeros(1, np.float32), False)
        elif print_ is not None:
            tr._prints[row["id"]] = print_
        row.update(voice=voice, text=text, lang=lang, unsure=doubt or sure < 0.7 or event not in ("speech", ""))
        for kept_for in (tr._prints, tr._by_print):
            for old in [k for k in kept_for if k <= row["id"] - (tr.lines.maxlen or 40)]:
                del kept_for[old]
        ended = at - PAUSE_S
        if tr.wants(lang):
            tr.emit("translate_line", dict(row))
            self.said.put((row, ended))
        else:
            tr.finish(row, ended)


_translator: Optional[Translator] = None


def register(router, server) -> None:
    """GET/POST /api/translate (this PC only: not in the remote allowlist)."""
    global _translator
    if not enabled():
        return
    import asyncio
    from aiohttp import web
    from modules.socketIO import _json_error
    tr = _translator = Translator(server.signals, lambda e, p: server._emit_room_threadsafe("host", e, p))

    def whole(more=False):
        out = tr.snapshot()
        if more:
            from modules import app_audio
            out.update(setup=models.status(), programs=app_audio.programs())
        return out

    async def get_state(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return web.json_response(await asyncio.to_thread(whole, request.query.get("setup") == "1"))

    async def post_state(request):
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return _json_error(403, why)
        action = body.get("action")
        told = lambda: tr.emit("translate_setup", dict(models._job))
        do = {"start": tr.start, "stop": tr.stop, "settings": lambda: tr.change(body.get("settings") if isinstance(body.get("settings"), dict) else {}),
              "setup": lambda: models.set_up(told), "forget": forget_kept,
              "rename": lambda: tr.rename(body.get("voice"), body.get("name")),
              "fix_line": lambda: tr.fix_line(body.get("line"), body.get("voice")),
              "merge": lambda: tr.merge_voices(body.get("voice"), body.get("into")),
              "remove_voice": lambda: tr.remove_voice(body.get("voice")),
              "people": lambda: tr.set_people(body.get("people")),
              "clear_voices": tr.clear_voices}.get(action)
        if do is None:
            return _json_error(400, "Unknown action.")
        try:
            await asyncio.to_thread(do)
        except ValueError as e:
            return _json_error(400, str(e))
        return web.json_response(await asyncio.to_thread(whole, action in ("setup", "settings")))

    router.add_get("/api/translate", get_state)
    router.add_post("/api/translate", post_state)
