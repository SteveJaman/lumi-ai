"""The YouTube and Twitch pages (modules/watch.py): your lists, browsing and who may ask. No network, no account."""
import json
import time

import pytest

from modules import follows, watch as W
from modules import home_channels as H
from modules.workspace_hub import ProviderError

YT, TW = "youtube:UC" + "a" * 22, "twitch:bee"
VIDEO = {"kind": "yt", "id": "a" * 11, "title": "Song", "who": "Ada", "cid": YT, "secs": 100}


class Account:
    """Stands in for a read-only sign-in: answers by what is asked, and remembers it."""

    def __init__(self, answers=None, on=True):
        self.answers, self.on, self.asked, self.account = answers or {}, on, [], self

    def connected(self):
        return self.on

    def get(self, what, **p):
        self.asked.append((what, p))
        return self.answers.get(what, {})


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "STATE", str(tmp_path / "watch.json"))
    monkeypatch.setattr(H, "STATE", str(tmp_path / "home_channels.json"))
    monkeypatch.setattr(W, "_kept", {})
    monkeypatch.setattr(W, "_searches", [])
    monkeypatch.setattr(follows, "youtube", Account(on=False))
    monkeypatch.setattr(follows, "twitch", Account(on=False))


def test_lists_belong_to_one_account_and_keep_only_checked_things():
    W.change("ann", "pin", {"channel": YT, "on": True})
    W.change("ann", "group", {"channel": TW, "group": "  Late   night "})
    W.change("ann", "queue", {"item": {**VIDEO, "evil": "<script>"}, "on": True})
    mine = W.lists("ann")
    assert mine["pins"] == [YT] and mine["groups"] == {TW: "Late night"} and "evil" not in mine["queue"][0]
    assert W.lists("bob") == {"pins": [], "mutes": [], "queue": [], "saved": [], "seen": [], "groups": {}, "history": False}
    W.change("ann", "group", {"channel": TW, "group": ""})
    W.change("ann", "queue", {"item": VIDEO, "on": False})
    assert W.lists("ann")["groups"] == {} and W.lists("ann")["queue"] == []
    for do, body in (("pin", {"channel": "youtube:../x"}), ("queue", {"item": {"kind": "yt", "id": "a/../b"}, "on": True}),
                     ("save", {"item": None, "on": True}), ("clear", {"list": "saved"}), ("wipe", {})):
        with pytest.raises(H.ChannelError):
            W.change("ann", do, body)


def test_continue_watching_is_off_until_you_turn_it_on():
    seen = lambda pos: W.change("ann", "seen", {"item": VIDEO, "pos": pos})["seen"]
    assert seen(40) == []
    W.change("ann", "history", {"on": True})
    assert seen(40)[0]["pos"] == 40 and len(seen(50)) == 1
    assert abs(W.lists("ann")["seen"][0]["at"] - time.time()) < 60
    assert seen(97) == []                                            # watched to the end: nothing to continue
    seen(10)
    assert W.change("ann", "clear", {"list": "seen"})["seen"] == []


def test_a_damaged_file_is_an_empty_list_not_a_crash(tmp_path):
    (tmp_path / "watch.json").write_text(json.dumps({"ann": {"queue": [{"kind": "yt", "id": "no"}, 5, VIDEO], "pins": "x", "groups": [1]}}))
    assert [v["id"] for v in W.lists("ann")["queue"]] == ["a" * 11] and W.lists("ann")["pins"] == []


def test_muted_channels_make_no_alert():
    W.change("ann", "mute", {"channel": TW, "on": True})
    assert W.muted("twitch") == {"bee"} and W.muted("youtube") == set()


def test_browsing_without_a_sign_in_says_so_but_a_channel_still_opens():
    with pytest.raises(ProviderError, match="Sign in to YouTube"):
        W.look("youtube", "search", q="music")
    assert W.look("twitch", "channel", i="bee")["channel"]["name"] == "bee" and not follows.twitch.asked


def test_a_search_is_cached_and_counted(monkeypatch):
    a = Account({"search": {"items": [{"id": {"videoId": "v" * 11}}, {"id": {"channelId": "UC" + "a" * 22}, "snippet": {"title": "Ada"}}]},
                 "videos": {"items": [{"id": "v" * 11, "snippet": {"title": "Song", "channelId": "UC" + "a" * 22, "liveBroadcastContent": "none"},
                                       "contentDetails": {"duration": "PT1M5S"}, "status": {"embeddable": False}}]}})
    monkeypatch.setattr(follows, "youtube", a)
    got = W.look("youtube", "search", q=" Night  music ")
    assert got["videos"][0]["secs"] == 65 and got["videos"][0]["embed"] is False and got["channels"][0]["name"] == "Ada"
    W.look("youtube", "search", q="night music")
    assert [w for w, _ in a.asked] == ["search", "videos"]
    for n in range(W.SEARCHES_A_DAY - 1):
        W.look("youtube", "search", q=f"q{n}")
    with pytest.raises(ProviderError, match="searches"):
        W.look("youtube", "search", q="one more")


def test_twitch_answers_are_checked_and_pictures_come_from_twitch(monkeypatch):
    monkeypatch.setattr(follows, "twitch", Account({
        "users": {"data": [{"id": "7", "display_name": "Bee", "profile_image_url": "https://evil.test/x.png"}]},
        "streams": {"data": [{"user_login": "bee", "user_name": "Bee", "title": "Hi", "viewer_count": 3}, {"user_login": "../x"}]},
        "videos": {"data": [{"id": "1234567", "title": "Old", "duration": "1h2m3s"}, {"id": "x"}]},
        "clips": {"data": [{"id": "NiceClip", "title": "Jump", "duration": 28.4}]}}))
    got = W.look("twitch", "channel", i="bee")
    assert got["channel"]["img"] == "" and got["stream"]["viewers"] == 3
    assert [v["secs"] for v in got["past"]] == [3723] and got["clips"][0]["secs"] == 28
    for site, what, i in (("twitch", "channel", "../x"), ("twitch", "category", "x"), ("kick", "search", ""), ("twitch", "playlist", "a" * 20)):
        with pytest.raises(H.ChannelError):
            W.look(site, what, i=i)


def test_the_routes_need_login_csrf_and_this_pc(live_lumi):
    async def go(live):
        from modules import socketIO
        assert not any(p.startswith("/api/watch") for _, p in socketIO._REMOTE_API_ALLOW)
        for path in ("/api/watch", "/api/watch/look?site=twitch&what=categories"):
            assert (await live.local.get(path)).status == 401
        csrf = await live.register()
        body = {"do": "pin", "channel": TW, "on": True}
        assert (await live.local.post("/api/watch", json=body)).status == 403
        head = {"X-CSRF-Token": csrf, "Origin": "http://127.0.0.1:5000"}
        r = await live.local.post("/api/watch", json=body, headers=head)
        assert r.status == 200 and (await r.json())["pins"] == [TW]
        assert (await live.local.post("/api/watch", json={"do": "wipe"}, headers=head)).status == 400
        assert (await live.local.get("/api/watch/look?site=twitch&what=categories")).status == 409     # not signed in: says so
    live_lumi(go)
