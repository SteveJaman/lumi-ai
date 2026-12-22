"""The mic switch (web app and Lumi Island) and the sound mixer (web/audio_mixer.js), this PC only.

Mic: the same switch as the mic hotkey (MicInput.set_listening); during a call it's the call's mute.
Volumes: how loud Lumi, Lux and songs play on this PC's speakers, applied to each chunk as it plays,
so a change is heard at once. Discord and browser tabs get the untouched voice: they have their own.
Apps: each program's own level in the Windows mixer, changed only when you move its slider. Lumi never
ducks or moves anything by herself. LUMI_AUDIO_MIXER=0 turns it off (her voice at full level).
"""
import json
import os
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "tasks", "audio_mixer.json")
CHANNELS = {"lumi": "Lumi", "lux": "Lux", "songs": "Songs"}
SONG_MARK = "♪ "                              # how modules/karaoke.py names a song's line

_lock = threading.Lock()
_levels = None                                # {channel: {"volume": 0-100, "muted": bool}}
_listeners = []


def enabled() -> bool:
    return os.environ.get("LUMI_AUDIO_MIXER", "1") != "0"


def _percent(value) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise ValueError("The volume must be a number from 0 to 100.")
    return int(max(0, min(100, round(value))))


def _load() -> dict:
    global _levels
    with _lock:
        if _levels is None:
            try:
                with open(PATH, encoding="utf-8") as f:
                    saved = json.load(f)
            except (OSError, ValueError):
                saved = {}
            saved = saved if isinstance(saved, dict) else {}
            _levels = {}
            for ch in CHANNELS:
                row = saved.get(ch) if isinstance(saved.get(ch), dict) else {}
                try:
                    vol = _percent(row.get("volume", 100))
                except ValueError:
                    vol = 100
                _levels[ch] = {"volume": vol, "muted": row.get("muted") is True}
        return _levels


def set_channel(channel: str, volume=None, muted=None) -> None:
    if channel not in CHANNELS:
        raise ValueError("There is no such volume.")
    volume = None if volume is None else _percent(volume)
    row = _load()[channel]
    with _lock:
        if volume is not None:
            row["volume"] = volume
        if muted is not None:
            row["muted"] = bool(muted)
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        tmp = PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_levels, f, indent=2)
        os.replace(tmp, PATH)


def channel_of(message, speaker: str = "") -> str:
    """Whose slider a line belongs to. Your own personas use Lumi's."""
    if str(message or "").startswith(SONG_MARK):
        return "songs"
    return "lux" if speaker in ("shadow", "lux") else "lumi"


def gain(channel: str) -> float:
    """0.0-1.0, read for every chunk while a line plays."""
    if not enabled():
        return 1.0
    row = _load().get(channel) or {"volume": 100, "muted": False}
    return 0.0 if row["muted"] else row["volume"] / 100.0


def scale(chunk: bytes, channel: str, width: int = 2) -> bytes:
    """`chunk` of 16-bit PCM at the channel's level; anything else is returned as it is."""
    g = gain(channel)
    if g >= 1.0 or width != 2 or len(chunk) % 2:
        return chunk
    if g <= 0.0:
        return bytes(len(chunk))
    try:
        import numpy as np
        return (np.frombuffer(chunk, dtype="<i2").astype(np.float32) * g).astype("<i2").tobytes()
    except ImportError:
        import array
        pcm = array.array("h")
        pcm.frombytes(chunk)
        return array.array("h", (int(v * g) for v in pcm)).tobytes()


# ----- the mic ------------------------------------------------------------------------------------
def mic_state(signals) -> dict:
    mic = getattr(signals, "mic_input", None)
    if mic is None or not getattr(mic, "enabled", True):
        return {"available": False, "muted": True, "ready": False, "in_call": False}
    in_call = bool(getattr(signals, "call_active", False))
    muted = bool(getattr(signals, "call_muted", False)) if in_call else not mic.is_listening
    return {"available": True, "muted": muted, "ready": bool(getattr(signals, "mic_ready", False)), "in_call": in_call}


def set_mic_muted(signals, muted: bool) -> None:
    if not mic_state(signals)["available"]:
        raise ValueError("The microphone isn't set up on this PC.")
    if getattr(signals, "call_active", False):
        from modules import call_mode
        call_mode.SESSION.set_muted(bool(muted))
    else:
        signals.mic_input.set_listening(not muted)
    changed(signals)


def on_change(fn) -> None:
    _listeners.append(fn)


def changed(signals) -> None:
    """The mic was switched (here, by the hotkey or by a call): tell the open tabs."""
    state = mic_state(signals)
    for fn in list(_listeners):
        try:
            fn(state)
        except Exception:
            pass


