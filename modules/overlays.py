"""
OBS overlays (v1.3 M5): Browser Source pages for the avatar, captions and now-playing.

    /overlay/avatar?persona=lumi|lux|active     transparent Live2D avatar (the web Stage code)
    /overlay/captions?max_lines=2               the line she is saying now, speaker name and colour
    /overlay/now-playing                        Spotify title, artist, art, progress

OBS has no Lumi login, so overlays have their own read-only path on the existing web server:

  * Host listener only. A request that is not local (the :5080 tunnel tier, a LAN peer, any
    proxy header, a non-loopback Host) gets 403. Nothing here is in the remote allow-list.
  * Optional LUMI_OVERLAY_TOKEN. When set, every page, data route and socket needs it:
    `?token=` (or the HttpOnly cookie a valid page load sets, which the avatar's model files
    ride on), compared in constant time. A wrong token gets a visible "Overlay token invalid"
    panel and 403 for data.
  * Read only. The socket namespace "/overlay" carries the current spoken line (speaker, text),
    the active persona, the avatar's face frames and the now-playing state. Never chat history,
    tool arguments or memories. Thoughts only with LUMI_OVERLAY_THOUGHTS=1. Clients send no
    actions, take no locks, don't count as approvers and never touch chat_mode.
  * LUMI_OVERLAYS=0: every route is 404 and nothing is emitted (read at call time).

Default is ON: loopback only, read only, and idle costs nothing (no loop runs until a page
connects; a line's text is only built when someone is watching).

TTS calls line_started / line_ended from its own threads; everything else is on the event loop.
"""

from __future__ import annotations

import asyncio
import hmac
import html
import os
import threading
import time
from typing import Any, Dict, Optional, Set

NS = "/overlay"
PAGES = {"avatar": "avatar.html", "captions": "captions.html", "now-playing": "now-playing.html"}
ASSETS = {"overlay.js": "application/javascript; charset=utf-8", "overlay.css": "text/css; charset=utf-8"}
COOKIE = "lumi_overlay"
ROOMS = ("avatar_lumi", "avatar_lux", "captions", "now-playing", "active")
LUMI_COLOR, LUX_COLOR = "#7ee0c3", "#ff5a64"
MAX_TEXT = 400
FRAME_INTERVAL_S = 0.05
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]", "::1"})
_WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "overlay")


# ---- switches (read at call time) ----

def enabled() -> bool:
    return os.environ.get("LUMI_OVERLAYS", "1").strip() != "0"


def thoughts_enabled() -> bool:
    return os.environ.get("LUMI_OVERLAY_THOUGHTS", "0").strip() == "1"


def required_token() -> str:
    return os.environ.get("LUMI_OVERLAY_TOKEN", "").strip()


def token_ok(supplied: Optional[str]) -> bool:
    """True when no token is required, or the supplied one matches (constant time)."""
    want = required_token()
    if not want:
        return True
    return hmac.compare_digest(str(supplied or "").encode("utf-8"), want.encode("utf-8"))


