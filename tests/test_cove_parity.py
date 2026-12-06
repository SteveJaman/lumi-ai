"""Cove-style extras: Claude Code hooks, Event API kinds, lumi-run, timers, class feeds,
sports and the camera/mic dot. Nothing here touches the network, the registry or Claude Code."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

from modules import activity_feed, calendar_awareness as cal, claude_hooks as ch, event_server
from modules import hitl_server, quick_timer as qt, sports, system_status as ss

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    activity_feed.reset_for_tests()
    ch.reset_for_tests()
    monkeypatch.setattr(ch, "RECAP_PATH", str(tmp_path / "recap.json"))
    monkeypatch.setattr(cal, "FEEDS_PATH", str(tmp_path / "feeds.json"))
    monkeypatch.setattr(cal, "CACHE_DIR", str(tmp_path / "ics"))
    monkeypatch.setattr(sports, "PIN_PATH", str(tmp_path / "sports.json"))
    monkeypatch.delenv("LUMI_ICS_PATH", raising=False)
    monkeypatch.delenv("LUMI_ICS_URLS", raising=False)
    cal._announced.clear()
    sports._pinned.clear()
    sports._cache.clear()
    yield
    activity_feed.reset_for_tests()


def notices():
    return activity_feed.snapshot()["notices"]


# ── Claude Code hooks ──

def test_describe_tool():
    assert ch.describe_tool("Edit", {"file_path": "C:/x/eval.py"}) == "Editing eval.py"
    assert ch.describe_tool("Write", {"file_path": "a/b.md"}) == "Writing b.md"
    assert ch.describe_tool("Bash", {"command": "pytest -q"}) == "$ pytest -q"
    assert ch.describe_tool("Grep", {"pattern": "def x"}) == "Searching def x"


def test_a_session_runs_finishes_and_lands_in_the_recap(tmp_path):
    tr = tmp_path / "t.jsonl"
    tr.write_text(json.dumps({"message": {"role": "assistant", "content": [{"type": "text", "text": "All tests pass."}]}}) + "\n")
    base = {"session_id": "s1", "cwd": "C:/code/lumi"}
    ch.handle_hook({**base, "hook_event_name": "UserPromptSubmit", "prompt": "fix the tests"})
    ch.handle_hook({**base, "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "pytest"}})
    live = ch.live_sessions()
    assert live[0]["project"] == "lumi" and live[0]["status"] == "$ pytest" and "cwd" not in live[0]
    ch.handle_hook({**base, "hook_event_name": "Stop", "transcript_path": str(tr)})
    assert ch.live_sessions() == []
    rec = ch.recap()
    assert rec[0]["prompt"] == "fix the tests" and rec[0]["reply"] == "All tests pass." and rec[0]["tools"] == 1
    n = notices()[0]
    assert n["kind"] == "done" and "lumi" in n["title"] and n["body"] == "All tests pass."


def test_notification_is_attention_and_bad_events_are_refused():
    ch.handle_hook({"session_id": "s2", "cwd": "", "hook_event_name": "Notification", "message": "Claude needs input"})
    assert notices()[0]["kind"] == "attention"
    with pytest.raises(ValueError):
        ch.handle_hook({"hook_event_name": "Stop"})


def test_permission_goes_to_lumi_and_steps_aside_without_an_answer(monkeypatch):
    seen = {}

    def ask(tool, preview, timeout):
        seen.update(tool=tool, preview=preview)
        return answer

    monkeypatch.setattr(hitl_server, "ask_or_defer_threadsafe", ask)
    body = {"session_id": "s3", "cwd": "C:/p/app", "tool_name": "Edit",
            "tool_input": {"file_path": "a.py", "old_string": "x = 1", "new_string": "x = 2"}}
    answer = "approve"
    out = ch.handle_permission(body)
    assert out["hookSpecificOutput"]["decision"] == {"behavior": "allow"}
    assert seen["tool"] == "claude:Edit" and "- x = 1" in seen["preview"] and "+ x = 2" in seen["preview"]
    answer = "decline"
    assert ch.handle_permission(body)["hookSpecificOutput"]["decision"]["behavior"] == "deny"
    answer = None                                   # no Lumi window / no answer: Claude Code asks itself
    assert ch.handle_permission(body) == {}


def test_claude_tools_are_never_always_allowed():
    assert not hitl_server.can_always_allow("claude:Read")
    assert not hitl_server.can_always_allow("claude:Bash")
    assert hitl_server.can_always_allow("calendar_next_event")


def test_ask_or_defer_without_the_server_is_none():
    assert hitl_server.ask_or_defer_threadsafe("claude:Bash", "x", 1) is None


def test_hook_script_trims_to_the_cap():
    import lumi_claude_hook as hook
    big = {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Write",
           "tool_input": {"file_path": "a", "content": "x" * 100_000}, "junk": "y" * 50_000}
    data = hook.shrink(big)
    assert len(data) <= hook.CAP
    body = json.loads(data)
    assert "junk" not in body and body["tool_name"] == "Write"


def test_installer_adds_once_keeps_other_hooks_and_removes_cleanly():
    import install_claude_hooks as inst
    mine = {"type": "command", "command": "echo mine"}
    settings = {"model": "opus", "hooks": {"Stop": [{"hooks": [mine]}]}}
    once = inst.add(json.loads(json.dumps(settings)), "C:/py/python.exe")
    twice = inst.add(json.loads(json.dumps(once)), "C:/py/python.exe")
    assert once == twice                                         # idempotent
    assert once["model"] == "opus" and mine in once["hooks"]["Stop"][0]["hooks"]
    perm = once["hooks"]["PermissionRequest"][0]
    assert perm["matcher"] == "*" and perm["hooks"][0]["command"].endswith("--permission")
    assert "matcher" not in once["hooks"]["Stop"][-1]
    assert inst.strip(json.loads(json.dumps(once))) == settings


# ── Event API ──

def test_event_route_kinds_progress_sticky_and_clear():
    item = event_server.handle_event({"title": "Sweep", "kind": "running", "id": "sw", "progress": 0.4, "sticky": True})
    assert item["progress"] == 40 and item["sticky"]
    event_server.handle_event({"title": "Later", "kind": "info"})
    assert notices()[0]["id"] == "sw"                           # sticky stays on top
    event_server.handle_event({"title": "Robot 3", "kind": "attention"})
    assert event_server.handle_event({"kind": "clear", "id": "sw"})["cleared"]
    assert all(n["id"] != "sw" for n in notices())
    for bad in ({"kind": "clear"}, {"title": "x", "kind": "nope"}, {"title": "x", "progress": 2}, {"kind": "info"}):
        with pytest.raises(event_server.BadRequest):
            event_server.handle_event(bad)


def test_new_routes_pass_the_local_checks():
    h = {"Host": "127.0.0.1:5057", "Content-Type": "application/json"}
    for path in ("/event", "/hook/claude", "/hook/claude/permission"):
        assert event_server.check_request("POST", path, h) is None
    assert event_server.check_request("POST", "/hook/claude", {**h, "Origin": "https://evil.example"})[0] == 403


def test_lumi_run_reports_running_then_done_or_error(monkeypatch):
    import lumi_run
    sent = []
    monkeypatch.setattr(lumi_run, "post", lambda path, body, timeout=5: sent.append(body) or {"ok": True})
    assert lumi_run.main(["--name", "ok", "--", sys.executable, "-c", "pass"]) == 0
    assert sent[0]["kind"] == "running" and sent[-1]["kind"] == "done" and sent[-1]["title"] == "ok"
    assert lumi_run.main([sys.executable, "-c", "raise SystemExit(3)"]) == 3
    assert sent[-1]["kind"] == "error" and "Exit code 3" in sent[-1]["body"]


# ── timers ──

def test_timers_start_list_cancel_and_ring():
    now = [1000.0]
    rung = []
    t = qt.Timers(on_done=rung.append, clock=lambda: now[0])
    a = t.start(60, "pasta")
    t.start(300, "")
    assert [x["label"] for x in t.list()] == ["pasta", "Timer 2"]
    now[0] += 61
    assert [x["label"] for x in t.due()] == ["pasta"]
    assert t.cancel("timer") and t.list() == []
    with pytest.raises(ValueError):
        t.start(0.5)
    assert a["ends_at"] == 1060


def test_timer_tools(monkeypatch):
    import asyncio
    run = lambda name, args: asyncio.run(qt.run_tool(name, args))
    monkeypatch.setattr(qt, "_timers", qt.Timers())
    assert "set for 10:00" in run("timer_start", {"minutes": 10, "label": "tea"})
    assert run("timer_list", {}).startswith("#1 tea: ")
    assert "Cancelled" in run("timer_cancel", {"which": "tea"})
    assert run("timer_start", {"minutes": "x"}).startswith("Error")


# ── classes ──

ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
SUMMARY:CPE 3000 Lecture
DTSTART:20260105T140000Z
DTEND:20260105T151500Z
RRULE:FREQ=WEEKLY;BYDAY=MO,WE
LOCATION:https://kennesaw.zoom.us/j/123
END:VEVENT
BEGIN:VEVENT
SUMMARY:Homework 3 [CPE 3000]
DTSTART:20260107T045900Z
DTEND:20260107T045900Z
END:VEVENT
BEGIN:VEVENT
SUMMARY:Exam 1
DTSTART:20260109T140000Z
DTEND:20260109T151500Z
END:VEVENT
BEGIN:VTODO
SUMMARY:Lab report
DUE:20260108T235900Z
END:VTODO
BEGIN:VTODO
SUMMARY:Old lab
DUE:20260108T235900Z
STATUS:COMPLETED
END:VTODO
END:VCALENDAR
"""


