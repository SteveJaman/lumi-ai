"""The desktop pet: where it floats (modules/desktop_pet.py), the tool kinds it
shows (modules/tool_status.py), the AI_tool flag, and the Island files for it."""
import asyncio
import functools
import json
import os
import re
import types
from pathlib import Path

import pytest

from modules import desktop_pet, tool_status
from modules.hitl_server import HITLServer
from signals import Signals

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ISLAND = os.path.join(ROOT, "island")


# ── tool kinds ─────────────────────────────────────────────────────

@pytest.mark.parametrize("name,kind", [
    ("web_search", "search"), ("browse_url", "browser"), ("browser_click", "browser"),
    ("media_play_playlist", "music"), ("music_compose", "music"), ("recall_memory", "memory"),
    ("search_library", "library"), ("read_file", "file"), ("write_file", "file"),
    ("run_command", "terminal"), ("calendar_next_event", "calendar"), ("reschedule_event", "calendar"),
    ("triage_inbox", "mail"), ("auto_draft_reply", "mail"), ("calculate", "math"),
    ("capture_screen_context", "screen"), ("timer_start", "timer"), ("task_add", "task"),
    ("sdk__mine_block", "game"), ("vtube_set_expression", "avatar"), ("find_jobs", "jobs"),
    ("sports_scores", "sports"), ("something_new", "tool"), ("", "tool"),
])
def test_tool_kinds(name, kind):
    d = tool_status.describe(name)
    assert d["kind"] == kind and d["label"] and d["tool"] == name


def test_every_kind_has_an_icon_on_the_pet():
    js = open(os.path.join(ISLAND, "src", "pet.js"), encoding="utf-8").read()
    icons = set(re.findall(r"^\s{4}(\w+): SVG\(", js, re.M))
    assert tool_status.KINDS <= icons and "thinking" in icons


# ── placement ──────────────────────────────────────────────────────

@pytest.mark.parametrize("title,editor", [
    ("main.py - Lumi-master - Visual Studio Code", True),
    ("● island.js - Lumi - Visual Studio Code", True),
    ("notes.md - Cursor", True),
    ("prompter.py – Lumi – PyCharm", True),
    ("Cursor - The AI Code Editor — Mozilla Firefox", False),
    ("Code review tips - YouTube — Mozilla Firefox", False),
    ("Discord", False), ("", False),
])
def test_code_editor_is_read_from_the_app_name(title, editor):
    assert desktop_pet.is_code_editor(title) is editor


def test_chat_beats_coding_beats_corner():
    code = "x.py - Visual Studio Code"
    assert desktop_pet.spot_for(code, watcher_on=True, chatting=True) == "chat"
    assert desktop_pet.spot_for(code, watcher_on=True, chatting=False) == "coding"
    assert desktop_pet.spot_for(code, watcher_on=False, chatting=False) == "corner"
    assert desktop_pet.spot_for("Discord", watcher_on=True, chatting=False) == "corner"


def test_chatting_means_a_recent_message_or_her_turn():
    s = types.SimpleNamespace(AI_thinking=False, AI_speaking=False, last_message_time=1000.0)
    assert desktop_pet.chatting(s, now=1000.0 + desktop_pet.CHAT_WINDOW_S - 1)
    assert not desktop_pet.chatting(s, now=1000.0 + desktop_pet.CHAT_WINDOW_S + 1)
    s.AI_speaking = True
    assert desktop_pet.chatting(s, now=99999.0)
    s.AI_speaking, s.last_message_time = False, 0
    assert not desktop_pet.chatting(s, now=5.0)


def test_the_window_title_is_read_only_with_the_watcher_on():
    s = types.SimpleNamespace(AI_thinking=False, AI_speaking=False, last_message_time=0)

    def never():
        raise AssertionError("read the title with the watcher off")
    assert desktop_pet.current_spot(s, title_fn=never, watcher=False) == "corner"
    assert desktop_pet.current_spot(s, title_fn=lambda: "a.py - Cursor", watcher=True) == "coding"


