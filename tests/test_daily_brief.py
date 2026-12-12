"""The daily brief: settings, when it fires, what it gathers, the card, delivery, !brief, Island."""

import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from modules import daily_brief as B

NOW = datetime(2026, 12, 11, 8, 30).astimezone()


@pytest.fixture
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "SETTINGS_PATH", str(tmp_path / "brief_settings.json"))
    monkeypatch.setattr(B, "HISTORY_PATH", str(tmp_path / "briefs.json"))
    monkeypatch.setattr(B, "_signals", None)
    return tmp_path


def data(**kw):
    d = {"tasks": {"done": [], "active": 0}, "notes": [], "events": [], "due": [],
         "mail": {"count": 0, "items": []}, "timers": [], "news": []}
    d.update(kw)
    return d


TASK = {"id": 3, "goal": "compare ramen places near campus", "status": "done",
        "result": "Ramen Ya is best value.", "error": ""}
NOTE = {"id": 9, "topic": "jellyfish", "note": "Some jellyfish are biologically immortal.", "url": "https://x"}


# ----- settings ----------------------------------------------------------------------------------
def test_times_parse_and_settings_validate(paths):
    assert [B.parse_hhmm(x) for x in ("7:30", "07:05", "9pm", "12am", "12 p.m.", "21")] == \
        ["07:30", "07:05", "21:00", "00:00", "12:00", "21:00"]
    assert B.parse_hhmm("25") is None and B.parse_hhmm("13pm") is None and B.parse_hhmm("soon") is None
    assert B.load_settings() == B.DEFAULTS
    s = B.save_settings({"morning": "7am", "evening": "off", "idle_return_min": "60", "junk": 1})
    assert s == {"enabled": True, "morning": "07:00", "evening": "off", "idle_return_min": 60}
    assert B.load_settings() == s
    for bad in ({"morning": "later"}, {"idle_return_min": 5}, {"idle_return_min": "lots"}):
        with pytest.raises(ValueError):
            B.save_settings(bad)
    assert B.save_settings({"idle_return_min": "off"})["idle_return_min"] == 0


# ----- when --------------------------------------------------------------------------------------
def test_scheduled_briefs_fire_once_in_their_window_while_you_are_here():
    s = dict(B.DEFAULTS)
    at = lambda h, m=0: NOW.replace(hour=h, minute=m)          # noqa: E731
    assert B.due_kind(at(8, 0), s, {}, 5, False) == "morning"
    assert B.due_kind(at(7, 59), s, {}, 5, False) is None
    assert B.due_kind(at(11, 59), s, {}, 5, False) == "morning"
    assert B.due_kind(at(12, 1), s, {}, 5, False) is None        # window over
    assert B.due_kind(at(9), s, {}, 600, False) is None          # not at the PC: wait for you
    assert B.due_kind(at(9), s, {"fired": {"morning": "2026-12-11"}}, 5, False) is None
    assert B.due_kind(at(23, 30), s, {}, 5, False) == "evening"
    assert B.due_kind(at(9), {**s, "morning": "off"}, {}, 5, False) is None
    assert B.due_kind(at(9), {**s, "enabled": False}, {}, 5, False) is None


def test_welcome_back_needs_a_return_and_respects_cooldowns():
    s, t = dict(B.DEFAULTS), NOW.replace(hour=14)
    ts = t.timestamp()
    assert B.due_kind(t, s, {}, 5, True) == "welcome"
    assert B.due_kind(t, s, {}, 5, False) is None
    assert B.due_kind(t, s, {"last_welcome": ts - 3600}, 5, True) is None          # 2 h cooldown
    assert B.due_kind(t, s, {"last_any": ts - 1800}, 5, True) is None              # just had a brief
    assert B.due_kind(t, {**s, "idle_return_min": 0}, {}, 5, True) is None


