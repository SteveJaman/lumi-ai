"""Steam (modules/steam.py) on a made-up Steam folder: no real library, no network, nothing started."""
import asyncio
import os
import struct

import pytest

from modules import agent_tools, hitl_server, steam
from modules.everyday_common import EverydayError, ToolContext


def acf(i, name, flags=4, last=0):
    return f'"AppState"\n{{\n\t"appid"\t\t"{i}"\n\t"name"\t\t"{name}"\n\t"StateFlags"\t"{flags}"\n\t"SizeOnDisk"\t"2000000000"\n\t"LastPlayed"\t"{last}"\n}}'


def binary(d):
    out = b""
    for k, v in d.items():
        k = k.encode() + b"\0"
        out += (b"\0" + k + binary(v) if isinstance(v, dict) else b"\2" + k + struct.pack("<I", v) if isinstance(v, int)
                else b"\1" + k + v.encode() + b"\0")
    return out + b"\x08"


def stats(home_dir):
    """Star Farm: two achievements earned (one only by its bit), one hidden and one open still to get."""
    def one(name, title, hidden="0"):
        return {"name": name, "display": {"name": {"token": "T", "english": title}, "desc": {"english": f"Do {title}"}, "hidden": hidden, "icon": "a" * 40 + ".jpg"}}
    d = home_dir / "appcache" / "stats"
    d.mkdir(parents=True)
    bits = {"0": one("A", "First"), "1": one("B", "Second"), "2": one("C", "Secret", "1"), "31": one("D", "Last")}
    (d / "UserGameStatsSchema_10.bin").write_bytes(binary({"10": {"stats": {"1": {"bits": bits}}}}))
    (d / "UserGameStats_123_10.bin").write_bytes(binary({"cache": {"1": {"data": 3, "AchievementTimes": {"1": 500}}}}))


@pytest.fixture
def home(tmp_path, monkeypatch):
    main, other = tmp_path / "Steam", tmp_path / "Games"
    for d in (main, other):
        (d / "steamapps").mkdir(parents=True)
    esc = str(other).replace("\\", "\\\\")
    (main / "steamapps" / "libraryfolders.vdf").write_text(
        f'"libraryfolders"\n{{\n"0"\n{{\n"path" "{str(main)}"\n}}\n"1"\n{{\n"path"\t"{esc}"\n}}\n}}'.replace(str(main), str(main).replace("\\", "\\\\")))
    (main / "steamapps" / "appmanifest_10.acf").write_text(acf(10, "Star Farm®", last=5), encoding="utf-8")
    (main / "steamapps" / "appmanifest_228980.acf").write_text(acf(228980, "Steamworks Common Redistributables"))
    (main / "steamapps" / "appmanifest_99.acf").write_text("")
    (other / "steamapps" / "appmanifest_20.acf").write_text(acf(20, "Star Racer", flags=6))
    (other / "steamapps" / "appmanifest_30.acf").write_text(acf(30, "Night Diner"))
    cfg = main / "userdata" / "123" / "config"
    cfg.mkdir(parents=True)
    (cfg / "localconfig.vdf").write_text(
        '"UserLocalConfigStore" { "friends" { "555" { "name" "Private Person" } } "Software" { "Valve" { "Steam" { "apps" {'
        ' "10" { "LastPlayed" "100" "Playtime" "90" "Playtime2wks" "30" } "20" { "LastPlayed" "900" "Playtime" "600" } } } } } }')
    art = main / "appcache" / "librarycache" / "10" / "abc"
    art.mkdir(parents=True)
    (art / "library_capsule.jpg").write_bytes(b"\xff\xd8")
    reg = {"RunningAppID": 0, "ActiveUser": 123}
    monkeypatch.setenv("LUMI_STEAM", "1")
    monkeypatch.setenv("LUMI_STEAM_DIR", str(main))
    monkeypatch.setattr(steam, "DATA", str(tmp_path / "data"))
    monkeypatch.setattr(steam, "_reg", lambda path, name: reg.get(name))
    monkeypatch.setattr(steam, "_get", lambda url: (_ for _ in ()).throw(OSError("no network in tests")))
    opened = []
    monkeypatch.setattr(steam, "_open", opened.append)
    monkeypatch.setitem(steam._line, "at", 0.0)
    return reg, opened


