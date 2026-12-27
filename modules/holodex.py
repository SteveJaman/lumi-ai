"""
Holodex on the dashboard: who you follow is live or about to go live (replaces the Sports card).

Holodex (https://holodex.net) needs an API key: sign in there, open the account icon ->
Account Settings, copy the key into .env as HOLODEX_API_KEY. Lumi never signs in for you.

Which channels:
  1. your Holodex favorites, read from the key's favorites calendar (holodex.net/favorites.ics),
     whose stream ids give the channels (the API key can't read the favorites list directly);
  2. plus any channel ids saved on the card (data/tasks/holodex.json "channels");
  3. with neither, the orgs saved on the card (default Hololive and Phase Connect).
Groups: like Holodex's org switcher, the card can show one whole group instead (Hololive, Phase
Connect, ...). If you've saved the groups you follow ("groups", in your order), the card offers
exactly those, matching your org switcher (Holodex keeps that list in your browser and its API
doesn't share it). Otherwise it offers the orgs of your favorites plus the saved orgs.
Read only: Lumi lists streams and links to them; it never changes your Holodex account.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from modules import activity_feed

API = "https://holodex.net/api/v2"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "data", "tasks", "holodex.json")
DEFAULT_ORGS = ["Hololive", "Phase Connect"]
POLL_S = 180
FAV_TTL_S = 3600
_CHANNEL = re.compile(r"(UC[0-9A-Za-z_-]{22})")


class HolodexError(Exception):
    pass


def api_key() -> str:
    return (os.environ.get("HOLODEX_API_KEY") or "").strip()


def load_config() -> Dict[str, List[str]]:
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    chans = [c for c in data.get("channels", []) if isinstance(c, str) and _CHANNEL.fullmatch(c)]
    orgs = data.get("orgs")
    orgs = [str(o)[:40] for o in orgs if str(o).strip()] if isinstance(orgs, list) else list(DEFAULT_ORGS)
    grps = data.get("groups")
    grps = list(dict.fromkeys(str(g).strip()[:40] for g in grps if str(g).strip())) if isinstance(grps, list) else []
    return {"channels": chans[:100], "orgs": orgs[:6], "groups": grps[:12]}


def save_config(cfg: Dict[str, List[str]]) -> None:
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"channels": cfg.get("channels", []), "orgs": cfg.get("orgs", []),
                   "groups": cfg.get("groups", [])}, f, indent=2)
    os.replace(tmp, CONFIG_PATH)


def channel_id(text: str) -> str:
    """A YouTube channel id from an id or a youtube.com/channel/... or holodex.net/channel/... link."""
    m = _CHANNEL.search(str(text or ""))
    if not m:
        raise ValueError("Paste a channel id (starts with UC) or a youtube.com/channel/UC... link.")
    return m.group(1)


def add_channel(text: str) -> List[str]:
    cid = channel_id(text)
    cfg = load_config()
    if cid not in cfg["channels"]:
        cfg["channels"].append(cid)
    save_config(cfg)
    return cfg["channels"]


def remove_channel(cid: str) -> List[str]:
    cfg = load_config()
    cfg["channels"] = [c for c in cfg["channels"] if c != cid]
    save_config(cfg)
    return cfg["channels"]


def set_groups(names: List[str]) -> List[str]:
    """Save the groups you follow (your Holodex org switcher), in order; [] goes back to automatic."""
    cfg = load_config()
    cfg["groups"] = list(dict.fromkeys(str(g).strip()[:40] for g in names or [] if str(g).strip()))[:12]
    save_config(cfg)
    return cfg["groups"]


def set_orgs(orgs: List[str]) -> List[str]:
    cfg = load_config()
    cfg["orgs"] = [str(o).strip()[:40] for o in orgs if str(o).strip()][:6]
    save_config(cfg)
    return cfg["orgs"]


def _get(path: str, params: Optional[dict] = None, http=None) -> Any:
    key = api_key()
    if not key:
        raise HolodexError("Add HOLODEX_API_KEY to .env (holodex.net -> account icon -> Account Settings).")
    if http is not None:
        return http(path, params or {})
    import requests
    try:
        r = requests.get(API + path, params=params or {}, headers={"X-APIKEY": key}, timeout=15)
    except requests.RequestException as e:
        raise HolodexError(f"Holodex unreachable ({type(e).__name__}).")
    if r.status_code in (401, 403):
        raise HolodexError("Holodex refused the API key.")
    if r.status_code >= 400:
        raise HolodexError(f"Holodex said {r.status_code} for {path}.")
    try:
        return r.json()
    except ValueError:
        raise HolodexError("Holodex sent something that isn't JSON.")


_fav_cache: Dict[str, Any] = {"at": 0.0, "rows": None}
_VIDEO_ID = re.compile(r"[0-9A-Za-z_-]{11}")


def parse_ics_video_ids(text: str, limit: int = 300) -> List[str]:
    """Video ids from Holodex's favorites calendar (each event's UID is "<video id>@holodex.net")."""
    text = re.sub(r"\r?\n[ \t]", "", str(text or ""))
    ids = []
    for uid in re.findall(r"^UID:([^@\r\n]+)@holodex\.net", text, re.M):
        if _VIDEO_ID.fullmatch(uid) and uid not in ids:
            ids.append(uid)
    return ids[-limit:]


def _favorites_ics(http=None) -> str:
    """Your favorites calendar. Its link carries the API key, so it is built here and never stored
    or shown."""
    params = {"key": api_key(), "preferEnglishName": 1}
    if http is not None:
        return http("/favorites.ics", params)
    import requests
    try:
        r = requests.get("https://holodex.net/favorites.ics", params=params, timeout=20)
    except requests.RequestException as e:
        raise HolodexError(f"Holodex unreachable ({type(e).__name__}).")
    if r.status_code >= 400 or "BEGIN:VCALENDAR" not in r.text[:200]:
        raise HolodexError(f"Holodex didn't send the favorites calendar ({r.status_code}).")
    return r.content.decode("utf-8", "replace")


def favorites(http=None) -> Optional[List[dict]]:
    """Your Holodex favorites [{id, name, photo, org}], or None when Holodex won't give them.
    The API key can't read the favorites list itself, but the key's favorites calendar lists your
    favorites' streams; their videos tell Lumi the channels."""
    if _fav_cache["rows"] is not None and time.time() - _fav_cache["at"] < FAV_TTL_S and http is None:
        return _fav_cache["rows"]
    try:
        ids = parse_ics_video_ids(_favorites_ics(http))
        chans: Dict[str, dict] = {}
        for i in range(0, len(ids), 50):
            data = _get("/videos", {"id": ",".join(ids[i:i + 50]), "limit": 50}, http=http)
            for v in data if isinstance(data, list) else []:
                c = v.get("channel") if isinstance(v, dict) else None
                if isinstance(c, dict) and isinstance(c.get("id"), str) and _CHANNEL.fullmatch(c["id"]):
                    chans.setdefault(c["id"], {"id": c["id"], "name": c.get("english_name") or c.get("name") or c["id"],
                                               "photo": c.get("photo") or "", "org": c.get("org") or ""})
    except HolodexError:
        return _fav_cache["rows"] if http is None else None      # keep the last good list
    rows = list(chans.values()) or None
    if http is None and rows:
        _fav_cache.update(at=time.time(), rows=rows)
    return rows


