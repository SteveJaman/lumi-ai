"""The YouTube and Twitch channels on Home: who is live and the newest videos of the channels you add.

Signed in to YouTube or Twitch, your subscriptions and follows come from modules/follows.py. Channels you add by
hand need no key and no sign-in; they come from public pages:
- YouTube: the channel's own video feed (its Videos page when the feed fails, which is often) and its /live page.
- Twitch: a channel's page (its name, once) and its public preview picture, which exists only while it is live.
Only fixed addresses built from a checked channel id or name are fetched. What comes back is shown on the page
as text and never reaches the chat, the tools or memory. Channels: data/tasks/home_channels.json.
"""

from __future__ import annotations

import html
import json
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import quote, unquote, urlparse

STATE = os.path.join("data", "tasks", "home_channels.json")
MAX_CHANNELS = 30
VIDEOS_S, LIVE_S = 900.0, 180.0            # how long an answer is kept
PER_CHANNEL, SHOWN = 3, 24
_ID = re.compile(r"UC[0-9A-Za-z_-]{22}")
_VIDEO = re.compile(r"[0-9A-Za-z_-]{11}")
_LOGIN = re.compile(r"[a-z0-9_]{3,25}")
_NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
_lock = threading.Lock()
_kept: Dict[str, tuple] = {}


class ChannelError(ValueError):
    """Said to the user as it is."""