class FakeResp:
    def __init__(self, text, status=200):
        self.status_code, self._t = status, text.encode()

    def iter_content(self, n):
        yield self._t


def test_calendar_links_class_badge_join_due_and_heads_up(monkeypatch):
    real = cal.fetch_feed
    monkeypatch.setattr(cal, "fetch_feed", lambda url, get=None: real(url, lambda *a, **k: FakeResp(ICS)))
    f = cal.add_feed("webcal://d2l.example.edu/feed/SECRET123.ics")
    assert f["host"] == "d2l.example.edu" and f["ok"] is True
    assert "SECRET123" not in json.dumps(cal.list_feeds())
    events = cal.load_events()
    utc = timezone.utc
    in_class = datetime(2026, 1, 5, 14, 25, tzinfo=utc)
    b = cal.badge(in_class)
    assert b["text"] == "Now: CPE 3000 Lecture, 50 min left" and b["join"] == "https://kennesaw.zoom.us/j/123"
    due = cal.due_soon(events, datetime(2026, 1, 6, 12, 0, tzinfo=utc))
    assert [d["title"] for d in due] == ["Homework 3 [CPE 3000]", "Lab report"]      # exam is a class; done to-do gone
    said = []
    before = datetime(2026, 1, 7, 13, 52, tzinfo=utc)
    assert cal.heads_up(before, lambda *a: said.append(a)) == ["CPE 3000 Lecture"]
    assert cal.heads_up(before, lambda *a: said.append(a)) == []                     # once
    assert said[0][2] == "attention" and "Join" in said[0][1]
    with pytest.raises(ValueError):
        cal.add_feed("http://plain.example/cal.ics")
    assert cal.remove_feed(f["id"]) and cal.list_feeds() == []


