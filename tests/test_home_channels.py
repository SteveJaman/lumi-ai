"""YouTube and Twitch on Home (modules/home_channels.py): made-up pages, no network."""
import json

import pytest

from modules import home_channels as H

A, B = "UC" + "a" * 22, "UC" + "b" * 22


def page(cid="", name="", video="", live=False):
    link = f"https://www.youtube.com/watch?v={video}" if video else f"https://www.youtube.com/channel/{cid}"
    return (f'<link rel="canonical" href="{link}"><meta property="og:title" content="{name}">'
            + ('"isLiveNow":true' if live else ""))


def feed(*rows):
    return ('<?xml version="1.0"?><feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns="http://www.w3.org/2005/Atom">'
            + "".join(f'<entry><yt:videoId>{v}</yt:videoId><title>{t}</title><link href="https://www.youtube.com/{p}/{v}"/>'
                      f'<published>{at}</published></entry>' for v, t, p, at in rows) + "</feed>")


@pytest.fixture(autouse=True)
def web(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "STATE", str(tmp_path / "home_channels.json"))
    monkeypatch.setattr(H, "_kept", {})
    pages = {"youtube.com/@ada": (200, page(A, "Ada &amp; Co")), "twitch.tv/bee": (200, '<meta property="og:title" content="Bee - Twitch"/>'),
             "twitch.tv/nobody": (200, "<title>Twitch</title>")}
    asked = []

    def fetch(url, follow=True):
        asked.append(url)
        hit = next((v for k, v in pages.items() if url.endswith(k)), None)
        if hit is None:
            return 404, ""
        if isinstance(hit, Exception):
            raise hit
        return hit
    monkeypatch.setattr(H, "_fetch", fetch)
    pages["asked"] = asked
    from modules import follows
    monkeypatch.setattr(follows, "youtube", follows.YouTube(follows.YouTubeAccount(str(tmp_path))))
    monkeypatch.setattr(follows, "twitch", follows.Twitch(str(tmp_path)))
    monkeypatch.delenv("TWITCH_CLIENT_ID", raising=False)
    return pages


def test_channels_are_added_by_link_or_name_and_removed():
    H.add("youtube", " https://www.youtube.com/@ada/videos?x=1 ")
    H.add("twitch", "https://www.twitch.tv/Bee")
    assert H.load() == {"youtube": [{"id": A, "name": "Ada & Co"}], "twitch": [{"id": "bee", "name": "Bee"}], "alerts": True}
    with pytest.raises(H.ChannelError, match="already"):
        H.add("youtube", "@ada")
    H.remove("youtube", A)
    assert H.load()["youtube"] == [] and H.load()["twitch"]


@pytest.mark.parametrize("site,text,says", [
    ("youtube", "@gone", "no channel"), ("youtube", "https://youtu.be/abcdefghijk", "a video"), ("youtube", "http://evil.test/@ada", "Paste|no channel"),
    ("youtube", "", "Paste"), ("twitch", "nobody", "no channel"), ("twitch", "https://evil.test/bee", "Paste"), ("twitch", "a b", "Paste"),
    ("myspace", "tom", "Unknown")])
def test_what_is_not_a_channel_is_refused_and_not_saved(web, site, text, says):
    with pytest.raises(H.ChannelError, match=says):
        H.add(site, text)
    assert H.load() == {"youtube": [], "twitch": [], "alerts": True}
    assert all(u.startswith(("https://www.youtube.com/", "https://www.twitch.tv/")) for u in web["asked"])