def test_lumi_pet_off_and_pet_get(monkeypatch):
    handlers, sent, pushed = {}, [], []

    async def send(ws, msg):
        sent.append(msg)
    monkeypatch.setenv("LUMI_PET", "0")
    desktop_pet.install(object(), lambda n, f: handlers.__setitem__(n, f), send, pushed.append, start=True)
    asyncio.run(handlers["pet_get"](None, {"id": 3}))
    assert sent == [{"type": "pet_place", "id": 3, "spot": "corner", "enabled": False}]
    assert pushed == []


# ── the AI_tool flag ───────────────────────────────────────────────

def test_ai_tool_is_a_watched_flag():
    class S:
        __setattr__ = Signals.__setattr__
    s, seen = S(), []
    s.on_state_change = lambda sig: seen.append(getattr(sig, "AI_tool", None))
    s.AI_tool = "web_search"
    s.AI_tool = ""
    assert seen == ["web_search", ""]


def test_status_message_priorities():
    s = types.SimpleNamespace(AI_speaking=False, AI_thinking=True, AI_tool="")
    assert HITLServer.status_message(s) == {"type": "lumi_status", "state": "thinking", "speaker": "lumi"}
    s.AI_tool = "calculate"
    assert HITLServer.status_message(s)["tool"]["kind"] == "math"
    s.AI_speaking = True
    assert HITLServer.status_message(s) == {"type": "lumi_status", "state": "speaking"}
    s.AI_speaking = s.AI_thinking = False
    s.AI_tool = ""
    assert HITLServer.status_message(s)["state"] == "idle"


def test_dispatch_sets_the_tool_while_it_runs_and_clears_it_after():
    from modules.prompter import Prompter
    seen = []
    fake = types.SimpleNamespace(signals=types.SimpleNamespace(AI_tool=""), _driver="chat")
    fake._set_tool = functools.partial(Prompter._set_tool, fake)

    async def ok(name, args):
        seen.append(fake.signals.AI_tool)
        return "done"

    async def boom(name, args):
        seen.append(fake.signals.AI_tool)
        raise RuntimeError("tool broke")

    fake._run_tool = ok
    assert asyncio.run(Prompter._dispatch_tool_call(fake, "read_file", {})) == "done"
    fake._run_tool = boom
    with pytest.raises(RuntimeError):
        asyncio.run(Prompter._dispatch_tool_call(fake, "web_search", {}))
    assert seen == ["read_file", "web_search"] and fake.signals.AI_tool == ""


# ── the Island files ───────────────────────────────────────────────

def test_island_has_a_click_through_pet_window():
    conf = json.load(open(os.path.join(ISLAND, "src-tauri", "tauri.conf.json"), encoding="utf-8"))
    pet = next(w for w in conf["app"]["windows"] if w["label"] == "pet")
    assert pet["url"] == "pet.html" and pet["visible"] is False and pet["transparent"] is True
    assert pet["alwaysOnTop"] is True and pet["focus"] is False
    caps = json.load(open(os.path.join(ISLAND, "src-tauri", "capabilities", "default.json"), encoding="utf-8"))
    assert caps["windows"] == ["island", "pet"]
    rs = open(os.path.join(ISLAND, "src-tauri", "src", "main.rs"), encoding="utf-8").read()
    assert "set_ignore_cursor_events(true)" in rs and "pet_move" in rs and "std::thread::spawn" in rs
    html = open(os.path.join(ISLAND, "src", "pet.html"), encoding="utf-8").read()
    assert '<script src="pet.js"></script>' in html and "<script>" not in html   # CSP: no inline script
    assert 'role="status"' in html


def test_pet_glide_easing_is_the_requested_curve():
    rs = open(os.path.join(ISLAND, "src-tauri", "src", "main.rs"), encoding="utf-8").read()
    assert "(0.25, 1.0, 0.5, 1.0)" in rs
    css = open(os.path.join(ISLAND, "src", "pet.css"), encoding="utf-8").read()
    assert "cubic-bezier(0.25, 1, 0.5, 1)" in css and "prefers-reduced-motion" in css


# ── beside VS Code's terminal ─────────────────────────────────────

from modules import editor_layout

EDITOR, STATUS, WINDOW = [352, 30, 1916, 639], [0, 1004, 1920, 1032], [-8, -8, 1928, 1040]


