"""PC control (modules/pc_control.py) with a pretend desktop and a pretend AI: nothing real is touched."""
import threading
import json
import os
import re

import pytest

from modules import automation_stop, hitl_server, pc_control as pc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(automation_stop, "should_yield", lambda signals=None: False)
    monkeypatch.setattr(pc.Session, "_journal", lambda self, act, label, tier: self.__dict__.setdefault("tiers", []).append(tier))
    automation_stop.reset_flag()
    monkeypatch.setattr(pc, "_session", None)
    monkeypatch.setattr(pc, "_draft", "")
    monkeypatch.setattr(pc, "_card", None)
    yield
    automation_stop.reset_flag()


class Desk:
    """One app window with a few controls; `did` is what the hand did."""

    def __init__(self, proc="paint.exe", title="Untitled - Paint", controls=None, idle=1e9):
        self.win = pc.Win(7, title, 99, proc, *pc.app_rule(title, proc, 99))
        self.ctl = controls or [("button", "Brush"), ("button", "Delete layer"), ("text box", "Name"),
                                ("button", "Sign in"), ("text box", "Secret")]
        self.did, self.idle, self.over, self.moved, self.copied, self.pw_focus = [], idle, False, False, False, False
        self.wrong = 0

    def enter(self): pass
    def info(self, h): return pc.Win(**vars(self.win)) if h == 7 else None
    def windows(self): return [self.win]
    def front(self, w): return True
    def active(self, w): return w
    def is_front(self, w): return True
    def owns_point(self, w, x, y): return not self.over
    def person_idle_s(self): return self.idle

    def look(self, w):
        cs = [pc.Control(i + 1, k, n, (0, i * 20, 100, i * 20 + 20), "", n == "Secret") for i, (k, n) in enumerate(self.ctl)]
        return pc.View(w, b"jpg", (0, 0, 1000, 1000), cs, ["hello"], str(len(self.did)))

    def label_at(self, x, y):
        if self.moved:
            self.moved = False
            return "Something new", False, "button"
        i = y // 20
        return (self.ctl[i][1], self.ctl[i][1] == "Secret", self.ctl[i][0]) if x <= 100 and i < len(self.ctl) else ("", False, "")

    def focus_is_password(self): return self.pw_focus
    def may_paste(self): return self.copied
    def click(self, x, y, right=False, double=False): self.did.append(("click", x, y))
    def drag(self, *a): self.did.append(("drag",) + a)
    def wheel(self, x, y, up, n): self.did.append(("wheel", up, n))
    def press(self, k): self.did.append(("key", k))

    def typed_wrong(self, text, check=None): return self.wrong

    def type(self, text, go_on, stopped=None):
        if not go_on():
            return 0
        self.did.append(("type", text))
        return len(text)

    def find_app(self, name): return ("Calculator", "calc!App") if name.lower() == "calculator" else None

    def start_app(self, app, check=None):
        self.did.append(("start", app[0]))
        return pc.Win(8, "Calculator", 100, "calc.exe")


def go(answers, desk=None, yes=True, hwnds=(7,), **kw):
    desk = desk or Desk()
    asked, prompts, left = [], [], [json.dumps(a) if isinstance(a, dict) else a for a in answers]

    def ai(prompt, jpeg):
        prompts.append(prompt)
        return left.pop(0) if left else '{"do":"done","text":"finished"}'

    def approve(preview):
        asked.append(preview)
        return yes
    s = pc.Session("draw a circle", "local", list(hwnds), desktop=desk, ask=ai, approve=approve, settle_s=0, **kw)
    s.run()
    return s, desk, asked, prompts


def test_clicks_a_plain_control_and_finishes():
    s, d, asked, prompts = go([{"do": "click", "n": 1, "why": "pick the brush"}])
    assert d.did == [("click", 50, 10)] and asked == [] and (s.state, s.result) == ("done", "finished")
    assert '1 button "Brush"' in prompts[0] and "TASK from the owner: draw a circle" in prompts[0]


@pytest.mark.parametrize("proc,title,mode", [
    ("notepad.exe", "todo - Notepad", "full"), ("firefox.exe", "Wikipedia", "look"), ("chrome.exe", "Lumi", "no"),
    ("firefox.exe", "Robinhood - Portfolio", "no"), ("firefox.exe", "First Bank - Accounts", "no"),
    ("WindowsTerminal.exe", "PowerShell", "look"), ("Code.exe", "main.py", "look"), ("claude.exe", "Claude", "no"),
    ("lumi-island.exe", "x", "no"), ("bitwarden.exe", "Vault", "no"), ("regedit.exe", "Registry Editor", "no"),
    ("ApplicationFrameHost.exe", "Settings", "look"), ("ApplicationFrameHost.exe", "Calculator", "full"),
    ("steamwebhelper.exe", "Steam", "look"), ("someapp.exe", "Sign in to Someapp", "no"), ("", "Admin tool", "no")])
def test_which_windows_she_may_touch(proc, title, mode):
    assert pc.app_rule(title, proc, 1234567)[0] == mode


def test_games_are_never_touched():
    assert pc.app_rule("masterduel", "masterduel.exe", 1, r"E:\Steam\steamapps\common\Duel\masterduel.exe")[0] == "no"


