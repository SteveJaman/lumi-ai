"""The YouTube and Twitch pages: search, channels, playlists and categories, and your own lists.

Browsing asks the sites' official APIs through the two read-only sign-ins Home already has (modules/follows.py);
no scope is added and nothing on either account is changed. Without a sign-in, a YouTube channel still opens from
its public feed. Your lists (pinned, muted and grouped channels, up next, saved, continue watching) are Lumi's own:
data/tasks/watch.json, one part per Lumi account, this PC only. Continue watching is off until you turn it on and
holds only what played in Lumi. Titles are shown as text and never reach the chat, the tools or memory.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List

from modules import follows, home_channels
from modules.workspace_hub import ProviderError

STATE = os.path.join("data", "tasks", "watch.json")
KEEP_S = 600.0
SEARCHES_A_DAY = 20                       # one search costs 100 of Google's 10,000 a day; the feeds need most of the rest
MARKS, QUEUE, SAVED, SEEN = 500, 100, 300, 60
_KIND = {"yt": re.compile(r"[0-9A-Za-z_-]{11}"), "tw": re.compile(r"[a-z0-9_]{1,25}"),
         "vod": re.compile(r"\d{5,15}"), "clip": re.compile(r"[0-9A-Za-z_-]{5,120}")}
_CHANNEL = re.compile(r"youtube:UC[0-9A-Za-z_-]{22}|twitch:[a-z0-9_]{1,25}")
_LIST = re.compile(r"[0-9A-Za-z_-]{12,64}")
_NEXT = re.compile(r"[0-9A-Za-z_=-]{1,400}")
_lock = threading.Lock()
_kept: Dict[tuple, tuple] = {}
_searches: List[float] = []


# ═══════════════ your lists ═══════════════
def _num(v: Any, most: int = 10 ** 7) -> int:
    try:
        return max(0, min(int(v), most))
    except (TypeError, ValueError, OverflowError):
        return 0


def _item(d: Any) -> Dict[str, Any]:
    """One video, stream or clip as it is kept: only checked ids and short text."""
    d = d if isinstance(d, dict) else {}
    kind, i = str(d.get("kind") or ""), str(d.get("id") or "")
    if kind not in _KIND or not _KIND[kind].fullmatch(i):
        raise home_channels.ChannelError("That can't be kept.")
    cid = str(d.get("cid") or "")
    return {"kind": kind, "id": i, "title": str(d.get("title") or i)[:200], "who": str(d.get("who") or "")[:80],
            "cid": cid if _CHANNEL.fullmatch(cid) else "", "secs": _num(d.get("secs")), "embed": d.get("embed") is not False}


def _whole() -> Dict[str, Any]:
    try:
        with open(STATE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    return d if isinstance(d, dict) else {}


def lists(user: str) -> Dict[str, Any]:
    d = _whole().get(user)
    d = d if isinstance(d, dict) else {}

    def rows(key: str) -> List[Dict[str, Any]]:
        out = []
        for r in d.get(key) if isinstance(d.get(key), list) else []:
            try:
                out.append({**_item(r), **({"pos": _num(r.get("pos")), "at": _num(r.get("at"), 10 ** 11)} if key == "seen" else {})})
            except home_channels.ChannelError:
                continue
        return out

    def marks(key: str) -> List[str]:
        return [c for c in (d.get(key) if isinstance(d.get(key), list) else []) if isinstance(c, str) and _CHANNEL.fullmatch(c)]
    groups = d.get("groups") if isinstance(d.get("groups"), dict) else {}
    return {"pins": marks("pins"), "mutes": marks("mutes"), "queue": rows("queue"), "saved": rows("saved"), "seen": rows("seen"),
            "groups": {k: str(v)[:40] for k, v in groups.items() if _CHANNEL.fullmatch(str(k)) and v}, "history": d.get("history") is True}


def muted(site: str) -> set:
    """Channels someone here muted: no go-live alert for them either."""
    return {c.split(":", 1)[1] for user in _whole() for c in lists(user)["mutes"] if c.startswith(f"{site}:")}


def change(user: str, do: str, body: Dict[str, Any]) -> Dict[str, Any]:
    with _lock:
        d = lists(user)
        if do in ("pin", "mute", "group"):
            c = str(body.get("channel") or "")
            if not _CHANNEL.fullmatch(c):
                raise home_channels.ChannelError("Unknown channel.")
            if do == "group":
                name = " ".join(str(body.get("group") or "").split())[:40]
                d["groups"].pop(c, None)
                if name:
                    d["groups"][c] = name
            else:
                key = f"{do}s"
                d[key] = [x for x in d[key] if x != c] + ([c] if body.get("on") is True else [])
            if max(len(d["groups"]), len(d["pins"]), len(d["mutes"])) > MARKS:
                raise home_channels.ChannelError(f"That's the most channels Lumi marks ({MARKS}).")
        elif do in ("queue", "save"):
            key, most = ("queue", QUEUE) if do == "queue" else ("saved", SAVED)
            it = _item(body.get("item"))
            rest = [x for x in d[key] if (x["kind"], x["id"]) != (it["kind"], it["id"])]
            if body.get("on") is True and len(rest) >= most:
                raise home_channels.ChannelError(f"That list is full ({most}). Remove something first.")
            on = [it] if body.get("on") is True else []
            d[key] = rest + on if do == "queue" else on + rest
        elif do == "clear" and body.get("list") in ("queue", "seen"):
            d[body["list"]] = []
        elif do == "history":
            d["history"] = body.get("on") is True
        elif do == "seen":
            if d["history"]:
                it = {**_item(body.get("item")), "pos": _num(body.get("pos")), "at": int(time.time())}
                done = it["secs"] and it["pos"] > it["secs"] * 0.95
                d["seen"] = ([] if done else [it]) + [x for x in d["seen"] if (x["kind"], x["id"]) != (it["kind"], it["id"])][:SEEN - 1]
        elif do == "forget":
            it = _item(body.get("item"))
            d["seen"] = [x for x in d["seen"] if (x["kind"], x["id"]) != (it["kind"], it["id"])]
        else:
            raise home_channels.ChannelError("Unknown action.")
        whole = {**_whole(), user: d}
        os.makedirs(os.path.dirname(STATE) or ".", exist_ok=True)
        tmp = f"{STATE}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(whole, f, ensure_ascii=False, indent=1)
        os.replace(tmp, STATE)
        return d


# ═══════════════ browsing ═══════════════
def clear() -> None:
    """Forget what the sites answered (after signing in or out)."""
    _kept.clear()


def _cached(key: tuple, make: Callable[[], Any]) -> Any:
    hit = _kept.get(key)
    if hit and time.time() - hit[0] < KEEP_S:
        return hit[1]
    value = make()
    if len(_kept) > 200:
        _kept.clear()
    _kept[key] = (time.time(), value)
    return value


def _search_allowed() -> None:
    now = time.time()
    _searches[:] = [t for t in _searches if now - t < 86400]
    if len(_searches) >= SEARCHES_A_DAY:
        raise ProviderError(f"That's today's {SEARCHES_A_DAY} YouTube searches: Google limits them. Search on YouTube itself, or try tomorrow.")
    _searches.append(now)


def _videos(ids: List[str]) -> List[Dict[str, Any]]:
    """Titles, lengths and state of up to 50 videos, in the order asked."""
    ids = [i for i in ids if _KIND["yt"].fullmatch(i)][:50]
    if not ids:
        return []
    found = {}
    for v in follows.youtube.account.get("videos", part="snippet,contentDetails,status,statistics,liveStreamingDetails", id=",".join(ids), maxResults=50).get("items") or []:
        s, state, on = v.get("snippet") or {}, str((v.get("snippet") or {}).get("liveBroadcastContent") or "none"), v.get("liveStreamingDetails") or {}
        found[str(v.get("id"))] = {
            "id": str(v.get("id")), "title": str(s.get("title") or "")[:200], "channel": str(s.get("channelTitle") or "")[:80],
            "cid": str(s.get("channelId") or ""), "at": str((on.get("scheduledStartTime") if state == "upcoming" else s.get("publishedAt")) or "")[:25],
            "secs": follows._seconds((v.get("contentDetails") or {}).get("duration")), "live": state == "live", "soon": state == "upcoming",
            "views": _num((v.get("statistics") or {}).get("viewCount")), "viewers": _num(on.get("concurrentViewers")),
            "embed": (v.get("status") or {}).get("embeddable") is not False}
    return [found[i] for i in ids if i in found]


def _playlists(**where) -> List[Dict[str, Any]]:
    got = follows.youtube.account.get("playlists", part="snippet,contentDetails", maxResults=50, **where)
    out = []
    for p in got.get("items") or []:
        s = p.get("snippet") or {}
        thumbs = s.get("thumbnails") or {}
        if _LIST.fullmatch(str(p.get("id") or "")):
            out.append({"id": p["id"], "title": str(s.get("title") or "")[:200], "channel": str(s.get("channelTitle") or "")[:80],
                        "count": _num((p.get("contentDetails") or {}).get("itemCount")), "img": _pic((thumbs.get("medium") or thumbs.get("default") or {}).get("url"))})
    return out


def _pic(url: Any) -> str:
    u = str(url or "")
    return u if re.match(r"https://([\w-]+\.)*(ytimg\.com|ggpht\.com|googleusercontent\.com|jtvnw\.net|twitchcdn\.net|twitch\.tv)/", u) else ""


def _list_page(playlist: str, page: str) -> Dict[str, Any]:
    got = follows.youtube.account.get("playlistItems", part="contentDetails", playlistId=playlist, maxResults=24, **({"pageToken": page} if page else {}))
    return {"videos": _videos([str((i.get("contentDetails") or {}).get("videoId") or "") for i in got.get("items") or []]), "next": got.get("nextPageToken") or ""}


def _yt_search(q: str, live: bool, page: str) -> Dict[str, Any]:
    _search_allowed()
    got = follows.youtube.account.get("search", part="snippet", q=q, maxResults=24, type="video" if live else "video,channel",
                                      **({"eventType": "live"} if live else {}), **({"pageToken": page} if page else {}))
    channels, ids = [], []
    for i in got.get("items") or []:
        w, s = i.get("id") or {}, i.get("snippet") or {}
        if w.get("videoId"):
            ids.append(str(w["videoId"]))
        elif _CHANNEL.fullmatch(f"youtube:{w.get('channelId')}"):
            channels.append({"id": w["channelId"], "name": str(s.get("title") or "")[:80], "about": str(s.get("description") or "")[:200],
                             "img": _pic(((s.get("thumbnails") or {}).get("default") or {}).get("url"))})
    return {"videos": _videos(ids), "channels": channels, "next": got.get("nextPageToken") or ""}


def _yt_channel(cid: str, page: str) -> Dict[str, Any]:
    if not follows.youtube.connected():
        rows = home_channels._all_videos(cid)
        name = next((c["name"] for c in home_channels.load()["youtube"] if c["id"] == cid), cid)
        return {"channel": {"id": cid, "name": name, "about": "", "img": ""}, "videos": [{**v, "channel": name, "cid": cid, "live": False} for v in rows], "playlists": [], "next": ""}
    uploads = _list_page("UU" + cid[2:], page)
    if page:
        return uploads
    c = next(iter(follows.youtube.account.get("channels", part="snippet,statistics", id=cid).get("items") or []), None)
    if c is None:
        raise ProviderError("YouTube has no channel with that address.")
    s, n = c.get("snippet") or {}, c.get("statistics") or {}
    return {**uploads, "playlists": _playlists(channelId=cid),
            "channel": {"id": cid, "name": str(s.get("title") or cid)[:80], "about": str(s.get("description") or "")[:600],
                        "img": _pic(((s.get("thumbnails") or {}).get("medium") or {}).get("url")),
                        "fans": None if n.get("hiddenSubscriberCount") else _num(n.get("subscriberCount")), "count": _num(n.get("videoCount"))}}


def _streams(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{"id": s["user_login"], "name": str(s.get("user_name") or s["user_login"])[:80], "title": str(s.get("title") or "")[:200], "live": True,
             "game": str(s.get("game_name") or "")[:80], "gid": str(s.get("game_id") or "")[:20], "viewers": _num(s.get("viewer_count")), "since": str(s.get("started_at") or "")[:25]}
            for s in rows if _KIND["tw"].fullmatch(str(s.get("user_login") or ""))]


def _games(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    size = lambda u: re.sub(r"-\d+x\d+(?=\.\w+$)", "-285x380", str(u or "").replace("{width}", "285").replace("{height}", "380"))
    return [{"id": str(g["id"]), "name": str(g.get("name") or "")[:80], "img": _pic(size(g.get("box_art_url")))} for g in rows if str(g.get("id") or "").isdigit()]


def _tw(what: str, **params) -> Dict[str, Any]:
    return follows.twitch.get(what, **{"user_id": None, **params})      # only the follow lists ask about you


def _tw_search(q: str) -> Dict[str, Any]:
    found = [{"id": c["broadcaster_login"], "name": str(c.get("display_name") or "")[:80], "live": c.get("is_live") is True, "game": str(c.get("game_name") or "")[:80],
              "title": str(c.get("title") or "")[:200], "img": _pic(c.get("thumbnail_url")), "since": str(c.get("started_at") or "")[:25]}
             for c in _tw("search/channels", query=q, first=24).get("data") or [] if _KIND["tw"].fullmatch(str(c.get("broadcaster_login") or ""))]
    return {"channels": sorted(found, key=lambda c: not c["live"]), "categories": _games(_tw("search/categories", query=q, first=12).get("data") or [])}


def _tw_channel(login: str) -> Dict[str, Any]:
    name = next((c["name"] for c in home_channels.load()["twitch"] if c["id"] == login), login)
    if not follows.twitch.connected():
        return {"channel": {"id": login, "name": name, "about": "", "img": ""}, "stream": None, "past": [], "clips": []}
    u = next(iter(_tw("users", login=login).get("data") or []), None)
    if u is None:
        raise ProviderError("Twitch has no channel with that name.")
    month = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    size = lambda v: re.sub(r"%?\{width\}x%?\{height\}", "440x248", str(v or ""))
    past = [{"id": str(v["id"]), "title": str(v.get("title") or "")[:200], "at": str(v.get("created_at") or "")[:25], "img": _pic(size(v.get("thumbnail_url"))),
             "secs": follows._seconds("PT" + str(v.get("duration") or "").upper()), "views": _num(v.get("view_count"))}
            for v in _tw("videos", user_id=u["id"], type="archive", first=12).get("data") or [] if _KIND["vod"].fullmatch(str(v.get("id") or ""))]
    clips = [{"id": c["id"], "title": str(c.get("title") or "")[:200], "at": str(c.get("created_at") or "")[:25], "img": _pic(c.get("thumbnail_url")),
              "secs": _num(c.get("duration")), "views": _num(c.get("view_count"))}
             for c in _tw("clips", broadcaster_id=u["id"], first=12, started_at=month).get("data") or [] if _KIND["clip"].fullmatch(str(c.get("id") or ""))]
    return {"channel": {"id": login, "name": str(u.get("display_name") or name)[:80], "about": str(u.get("description") or "")[:600], "img": _pic(u.get("profile_image_url"))},
            "stream": next(iter(_streams(_tw("streams", user_login=login).get("data") or [])), None), "past": past, "clips": clips}


def look(site: str, what: str, q: str = "", i: str = "", page: str = "", live: bool = False) -> Dict[str, Any]:
    """One browsing answer, kept ten minutes. ProviderError says why there is none."""
    account = {"youtube": follows.youtube, "twitch": follows.twitch}.get(site)
    q, page = " ".join(q.split())[:100], page if _NEXT.fullmatch(page or "") else ""
    if account is None:
        raise home_channels.ChannelError("Unknown site.")
    name = "YouTube" if site == "youtube" else "Twitch"
    if not account.connected() and what != "channel":
        raise ProviderError(f"Sign in to {name} to browse it here. Lumi can only read.")
    if what == "channel" and _CHANNEL.fullmatch(f"{site}:{i}"):
        make = (lambda: _yt_channel(i, page)) if site == "youtube" else (lambda: _tw_channel(i))
    elif what == "search" and q:
        make = (lambda: _yt_search(q, live, page)) if site == "youtube" else (lambda: _tw_search(q))
    elif site == "youtube" and what == "playlists":
        make = lambda: {"playlists": _playlists(mine="true")}
    elif site == "youtube" and what == "playlist" and _LIST.fullmatch(i):
        make = lambda: _list_page(i, page)
    elif site == "twitch" and what == "categories":
        make = lambda: {"categories": _games(_tw("games/top", first=36).get("data") or [])}
    elif site == "twitch" and what == "category" and i.isdigit():
        make = lambda: {"streams": _streams(_tw("streams", game_id=i, first=36).get("data") or [])}
    else:
        raise home_channels.ChannelError("Nothing to look for.")
    return _cached((site, what, q.lower(), i, page, live, account.connected()), make)


def register(router, server) -> None:
    """/api/watch: your lists (changes need the CSRF token) and browsing. Logged in, on this PC only."""
    import asyncio
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return None if server._is_local(request) else _json_error(403, "YouTube and Twitch are only shown on this PC.")

    def me(request) -> str:
        return str(server._current_user(request).get("username") or "")

    async def show(request):
        return gate(request) or web.json_response(await asyncio.to_thread(lists, me(request)), headers={"Cache-Control": "no-store"})

    async def browse(request):
        err = gate(request)
        if err:
            return err
        q = request.query
        try:
            got = await asyncio.to_thread(look, q.get("site", ""), q.get("what", ""), q.get("q", ""), q.get("id", ""), q.get("page", ""), q.get("live") == "1")
        except home_channels.ChannelError as e:
            return _json_error(400, str(e))
        except (ProviderError, OSError) as e:
            return _json_error(409, str(e) if isinstance(e, ProviderError) else "The site didn't answer. Try again in a moment.")
        return web.json_response(got, headers={"Cache-Control": "no-store"})

    async def edit(request):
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
        if body.get("do") == "open":                        # in your own Firefox (modules/firefox_links.py)
            from modules import firefox_links
            return web.json_response({"opened": await asyncio.to_thread(firefox_links.open_url, body.get("url"))})
        try:
            return web.json_response(await asyncio.to_thread(change, me(request), str(body.get("do") or ""), body))
        except home_channels.ChannelError as e:
            return _json_error(400, str(e))

    router.add_get("/api/watch", show)
    router.add_get("/api/watch/look", browse)
    router.add_post("/api/watch", edit)