def test_panel_at_the_bottom_is_between_the_editor_and_the_status_bar():
    assert editor_layout.panel_from(EDITOR, STATUS, WINDOW, [631, 644, 713, 676]) == [352, 639, 1916, 1004]


def test_panel_on_the_right_or_left():
    editor = [352, 30, 1300, 1004]
    assert editor_layout.panel_from(editor, STATUS, WINDOW, [1320, 40, 1400, 70]) == [1300, 30, 1928, 1004]
    editor = [700, 30, 1916, 1004]
    assert editor_layout.panel_from(editor, STATUS, WINDOW, [360, 40, 440, 70]) == [354, 30, 700, 1004]


def test_no_terminal_showing_means_no_panel():
    assert editor_layout.panel_from(EDITOR, STATUS, WINDOW, None) is None
    assert editor_layout.panel_from([0, 0, 0, 0], STATUS, WINDOW, [631, 644, 713, 676]) is None
    # a tab inside the editor area isn't the panel's
    assert editor_layout.panel_from(EDITOR, STATUS, WINDOW, [600, 300, 700, 330]) is None


def _idle():
    return types.SimpleNamespace(AI_thinking=False, AI_speaking=False, last_message_time=0)


def test_vs_code_with_its_terminal_showing_puts_her_beside_it():
    place = {"panel": [352, 639, 1916, 1004], "window": WINDOW}
    got = desktop_pet.current_place(_idle(), title_fn=lambda: "a.py - Lumi - Visual Studio Code",
                                    watcher=True, layout_fn=lambda: place)
    assert got == {"spot": "terminal", **place}


def test_no_terminal_or_another_editor_keeps_the_top_right():
    vs = lambda: "a.py - Lumi - Visual Studio Code"
    assert desktop_pet.current_place(_idle(), title_fn=vs, watcher=True, layout_fn=lambda: None) == {"spot": "coding"}

    def never():
        raise AssertionError("PyCharm has no VS Code panel to look for")
    assert desktop_pet.current_place(_idle(), title_fn=lambda: "a.py – Lumi – PyCharm", watcher=True,
                                     layout_fn=never) == {"spot": "coding"}


def test_chatting_or_watcher_off_never_reads_the_layout():
    def never():
        raise AssertionError("read the editor layout")
    busy = types.SimpleNamespace(AI_thinking=True, AI_speaking=False, last_message_time=0)
    assert desktop_pet.current_place(busy, title_fn=lambda: "a.py - Visual Studio Code", watcher=True,
                                     layout_fn=never) == {"spot": "chat"}
    assert desktop_pet.current_place(_idle(), title_fn=never, watcher=False, layout_fn=never) == {"spot": "corner"}


# ── reacting to a failed terminal command ─────────────────────────

import pytest


@pytest.fixture
def pushed(monkeypatch):
    out = []
    monkeypatch.setattr(desktop_pet, "_react", {"push": out.append, "last": 0.0, "shown": 0.0,
                                                "streak": 0, "failed": {}})
    monkeypatch.delenv("LUMI_PET", raising=False)
    return out


def test_a_failed_command_pushes_a_reaction(pushed):
    assert desktop_pet.terminal_failed(2, "C:\\tools\\pytest.exe", now=1000) == {"reacted": True, "streak": 1}
    assert pushed == [{"type": "pet_react", "kind": "command_failed", "exit": 2,
                       "program": "pytest.exe", "streak": 1}]


def test_failures_in_a_row_build_a_streak_and_a_pause_resets_it(pushed):
    desktop_pet.terminal_failed(1, "npm", now=1000)
    desktop_pet.terminal_failed(1, "npm", now=1010)
    desktop_pet.terminal_failed(None, "Get-Item", now=1020)
    assert [m["streak"] for m in pushed] == [1, 2, 3]
    assert pushed[-1]["exit"] is None
    desktop_pet.terminal_failed(1, "npm", now=1020 + desktop_pet.STREAK_WINDOW_S + 1)
    assert pushed[-1]["streak"] == 1


def test_ctrl_c_is_not_a_failure(pushed):
    for code in (-1073741510, 3221225786, 130):
        assert desktop_pet.terminal_failed(code, "python", now=1000)["reacted"] is False
    assert pushed == []