def _when(iso: str) -> Optional[float]:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def parse_video(v: dict, names: Optional[Dict[str, dict]] = None) -> Optional[dict]:
    if not isinstance(v, dict) or not isinstance(v.get("id"), str) or v.get("type", "stream") != "stream":
        return None
    ch = v.get("channel") if isinstance(v.get("channel"), dict) else {}
    cid = ch.get("id") or v.get("channel_id") or ""
    known = (names or {}).get(cid, {})
    vid = v["id"] if re.fullmatch(r"[0-9A-Za-z_-]{6,20}", v["id"]) else None
    if not vid:
        return None
    return {"id": vid, "title": str(v.get("title") or "")[:140], "status": v.get("status") or "",
            "channel": ch.get("english_name") or ch.get("name") or known.get("name") or cid,
            "channel_id": cid, "photo": ch.get("photo") or known.get("photo") or "",
            "start": _when(v.get("start_actual") or v.get("start_scheduled") or v.get("available_at")),
            "viewers": v.get("live_viewers") or 0, "topic": v.get("topic_id") or "",
            "org": str(ch.get("org") or known.get("org") or "")[:40],
            "url": f"https://www.youtube.com/watch?v={vid}", "holodex": f"https://holodex.net/watch/{vid}"}


def fetch(http=None, hours: int = 24) -> Dict[str, Any]:
    cfg = load_config()
    favs = favorites(http)
    names = {c["id"]: c for c in favs or []}
    chans = list(dict.fromkeys([c["id"] for c in favs or []] + cfg["channels"]))
    vids: List[dict] = []
    if chans:
        source = "favorites" if favs else "channels"
        for i in range(0, len(chans), 50):
            data = _get("/users/live", {"channels": ",".join(chans[i:i + 50])}, http=http)
            vids += data if isinstance(data, list) else []
    else:
        source = "orgs"
        for org in cfg["orgs"]:
            data = _get("/live", {"org": org, "status": "live,upcoming", "type": "stream",
                                  "max_upcoming_hours": hours, "limit": 50}, http=http)
            vids += data if isinstance(data, list) else []
    seen, live, upcoming = set(), [], []
    horizon = time.time() + hours * 3600
    for v in vids:
        row = parse_video(v, names)
        if not row or row["id"] in seen:
            continue
        seen.add(row["id"])
        if row["status"] == "live":
            live.append(row)
        elif row["status"] == "upcoming" and (row["start"] or 0) <= horizon:
            upcoming.append(row)
    live.sort(key=lambda r: -(r["viewers"] or 0))
    upcoming.sort(key=lambda r: r["start"] or 0)
    return {"live": live, "upcoming": upcoming, "source": source, "favorites": len(favs or []),
            "channels": cfg["channels"], "orgs": cfg["orgs"], "groups": groups(favs, cfg["orgs"], cfg["groups"])}