def test_library(home):
    games = steam.library()
    assert [(g["id"], g["name"], g["hours"]) for g in games] == [(20, "Star Racer", 10.0), (10, "Star Farm", 1.5), (30, "Night Diner", 0.0)]
    assert games[0]["update"] and games[0]["ready"] and not games[1]["update"]
    assert "Private Person" not in str(games) + steam.library_text()
    assert steam.art(10).endswith("library_capsule.jpg") and steam.art(20) is None


def test_playing_and_the_prompt_line(home):
    reg, _ = home
    assert steam.playing() is None and steam.prompt_line() == ""
    reg["RunningAppID"] = 20
    steam._line["at"] = 0.0
    assert steam.playing()["name"] == "Star Racer" and "Star Racer" in steam.prompt_line()


def test_finding_a_game_by_name(home):
    assert steam.find("night diner")["id"] == 30 and steam.find("racer")["id"] == 20
    with pytest.raises(EverydayError, match="Which one"):
        steam.find("star")
    with pytest.raises(EverydayError, match="isn't installed"):
        steam.find("zork")


def test_play_only_starts_installed_games(home):
    reg, opened = home
    assert steam.command("play diner") == "Starting Night Diner." and opened == ["steam://rungameid/30"]
    with pytest.raises(EverydayError):
        steam.play(777)
    reg["RunningAppID"] = 30
    assert "already running" in steam.command("play diner") and len(opened) == 1


def test_her_tool_asks_first(home):
    _, opened = home
    asked = []

    async def no(name, preview):
        asked.append((name, preview))
        return False

    async def yes(name, preview):
        return True
    assert "declined" in asyncio.run(steam.run_tool("steam_play", {"game": "night diner"}, ToolContext(confirm=no)))
    assert opened == [] and asked[0][1]["game"] == "Night Diner"
    assert "Starting" in asyncio.run(steam.run_tool("steam_play", {"game": "night diner"}, ToolContext(confirm=yes)))
    assert "steam_play" in agent_tools.CONFIRM_REQUIRED_TOOLS and "steam_library" in agent_tools.EVERYDAY_TOOL_NAMES
    assert "steam_library" not in agent_tools.CONFIRM_REQUIRED_TOOLS


def test_store_and_news_are_cleaned(home, monkeypatch):
    pages = {"storesearch": {"items": [{"id": 5, "name": "Hades", "price": {"currency": "USD", "initial": 2499, "final": 624},
                                        "tiny_image": "https://evil.example/x.jpg"}, {"id": 6, "name": "Demo"}]},
             "featured": {"specials": {"items": [{"id": 7, "type": 0, "name": "Deal", "discounted": True, "discount_percent": 50,
                                                  "original_price": 1000, "final_price": 500, "currency": "USD",
                                                  "header_image": "https://shared.akamai.steamstatic.com/a.jpg"}]}},
             "GetNews": {"appnews": {"newsitems": [{"title": "Patch", "url": "javascript:alert(1)", "date": 5,
                                                    "contents": "[b]Big[/b] fix <img src=x> {STEAM_CLAN_IMAGE}/1/a.png now"}]}}}
    monkeypatch.setattr(steam, "_get", lambda url: next(v for k, v in pages.items() if k in url))
    a, b = steam.search("hades")
    assert (a["price"], a["was"], a["off"], a["image"]) == ("$6.24", "$24.99", 75, "") and b["price"] == ""
    assert steam.search("")[0]["image"].startswith("https://shared.") and "50% off" in steam.command("deals")
    n = steam.news(10)[0]
    assert n["text"] == "Big fix now" and n["url"] == ""
    assert n["image"] == "https://clan.akamai.steamstatic.com/images/1/a.png"