def test_a_loop_of_failures_reacts_at_most_every_few_seconds(pushed):
    desktop_pet.terminal_failed(1, "make", now=1000)
    assert desktop_pet.terminal_failed(1, "make", now=1001)["reacted"] is False
    assert desktop_pet.terminal_failed(1, "make", now=1000 + desktop_pet.REACT_GAP_S)["reacted"] is True
    assert len(pushed) == 2 and pushed[-1]["streak"] == 3     # the quiet one still counted


def test_no_reaction_when_the_pet_is_off(pushed, monkeypatch):
    monkeypatch.setenv("LUMI_PET", "0")
    assert desktop_pet.terminal_failed(1, "git", now=1000)["reacted"] is False
    assert pushed == []


def test_bad_exit_codes_are_refused(pushed):
    for bad in ("1", 1.5, True, 2 ** 40):
        with pytest.raises(ValueError):
            desktop_pet.terminal_failed(bad, "git", now=1000)


def test_only_the_programs_bare_name_is_kept():
    assert desktop_pet.clean_program("& 'C:\\Program Files\\nodejs\\npm.cmd'") == "npm.cmd"
    assert desktop_pet.clean_program("./build.sh") == "build.sh"
    assert desktop_pet.clean_program("rm;evil$(x)") == "rmevilx"
    assert desktop_pet.clean_program("a" * 80) == "a" * 32
    assert desktop_pet.clean_program(None) == ""


def test_island_and_pet_handle_the_reaction():
    root = Path(__file__).resolve().parent.parent / "island" / "src"
    island = (root / "island.js").read_text(encoding="utf-8")
    pet = (root / "pet.js").read_text(encoding="utf-8")
    assert "case 'pet_react':" in island and "'pet-react'" in island
    assert "ev.listen('pet-react'" in pet and "failed" in pet
    css = (root / "pet.css").read_text(encoding="utf-8").replace(",\n  ", ", ")
    assert ".pet.shake .face, .pet.hop .face { animation: none; }" in css
    assert "kind === 'recovered'" in pet and "ICONS.cheer" in pet


# ── the PowerShell hook and its installer ─────────────────────────

import importlib.util

_spec = importlib.util.spec_from_file_location(
    "install_terminal_hook", Path(__file__).resolve().parent.parent / "scripts" / "install_terminal_hook.py")
install_hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(install_hook)


def test_installer_adds_one_line_and_removes_only_it():
    hook = Path("C:/Lumi/scripts/lumi_terminal_hook.ps1")
    profile = "conda activate lumi\nSet-Location C:\\code"
    added = install_hook.add(profile, hook)
    assert added.startswith(profile + "\n") and added.count(install_hook.MARK) == 1
    assert install_hook.add(added, hook) == added                # twice is still once
    assert install_hook.remove(added) == profile + "\n"
    assert install_hook.add("", hook) == install_hook.hook_line(hook) + "\n"


def test_hook_sends_only_the_program_and_exit_code():
    ps1 = (Path(__file__).resolve().parent.parent / "scripts" / "lumi_terminal_hook.ps1").read_text(encoding="utf-8")
    assert "@{ exit = $exit; program = $name }" in ps1
    assert "http://127.0.0.1:5057/terminal" in ps1
    assert "UploadStringTaskAsync" in ps1                       # never waits for Lumi
    assert "'Stopped'" in ps1


# ── cheering when it works again ──────────────────────────────────

def test_she_cheers_when_the_failing_program_succeeds(pushed):
    desktop_pet.terminal_failed(1, "pytest", now=1000)
    desktop_pet.terminal_failed(1, "pytest", now=1010)
    assert desktop_pet.terminal_recovered("pytest", now=1020) == {"reacted": True, "tries": 2}
    assert pushed[-1] == {"type": "pet_react", "kind": "recovered", "program": "pytest", "tries": 2}
    # the streak starts over, and a second success isn't cheered again
    desktop_pet.terminal_failed(1, "npm", now=1030)
    assert pushed[-1]["streak"] == 1
    assert desktop_pet.terminal_recovered("pytest", now=1040)["reacted"] is False