def test_a_failed_link_never_records_the_link(monkeypatch):
    url = "https://canvas.example/feeds/calendars/user_TOKEN.ics"
    assert not cal.fetch_feed(url, lambda *a, **k: (_ for _ in ()).throw(OSError(f"refused {url}")))
    st = cal._feed_status[cal.feed_id(url)]
    assert st["ok"] is False and "TOKEN" not in st["error"]
    assert not cal.fetch_feed(url, lambda *a, **k: FakeResp("<html>login</html>"))


# ── sports ──

def board(state="in", home=("HOU", "Houston Rockets", "88"), away=("PHX", "Phoenix Suns", "90"), detail="Q4 2:10"):
    comp = lambda side, t: {"homeAway": side, "score": t[2], "team": {"abbreviation": t[0], "displayName": t[1]}}
    return {"events": [{"id": "401", "name": f"{away[1]} at {home[1]}", "shortName": "PHX @ HOU",
                        "date": "2026-12-06T20:30Z",
                        "status": {"type": {"state": state, "shortDetail": detail}},
                        "competitions": [{"competitors": [comp("home", home), comp("away", away)]}]}]}


def test_scores_pin_and_final_notice(monkeypatch):
    state = {"board": board()}

    def get(url, params=None):
        return state["board"] if url.endswith("scoreboard") else {"plays": [{"text": "Green makes 3"}, {"text": "Booker dunk"}]}

    monkeypatch.setattr(sports, "_get", get)
    rows = sports.games("nba")
    assert sports.score_line(rows[0]) == "PHX 90 - HOU 88 · Q4 2:10"
    assert sports.find_team(rows, "rockets")["id"] == "401" and sports.find_team(rows, "lakers") is None
    sports.pin("nba", "401")
    g = sports.refresh_pinned()
    assert sports.snapshot_extra()["plays"] == ["Booker dunk", "Green makes 3"]
    said = []
    state["board"] = board("post", detail="Final")
    sports.refresh_pinned(notify=lambda *a: said.append(a))
    sports.refresh_pinned(notify=lambda *a: said.append(a))
    assert len(said) == 1 and said[0][0] == "Final: PHX 90 - HOU 88" and said[0][2] == "done"
    sports.unpin()
    assert sports.snapshot_extra() is None and g["state"] == "in"
    with pytest.raises(sports.SportsError):
        sports.games("mlb")


