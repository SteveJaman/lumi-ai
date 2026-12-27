"""Seasonal looks: the date rules (node), the shipped files, and the one greeting (docs/seasonal-experiences.md)."""
import json
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from modules import seasonal
from tests.conftest import LOCAL

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "web" / "art" / "seasonal"
XMAS = date(2026, 12, 20)


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


@pytest.fixture
def greet(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_SEASONAL", "1")
    monkeypatch.setattr(seasonal, "PATH", str(tmp_path / "greetings.json"))
    from modules import activity_feed, chats, gaming_mode, personas, shadow
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    monkeypatch.setattr(activity_feed, "snapshot", lambda: {"current": None})
    monkeypatch.setattr(personas, "active_custom", lambda: None)
    monkeypatch.setattr(chats, "group_members", lambda: [])
    monkeypatch.setattr(shadow, "active", lambda: False)
    seasonal.reset()
    yield SimpleNamespace(AI_thinking=False)
    seasonal.reset()


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_date_rules():
    r = subprocess.run(["node", str(ROOT / "tests" / "seasonal.test.mjs")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


def island_moods():
    js = read("island", "src", "seasonal_island.js")
    return {w: re.findall(r"'([a-z]+)'", re.search(rf"\b{w}: \[([^\]]*)\]", js).group(1)) for w in ("lumi", "lux")}


def test_the_island_has_the_same_rules_and_pictures():
    from scripts import sync_themes
    files = sync_themes.season_files()
    for src, dst in files:
        assert Path(src).read_bytes() == Path(dst).read_bytes(), "run python scripts/sync_themes.py"
    assert {str(p) for p in (ROOT / "island" / "src" / "seasonal").rglob("*") if p.is_file()} == {str(Path(d)) for _, d in files}
    css, js = read("island", "src", "seasonal_island.css"), read("island", "src", "seasonal_island.js")
    for path in re.findall(r"url\(([^)]+)\)", css):
        assert (ROOT / "island" / "src" / path).is_file(), path
    # New Year only; the dates live in the calendar; nothing leaves the Island; no loop
    assert "const LOOKS = ['new-year'];" in js and not re.search(r"getMonth\(\) *===|setInterval|https?://", js)
    assert "animation" not in css
    # pictures only: it never styles an approval's words or buttons, or the chat's stickers
    assert not re.search(r"#preview|#tool|\.btn|\.stk", css)
    for page in ("index.html", "pet.html"):
        assert '<script type="module" src="seasonal_island.js"></script>' in read("island", "src", page)


def test_every_bundle_is_whole_and_ships_nothing_extra():
    calendar = json.loads((ART / "calendar.json").read_text(encoding="utf-8"))
    ids = [t["id"] for t in calendar["themes"]]
    assert len(ids) == len(set(ids))
    used = set()
    for name in json.loads((ART / "registry.json").read_text(encoding="utf-8"))["bundles"]:
        assert name in ids and next(t for t in calendar["themes"] if t["id"] == name)["stage"] == "ready"
        theme = json.loads((ART / name / "theme.json").read_text(encoding="utf-8"))
        assert theme["id"] == name and theme["version"] == 1
        from_web = {p.name for p in (ROOT / "web" / "art").glob("*.webp")} | {"office-room.webp"}
        assert set(theme.get("scenes", {})) <= from_web, "a scene nothing shows"
        for path in [*theme["assets"].values(), *theme.get("scenes", {}).values(), *theme.get("pages", {}).values()]:
            f = ROOT / "web" / "art" / path[7:] if path.startswith("shared/") else ART / name / path
            assert f.is_file(), path
            used.add(f.resolve())
        for who, moods in island_moods().items():                  # the Island and the pet name theirs by mood
            for f in [ART / name / "figures" / f"{who}{'-' + m if m else ''}.webp" for m in ["", *moods]]:
                if name == "new-year":
                    assert f.is_file(), f
                    used.add(f.resolve())
    shipped = {p.resolve() for p in ART.rglob("*") if p.suffix in (".svg", ".webp", ".png")}
    assert shipped <= used, "art nothing uses"


def test_the_svgs_are_plain_pictures():
    for svg in ART.rglob("*.svg"):
        s = svg.read_text(encoding="utf-8")
        assert not re.search(r"<script|\son\w+=|<foreignObject|<!ENTITY", s, re.I), svg
        assert not re.search(r"(?:href|src)=[\"'](?!#|data:image/)", s), svg
        assert not re.search(r"url\(\s*[\"']?(?!#|data:image/)", s), svg


def test_the_lunar_table_has_its_sources():
    t = json.loads((ART / "lunar-new-year.json").read_text(encoding="utf-8"))
    assert set(t["regions"]) == {"VN", "CN"} and t["sources"]["CN"] and t["sources"]["VN"]
    assert t["regions"]["VN"]["2030"] == "02-02" and t["regions"]["CN"]["2030"] == "02-03"


def test_the_look_stays_out_of_the_theme_engine():
    manager, css = read("web", "seasonal_manager.js"), read("web", "seasonal.css")
    for word in ("data-lumi-theme=", "dataset.lumiTheme", "dataset.theme ", "setInterval", "http://", "https://"):
        assert word not in manager, word
    assert manager.count("setTimeout(refresh") == 1
    assert "seasonal" not in read("web", "theme-engine.js") + read("web", "theme-init.js")
    assert "infinite" not in css
    # the dates live in the calendar, not in the page
    assert not re.search(r"getMonth\(\) *===|inSeason", read("web", "shell_revamp.js") + manager)


def test_a_birthday_never_leaves_the_browser():
    app, manager = read("web", "app.js"), read("web", "seasonal_manager.js")
    assert "birthdayMD" not in app + read("modules", "seasonal.py") + read("modules", "socketIO.py")
    assert manager.count("fetch(") == 1 and "fetch(BASE + path" in manager
    assert "season: seasonal.greeting()" in app


def test_only_a_real_occurrence_counts():
    assert seasonal.occurrence("christmas", XMAS) == {"key": "christmas:2026", "title": "Christmas"}
    assert seasonal.occurrence("christmas", date(2026, 12, 14)) is None
    assert seasonal.occurrence("christmas", date(2026, 12, 31)) is None
    for d in (date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 2)):         # one occurrence across the year
        assert seasonal.occurrence("new-year", d) == {"key": "new-year:2026", "title": "New Year"}
    assert seasonal.occurrence("new-year", date(2027, 1, 3)) is None and seasonal.occurrence("new-year", date(2026, 12, 30)) is None
    for bad in ("new-year", "birthday", "../x", "", None, 3, ["christmas"], "x" * 90):
        assert seasonal.occurrence(bad, date(2026, 12, 28)) is None


def test_one_greeting_per_person_and_occurrence(greet, monkeypatch):
    assert seasonal.offer(greet, 1, "christmas", "hey, how are you?", XMAS)
    note = seasonal.note("hey, how are you?")
    assert "Christmas" in note
    seasonal.delivered("I'm good! Found a little time to relax today?")
    from modules import shadow
    monkeypatch.setattr(shadow, "active", lambda: True)                       # the other sister, or another tab
    assert not seasonal.offer(greet, 1, "christmas", "morning!", XMAS)
    assert seasonal.offer(greet, 2, "christmas", "morning!", XMAS)            # someone else
    assert seasonal.offer(greet, 1, "christmas", "morning!", date(2027, 12, 20))


def test_a_reply_that_never_came_does_not_use_it_up(greet):
    seasonal.offer(greet, 1, "christmas", "hello", XMAS)
    assert seasonal.note("hello")
    for failed in ("", "...", None, "Something went wrong talking to my own model — check the terminal for the error."):
        seasonal.delivered(failed)
    assert seasonal.offer(greet, 1, "christmas", "hello again", XMAS)


def test_the_offer_belongs_to_its_message(greet):
    seasonal.offer(greet, 1, "christmas", "hello", XMAS)
    assert seasonal.note("something from Discord") == ""
    seasonal.delivered("a reply without it")
    assert not Path(seasonal.PATH).exists()


@pytest.mark.parametrize("text", ["!stream_on", "my grandma died today", "I feel so alone", "fix this error for me", "", "x" * 300,
                                  "```python\nprint(1)\n```", "open Notepad", "I'm at the hospital"])
def test_not_at_the_wrong_moment(greet, text):
    assert not seasonal.offer(greet, 1, "christmas", text, XMAS)


def test_not_while_something_is_going_on(greet, monkeypatch):
    from modules import activity_feed, chats, gaming_mode, personas
    monkeypatch.setattr(activity_feed, "snapshot", lambda: {"current": {"goal": "x"}})
    assert not seasonal.offer(greet, 1, "christmas", "hi", XMAS)
    monkeypatch.setattr(activity_feed, "snapshot", lambda: {"current": None})
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: True)
    assert not seasonal.offer(greet, 1, "christmas", "hi", XMAS)
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    monkeypatch.setattr(personas, "active_custom", lambda: {"id": "mine"})     # your own characters never do
    assert seasonal.offer(greet, 1, "christmas", "hi", XMAS) and seasonal.note("hi") == ""
    monkeypatch.setattr(personas, "active_custom", lambda: None)
    monkeypatch.setattr(chats, "group_members", lambda: ["lumi", "mine"])
    assert seasonal.offer(greet, 1, "christmas", "hi", XMAS) and seasonal.note("hi") == ""
    monkeypatch.setenv("LUMI_SEASONAL", "0")
    assert not seasonal.offer(greet, 1, "christmas", "hi", XMAS)


def test_the_note_joins_the_turns_notes_not_her_prompt(greet, monkeypatch):
    from modules import curiosity, live_knowledge, mood_engine, prompter as P
    p = P.Prompter.__new__(P.Prompter)
    p.signals, p.agent_mode_enabled = SimpleNamespace(history=[{"role": "user", "content": "hello there"}]), False
    monkeypatch.setattr(p, "gather_injections", lambda *a, **k: "RULES\n=== SYSTEM CLOCK — X ===\nnoon\nmemory", raising=False)
    monkeypatch.setattr(P, "get_chat_system_prompt", lambda: "SYS")
    for m, name in ((mood_engine, "cue"), (curiosity, "pending_cue"), (live_knowledge, "news_block")):
        monkeypatch.setattr(m, name, lambda *a, **k: "")
    plain = p.conversational_request("hello there", tier="sonnet")["messages"]
    seasonal.offer(greet, 1, "christmas", "hello there", XMAS)
    with_note = p.conversational_request("hello there", tier="sonnet")["messages"]
    changed = [i for i, (a, b) in enumerate(zip(plain, with_note)) if "Christmas time" in b["content"]]
    assert len(plain) == len(with_note) and len(changed) == 1
    assert changed[0] != 0 and plain[0]["content"] == with_note[0]["content"]


def test_new_year_uses_one_occurrence_and_respects_quiet_rules(live_lumi, greet, monkeypatch):
    from modules import gaming_mode

    for day in (date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 2)):
        assert seasonal.occurrence("new-year", day)["key"] == "new-year:2026"
    assert seasonal.occurrence("new-year", date(2027, 1, 3)) is None

    async def scenario(live):
        await live.register()
        monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
        signals = live.srv.signals
        for flag in ("do_not_disturb", "call_active", "human_speaking", "AI_speaking"):
            setattr(signals, flag, True)
            response = await live.local.get("/api/status")
            assert (await response.json())["seasonal_quiet"] is True
            setattr(signals, flag, False)
        monkeypatch.setattr(gaming_mode, "is_enabled", lambda: True)
        response = await live.local.get("/api/status")
        assert (await response.json())["seasonal_quiet"] is True
        monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
        response = await live.local.get("/api/status")
        assert (await response.json())["seasonal_quiet"] is False

    live_lumi(scenario)