def _cookie_value(header: str) -> str:
    for part in (header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE:
            return v.strip('"')
    return ""


def _host_ok(host_header: str) -> bool:
    host = (host_header or "").strip().lower()
    if host.startswith("["):
        host = host.split("]")[0] + "]"
    else:
        host = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    return host in _LOOPBACK_HOSTS


NOT_LOCAL = "Overlays only work on the PC running Lumi (not through the tunnel or the network)."
BAD_TOKEN = "Overlay token invalid"


def refusal(server, request, *, data: bool = False) -> Optional[str]:
    """Why this HTTP request may not use the overlays (None: fine)."""
    if not server._is_local(request) or not _host_ok(request.headers.get("Host", "")):
        return NOT_LOCAL
    if data:
        origin = request.headers.get("Origin")
        if origin is not None:
            from modules.socketIO import _origin_allowed
            if not _origin_allowed(origin):
                return NOT_LOCAL
    supplied = request.query.get("token") or _cookie_value(request.headers.get("Cookie", ""))
    if not token_ok(supplied):
        return BAD_TOKEN
    return None


# ---- who is speaking ----

def speaker_info(who: str) -> Dict[str, str]:
    """{id, name, color} for a history `speaker` value ("" Lumi, "shadow" Lux, or your own persona)."""
    w = (who or "").strip().lower()
    if w in ("", "lumi"):
        return {"id": "lumi", "name": _lumi_name(), "color": LUMI_COLOR}
    if w in ("shadow", "lux"):
        return {"id": "lux", "name": "Lux", "color": LUX_COLOR}
    try:
        from modules import personas
        for p in personas.custom_list():
            if str(p.get("id", "")).lower() == w:
                return {"id": w, "name": str(p.get("name") or w), "color": str(p.get("color") or LUMI_COLOR)}
    except Exception:
        pass
    return {"id": "lumi", "name": _lumi_name(), "color": LUMI_COLOR}


def _lumi_name() -> str:
    try:
        from constants import AI_NAME
        return (AI_NAME or "Lumi").split()[0]        # the chip, not her full name
    except Exception:
        return "Lumi"


def avatar_of(who: str) -> str:
    """Which avatar says a line: Lux's for her, else Lumi's (your own personas use Lumi's)."""
    return "lux" if (who or "").strip().lower() in ("shadow", "lux") else "lumi"


def clean_caption(text: Any) -> str:
    from modules.subtitles import clean_subtitle_text
    out = clean_subtitle_text(str(text or ""))
    return out[:MAX_TEXT]


def now_playing_payload(state: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The media state trimmed to what an overlay draws. visible is False with nothing loaded."""
    st = state or {}
    title = str(st.get("title") or "")
    return {"visible": bool(title and st.get("source")),
            "title": title, "artists": str(st.get("artists") or ""), "album": str(st.get("album") or ""),
            "art": str(st.get("art") or ""), "playing": bool(st.get("playing")),
            "progress_ms": int(st.get("progress_ms") or 0), "duration_ms": int(st.get("duration_ms") or 0),
            "ts": time.time()}


# ---- the hub ----

class OverlayHub:
    def __init__(self, server):
        self.server = server
        self.sio = server.sio
        self.signals = server.signals
        self.sids: Set[str] = set()
        self.rooms: Dict[str, Set[str]] = {r: set() for r in ROOMS}
        self.caption: Optional[Dict[str, Any]] = None       # the line being spoken now
        self.active = "lumi"                                 # whose avatar spoke last
        self.np: Dict[str, Any] = now_playing_payload(None)
        self._frame_task = None
        self._motion: Dict[str, Any] = {}
        self._np_wired = False
        self._np_keepalive = None
        self._lock = threading.Lock()
        self.loop = None                                     # the web server's loop, seen on the first connect

    # -- thread-safe emit (TTS and the media poller are not on the loop) --
    def _emit(self, event: str, payload: Dict[str, Any], room: Optional[str] = None) -> None:
        loop = self.loop or getattr(self.server, "_loop", None)
        if loop is None or loop.is_closed():
            return
        if room is not None and not self.rooms.get(room):
            return
        if room is None and not self.sids:
            return

        async def send():
            try:
                await self.sio.emit(event, payload, room=room, namespace=NS)
            except Exception:
                pass
        try:
            asyncio.run_coroutine_threadsafe(send(), loop)
        except Exception:
            pass

    # -- captions (TTS thread) --
    def line_started(self, text: Any, who: str, duration: float = 0.0) -> None:
        cleaned = clean_caption(text)
        info = speaker_info(who)
        if not cleaned:
            return
        cap = {"speaker": info["id"], "name": info["name"], "color": info["color"], "text": cleaned,
               "duration": round(max(0.0, float(duration or 0.0)), 2), "ts": time.time()}
        active = avatar_of(who)
        with self._lock:
            self.caption = cap
            changed = active != self.active
            self.active = active
        self._emit("overlay_caption", cap, "captions")
        if changed:
            self._emit("overlay_active", {"persona": active, "ts": time.time()}, "active")

    def line_ended(self) -> None:
        with self._lock:
            had = self.caption is not None
            self.caption = None
        if had:
            self._emit("overlay_caption_clear", {"ts": time.time()}, "captions")

    def thought(self, text: Any, who: str = "") -> None:
        if not thoughts_enabled():
            return
        cleaned = clean_caption(text)
        if cleaned:
            self._emit("overlay_thought", {"text": cleaned, "speaker": speaker_info(who)["id"], "ts": time.time()},
                       "captions")

    # -- now playing (media poller thread) --
    def _wire_media(self) -> None:
        if self._np_wired:
            return
        self._np_wired = True
        try:
            from modules import media_bridge
            media_bridge.bridge().add_listener(self._on_media)
        except Exception as e:
            print(f"\033[90mOVERLAY: now-playing unavailable — {e}\033[0m")

    def _on_media(self, state: Dict[str, Any]) -> None:
        if not enabled():
            return
        self.np = now_playing_payload(state)
        self._emit("overlay_now_playing", self.np, "now-playing")

    def _media_state(self) -> Dict[str, Any]:
        try:
            from modules import media_bridge
            st = media_bridge.bridge().state()
        except Exception:
            return now_playing_payload(None)
        self.np = now_playing_payload(st)
        return self.np

    # -- avatar frames (event loop) --
    def _motion_for(self, persona: str):
        m = self._motion.get(persona)
        if m is None:
            from modules.stage_motion import StageMotion
            m = StageMotion(self.signals, persona="lux" if persona == "lux" else "lumi")
            if persona == "lumi":
                m.alone = lambda: not self.rooms["avatar_lux"]      # Lumi's face also talks for Lux while Lux's isn't shown
            self._motion[persona] = m
        return m

    def ensure_frames(self) -> None:
        if self._frame_task is None or self._frame_task.done():
            self._frame_task = self.sio.start_background_task(self._frame_loop)

    async def _frame_loop(self) -> None:
        while not getattr(self.signals, "terminate", False) and enabled():
            busy = False
            for persona, event in (("lumi", "avatar_frame"), ("lux", "avatar_frame_lux")):
                room = f"avatar_{persona}"
                if not self.rooms[room]:
                    continue
                busy = True
                try:
                    frame = self._motion_for(persona).frame()
                    payload = {"t": time.time(), "p": {k: round(float(v), 4) for k, v in frame.items()}}
                    await self.sio.emit(event, payload, room=room, namespace=NS)
                except Exception:
                    pass
            if not busy:
                return                      # nobody watching: no motion work at all
            await self.sio.sleep(FRAME_INTERVAL_S)

    # -- clients --
    async def join(self, sid: str, data: Any) -> None:
        """overlay_join {kind, persona?}: pick the rooms for this page and send where things stand."""
        data = data if isinstance(data, dict) else {}
        kind = str(data.get("kind") or "")
        sio = self.sio
        if kind == "captions":
            await self._enter(sid, "captions")
            await sio.emit("overlay_state", {"thoughts": thoughts_enabled(), "caption": self.caption,
                                             "active": self.active}, to=sid, namespace=NS)
        elif kind == "now-playing":
            await self._enter(sid, "now-playing")
            self._wire_media()
            self._keep_media_polling()
            loop = asyncio.get_running_loop()
            np = await loop.run_in_executor(None, self._media_state)
            await sio.emit("overlay_now_playing", np, to=sid, namespace=NS)
        elif kind == "avatar":
            await self._enter(sid, "active")
            await sio.emit("overlay_state", {"active": self.active}, to=sid, namespace=NS)
            persona = str(data.get("persona") or "")
            if persona in ("lumi", "lux"):
                await self.avatar_on(sid, persona)

    async def avatar_on(self, sid: str, persona: str) -> None:
        if persona not in ("lumi", "lux"):
            return
        for other in ("lumi", "lux"):
            if other != persona:
                await self._leave(sid, f"avatar_{other}")
        await self._enter(sid, f"avatar_{persona}")
        self.ensure_frames()

    async def _enter(self, sid: str, room: str) -> None:
        self.rooms[room].add(sid)
        await self.sio.enter_room(sid, room, namespace=NS)

    async def _leave(self, sid: str, room: str) -> None:
        if sid in self.rooms[room]:
            self.rooms[room].discard(sid)
            try:
                await self.sio.leave_room(sid, room, namespace=NS)
            except Exception:
                pass

    def drop(self, sid: str) -> None:
        self.sids.discard(sid)
        for members in self.rooms.values():
            members.discard(sid)

    def _keep_media_polling(self) -> None:
        """The media poller sleeps unless someone asked lately: ask every 20 s while a page is up."""
        if self._np_keepalive is not None and not self._np_keepalive.done():
            return

        async def keep():
            while self.rooms["now-playing"] and enabled() and not getattr(self.signals, "terminate", False):
                try:
                    from modules import media_bridge
                    media_bridge.bridge().watch()
                except Exception:
                    pass
                await self.sio.sleep(20)
        self._np_keepalive = self.sio.start_background_task(keep)


_hub: Optional[OverlayHub] = None


def hub() -> Optional[OverlayHub]:
    return _hub


# ---- hooks the rest of Lumi calls (any thread, never raise) ----

def line_started(signals, message, duration: float = 0.0) -> None:
    """tts.py: a line starts playing. Speaker comes from signals.speaking_as (set just before)."""
    try:
        h = _hub
        if h is None or not enabled():
            return
        who = getattr(signals, "speaking_as", "") or getattr(message, "speaker", "") or ""
        if not h.sids:
            h.active = avatar_of(who)       # remembered for the next page that connects
            return
        h.line_started(str(message), who, duration)
    except Exception as e:
        print(f"\033[90mOVERLAY: caption failed — {e}\033[0m")


def line_ended() -> None:
    try:
        h = _hub
        if h is not None and enabled():
            h.line_ended()
    except Exception:
        pass


# ---- routes ----

def _error_page(status: int, message: str):
    from aiohttp import web
    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Lumi overlay</title>
<style>html,body{{background:transparent;margin:0;font:600 18px system-ui,sans-serif}}
.ov-error{{display:inline-block;margin:16px;padding:12px 16px;border-radius:10px;background:#3b0d12;color:#ffd9dc;
border:2px solid #ff5a64;max-width:90vw}}</style></head>
<body><div class="ov-error" role="alert" data-overlay-error>{html.escape(message)}</div></body></html>"""
    return web.Response(status=status, text=body, content_type="text/html",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


def install_routes(router, server) -> None:
    """Routes and the /overlay socket namespace. One call from SocketIOServer._register_http_routes."""
    global _hub
    from aiohttp import web
    from modules.socketIO import _json_error

    _hub = OverlayHub(server)
    h = _hub

    def not_found():
        return web.Response(status=404, text="Not found.", content_type="text/plain")

    async def page(request):
        kind = request.match_info.get("kind", "")
        if not enabled() or kind not in PAGES:
            return not_found()
        why = refusal(server, request)
        if why:
            return _error_page(403, why)
        path = os.path.join(_WEB_DIR, PAGES[kind])
        if not os.path.isfile(path):
            return not_found()
        with open(path, encoding="utf-8") as f:
            resp = web.Response(text=f.read(), content_type="text/html",
                                headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        if required_token():
            resp.set_cookie(COOKIE, required_token(), path="/overlay", httponly=True, samesite="Strict")
        return resp

    async def asset(request):
        name = request.match_info.get("name", "")
        if not enabled() or name not in ASSETS:
            return not_found()
        if refusal(server, request) == NOT_LOCAL:
            return web.Response(status=403, text=NOT_LOCAL)
        path = os.path.join(_WEB_DIR, name)
        if not os.path.isfile(path):
            return not_found()
        return web.FileResponse(path, headers={"Content-Type": ASSETS[name], "Cache-Control": "no-store"})

    def data_gate(request):
        if not enabled():
            return not_found()
        why = refusal(server, request, data=True)
        if why:
            return _json_error(403, why)
        return None

    async def avatar_status(request):
        err = data_gate(request)
        if err:
            return err
        from modules import avatar_stage
        who = request.match_info.get("who", "")
        if who not in avatar_stage.STAGE_PERSONAS:
            return _json_error(404, "Not found.")
        return web.json_response(avatar_stage.live2d_status(who), headers={"Cache-Control": "no-store"})

    async def avatar_file(request):
        err = data_gate(request)
        if err:
            return err
        from modules import avatar_stage
        who = request.match_info.get("who", "")
        folder = avatar_stage.live2d_folder(who)
        path = avatar_stage.safe_file(folder, request.match_info.get("tail", "")) if folder else None
        if path is None:
            return _json_error(404, "Not found.")
        return web.FileResponse(path, headers={"Cache-Control": "no-store"})

    router.add_get("/overlay/assets/{name}", asset)
    router.add_get("/overlay/avatar-model/{who}/status", avatar_status)
    router.add_get("/overlay/avatar-model/{who}/file/{tail:.*}", avatar_file)
    router.add_get("/overlay/{kind}", page)

    # ---- socket namespace: read only, own room set, no session, no approvers ----
    sio = server.sio

    from socketio.exceptions import ConnectionRefusedError    # carries the reason to the page

    async def on_connect(sid, environ, auth=None):
        if not enabled():
            raise ConnectionRefusedError("Overlays are off.")
        request = environ.get("aiohttp.request")
        if request is None or not server._is_local(request) or not _host_ok(request.headers.get("Host", "")):
            raise ConnectionRefusedError(NOT_LOCAL)
        origin = environ.get("HTTP_ORIGIN")
        if origin:
            from modules.socketIO import _origin_allowed
            if not _origin_allowed(origin):
                raise ConnectionRefusedError(NOT_LOCAL)
        supplied = auth.get("token") if isinstance(auth, dict) else None
        supplied = supplied or request.query.get("token") or _cookie_value(request.headers.get("Cookie", ""))
        if not token_ok(supplied):
            raise ConnectionRefusedError(BAD_TOKEN)
        h.loop = asyncio.get_running_loop()
        h.sids.add(sid)

    async def on_disconnect(sid, *args):
        h.drop(sid)

    async def on_join(sid, data=None):
        if sid in h.sids and enabled():
            await h.join(sid, data)

    async def on_avatar(sid, data=None):
        persona = str((data or {}).get("persona") or "") if isinstance(data, dict) else ""
        if sid in h.sids and enabled():
            await h.avatar_on(sid, persona)

    sio.on("connect", on_connect, namespace=NS)
    sio.on("disconnect", on_disconnect, namespace=NS)
    sio.on("overlay_join", on_join, namespace=NS)
    sio.on("overlay_avatar", on_avatar, namespace=NS)

    # Inner thoughts: only the overlay hears them, and only with LUMI_OVERLAY_THOUGHTS=1.
    signals = server.signals
    original = getattr(signals, "broadcast_event", None)

    def broadcast(event, payload):
        if event == "inner_thought" and isinstance(payload, dict):
            try:
                h.thought(payload.get("text"), getattr(signals, "speaking_as", "") or "")
            except Exception:
                pass
        if original is not None:
            return original(event, payload)

    if original is not None:
        signals.broadcast_event = broadcast
