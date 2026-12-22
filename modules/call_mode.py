"""
Call mode (v1.3 Milestone 3): a call-style voice session with her.

A call is the voice loop you already have, made explicit: the mic stays open
(continuous listening, no hold-to-talk), barge-in works by the usual rules in
modules/duplex.py (a "yeah" doesn't stop her, "wait" does, the 2.5 s
continuation window still applies), and the web app shows a full-screen call
panel with the timer, who is speaking, live captions, mute, hang up and a
push-to-talk fallback. Nothing here changes how audio is captured or played.

Where the audio really flows:
  - The PC's mic (MicInput, RealtimeSTT) and the PC's speakers (TTS). This is
    the call. Opening the panel on the PC itself works end to end.
  - A phone over Tailscale is a remote control plus captions: it starts and
    ends the call, mutes, and sees the transcript. Her voice plays in the
    phone tab when "Voice" is on there (the existing tts_audio socket push).
    The phone's mic goes in as push-to-talk clips (POST /api/voice_message,
    the same path as the chat's mic button). The web app does not stream the
    phone's mic continuously; the call panel says so.

Telephony (Twilio, SIP) is out of scope. CallAdapter is the seam: an adapter
carries audio to some other endpoint. Only LocalAdapter exists, and it does
nothing because audio already flows through MicInput and TTS.

Kill switch: LUMI_CALL_MODE=0 (read at call time). Off in tests.
"""

from __future__ import annotations

import os
import re
import threading
import time
from typing import Callable, Dict, List, Optional, Protocol

from modules.module import Module

STATES = ("idle", "ringing", "active", "ended")
CAPTION_MAX = 400
ROOM = "call"

END_REASONS = {
    "hang_up": "You hung up.",
    "max_length": "The call reached its time limit.",
    "command": "Call ended.",
    "voice": "You hung up.",
    "shutdown": "Lumi is shutting down.",
}


# ── switches (environment, read at call time) ───────────────────

REMOTE_START_REFUSED = ("Starting a call opens the PC's mic, so only the PC can start or answer one. "
                        "Set LUMI_CALL_REMOTE_START=1 to allow it from the phone.")


def remote_start_allowed() -> bool:
    """A phone (remote tier) may start or answer a call only with LUMI_CALL_REMOTE_START=1."""
    return os.environ.get("LUMI_CALL_REMOTE_START", "0").strip().lower() in ("1", "true", "yes", "on")


def enabled() -> bool:
    """LUMI_CALL_MODE=0 turns call mode off: routes answer 404, the button is hidden."""
    return os.environ.get("LUMI_CALL_MODE", "1").strip().lower() not in ("0", "false", "no", "off")


def _float_env(name: str, default: float, lo: float, hi: float) -> float:
    try:
        value = float(os.environ.get(name, default))
    except (TypeError, ValueError):
        value = default
    return min(hi, max(lo, value))


def max_minutes() -> float:
    """LUMI_CALL_MAX_MINUTES: a call hangs up by itself after this long (default 60)."""
    return _float_env("LUMI_CALL_MAX_MINUTES", 60.0, 0.05, 720.0)


def idle_trigger() -> bool:
    """LUMI_CALL_IDLE_TRIGGER=1: after LUMI_CALL_IDLE_MIN idle minutes she rings (default off)."""
    return os.environ.get("LUMI_CALL_IDLE_TRIGGER", "0").strip().lower() in ("1", "true", "yes", "on")


def idle_minutes() -> float:
    return _float_env("LUMI_CALL_IDLE_MIN", 30.0, 1.0, 1440.0)


def ring_seconds() -> float:
    """How long an incoming call rings before it counts as missed (LUMI_CALL_RING_S, default 30)."""
    return _float_env("LUMI_CALL_RING_S", 30.0, 1.0, 600.0)


# ── outbound adapter seam ───────────────────────────────────────
class CallAdapter(Protocol):
    """Carries a call's audio to some endpoint.

    Twilio or SIP can implement this later without changing call-mode code:
    start() dials (a phone number or SIP URI), end() hangs up, send_audio()
    takes her voice (WAV bytes) toward the far end, and on_audio(fn) registers
    a callback for what the far end says (PCM bytes). LocalAdapter is the only
    implementation today; the PC's own mic and speakers are the endpoint.
    """

    def start(self, target: str = "") -> bool: ...

    def end(self) -> None: ...

    def send_audio(self, audio: bytes) -> None: ...

    def on_audio(self, callback: Callable[[bytes], None]) -> None: ...


