"""Steam (modules/steam.py) on a made-up Steam folder: no real library, no network, nothing started."""
import asyncio
import os

import pytest

from modules import agent_tools, hitl_server, steam
from modules.everyday_common import EverydayError, ToolContext


def acf(i, name, flags=4, last=0):
    return f'"AppState"\n{{\n\t"appid"\t\t"{i}"\n\t"name"\t\t"{name}"\n\t"StateFlags"\t"{flags}"\n\t"SizeOnDisk"\t"2000000000"\n\t"LastPlayed"\t"{last}"\n}}'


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