def test_store_shelves_take_one_request_for_details_and_never_guess(home, monkeypatch):
    asked = []
    card = lambda i, **k: {"id": i, "type": 0, "name": f"G{i}", "currency": "USD", **k}
    front = {"specials": {"items": [card(1, discounted=True, discount_percent=50, original_price=1000, final_price=500)]},
             "new_releases": {"items": [card(2, final_price=0), card(3, final_price=900)]}, "coming_soon": {"items": [card(4, final_price=0)]}}

    def get(url):
        if "featured" in url:
            return front
        raise OSError
    monkeypatch.setattr(steam, "_get", get)
    monkeypatch.setattr(steam, "store_items", lambda ids: asked.append(list(ids)) or [
        {"appid": 1, "name": "G1", "tagids": [19], "best_purchase_option": {"final_price_in_cents": "500", "original_price_in_cents": "1000", "discount_pct": 50,
                                                                              "active_discounts": [{"discount_end_date": 99}]}},
        {"appid": 3, "name": "G3", "content_descriptorids": [3]},
        {"appid": 4, "name": "G4", "release": {"is_coming_soon": True, "steam_release_date": 77}}])
    monkeypatch.setattr(steam, "_tag_names", lambda: {19: "Action"})
    got = {s["key"]: s["items"] for s in steam.shelves()}
    assert list(got) == ["specials", "new_releases", "coming_soon"] and asked == [[1, 2, 3, 4]]
    deal = got["specials"][0]
    assert (deal["price"], deal["was"], deal["ends"], deal["tags"], deal["cents"]) == ("$5.00", "$10.00", 99, ["Action"], 500)
    assert [g["id"] for g in got["new_releases"]] == [2] and got["new_releases"][0]["price"] == ""     # adult-only left out; no price isn't "Free"
    assert got["coming_soon"][0]["soon"] and got["coming_soon"][0]["price"] == ""
    monkeypatch.setattr(steam, "store_items", lambda ids: (_ for _ in ()).throw(OSError()))
    assert steam.shelves()[0]["items"][0]["price"] == "$5.00"                                          # the front page's own price still shows


def test_front_page_and_browsing(home, monkeypatch):
    asked = []
    pic = "https://shared.akamai.steamstatic.com/store_item_assets/"

    def get(url):
        asked.append(url)
        if "GetTagList" in url:
            return {"response": {"tags": [{"tagid": 1667, "name": "Horror"}]}}
        if "api/featured" in url:
            return {"featured_win": [{"id": 1, "type": 0}, {"id": 9, "type": 1}, {"id": 3, "type": 0}]}
        assert url.startswith("https://store.steampowered.com/search/results/?")
        return {"total_count": 60, "results_html": '<a data-ds-appid="1"></a><a data-ds-appid="2,5"></a><a data-ds-appid="3"></a><a data-ds-appid="1"></a><script>x</script>'}

    def items(ids, shots=False):
        assert shots and 5 not in ids and 9 not in ids
        return [{"appid": i, "name": f"G{i}", "tagids": [1667, 4], "content_descriptorids": [3] if i == 3 else [],
                 "screenshots": {"all_ages_screenshots": [{"filename": f"steam/apps/{i}/ss_a.jpg?t=1"}]}} for i in ids]
    monkeypatch.setattr(steam, "_get", get)
    monkeypatch.setattr(steam, "store_items", items)
    f = steam.front()
    assert [g["id"] for g in f["featured"]] == [1] and set(f["lists"]) == {"specials", "new_releases", "coming_soon", "top_sellers", "cheap"}     # adult-only left out
    assert f["lists"]["cheap"][0]["shots"] == [pic + "steam/apps/1/ss_a.600x338.jpg?t=1"] and f["lists"]["cheap"][0]["tags"] == ["Horror"]
    b = steam.browse("specials", tag="horror", cap="2000", start=25)
    assert (b["next"], b["total"], [g["id"] for g in b["items"]]) == (50, 60, [1])
    last = lambda: [u for u in asked if "search/results" in u][-1]
    assert all(x in last() for x in ("specials=1", "tags=1667", "maxprice=20", "start=25"))
    assert steam.browse("specials", start=50)["next"] == 0
    steam.browse("nonsense&x=1", term="a&b=c", cap="1&y=2")
    assert "term=a%26b%3Dc" in last() and "nonsense" not in last() and "y=2" not in last()
    with pytest.raises(EverydayError, match="category"):
        steam.browse(tag="Nope")
    monkeypatch.setattr(steam, "_get", lambda url: (_ for _ in ()).throw(OSError()))
    with pytest.raises(EverydayError, match="didn't answer"):
        steam.front()