def test_a_blocked_window_is_dropped_even_if_picked():
    s, d, _, prompts = go([{"do": "click", "n": 1}], Desk("bitwarden.exe", "Vault"))
    assert d.did == [] and s.apps == [] and "none yet" in prompts[0]


def test_a_window_that_turns_into_a_blocked_one_ends_the_task():
    d = Desk("spotify.exe", "Music")
    d.look = lambda w, real=d.look: (setattr(d, "win", pc.Win(7, "Robinhood", 99, "spotify.exe", "no", "money")), real(w))[1]
    s, d, *_ = go([{"do": "click", "n": 1}] * 3, d)
    assert d.did == [] and s.state == "stopped"


def test_browsers_only_scroll():
    s, d, *_ = go([{"do": "click", "n": 1}, {"do": "type", "text": "hi"}, {"do": "key", "keys": "enter"},
                   {"do": "scroll", "dir": "down"}], Desk("firefox.exe", "Wikipedia"))
    assert d.did == [("wheel", False, 4)]


def test_risky_click_asks_and_no_means_no():
    s, d, asked, _ = go([{"do": "click", "n": 2}], yes=False)
    assert d.did == [] and "Delete layer" in asked[0]["action"]
    s, d, asked, _ = go([{"do": "click", "n": 2}, {"do": "click", "n": 2}])
    assert len(d.did) == 2 and len(asked) == 2                     # every time, not once


def test_the_real_label_counts_not_only_the_listed_one():
    d = Desk(controls=[("button", "Next")])
    d.label_at = lambda x, y: ("Send money now", False, "button")
    s, d, asked, _ = go([{"do": "click", "n": 1}], d, yes=False)
    assert asked and d.did == []


def test_unnamed_spots_ask_once_per_app():
    s, d, asked, _ = go([{"do": "click", "x": 500, "y": 500}, {"do": "drag", "x": 500, "y": 500, "x2": 600, "y2": 600}])
    assert len(asked) == 1 and [x[0] for x in d.did] == ["click", "drag"]


@pytest.mark.parametrize("act", [{"do": "click", "n": 4}, {"do": "type", "n": 5, "text": "hunter2"}, {"do": "click", "n": 5}])
def test_sign_in_and_password_steps_are_handed_over(act, monkeypatch):
    monkeypatch.setattr(pc.Session, "_my_turn", lambda self: self.taken and self.hand_back())
    s, d, asked, _ = go([act])
    assert d.did == [] and any("Hand back" in x["text"] for x in s.steps)


def test_no_typing_when_the_cursor_is_in_a_password_field(monkeypatch):
    monkeypatch.setattr(pc.Session, "_my_turn", lambda self: self.taken and self.hand_back())
    d = Desk()
    d.pw_focus = True
    s, d, *_ = go([{"do": "type", "text": "hunter2"}], d)
    assert d.did == []


def test_nothing_happens_when_covered_or_changed():
    d = Desk()
    d.over = True
    assert go([{"do": "click", "n": 1}], d)[1].did == []
    d = Desk()
    real, n = d.label_at, []
    d.label_at = lambda x, y: (n.append(1), real(x, y) if len(n) == 1 else ("Other", False, "button"))[1]
    assert go([{"do": "click", "n": 1}], d)[1].did == []


def test_enter_in_a_chat_app_asks_with_the_typed_text():
    s, d, asked, _ = go([{"do": "type", "text": "on my way"}, {"do": "key", "keys": "enter"}],
                        Desk("Discord.exe", "general - Discord"), yes=False)
    assert d.did == [("type", "on my way")] and "on my way" in asked[0]["action"]
    assert go([{"do": "type", "text": "hi\n"}], Desk("Discord.exe", "general - Discord"), yes=False)[1].did == []


def test_file_explorer_and_saving_ask():
    ex = lambda: Desk("explorer.exe", "Documents")
    for a in ({"do": "double_click", "n": 1}, {"do": "key", "keys": "delete"}, {"do": "key", "keys": "ctrl+v"}):
        assert go([a], ex(), yes=False)[1].did == []
    assert go([{"do": "key", "keys": "ctrl+s"}], yes=False)[1].did == []


def test_paste_only_what_she_copied():
    assert go([{"do": "key", "keys": "ctrl+v"}])[1].did == []
    d = Desk()
    d.copied = True
    assert go([{"do": "key", "keys": "ctrl+v"}], d)[1].did == [("key", "ctrl+v")]


@pytest.mark.parametrize("raw", ['no json', '{"do":"format"}', '{"do":"click"}', '{"do":"key","keys":"win+r"}',
                                 '{"do":"key","keys":"alt+f4"}', '{"do":"click","x":5000,"y":1}', '{"do":"type","text":""}',
                                 '{"do":"type","text":"%s"}' % ("x" * 3000), '{"do":"key","keys":"ctrl+shift+esc"}'])
def test_bad_answers_are_refused(raw):
    with pytest.raises(ValueError):
        pc.parse_action(raw)


def test_answer_around_text_is_read():
    a = pc.parse_action('<think>{"do":"done"}</think>Sure: {"do":"key","keys":"Control+C"} ok {"do":"done"}')
    assert a["do"] == "key" and a["keys"] == "ctrl+c"


