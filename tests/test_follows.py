"""YouTube and Twitch sign-ins on Home (modules/follows.py): no network, no real account."""
import json
import time
from types import SimpleNamespace

import pytest

from modules import follows as F

CID = "c" * 30


@pytest.fixture
def twitch(tmp_path, monkeypatch):
    monkeypatch.delenv("TWITCH_CLIENT_ID", raising=False)
    return F.Twitch(str(tmp_path))


def signed_in(t, **more):
    t._save({"client_id": CID, "access_token": "old", "refresh_token": "r1", "expires_at": time.time() + 9999, "user_id": "7", "login": "me", **more})


class Reply(SimpleNamespace):
    def json(self):
        return self.body


def test_youtube_has_its_own_read_only_sign_in(tmp_path):
    (tmp_path / "google_client.json").write_text(json.dumps({"installed": {
        "client_id": "x.apps.googleusercontent.com", "client_secret": "s", "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token"}}))
    url = F.YouTubeAccount(str(tmp_path)).begin("http://127.0.0.1:5000/api/home/youtube/callback")
    assert "youtube.readonly" in url and "gmail" not in url and "include_granted_scopes=false" in url
    from modules.workspace_hub import GoogleAccount
    url = GoogleAccount(str(tmp_path)).begin("http://127.0.0.1:5000/api/workspace/google/callback")
    assert "gmail.modify" in url and "youtube" not in url and "include_granted_scopes=true" in url