def test_no_cheer_without_a_recent_failure(pushed):
    assert desktop_pet.terminal_recovered("git", now=1000)["reacted"] is False
    desktop_pet.terminal_failed(1, "git", now=1000)
    pushed.clear()
    assert desktop_pet.terminal_recovered("npm", now=1001)["reacted"] is False      # another program
    assert desktop_pet.terminal_recovered("git", now=1000 + desktop_pet.RECOVER_WINDOW_S + 1)["reacted"] is False
    assert desktop_pet.terminal_recovered("", now=1002)["reacted"] is False
    assert pushed == []


def test_a_cheer_right_after_a_failure_still_shows(pushed):
    desktop_pet.terminal_failed(1, "make", now=1000)
    assert desktop_pet.terminal_recovered("make", now=1000.5)["reacted"] is True


def test_only_recent_failures_are_remembered(pushed):
    for i in range(30):
        desktop_pet.terminal_failed(1, f"tool{i}", now=1000 + i * 4)
    assert len(desktop_pet._react["failed"]) == 20 and "tool29" in desktop_pet._react["failed"]


def test_hook_sends_success_only_for_the_program_that_failed():
    ps1 = (Path(__file__).resolve().parent.parent / "scripts" / "lumi_terminal_hook.ps1").read_text(encoding="utf-8")
    assert "@{ ok = $true; program = $name }" in ps1
    assert "$hook.Failed -eq $name" in ps1


# ── the Floating Lumi switch ──────────────────────────────────────

import asyncio
import json as _json


@pytest.fixture
def pet_file(tmp_path, monkeypatch):
    path = tmp_path / "pet_settings.json"
    monkeypatch.setattr(desktop_pet, "SETTINGS_PATH", str(path))
    monkeypatch.delenv("LUMI_PET", raising=False)
    pushed = []
    monkeypatch.setattr(desktop_pet, "_push_ref", {"push": pushed.append, "place": {"spot": "coding"}})
    return path, pushed


def test_the_switch_is_on_until_turned_off_and_is_saved(pet_file):
    path, pushed = pet_file
    assert desktop_pet.turned_on() and desktop_pet.enabled()
    assert desktop_pet.set_enabled(False) == {"enabled": False, "active": False}
    assert _json.loads(path.read_text()) == {"enabled": False}
    assert not desktop_pet.enabled()
    assert pushed[-1] == {"type": "pet_place", "spot": "coding", "enabled": False}   # islands hear it at once
    desktop_pet.set_enabled(True)
    assert desktop_pet.enabled() and pushed[-1]["enabled"] is True


def test_lumi_pet_0_still_wins(pet_file, monkeypatch):
    monkeypatch.setenv("LUMI_PET", "0")
    assert desktop_pet.set_enabled(True) == {"enabled": True, "active": False}


def test_switch_refuses_anything_but_true_or_false(pet_file):
    for bad in ("true", 1, None):
        with pytest.raises(ValueError):
            desktop_pet.set_enabled(bad)


def test_island_switch_works_only_from_this_pc(pet_file, monkeypatch):
    handlers, sent = {}, []

    async def send(ws, msg):
        sent.append(msg)
    desktop_pet.install(types.SimpleNamespace(terminate=True), lambda t, fn: handlers.__setitem__(t, fn),
                        send, lambda m: None, start=False)
    monkeypatch.setattr(desktop_pet, "_is_remote", lambda ws: ws == "surface")
    asyncio.run(handlers["pet_set"]("surface", {"id": 1, "enabled": False}))
    assert "error" in sent[-1] and desktop_pet.turned_on()
    asyncio.run(handlers["pet_set"]("local", {"id": 2, "enabled": False}))
    assert sent[-1]["active"] is False and not desktop_pet.turned_on()


def test_web_settings_show_and_change_the_switch(pet_file):
    from modules import settings_manager
    assert settings_manager.get_general()["desktop_pet"] is True
    assert settings_manager.save_general({"desktop_pet": False}) == (True, None)
    assert settings_manager.get_general()["desktop_pet"] is False
    ok, err = settings_manager.save_general({"desktop_pet": "no"})
    assert not ok and "true or false" in err