def test_opening_another_app_asks():
    s, d, asked, _ = go([{"do": "open", "app": "Calculator"}], hwnds=())
    assert d.did == [("start", "Calculator")] and asked[0]["action"] == "Open Calculator"
    s, d, asked, _ = go([{"do": "open", "app": "Calculator"}], hwnds=(), yes=False)
    assert d.did == []
    assert "no app called" in go([{"do": "open", "app": "Zork"}], hwnds=())[0].steps[0]["text"]


def test_stop_limits_and_going_in_circles():
    d = Desk()
    d.click = lambda *a, **k: automation_stop.halt("test")
    assert go([{"do": "click", "n": 1}] * 3, d)[0].state == "stopped"           # Ctrl+Alt+M / double Esc
    automation_stop.reset_flag()
    s, d, *_ = go([{"do": "scroll", "dir": "down"}, {"do": "scroll", "dir": "up"}] * 5, max_steps=3)
    assert s.state == "stopped" and len(d.did) == 3
    d = Desk()
    d.look = lambda w, real=d.look: (lambda v: (setattr(v, "sig", "same"), v)[1])(real(w))
    s, d, *_ = go([{"do": "click", "n": 1}] * 9, d)
    assert s.state == "failed" and len(d.did) == 2


def test_she_waits_while_you_use_the_pc():
    d = Desk(idle=0.0)
    s = pc.Session("x", "local", [7], desktop=d, ask=lambda *a: '{"do":"click","n":1}', settle_s=0)
    import threading
    import time
    t = threading.Thread(target=s.run, daemon=True)
    t.start()
    time.sleep(0.3)
    assert s.state == "waiting" and d.did == []
    s.stop()
    t.join(3)
    assert s.state == "stopped" and d.did == []


def test_typing_stops_when_you_touch_the_keyboard():
    s = pc.Session("x", "local", [7], desktop=Desk(idle=0.0), ask=None)
    assert s._typing_ok(s.d.win) is False


def test_start_checks(monkeypatch):
    with pytest.raises(pc.PCError):
        pc.start("", "local", [], desktop=Desk())
    monkeypatch.setattr(automation_stop, "should_yield", lambda signals=None: True)
    with pytest.raises(pc.PCError, match="Gaming Mode"):
        pc.start("x", "local", [], desktop=Desk())
    monkeypatch.setenv("LUMI_PC_CONTROL", "0")
    with pytest.raises(pc.PCError, match="off"):
        pc.start("x", "local", [], desktop=Desk())


def test_what_counts_as_a_task_in_the_chat():
    known = lambda n: n.lower() in ("notepad", "paint", "calculator", "firefox")
    task = lambda t, **k: pc.spoken_task(t, known=known, **k)
    for t in ("open Notepad and write a packing list", "in Paint, draw a red circle", "type hello in notepad",
              "work out 12 times 30 in the calculator", "Open Paint."):
        assert task(t, voice=True) == t, t
    assert task("can you open Notepad and type hi?") == "open Notepad and type hi"
    assert task("Take control of my PC and mute Discord", voice=True) == "mute Discord"
    assert task("on my computer, close the calculator") == "close the calculator"
    for t in ("open up about your day", "start thinking about dinner", "in the end, we won", "do you like Paint?",
              "what did you write in Notepad?", "write me a poem in French", "open Firefox and search for cats",
              "paint is my favorite app", "x" * 600, "open Notepad\nand type hi", ""):
        assert task(t) == "", t
    click = "click the subscribe button"
    assert task(click, voice=True) == "" and task(click, voice=True, named=True) == task(click) == click


@pytest.mark.parametrize("entry,starts", [
    ({"from_host": True}, True), ({"from_host": True, "voice": True}, True), ({}, False),
    ({"from_host": True, "attachments": [1]}, False), ({"from_host": True, "source": "team"}, False)])
def test_only_your_own_message_on_this_pc_starts_a_task(entry, starts, monkeypatch):
    import asyncio
    import types
    from modules import pc_bar
    from modules.prompter import Prompter
    began = []

    async def start(task): began.append(task)
    me = types.SimpleNamespace(_start_pc_task=start)
    monkeypatch.setattr(pc, "enabled", lambda: True)
    monkeypatch.setattr(pc, "app_here", lambda n: n == "Notepad")
    monkeypatch.setattr(pc_bar, "_prefs", lambda: {})
    text = "Lumi, open Notepad and type hi"
    assert asyncio.run(Prompter._handle_pc_task(me, entry, text)) is starts
    assert began == (["open Notepad and type hi"] if starts else [])
    monkeypatch.setattr(pc_bar, "_prefs", lambda: {"listen": False})
    assert asyncio.run(Prompter._handle_pc_task(me, entry, text)) is False


def test_a_task_from_the_chat_says_what_happened(monkeypatch):
    import asyncio
    import types
    from modules import pc_bar
    from modules.prompter import Prompter
    spoken, ended = [], types.SimpleNamespace(goal="draw", live=False, state="done", result="Drew  it.")
    me = types.SimpleNamespace(signals=types.SimpleNamespace(history=[], terminate=False), _push_to_tts=spoken.append)

    async def go_():
        await Prompter._start_pc_task(me, "draw")
        await me._pc_report
    monkeypatch.setattr(pc_bar, "begin", lambda t: ended)
    asyncio.run(go_())
    assert spoken[1] == "Drew it." and [h["content"] for h in me.signals.history] == spoken

    def no(t): raise pc.PCError("Not now")
    monkeypatch.setattr(pc_bar, "begin", no)
    asyncio.run(Prompter._start_pc_task(me, "draw"))
    assert spoken[-1] == "Not now"