class LocalAdapter:
    """The PC's mic and speakers. Audio already flows through MicInput and TTS, so there is nothing to carry."""

    name = "local"

    def __init__(self):
        self.target = ""
        self.live = False
        self._callback: Optional[Callable[[bytes], None]] = None

    def start(self, target: str = "") -> bool:
        self.target = target or "local"
        self.live = True
        return True

    def end(self) -> None:
        self.live = False

    def send_audio(self, audio: bytes) -> None:
        return None            # TTS plays on this PC (and in browser tabs) by itself

    def on_audio(self, callback: Callable[[bytes], None]) -> None:
        self._callback = callback


# ── helpers ─────────────────────────────────────────────────────
def _clip(text) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= CAPTION_MAX else text[: CAPTION_MAX - 1].rstrip() + "…"


def persona_info(speaker: str = "", fallback_mode: str = "lumi") -> Dict[str, str]:
    """Who is on the line: id, display name and portrait for a history speaker ("" Lumi, "shadow" Lux)."""
    key = (speaker or "").strip().lower()
    if not key:
        key = "shadow" if fallback_mode == "shadow" else "lumi"
    pid, name = key, key.capitalize()
    try:
        from modules import persona_registry
        pid = persona_registry.persona_of(key) or key
        name = persona_registry.display(key) or name
    except Exception:
        if key in ("shadow", "lux"):
            pid, name = "lux", "Lux"
        elif key == "lumi":
            pid, name = "lumi", "Lumi"
    image = "/web/Lux.png" if pid == "lux" else "/web/Lumi.png" if pid == "lumi" else ""
    return {"id": pid, "name": name, "image": image}


_HANG_UP = re.compile(
    r"^(?:(?:ok(?:ay)?|alright|well|hey|so)[, ]+)?(?:(?:lumi|lux)[, ]+)?(?:please[, ]+)?"
    r"(?:hang up|end (?:the |this |our )?call|hang up the (?:phone|call))"
    r"(?:[, ]+(?:now|please|thanks|bye))*[.!]?$", re.I)


def is_hang_up_phrase(text: str) -> bool:
    """Only a short, bare "hang up" / "end the call": not a sentence that mentions hanging up."""
    return bool(_HANG_UP.match((text or "").strip()))


