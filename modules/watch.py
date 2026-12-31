"""The YouTube and Twitch pages: Discover, search, channels, playlists and categories, and your own lists.

Discover is made here from what the APIs still offer, not from the sites' own recommendations (they share none):
channels featured by the ones you follow, what is popular by topic and country, your own topics, and on Twitch the
categories your channels stream, minus the channels you already follow.

Browsing asks the sites' official APIs through the two read-only sign-ins Home already has (modules/follows.py);
nothing on either account is changed, except by your own click once you allowed it: your like or dislike
on a video, a Twitch clip, and a Twitch chat message you typed. Without a sign-in, a YouTube channel still opens from
its public feed. Your lists (pinned, muted and grouped channels, up next, saved, continue watching) are Lumi's own:
data/tasks/watch.json, one part per Lumi account, this PC only. Continue watching is off until you turn it on and
holds only what played in Lumi. Titles are shown as text and never reach the chat, the tools or memory.
"""

from __future__ import annotations

import base64
import json
import os
import random
import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, quote, unquote, urlsplit
from typing import Any, Callable, Dict, List

from modules import follows, home_channels
from modules.workspace_hub import ProviderError

STATE = os.path.join("data", "tasks", "watch.json")
KEEP_S = 600.0
NOW_S = 50.0                              # what plays: asked once a minute while its page is open
SEARCHES_A_DAY = 90                       # Google allows 100 a day, counted apart from everything else (2026-06)
SUGGEST_S = 12 * 3600.0                   # channels your channels feature: about 90 requests, twice a day at most
TOPICS, CATS = 30, 60
MARKS, QUEUE, SAVED, SEEN = 500, 100, 300, 60
_KIND = {"yt": re.compile(r"[0-9A-Za-z_-]{11}"), "tw": re.compile(r"[a-z0-9_]{1,25}"),
         "vod": re.compile(r"\d{5,15}"), "clip": re.compile(r"[0-9A-Za-z_-]{5,120}")}
_TOKEN = re.compile(r"[0-9A-Za-z_=-]{20,4000}")
_TOP = re.compile(rb"((?:\x72|\x82\x01)\x0c\x08)\x04")      # where the token says "Top chat"
_CHANNEL = re.compile(r"youtube:UC[0-9A-Za-z_-]{22}|twitch:[a-z0-9_]{1,25}")
_LIST = re.compile(r"[0-9A-Za-z_-]{12,64}")
_NEXT = re.compile(r"[0-9A-Za-z_=-]{1,400}")
_DAYS = {"day": 1, "week": 7, "month": 30, "quarter": 90, "year": 365}
_FILTERS = {"lang": re.compile(r"[a-z]{2}"), "region": re.compile(r"[A-Z]{2}"), "when": re.compile("day|week|month|year"),
            "sort": re.compile("date|viewCount"), "length": re.compile("medium|long")}
SECTIONS = {"10": "music", "20": "gaming", "28": "science and technology", "27": "learning", "1": "film and animation", "23": "comedy",
            "24": "entertainment", "26": "how to", "17": "sports", "25": "news", "19": "travel", "15": "animals", "2": "cars"}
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
            "cid": cid if _CHANNEL.fullmatch(cid) else "", "secs": _num(d.get("secs")), "embed": d.get("embed") is not False,
            **({"page": "holodex"} if kind == "yt" and d.get("page") == "holodex" else {})}      # opened from Holodex: listed there, not under YouTube


def platform(item: Dict[str, Any]) -> str:
    """The Watch page an item belongs to."""
    return item.get("page") or ("youtube" if item["kind"] == "yt" else "twitch")


def _seconds(t: str) -> int:
    """A link's start time: 90, 90s or 1h2m3s."""
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?", t or "")
    return _num(sum(int(v or 0) * s for v, s in zip(m.groups(), (3600, 60, 1)))) if m else 0


