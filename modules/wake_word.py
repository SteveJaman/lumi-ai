"""Wake word and voice gating (v1.3 M2).

With LUMI_WAKE_WORD=1 the mic only delivers speech while Lumi is *armed*: you say "Hey Lumi"
(or "Hey Lux"), she arms for LUMI_WAKE_ARM_S seconds (kept alive while you keep talking and
while she answers), and speech while she is not armed is dropped before it reaches the
prompter. Off (the default), nothing here is called and the mic behaves exactly as before.

Engines (CPU only; never an Ollama model):
  * transcript   no new dependency. Matches the wake phrase, fuzzily, at the start of the text
                 the existing STT (RealtimeSTT / Whisper tiny) already produces.
  * openwakeword optional extra `wake`. A small ONNX model scores 80 ms audio frames. No pretrained
                 "hey lumi" exists: use LUMI_WAKE_WORD_MODEL (.onnx / .tflite) or a built-in model.
  * auto         openwakeword when it loads, else transcript (the reason is shown as the status error).

The gate never stops her or starts a barge-in: a detection only arms. A detection while she is
playing is ignored unless the mic is clearly louder than her echo (duplex.EchoGuard), and a
transcript that only repeats her own recent words never arms.

No speaker check: LUMI_WAKE_VOICEPRINT is reserved and not implemented in 1.3.
"""
import difflib
import os
import re
import threading
import time
from collections import deque
from typing import Callable, Deque, Dict, List, Optional, Tuple

STATES = ("off", "waiting", "listening", "unavailable")
FRAME_SAMPLES = 1280            # openWakeWord scores 80 ms of 16 kHz audio at a time
SAMPLE_RATE = 16000
RECENT_SPOKEN_S = 30.0

DEFAULT_PHRASES = "hey lumi,hey lux"
_GREETINGS = {"hey", "hay", "hi", "hello", "hullo", "yo", "ok", "okay", "ay", "a", "hei", "eh", "oh"}
_FILLER = {"um", "uh", "so", "well", "and", "then", "like", "oh", "ok", "okay", "alright"}


# ── config (all read at call time) ────────────────────────────
def enabled() -> bool:
    return os.environ.get("LUMI_WAKE_WORD", "0").strip().lower() in ("1", "true", "on", "yes")


def phrases() -> List[str]:
    raw = os.environ.get("LUMI_WAKE_WORD_PHRASE", "").strip() or DEFAULT_PHRASES
    out = [" ".join(p.lower().split()) for p in raw.split(",")]
    return [p for p in out if p]


def sensitivity() -> float:
    try:
        return min(1.0, max(0.0, float(os.environ.get("LUMI_WAKE_WORD_SENSITIVITY", "0.5"))))
    except ValueError:
        return 0.5


def arm_seconds() -> float:
    try:
        return max(1.0, float(os.environ.get("LUMI_WAKE_ARM_S", "8")))
    except ValueError:
        return 8.0


def engine_preference() -> str:
    v = os.environ.get("LUMI_WAKE_WORD_ENGINE", "auto").strip().lower()
    return v if v in ("auto", "openwakeword", "transcript") else "auto"


def model_path() -> str:
    return os.environ.get("LUMI_WAKE_WORD_MODEL", "").strip()


# ── fuzzy phrase matching (the transcript engine) ─────────────
def _words(text: str) -> List[Tuple[str, int, int]]:
    """(lowercase word, start, end) for every word of the original text."""
    return [(m.group(0).lower().replace("'", ""), m.start(), m.end())
            for m in re.finditer(r"[A-Za-z0-9']+", text or "")]


def sound_key(word: str) -> str:
    """Rough spelling-to-sound key: loomy / lumi / lumie / Luumi all become "lumi"; lux / lucks / lucs "luks"."""
    w = re.sub(r"[^a-z]", "", word.lower())
    w = w.replace("ck", "k").replace("x", "ks").replace("cs", "ks")
    w = re.sub(r"(oo|ou|uu|ue)", "u", w)
    w = re.sub(r"(ie|ee|ey|y)$", "i", w)
    if w.startswith("lum") and w[-1] in "ae":
        w = w[:-1] + "i"
    return re.sub(r"(.)\1+", r"\1", w)


def _name_ok(heard: str, name: str, sens: float) -> bool:
    if heard == name:
        return True
    cutoff = 0.92 - 0.30 * sens                 # sensitivity 0.5 -> 0.77, 1.0 -> 0.62, 0 -> 0.92
    a, b = sound_key(heard), sound_key(name)
    if sens < 0.9 and len(b) > 2 and a[-1:] != b[-1:]:   # the ending carries the name: "look" is not "lux"
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= cutoff


def persona_of(phrase: str) -> str:
    return "lux" if "lux" in re.findall(r"[a-z]+", (phrase or "").lower()) else "lumi"