def test_the_switch_and_who_picks_the_steps_are_kept_together(monkeypatch, tmp_path):
    from modules import pc_bar
    monkeypatch.setattr(pc_bar, "PREFS", str(tmp_path / "p.json"))
    assert pc_bar.listening() is True
    pc_bar.save_prefs(engine="codex")
    pc.act({"do": "listen", "on": False})
    assert pc_bar.listening() is False and pc_bar.engine() == "codex"


def test_the_task_waits_on_the_page_when_it_cannot_start():
    assert "press Start" in pc.command("draw a cat") and pc._draft == "draw a cat" and pc._session is None


def test_never_always_allowed_and_no_tool():
    assert not hitl_server.can_always_allow(pc.TOOL)
    src = open(os.path.join(ROOT, "modules", "agent_tools.py"), encoding="utf-8").read()
    assert "pc_control" not in src                                   # a person starts it, never a model


def test_the_journal_never_keeps_typed_text(monkeypatch):
    monkeypatch.undo()
    from modules import action_journal
    kept = []
    monkeypatch.setattr(action_journal, "record", lambda run, tool, args, tier, **k: kept.append(args))
    monkeypatch.setattr(automation_stop, "should_yield", lambda signals=None: False)
    go([{"do": "type", "text": "dear diary"}])
    assert kept[0]["typed_chars"] == 10 and "diary" not in json.dumps(kept)


def test_clis_get_no_tools_and_no_bypass(monkeypatch):
    from modules import codex_chat
    monkeypatch.setattr(codex_chat, "pinned_model", lambda *a: None)
    c = pc.codex_command("codex", "C:/empty", "C:/empty/screen.jpg")
    assert c[-1] == "-" and "read-only" in c and "--image=C:/empty/screen.jpg" in c and "--ignore-user-config" in c
    off = {c[i + 1] for i, x in enumerate(c) if x == "--disable"}
    assert {"shell_tool", "computer_use", "browser_use", "apps"} <= off
    k = pc.claude_command("claude", "sonnet")
    assert k[k.index("--tools") + 1] == "" and "--strict-mcp-config" in k
    assert not any("dangerously" in x for x in c + k)


def test_page_is_host_only_and_calls_the_real_routes():
    remote = open(os.path.join(ROOT, "modules", "socketIO.py"), encoding="utf-8").read()
    allow = remote[remote.index("_REMOTE_API_ALLOW"):][:4000]
    assert "/api/pc" not in allow
    page = open(os.path.join(ROOT, "web", "pc_page.js"), encoding="utf-8").read()
    assert "innerHTML" not in page and set(re.findall(r"/api/pc[a-z/]*", page)) == {"/api/pc", "/api/pc/frame"}


# ── her own small model: what the first live run got wrong ──
def test_typing_into_a_button_never_presses_it():
    s, d, *_ = go([{"do": "type", "n": 2, "text": "48*7="}])
    assert d.did == [("type", "48*7=")] and s.steps[0]["text"] == "Type “48*7=”"
    _, d, *_ = go([{"do": "type", "n": 3, "text": "Bob"}])                   # a text box is still clicked first
    assert d.did == [("click", 50, 50), ("type", "Bob")]


def test_the_same_step_again_and_again_ends_even_if_the_screen_changes():
    s, d, _, prompts = go([{"do": "click", "n": 1}] * 40)                     # Desk's picture changes with every click
    assert s.state == "failed" and "same thing" in s.result and len(d.did) == 6
    assert any("keep doing the same thing" in p for p in prompts)


def _reviewed(verdicts, texts=("Display is 336",), goal="what is 48 times 7"):
    desk = Desk()
    look = desk.look
    desk.look = lambda w: pc.View(**{**vars(look(w)), "texts": list(texts)})
    prompts = []

    def ai(prompt, jpeg):
        prompts.append(prompt)
        return '{"do":"type","text":"48*7="}' if len(prompts) < 3 else '{"do":"give_up","text":"no"}'
    s = pc.Session(goal, "local", [7], desktop=desk, ask=ai, approve=lambda p: True, settle_s=0)
    left = list(verdicts)
    s._review = lambda task, steps, seen: left.pop(0) if left else (False, "", "")
    s.run()
    return s, prompts


def test_the_review_ends_a_finished_task_and_says_what_is_left():
    s, prompts = _reviewed([(False, "", "press equals"), (True, "It is 336.", "nothing")])
    assert (s.state, s.result) == ("done", "It is 336.") and len(prompts) == 2 and "STILL TO DO: press equals" in prompts[1]


def test_a_number_that_is_not_on_screen_is_not_a_result():
    s, prompts = _reviewed([(True, "It is 101.", "nothing")])
    assert s.state == "failed" and "STILL TO DO: get the result to show" in prompts[1]
    s, _ = _reviewed([(True, "It is 125380.", "nothing")], texts=("Display is 125,380",))
    assert s.state == "done"


