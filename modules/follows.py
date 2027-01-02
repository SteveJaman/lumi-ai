"""Your YouTube subscriptions and Twitch follows, for Home (modules/home_channels.py) and go-live alerts.

Both sign-ins are read only, unless you allow likes on YouTube, and yours to start (web Home, this PC):
- YouTube: Google's own sign-in page with the one scope youtube.readonly, through the OAuth client you already
  use for Calendar and Gmail (modules/workspace_hub.py). Its token is a file of its own, so neither sign-in can
  break the other. **Allow likes and comments** (under a playing video) asks Google for youtube.force-ssl too: the only
  permission that can set a like or read comments. Lumi's code uses it for videos.rate, on your click, and for reading.
- Twitch: a code you enter on twitch.tv (device flow, scope user:read:follows) for an application you registered;
  only its Client ID is needed, no secret. **Allow clips and chatting** asks for clips:edit and user:write:chat too:
  used when you press Clip or send a message you typed, never by Lumi on her own.
Tokens live in data/credentials (never committed, closed to her file tools) and are never sent to the page.
Neither site lets an app read your notification bell: the alerts are Lumi's own, made when someone you follow
goes live. Titles from the sites are shown as text and never reach the chat, the tools or memory.
"""

from __future__ import annotations

import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

import requests

from modules import activity_feed
from modules.workspace_hub import CRED_DIR, GoogleAccount, NotConnected, ProviderError, _atomic_write, _read_json

YT = "https://www.googleapis.com/youtube/v3/"
TW, TW_ID = "https://api.twitch.tv/helix/", "https://id.twitch.tv/oauth2/"
POLL_S, YT_LIVE_S, SUBS_S = 120.0, 300.0, 6 * 3600.0
UPLOADS_MIN_S, UNITS_A_DAY = 900.0, 7000      # one request per channel, and Google allows 10,000 a day
MAX_SUBS, MAX_FOLLOWS = 500, 500
TW_READ, TW_ACT = "user:read:follows", "user:read:follows clips:edit user:write:chat"
WRITE = "https://www.googleapis.com/auth/youtube.force-ssl"
_CLIENT = re.compile(r"[a-z0-9]{20,40}")
REFUSED = {"commentsDisabled": "Comments are turned off for this video.", "videoRatingDisabled": "Likes are turned off for this video.",
           "emailNotVerified": "YouTube wants you to verify your e-mail address before you can like videos.",
           "insufficientPermissions": "Allow likes and comments first."}


# ═══════════════ YouTube ═══════════════
class YouTubeAccount(GoogleAccount):
    scopes = ["https://www.googleapis.com/auth/youtube.readonly"]
    merge_scopes = False

    def __init__(self, cred_dir: str = CRED_DIR) -> None:
        super().__init__(cred_dir)
        self.main_token = self.token_path
        self.token_path = os.path.join(cred_dir, "youtube_token.json")

    @staticmethod
    def _fetch_email(creds) -> None:
        return None                                   # not asked for

    def disconnect(self) -> None:
        """Google cancels everything an app was given at once, so with Calendar and Gmail connected the YouTube
        sign-in is only deleted here."""
        folder = os.path.dirname(self.main_token)          # further Gmail accounts count too
        if os.path.isdir(folder) and any(re.fullmatch(r"google_token(_\d+)?\.json", n) for n in os.listdir(folder)):
            with self._lock:
                self._creds, self.last_error = None, None
                if os.path.exists(self.token_path):
                    os.remove(self.token_path)
        else:
            super().disconnect()

    def can_rate(self) -> bool:
        return self.connected() and WRITE in ((self._info() or {}).get("granted") or [])

    def begin(self, redirect_uri: str, likes: bool = False) -> str:
        """Read only, unless you asked for likes and comments now or before."""
        return super().begin(redirect_uri, self.scopes + ([WRITE] if likes or self.can_rate() else []))

    def rate(self, video: str, rating: str) -> None:
        """Your like, your dislike or neither: the one thing Lumi changes on your YouTube account, on your click."""
        if not self.can_rate():
            raise ProviderError("Allow likes and comments first.")
        self._ask("POST", "videos/rate", {"id": video, "rating": rating})

    def get(self, what: str, **params) -> Dict[str, Any]:
        return self._ask("GET", what, params)

    def _ask(self, method: str, what: str, params: Dict[str, Any]) -> Dict[str, Any]:
        try:
            token = self.credentials().token
        except NotConnected:
            raise NotConnected("Your YouTube sign-in ended. Sign in again.")
        try:
            send = requests.post if method == "POST" else requests.get
            r = send(YT + what, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=15)
            if r.status_code == 204:
                return {}
            data = r.json()
        except (requests.RequestException, ValueError):
            raise ProviderError("YouTube didn't answer.")
        if r.status_code == 200:
            return data
        errors = ((data.get("error") or {}).get("errors") or [{}]) if isinstance(data, dict) else [{}]
        reason = str(errors[0].get("reason") or "")
        if r.status_code == 404:
            return {"items": []}
        if reason == "accessNotConfigured":
            raise ProviderError("Turn on \"YouTube Data API v3\" in your Google Cloud project (APIs & Services, "
                                "Library), then press Refresh here.")
        if reason in ("quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"):
            raise ProviderError("Today's YouTube limit is used up. It starts again at midnight Pacific time.")
        if reason in REFUSED:
            raise ProviderError(REFUSED[reason])
        if r.status_code in (401, 403):
            raise NotConnected("YouTube refused the sign-in. Sign in again and allow YouTube.")
        raise ProviderError(f"YouTube returned an error ({r.status_code}).")

    def pages(self, what: str, limit: int, **params):
        token, n = "", 0
        while n < limit:
            data = self.get(what, maxResults=50, **params, **({"pageToken": token} if token else {}))
            items = data.get("items") or []
            yield from items
            n += len(items)
            token = data.get("nextPageToken") or ""
            if not token or not items:
                return