def groups(favs: Optional[List[dict]], orgs: List[str], followed: Optional[List[str]] = None) -> List[dict]:
    """The groups the card can switch to, [{"name", "favorites"}]. With the groups you follow saved,
    exactly those in your order; otherwise your favorites' orgs (most favorites first), then the
    saved orgs. Independents and empty orgs are left out of the automatic list."""
    count: Dict[str, int] = {}
    for c in favs or []:
        org = str(c.get("org") or "").strip()
        if org and "independent" not in org.lower():
            count[org] = count.get(org, 0) + 1
    if followed:
        return [{"name": n, "favorites": count.get(n, 0)} for n in followed[:12]]
    names = sorted(count, key=lambda o: (-count[o], o.lower()))
    for o in orgs:
        if o not in count:
            names.append(o)
    return [{"name": n, "favorites": count.get(n, 0)} for n in names[:12]]


ORGS_URL = "https://holodex.net/statics/orgs.json"
NAMES_TTL_S = 24 * 3600
_names_cache: Dict[str, Any] = {"at": 0.0, "names": []}


def org_names(http=None) -> List[str]:
    """Every group Holodex knows, spelled its way (public list, no key). [] when it can't be read."""
    if _names_cache["names"] and http is None and time.time() - _names_cache["at"] < NAMES_TTL_S:
        return _names_cache["names"]
    try:
        if http is not None:
            data = http("/statics/orgs.json", {})
        else:
            import requests
            r = requests.get(ORGS_URL, timeout=10)
            r.raise_for_status()
            data = r.json()
    except Exception:
        return _names_cache["names"] if http is None else []
    names = [str(o["name"])[:40] for o in data if isinstance(o, dict) and o.get("name")] if isinstance(data, list) else []
    if http is None and names:
        _names_cache.update(at=time.time(), names=names)
    return names