# ── camera / mic and battery ──

class FakeReg:
    HKEY_CURRENT_USER = "HKCU"

    def __init__(self, tree):
        self.tree = tree

    def OpenKey(self, root, path):
        node = self.tree if root == "HKCU" else root.node
        for part in path.split("\\"):
            if not isinstance(node, dict) or part not in node:
                raise OSError(path)
            node = node[part]
        return _Key(node)

    def EnumKey(self, k, i):
        subs = [n for n, v in k.node.items() if isinstance(v, dict)]
        if i >= len(subs):
            raise OSError("done")
        return subs[i]

    def QueryValueEx(self, k, name):
        if name not in k.node:
            raise OSError(name)
        return k.node[name], 11


class _Key:
    def __init__(self, node):
        self.node = node

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_camera_mic_in_use_skips_finished_and_closed_apps():
    on, off = {"LastUsedTimeStart": 5, "LastUsedTimeStop": 0}, {"LastUsedTimeStart": 5, "LastUsedTimeStop": 9}
    tree = {}
    node = tree
    for part in ss.KEY.split("\\"):
        node = node.setdefault(part, {})
    node["microphone"] = {"Microsoft.WindowsSoundRecorder_8wekyb3d8bbwe": on,
                          "NonPackaged": {"C:#Program Files#Zoom#bin#Zoom.exe": on,
                                          "C:#Games#Crashed.exe": on, "C:#Apps#Discord.exe": off}}
    reg = FakeReg(tree)
    assert ss.apps_in_use("microphone", reg, running={"zoom.exe"}) == ["WindowsSoundRecorder", "Zoom"]
    assert ss.apps_in_use("webcam", reg, running=set()) == []


def test_plugging_in_says_charging_once():
    said, touched = [], []
    ss._state.update(camera=[], mic=[], battery={"percent": 40, "plugged": False})
    ss.update({"camera": [], "mic": [], "battery": {"percent": 41, "plugged": True}}, said.append and (lambda *a: said.append(a)), lambda: touched.append(1))
    assert said and said[0][0] == "Charging · 41%"
    ss.update({"camera": ["Zoom"], "mic": [], "battery": {"percent": 41, "plugged": True}}, lambda *a: said.append(a), lambda: touched.append(1))
    assert len(said) == 1 and touched