def test_live_first_then_newest_and_shorts_left_out(web, tmp_path):
    (tmp_path / "home_channels.json").write_text(json.dumps({"youtube": [{"id": A, "name": "Ada"}, {"id": B, "name": "Bo"}],
                                                             "twitch": [{"id": "off", "name": "Off"}, {"id": "bee", "name": "Bee"}, {"id": "../x"}]}))
    web[f"channel_id={A}"] = (200, feed(("v" * 11, "Old", "watch", "2026-01-01T00:00:00+00:00"), ("s" * 11, "Short", "shorts", "2026-02-09T00:00:00+00:00")))
    web[f"channel_id={B}"] = (200, feed(("n" * 11, "New", "watch", "2026-02-01T00:00:00+00:00"), ("l" * 11, "On air", "watch", "2026-02-02T00:00:00+00:00")))
    web[f"{A}/live"] = (200, page(name="Planned", video="p" * 11))                       # only planned: not live
    web[f"{B}/live"] = (200, page(name="On air", video="l" * 11, live=True))
    web["live_user_bee-440x248.jpg"] = (200, "")
    web["live_user_off-440x248.jpg"] = (302, "")
    s = H.snapshot()
    assert [(v["title"], v["live"]) for v in s["youtube"]["videos"]] == [("On air", True), ("New", False), ("Old", False)]
    assert [(c["id"], c["live"]) for c in s["twitch"]["channels"]] == [("bee", True), ("off", False)]
    n = len(web["asked"])
    H.snapshot()
    assert len(web["asked"]) == n                                                        # kept, not asked again


def test_the_videos_page_stands_in_for_a_feed_that_fails(web):
    def lockup(vid, title, ago):
        parts = [{"text": {"content": "670K"}, "accessibilityLabel": "670 thousand views"}, {"text": {"content": "x"}, "accessibilityLabel": ago}]
        return {"richItemRenderer": {"content": {"lockupViewModel": {"contentId": vid, "metadata": {"lockupMetadataViewModel": {
            "title": {"content": title}, "metadata": {"rows": [{"metadataParts": parts}]}}}}}}}
    data = {"tabs": [lockup("a" * 11, "One", "3 hours ago"), lockup("b" * 11, "Two", "9 days ago"), lockup("bad", "No", "1 day ago")]}
    web[f"channel_id={A}"] = (503, "")
    web[f"{A}/videos"] = (200, f"<script>var ytInitialData = {json.dumps(data)};</script>")
    one, two = H._videos(A)
    assert (one["title"], two["title"]) == ("One", "Two") and one["at"] > two["at"] > "20"
    web[f"{A}/videos"] = (200, "<html>something new</html>")
    with pytest.raises(OSError):
        H._videos(A)


def test_both_versions_of_the_live_page_are_read(web):
    head = page(video="l" * 11) + '<meta content="On air" name="title">'
    head = head.replace('<meta property="og:title" content="">', "")
    for body, live in (('"isLive":true', True), ('"isLive":true "status":"LIVE_STREAM_OFFLINE"', False), ("", False)):
        web[f"{A}/live"] = (200, head + body)
        got = H._youtube_live(A)
        assert (got and got["title"]) == ("On air" if live else None)


def test_a_site_that_does_not_answer_is_named_not_called_offline(web, tmp_path):
    (tmp_path / "home_channels.json").write_text(json.dumps({"youtube": [{"id": A, "name": "Ada"}], "twitch": [{"id": "bee", "name": "Bee"}]}))
    web["live_user_bee-440x248.jpg"] = OSError("down")
    web[f"channel_id={A}"] = OSError("down")
    s = H.snapshot()
    assert s["twitch"]["quiet"] == ["Bee"] and s["twitch"]["channels"][0]["live"] is None and s["youtube"]["quiet"] == ["Ada"]


def test_the_routes_need_login_csrf_and_this_pc(live_lumi):
    async def go(live):
        from modules import socketIO
        assert not any(p.startswith("/api/home") for _, p in socketIO._REMOTE_API_ALLOW)
        assert (await live.local.get("/api/home/channels")).status == 401
        csrf = await live.register()
        body = {"do": "add", "site": "twitch", "channel": "bee"}
        assert (await live.local.post("/api/home/channels", json=body)).status == 403
        head = {"X-CSRF-Token": csrf, "Origin": "http://127.0.0.1:5000"}
        r = await live.local.post("/api/home/channels", json=body, headers=head)
        assert r.status == 200 and (await r.json())["twitch"]["channels"][0]["name"] == "Bee"
        r = await live.local.post("/api/home/channels", json={**body, "do": "wipe"}, headers=head)
        assert r.status == 400
    live_lumi(go)