def _fetch(url: str, follow: bool = True) -> tuple:
    """(status, text) of a public page; at most 3 MB, and never from anywhere but YouTube and Twitch."""
    import requests
    with requests.get(url, timeout=10, allow_redirects=follow, stream=True,
                      headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"}) as r:
        host = (urlparse(r.url).hostname or "").lower()
        if host not in ("www.youtube.com", "www.twitch.tv", "static-cdn.jtvnw.net"):
            return 0, ""
        if not r.headers.get("Content-Type", "").startswith(("text/", "application/")):
            return r.status_code, ""
        return r.status_code, r.raw.read(3_000_000, decode_content=True).decode("utf-8", "replace")


def load() -> Dict[str, Any]:
    try:
        with open(STATE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    out: Dict[str, Any] = {}
    for kind, rule in (("youtube", _ID), ("twitch", _LOGIN)):
        rows = data.get(kind) if isinstance(data, dict) else None
        out[kind] = [{"id": c["id"], "name": str(c.get("name") or c["id"])[:80]} for c in (rows if isinstance(rows, list) else [])
                     if isinstance(c, dict) and rule.fullmatch(str(c.get("id") or ""))][:MAX_CHANNELS]
    out["alerts"] = not (isinstance(data, dict) and data.get("alerts") is False)
    return out


def set_alerts(on: bool) -> None:
    with _lock:
        _save({**load(), "alerts": on is True})


def _save(data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(STATE) or ".", exist_ok=True)
    tmp = f"{STATE}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE)


def _meta(page: str, name: str) -> str:
    """A <meta> value, whatever order its attributes come in."""
    for tag in re.findall(r"<meta\b[^>]*>", page):
        if re.search(rf'(?:property|name)="{re.escape(name)}"', tag):
            m = re.search(r'content="([^"]*)"', tag)
            return html.unescape(m.group(1)).strip() if m else ""
    return ""


def _canonical(page: str) -> str:
    m = re.search(r'<link[^>]*rel="canonical"[^>]*href="([^"]*)"', page)
    return html.unescape(m.group(1)) if m else ""


def _youtube_channel(text: str) -> Dict[str, str]:
    t = unquote(text.strip())
    if re.search(r"youtu\.be/|/(watch|shorts|live/|playlist)", t):
        raise ChannelError("That's a video. Paste the channel's link or its @name.")
    t = re.sub(r"^(https?://)?((www|m)\.)?youtube\.com/", "", t).split("?")[0].strip("/")
    m = re.match(r"(?:channel/)?(UC[0-9A-Za-z_-]{22})(?:/|$)", t)
    if m:
        path = f"channel/{m.group(1)}"
    else:
        m = re.match(r"(c/|user/|@)?([\w.\-·]{2,60})(?:/|$)", t)
        if not m:
            raise ChannelError("Paste a YouTube channel link or an @name.")
        path = f"{m.group(1) or '@'}{quote(m.group(2))}"
    try:
        status, page = _fetch(f"https://www.youtube.com/{path}")
    except Exception:
        raise ChannelError("YouTube didn't answer. Try again in a moment.")
    found = _ID.search(_canonical(page))
    if status == 404 or (status == 200 and not found):
        raise ChannelError("YouTube has no channel with that name.")
    if not found:
        raise ChannelError("YouTube didn't answer. Try again in a moment.")
    return {"id": found.group(0), "name": _meta(page, "og:title")[:80] or found.group(0)}


def _twitch_channel(text: str) -> Dict[str, str]:
    t = re.sub(r"^(https?://)?((www|m)\.)?twitch\.tv/", "", text.strip(), flags=re.I).lstrip("@").split("?")[0].split("/")[0]
    if not _LOGIN.fullmatch(t.lower()):
        raise ChannelError("Paste a Twitch channel link or its name.")
    try:
        status, page = _fetch(f"https://www.twitch.tv/{t.lower()}")
    except Exception:
        status, page = 0, ""
    if status != 200:
        raise ChannelError("Twitch didn't answer. Try again in a moment.")
    title = _meta(page, "og:title")                  # "Name - Twitch", "Name - Live on Twitch"; just "Twitch" for nobody
    if title in ("", "Twitch"):
        raise ChannelError("Twitch has no channel with that name.")
    return {"id": t.lower(), "name": re.sub(r" - (Live on )?Twitch$", "", title)[:80]}


def add(kind: str, text: str) -> None:
    make = {"youtube": _youtube_channel, "twitch": _twitch_channel}.get(kind)
    if make is None:
        raise ChannelError("Unknown site.")
    if not str(text or "").strip():
        raise ChannelError("Paste a channel link or its name.")
    if len(load()[kind]) >= MAX_CHANNELS:
        raise ChannelError(f"That's the most channels Home keeps ({MAX_CHANNELS}). Remove one first.")
    new = make(str(text)[:300])                      # may ask YouTube: outside the lock
    with _lock:
        data = load()
        if any(c["id"] == new["id"] for c in data[kind]):
            raise ChannelError(f"{new['name']} is already here.")
        data[kind].append(new)
        _save(data)


def remove(kind: str, channel: str) -> None:
    with _lock:
        data = load()
        if kind not in ("youtube", "twitch"):
            raise ChannelError("Unknown site.")
        data[kind] = [c for c in data[kind] if c["id"] != channel]
        _save(data)


def _cached(key: str, seconds: float, make: Callable[[], Any]) -> Any:
    """What make() found, kept for a while. If it fails, the last answer; None if there never was one."""
    hit = _kept.get(key)
    if hit and time.time() - hit[0] < seconds:
        return hit[1]
    try:
        value = make()
    except Exception:
        value = hit[1] if hit else None
        seconds_left = 30.0                          # ask again soon, but not on every look
        _kept[key] = (time.time() - seconds + seconds_left, value)
        return value
    _kept[key] = (time.time(), value)
    return value


def _from_feed(cid: str) -> List[Dict[str, Any]]:
    status, text = _fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}")
    if status != 200 or "<!DOCTYPE" in text[:500].upper():
        raise OSError("no feed")
    out = []
    for e in ET.fromstring(text).findall("a:entry", _NS):
        vid = e.findtext("yt:videoId", "", _NS)
        link = e.find("a:link", _NS)
        if _VIDEO.fullmatch(vid):
            out.append({"id": vid, "title": e.findtext("a:title", "", _NS)[:200], "at": e.findtext("a:published", "", _NS)[:25],
                        "short": "/shorts/" in (link.get("href", "") if link is not None else "")})
    return [v for v in out if not v["short"]] or out


def _all(node: Any, key: str):
    """Every value under `key`, anywhere in a page's data."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                yield v
            else:
                yield from _all(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _all(v, key)


def _since(label: str) -> str:
    """'9 days ago' as a time, near enough to sort and show; "" if it says something else."""
    m = re.search(r"(\d+) (second|minute|hour|day|week|month|year)s? ago", label)
    if not m:
        return ""
    unit = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800, "month": 2629800, "year": 31557600}[m.group(2)]
    return datetime.fromtimestamp(max(0, time.time() - int(m.group(1)) * unit), timezone.utc).isoformat(timespec="seconds")


def _from_page(cid: str) -> List[Dict[str, Any]]:
    status, page = _fetch(f"https://www.youtube.com/channel/{cid}/videos")
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)
    if status != 200 or not m:
        raise OSError("no page")
    out = []
    for v in _all(json.loads(m.group(1)), "lockupViewModel"):
        vid = str(v.get("contentId") or "") if isinstance(v, dict) else ""
        about = next(_all(v, "lockupMetadataViewModel"), None)
        if not _VIDEO.fullmatch(vid) or not isinstance(about, dict):
            continue
        labels = [str(x) for x in _all(about, "accessibilityLabel")] + [str(x) for x in _all(about, "content")]
        title = about.get("title")
        out.append({"id": vid, "title": str(title.get("content") if isinstance(title, dict) else "")[:200],
                    "at": next((t for t in map(_since, labels) if t), ""), "short": False})
    return out


def _all_videos(cid: str) -> List[Dict[str, Any]]:
    """A channel's newest videos: its feed (exact times), else its Videos page. The feed often answers 503."""
    try:
        return _from_feed(cid)
    except Exception:
        return _from_page(cid)


def _videos(cid: str) -> List[Dict[str, Any]]:
    return _all_videos(cid)[:PER_CHANNEL]


def _youtube_live(cid: str) -> Optional[Dict[str, Any]]:
    status, page = _fetch(f"https://www.youtube.com/channel/{cid}/live")
    if status != 200:
        raise OSError("no page")
    m = re.search(r"/watch\?v=([0-9A-Za-z_-]{11})$", _canonical(page))
    # a stream that is only planned has the link too; the page comes in two versions, one without isLiveNow
    if not m or not ('"isLiveNow":true' in page or ('"isLive":true' in page and "LIVE_STREAM_OFFLINE" not in page)):
        return None
    return {"id": m.group(1), "title": (_meta(page, "og:title") or _meta(page, "title"))[:200] or "Live now", "at": "", "short": False}


def _twitch_live(login: str) -> bool:
    status, _ = _fetch(f"https://static-cdn.jtvnw.net/previews-ttv/live_user_{login}-440x248.jpg", False)
    if status not in (200, 301, 302, 404):
        raise OSError("no answer")
    return status == 200


def snapshot(shown: int = SHOWN) -> Dict[str, Any]:
    """Your channels with what's live and new. Channels that didn't answer are named in `quiet`."""
    from modules import follows
    data = load()
    mine = {"youtube": follows.youtube, "twitch": follows.twitch}
    known = {}
    for site, account in mine.items():
        account.refresh()
        known[site] = {c["id"] for c in account.status()["following"]}
        data[site] = [c for c in data[site] if c["id"] not in known[site]]      # you follow it: no need to ask twice
    jobs: Dict[tuple, Any] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for c in data["youtube"]:
            jobs["v", c["id"]] = pool.submit(_cached, f"v:{c['id']}", VIDEOS_S, lambda i=c["id"]: _videos(i))
            jobs["l", c["id"]] = pool.submit(_cached, f"l:{c['id']}", LIVE_S, lambda i=c["id"]: _youtube_live(i))
        for c in data["twitch"]:
            jobs["t", c["id"]] = pool.submit(_cached, f"t:{c['id']}", LIVE_S, lambda i=c["id"]: _twitch_live(i))
    got = {k: j.result() for k, j in jobs.items()}
    live, videos, quiet = [], [], []
    for c in data["youtube"]:
        now, new = got["l", c["id"]], got["v", c["id"]]
        if new is None:
            quiet.append(c["name"])
        if now:
            live.append({**now, "channel": c["name"], "cid": c["id"], "live": True})
        videos += [{**v, "channel": c["name"], "cid": c["id"], "live": False} for v in new or [] if not now or v["id"] != now["id"]]
    if known["youtube"]:
        live += [v for v in mine["youtube"].videos if v["live"]]
        videos += [v for v in mine["youtube"].videos if not v["live"]]
    videos.sort(key=lambda v: v["at"], reverse=True)
    channels = [{**c, "live": got["t", c["id"]]} for c in data["twitch"]]
    streams = sorted(mine["twitch"].live if known["twitch"] else [], key=lambda s: -s["viewers"])
    quiet_t = [c["name"] for c in channels if c["live"] is None]
    return {"youtube": {"channels": data["youtube"], "videos": (live + videos)[:max(shown, len(live))], "quiet": quiet},
            "alerts": data["alerts"], "accounts": {site: a.status() for site, a in mine.items()},
            "twitch": {"streams": streams, "channels": sorted(channels, key=lambda c: not c["live"]), "quiet": quiet_t}}


def register(router, server) -> None:
    """/api/home/channels: logged in, on this PC only; changes need the CSRF token."""
    import asyncio
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return None if server._is_local(request) else _json_error(403, "Your channels are only shown on this PC.")

    async def answer(shown=SHOWN):
        return web.json_response(await asyncio.to_thread(snapshot, shown), headers={"Cache-Control": "no-store"})

    async def show(request):
        return gate(request) or await answer(100 if request.query.get("all") == "1" else SHOWN)

    async def change(request):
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
        from modules import follows, watch
        site, channel, do = str(body.get("site") or ""), str(body.get("channel") or ""), str(body.get("do") or "")
        account = {"youtube": follows.youtube, "twitch": follows.twitch}.get(site)
        try:
            if do in ("add", "remove"):
                await asyncio.to_thread(add if do == "add" else remove, site, channel)
            elif do == "alerts":
                await asyncio.to_thread(set_alerts, body.get("on"))
            elif do == "sync" and account:
                await asyncio.to_thread(account.refresh, True)
            elif do == "sign_out" and account:
                await asyncio.to_thread((account.account if site == "youtube" else account).disconnect)
                account.clear()
                watch.clear()
            elif do == "client" and site == "twitch":
                await asyncio.to_thread(account.set_client, channel)
            elif do == "sign_in" and site == "twitch":
                return web.json_response(await asyncio.to_thread(account.begin, body.get("act") is True))
            elif do == "sign_in" and site == "youtube":
                if (urlparse(f"//{request.host}").hostname or "") not in ("127.0.0.1", "localhost", "::1"):
                    return _json_error(403, "Sign in from the PC that runs Lumi, at 127.0.0.1:5000.")
                back = f"http://{request.host}/api/home/youtube/callback"
                from modules import firefox_links
                url = await asyncio.to_thread(account.account.begin, back, body.get("likes") is True)
                if await asyncio.to_thread(firefox_links.open_url, url, True):
                    return web.json_response({"opened": True})
                return web.json_response({"url": url})
            else:
                return _json_error(400, "Unknown action.")
        except (ChannelError, follows.ProviderError) as e:
            return _json_error(400, str(e))
        return await answer()

    async def signed_in(request):
        """Google sends the browser back here with ?code=&state=; the state must be one a sign-in here made."""
        from modules import follows, watch

        def page(title, message, status=200):
            return web.Response(status=status, content_type="text/html", headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
                                text=f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title><body style='font:16px system-ui;"
                                     f"max-width:32rem;margin:4rem auto;padding:0 1rem'><h2>{html.escape(title)}</h2><p>{html.escape(message)}</p>")
        if gate(request):
            return page("Sign in to Lumi first", f"This browser isn't signed in to Lumi yet. Open http://{request.host} in a new tab here, sign in, "
                        "then come back and reload this page.", 401)
        q = request.query
        if q.get("error") or not q.get("code") or not q.get("state"):
            return page("YouTube isn't connected", "The Google sign-in was cancelled. Nothing changed.", 400)
        try:
            info = await asyncio.to_thread(follows.youtube.account.finish, q["state"], q["code"])
        except follows.ProviderError as e:
            return page("Couldn't connect YouTube", str(e), 400)
        if not any(str(g).endswith("youtube.readonly") for g in info["granted"]):
            await asyncio.to_thread(follows.youtube.account.disconnect)
            return page("YouTube isn't connected", "The YouTube permission was left unticked. Sign in again and tick it.", 400)
        follows.youtube.clear()
        watch.clear()
        if follows.WRITE in info["granted"]:
            return page("YouTube connected", "Likes and comments work in Lumi now. You can close this tab.")
        return page("YouTube connected", "Your subscriptions are on Lumi's Home page now. You can close this tab.")

    router.add_get("/api/home/channels", show)
    router.add_post("/api/home/channels", change)
    router.add_get("/api/home/youtube/callback", signed_in)