def test_a_broken_review_is_ignored(monkeypatch):
    from modules import vision_click
    monkeypatch.setattr(vision_click, "_ollama", lambda *a, **k: {"message": {"content": "{oops"}})
    s, *_ = _reviewed([])
    s._review = pc._review_local
    s.steps.append({"t": 0, "kind": "do", "text": "x", "ok": True})
    assert s._reviewed(pc.View(s.d.win, b"", (0, 0, 1, 1), [], ["hi"], "")) == ""


def test_only_her_own_model_gets_the_review():
    assert pc.Session("x", "local", [], desktop=Desk())._review and not pc.Session("x", "codex", [], desktop=Desk())._review


# ── several steps at once, any app, corrections ──
def test_several_steps_from_one_picture():
    s, d, *_ = go([{"steps": [{"do": "click", "n": 1}, {"do": "type", "n": 3, "text": "Bob"}, {"do": "key", "keys": "tab"}]}])
    assert d.did == [("click", 50, 10), ("click", 50, 50), ("type", "Bob"), ("key", "tab")]
    assert s.count() == 3 and s.state == "done"


def test_steps_keep_every_check_and_stop_at_the_first_no():
    s, d, asked, _ = go([{"steps": [{"do": "click", "n": 2}, {"do": "click", "n": 1}]}], yes=False)
    assert len(asked) == 1 and d.did == []


def test_later_steps_are_dropped_when_the_spot_changed():
    desk = Desk()
    click = desk.click

    def and_change(*a, **k):
        click(*a, **k)
        desk.ctl[2] = ("text box", "Password hint")
    desk.click = and_change
    s, d, *_ = go([{"steps": [{"do": "click", "n": 1}, {"do": "type", "n": 3, "text": "Bob"}]}], desk)
    assert d.did == [("click", 50, 10)] and "Something new" in s.steps[1]["text"]


def test_only_plain_steps_go_together():
    a = pc.parse_actions('{"steps":[{"do":"click","n":1},{"do":"open","app":"x"},{"do":"click","n":2}]}')
    assert [x["do"] for x in a] == ["click"]
    assert len(pc.parse_actions(json.dumps({"steps": [{"do": "click", "n": 1}] * 9}))) == 5
    with pytest.raises(ValueError):
        pc.parse_actions('{"steps":[]}')


def test_any_app_opens_without_asking_but_blocked_ones_stay_blocked():
    s, d, asked, prompts = go([{"do": "open", "app": "calculator"}], anywhere=True)
    assert ("start", "Calculator") in d.did and asked == [] and "any other app too" in prompts[0]
    desk = Desk()
    desk.windows = lambda: [desk.win, pc.Win(9, "Vault", 5, "bitwarden.exe", *pc.app_rule("Vault", "bitwarden.exe", 5))]
    s, d, asked, prompts = go([{"do": "open", "app": "bitwarden"}], desk, anywhere=True)
    assert "Not allowed" in s.steps[0]["text"] and asked == [] and "Vault" not in prompts[0]
    desk = Desk()
    desk.find_app = lambda name: ("Registry Editor", "x")
    _, d, asked, _ = go([{"do": "open", "app": "registry editor"}], desk, yes=False, anywhere=True)
    assert len(asked) == 1 and d.did == []


def test_a_correction_while_she_decides_throws_that_decision_away():
    desk, prompts = Desk(), []

    def ai(prompt, jpeg):
        prompts.append(prompt)
        if len(prompts) == 1:
            s.tell("no, the name box")
            return '{"do":"click","n":1}'
        return '{"do":"done","text":"ok"}'
    s = pc.Session("x", "codex", [7], desktop=desk, ask=ai, approve=lambda p: True, settle_s=0)
    s.run()
    assert desk.did == [] and "NOTE from the owner: no, the name box" in prompts[1]


# ── the bar (modules/pc_bar.py), without its window ──
def test_what_the_bar_takes_from_the_mic():
    from modules.pc_bar import heard
    assert heard("open my notes", False, True) == ("start", "open my notes")
    assert heard("open my notes", False, False) == ("", "")                  # only the first thing is free
    assert heard("Hey Lumi, make it bigger.", True, False) == ("tell", "make it bigger.")
    assert heard("and then click subscribe", True, False) == ("", "")        # a video, or someone in the room
    assert heard("Stop!", True, False)[0] == heard("Lumi, stop it please", True, False)[0] == "stop"
    assert heard("stop the music", True, False) == ("", "") and heard("stop", False, False) == ("", "")
    assert heard("Lumi", False, True) == ("", "")