class Match:
    """A wake phrase found at the start of a transcript."""
    __slots__ = ("persona", "phrase", "rest")

    def __init__(self, persona: str, phrase: str, rest: str):
        self.persona, self.phrase, self.rest = persona, phrase, rest

    def __repr__(self):
        return f"Match({self.persona!r}, {self.phrase!r}, rest={self.rest!r})"


def match_phrase(text: str, phrase_list: Optional[List[str]] = None, sens: Optional[float] = None) -> Optional[Match]:
    """Does this transcript start with a wake phrase ("hey lumi", "hi loomy", "okay, lux")?

    Up to two filler words may come first ("um, hey lumi"). Returns the persona and what
    follows the phrase (original spelling), or None. The phrase has to open the utterance, so
    talking *about* Lumi in the middle of a sentence never arms her."""
    phrase_list = phrases() if phrase_list is None else phrase_list
    sens = sensitivity() if sens is None else sens
    words = _words(text)
    if not words:
        return None
    for start in range(0, min(3, len(words))):
        if start and any(w not in _FILLER for w, _, _ in words[:start]):
            break
        for ph in phrase_list:
            parts = ph.split()
            span = len(parts)
            if len(words) - start < span:
                continue
            heard = words[start:start + span]
            ok = True
            for i, (hw, _, _) in enumerate(heard):
                want = parts[i]
                if i < span - 1 and want in _GREETINGS:
                    ok = hw in _GREETINGS
                elif i < span - 1:
                    ok = _name_ok(hw, want, sens)
                else:
                    ok = _name_ok(hw, want, sens)
                if not ok:
                    break
            if ok:
                rest = (text or "")[heard[-1][2]:].lstrip(" ,.:;!?-\u2014\u2013\u2026")
                return Match(persona_of(ph), ph, rest.strip())
    return None


def heard_her_own(text: str, recent, now: Optional[float] = None) -> bool:
    """Is this transcript just a piece of what she said lately (so not you)? Works for short
    texts too ("hey lumi"), which duplex.is_echo ignores under three words."""
    now = time.time() if now is None else now
    said = " ".join(" ".join(w for w, _, _ in _words(re.sub(r"\[[^\]]*\]", " ", t)))
                    for ts, t in recent if now - ts <= RECENT_SPOKEN_S)
    heard = " ".join(w for w, _, _ in _words(text))
    return bool(heard and said and heard in said)


# ── engines ───────────────────────────────────────────────────
class Engine:
    """One way to hear the wake word. `audio` engines score mic chunks; others read transcripts."""
    name = "engine"
    audio = False
    error = ""

    def available(self) -> bool:
        return True

    def feed(self, pcm: bytes) -> Optional[Tuple[str, float]]:
        """Audio engines: (persona, score) when the word was just heard, else None."""
        return None


class TranscriptEngine(Engine):
    name = "transcript"
    audio = False


class OpenWakeWordEngine(Engine):
    """openWakeWord (Apache-2.0 code; its pretrained models are CC BY-NC-SA 4.0), CPU / ONNX."""
    name = "openwakeword"
    audio = True

    def __init__(self, model: str = "", loader: Optional[Callable] = None):
        self.model_ref = model or model_path()
        self.error = ""
        self._model = None
        self._names: List[str] = []
        self._buf = bytearray()
        self._scores: Deque[float] = deque(maxlen=8)
        self._cooldown_until = 0.0
        self._loader = loader
        try:
            self._load()
        except Exception as e:                     # missing package, models not downloaded, bad file
            self.error = _short_error(e)

    def _load(self):
        if self._loader is not None:
            self._model = self._loader(self.model_ref)
        else:
            from openwakeword.model import Model          # lazy: only with the `wake` extra
            kwargs = {"inference_framework": "onnx"}
            if self.model_ref:
                if not os.path.isfile(self.model_ref):
                    raise FileNotFoundError(f"LUMI_WAKE_WORD_MODEL not found: {os.path.basename(self.model_ref)}")
                kwargs["wakeword_models"] = [self.model_ref]
            self._model = Model(**kwargs)
        self._names = list(getattr(self._model, "models", {}) or [])

    def available(self) -> bool:
        return self._model is not None and not self.error

    def threshold(self) -> float:
        return 0.9 - 0.8 * sensitivity()            # 0.5 -> 0.5, 1.0 -> 0.1, 0.0 -> 0.9

    def feed(self, pcm: bytes, now: Optional[float] = None) -> Optional[Tuple[str, float]]:
        if not self.available():
            return None
        import array
        self._buf.extend(pcm)
        hit = None
        step = FRAME_SAMPLES * 2
        while len(self._buf) >= step:
            frame = array.array("h")
            frame.frombytes(bytes(self._buf[:step]))
            del self._buf[:step]
            try:
                import numpy as np
                arr = np.frombuffer(frame.tobytes(), dtype=np.int16)
            except ImportError:
                arr = frame
            scores = self._model.predict(arr) or {}
            for name, score in scores.items():
                self._scores.append(float(score))
                if float(score) >= self.threshold():
                    t = time.monotonic() if now is None else now
                    if t >= self._cooldown_until:
                        self._cooldown_until = t + 1.0
                        hit = (persona_of(str(name).lower().replace("_", " ")), float(score))
        return hit