# ── the session ─────────────────────────────────────────────────
class CallSession:
    """idle -> ringing -> active -> ended. `clock` is monotonic seconds, `wall` is epoch seconds (tests fake both)."""

    def __init__(self, signals=None, adapter: Optional[CallAdapter] = None,
                 clock: Callable[[], float] = time.monotonic, wall: Callable[[], float] = time.time):
        self.signals = signals
        self.adapter: CallAdapter = adapter or LocalAdapter()
        self._clock = clock
        self._wall = wall
        self._lock = threading.RLock()
        self._listeners: List[Callable[[str, dict], None]] = []
        self.reset()

    # -- state --
    def reset(self) -> None:
        self.state = "idle"
        self.muted = False
        self.started_at = 0.0           # clock() when the call went active
        self.started_wall = 0.0
        self.ended_wall = 0.0
        self.duration_s = 0.0
        self.end_reason = ""
        self.source = ""                # "web" | "command" | "idle" | "remote"
        self.by = ""                    # "host" | "remote"
        self.ring_started = 0.0
        self.ring_reason = ""
        self.caption_user = ""
        self.caption_her = ""
        self.error = ""
        self._prev_listening: Optional[bool] = None
        self._prev_muted_flag = False
        self._last_persona = ""
        self._sig = None

    def add_listener(self, fn: Callable[[str, dict], None]) -> None:
        if fn not in self._listeners:
            self._listeners.append(fn)

    def _emit(self, event: str, payload: dict) -> None:
        for fn in list(self._listeners):
            try:
                fn(event, payload)
            except Exception as e:                      # a broken listener never breaks a call
                print(f"\033[90m[Call] listener failed: {type(e).__name__}: {e}\033[0m")

    def _log(self, message: str, level: str = "info") -> None:
        print(f"\033[90m[Call] {message}\033[0m")
        try:
            from modules.log_hub import emit
            emit(self.signals, "call", message, level)
        except Exception:
            pass

    # -- hooks into the existing voice stack --
    def _mic(self):
        return getattr(self.signals, "mic_input", None)

    def _tts(self):
        return getattr(self.signals, "tts_instance", None)

    def _mic_status(self) -> str:
        if getattr(self.signals, "call_muted", False) or self.muted:
            return "muted"
        mic = self._mic()
        if mic is None or not getattr(mic, "enabled", True):
            return "unavailable"
        if not getattr(self.signals, "mic_ready", False):
            return "loading"
        return "on"

    def _open_mic(self) -> None:
        """Continuous listening for the call; remembers how the mic was so hang-up can restore it."""
        sig = self.signals
        mic = self._mic()
        self._prev_listening = bool(getattr(mic, "is_listening", True)) if mic is not None else None
        self._prev_muted_flag = bool(getattr(sig, "mic_muted", False))
        if mic is not None:
            mic.is_listening = True
        if sig is not None:
            sig.mic_muted = False
            sig.call_muted = False
            sig.call_active = True
        self._mic_changed()

    def _restore_mic(self) -> None:
        sig = self.signals
        mic = self._mic()
        if mic is not None and self._prev_listening is not None:
            mic.is_listening = self._prev_listening
        if sig is not None:
            sig.mic_muted = self._prev_muted_flag if self._prev_listening is None else not self._prev_listening
            sig.call_muted = False
            sig.call_active = False
        self._mic_changed()
        if mic is not None:
            turns = getattr(mic, "turns", None)
            try:
                if turns is not None:
                    turns.pending = ""          # a held half-sentence from the call must not post later
            except Exception:
                pass
        self._prev_listening = None

    def _flush_tts(self, why: str) -> bool:
        """Stop her now: playback, queued lines and the reply being written (TTS.interrupt clears both queues)."""
        tts = self._tts()
        if tts is None:
            return False
        try:
            return bool(tts.interrupt(source=why))
        except Exception as e:
            self._log(f"could not flush speech: {type(e).__name__}: {e}", "warning")
            return False

    # -- transitions --
    def start(self, by: str = "host", source: str = "web") -> dict:
        """Begin the call (also what accepting an incoming one does). Starting twice is a no-op."""
        with self._lock:
            if self.state == "active":
                return self.snapshot()
            self.reset_for_new()
            self.by, self.source = by, source
            self.adapter.start("local")
            self.state = "active"
            self.started_at = self._clock()
            self.started_wall = self._wall()
            self._open_mic()
            if self._mic_status() == "unavailable":
                self.error = "Mic unavailable on the PC. Use Push to talk."
            self._log(f"call started ({source}, by {by})")
        self._emit("call_state", self.snapshot())
        return self.snapshot()

    def reset_for_new(self) -> None:
        keep = self._listeners
        self.reset()
        self._listeners = keep

    def ring(self, reason: str = "idle") -> dict:
        """An incoming call. It only rings: the mic stays closed until someone accepts."""
        with self._lock:
            if self.state in ("active", "ringing"):
                return self.snapshot()
            self.reset_for_new()
            self.state = "ringing"
            self.ring_started = self._clock()
            self.ring_reason = reason
            self.source = "idle"
            self._log(f"incoming call ({reason})")
        self._emit("call_state", self.snapshot())
        return self.snapshot()

    def accept(self, by: str = "host") -> dict:
        with self._lock:
            if self.state != "ringing":
                return self.snapshot()
        return self.start(by=by, source="idle")

    def decline(self, missed: bool = False) -> dict:
        with self._lock:
            if self.state != "ringing":
                return self.snapshot()
            self.state = "ended"
            self.end_reason = "missed" if missed else "declined"
            self.ended_wall = self._wall()
            self._log(f"incoming call {self.end_reason}")
        self._emit("call_state", self.snapshot())
        return self.snapshot()

    def end(self, reason: str = "hang_up") -> dict:
        """Hang up: flush speech, restore the mic, tell every client with an explicit call_ended."""
        with self._lock:
            if self.state == "ringing":
                return self.decline()
            if self.state != "active":
                return self.snapshot()
            self.duration_s = max(0.0, self._clock() - self.started_at)
            self.state = "ended"
            self.end_reason = reason
            self.ended_wall = self._wall()
            self._flush_tts("call hang up")
            self._restore_mic()
            try:
                self.adapter.end()
            except Exception:
                pass
            self.muted = False
            self._log(f"call ended ({reason}) after {int(self.duration_s)} s")
        snap = self.snapshot()
        self._emit("call_ended", {"reason": reason, "message": END_REASONS.get(reason, "Call ended."),
                                  "duration_s": snap["duration_s"]})
        self._emit("call_state", snap)
        return snap

    def set_muted(self, muted: bool) -> dict:
        """Mute stops mic input from being heard or delivered; the call stays up."""
        with self._lock:
            if self.state != "active":
                return self.snapshot()
            self.muted = bool(muted)
            if self.signals is not None:
                self.signals.call_muted = self.muted
        self._emit("call_state", self.snapshot())
        self._mic_changed()
        return self.snapshot()

    def _mic_changed(self) -> None:
        from modules import audio_mixer
        audio_mixer.changed(self.signals)       # the mic button in open tabs

    def interrupt(self) -> bool:
        """Push-to-talk pressed while she talks: the same barge-in as speaking over her."""
        if self.state != "active":
            return False
        return self._flush_tts("call push-to-talk")

    def fail(self, message: str) -> None:
        """An inline error for the panel (mic unavailable, permission denied)."""
        with self._lock:
            self.error = _clip(message)
        self._log(message, "warning")
        self._emit("call_state", self.snapshot())

    # -- time --
    def elapsed(self) -> float:
        with self._lock:
            if self.state == "active":
                return max(0.0, self._clock() - self.started_at)
            return self.duration_s

    def tick(self) -> Optional[str]:
        """Called about once a second: auto hang-up at the max length, a ring that went unanswered, and pushes
        a call_state when the captions or who-is-speaking changed. Returns what it did, if anything."""
        with self._lock:
            state = self.state
            elapsed = self.elapsed()
            rang = self._clock() - self.ring_started
        if state == "active" and elapsed >= max_minutes() * 60:
            self._notice(f"Call ended: it reached the {max_minutes():g} minute limit.")
            self.end("max_length")
            return "max_length"
        if state == "ringing" and rang >= ring_seconds():
            self.decline(missed=True)
            return "missed"
        if state == "active":
            sig = self._signature()
            if sig != self._sig:
                self._sig = sig
                self._emit("call_state", self.snapshot())
                return "pushed"
        return None

    def _signature(self):
        s = self.snapshot()
        return (s["state"], s["muted"], s["mic"], s["persona"]["id"], s["speaking"], s["thinking"],
                s["caption_user"], s["caption_her"], s["error"])

    def _notice(self, text: str) -> None:
        """A visible line in the chat (never silent)."""
        sig = self.signals
        hist = getattr(sig, "history", None)
        if hist is None:
            return
        try:
            hist.append({"role": "assistant", "content": text, "source": "command"})
        except Exception:
            pass

    # -- captions (history listener) --
    def on_history(self, kind, start, msgs) -> None:
        if self.state != "active":
            return
        for m in msgs or ():
            if not isinstance(m, dict) or m.get("hidden") or m.get("source") in ("command", "sdk_event"):
                continue
            text = m.get("content")
            if not isinstance(text, str) or not text.strip():
                continue
            if m.get("role") == "user":
                self.caption_user = _clip(text)
            elif m.get("role") == "assistant":
                self.caption_her = _clip(text)

    def _her_line(self):
        """The line she's saying right now (TTS's recent_spoken) while she speaks."""
        tts = self._tts()
        recent = list(getattr(tts, "recent_spoken", []) or [])
        if recent and getattr(self.signals, "AI_speaking", False):
            return _clip(recent[-1][1])
        return ""

    # -- views --
    def snapshot(self) -> dict:
        sig = self.signals
        speaking = bool(getattr(sig, "AI_speaking", False)) and self.state == "active"
        who = getattr(sig, "speaking_as", "") if speaking else ""
        if speaking:
            self._last_persona = who or "lumi"
        mode = "lumi"
        try:
            from modules import shadow
            mode = shadow.mode()
        except Exception:
            pass
        persona = persona_info(who or (self._last_persona if mode == "duo" else ""), mode)
        spoken = self._her_line() if speaking else ""
        return {
            "enabled": enabled(),
            "state": self.state,
            "muted": bool(self.muted),
            "mic": self._mic_status() if self.state == "active" else "off",
            "persona": persona,
            "speaking": speaking,
            "thinking": bool(getattr(sig, "AI_thinking", False)) and self.state == "active",
            "caption_user": self.caption_user,
            "caption_her": spoken or self.caption_her,
            "started_at": self.started_wall if self.state in ("active", "ended") else 0.0,
            "elapsed_s": round(self.elapsed(), 1),
            "duration_s": round(self.duration_s, 1),
            "max_minutes": max_minutes(),
            "end_reason": self.end_reason,
            "ring_reason": self.ring_reason if self.state == "ringing" else "",
            "ring_seconds": ring_seconds(),
            "source": self.source,
            "by": self.by,
            "error": self.error,
            "adapter": getattr(self.adapter, "name", "local"),
            "server_time": self._wall(),
        }


