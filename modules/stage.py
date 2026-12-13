"""Stage: one place the web app (Stage page) and Lumi Island use to see and drive Shadow
Lumi, Streamer Mode, Karaoke, and the VS Code / game-event connections.

Web: `GET /api/stage`, `POST /api/stage/shadow` {active?, voice?}, `POST /api/stage/stream`
{on, twitch?, youtube?}, `POST /api/stage/karaoke` {song} or {stop: true}. Host only (not in
socketIO's remote allowlist), logged in, same-origin and CSRF for every POST.
Island: `stage_get` (any island); `stream_set`, `karaoke_play`,
`karaoke_stop` (this PC's island only, like `shadow_set`).
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional

_refs: Dict[str, Any] = {"signals": None, "modules": None}


def bind(signals, modules) -> None:
    _refs["signals"], _refs["modules"] = signals, modules


def _recent(source: str, n: int = 6):
    hist = getattr(_refs["signals"], "history", None) or []
    out = [{"text": m.get("content", ""), "who": m.get("viewer") or m.get("game") or "",
            "platform": m.get("platform", "")}
           for m in hist if isinstance(m, dict) and m.get("source") == source]
    return out[-n:]


def status() -> Dict[str, Any]:
    from modules import ide_bridge, karaoke, shadow, streamer_mode
    s = streamer_mode.load_settings()
    jobs = sorted(ide_bridge._jobs.items(), key=lambda kv: kv[1]["created"])[-5:]
    return {
        "shadow": {"active": shadow.active(), "voice": shadow.voice_id(),
                   "chance": shadow.load().get("chance"), "cooldown_s": shadow.load().get("cooldown_s")},
        "stream": {"active": bool(s["active"]) and streamer_mode.env_allows(), "twitch": s["twitch"],
                   "youtube": s["youtube"], "recent": _recent("stream")},
        "karaoke": {"folder": karaoke.songs_dir(), "songs": karaoke.list_songs(),
                    "playing": karaoke._now.get("show")},
        "ide": [{"file": j["diag"]["file"], "line": j["diag"]["line"] + 1, "status": j["status"],
                 "explanation": j.get("explanation") or j.get("error") or ""} for _, j in reversed(jobs)],
        "games": _recent("game_event"),
    }


def set_shadow(active: Optional[bool] = None, voice: Optional[str] = None) -> str:
    from modules import shadow
    msg = ""
    if voice is not None:
        msg = shadow.command("voice " + (voice.strip() or "off"))
    if active is not None:
        if not isinstance(active, bool):
            raise ValueError("active must be true or false.")
        msg = shadow.command("_on" if active else "_off")
    return msg or "Nothing changed."


def set_stream(on: bool, twitch: str = "", youtube: str = "") -> str:
    from modules import streamer_mode
    if not on:
        return streamer_mode.command("_off")
    return streamer_mode.turn_on(twitch or "", youtube or "")


def karaoke_play(song: str) -> str:
    from modules import karaoke
    if not (song or "").strip():
        raise ValueError("Pick a song.")
    return karaoke.command(song, _refs["signals"], _refs["modules"])


def karaoke_stop() -> str:
    from modules import karaoke
    return karaoke.command("stop", _refs["signals"], _refs["modules"])


# ---- web app ----
def register(router, server) -> None:
    from aiohttp import web
    from modules.socketIO import _json_error

    async def get_status(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return web.json_response(await asyncio.get_running_loop().run_in_executor(None, status))

    def post(fn):
        async def handler(request):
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
                msg = await asyncio.get_running_loop().run_in_executor(None, fn, body)
            except ValueError as e:
                return _json_error(400, str(e))
            return web.json_response({"ok": True, "message": msg, "stage": status()})
        return handler

    router.add_get("/api/stage", get_status)
    router.add_post("/api/stage/shadow", post(lambda b: set_shadow(b.get("active"), b.get("voice"))))
    router.add_post("/api/stage/stream", post(lambda b: set_stream(bool(b.get("on")), str(b.get("twitch") or ""),
                                                                   str(b.get("youtube") or ""))))
    router.add_post("/api/stage/karaoke", post(lambda b: karaoke_stop() if b.get("stop")
                                               else karaoke_play(str(b.get("song") or ""))))


# ---- Lumi Island ----
def install(reg, send) -> None:
    from modules import shadow

    async def run(fn, *args):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *args)

    async def stage_get(ws, data):
        await send(ws, {"type": "stage", "id": data.get("id"), **(await run(status))})

    def guarded(fn):
        async def handler(ws, data):
            reply = {"type": "stage_ack", "id": data.get("id")}
            if shadow._is_remote(ws):
                await send(ws, {**reply, "error": "Only Lumi Island on this PC can change this."})
                return
            try:
                msg = await run(fn, data)
            except ValueError as e:
                await send(ws, {**reply, "error": str(e)})
                return
            await send(ws, {**reply, "message": msg, **(await run(status))})
        return handler

    reg("stage_get", stage_get)
    reg("stream_set", guarded(lambda d: set_stream(bool(d.get("on")), str(d.get("twitch") or ""),
                                                   str(d.get("youtube") or ""))))
    reg("karaoke_play", guarded(lambda d: karaoke_play(str(d.get("song") or ""))))
    reg("karaoke_stop", guarded(lambda d: karaoke_stop()))