def test_no_network_is_said_plainly(home):
    assert "didn't answer" in steam.command("price hades")


def test_off_switch_and_no_steam(home, monkeypatch):
    monkeypatch.setenv("LUMI_STEAM", "0")
    assert steam.library() == [] and steam.playing() is None and not steam.available() and "can't find" in steam.command("")
    monkeypatch.setenv("LUMI_STEAM", "1")
    monkeypatch.setenv("LUMI_STEAM_DIR", os.path.join("Z:\\", "nope"))
    assert not steam.available()


def test_broken_vdf_does_not_raise():
    assert steam.parse_vdf('"a" { "b" "1" } } } "c" "2" {') == {"a": {"b": "1"}, "c": "2"}


def test_achievements_come_from_steams_files(home, tmp_path, monkeypatch):
    stats(tmp_path / "Steam")
    a = steam.achievements(10)
    assert (a["done"], a["total"]) == (2, 4) and [x["key"] for x in a["items"][:2]] == ["B", "A"] and a["items"][0]["at"] == 500
    secret = next(x for x in a["items"] if x["key"] == "C")
    assert "Secret" not in str(secret) and secret["icon"] == ""
    monkeypatch.setattr(steam, "_get", lambda url: {"achievementpercentages": {"achievements": [{"name": "D", "percent": "40.04"}, {"name": "C", "percent": "3"}]}})
    todo = [x for x in steam.achievements_with_rarity(10)["items"] if not x["done"]]
    assert [(x["key"], x["share"]) for x in todo] == [("D", 40.0), ("C", 3.0)]
    assert steam.achievements(30)["total"] == 0
    assert "2 of 4" in steam.command("achievements star farm") and "Secret" not in steam.command("achievements star farm")