def _seconds(iso: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(iso or ""))
    d, h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0, 0)
    return d * 86400 + h * 3600 + mi * 60 + s


class YouTube:
    """What your subscriptions put out. Asked for when it's old, one caller at a time."""

    def __init__(self, account: Optional[YouTubeAccount] = None) -> None:
        self.account = account or YouTubeAccount()
        self._lock = threading.Lock()
        self.clear()

    def clear(self) -> None:
        self.subs: List[Dict[str, str]] = []
        self.name, self.error = "", ""
        self.recent: List[Dict[str, Any]] = []        # newest uploads: id, channel, at
        self.videos: List[Dict[str, Any]] = []
        self._subs_at = self._recent_at = self._videos_at = self._failed_at = 0.0
        self.checked = 0.0

    def connected(self) -> bool:
        return self.account.connected()

    def refresh(self, force: bool = False) -> None:
        if not self.connected():
            return
        with self._lock:
            now = time.time()
            if not force and now - self._failed_at < 120:
                return
            try:
                if force or now - self._subs_at > SUBS_S:
                    self._load_subs()
                    self._subs_at = now
                if now - self._recent_at > max(UPLOADS_MIN_S, len(self.subs) * 86400 / UNITS_A_DAY):
                    self._load_recent()
                    self._recent_at, self._videos_at = now, 0.0
                if now - self._videos_at > YT_LIVE_S:
                    self._load_videos()
                    self._videos_at = self.checked = now
                self.error, self._failed_at = "", 0.0
            except ProviderError as e:
                self.error, self._failed_at = str(e), now

    def _load_subs(self) -> None:
        me = self.account.get("channels", part="snippet", mine="true").get("items") or []
        self.name = str(((me[0].get("snippet") or {}).get("title") if me else "") or "your account")[:80]
        subs = {}
        for i in self.account.pages("subscriptions", MAX_SUBS, part="snippet", mine="true", order="relevance"):
            s = i.get("snippet") or {}
            cid = str((s.get("resourceId") or {}).get("channelId") or "")
            if re.fullmatch(r"UC[0-9A-Za-z_-]{22}", cid):
                subs[cid] = {"id": cid, "name": str(s.get("title") or cid)[:80]}
        self.subs = list(subs.values())

    def _load_recent(self) -> None:
        def one(sub):
            items = self.account.get("playlistItems", part="contentDetails", playlistId="UU" + sub["id"][2:], maxResults=3).get("items") or []
            return [{"id": str(d.get("videoId") or ""), "channel": sub["name"], "cid": sub["id"], "at": str(d.get("videoPublishedAt") or "")[:25]}
                    for d in (i.get("contentDetails") or {} for i in items)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows = [r for group in pool.map(one, self.subs) for r in group]
        self.recent = sorted((r for r in rows if re.fullmatch(r"[0-9A-Za-z_-]{11}", r["id"])), key=lambda r: r["at"], reverse=True)[:100]

    def _load_videos(self) -> None:
        by = {r["id"]: r for r in self.recent}
        out, ids = [], list(by)
        for i in range(0, len(ids), 50):
            for v in self.account.get("videos", part="snippet,contentDetails,status", id=",".join(ids[i:i + 50]), maxResults=50).get("items") or []:
                s, state = v.get("snippet") or {}, str((v.get("snippet") or {}).get("liveBroadcastContent") or "none")
                r = by.get(v.get("id"))
                if not r or state == "upcoming" or (state != "live" and _seconds((v.get("contentDetails") or {}).get("duration")) <= 60):
                    continue                          # planned streams and Shorts
                out.append({"id": r["id"], "title": str(s.get("title") or "")[:200], "at": r["at"], "channel": r["channel"], "cid": r["cid"],
                            "secs": _seconds((v.get("contentDetails") or {}).get("duration")), "live": state == "live", "embed": (v.get("status") or {}).get("embeddable") is not False})
        self.videos = sorted(sorted(out, key=lambda v: v["at"], reverse=True), key=lambda v: not v["live"])

    def status(self) -> Dict[str, Any]:
        on = self.account.connected()
        return {"ready": self.account.client_configured(), "connected": on, "name": self.name if on else "",
                "following": self.subs if on else [], "error": self.error if on else "", "likes": on and self.account.can_rate()}


# ═══════════════ Twitch ═══════════════
class Twitch:
    def __init__(self, cred_dir: str = CRED_DIR) -> None:
        self.path = os.path.join(cred_dir, "twitch.json")
        self._lock = threading.RLock()                # a refresh token works once: one refresh at a time
        self.pending: Dict[str, Any] = {}
        self.clear()

    def clear(self) -> None:
        self.live: List[Dict[str, Any]] = []
        self.following: List[Dict[str, str]] = []
        self.error = ""
        self.checked = self._follows_at = self._live_at = 0.0

    def _info(self) -> Dict[str, Any]:
        return _read_json(self.path) or {}

    def _save(self, info: Dict[str, Any]) -> None:
        import json
        _atomic_write(self.path, json.dumps(info), private=True)

    def client_id(self) -> str:
        v = (os.environ.get("TWITCH_CLIENT_ID") or "").strip() or str(self._info().get("client_id") or "")
        return v if _CLIENT.fullmatch(v) else ""

    def set_client(self, text: str) -> None:
        v = str(text or "").strip()
        if not _CLIENT.fullmatch(v):
            raise ProviderError("That isn't a Client ID. Copy it from your application's page on dev.twitch.tv.")
        with self._lock:
            self._save({"client_id": v})
            self.clear()

    def connected(self) -> bool:
        return bool(self._info().get("refresh_token"))

    def _post(self, what: str, **data) -> tuple:
        try:
            r = requests.post(TW_ID + what, data=data, timeout=15)
            body = r.json()
        except (requests.RequestException, ValueError):
            raise ProviderError("Twitch didn't answer. Try again in a moment.")
        return r.status_code, body if isinstance(body, dict) else {}

    def can_act(self) -> bool:
        have = self._info().get("scopes")
        return self.connected() and isinstance(have, list) and set(TW_ACT.split()) <= set(have)

    def begin(self, act: bool = False) -> Dict[str, str]:
        """Start a sign-in: the code to enter on twitch.tv. A thread waits for you to finish there."""
        cid = self.client_id()
        if not cid:
            raise ProviderError("Add your Twitch Client ID first.")
        scopes = TW_ACT if act or self.can_act() else TW_READ
        status, d = self._post("device", client_id=cid, scopes=scopes)
        url = str(d.get("verification_uri") or "")
        if status != 200 or not d.get("device_code") or not url.startswith("https://www.twitch.tv/"):
            raise ProviderError("Twitch refused that Client ID. Check it, and that the application's Client Type is Public.")
        mine = {"code": str(d.get("user_code") or "")[:20], "url": url, "error": "",
                "until": time.time() + min(1800, int(d.get("expires_in") or 1800))}
        self.pending = mine
        threading.Thread(target=self._wait, args=(mine, cid, d["device_code"], max(3, int(d.get("interval") or 5)), scopes),
                         name="twitch-sign-in", daemon=True).start()
        return {"code": mine["code"], "url": url}

    def _wait(self, mine: Dict[str, Any], cid: str, device: str, every: float, scopes: str = TW_READ) -> None:
        while self.pending is mine and time.time() < mine["until"]:
            time.sleep(every)
            try:
                status, d = self._post("token", client_id=cid, scopes=scopes, device_code=device,
                                       grant_type="urn:ietf:params:oauth:grant-type:device_code")
                if status == 200 and d.get("access_token"):
                    if self.pending is mine:
                        self._signed_in(cid, d)
                        self.pending = {}
                    return
            except ProviderError:
                continue
            if "pending" not in str(d.get("message") or "").lower():
                mine["error"] = "Twitch ended that sign-in. Start again."
                return
        if self.pending is mine:
            mine["error"] = "That code ran out. Start again."

    def _signed_in(self, cid: str, d: Dict[str, Any]) -> None:
        try:
            who = requests.get(TW_ID + "validate", headers={"Authorization": f"OAuth {d['access_token']}"}, timeout=15).json()
        except (requests.RequestException, ValueError):
            raise ProviderError("Twitch didn't answer.")
        with self._lock:
            self.clear()
            self._save({"client_id": cid, "access_token": d["access_token"], "refresh_token": d.get("refresh_token"),
                        "expires_at": time.time() + int(d.get("expires_in") or 0), "user_id": str(who.get("user_id") or ""),
                        "login": str(who.get("login") or "")[:40], "scopes": [str(s) for s in who.get("scopes") or []]})

    def _token(self, renew: bool = False) -> Dict[str, Any]:
        with self._lock:
            info = self._info()
            if not info.get("refresh_token"):
                raise NotConnected("Sign in to Twitch first.")
            if renew or time.time() > float(info.get("expires_at") or 0) - 120:
                status, d = self._post("token", client_id=info["client_id"], grant_type="refresh_token", refresh_token=info["refresh_token"])
                if status in (400, 401):
                    self._save({"client_id": info["client_id"]})
                    raise NotConnected("Your Twitch sign-in ended. Sign in again.")
                if status != 200 or not d.get("access_token"):
                    raise ProviderError("Twitch didn't answer.")
                info.update(access_token=d["access_token"], refresh_token=d.get("refresh_token") or info["refresh_token"],
                            expires_at=time.time() + int(d.get("expires_in") or 0))
                self._save(info)
            return info

    def clip(self, login: str) -> str:
        """The last moments of a live stream as a clip on your Twitch account; returns the page to trim and publish it."""
        d = self._act("clips", login, lambda who, me: {"params": {"broadcaster_id": who}},
                      {403: "This channel doesn't let you make clips.", 404: "Twitch can only clip a stream that is live."})
        url = str((d[0] if d else {}).get("edit_url") or "")
        if not re.fullmatch(r"https://(clips|www)\.twitch\.tv/[\w/-]{5,200}", url):
            raise ProviderError("Twitch made no clip. Try again in a moment.")
        return url

    def say(self, login: str, text: str) -> None:
        """One chat message you typed, sent as you."""
        d = self._act("chat/messages", login, lambda who, me: {"json": {"broadcaster_id": who, "sender_id": me, "message": text}},
                      {403: "Twitch doesn't let you write in this chat."})
        sent = d[0] if d else {}
        if sent.get("is_sent") is not True:
            raise ProviderError(str((sent.get("drop_reason") or {}).get("message") or "Twitch didn't accept that message.")[:200])

    def _act(self, what: str, login: str, make, refused: Dict[int, str]) -> List[Dict[str, Any]]:
        if not self.can_act():
            raise ProviderError("Allow clips and chatting first.")
        u = next(iter(self.get("users", user_id=None, login=login).get("data") or []), None)
        if u is None:
            raise ProviderError("Twitch has no channel with that name.")
        info = self._token()
        try:
            r = requests.post(TW + what, timeout=15, headers={"Authorization": f"Bearer {info['access_token']}", "Client-Id": info["client_id"]}, **make(str(u["id"]), info["user_id"]))
            body = r.json()
        except (requests.RequestException, ValueError):
            raise ProviderError("Twitch didn't answer.")
        if r.status_code in (200, 202):
            return body.get("data") or []
        if r.status_code == 429:
            raise ProviderError("Twitch is limiting requests. Try again in a minute.")
        raise ProviderError(refused.get(r.status_code) or f"Twitch returned an error ({r.status_code}).")

    def get(self, what: str, **params) -> Dict[str, Any]:
        for again in (False, True):
            info = self._token(again)
            try:
                r = requests.get(TW + what, params={"user_id": info["user_id"], "first": 100, **params}, timeout=15,
                                 headers={"Authorization": f"Bearer {info['access_token']}", "Client-Id": info["client_id"]})
                if r.status_code == 200:
                    return r.json()
            except (requests.RequestException, ValueError):
                raise ProviderError("Twitch didn't answer.")
            if r.status_code != 401:
                break
        if r.status_code == 429:
            raise ProviderError("Twitch is limiting requests. Try again in a minute.")
        raise ProviderError(f"Twitch returned an error ({r.status_code}).")

    def pages(self, what: str, limit: int):
        after, n = "", 0
        while n < limit:
            d = self.get(what, **({"after": after} if after else {}))
            rows = d.get("data") or []
            yield from rows
            n += len(rows)
            after = (d.get("pagination") or {}).get("cursor") or ""
            if not after or not rows:
                return

    def refresh(self, force: bool = False) -> None:
        if not self.connected():
            return
        with self._lock:
            now = time.time()
            if not force and now - self._live_at < POLL_S - 5:
                return
            self._live_at = now
            try:
                if force or now - self._follows_at > SUBS_S:
                    self.following = [{"id": str(c.get("broadcaster_login") or ""), "name": str(c.get("broadcaster_name") or "")[:80]}
                                      for c in self.pages("channels/followed", MAX_FOLLOWS)]
                    self._follows_at = now
                self.live = [{"id": s["user_login"], "name": str(s.get("user_name") or s["user_login"])[:80], "title": str(s.get("title") or "")[:200],
                              "game": str(s.get("game_name") or "")[:80], "viewers": int(s.get("viewer_count") or 0), "live": True,
                              "since": str(s.get("started_at") or "")[:25]}
                             for s in self.pages("streams/followed", MAX_FOLLOWS) if re.fullmatch(r"[a-z0-9_]{1,25}", str(s.get("user_login") or ""))]
                self.checked, self.error = now, ""
            except ProviderError as e:
                self.error = str(e)

    def disconnect(self) -> None:
        with self._lock:
            info = self._info()
            self.pending = {}
            if info.get("access_token"):
                try:
                    self._post("revoke", client_id=info["client_id"], token=info["access_token"])
                except ProviderError:
                    pass                              # still removed here
            self._save({"client_id": info.get("client_id") or ""})
            self.clear()

    def status(self) -> Dict[str, Any]:
        on, p = self.connected(), self.pending
        return {"ready": bool(self.client_id()), "connected": on, "name": self._info().get("login", "") if on else "",
                "following": self.following if on else [], "error": self.error or p.get("error", ""),
                "code": p.get("code", "") if p and not p.get("error") else "", "url": p.get("url", "") if p else ""}


youtube, twitch = YouTube(), Twitch()


# ═══════════════ go-live alerts ═══════════════
class Alerts:
    """One notice when someone you follow goes live. Whoever was live already when Lumi started, or when you
    signed in, is not announced."""

    def __init__(self) -> None:
        self.seen: Dict[str, set] = {}

    def look(self, site: str, account: Any, rows: List[Dict[str, str]]) -> None:
        if not account.connected():
            self.seen.pop(site, None)
            return
        if not account.checked or account.error:
            return
        known = self.seen.get(site)
        new = [r for r in rows if known is not None and r["key"] not in known]
        self.seen[site] = (known or set()) | {r["key"] for r in rows}
        if not new or not _alerts_on():
            return
        if len(new) > 3:
            activity_feed.notify(f"{len(new)} channels you follow went live", ", ".join(r["name"] for r in new[:8]), "info", f"live-{site}")
            return
        for r in new:
            activity_feed.notify(f"{r['name']} is live on {site}", r["title"], "info", f"live-{r['key']}")


def _alerts_on() -> bool:
    from modules import home_channels
    return home_channels.load()["alerts"]


alerts = Alerts()


def check() -> None:
    from modules import holodex, optional_apps, watch
    if not optional_apps.is_on("videos"):
        return
    quiet = {site: watch.muted(site) for site in ("twitch", "youtube")}
    twitch.refresh()
    alerts.look("Twitch", twitch, [{"key": f"tw-{s['id']}-{s['since']}", "name": s["name"], "title": s["title"]} for s in twitch.live if s["id"] not in quiet["twitch"]])
    youtube.refresh()
    alerts.look("YouTube", youtube, [{"key": f"yt-{v['id']}", "name": v["channel"], "title": v["title"]} for v in youtube.videos
                                     if v["live"] and v.get("cid") not in quiet["youtube"] and v["id"] not in holodex._announced])      # Holodex told you already


_monitor: Optional[threading.Thread] = None


def install() -> None:
    global _monitor
    if _monitor is not None:
        return

    def run():
        while True:
            try:
                check()
            except Exception as e:                    # never kill the thread
                print(f"[follows] {type(e).__name__}: {e}")
            time.sleep(POLL_S)
    _monitor = threading.Thread(target=run, name="follows", daemon=True)
    _monitor.start()
