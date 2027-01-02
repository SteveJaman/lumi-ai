"""The YouTube and Twitch pages (modules/watch.py): your lists, browsing and who may ask. No network, no account."""
import base64
import json
import subprocess
import time
from pathlib import Path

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

    def can_rate(self):
        return False

    def can_act(self):
        return False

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
    assert W.lists("bob") == {"topics": [], "cats": [], "pins": [], "mutes": [], "queue": [], "saved": [], "seen": [], "groups": {}, "history": False}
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


def test_topics_and_pinned_categories_are_yours_and_checked():
    W.change("ann", "topic", {"topic": "  Indie   games ", "on": True})
    W.change("ann", "topic", {"topic": "indie games", "on": True})
    W.change("ann", "cat", {"id": "27471", "name": "Minecraft", "img": "https://evil.test/x.png", "on": True})
    mine = W.lists("ann")
    assert mine["topics"] == ["indie games"] and mine["cats"] == [{"id": "27471", "name": "Minecraft", "img": ""}]
    for do, body in (("topic", {"topic": " ", "on": True}), ("cat", {"id": "../1", "on": True})):
        with pytest.raises(H.ChannelError):
            W.change("ann", do, body)
    assert W.change("ann", "cat", {"id": "27471", "on": False})["cats"] == [] and W.change("ann", "topic", {"topic": "Indie Games"})["topics"] == []


def _video(i, cid, secs="PT9M", at=None, title="A video"):
    return {"id": i * 11, "snippet": {"title": title, "channelId": cid, "publishedAt": at or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "liveBroadcastContent": "none"},
            "contentDetails": {"duration": secs}}


def test_suggestions_are_channels_yours_feature_and_you_do_not_follow(monkeypatch):
    mine, new, quiet = ["UC" + c * 22 for c in "ab"], "UC" + "n" * 22, "UC" + "q" * 22

    class Yt(Account):
        subs = [{"id": c, "name": n} for c, n in zip(mine, ("Ada", "Bea"))]

        def get(self, what, **p):
            self.asked.append((what, p))
            if what == "channelSections":
                if p["channelId"] == mine[1]:
                    raise ProviderError("closed")                  # one that fails doesn't spoil the rest
                return {"items": [{"contentDetails": {"channels": [new, quiet, mine[1], "../x"]}}, {}]}
            if what == "channels":
                return {"items": [{"id": c, "snippet": {"title": c[-1]}, "statistics": {"videoCount": "5", "subscriberCount": "7"}} for c in (new, quiet)]}
            if what == "playlistItems":
                return {"items": [{"contentDetails": {"videoId": i * 11}} for i in ("nms" if p["playlistId"].endswith("n") else "o")]}
            return {"items": [_video("n", new), _video("m", new), _video("s", new, title="x #Shorts"), _video("o", quiet, at="2020-01-01T00:00:00Z")]}
    monkeypatch.setattr(follows, "youtube", Yt())
    got = W.look("youtube", "suggested")
    assert [c["id"] for c in got["channels"]] == [new, quiet] and got["channels"][0]["by"] == ["Ada"]
    assert [v["id"] for v in got["videos"]] == ["n" * 11]          # one per channel, nothing old, no Shorts
    n = len(follows.youtube.asked)
    W.look("youtube", "suggested")
    assert len(follows.youtube.asked) == n


def test_popular_skips_shorts_and_a_section_without_a_chart_is_searched(monkeypatch):
    cid = "UC" + "a" * 22

    class Yt(Account):
        def get(self, what, **p):
            self.asked.append((what, p))
            if p.get("chart"):
                if p.get("videoCategoryId") == "27":
                    raise ProviderError("no chart")
                return {"items": [{"id": "v" * 11}, {"id": "s" * 11}]}
            if what == "search":
                return {"items": [{"id": {"videoId": "v" * 11}}]}
            return {"items": [_video("v", cid), _video("s", cid, "PT30S")]}
    monkeypatch.setattr(follows, "youtube", Yt())
    assert [v["id"] for v in W.look("youtube", "popular", region="JP")["videos"]] == ["v" * 11]
    assert follows.youtube.asked[0][1]["regionCode"] == "JP" and not W._searches
    assert W.look("youtube", "popular", i="27")["videos"] and len(W._searches) == 1
    with pytest.raises(H.ChannelError):
        W.look("youtube", "popular", i="99")


def test_scrolling_popular_asks_the_next_page_and_never_searches(monkeypatch):
    cid = "UC" + "a" * 22

    class Yt(Account):
        def get(self, what, **p):
            self.asked.append((what, p))
            if p.get("chart"):
                i = "w" if p.get("pageToken") == "P2" else "v"
                return {"items": [{"id": i * 11}], **({} if i == "w" else {"nextPageToken": "P2"})}
            return {"items": [_video(i[0], cid) for i in p["id"].split(",")]}
    monkeypatch.setattr(follows, "youtube", Yt())
    monkeypatch.setattr(W, "_yt_search", lambda *a: pytest.fail("the feed must not search"))
    first = W.look("youtube", "popular", page="")                     # 2 charts pages are read to fill the first answer
    assert [v["id"][0] for v in first["videos"]] == ["v", "w"] and first["next"] == ""
    assert [v["id"][0] for v in W.look("youtube", "popular", page="P2")["videos"]] == ["w"]
    assert not W._searches