def _short_error(e: Exception) -> str:
    msg = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
    if isinstance(e, ImportError):
        return "openwakeword is not installed (pip install \".[wake]\")"
    if "No such file" in msg or "NO_SUCHFILE" in msg or "not found" in msg.lower():
        return msg[:160] if "WAKE_WORD_MODEL" in msg else (
            "openwakeword models are missing (python -c \"import openwakeword; openwakeword.utils.download_models()\")")
    return f"openwakeword failed to load: {msg[:140]}"


def make_engine(preference: Optional[str] = None, loader: Optional[Callable] = None) -> Tuple[Engine, str]:
    """(engine, error). In auto, an openwakeword that won't load falls back to transcript matching
    and the reason is kept as a note; an explicit `openwakeword` that won't load stays unavailable."""
    pref = engine_preference() if preference is None else preference
    if pref == "transcript":
        return TranscriptEngine(), ""
    eng = OpenWakeWordEngine(loader=loader)
    if eng.available():
        return eng, ""
    if pref == "auto":
        # Without a custom model there is nothing to say "hey lumi" with, so auto stays quiet about it.
        note = eng.error if model_path() else ""
        return TranscriptEngine(), note
    return eng, eng.error or "openwakeword is unavailable"


# ── the gate ──────────────────────────────────────────────────
class WakeGate:
    """Arm window and state machine. Thread safe; the mic loop and the web server both read it."""

    def __init__(self, signals=None, clock: Callable[[], float] = time.monotonic,
                 engine_factory: Optional[Callable] = None):
        self.signals = signals
        self._clock = clock
        self._lock = threading.RLock()
        self._factory = engine_factory or make_engine
        self.engine: Optional[Engine] = None
        self.error = ""
        self.persona = ""
        self.armed_until = 0.0
        self._last_pub: Optional[dict] = None
        self._listeners: List[Callable[[dict], None]] = []
        self.ignored_echo = 0

    # -- plumbing
    def add_listener(self, fn: Callable[[dict], None]) -> None:
        self._listeners.append(fn)

    def _ensure_engine(self) -> None:
        if self.engine is None:
            self.engine, self.error = self._factory()
            if self.engine is not None and not self.engine.available() and self.engine.error:
                self.error = self.error or self.engine.error
            self._log(f"engine {self.engine.name}" + (f" ({self.error})" if self.error else ""))

    def reset_engine(self) -> None:
        with self._lock:
            self.engine = None
            self.error = ""

    def _log(self, msg: str, level: str = "info") -> None:
        try:
            from modules.log_hub import emit
            emit(self.signals, "wake", msg, level=level)
        except Exception:
            pass

    # -- state
    def state(self, now: Optional[float] = None) -> str:
        if not enabled():
            return "off"
        with self._lock:
            self._ensure_engine()
            if not self.engine.available():
                return "unavailable"
            now = self._clock() if now is None else now
            self._keep_alive(now)
            return "listening" if now < self.armed_until else "waiting"

    def _busy(self) -> bool:
        s = self.signals
        return bool(getattr(s, "AI_speaking", False) or getattr(s, "AI_thinking", False))

    def _keep_alive(self, now: float) -> None:
        """She is answering: the conversation is still on, so the window doesn't run out under her."""
        if now < self.armed_until and self._busy():
            self.armed_until = max(self.armed_until, now + arm_seconds())

    def snapshot(self, now: Optional[float] = None) -> dict:
        st = self.state(now)
        eng = self.engine.name if (self.engine is not None and st != "off") else ""
        return {"enabled": enabled(), "engine": eng, "state": st,
                "persona": self.persona if st == "listening" else "",
                "error": self.error if st in ("unavailable", "waiting", "listening") else ""}

    def publish(self, now: Optional[float] = None) -> None:
        """Tell listeners (the socket push) when the visible state changed."""
        snap = self.snapshot(now)
        if snap != self._last_pub:
            self._last_pub = snap
            for fn in list(self._listeners):
                try:
                    fn(snap)
                except Exception:
                    pass

    def blocking(self, now: Optional[float] = None) -> bool:
        """True while speech must not reach the prompter (or start drafts, backchannels, barge-in)."""
        return self.state(now) != "listening" if enabled() else False

    # -- arming
    def arm(self, persona: str, now: Optional[float] = None, why: str = "") -> None:
        now = self._clock() if now is None else now
        with self._lock:
            self.persona = persona or "lumi"
            self.armed_until = now + arm_seconds()
        self._log(f"armed for {self.persona} ({why or 'wake word'})")
        self.publish(now)

    def disarm(self) -> None:
        with self._lock:
            self.armed_until = 0.0
        self.publish()

    def note_speech(self, now: Optional[float] = None) -> None:
        """You are talking (VAD) while armed: the window starts counting from the end of it."""
        now = self._clock() if now is None else now
        with self._lock:
            if now < self.armed_until:
                self.armed_until = max(self.armed_until, now + arm_seconds())

    # -- audio path
    def on_audio(self, pcm: bytes, user_voice: bool = True, speaking: bool = False,
                 now: Optional[float] = None) -> bool:
        """Every mic chunk. `user_voice` is the EchoGuard's verdict for this chunk and `speaking`
        whether she is playing. A hit while she plays arms only when the mic is louder than her
        echo; otherwise it is her own voice and is ignored. Returns True when this chunk armed."""
        if not enabled():
            return False
        with self._lock:
            self._ensure_engine()
            eng = self.engine
            if eng is None or not eng.audio or not eng.available():
                return False
            hit = eng.feed(pcm)
        if not hit:
            return False
        if speaking and not user_voice:
            self.ignored_echo += 1
            self._log("wake word ignored: her own playback")
            return False
        self.arm(hit[0], now, why=f"audio {hit[1]:.2f}")
        return True

    # -- transcript path
    def admit(self, text: str, now: Optional[float] = None, speaking: bool = False,
              recent=None) -> Tuple[bool, str, str]:
        """A final transcript. Returns (deliver, text_to_deliver, persona). A leading wake phrase is
        stripped; a phrase alone arms and delivers nothing; speech while not armed is dropped."""
        if not enabled():
            return True, text, ""
        now_m = self._clock() if now is None else now
        with self._lock:
            self._ensure_engine()
            eng = self.engine
        if eng is None or not eng.available():
            return False, "", ""
        m = match_phrase(text)
        if m is not None and heard_her_own(text, recent or []):
            self.ignored_echo += 1
            self._log("wake phrase ignored: it is what she just said")
            return False, "", ""
        armed = self.state(now_m) == "listening"
        if not armed:
            if m is None or eng.audio:      # an audio engine arms from the sound, not from the words
                return False, "", ""
            self.arm(m.persona, now_m, why="transcript")
        elif m is not None:
            self.persona = m.persona
        body = m.rest if m is not None else text
        if not body:
            return False, "", self.persona      # the phrase alone only arms
        self.note_speech(now_m)
        self.publish(now_m)
        return True, body, self.persona