def test_the_bar_carries_on_from_the_last_task(monkeypatch, tmp_path):
    from modules import pc_bar
    monkeypatch.setattr(pc_bar, "PREFS", str(tmp_path / "p.json"))
    calls = []

    class S:
        cur, state, question, note, live = pc.Win(5, "Paint", 1, "paint.exe"), "done", "", "", False
        def __init__(self, goal): self.goal, self.result, self.told, self.stopped = goal, "drew it", [], 0
        def tell(self, t): self.told.append(t)
        def stop(self): self.stopped += 1

    def start(goal, engine, hwnds, signals, **kw):
        calls.append((goal, engine, hwnds, kw))
        return S(goal)
    b = pc_bar.Sitting(None, 3, start=start)
    assert b.listen("draw a circle") and b.status() == ("drew it", "good")
    b.say("now fill it")
    assert calls[0][2] == [3] and calls[0][3]["anywhere"] is True and calls[0][3]["before"] == ""
    assert calls[1][2] == [5] and calls[1][3]["before"] == "- draw a circle: drew it"
    b.session.live, b.session.state = True, "asking"
    assert "Answer on Lumi Island" in b.status()[0] and not b.listen("yes") and b.session.told == []
    b.say("use red")
    b.say("stop")
    assert b.session.told == ["use red"] and b.session.stopped == 1

    def refuse(*a, **k): raise pc.PCError("Not now")
    b.session.live, b._start = False, refuse
    b.say("again")
    assert b.status() == ("Not now", "bad")


def test_speech_that_is_not_for_the_bar_reaches_the_chat():
    import types
    from modules.mic_input import MicInput
    m = types.SimpleNamespace(signals=types.SimpleNamespace(voice_capture=None))
    grab = lambda t: t == "mine"
    m.signals.voice_capture = grab
    assert MicInput._hand_to_capture(m, "other") is False and m.signals.voice_capture is grab
    assert MicInput._hand_to_capture(m, "mine") is True and m.signals.voice_capture is None


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_a_see_through_overlay_does_not_hide_or_fake_a_fullscreen_app():
    import ctypes
    # hwnd: (extended style, top, bottom, class), in front-to-back order
    wins = {1: (0x8080028, 0, 1080, "Overlay"), 2: (0x8, 900, 1000, "Tauri Window"), 3: (0, 0, 1080, "Game"), 4: (0x80, 0, 1080, "Progman")}

    class F:
        def __init__(self, fn): self.fn = fn
        def __call__(self, *a): return self.fn(*a)

    def rect(h, r):
        r[1], r[3] = wins[h][1], wins[h][2]

    def name(h, buf, n):
        buf.value = wins[h][3]
    u = type("U", (), {})()
    u.GetWindowLongW, u.GetWindow = F(lambda h, i: wins[h][0]), F(lambda h, i: h + 1 if h + 1 in wins else None)
    u.IsWindowVisible, u.IsIconic, u.MonitorFromWindow = F(lambda h: 1), F(lambda h: 0), F(lambda h, f: 9)
    u.GetWindowRect, u.GetClassNameW, u.GetForegroundWindow = F(rect), F(name), F(lambda: 1)
    u.GetSystemMetrics = F(lambda i: 1080)
    assert automation_stop._under_overlays(u, 1) == 3                       # the game under both is what counts
    assert automation_stop._under_overlays(u, 3) == 3
    assert automation_stop._under_overlays(u, 4) is None                    # the bare desktop is no fullscreen app


@pytest.mark.skipif(pc.sys.platform != "win32", reason="Windows only")
def test_letters_are_typed_as_real_keys_not_all_at_once(monkeypatch):
    """The new Notepad turned character packets sent in a burst into "Beach eeeeeeeee"."""
    d, sent, gaps = pc.Desktop(), [], []
    monkeypatch.setattr(d, "_send", lambda *inputs: sent.append([(i.ki.wVk, i.ki.dwFlags & 6) for i in inputs]))
    monkeypatch.setattr(d, "mark", lambda: None)
    monkeypatch.setattr(d, "_focused_field", lambda: None)
    monkeypatch.setattr(d, "_real_key", lambda ch: {"a": (0x41, False), "A": (0x41, True)}.get(ch, (0, False)))
    me, real_sleep = threading.current_thread(), pc.time.sleep
    monkeypatch.setattr(pc.time, "sleep",              # other tests leave threads that sleep too
                        lambda s: gaps.append(s) if threading.current_thread() is me else real_sleep(s))
    assert d.type("aA\u2744", lambda: True) == 3
    assert sent[0] == [(0x41, 0), (0x41, 2)]
    assert sent[1] == [(0x10, 0), (0x41, 0), (0x41, 2), (0x10, 2)]
    assert [f for _, f in sent[2]] == [4, 6]                      # no key for a snowflake: a packet
    assert gaps == [pc.FIRST_GAP_S, pc.FIRST_GAP_S, pc.PACKET_GAP_S]


# ── stopping ──
@pytest.fixture
def hitl(monkeypatch):
    """The real approval server on its own loop, with a pretend page that shows its cards."""
    import asyncio
    import threading
    s, loop = hitl_server.HITLServer(), asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, daemon=True)
    t.start()
    s._loop, s._runner, s.web = loop, object(), []
    s.add_approver(s.web.append, lambda: 1)
    s.add_observer(pc._on_card)
    monkeypatch.setattr(hitl_server, "_server", s)
    yield s
    loop.call_soon_threadsafe(loop.stop)
    t.join(3)
    loop.close()


def _until(what, s=3.0):
    import time
    end = time.monotonic() + s
    while not what() and time.monotonic() < end:
        time.sleep(0.002)
    assert what()


SAVE = '{"do":"key","keys":"ctrl+s"}'