def test_the_feed_under_a_video_keeps_loading_without_repeats():
    root = Path(__file__).resolve().parents[1]
    r = subprocess.run(["node", str(root / "tests" / "watch_feed.test.mjs")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr


def test_only_known_filters_reach_the_site(monkeypatch):
    a = Account({"search": {"items": []}})
    monkeypatch.setattr(follows, "youtube", a)
    W.look("youtube", "search", q="tea", sort="date", when="week", length="long", lang="../x", region="us", evil="1")
    p = a.asked[0][1]
    assert p["order"] == "date" and p["videoDuration"] == "long" and p["publishedAfter"].endswith(":00:00Z") and p["type"] == "video"
    assert not {"relevanceLanguage", "regionCode", "evil"} & set(p)


def test_twitch_for_you_leaves_out_who_you_follow(monkeypatch):
    class Tw(Account):
        following = [{"id": "bee", "name": "Bee"}]

        def get(self, what, **p):
            self.asked.append((what, p))
            return {"channels/followed": {"data": [{"broadcaster_id": "1", "broadcaster_login": "bee"}]}, "channels": {"data": [{"game_id": "10"}]},
                    "games": {"data": [{"id": g, "name": f"Game {g}"} for g in p.get("id") or [] if g != "11"]},
                    "streams": {"data": [{"user_login": "bee"}, {"user_login": f"new{p.get('game_id')}", "tags": ["Cozy", 5]}, {"user_login": "same"}]},
                    "clips": {"data": [{"id": "NiceClip", "broadcaster_id": "9", "language": "ja", "view_count": 4}, {"id": "OtherClip", "broadcaster_id": "9", "language": "en"}]},
                    "users": {"data": [{"id": "9", "login": "cat"}]}}[what]
    monkeypatch.setattr(follows, "twitch", Tw())
    got = W.look("twitch", "foryou", i="11,12", lang="ja")
    assert [(g["id"], g["yours"], g["pinned"], [s["id"] for s in g["streams"]]) for g in got["groups"]] == [("12", 0, True, ["new12", "same"]), ("10", 1, False, ["new10"])]
    assert {c["id"] for c in got["clips"]} == {"NiceClip"} and got["clips"][0]["login"] == "cat"
    assert all(p.get("language") == "ja" for w, p in follows.twitch.asked if w == "streams")
    with pytest.raises(H.ChannelError):
        W.look("twitch", "foryou", i="1;2")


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
        for path in ("/api/watch", "/api/watch/look?site=twitch&what=categories", "/api/watch/now?kind=tw&id=bee", "/api/watch/comments?id=" + "a" * 11):
            assert (await live.local.get(path)).status == 401
        csrf = await live.register()
        body = {"do": "pin", "channel": TW, "on": True}
        assert (await live.local.post("/api/watch", json=body)).status == 403
        for do in ("rate", "clip", "say"):
            assert (await live.local.post("/api/watch", json={"do": do, "id": "bee", "text": "hi", "rating": "like"})).status == 403
        head = {"X-CSRF-Token": csrf, "Origin": "http://127.0.0.1:5000"}
        r = await live.local.post("/api/watch", json=body, headers=head)
        assert r.status == 200 and (await r.json())["pins"] == [TW]
        assert (await live.local.post("/api/watch", json={"do": "wipe"}, headers=head)).status == 400
        assert (await live.local.get("/api/watch/look?site=twitch&what=categories")).status == 409     # not signed in: says so
    live_lumi(go)


def test_a_platform_page_clears_only_its_own_part():
    holo = {**VIDEO, "id": "b" * 11, "page": "holodex"}
    for item in (VIDEO, holo, {"kind": "tw", "id": "bee", "title": "Live", "who": "Bee"}):
        W.change("ann", "queue", {"item": item, "on": True})
    assert [W.platform(x) for x in W.lists("ann")["queue"]] and {W.platform(x) for x in W.lists("ann")["queue"]} == {"youtube", "holodex", "twitch"}
    W.change("ann", "clear", {"list": "queue", "site": "youtube"})
    assert {W.platform(x) for x in W.lists("ann")["queue"]} == {"holodex", "twitch"}
    W.change("ann", "clear", {"list": "queue"})
    assert W.lists("ann")["queue"] == []


def test_the_facts_under_the_player(monkeypatch):
    monkeypatch.setattr(W, "_dislikes", lambda i: 12)
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    assert W.playing("yt", "a" * 11) == {"dislikes": 12, "can_rate": False, "comments": False}
    v = {"snippet": {"liveBroadcastContent": "live"}, "statistics": {"viewCount": "9"}, "liveStreamingDetails": {"actualStartTime": "2026-01-01T00:00:00Z"}}
    a = Account({"videos": {"items": [v]}, "videos/getRating": {"items": [{"rating": "like"}]}})
    a.can_rate = lambda: True
    monkeypatch.setattr(follows, "youtube", a)
    d = W.playing("yt", "b" * 11)
    assert d["live"] and d["viewers"] is None and d["likes"] is None and d["views"] == 9 and d["rating"] == "like" and d["dislikes"] == 12
    with pytest.raises(H.ChannelError):
        W.playing("yt", "../x")


def test_dislikes_send_only_the_video_and_a_silent_service_is_no_error(monkeypatch):
    import requests
    asked = []

    class R:
        status_code = 200
        def json(self): return {"dislikes": 5, "likes": 1}
    monkeypatch.setattr(requests, "get", lambda url, **k: asked.append(k["params"]) or R())
    assert W._dislikes("a" * 11) == 5 and asked == [{"videoId": "a" * 11}]

    def down(*a, **k):
        raise requests.ConnectionError()
    monkeypatch.setattr(requests, "get", down)
    assert W._dislikes("a" * 11) is None
    monkeypatch.setenv("LUMI_YT_DISLIKES", "0")
    monkeypatch.setattr(requests, "get", lambda *a, **k: pytest.fail("asked"))
    assert W._dislikes("a" * 11) is None


def test_comments_with_a_key_never_show_it(monkeypatch):
    import requests
    monkeypatch.setenv("YOUTUBE_API_KEY", "SECRETKEY")

    def down(url, **k):
        raise requests.ConnectionError(f"{url}?key={k['params']['key']}")
    monkeypatch.setattr(requests, "get", down)
    with pytest.raises(ProviderError) as e:
        W.comments("a" * 11)
    assert "SECRETKEY" not in str(e.value) and e.value.__suppress_context__


def test_what_you_send_is_checked_first(monkeypatch):
    said = []
    follows.twitch.say = lambda i, text: said.append((i, text))
    assert W.act("say", {"id": "bee", "text": "  hi \n there "}) == {"sent": True} and said == [("bee", "hi there")]
    for bad in ({"id": "bee", "text": " "}, {"id": "bee", "text": "x" * 501}, {"id": "../x", "text": "hi"}):
        with pytest.raises(H.ChannelError):
            W.act("say", bad)
    with pytest.raises(H.ChannelError):
        W.act("rate", {"id": "a" * 11, "rating": "love"})


def test_quick_add_reads_a_pasted_link(monkeypatch):
    from modules import home_channels, watch
    monkeypatch.setattr(home_channels, "_fetch", lambda url, follow=True: (200, '{"title": "A video", "author_name": "A channel"}'))
    got = watch.quick("https://youtu.be/dQw4w9WgXcQ?t=1m30s")
    assert (got["item"]["kind"], got["item"]["id"], got["item"]["title"], got["item"]["who"], got["at"]) == ("yt", "dQw4w9WgXcQ", "A video", "A channel", 90)
    assert watch.quick("youtube.com/shorts/dQw4w9WgXcQ")["item"]["id"] == "dQw4w9WgXcQ"
    assert watch.quick("https://holodex.net/watch/dQw4w9WgXcQ")["item"]["page"] == "holodex"
    for link, kind, i in (("https://www.twitch.tv/SomeOne", "tw", "someone"), ("https://twitch.tv/videos/123456789", "vod", "123456789"),
                          ("https://clips.twitch.tv/FunnyClipName-abc", "clip", "FunnyClipName-abc")):
        item = watch.quick(link)["item"]
        assert (item["kind"], item["id"]) == (kind, i)
    for bad in ("", "https://example.com/watch?v=dQw4w9WgXcQ", "file:///etc/passwd", "https://youtube.com/@name", "https://youtube.com.evil.test/watch?v=dQw4w9WgXcQ"):
        with pytest.raises(home_channels.ChannelError):
            watch.quick(bad)


def test_youtube_chat_opens_on_live_chat_and_knows_a_replay(monkeypatch):
    def token(kind):
        return base64.urlsafe_b64encode(b"\x1a\x10a-video-and-chan\x72\x0c\x08" + bytes([kind]) + b"\x18\x00 \x02(\x000\x008").decode()

    chat = {"isReplay": True, "continuations": [{"reloadContinuationData": {"continuation": token(4).replace("=", "%3D")}}]}
    page = 'var x = {"liveChatRenderer":' + json.dumps(chat) + "};"
    monkeypatch.setattr(H, "_fetch", lambda url, follow=True: (200, page))
    assert W._yt_chat("abcdefghijk") == {"token": token(1), "replay": True}
    assert W._every_message("z" * 40) == "z" * 40      # not the shape we know: left alone
    for other in ("<html></html>", '"liveChatRenderer":{"continuations":[]}', '"liveChatRenderer":{broken'):
        monkeypatch.setattr(H, "_fetch", lambda url, follow=True, t=other: (200, t))
        assert W._yt_chat("abcdefghijk") == {}