def test_signing_out_of_youtube_keeps_calendar_and_mail(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(F.requests, "post", lambda *a, **k: asked.append(a))
    (tmp_path / "youtube_token.json").write_text('{"refresh_token": "y"}')
    (tmp_path / "google_token.json").write_text('{"refresh_token": "g"}')
    F.YouTubeAccount(str(tmp_path)).disconnect()
    assert not (tmp_path / "youtube_token.json").exists() and (tmp_path / "google_token.json").exists() and not asked
    (tmp_path / "google_token.json").unlink()                       # nothing else to lose: cancel it at Google too
    (tmp_path / "youtube_token.json").write_text('{"refresh_token": "y"}')
    F.YouTubeAccount(str(tmp_path)).disconnect()
    assert len(asked) == 1 and not (tmp_path / "youtube_token.json").exists()


def test_subscriptions_live_first_without_shorts_or_planned_streams(tmp_path):
    a, vid = "UC" + "a" * 22, lambda c: c * 11
    rows = {"l": ("live", "P0D"), "n": ("none", "PT12M"), "s": ("none", "PT40S"), "p": ("upcoming", "P0D")}

    class Account:
        def connected(self): return True
        def client_configured(self): return True
        def can_rate(self): return False

        def get(self, what, **p):
            if what == "channels":
                return {"items": [{"snippet": {"title": "Me"}}]}
            if what == "playlistItems":
                assert p["playlistId"] == "UU" + "a" * 22
                return {"items": [{"contentDetails": {"videoId": vid(c), "videoPublishedAt": f"2026-01-0{i}"}} for i, c in enumerate(rows, 1)]}
            return {"items": [{"id": vid(c), "snippet": {"title": c, "liveBroadcastContent": s}, "contentDetails": {"duration": d}} for c, (s, d) in rows.items()]}

        def pages(self, what, limit, **p):
            return [{"snippet": {"title": "Ada", "resourceId": {"channelId": a}}}, {"snippet": {"resourceId": {"channelId": "junk"}}}]
    y = F.YouTube(Account())
    y.refresh()
    assert [(v["title"], v["live"]) for v in y.videos] == [("l", True), ("n", False)]
    assert y.status()["name"] == "Me" and y.status()["following"] == [{"id": a, "name": "Ada"}]


def test_the_twitch_code_sign_in(twitch, monkeypatch):
    with pytest.raises(F.ProviderError, match="Client ID"):
        twitch.begin()
    with pytest.raises(F.ProviderError):
        twitch.set_client("not one!")
    twitch.set_client(CID)
    answers = [(400, {"message": "authorization_pending"}), (200, {"access_token": "a", "refresh_token": "r", "expires_in": 99})]
    monkeypatch.setattr(twitch, "_post", lambda what, **d: answers.pop(0))
    monkeypatch.setattr(F.time, "sleep", lambda s: None)
    monkeypatch.setattr(F.requests, "get", lambda *a, **k: Reply(body={"user_id": "7", "login": "me"}))
    twitch.pending = mine = {"code": "ABCD", "url": "", "error": "", "until": time.time() + 60}
    twitch._wait(mine, CID, "dev", 1)
    s = twitch.status()
    assert s["connected"] and s["name"] == "me" and not s["code"]
    assert not {"access_token", "refresh_token", "client_id"} & set(s)      # the page never gets them


def test_a_twitch_refresh_token_is_used_once_and_the_new_one_kept(twitch, monkeypatch):
    signed_in(twitch, expires_at=0)
    used = []
    monkeypatch.setattr(twitch, "_post", lambda what, **d: used.append(d["refresh_token"]) or (200, {"access_token": "new", "refresh_token": "r2", "expires_in": 9999}))
    assert twitch._token()["access_token"] == "new" and twitch._token()["refresh_token"] == "r2" and used == ["r1"]
    twitch._save({**twitch._info(), "expires_at": 0})
    monkeypatch.setattr(twitch, "_post", lambda what, **d: (400, {"message": "Invalid refresh token"}))
    with pytest.raises(F.NotConnected):
        twitch._token()
    assert not twitch.connected() and twitch.client_id() == CID


def test_who_you_follow_on_twitch(twitch, monkeypatch):
    signed_in(twitch)
    pages = {"streams/followed": [{"user_login": "bee", "user_name": "Bee", "title": "hi", "game_name": "Chess", "viewer_count": 3, "started_at": "t"}, {"user_login": "../x"}],
             "channels/followed": [{"broadcaster_login": "bee", "broadcaster_name": "Bee"}]}
    monkeypatch.setattr(F.requests, "get", lambda url, **k: Reply(status_code=200, body={"data": pages[url.split("helix/")[1]], "pagination": {}}))
    twitch.refresh()
    assert [s["id"] for s in twitch.live] == ["bee"] and twitch.following == [{"id": "bee", "name": "Bee"}] and not twitch.error


def test_alerts_once_not_for_who_was_already_live_and_off_means_off(monkeypatch):
    said, on = [], [True]
    monkeypatch.setattr(F.activity_feed, "notify", lambda t, *a, **k: said.append(t))
    monkeypatch.setattr(F, "_alerts_on", lambda: on[0])
    acc = SimpleNamespace(connected=lambda: True, checked=1.0, error="")
    row = lambda n: {"key": n, "name": n, "title": ""}
    a = F.Alerts()
    a.look("Twitch", acc, [row("a")])
    a.look("Twitch", acc, [row("a"), row("b")])
    a.look("Twitch", acc, [row("b")])
    assert said == ["b is live on Twitch"]
    a.look("Twitch", acc, [row(c) for c in "cdef"])
    assert said[1:] == ["4 channels you follow went live"]
    on[0] = False
    a.look("Twitch", acc, [row("z")])
    on[0] = True
    a.look("Twitch", acc, [row("z")])                              # turning alerts on doesn't replay
    assert len(said) == 2


def test_the_monitor_checks_both_real_feeds(monkeypatch):
    """check() with the real YouTube and Twitch objects: signed out is quiet, signed in tells you who went live."""
    from modules import optional_apps
    yt, told, on = F.YouTube(), [], [False]
    monkeypatch.setattr(yt.account, "connected", lambda: on[0])
    monkeypatch.setattr(yt, "refresh", lambda: None)
    monkeypatch.setattr(F, "youtube", yt)
    monkeypatch.setattr(F.twitch, "refresh", lambda: None)
    monkeypatch.setattr(F.twitch, "connected", lambda: False)
    monkeypatch.setattr(F, "alerts", F.Alerts())
    monkeypatch.setattr(F, "_alerts_on", lambda: True)
    monkeypatch.setattr(optional_apps, "is_on", lambda app: True)
    monkeypatch.setattr(F.activity_feed, "notify", lambda title, *a, **k: told.append(title))
    F.check()
    on[0], yt.checked = True, 1.0
    F.check()
    yt.videos = [{"id": "v1", "channel": "Ado", "title": "Song night", "live": True}]
    F.check()
    assert told == ["Ado is live on YouTube"]


def test_likes_need_their_own_yes_and_nothing_is_sent_without_it(tmp_path, monkeypatch):
    y = F.YouTubeAccount(str(tmp_path))
    monkeypatch.setattr(F.GoogleAccount, "begin", lambda self, redirect, scopes=None: scopes)
    monkeypatch.setattr(y, "connected", lambda: True)
    monkeypatch.setattr(y, "_info", lambda: {"granted": list(y.scopes)})
    monkeypatch.setattr(F.requests, "post", lambda *a, **k: pytest.fail("sent"))
    assert F.WRITE not in y.begin("x") and F.WRITE in y.begin("x", likes=True) and not y.can_rate()
    with pytest.raises(F.ProviderError, match="Allow likes"):
        y.rate("a" * 11, "like")
    monkeypatch.setattr(y, "_info", lambda: {"granted": [F.WRITE]})
    monkeypatch.setattr(y, "credentials", lambda: type("C", (), {"token": "t"})())
    sent = []
    monkeypatch.setattr(F.requests, "post", lambda url, **k: sent.append((url, k["params"])) or Reply(status_code=204))
    y.rate("a" * 11, "like")
    assert sent == [(F.YT + "videos/rate", {"id": "a" * 11, "rating": "like"})] and F.WRITE in y.begin("x")      # signing in again keeps it


def test_twitch_clips_and_messages_need_their_own_yes(twitch, monkeypatch):
    signed_in(twitch)
    monkeypatch.setattr(F.requests, "post", lambda *a, **k: pytest.fail("sent"))
    for go in (lambda: twitch.clip("bee"), lambda: twitch.say("bee", "hi")):
        with pytest.raises(F.ProviderError, match="Allow clips"):
            go()
    signed_in(twitch, scopes=F.TW_ACT.split())
    monkeypatch.setattr(F.requests, "get", lambda url, **k: Reply(status_code=200, body={"data": [{"id": "42"}]}))
    sent, answer = [], {"data": [{"edit_url": "https://clips.twitch.tv/Nice-1/edit"}]}
    monkeypatch.setattr(F.requests, "post", lambda url, **k: sent.append((url, k.get("params") or k.get("json"))) or Reply(status_code=202, body=answer))
    assert twitch.clip("bee").endswith("/Nice-1/edit") and sent[0] == (F.TW + "clips", {"broadcaster_id": "42"})
    answer["data"] = [{"edit_url": "https://evil.example/edit"}]
    with pytest.raises(F.ProviderError, match="no clip"):
        twitch.clip("bee")
    answer["data"] = [{"is_sent": False, "drop_reason": {"message": "Followers only."}}]
    with pytest.raises(F.ProviderError, match="Followers only"):
        twitch.say("bee", "hi")
    assert sent[-1][1]["message"] == "hi" and sent[-1][1]["broadcaster_id"] == "42"