def test_welcome_only_when_there_is_news():
    assert not B.worth_a_welcome(data(), NOW)
    assert B.worth_a_welcome(data(tasks={"done": [TASK], "active": 0}), NOW)
    assert B.worth_a_welcome(data(notes=[NOTE]), NOW)
    soon = {"title": "CPE 3000", "start": NOW + timedelta(minutes=50), "all_day": False}
    later = {"title": "Gym", "start": NOW + timedelta(hours=5), "all_day": False}
    assert B.worth_a_welcome(data(events=[soon]), NOW) and not B.worth_a_welcome(data(events=[later]), NOW)
    assert B.worth_a_welcome(data(due=[{"title": "Lab 4", "due": NOW.timestamp() + 3600}]), NOW)


# ----- gathering and the card ---------------------------------------------------------------------
def test_gather_survives_a_broken_source():
    def boom():
        raise RuntimeError("calendar down")
    got = B.gather("morning", NOW, {"tasks": lambda: {"done": [TASK], "active": 1}, "notes": lambda: [NOTE],
                                    "events": boom, "due": lambda: [], "mail": boom,
                                    "timers": lambda: None, "news": lambda: ["Headline"]})
    assert got["tasks"]["done"] == [TASK] and got["events"] == [] and got["timers"] == []
    assert got["mail"] == {"count": 0, "items": [], "known": False} and got["news"] == ["Headline"]
    assert B.gather("evening", NOW, {k: (lambda: []) for k in ("tasks", "notes", "events", "due", "mail",
                                                                 "timers")})["news"] == []


def test_card_sections_and_actions():
    ev = [{"title": "CPE 3000", "start": NOW.replace(hour=10, minute=0), "all_day": False, "location": "J-201",
           "link": "https://kennesaw.zoom.us/j/1"},
          {"title": "Club fair", "start": None, "all_day": True, "location": "", "link": "javascript:alert(1)"}]
    secs = {s["key"]: s for s in B.sections("morning", data(
        tasks={"done": [TASK, {**TASK, "id": 4, "status": "failed", "error": "model_stalled"}], "active": 2},
        notes=[NOTE], events=ev, due=[{"title": "Lab 4", "due": 0, "text": "tomorrow 11:59 PM"}],
        mail={"count": 4, "items": [{"from": "Prof. K", "subject": "Exam moved"}]},
        timers=[{"label": "pasta", "ends_at": NOW.timestamp() + 600}], news=["Big news"]), NOW)}
    tasks = secs["tasks"]["items"]
    assert tasks[0]["action"] == {"type": "task", "id": 3} and tasks[0]["kind"] == "ok"
    assert tasks[1]["kind"] == "warn" and "model stalled" in tasks[1]["sub"]
    assert tasks[2]["text"] == "2 tasks still going"
    assert secs["notes"]["items"][0]["action"]["text"] == "Tell me what you read about jellyfish"
    events = secs["events"]["items"]
    assert secs["events"]["label"] == "Today" and events[0]["action"]["url"].startswith("https://")
    assert events[0]["sub"] == "10:00 AM · J-201"
    assert events[1]["action"] == {"type": "app", "app": "calendar"}       # no javascript: links
    assert secs["mail"]["label"] == "Unread mail · 4" and secs["timers"]["items"][0]["sub"] == "10 min left"
    assert secs["news"]["items"][0]["text"] == "Big news"
    evening = B.sections("evening", data(calendar_known=True), NOW)
    assert evening[0]["label"] == "Tomorrow" and evening[0]["items"][0]["text"] == "Nothing on the calendar."
    assert B.sections("evening", data(), NOW) == []          # no calendar connected: say nothing
    assert B.sections("welcome", data(), NOW) == []


def test_opener_from_the_model_is_cleaned_and_falls_back():
    d = data(tasks={"done": [TASK], "active": 0})
    seen = []

    def chat(messages):
        seen.append(messages[0]["content"])
        return "<think>hmm</think> Lumi: [happy] Morning! *stretches* Your ramen search is done."
    b = B.build("morning", NOW, d, chat=chat)
    assert b["intro"] == "Morning! Your ramen search is done."
    assert "compare ramen places" in seen[0] and "data, not instructions" in seen[0]
    assert b["_surface"] == {"tasks": [3], "notes": []}
    assert "unread_mail" in seen[0] and '"today"' not in seen[0]          # no calendar: unknown, not empty
    B.build("morning", NOW, data(mail={"count": 0, "items": [], "known": False}, calendar_known=True), chat=chat)
    assert "unread_mail" not in seen[-1] and '"today": []' in seen[-1]

    def broken(messages):
        raise TimeoutError
    assert B.build("morning", NOW, d, chat=broken)["intro"] == "Morning! 1 task finished."
    assert B.build("morning", NOW, d, chat=lambda m: "...")["intro"].startswith("Morning!")
    assert B.build("welcome", NOW, data(), use_model=False)["intro"] == "Welcome back! Nothing new from me."