def test_the_web_chat_offers_it_and_keeps_it_out_of_the_history(live_lumi, greet, monkeypatch):
    import modules.prompter as prompter
    from datetime import datetime
    monkeypatch.setattr(prompter, "_get_local_now", lambda: datetime(2026, 12, 20, 12))

    async def scenario(live):
        h = {"Origin": LOCAL, "X-CSRF-Token": await live.register()}
        live.srv.signals.history = []
        r = await live.local.post("/api/chat/send", json={"text": "hey you", "season": "christmas"}, headers=h)
        assert r.status == 200
        assert "christmas" not in json.dumps(live.srv.signals.history)
        assert "Christmas" in seasonal.note("hey you")
        for bad in ({"text": "hey you", "season": {"id": "christmas"}}, {"text": "hey you", "season": "../calendar"}, {"text": "hey you"},
                    {"sticker": "happy", "season": "christmas"}):
            seasonal.reset()
            r = await live.local.post("/api/chat/send", json=bad, headers=h)
            assert r.status == 200
            assert seasonal.note("hey you") == ""
        for path, kind in (("calendar.json", "application/json"), ("christmas/icons/lumi.svg", "image/svg+xml"), ("christmas/characters/lux.webp", "image/webp")):
            r = await live.local.get(f"/web/art/seasonal/{path}")
            assert r.status == 200 and r.headers["Content-Type"].startswith(kind)
    live_lumi(scenario)
