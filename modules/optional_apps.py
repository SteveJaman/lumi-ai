"""The parts of Lumi not everyone uses: Steam, YouTube and Twitch on Home, Minecraft, karaoke,
stream chat, Holodex, music making and the Master Duel helper. One switch each. Off hides its pages and cards in the web app and keeps its tools away from
the agent; nothing is deleted, and turning it back on brings everything back.

Until you choose, one that isn't set up on this PC is off. Your choices: data/tasks/optional_apps.json.
The switches are on the web app's Connections page (GET/POST /api/apps, this PC only).
LUMI_OPTIONAL_APPS=all shows everything (tests).
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from typing import Any, Callable, Dict, NamedTuple, Tuple

from constants import DATA_ROOT

STATE = os.path.join("data", "tasks", "optional_apps.json")
_lock = threading.Lock()
_seen: Dict[str, Tuple[float, bool]] = {}          # id -> (when, set up here?)
RECHECK_S = 60.0


class App(NamedTuple):
    id: str
    label: str
    about: str
    set_up: Callable[[], bool]
    tool_modules: Tuple[str, ...] = ()


def _steam():
    from modules import steam
    return steam.available()


def _minecraft():
    return os.path.isfile(os.path.join(DATA_ROOT, "minecraft", "autoplay.json"))


def _karaoke():
    from modules import karaoke
    return bool(karaoke.list_songs())


def _streaming():
    from modules import streamer_mode
    s = streamer_mode.load_settings()
    return bool(s.get("twitch") or s.get("youtube"))


def _music():
    from modules import fl_studio_tools, mcp_client, song_generator
    return song_generator.available(None) or any(s.get("id") == fl_studio_tools.SERVER_ID for s in mcp_client.load_config()[0])


APPS: Tuple[App, ...] = (
    App("steam", "Steam", "Your games, hours, news and prices. She knows what you're playing.", _steam, ("steam",)),
    App("videos", "YouTube and Twitch", "Who is live and what's new, on Home and on pages of their own.", lambda: True),
    App("minecraft", "Minecraft", "Her game agent plays in your world.", _minecraft),
    App("karaoke", "Karaoke", "Songs in her voice with lyrics that light up.", _karaoke),
    App("streaming", "Stream chat", "She reads your Twitch or YouTube chat and answers it.", _streaming),
    App("holodex", "Holodex", "Which VTubers you follow are live, with English subtitles.",
        lambda: bool(os.getenv("HOLODEX_API_KEY"))),
    App("music", "Music making", "FL Studio, singing voices, and songs she writes or listens to.", _music,
        ("fl_studio_tools", "vocaloid_tools", "song_composer", "song_analyzer", "song_generator")),
    App("master_duel", "Master Duel helper", "Looks over your Yu-Gi-Oh! replays and practice duels when you ask. It never touches the game.",
        lambda: False),                     # always your own choice (modules/master_duel_app.py)
)
_BY_TOOL = {m: a.id for a in APPS for m in a.tool_modules}


def _choices() -> Dict[str, bool]:
    try:
        with open(STATE, encoding="utf-8") as f:
            data = json.load(f)
        return {k: v for k, v in data.items() if isinstance(v, bool)} if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _set_up(app: App) -> bool:
    hit = _seen.get(app.id)
    if hit and time.time() - hit[0] < RECHECK_S:
        return hit[1]
    try:
        ok = bool(app.set_up())
    except Exception:                       # can't tell: don't hide it
        ok = True
    _seen[app.id] = (time.time(), ok)
    return ok


def on_all() -> Dict[str, bool]:
    if os.getenv("LUMI_OPTIONAL_APPS", "").strip().lower() == "all":
        return {a.id: True for a in APPS}
    chosen = _choices()
    return {a.id: chosen[a.id] if a.id in chosen else _set_up(a) for a in APPS}


def is_on(app_id: str) -> bool:
    return on_all().get(app_id, True)


def tool_module_on(module: str) -> bool:
    """May the agent be offered this module's tools?"""
    app = _BY_TOOL.get(module.rsplit(".", 1)[-1])
    return app is None or is_on(app)


def set_on(app_id: str, on: bool) -> Dict[str, bool]:
    if app_id not in {a.id for a in APPS} or not isinstance(on, bool):
        raise ValueError("Unknown app.")
    with _lock:
        data = {**_choices(), app_id: on}
        os.makedirs(os.path.dirname(STATE) or ".", exist_ok=True)
        tmp = f"{STATE}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, STATE)
    if app_id == "master_duel" and not on:
        duel = sys.modules.get("modules.master_duel_app")
        if duel is not None:
            duel.stop()
    return on_all()


def status() -> Dict[str, Any]:
    on = on_all()
    return {"apps": [{"id": a.id, "label": a.label, "about": a.about, "on": on[a.id], "set_up": _set_up(a)} for a in APPS]}


def register(router, server) -> None:
    import asyncio
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return None if server._is_local(request) else _json_error(403, "Change this on the PC Lumi runs on.")

    async def get_apps(request):
        return gate(request) or web.json_response(await asyncio.get_running_loop().run_in_executor(None, status))

    async def post_apps(request):
        err = gate(request)
        if err:
            return err
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = None
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return _json_error(403, why)
        try:
            set_on(body.get("id"), body.get("on"))
        except (ValueError, TypeError) as e:
            return _json_error(400, str(e))
        return web.json_response(await asyncio.get_running_loop().run_in_executor(None, status))

    router.add_get("/api/apps", get_apps)
    router.add_post("/api/apps", post_apps)