def canonical_org(name: str, http=None) -> str:
    """The group's name as Holodex spells it: its API is case sensitive and answers an unknown name
    with an empty list, not an error."""
    name = str(name or "").strip()[:40]
    if not name:
        raise ValueError("Type a group name.")
    names = org_names(http)
    if not names:
        return name                         # the list is unreachable: take it as typed
    squash = lambda s: re.sub(r"[^\w]+", "", s.casefold())
    for n in names:
        if n == name:
            return n
    for n in names:
        if squash(n) == squash(name):
            return n
    raise ValueError(f"Holodex has no group called {name}. Pick one from the list.")


def shown_groups() -> List[str]:
    """The groups on the card right now: the ones you saved, else the automatic list."""
    saved = load_config()["groups"]
    if saved:
        return saved
    with _lock:
        return [g["name"] for g in _state.get("groups") or []] or load_config()["orgs"]


def _show_groups(names: List[str]) -> List[str]:
    names = set_groups(names)
    counts = {}
    with _lock:
        for g in _state.get("groups") or []:
            counts[g["name"]] = g["favorites"]
        _state["groups"] = [{"name": n, "favorites": counts.get(n, 0)} for n in names]
    activity_feed.touch()
    return names


def add_group(name: str, http=None) -> List[str]:
    name = canonical_org(name, http)
    cur = shown_groups()
    if name in cur:
        return cur
    if len(cur) >= 12:
        raise ValueError("The card holds 12 groups. Remove one first.")
    return _show_groups(cur + [name])


def remove_group(name: str) -> List[str]:
    cur = shown_groups()
    left = [g for g in cur if g != name]
    if not left:
        raise ValueError("Keep at least one group.")
    return _show_groups(left)


_org_cache: Dict[str, Any] = {}
ORG_TTL_S = 120
FRESH_MIN_S = 5             # a refresh this soon after the last one reuses it


def org_streams(org: str, http=None, hours: int = 24, fresh: bool = False) -> Dict[str, Any]:
    """Everyone live or starting within `hours` in one group, like Holodex's org view."""
    org = str(org or "").strip()[:40]
    if not org:
        raise ValueError("Pick a group.")
    hit = _org_cache.get(org)
    if hit and http is None and time.time() - hit["at"] < (FRESH_MIN_S if fresh else ORG_TTL_S):
        return hit["data"]
    data = _get("/live", {"org": org, "status": "live,upcoming", "type": "stream",
                          "max_upcoming_hours": hours, "limit": 100}, http=http)
    live, upcoming, seen = [], [], set()
    for v in data if isinstance(data, list) else []:
        row = parse_video(v)
        if not row or row["id"] in seen:
            continue
        seen.add(row["id"])
        (live if row["status"] == "live" else upcoming).append(row)
    live.sort(key=lambda r: -(r["viewers"] or 0))
    upcoming.sort(key=lambda r: r["start"] or 0)
    out = {"org": org, "live": live, "upcoming": upcoming[:24], "checked": time.time()}
    if http is None:
        _org_cache[org] = {"at": time.time(), "data": out}
    return out


_browse_cache: Dict[tuple, tuple] = {}
BROWSE_TTL_S = 600
PAGE = 48
_CHANNEL_ID = re.compile(r"UC[0-9A-Za-z_-]{22}")
_LANG = re.compile(r"[a-z]{2}")


def _talent(c: Any) -> Optional[dict]:
    if not isinstance(c, dict) or not _CHANNEL_ID.fullmatch(str(c.get("id") or "")):
        return None
    num = lambda k: int(c[k]) if str(c.get(k) or "").isdigit() else 0
    return {"id": c["id"], "name": str(c.get("english_name") or c.get("name") or c["id"])[:80], "org": str(c.get("org") or "")[:40],
            "group": str(c.get("group") or "")[:60], "photo": str(c.get("photo") or "")[:300], "fans": num("subscriber_count"), "clips": num("clip_count")}


def _recorded(v: Any) -> Optional[dict]:
    """A clip or a past stream."""
    if not isinstance(v, dict) or not _VIDEO_ID.fullmatch(str(v.get("id") or "")):
        return None
    ch = v.get("channel") if isinstance(v.get("channel"), dict) else {}
    secs = v.get("duration")
    return {"id": v["id"], "title": str(v.get("title") or "")[:200], "channel": str(ch.get("english_name") or ch.get("name") or "")[:80],
            "cid": str(ch.get("id") or v.get("channel_id") or "")[:24], "at": str(v.get("available_at") or v.get("published_at") or "")[:25],
            "secs": secs if isinstance(secs, int) and secs > 0 else 0, "lang": str(v.get("lang") or "")[:5]}