# ── module-level session ────────────────────────────────────────
SESSION = CallSession()


def session() -> CallSession:
    return SESSION


def attach(signals) -> CallSession:
    """Point the session at the running signals and listen to the chat for captions."""
    SESSION.signals = signals
    add = getattr(signals, "add_history_listener", None)
    if add is not None:
        add(SESSION.on_history)
    return SESSION


def in_call(signals=None) -> bool:
    return enabled() and SESSION.state == "active"


def hang_up_phrase(text: str, signals=None) -> bool:
    """MicInput: a spoken "hang up" ends the call. True if this transcript was that (so it isn't a chat turn)."""
    if not enabled() or SESSION.state != "active" or not is_hang_up_phrase(text):
        return False
    SESSION.end("voice")
    return True


# ── !call ───────────────────────────────────────────────────────
HELP = "!call starts a call (or answers one that's ringing) · !call end hangs up · !call mute|unmute · !call status"


def command(arg: str, signals=None) -> str:
    if not enabled():
        return "Call mode is off (LUMI_CALL_MODE=0)."
    word = (arg or "").strip().lower()
    s = SESSION
    if signals is not None and s.signals is None:
        s.signals = signals
    if word in ("end", "stop", "hangup", "hang up", "off"):
        if s.state not in ("active", "ringing"):
            return "No call to end."
        s.end("command")
        return "Call ended."
    if word == "mute" or word == "unmute":
        if s.state != "active":
            return "No call is active."
        s.set_muted(word == "mute")
        return "Muted. She can't hear you." if word == "mute" else "Unmuted."
    if word in ("status", "state"):
        snap = s.snapshot()
        if snap["state"] == "active":
            return f"On a call with {snap['persona']['name']} for {int(snap['elapsed_s'] // 60)} min {int(snap['elapsed_s'] % 60)} s."
        return f"Call state: {snap['state']}."
    if word in ("", "start", "on", "accept", "answer"):
        if s.state == "ringing":
            s.accept("host")
            return "Call connected. Open the web app's call panel for captions."
        if s.state == "active":
            return "You're already on a call."
        s.start("host", "command")
        return "Call started. Open the web app's call panel for captions. Say \"hang up\" or `!call end` to stop."
    return HELP