# ----- other programs -----------------------------------------------------------------------------
def _sessions() -> list:
    """This PC's programs with sound open, except Lumi herself. Empty where there's no Windows mixer."""
    try:
        from modules.media_bridge import Audio
        return [s for s in Audio().sessions() if s.Process.pid != os.getpid()]
    except Exception:
        return []


def apps() -> list:
    out = {}
    for s in _sessions():
        try:
            pid = s.Process.name().lower()
            vol, muted = s.SimpleAudioVolume.GetMasterVolume(), bool(s.SimpleAudioVolume.GetMute())
        except Exception:
            continue                          # the program just closed
        row = out.setdefault(pid, {"id": pid, "name": _app_name(pid), "volume": 0, "muted": True})
        row["volume"] = max(row["volume"], round(vol * 100))
        row["muted"] = row["muted"] and muted
    return sorted(out.values(), key=lambda r: r["name"].lower())


def _app_name(process: str) -> str:
    base = process[:-4] if process.endswith(".exe") else process
    return base[:1].upper() + base[1:]


def set_app(app_id: str, volume=None, muted=None) -> None:
    volume = None if volume is None else _percent(volume)
    hit = False
    for s in _sessions():
        try:
            if s.Process.name().lower() != app_id:
                continue
            if volume is not None:
                s.SimpleAudioVolume.SetMasterVolume(volume / 100.0, None)
            if muted is not None:
                s.SimpleAudioVolume.SetMute(1 if muted else 0, None)
            hit = True
        except Exception:
            continue
    if not hit:
        raise ValueError("That program isn't playing sound any more.")


# ----- Lumi Island --------------------------------------------------------------------------------
def install_island(signals, reg, send, push) -> None:
    """mic_get and mic_set, both for this PC's island only; mic_state is pushed on every switch."""
    if not enabled():
        return
    import asyncio
    from modules import shadow

    async def mic_get(ws, data):
        state = {"available": False} if shadow._is_remote(ws) else mic_state(signals)
        await send(ws, {"type": "mic_state", "id": data.get("id"), **state})

    async def mic_set(ws, data):
        reply = {"type": "mic_ack", "id": data.get("id")}
        if shadow._is_remote(ws):
            await send(ws, {**reply, "error": "Only Lumi Island on this PC can switch the microphone."})
            return
        try:
            if not isinstance(data.get("muted"), bool):
                raise ValueError("Say whether to mute the microphone.")
            await asyncio.get_running_loop().run_in_executor(None, set_mic_muted, signals, data["muted"])
        except ValueError as e:
            await send(ws, {**reply, "error": str(e)})
            return
        await send(ws, {**reply, **mic_state(signals)})

    reg("mic_get", mic_get)
    reg("mic_set", mic_set)
    on_change(lambda state: push({"type": "mic_state", **state}))


# ----- web ----------------------------------------------------------------------------------------
def snapshot(signals, with_apps: bool = True) -> dict:
    levels = _load()
    return {"mic": mic_state(signals),
            "channels": [{"id": ch, "name": name, **levels[ch]} for ch, name in CHANNELS.items()],
            "apps": apps() if with_apps else []}


def act(signals, body: dict) -> None:
    kind = body.get("target")
    muted = body.get("muted")
    if muted is not None and not isinstance(muted, bool):
        raise ValueError("Muted must be true or false.")
    if kind == "mic":
        if muted is None:
            raise ValueError("Say whether to mute the microphone.")
        set_mic_muted(signals, muted)
    elif kind == "channel":
        set_channel(str(body.get("id") or ""), body.get("volume"), muted)
    elif kind == "app":
        set_app(str(body.get("id") or "").lower(), body.get("volume"), muted)
    else:
        raise ValueError("Unknown sound setting.")


def register(router, server) -> None:
    """GET/POST /api/audio. Not in the remote allowlist: opening this PC's mic is this PC's call."""
    if not enabled():
        return
    import asyncio
    from aiohttp import web
    from modules.socketIO import _json_error

    async def get_state(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return web.json_response(await asyncio.get_running_loop().run_in_executor(None, snapshot, server.signals))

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
        try:
            await asyncio.get_running_loop().run_in_executor(None, act, server.signals, body)
        except ValueError as e:
            return _json_error(400, str(e))
        return web.json_response(snapshot(server.signals, with_apps=False))

    router.add_get("/api/audio", get_state)
    router.add_post("/api/audio", post_state)
    on_change(lambda state: server._emit_room_threadsafe("cards", "mic_state", state))