def browse(what: str, org: str = "", channel: str = "", lang: str = "", offset: int = 0, http=None) -> Dict[str, Any]:
    """Holodex's own lists: `talents` of a group, `clips` of a group, or one `talent` with past streams and clips."""
    org, offset = str(org or "").strip()[:40], max(0, min(int(offset or 0), 2000))
    lang = lang if _LANG.fullmatch(str(lang or "")) else "en"
    key = (what, org, channel, lang, offset)
    hit = _browse_cache.get(key)
    if hit and http is None and time.time() - hit[0] < BROWSE_TTL_S:
        return hit[1]
    rows = lambda got, make: [r for r in (make(x) for x in (got if isinstance(got, list) else [])) if r]
    if what == "talents" and org:
        got = _get("/channels", {"type": "vtuber", "org": org, "sort": "subscriber_count", "order": "desc", "limit": PAGE, "offset": offset}, http=http)
        out = {"talents": rows(got, _talent), "next": offset + PAGE if isinstance(got, list) and len(got) == PAGE else 0}
    elif what == "clips" and org:
        got = _get("/videos", {"type": "clip", "org": org, "lang": lang, "status": "past", "sort": "available_at", "order": "desc", "limit": PAGE, "offset": offset}, http=http)
        out = {"clips": rows(got, _recorded), "next": offset + PAGE if isinstance(got, list) and len(got) == PAGE else 0}
    elif what == "talent" and _CHANNEL_ID.fullmatch(str(channel or "")):
        who = _talent(_get(f"/channels/{channel}", {}, http=http))
        if who is None:
            raise ValueError("Holodex doesn't know this channel.")
        past = _get(f"/channels/{channel}/videos", {"limit": 24}, http=http)
        clips = _get(f"/channels/{channel}/clips", {"limit": 24, "lang": lang}, http=http)
        out = {"talent": who, "past": rows(past, _recorded), "clips": rows(clips, _recorded), "next": 0}
    else:
        raise ValueError("Pick a group first.")
    if http is None:
        if len(_browse_cache) > 100:
            _browse_cache.clear()
        _browse_cache[key] = (time.time(), out)
    return out


_lock = threading.Lock()
_state: Dict[str, Any] = {"live": [], "upcoming": [], "source": "", "error": None, "checked": None}
_announced: set = set()


def refresh(http=None) -> None:
    try:
        data, err = fetch(http), None
    except HolodexError as e:
        data, err = None, str(e)
    first = _state["checked"] is None
    with _lock:
        if data:
            _state.update(live=data["live"], upcoming=data["upcoming"][:12], source=data["source"],
                          favorites=data["favorites"], groups=data["groups"])
        _state.update(error=err, checked=time.time())
    if data and data["source"] != "orgs":          # go-live notices only for people you follow
        for r in data["live"]:
            if r["id"] not in _announced:
                _announced.add(r["id"])
                if not first:
                    activity_feed.notify(f"{r['channel']} is live", r["title"], "info", f"holo-{r['id']}")
    activity_feed.touch()


def snapshot_extra() -> Optional[dict]:
    if not api_key():
        return None
    with _lock:
        return {k: (list(v) if isinstance(v, list) else v) for k, v in _state.items()}


class Monitor(threading.Thread):
    def __init__(self):
        super().__init__(name="holodex", daemon=True)
        self._wake = threading.Event()

    def run(self):
        while True:
            if api_key():
                try:
                    refresh()
                except Exception as e:      # never kill the thread
                    print(f"[holodex] {type(e).__name__}: {e}")
            self._wake.wait(POLL_S)
            self._wake.clear()


_monitor: Optional[Monitor] = None


def poke() -> None:
    if _monitor is not None:
        _monitor._wake.set()


def install() -> None:
    global _monitor
    if _monitor is None:
        _monitor = Monitor()
        _monitor.start()