# ── scheduler: max length, ring timeout, idle trigger ───────────
def _input_idle_s() -> float:
    try:
        from modules import phone_relay
        return float(phone_relay.idle_seconds())
    except Exception:
        return 0.0


class CallScheduler(Module):
    """Once a second: the session's own tick, and (opt-in) the idle call."""

    def __init__(self, signals, enabled=True, idle_fn: Callable[[], float] = _input_idle_s,
                 call: Optional[CallSession] = None, clock: Callable[[], float] = time.monotonic):
        super().__init__(signals, enabled)
        self.idle_fn = idle_fn
        self.call = call or SESSION
        self._clock = clock
        self._rung = False              # one ring per idle stretch

    def _busy(self) -> bool:
        try:
            from modules import gaming_mode
            if gaming_mode.is_enabled():
                return True
        except Exception:
            pass
        sig = self.signals
        return bool(getattr(sig, "AI_thinking", False) or getattr(sig, "AI_speaking", False)
                    or getattr(sig, "do_not_disturb", False))

    def tick(self) -> Optional[str]:
        if not enabled():
            return None
        done = self.call.tick()
        if done:
            return done
        if not idle_trigger() or self.call.state not in ("idle", "ended"):
            return None
        idle = self.idle_fn()
        if idle < idle_minutes() * 60:
            self._rung = False
            return None
        if self._rung or self._busy():
            return None
        self._rung = True               # she asks once; you must accept: the mic never opens by itself
        self.call.ring("idle")
        return "ringing"

    def init_event_loop(self):
        if not self.enabled:
            return
        attach(self.signals)
        while not getattr(self.signals, "terminate", False):
            try:
                self.tick()
            except Exception as e:
                print(f"\033[90m[Call] skipped a check: {type(e).__name__}: {e}\033[0m")
            time.sleep(1.0)
        try:
            if self.call.state == "active":
                self.call.end("shutdown")
        except Exception:
            pass


# ── web: routes and socket events (one entry point for socketIO.py) ──
def _json(web, status: int, **data):
    return web.json_response(data, status=status)