def _asking(hitl, desk=None, **kw):
    """A task whose first step needs a yes, with its card up."""
    desk = desk or Desk()
    s = pc.start("save it", "local", [7], desktop=desk, ask=kw.pop("ask", lambda *a: SAVE), settle_s=0, **kw)
    _until(lambda: hitl.web)
    return s, desk


@pytest.mark.parametrize("how", ["page", "esc", "esc then a new message", "gaming", "time"])
def test_every_stop_takes_the_card_away(how, hitl, monkeypatch):
    import time
    s, d = _asking(hitl)
    _until(lambda: pc._card)
    t = time.monotonic()
    if how == "page":
        pc.act({"do": "stop"})
    elif how == "gaming":
        monkeypatch.setattr(automation_stop, "should_yield", lambda signals=None: True)
    elif how == "time":
        s.started -= pc.MAX_MINUTES * 60 + 1
    else:
        automation_stop.halt("double Esc")
        if "message" in how:
            automation_stop.reset_flag()                     # your next message clears the flag before she looked
    _until(lambda: [p["type"] for p in hitl.web] == ["approval_request", "approval_expired"])
    assert time.monotonic() - t < 0.5
    _until(lambda: not s.live)
    assert s.state == "stopped" and d.did == [] and pc._card is None and pc.snapshot()["session"]["card"] is None
    hitl.resolve_threadsafe(hitl.web[0]["id"], "approve")
    time.sleep(0.03)
    assert d.did == [] and len(hitl.web) == 2


def test_yes_and_stop_at_the_same_moment_does_nothing_after_the_stop(hitl):
    import threading
    import time
    acted = 0
    for i in range(100):
        hitl.web.clear()
        desk, at, gate = Desk(), [], threading.Barrier(2)
        desk.press = lambda k: at.append(time.perf_counter())
        s, _ = _asking(hitl, desk, max_steps=1)
        req = hitl.web[0]["id"]
        yes = threading.Thread(target=lambda: (gate.wait(), hitl.resolve_threadsafe(req, "approve")))
        yes.start()
        gate.wait()
        for _ in range(i * 60):                                # from together to a few hundred microseconds later
            pass
        s.stop()
        stopped = time.perf_counter()
        _until(lambda: not s.live)
        yes.join()
        assert all(t <= stopped + 0.002 for t in at) and s.state == "stopped"
        acted += len(at)
    assert acted < 100                                         # the stop did come first in some


@pytest.mark.parametrize("where", ["front", "label_at", "info", "show"])
def test_a_stop_after_the_yes_but_before_the_key(where):
    """The checks right before the hand moves take up to half a second."""
    desk, box = Desk(controls=[("button", "Delete layer")]), {}

    def stopping(real):
        def f(*a):
            if box.get("yes"):
                box["s"].stop()
            return real(*a)
        return f
    if where != "show":
        setattr(desk, where, stopping(getattr(desk, where)))

    def approve(p):
        box["yes"] = True
        return True
    s = box["s"] = pc.Session("x", "local", [7], desktop=desk, ask=lambda *a: '{"do":"click","n":1}', approve=approve,
                              settle_s=0, show=stopping(lambda x, y: None) if where == "show" else None)
    s.run()
    assert s.state == "stopped" and desk.did == []


def test_a_stop_drops_the_rest_of_the_steps():
    desk = Desk()
    desk.click = lambda *a, **k: (desk.did.append("click"), automation_stop.halt("double Esc"), automation_stop.reset_flag())
    s, *_ = go([{"steps": [{"do": "click", "n": 1}, {"do": "type", "text": "Bob"}, {"do": "key", "keys": "tab"}]}], desk)
    assert s.state == "stopped" and desk.did == ["click"]


def test_no_new_question_after_a_stop():
    desk = Desk()
    desk.pw_focus = None                                     # Windows can't say which field has the cursor
    desk.focus_is_password = lambda: (s.stop(), None)[1]
    asked = []
    s = pc.Session("x", "local", [7], desktop=desk, ask=lambda *a: '{"do":"type","text":"hi"}',
                   approve=lambda p: asked.append(p) or True, settle_s=0)
    s.run()
    assert s.state == "stopped" and asked == [] and desk.did == []


def test_a_stop_ends_her_question_to_you():
    import threading
    s = pc.Session("x", "local", [7], desktop=Desk(), ask=lambda *a: '{"do":"ask","text":"Which one?"}', settle_s=0)
    t = threading.Thread(target=s.run, daemon=True)
    t.start()
    _until(lambda: s.question)
    s.stop()
    t.join(2)
    assert s.state == "stopped" and s.question == ""


def test_double_esc_ends_the_ai_that_is_deciding(monkeypatch):
    import threading
    killed = threading.Event()
    monkeypatch.setattr(pc, "_kill", lambda proc: killed.set())

    def ai(prompt, jpeg):
        pc._session._hold("the CLI")
        assert killed.wait(3)
        raise pc.PCError("Codex stopped")
    s = pc.start("x", "codex", [7], desktop=Desk(), ask=ai, settle_s=0)
    _until(lambda: s._proc)
    automation_stop.halt("double Esc")
    _until(lambda: not s.live)
    assert s.state == "stopped" and "keyboard" in s.result