def test_broken_achievement_files_do_not_raise(home, tmp_path):
    stats(tmp_path / "Steam")
    whole = (tmp_path / "Steam" / "appcache" / "stats" / "UserGameStatsSchema_10.bin").read_bytes()
    for cut in (0, 1, 7, 60, len(whole) // 2):
        assert isinstance(steam.parse_binary(whole[:cut]), dict)


def test_games_you_played_but_removed(home, tmp_path, monkeypatch):
    p = tmp_path / "Steam" / "userdata" / "123" / "config" / "localconfig.vdf"
    p.write_text(p.read_text().replace('"20" {', '"40" { "LastPlayed" "700" "Playtime" "120" } "41" { "LastPlayed" "1" } "20" {'))
    asked = []

    def get(url):
        asked.append(url)
        if "GetTagList" in url:
            return {"response": {"tags": [{"tagid": 1, "name": "Farming"}]}}
        return {"response": {"store_items": [{"appid": 40, "name": "Old Quest™", "tagids": [1, 9]}]}}
    monkeypatch.setattr(steam, "_get", get)
    r = steam.everything()
    assert [(g["id"], g["name"], g["hours"], g["ready"]) for g in r["games"]] == [(40, "Old Quest", 2.0, False)]
    assert r["more"]["40"]["tags"] == ["Farming"] and not any("123" in u for u in asked)   # the account is never sent
    before = len(asked)
    assert steam.everything()["games"] and len(asked) == before                            # names are kept
    assert steam.find("old quest", played=True)["id"] == 40


def test_offline_still_shows_the_installed_games(home):
    assert steam.everything()["games"] == [] and set(steam.everything()["more"]) == {"10", "20", "30"}


def test_screenshots_stay_in_their_folder(home, tmp_path):
    d = tmp_path / "Steam" / "userdata" / "123" / "760" / "remote" / "10" / "screenshots"
    (d / "thumbnails").mkdir(parents=True)
    for f in (d / "20260101120000_1.jpg", d / "thumbnails" / "20260101120000_1.jpg", d / "notes.jpg"):
        f.write_bytes(b"\xff\xd8")
    assert [(s["app"], s["file"]) for s in steam.screenshots()] == [(10, "20260101120000_1.jpg")]
    assert "thumbnails" in steam.screenshot(10, "20260101120000_1.jpg", small=True)
    assert steam.screenshot(10, "../../../config/localconfig.vdf") is None and steam.screenshot(10, "notes.jpg") is None


def test_only_steams_own_links_and_never_a_purchase(home):
    _, opened = home
    steam.install(999), steam.uninstall(30), steam.verify(30), steam.guides(30), steam.open_window("friends"), steam.open_window("storefront")
    assert opened == ["steam://install/999", "steam://uninstall/30", "steam://validate/30",
                      "steam://openurl/https://steamcommunity.com/app/30/guides/", "steam://open/friends",
                      "steam://openurl/https://store.steampowered.com/"]
    for fn in (steam.uninstall, steam.verify):
        with pytest.raises(EverydayError):
            fn(777)
    with pytest.raises(EverydayError, match="already"):
        steam.install(30)
    source = open(steam.__file__, encoding="utf-8").read()
    assert "steam://purchase" not in source and "addtocart" not in source.lower()


def test_price_watch(home, monkeypatch):
    price = {"now": "5999"}

    def get(url):
        return {"response": {"store_items": [{"appid": 5, "name": "Hades", "best_purchase_option": {"final_price_in_cents": price["now"]}}]}}
    monkeypatch.setattr(steam, "_get", get)
    assert "Hades" in steam.watch(5) and steam.watching()[0]["drop"] == ""
    price["now"] = "3899"
    w = steam.watching()
    assert (w[0]["price"], w[0]["drop"]) == ("$38.99", "$21.00")
    steam.unwatch(5)
    assert steam.watching() == []


def test_store_page_is_plain_text_and_steam_links_only(home, monkeypatch):
    page = {"5": {"success": True, "data": {
        "name": "Hades", "about_the_game": "<h2>Hi</h2><script>bad()</script><ul><li>One</li><li>Two</li></ul>", "is_free": False,
        "price_overview": {"currency": "USD", "initial": 2499, "final": 624, "discount_percent": 75}, "pc_requirements": [],
        "screenshots": [{"path_thumbnail": "https://evil.example/a.jpg", "path_full": "https://evil.example/a.jpg"},
                        {"path_thumbnail": "https://shared.akamai.steamstatic.com/s.jpg", "path_full": "https://shared.akamai.steamstatic.com/b.jpg"}],
        "movies": [{"name": "T", "hls_h264": "https://evil.example/v.m3u8"}, {"name": "U", "hls_h264": "https://video.akamai.steamstatic.com/v.m3u8"}]}}}
    monkeypatch.setattr(steam, "_get", lambda url: page if "appdetails" in url else {})
    d = steam.store_page(5)
    assert d["about"] == "Hi\n- One\n- Two" and (d["price"], d["was"]) == ("$6.24", "$24.99") and d["players"] is None
    assert len(d["shots"]) == 1 and [m["name"] for m in d["movies"]] == ["U"] and "evil" not in str(d)
    with pytest.raises(EverydayError):
        steam.store_page(6)


def test_downloads_show_how_far_they_are(home, tmp_path):
    p = tmp_path / "Games" / "steamapps" / "appmanifest_30.acf"
    p.write_text(acf(30, "Night Diner", flags=1026).replace('"SizeOnDisk"', '"BytesToDownload" "200"\n"BytesDownloaded" "50"\n"SizeOnDisk"'))
    assert next(g for g in steam.library() if g["id"] == 30)["progress"] == 25