def install(router, server) -> None:
    """GET/POST /api/call and the call_* socket events. Called once from SocketIOServer._register_http_routes.
    With LUMI_CALL_MODE=0 every route answers 404 and every socket event is ignored."""
    from aiohttp import web
    import asyncio

    signals = server.signals
    attach(signals)
    sio = getattr(server, "sio", None)

    def push(event: str, payload: dict) -> None:
        """Any thread -> the sockets that joined the call room (authenticated tabs only)."""
        loop = getattr(server, "_loop", None) or seen.get("loop")
        if sio is None or loop is None or loop.is_closed():
            return

        async def _send():
            try:
                await sio.emit(event, payload, room=ROOM)
            except Exception:
                pass
        try:
            asyncio.run_coroutine_threadsafe(_send(), loop)
        except Exception:
            pass

    SESSION.add_listener(push)
    seen: Dict[str, object] = {}        # the loop a socket handler ran on (server._loop is set only by start_server)

    def apply(action: str, remote: bool) -> Optional[dict]:
        by = "remote" if remote else "host"
        s = SESSION
        if remote and action in ("start", "accept") and not remote_start_allowed():
            return {"error": REMOTE_START_REFUSED}      # opening the PC's mic is the host's call
        if action == "start":
            return s.start(by, "remote" if remote else "web")
        if action == "accept":
            return s.accept(by)
        if action == "decline":
            return s.decline()
        if action in ("end", "hangup"):
            return s.end("hang_up")
        if action == "mute":
            return s.set_muted(True)
        if action == "unmute":
            return s.set_muted(False)
        if action == "interrupt":
            s.interrupt()
            return s.snapshot()
        if action == "error":
            return s.snapshot()
        return None

    async def get_call(request):
        if not enabled():
            return _json(web, 404, error="Call mode is off.")
        if not server._current_user(request):
            return _json(web, 401, error="Not logged in.")
        snap = SESSION.snapshot()
        snap["remote"] = server._is_remote(request)
        return web.json_response(snap)

    async def post_call(request):
        if not enabled():
            return _json(web, 404, error="Call mode is off.")
        if not server._origin_ok(request):
            return _json(web, 403, error="Bad origin.")
        if not server._current_user(request):
            return _json(web, 401, error="Not logged in.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, err = server._require_csrf(request, body)
        if not ok:
            return _json(web, 403, error=err)
        action = str(body.get("action") or "").lower()
        if action == "error":
            SESSION.fail(str(body.get("message") or "Mic unavailable."))
        snap = apply(action, server._is_remote(request))
        if snap is None:
            return _json(web, 400, error="Unknown action. Use start, accept, decline, end, mute, unmute or interrupt.")
        if snap.get("error") == REMOTE_START_REFUSED and "state" not in snap:
            return _json(web, 403, error=REMOTE_START_REFUSED)
        snap["remote"] = server._is_remote(request)
        return web.json_response(snap)

    router.add_get("/api/call", get_call)
    router.add_post("/api/call", post_call)

    if sio is None:
        return

    async def _user(sid):
        sess = await sio.get_session(sid)
        return sess if sess and sess.get("user") else None

    async def call_join(sid, data=None):
        sess = await _user(sid)
        if not sess or not enabled():
            return
        seen["loop"] = asyncio.get_running_loop()
        r = sio.enter_room(sid, ROOM)
        if asyncio.iscoroutine(r):
            await r
        await sio.emit("call_state", SESSION.snapshot(), to=sid)

    async def call_leave(sid, data=None):
        r = sio.leave_room(sid, ROOM)
        if asyncio.iscoroutine(r):
            await r

    def _action_handler(name: str, action: str):
        async def handler(sid, data=None):
            sess = await _user(sid)
            if not sess or not enabled():
                return
            apply(action, not sess.get("is_local"))
        handler.__name__ = name
        return handler

    sio.on("call_join", call_join)
    sio.on("call_leave", call_leave)
    sio.on("call_start", _action_handler("call_start", "start"))
    sio.on("call_end", _action_handler("call_end", "end"))
    sio.on("call_accept", _action_handler("call_accept", "accept"))
    sio.on("call_decline", _action_handler("call_decline", "decline"))

    async def call_mute(sid, data=None):
        sess = await _user(sid)
        if not sess or not enabled():
            return
        muted = bool(data.get("muted")) if isinstance(data, dict) else True
        apply("mute" if muted else "unmute", not sess.get("is_local"))

    sio.on("call_mute", call_mute)
