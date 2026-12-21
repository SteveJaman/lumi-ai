"""Centralized voice session: one authoritative runtime state for the voice pipeline.

Fed by non-blocking hooks in mic_input.py (mic level, user speaking, barge-in) and tts.py
(playback level, assistant speaking). Published as `voice_state` snapshots to the hitl websocket
(Island) and socket.io (web). Never touches audio and never raises into the audio threads.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, List, Optional

INTERRUPT_HOLD_S = 1.2
VOICE_IDLE_S = 60.0                 # a conversation counts as live this long after its last speech or thought
LEVEL_DELTA = 0.02
LEVEL_MIN_INTERVAL_S = 0.1          # at most 10 level notifications a second
LEVEL_FULL_SCALE = 8000.0           # 16-bit RMS that maps to 1.0

STATES = ("inactive", "connecting", "listening", "user_speaking", "processing",
          "assistant_speaking", "interrupted", "muted", "disconnected")


def derive_state(inputs: Dict[str, Any]) -> str:
    """Pure reducer. Priority, highest first:
    disconnected > inactive (session off) > muted > interrupted (held INTERRUPT_HOLD_S)
    > assistant_speaking > user_speaking > processing > listening > connecting."""
    g = inputs.get
    if not g("connected", True):
        return "disconnected"
    if not g("session_on", False):
        return "inactive"
    if g("muted"):
        return "muted"
    if g("interrupted_recently"):
        return "interrupted"
    if g("assistant_speaking"):
        return "assistant_speaking"
    if g("user_speaking"):
        return "user_speaking"
    if g("processing"):
        return "processing"
    if g("mic_ready", True):
        return "listening"
    return "connecting"


def _clamp(v) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except Exception:
        return 0.0


class VoiceSession:
    def __init__(self, clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], float] = time.time):
        self._clock, self._wall = clock, wall
        self._lock = threading.RLock()
        self._subs: List[Callable[[Dict[str, Any]], None]] = []
        self._seq = 0
        self.session_on = False
        self.connected = True
        self.muted = False
        self.user_speaking = False
        self.processing = False
        self.assistant_speaking = False
        self._interrupt_at: Optional[float] = None
        self._last_activity: Optional[float] = None   # last speech or thought in the conversation
        self.speaker = ""
        self.mic_level = 0.0
        self.playback_level = 0.0
        self._state = "inactive"
        self._sent_mic = 0.0
        self._sent_play = 0.0
        self._last_level_note = -1e9

    # ---- subscribers ----
    def subscribe(self, fn) -> None:
        with self._lock:
            if fn not in self._subs:
                self._subs.append(fn)

    def unsubscribe(self, fn) -> None:
        with self._lock:
            if fn in self._subs:
                self._subs.remove(fn)

    # ---- state ----
    def _inputs(self) -> Dict[str, Any]:
        held = (self._interrupt_at is not None
                and self._clock() - self._interrupt_at < INTERRUPT_HOLD_S)
        return {"session_on": self.session_on, "connected": self.connected, "muted": self.muted,
                "user_speaking": self.user_speaking, "processing": self.processing,
                "assistant_speaking": self.assistant_speaking, "interrupted_recently": held}

    def state(self) -> str:
        with self._lock:
            return derive_state(self._inputs())

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            st = derive_state(self._inputs())
            return {"v": 1, "seq": self._seq, "now": self._wall(), "state": st,
                    "speaker": self.speaker if self.assistant_speaking else "",
                    "mic_level": round(self.mic_level, 3),
                    "playback_level": round(self.playback_level, 3),
                    "session_on": self.session_on, "muted": self.muted}

    def _publish(self, force: bool = False, level: bool = False) -> None:
        with self._lock:
            st = derive_state(self._inputs())
            spk = self.speaker if self.assistant_speaking else ""
            changed = force or st != self._state or spk != getattr(self, "_sent_spk", "")
            if not changed and level:
                moved = (abs(self.mic_level - self._sent_mic) >= LEVEL_DELTA
                         or abs(self.playback_level - self._sent_play) >= LEVEL_DELTA)
                now = self._clock()
                if not moved or now - self._last_level_note < LEVEL_MIN_INTERVAL_S:
                    return
                self._last_level_note = now
            elif not changed:
                return
            if changed:
                self._last_level_note = self._clock()
            self._state, self._sent_spk = st, spk
            self._sent_mic, self._sent_play = self.mic_level, self.playback_level
            self._seq += 1
            snap = self.snapshot()
            subs = list(self._subs)
        for fn in subs:
            try:
                fn(snap)
            except Exception:
                pass

    # ---- inputs ----
    def set_mic_level(self, rms) -> None:
        self.mic_level = _clamp(float(rms) / LEVEL_FULL_SCALE)
        self._publish(level=True)

    def set_playback_level(self, rms) -> None:
        self.playback_level = _clamp(float(rms) / LEVEL_FULL_SCALE)
        self._publish(level=True)

    def _touch(self) -> None:
        self._last_activity = self._clock()

    def note_user_speaking(self, on: bool) -> None:
        self.user_speaking = bool(on)
        if on:
            self._touch()
        self._publish()

    def note_interrupt(self) -> None:
        self._interrupt_at = self._clock()
        self._touch()
        self._publish(force=True)

    def note_assistant(self, on: bool, persona: Optional[str] = None) -> None:
        self.assistant_speaking = bool(on)
        if on and persona is not None:
            self.speaker = str(persona)
        if on:
            self._touch()
        if not on:
            self.playback_level = 0.0
        self._publish()

    def note_processing(self, on: bool) -> None:
        self.processing = bool(on)
        if on:
            self._touch()
        self._publish()

    def set_session(self, on: bool) -> None:
        self.session_on = bool(on)
        if not on:
            self.user_speaking = self.processing = self.assistant_speaking = False
            self._interrupt_at = None
            self.mic_level = self.playback_level = 0.0
        self._publish(force=True)

    def set_muted(self, on: bool) -> None:
        self.muted = bool(on)
        self._publish()

    def set_connected(self, on: bool) -> None:
        self.connected = bool(on)
        self._publish()

    def tick(self, sig=None) -> None:
        """Call periodically. Lets a held 'interrupted' fall back, and, given the signals object,
        mirrors it. Session on only while a call is active or the conversation was live within
        VOICE_IDLE_S (a speech or thought in note_* or AI_thinking). An open mic alone is not a
        session: the bubble must not show just because the mic runs. Muted from
        mic_muted/call_muted, processing from AI_thinking, assistant_speaking from AI_speaking
        (the TTS hook sets it too, with a persona; this only fills a gap)."""
        if sig is not None:
            g = lambda n: getattr(sig, n, None)
            mic = g("mic_input")
            call = bool(g("call_active"))
            # AI_thinking is not activity here: typed chat sets it too. Only voice speech counts.
            recent = (self._last_activity is not None
                      and self._clock() - self._last_activity < VOICE_IDLE_S)
            on = bool(call or recent)
            if mic is not None:
                self._had_mic = True
            self.connected = bool(mic is not None or not getattr(self, "_had_mic", False))
            self.muted = bool(g("call_muted") or g("mic_muted"))
            self.processing = bool(g("AI_thinking")) and on
            if on != self.session_on:
                self.set_session(on)
                return
        self._publish()


_session: Optional[VoiceSession] = None
_session_lock = threading.Lock()
_attached = False
_sio_server = None


def get_session() -> VoiceSession:
    global _session
    with _session_lock:
        if _session is None:
            _session = VoiceSession()
        return _session


def bind_socketio(server) -> None:
    """Give publishing the SocketIOServer (it has no module-level handle). Until then only the
    hitl websocket gets voice_state."""
    global _sio_server
    _sio_server = server


def attach_transports(session: Optional[VoiceSession] = None) -> bool:
    """Once: push snapshots as `voice_state` to the hitl websocket and socket.io."""
    global _attached
    with _session_lock:
        if _attached:
            return False
        _attached = True
    s = session or get_session()

    def _hitl(snap):
        try:
            from modules import hitl_server
            hitl_server.broadcast_threadsafe({"type": "voice_state", **snap})
        except Exception:
            pass

    def _sio(snap):
        try:
            srv = _sio_server
            if srv is not None:
                srv._broadcast_event("voice_state", snap)
        except Exception:
            pass

    s.subscribe(_hitl)
    s.subscribe(_sio)
    return True