# ── typing into real fields ──
def _typist(monkeypatch, field=None):
    """A real Desktop whose keys go into `keys`, not Windows; field(keys) is what the text field shows."""
    d, keys = pc.Desktop(), []
    d.u = type("U", (), {"GetForegroundWindow": staticmethod(lambda: d.fg)})()
    d.fg, d.gaps = 1, []
    monkeypatch.setattr(d, "_send", lambda *i: keys.append(i[0]))
    monkeypatch.setattr(d, "_key", lambda vk, up: vk)
    monkeypatch.setattr(d, "_real_key", lambda ch: (ch, False))
    monkeypatch.setattr(d, "mark", lambda: None)
    monkeypatch.setattr(d, "_focused_field", lambda: object() if field else None)
    monkeypatch.setattr(d, "_field_text", lambda f: field(keys))
    monkeypatch.setattr(pc.time, "sleep", lambda s, real=pc.time.sleep: (d.gaps.append(s), real(min(s, 0.001))))
    return d, keys


@pytest.mark.skipif(pc.sys.platform != "win32", reason="Windows only")
def test_typing_stops_at_the_letter(monkeypatch):
    d, keys = _typist(monkeypatch)
    assert d.type("a" * 40, lambda: True, lambda: len(keys) >= 5) == 5 and len(keys) == 5
    d, keys = _typist(monkeypatch)
    send = d._send
    d._send = lambda *i: (send(*i), setattr(d, "fg", 2 if len(keys) >= 7 else 1))       # another window takes the keyboard
    assert d.type("a" * 40, lambda: d.fg == 1) == 7 and len(keys) == 7


@pytest.mark.skipif(pc.sys.platform != "win32", reason="Windows only")
def test_the_rest_waits_until_the_first_letter_shows(monkeypatch):
    looks, sent_at_look = [], []

    def field(keys):
        looks.append(1)
        sent_at_look.append(len(keys))
        return "old " + "".join(keys) if len(looks) > 6 else "old "
    d, keys = _typist(monkeypatch, field)
    assert d.type("abcdef", lambda: True) == 6
    assert sent_at_look[:7] == [0] + [1] * 6 and pc.FIRST_GAP_S not in d.gaps[d.gaps.index(0.02):]
    assert d.typed_wrong("abcdef") == 0


@pytest.mark.skipif(pc.sys.platform != "win32", reason="Windows only")
def test_a_password_field_is_never_read():
    class Field:
        CurrentIsPassword = True
        def GetCurrentPattern(self, n): raise AssertionError("read a password")
    assert pc.Desktop()._field_text(Field()) is None


@pytest.mark.parametrize("typed,shown,fine", [
    ("Beach list", "Beach eeee", False), ("hello there friend", "", False), ("hello there friend", "helo thre frnd", False),
    ("it's \"ok\"\nyes", "It\u2019s \u201cok\u201d\r\nYes", True), ("1234*2", "1,234*2", True), ("teh cat", "the cat", True),
    ("12252026", "12/25/2026", True), ("notes", "my notes.txt", True), ("a - b...", "a \u2013 b\u2026", True)])
def test_what_counts_as_wrongly_typed(typed, shown, fine):
    assert (pc.wrong_letters(typed, shown) == 0) is fine


def test_she_is_told_when_the_text_did_not_arrive():
    d = Desk()
    d.wrong = 9
    s, *_ = go([{"steps": [{"do": "type", "text": "Beach list"}, {"do": "key", "keys": "enter"}]}], d)
    assert "about 9 characters are wrong" in s.steps[0]["text"] and not s.steps[0]["ok"]
    assert d.did == [("type", "Beach list")]                 # and Enter isn't pressed on it


def _opening(monkeypatch, hidden=0, busy=0, moving=0, unfocused=0):
    """A Desktop with one new window that needs that many looks before each part is ready."""
    d, n = pc.Desktop(), {"t": 0}
    d.u = type("U", (), {"IsWindow": staticmethod(lambda h: True)})()
    now = [0.0]
    monkeypatch.setattr(pc.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(pc.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    look = lambda after: now[0] >= after
    monkeypatch.setattr(d, "_shown", lambda h: look(hidden))
    monkeypatch.setattr(d, "answers", lambda h: look(busy))
    monkeypatch.setattr(d, "_rect", lambda h: (0, 0, 9, 9 if look(moving) else now[0]))
    monkeypatch.setattr(d, "focus_inside", lambda w: look(unfocused))
    monkeypatch.setattr(d, "front", lambda w: True)
    return d, now


@pytest.mark.skipif(pc.sys.platform != "win32", reason="Windows only")
@pytest.mark.parametrize("what", ["hidden", "busy", "moving", "unfocused"])
def test_a_new_app_is_used_when_it_is_ready(what, monkeypatch):
    w = pc.Win(7, "Notes", 1, "notes.exe")
    d, now = _opening(monkeypatch)
    assert d.wait_ready(w, lambda: None) and now[0] < 0.4
    d, now = _opening(monkeypatch, **{what: 2.0})
    assert d.wait_ready(w, lambda: None) and 2.0 <= now[0] < 2.5
    d, now = _opening(monkeypatch, **{what: 99})
    assert not d.wait_ready(w, lambda: None) and now[0] < pc.READY_S + 0.2

    def stop(): raise pc.Stopped("x")
    with pytest.raises(pc.Stopped):
        d.wait_ready(w, stop)