# ── persona routing ───────────────────────────────────────────
def resolve_persona(requested: str) -> str:
    """"Hey Lux" goes to Lux when she is in the chat (Duo or Lux mode), else to Lumi."""
    if requested != "lux":
        return "lumi"
    try:
        from modules import shadow
        return "lux" if shadow.mode() in ("duo", "shadow") else "lumi"
    except Exception:
        return "lumi"


def route_text(persona: str, text: str) -> str:
    """In Duo the existing name routing picks who answers, so the message carries the name."""
    if not text:
        return text
    try:
        from modules import shadow
        in_duo = shadow.mode() == "duo"
    except Exception:
        in_duo = False
    if not in_duo:
        return text
    name = "Lux" if persona == "lux" else "Lumi"
    if re.match(rf"\s*{name}\b", text, re.I):
        return text
    return f"{name}, {text}"


# ── module singleton for status / web ─────────────────────────
def status(signals=None) -> dict:
    gate = getattr(signals, "wake_gate", None)
    if gate is not None:
        return gate.snapshot()
    on = enabled()
    return {"enabled": on, "engine": "", "state": "waiting" if on else "off", "persona": "", "error": ""}


def install_routes(router, server) -> None:
    """One call from socketIO: GET /api/wake and the `wake_state` push to every tab."""
    from aiohttp import web

    async def handle(request):
        if not server._current_user(request):
            return web.json_response({"error": "Not logged in."}, status=401)
        return web.json_response(status(server.signals))

    router.add_get("/api/wake", handle)
    server.signals.wake_listener = lambda snap: server._emit_all_threadsafe("wake_state", snap)
    gate = getattr(server.signals, "wake_gate", None)
    if gate is not None:
        gate.add_listener(server.signals.wake_listener)


def attach(signals) -> WakeGate:
    """MicInput makes its gate through this so the web server can find it."""
    gate = WakeGate(signals)
    signals.wake_gate = gate
    listener = getattr(signals, "wake_listener", None)
    if listener:
        gate.add_listener(listener)
    return gate