def test_switch_lives_on_island_home_and_dragging_is_wired():
    root = Path(__file__).resolve().parent.parent / "island" / "src"
    html = (root / "index.html").read_text(encoding="utf-8")
    island = (root / "island.js").read_text(encoding="utf-8")
    pet = (root / "pet.js").read_text(encoding="utf-8")
    assert 'id="pet-on"' in html and 'id="set-pet"' not in html
    assert "req('pet_set'" in island and "'pet-pinned'" in island and "'pet-unpin'" in island
    page = (root / "pet.html").read_text(encoding="utf-8")
    assert 'draggable="false"' in page and "'dragstart'" in pet   # never drags her picture out as a file
    assert "invoke('pet_drag_begin')" in pet and "setPointerCapture" in pet and "invoke('pet_hit'" in pet and "'dblclick'" in pet
    web = (Path(__file__).resolve().parent.parent / "web" / "app.js").read_text(encoding="utf-8")
    assert "buildDesktopPetField(data)" in web and "desktop_pet: input.checked" in web


def test_every_theme_has_an_animated_background():
    themes = Path(__file__).resolve().parent.parent / "web" / "themes"
    ids = [t["id"] for t in _json.loads((themes / "index.json").read_text(encoding="utf-8"))["themes"]]
    assert len(ids) == 10
    for tid in ids:
        m = _json.loads((themes / tid / "theme.json").read_text(encoding="utf-8"))
        if tid == "fog":                                  # the one still theme, on purpose
            assert m["background"] is None
            continue
        assert m["background"] and m["background"]["script"] == "background.js", tid
        js = (themes / tid / "background.js").read_text(encoding="utf-8")
        assert f"registerBackground('{tid}'" in js, tid
        island = themes.parent.parent / "island" / "src" / "themes" / tid / "background.js"
        assert island.read_text(encoding="utf-8") == js, f"{tid}: run scripts/sync_themes.py"


def test_pet_becomes_lux_with_her_own_stickers():
    js = open(os.path.join(ISLAND, "src", "pet.js"), encoding="utf-8").read()
    css = open(os.path.join(ISLAND, "src", "pet.css"), encoding="utf-8").read()
    assert "stickers/lux-" in js and "setLux(" in js and "hue-rotate" not in css
    for name in ("happy", "thinking", "smug", "annoyed", "curious", "laughing"):
        assert os.path.isfile(os.path.join(ISLAND, "src", "stickers", f"lux-{name}.webp")), name


def test_lux_class_does_not_pick_up_the_ground_shadow_blur():
    # ".shadow" is the blurred ground shadow; the pet's Lux class must be something else.
    js = open(os.path.join(ISLAND, "src", "pet.js"), encoding="utf-8").read()
    css = open(os.path.join(ISLAND, "src", "pet.css"), encoding="utf-8").read()
    assert "classList.toggle('shadow'" not in js and ".pet.shadow" not in css and ".pet.lux" in css


# ── Duo: the pet is whoever is talking, then the other sister ──
def test_the_pet_hears_who_is_talking_and_when_she_is_done(pushed):
    assert desktop_pet.speaker("shadow")
    assert desktop_pet.speaker("shadow", done=True)
    assert not desktop_pet.speaker("someone else")
    assert pushed == [{"type": "pet_speaker", "speaker": "shadow", "done": False},
                      {"type": "pet_speaker", "speaker": "shadow", "done": True}]


def test_tts_tells_the_pet_who_says_each_line(pushed, monkeypatch):
    from modules import shadow, tts
    monkeypatch.setattr(shadow, "active", lambda: False)
    t = tts.TTS.__new__(tts.TTS)
    t._pet_speaker(shadow.voice_line("as if.", "ref", "shadow"))
    t.audio_ended.__func__  # exists
    t._pet_speaker("Hello.")                          # a plain line is Lumi's
    assert [p["speaker"] for p in pushed] == ["shadow", "lumi"]


def test_the_island_swaps_the_pet_per_speaker_in_duo():
    src = Path(__file__).resolve().parents[1].joinpath("island", "src", "island.js").read_text(encoding="utf-8")
    assert "case 'pet_speaker':" in src and "msg.done ? (who === 'shadow' ? 'lumi' : 'shadow') : who" in src
    pet = Path(__file__).resolve().parents[1].joinpath("island", "src", "pet.js").read_text(encoding="utf-8")
    assert "if (!quiet) show(" in pet                 # a hand-over swaps without a bubble