def quick(link: str) -> Dict[str, Any]:
    """A pasted video, stream, VOD or clip link as something Lumi can play or keep, with its start time."""
    link = str(link or "").strip()[:500]
    u = urlsplit(link if "//" in link else f"https://{link}")
    host = (u.hostname or "").lower()
    for prefix in ("www.", "m.", "music."):
        host = host.removeprefix(prefix)
    path, q = [p for p in u.path.split("/") if p], parse_qs(u.query)
    kind, i, page = "", "", ""
    if u.scheme in ("http", "https"):
        if host == "youtu.be" and path:
            kind, i = "yt", path[0]
        elif host == "youtube.com":
            if path == ["watch"]:
                kind, i = "yt", (q.get("v") or [""])[0]
            elif len(path) == 2 and path[0] in ("shorts", "live", "embed"):
                kind, i = "yt", path[1]
        elif host == "holodex.net" and len(path) == 2 and path[0] == "watch":
            kind, i, page = "yt", path[1], "holodex"
        elif host == "clips.twitch.tv" and path:
            kind, i = "clip", path[0]
        elif host == "twitch.tv" and path:
            if len(path) == 2 and path[0] == "videos":
                kind, i = "vod", path[1]
            elif len(path) == 3 and path[1] == "clip":
                kind, i = "clip", path[2]
            elif len(path) == 1:
                kind, i = "tw", path[0].lower()
    if kind not in _KIND or not _KIND[kind].fullmatch(i):
        raise home_channels.ChannelError("Paste a YouTube, Twitch or Holodex link to one video, stream or clip.")
    item = {"kind": kind, "id": i, "title": i, "who": i if kind == "tw" else "", "page": page}
    if kind == "yt":          # the title and channel, from YouTube's public oEmbed (no key, no sign-in)
        status, text = home_channels._fetch("https://www.youtube.com/oembed?format=json&url=" + quote(f"https://www.youtube.com/watch?v={i}", safe=""))
        if status == 404:
            raise home_channels.ChannelError("YouTube doesn't have that video.")
        try:
            got = json.loads(text) if status == 200 else {}
        except ValueError:
            got = {}
        item.update(title=got.get("title") or i, who=got.get("author_name") or "", embed=status not in (401, 403))
    at = (q.get("t") or q.get("start") or [""])[0]
    return {"item": _item(item), "at": _seconds(at), "url": link}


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
    topics = [" ".join(t.split())[:60] for t in (d.get("topics") if isinstance(d.get("topics"), list) else []) if isinstance(t, str) and t.strip()]
    cats = [{"id": str(c["id"]), "name": str(c.get("name") or "")[:80], "img": _pic(c.get("img"))}
            for c in (d.get("cats") if isinstance(d.get("cats"), list) else []) if isinstance(c, dict) and re.fullmatch(r"\d{1,12}", str(c.get("id") or ""))]
    return {"topics": topics[:TOPICS], "cats": cats[:CATS], "pins": marks("pins"), "mutes": marks("mutes"), "queue": rows("queue"), "saved": rows("saved"), "seen": rows("seen"),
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
        elif do == "topic":
            t = " ".join(str(body.get("topic") or "").split())[:60]
            if not t:
                raise home_channels.ChannelError("Type a topic first.")
            d["topics"] = [x for x in d["topics"] if x.lower() != t.lower()] + ([t] if body.get("on") is True else [])
            if len(d["topics"]) > TOPICS:
                raise home_channels.ChannelError(f"That's the most topics Lumi keeps ({TOPICS}).")
        elif do == "cat":
            i = str(body.get("id") or "")
            if not re.fullmatch(r"\d{1,12}", i):
                raise home_channels.ChannelError("Unknown category.")
            on = [{"id": i, "name": str(body.get("name") or i)[:80], "img": _pic(body.get("img"))}] if body.get("on") is True else []
            d["cats"] = [c for c in d["cats"] if c["id"] != i] + on
            if len(d["cats"]) > CATS:
                raise home_channels.ChannelError(f"That's the most categories Lumi pins ({CATS}).")
        elif do == "clear" and body.get("list") in ("queue", "seen"):
            only = str(body.get("site") or "")                  # one platform's part of the list; none: all of it
            d[body["list"]] = [x for x in d[body["list"]] if only and platform(x) != only]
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


def _cached(key: tuple, make: Callable[[], Any], keep: float = KEEP_S) -> Any:
    hit = _kept.get(key)
    if hit and time.time() - hit[0] < keep:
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


def _since(when: str) -> str:
    """A start for the API, on the hour so a second look is the same question."""
    return (datetime.now(timezone.utc) - timedelta(days=_DAYS[when])).strftime("%Y-%m-%dT%H:00:00Z")


def _yt_search(q: str, live: bool, page: str, f: Dict[str, str]) -> Dict[str, Any]:
    _search_allowed()
    narrow = {**({"eventType": "live"} if live else {}), **({"order": f["sort"]} if f.get("sort") else {}), **({"regionCode": f["region"]} if f.get("region") else {}),
              **({"publishedAfter": _since(f["when"])} if f.get("when") and not live else {}), **({"videoDuration": f["length"]} if f.get("length") and not live else {})}
    only = live or f.get("sort") or f.get("when") or f.get("length")
    got = follows.youtube.account.get("search", part="snippet", q=q, maxResults=24, type="video" if only else "video,channel",
                                      **({"relevanceLanguage": f["lang"]} if f.get("lang") else {}), **narrow, **({"pageToken": page} if page else {}))
    channels, ids = [], []
    for i in got.get("items") or []:
        w, s = i.get("id") or {}, i.get("snippet") or {}
        if w.get("videoId"):
            ids.append(str(w["videoId"]))
        elif _CHANNEL.fullmatch(f"youtube:{w.get('channelId')}"):
            channels.append({"id": w["channelId"], "name": str(s.get("title") or "")[:80], "about": str(s.get("description") or "")[:200],
                             "img": _pic(((s.get("thumbnails") or {}).get("default") or {}).get("url"))})
    return {"videos": _videos(ids), "channels": channels, "next": got.get("nextPageToken") or ""}


def _watchable(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Without Shorts and premieres that haven't started."""
    return [v for v in rows if v["live"] or (v["secs"] > 60 and not v["soon"] and "#shorts" not in v["title"].lower())]


def _yt_popular(section: str, page: str, f: Dict[str, str]) -> Dict[str, Any]:
    """YouTube's popular chart for a country, whole or one section; a section without a chart becomes a search."""
    videos, first = [], not page
    for _ in range(4):                                       # Shorts fill much of some charts
        try:
            got = follows.youtube.account.get("videos", part="id", chart="mostPopular", regionCode=f.get("region") or "US", maxResults=50,
                                              **({"videoCategoryId": section} if section else {}), **({"pageToken": page} if page else {}))
        except follows.NotConnected:
            raise
        except ProviderError:
            if not (first and section):
                raise
            got = {}
        videos += _watchable(_videos([str(v.get("id") or "") for v in got.get("items") or []]))
        page = got.get("nextPageToken") or ""
        if not page or len(videos) >= 24:
            break
    if len(videos) < 6 and first and section:                # some sections have next to no chart
        have = {v["id"] for v in videos}
        videos += [v for v in _watchable(_yt_search(SECTIONS[section], False, "", {**f, "when": "month"})["videos"]) if v["id"] not in have]
        page = ""
    return {"videos": videos, "next": page}


def _yt_suggested() -> Dict[str, Any]:
    """Channels that the ones you follow feature on their own page and you don't follow, with each one's newest video."""
    yt = follows.youtube
    if not yt.subs:
        yt.refresh()
    subs = list(yt.subs)
    if not subs:
        return {"channels": [], "videos": []}
    pick, rest = subs[:20], subs[20:]                         # the ones you watch most, and others that change by the day
    pick += random.Random(datetime.now().strftime("%Y%m%d")).sample(rest, min(40, len(rest)))
    failed: List[ProviderError] = []

    def ask(what: str, **params) -> List[Dict[str, Any]]:
        try:
            return yt.account.get(what, **params).get("items") or []
        except ProviderError as e:                            # one closed channel doesn't spoil the rest
            failed.append(e)
            return []

    def features(sub) -> List[str]:
        return list(dict.fromkeys(c for s in ask("channelSections", part="contentDetails", channelId=sub["id"]) for c in (s.get("contentDetails") or {}).get("channels") or []))
    mine, by = {s["id"] for s in subs}, {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for sub, found in zip(pick, pool.map(features, pick)):
            for c in found:
                if c not in mine and _CHANNEL.fullmatch(f"youtube:{c}"):
                    by.setdefault(c, []).append(sub["name"])
        if len(failed) == len(pick):
            raise failed[0]
        best = sorted(by, key=lambda c: -len(by[c]))[:40]     # equal ones keep the order of what you watch most
        about = {c.get("id"): c for c in (ask("channels", part="snippet,statistics", id=",".join(best), maxResults=50) if best else [])}
        channels = []
        for c in best:
            s, n = (about.get(c) or {}).get("snippet") or {}, (about.get(c) or {}).get("statistics") or {}
            if s and _num(n.get("videoCount")):
                channels.append({"id": c, "name": str(s.get("title") or c)[:80], "by": by[c][:3], "more": max(0, len(by[c]) - 3),
                                 "img": _pic(((s.get("thumbnails") or {}).get("default") or {}).get("url")),
                                 "fans": None if n.get("hiddenSubscriberCount") else _num(n.get("subscriberCount"))})
        newest = pool.map(lambda c: ask("playlistItems", part="contentDetails", playlistId="UU" + c["id"][2:], maxResults=3), channels[:30])
        ids = [str((i.get("contentDetails") or {}).get("videoId") or "") for items in newest for i in items]
    videos, seen, recent = [], set(), _since("quarter")       # a channel that stopped is still worth a visit, not "new"
    for v in _watchable([v for n in range(0, len(ids), 50) for v in _videos(ids[n:n + 50])]):
        if v["cid"] not in seen and v["at"] >= recent:                              # one each, so no channel fills the row
            seen.add(v["cid"])
            videos.append(v)
    return {"channels": channels, "videos": sorted(videos, key=lambda v: (v["live"], v["at"]), reverse=True)}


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
             "game": str(s.get("game_name") or "")[:80], "gid": str(s.get("game_id") or "")[:20], "viewers": _num(s.get("viewer_count")), "since": str(s.get("started_at") or "")[:25],
             "tags": [str(t)[:30] for t in (s.get("tags") if isinstance(s.get("tags"), list) else [])[:10]]}
            for s in rows if _KIND["tw"].fullmatch(str(s.get("user_login") or ""))]


def _games(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    size = lambda u: re.sub(r"-\d+x\d+(?=\.\w+$)", "-285x380", str(u or "").replace("{width}", "285").replace("{height}", "380"))
    return [{"id": str(g["id"]), "name": str(g.get("name") or "")[:80], "img": _pic(size(g.get("box_art_url")))} for g in rows if str(g.get("id") or "").isdigit()]


def _tw(what: str, **params) -> Dict[str, Any]:
    return follows.twitch.get(what, **{"user_id": None, **params})      # only the follow lists ask about you


def _more(got: Dict[str, Any]) -> str:
    c = str((got.get("pagination") or {}).get("cursor") or "")
    return c if _NEXT.fullmatch(c) else ""


def _size(url: Any) -> str:
    return re.sub(r"%?\{width\}x%?\{height\}", "440x248", str(url or ""))


def _clips(rows: List[Dict[str, Any]], names: Dict[str, str]) -> List[Dict[str, Any]]:
    return [{"id": c["id"], "title": str(c.get("title") or "")[:200], "at": str(c.get("created_at") or "")[:25], "img": _pic(c.get("thumbnail_url")),
             "secs": _num(c.get("duration")), "views": _num(c.get("view_count")), "who": str(c.get("broadcaster_name") or "")[:80],
             "login": names.get(str(c.get("broadcaster_id")), "")} for c in rows if _KIND["clip"].fullmatch(str(c.get("id") or ""))]


def _tw_streams(gid: str, page: str, f: Dict[str, str], first: int = 36) -> Dict[str, Any]:
    got = _tw("streams", first=first, **({"game_id": gid} if gid else {}), **({"language": f["lang"]} if f.get("lang") else {}), **({"after": page} if page else {}))
    return {"streams": _streams(got.get("data") or []), "next": _more(got)}


def _tw_clips(gid: str, page: str, f: Dict[str, str], first: int = 50) -> Dict[str, Any]:
    rows, since = [], _since(f.get("when") or "week")
    for _ in range(4 if f.get("lang") else 1):                # Twitch can't filter clips by language, so look further
        got = _tw("clips", game_id=gid, first=first, started_at=since, **({"after": page} if page else {}))
        rows += [c for c in got.get("data") or [] if not f.get("lang") or str(c.get("language") or "")[:2] == f["lang"]]
        page = _more(got)
        if not page or len(rows) >= 12:
            break
    ids = sorted({str(c.get("broadcaster_id")) for c in rows if str(c.get("broadcaster_id") or "").isdigit()})
    names = {str(u.get("id")): str(u["login"]) for u in (_tw("users", id=ids[:100]).get("data") or [] if ids else []) if _KIND["tw"].fullmatch(str(u.get("login") or ""))}
    return {"clips": _clips(rows, names), "next": page}


def _tw_past(gid: str, f: Dict[str, str]) -> Dict[str, Any]:
    got = _tw("videos", game_id=gid, first=36, type="archive", sort="views", period=f.get("when") if f.get("when") in ("day", "week", "month") else "week",
              **({"language": f["lang"]} if f.get("lang") else {}))
    return {"past": [{"id": str(v["id"]), "title": str(v.get("title") or "")[:200], "at": str(v.get("created_at") or "")[:25], "img": _pic(_size(v.get("thumbnail_url"))),
                      "secs": follows._seconds("PT" + str(v.get("duration") or "").upper()), "views": _num(v.get("view_count")),
                      "who": str(v.get("user_name") or "")[:80], "login": str(v.get("user_login") or "") if _KIND["tw"].fullmatch(str(v.get("user_login") or "")) else ""}
                     for v in got.get("data") or [] if _KIND["vod"].fullmatch(str(v.get("id") or ""))], "next": ""}


def _tw_for_you(pinned: List[str], f: Dict[str, str]) -> Dict[str, Any]:
    """Live channels you don't follow, in the categories you pinned and the ones your channels stream most."""
    followed = follows.twitch.get("channels/followed").get("data") or []
    ids = [str(c["broadcaster_id"]) for c in followed if str(c.get("broadcaster_id") or "").isdigit()][:100]
    known = {str(c.get("broadcaster_login")) for c in followed} | {c["id"] for c in follows.twitch.following}
    count = Counter(str(c.get("game_id")) for c in (_tw("channels", broadcaster_id=ids).get("data") or [] if ids else []) if str(c.get("game_id") or "").isdigit())
    want = list(dict.fromkeys(pinned + [g for g, _ in count.most_common(6)]))[:6]
    if not want:
        return {"groups": [], "clips": []}
    games = {g["id"]: g for g in _games(_tw("games", id=want).get("data") or [])}
    want = [g for g in want if g in games]
    with ThreadPoolExecutor(max_workers=4) as pool:
        live = list(pool.map(lambda g: _tw_streams(g, "", f, 30)["streams"], want))
        clips = [c for part in pool.map(lambda g: _tw_clips(g, "", {**f, "when": "day"}, 20)["clips"][:6], want[:4]) for c in part]
    groups, shown = [], set(known)
    for g, streams in zip(want, live):
        new = [s for s in streams if s["id"] not in shown][:8]
        shown |= {s["id"] for s in new}
        if new:
            groups.append({**games[g], "yours": count.get(g, 0), "pinned": g in pinned, "streams": new})
    return {"groups": groups, "clips": sorted(clips, key=lambda c: -c["views"])[:12]}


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
    past = [{"id": str(v["id"]), "title": str(v.get("title") or "")[:200], "at": str(v.get("created_at") or "")[:25], "img": _pic(_size(v.get("thumbnail_url"))),
             "secs": follows._seconds("PT" + str(v.get("duration") or "").upper()), "views": _num(v.get("view_count"))}
            for v in _tw("videos", user_id=u["id"], type="archive", first=12).get("data") or [] if _KIND["vod"].fullmatch(str(v.get("id") or ""))]
    clips = [{"id": c["id"], "title": str(c.get("title") or "")[:200], "at": str(c.get("created_at") or "")[:25], "img": _pic(c.get("thumbnail_url")),
              "secs": _num(c.get("duration")), "views": _num(c.get("view_count"))}
             for c in _tw("clips", broadcaster_id=u["id"], first=12, started_at=month).get("data") or [] if _KIND["clip"].fullmatch(str(c.get("id") or ""))]
    return {"channel": {"id": login, "name": str(u.get("display_name") or name)[:80], "about": str(u.get("description") or "")[:600], "img": _pic(u.get("profile_image_url"))},
            "stream": next(iter(_streams(_tw("streams", user_login=login).get("data") or [])), None), "past": past, "clips": clips}


def look(site: str, what: str, q: str = "", i: str = "", page: str = "", live: bool = False, **asked: str) -> Dict[str, Any]:
    """One browsing answer, kept ten minutes. `asked` narrows it (_FILTERS). ProviderError says why there is none."""
    f, keep = {k: v for k, v in sorted(asked.items()) if k in _FILTERS and _FILTERS[k].fullmatch(str(v or ""))}, KEEP_S
    account = {"youtube": follows.youtube, "twitch": follows.twitch}.get(site)
    q, page = " ".join(q.split())[:100], page if _NEXT.fullmatch(page or "") else ""
    if account is None:
        raise home_channels.ChannelError("Unknown site.")
    if site == "youtube" and what == "chat" and _KIND["yt"].fullmatch(i):      # a public page: no sign-in needed
        return _cached(("chat", i), lambda: _yt_chat(i))
    name = "YouTube" if site == "youtube" else "Twitch"
    if not account.connected() and what != "channel":
        raise ProviderError(f"Sign in to {name} to browse it here. Lumi can only read.")
    if what == "channel" and _CHANNEL.fullmatch(f"{site}:{i}"):
        make = (lambda: _yt_channel(i, page)) if site == "youtube" else (lambda: _tw_channel(i))
    elif what == "search" and q:
        make = (lambda: _yt_search(q, live, page, f)) if site == "youtube" else (lambda: _tw_search(q))
    elif site == "youtube" and what == "popular" and (not i or i in SECTIONS):
        make = lambda: _yt_popular(i, page, f)
    elif site == "youtube" and what == "suggested":
        make, keep = _yt_suggested, SUGGEST_S
    elif site == "twitch" and what == "foryou" and re.fullmatch(r"(\d{1,12}(,\d{1,12}){0,5})?", i):
        make = lambda: _tw_for_you([g for g in i.split(",") if g], f)
    elif site == "twitch" and what == "streams":
        make = lambda: _tw_streams("", page, f)
    elif site == "twitch" and what == "clips" and i.isdigit():
        make = lambda: _tw_clips(i, page, f)
    elif site == "twitch" and what == "past" and i.isdigit():
        make = lambda: _tw_past(i, f)
    elif site == "youtube" and what == "playlists":
        make = lambda: {"playlists": _playlists(mine="true")}
    elif site == "youtube" and what == "playlist" and _LIST.fullmatch(i):
        make = lambda: _list_page(i, page)
    elif site == "twitch" and what == "categories":
        make = lambda: (lambda got: {"categories": _games(got.get("data") or []), "next": _more(got)})(_tw("games/top", first=48, **({"after": page} if page else {})))
    elif site == "twitch" and what == "category" and i.isdigit():
        make = lambda: _tw_streams(i, page, f)
    else:
        raise home_channels.ChannelError("Nothing to look for.")
    return _cached((site, what, q.lower(), i, page, live, tuple(f.items()), account.connected()), make, keep)


def _yt_chat(i: str) -> Dict[str, Any]:
    """YouTube's chat frame for this video, on "Live chat" (every message) instead of its usual "Top chat", and whether it is a past
    stream's replay. Both come from the token on the video's public page. {} when there is no chat."""
    status, text = home_channels._fetch(f"https://www.youtube.com/watch?v={i}")
    at = text.find('"liveChatRenderer":') if status == 200 else -1
    if at < 0:
        return {}
    try:
        chat = json.JSONDecoder().raw_decode(text, at + len('"liveChatRenderer":'))[0]
        token = unquote(str(chat["continuations"][0]["reloadContinuationData"]["continuation"]))
    except (ValueError, KeyError, IndexError, TypeError):
        return {}
    return {"token": _every_message(token), "replay": chat.get("isReplay") is True} if _TOKEN.fullmatch(token) else {}


def _every_message(token: str) -> str:
    """The token names which chat to show in one byte (4: Top chat, 1: Live chat). A token made another way is left as it is."""
    try:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
    except ValueError:
        return token
    new, found = _TOP.subn(lambda m: m.group(1) + b"\x01", raw)
    return base64.urlsafe_b64encode(new).decode() if found == 1 else token


# ═══════════════ what plays now ═══════════════
def playing(kind: str, i: str) -> Dict[str, Any]:
    """The facts under the player. What a site doesn't share, or needs a sign-in for, is left out."""
    if kind not in _KIND or not _KIND[kind].fullmatch(i):
        raise home_channels.ChannelError("Unknown video.")
    if kind == "yt" and follows.youtube.connected():
        return {"dislikes": _cached(("dislikes", i), lambda: _dislikes(i)), **_cached(("now", i), lambda: _yt_now(i), NOW_S), "rating": _cached(("rating", i), lambda: _my_rating(i)),
                "can_rate": follows.youtube.account.can_rate(), "comments": _may_read_comments()}
    if kind == "yt":
        return {"dislikes": _cached(("dislikes", i), lambda: _dislikes(i)), "can_rate": False, "comments": _may_read_comments()}
    if kind == "tw" and follows.twitch.connected():
        return {**_cached(("now", i), lambda: _tw_now(i), NOW_S), "can_act": follows.twitch.can_act(), "me": follows.twitch.status()["name"]}
    if kind == "tw":
        return {"can_act": False}
    return {}


def _yt_now(i: str) -> Dict[str, Any]:
    v = next(iter(follows.youtube.account.get("videos", part="snippet,statistics,liveStreamingDetails", id=i).get("items") or []), None)
    if v is None:
        return {}
    s, n, on = v.get("snippet") or {}, v.get("statistics") or {}, v.get("liveStreamingDetails") or {}
    state = str(s.get("liveBroadcastContent") or "none")
    some = lambda d, k: _num(d[k], 10 ** 12) if d.get(k) is not None else None      # hidden by its owner: not a zero
    return {"live": state == "live", "soon": state == "upcoming", "viewers": some(on, "concurrentViewers"), "since": str(on.get("actualStartTime") or "")[:25],
            "views": some(n, "viewCount"), "likes": some(n, "likeCount"), "said": some(n, "commentCount"),
            "at": str(s.get("publishedAt") or "")[:25], "about": str(s.get("description") or "")[:5000]}


def _dislikes(i: str) -> Optional[int]:
    """The estimate of Return YouTube Dislike (returnyoutubedislike.com): YouTube shows the real number only to the owner.
    It gets the video's number and nothing else, and no votes of yours. LUMI_YT_DISLIKES=0 stops asking."""
    import requests
    if os.environ.get("LUMI_YT_DISLIKES", "1").strip() == "0":
        return None
    try:
        r = requests.get("https://returnyoutubedislikeapi.com/votes", params={"videoId": i}, timeout=5)
        got = r.json() if r.status_code == 200 else {}
        return _num(got["dislikes"], 10 ** 12) if isinstance(got, dict) and got.get("dislikes") is not None else None
    except (requests.RequestException, ValueError):
        return None                                         # the rest of the facts matter more


def _my_rating(i: str) -> str:
    got = next(iter(follows.youtube.account.get("videos/getRating", id=i).get("items") or []), {})
    return got.get("rating") if got.get("rating") in ("like", "dislike") else "none"


def _tw_now(login: str) -> Dict[str, Any]:
    s = next(iter(_streams(_tw("streams", user_login=login).get("data") or [])), None)
    return {"live": True, "viewers": s["viewers"], "since": s["since"], "game": s["game"], "title": s["title"]} if s else {"live": False}


def rate(i: str, rating: str) -> Dict[str, Any]:
    if not _KIND["yt"].fullmatch(i) or rating not in ("like", "dislike", "none"):
        raise home_channels.ChannelError("Unknown video.")
    follows.youtube.account.rate(i, rating)
    _kept[("rating", i)] = (time.time(), rating)
    return {"rating": rating}


def act(do: str, body: Dict[str, Any]) -> Dict[str, Any]:
    """What you clicked under the player: a rating, a clip, a chat message."""
    i = str(body.get("id") or "")
    if do == "rate":
        return rate(i, str(body.get("rating") or ""))
    if not _KIND["tw"].fullmatch(i):
        raise home_channels.ChannelError("Unknown channel.")
    if do == "clip":
        return {"url": follows.twitch.clip(i)}
    text = " ".join(str(body.get("text") or "").split())
    if not 0 < len(text) <= 500:
        raise home_channels.ChannelError("A message has 1 to 500 characters.")
    follows.twitch.say(i, text)
    return {"sent": True}


def _key() -> str:
    return (os.environ.get("YOUTUBE_API_KEY") or "").strip()


def _may_read_comments() -> bool:
    return follows.youtube.account.can_rate() or bool(_key())


def comments(i: str, order: str = "", page: str = "") -> Dict[str, Any]:
    """A video's comments, as plain text for the page. They never reach the chat, the tools or memory."""
    if not _KIND["yt"].fullmatch(i):
        raise home_channels.ChannelError("Unknown video.")
    ask = {"part": "snippet", "videoId": i, "maxResults": 30, "textFormat": "plainText", "order": "time" if order == "time" else "relevance",
           **({"pageToken": page} if _NEXT.fullmatch(page or "") else {})}

    def make() -> Dict[str, Any]:
        got = follows.youtube.account.get("commentThreads", **ask) if follows.youtube.account.can_rate() else _with_key("commentThreads", ask)
        out = []
        for t in got.get("items") or []:
            about = t.get("snippet") or {}
            s = (about.get("topLevelComment") or {}).get("snippet") or {}
            out.append({"id": str(t.get("id") or "")[:80], "who": str(s.get("authorDisplayName") or "")[:80], "img": _pic(s.get("authorProfileImageUrl")),
                        "text": str(s.get("textDisplay") or "")[:4000], "at": str(s.get("publishedAt") or "")[:25], "likes": _num(s.get("likeCount")), "replies": _num(about.get("totalReplyCount"))})
        return {"comments": out, "next": str(got.get("nextPageToken") or "")}
    return _cached(("said", i, ask["order"], ask.get("pageToken", "")), make, 120.0)


def _with_key(what: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """With your own API key (the one Streamer Mode uses). Its errors never quote the address: the key is in it."""
    import requests
    if not _key():
        raise ProviderError("Allow likes and comments first.")
    try:
        r = requests.get(follows.YT + what, params={**params, "key": _key()}, timeout=15)
        data = r.json()
    except (requests.RequestException, ValueError):
        raise ProviderError("YouTube didn't answer.") from None
    if r.status_code == 200:
        return data
    reason = str((((data.get("error") or {}).get("errors") or [{}])[0]).get("reason") or "") if isinstance(data, dict) else ""
    raise ProviderError(follows.REFUSED.get(reason) or f"YouTube returned an error ({r.status_code}).")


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
            got = await asyncio.to_thread(look, q.get("site", ""), q.get("what", ""), q.get("q", ""), q.get("id", ""), q.get("page", ""), q.get("live") == "1",
                                          **{k: q[k] for k in _FILTERS if k in q})
        except home_channels.ChannelError as e:
            return _json_error(400, str(e))
        except (ProviderError, OSError) as e:
            return _json_error(409, str(e) if isinstance(e, ProviderError) else "The site didn't answer. Try again in a moment.")
        return web.json_response(got, headers={"Cache-Control": "no-store"})

    def asking(make):
        async def handler(request):
            err = gate(request)
            if err:
                return err
            try:
                got = await asyncio.to_thread(make, request.query)
            except home_channels.ChannelError as e:
                return _json_error(400, str(e))
            except (ProviderError, OSError) as e:
                return _json_error(409, str(e) if isinstance(e, ProviderError) else "The site didn't answer. Try again in a moment.")
            return web.json_response(got, headers={"Cache-Control": "no-store"})
        return handler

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
        if body.get("do") == "resolve":                     # Quick add: what a pasted link is
            try:
                return web.json_response(await asyncio.to_thread(quick, body.get("url")))
            except home_channels.ChannelError as e:
                return _json_error(400, str(e))
            except OSError:
                return _json_error(409, "The site didn't answer. Try again in a moment.")
        if body.get("do") in ("rate", "clip", "say"):
            try:
                return web.json_response(await asyncio.to_thread(act, body["do"], body))
            except (home_channels.ChannelError, ProviderError) as e:
                return _json_error(400 if isinstance(e, home_channels.ChannelError) else 409, str(e))
        try:
            return web.json_response(await asyncio.to_thread(change, me(request), str(body.get("do") or ""), body))
        except home_channels.ChannelError as e:
            return _json_error(400, str(e))

    router.add_get("/api/watch", show)
    router.add_get("/api/watch/look", browse)
    router.add_get("/api/watch/now", asking(lambda q: playing(q.get("kind", ""), q.get("id", ""))))
    router.add_get("/api/watch/comments", asking(lambda q: comments(q.get("id", ""), q.get("order", ""), q.get("page", ""))))
    router.add_post("/api/watch", edit)