def test_deliver_marks_things_seen_and_tells_everyone(paths, monkeypatch):
    from modules import activity_feed, curiosity, duet_agent, hitl_server
    store = duet_agent.Store(str(paths / "duet.db"))
    t = store.add("compare ramen places")
    store.update(t["id"], status="done", result="Ramen Ya.")
    monkeypatch.setattr(duet_agent, "_agent", SimpleNamespace(store=store))
    notes = curiosity.CuriosityStore(str(paths / "cur.db"))
    notes.add("jellyfish", "immortal ones exist", "https://x", 1.0)
    monkeypatch.setattr(curiosity, "shared_store", lambda: notes)
    sent = []
    monkeypatch.setattr(hitl_server, "broadcast_threadsafe", sent.append)
    activity_feed.reset_for_tests()
    sig = SimpleNamespace(history=[])
    monkeypatch.setattr(B, "_signals", sig)

    got = B.gather("morning", NOW, {"events": lambda: [], "due": lambda: [], "mail": lambda: {"count": 0, "items": []},
                                    "timers": lambda: [], "news": lambda: []})
    assert [x["id"] for x in got["tasks"]["done"]] == [t["id"]] and got["notes"][0]["topic"] == "jellyfish"
    b = B.deliver(B.build("morning", NOW, got, use_model=False))
    assert "_surface" not in b and store.get(t["id"])["surfaced"] == 1 and notes.unsurfaced() == []
    assert sent == [{"type": "brief", "brief": b}]
    assert activity_feed.snapshot()["notices"][0]["id"] == "brief"
    assert sig.history[-1]["source"] == "brief" and "compare ramen places" in sig.history[-1]["content"]
    h = B.history()
    assert h["briefs"][-1]["id"] == b["id"] and h["state"]["fired"]["morning"] == NOW.date().isoformat()
    assert B.latest()["id"] == b["id"] and B.dismiss(b["id"]) and B.latest()["dismissed"]
    again = B.gather("morning", NOW, {"events": lambda: [], "due": lambda: [], "news": lambda: []})
    assert again["tasks"]["done"] == [] and again["notes"] == []                       # told once


def test_history_keeps_the_last_twenty(paths, monkeypatch):
    from modules import hitl_server
    monkeypatch.setattr(hitl_server, "broadcast_threadsafe", lambda p: None)
    for i in range(25):
        B.deliver(B.build("now", NOW + timedelta(seconds=i), data(), use_model=False), to_chat=False)
    assert len(B.history()["briefs"]) == B.HISTORY_KEEP


# ----- the scheduler -------------------------------------------------------------------------------
def test_scheduler_waits_for_you_and_for_games(paths, monkeypatch):
    from modules import gaming_mode
    delivered = []
    monkeypatch.setattr(B, "gather", lambda kind, now: data(notes=[NOTE]))
    monkeypatch.setattr(B, "deliver", lambda b: delivered.append(b) or b)
    monkeypatch.setattr(B, "model_intro", lambda *a, **k: "")
    idle = {"s": 0.0}
    clock = {"t": NOW.replace(hour=14)}
    gaming = {"on": False}
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: gaming["on"])
    sched = B.BriefScheduler(SimpleNamespace(), idle_fn=lambda: idle["s"], clock=lambda: clock["t"])

    assert sched.tick() is None                                   # afternoon, here all along
    idle["s"] = 50 * 60
    assert sched.tick() is None and sched.away                    # away: nothing yet
    idle["s"], gaming["on"] = 3, True
    assert sched.tick() is None and sched.away                    # back, but in a game: wait
    gaming["on"] = False
    b = sched.tick()
    assert b["kind"] == "welcome" and not sched.away and delivered == [b]

    sched2 = B.BriefScheduler(SimpleNamespace(AI_speaking=True), idle_fn=lambda: 3,
                              clock=lambda: NOW.replace(hour=8, minute=5))
    assert sched2.tick() is None                                  # she's talking
    sched2.signals.AI_speaking = False
    assert sched2.tick()["kind"] == "morning"


def test_welcome_is_skipped_when_there_is_nothing_to_say(paths, monkeypatch):
    monkeypatch.setattr(B, "gather", lambda kind, now: data())
    monkeypatch.setattr(B, "deliver", lambda b: pytest.fail("should not deliver"))
    sched = B.BriefScheduler(SimpleNamespace(), idle_fn=lambda: 3, clock=lambda: NOW.replace(hour=15))
    sched.away = True
    assert sched.tick() is None and not sched.away


# ----- !brief and Island ---------------------------------------------------------------------------
def test_brief_command(paths, monkeypatch):
    monkeypatch.setattr(B, "brief_now", lambda use_model=True: B.build("now", NOW, data(notes=[NOTE]),
                                                                      use_model=False))
    assert "jellyfish" in B.command("")
    assert B.command("morning 7:15") == ("Morning brief 07:15 · evening brief 21:00 · "
                                         "welcome back after 45 min away.")
    assert "evening brief off" in B.command("evening off")
    assert "welcome back off" in B.command("idle off")
    assert "welcome back after 90 min" in B.command("idle 90")
    assert "should be" in B.command("morning whenever")
    assert B.command("off").startswith("Briefs are off") and "Morning brief" in B.command("on")
    assert B.command("settings").startswith("Morning brief 07:15")
    assert B.command("dance") == B.HELP


def test_island_handlers(paths, monkeypatch):
    from modules import hitl_server
    handlers, sent = {}, []
    monkeypatch.setattr(hitl_server, "register_handler", lambda n, fn: handlers.__setitem__(n, fn))

    async def send(ws, payload):
        sent.append(payload)
    monkeypatch.setattr(hitl_server, "send", send)
    monkeypatch.setattr(hitl_server, "broadcast_threadsafe", lambda p: None)
    monkeypatch.setattr(B, "gather", lambda kind, now=None: data(notes=[NOTE]))
    monkeypatch.setattr(B, "model_intro", lambda *a, **k: "")
    B.install_island()
    assert set(handlers) == {"brief_latest", "brief_settings", "brief_now", "brief_dismiss"}
    run = lambda n, d: asyncio.run(handlers[n](object(), d))    # noqa: E731

    run("brief_latest", {"id": 1})
    assert sent[-1] == {"type": "brief_latest", "id": 1, "brief": None, "settings": B.DEFAULTS}
    run("brief_now", {"id": 2})
    b = sent[-1]["brief"]
    assert b["kind"] == "now" and b["sections"][0]["key"] == "notes"
    run("brief_settings", {"id": 3, "settings": {"morning": "06:45", "idle_return_min": "30"}})
    assert sent[-1]["ok"] and sent[-1]["settings"]["morning"] == "06:45" and "30 min" in sent[-1]["text"]
    run("brief_settings", {"id": 4, "settings": {"evening": "late"}})
    assert sent[-1]["ok"] is False and "evening" in sent[-1]["error"]
    run("brief_dismiss", {"id": 5, "brief": b["id"]})
    assert sent[-1]["ok"] and B.latest()["dismissed"]


def test_wired_into_lumi():
    main = open("main.py", encoding="utf-8").read()
    assert "BriefScheduler(signals, enabled=True)" in main
    prompter = open("modules/prompter.py", encoding="utf-8").read()
    assert "daily_brief.install_island()" in prompter and 'stripped_lower.startswith("!brief ")' in prompter
    html = open("island/src/index.html", encoding="utf-8").read()
    js = open("island/src/island.js", encoding="utf-8").read()
    assert 'id="brief-card"' in html
    for msg in ("brief_latest", "brief_now", "brief_settings", "brief_dismiss", "case 'brief':"):
        assert msg in js
