"""The trigger runtime: off by default, configured from data/tasks/triggers.json, and dispatches
agent goals into the queue (never running them) and everything else as a notice."""

import json
import sqlite3

import pytest

from modules import activity_feed, autonomous_queue as q
from modules import automation_stop
from modules import trigger_runtime as tr


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "DB_PATH", str(tmp_path / "queue.db"))
    monkeypatch.delenv("LUMI_TRIGGERS", raising=False)
    automation_stop.clear()
    notices = []
    monkeypatch.setattr(activity_feed, "notify", lambda title, body="", kind="info", *a, **k: notices.append((title, kind)))
    yield tmp_path, notices
    automation_stop.clear()


def test_off_unless_the_switch_is_one(env, monkeypatch):
    assert tr.enabled() is False
    assert tr.start() is None
    monkeypatch.setenv("LUMI_TRIGGERS", "0")
    assert tr.enabled() is False
    monkeypatch.setenv("LUMI_TRIGGERS", "1")
    assert tr.enabled() is True


def test_a_missing_config_means_no_sources(env, tmp_path):
    cfg = tr.load_config(str(tmp_path / "nope.json"))
    bus = tr.make_bus(config=cfg)
    assert bus._schedules == [] and bus._folders == {} and bus._idle_armed is False


def test_a_bad_config_is_ignored_not_fatal(env, tmp_path, capsys):
    p = tmp_path / "triggers.json"
    p.write_text("[1, 2, 3]", encoding="utf-8")
    assert tr.load_config(str(p))["schedules"] == []
    p.write_text("{not json", encoding="utf-8")
    assert tr.load_config(str(p))["folders"] == []


def test_config_builds_schedules_folders_and_idle(env, tmp_path):
    folder = tmp_path / "Dl"
    folder.mkdir()
    cfg = {"schedules": [{"name": "morning", "time": "08:00", "text": "Give me my morning brief"},
                         {"name": "broken", "time": "99:00", "text": "x"}],
           "folders": [{"name": "Downloads", "path": str(folder)}],
           "idle_return_min": 15}
    bus = tr.make_bus(config=cfg)
    assert [s["name"] for s in bus._schedules] == ["morning"]     # the bad one is skipped
    assert "Downloads" in bus._folders
    assert bus._idle_armed and bus._idle_min_s == 900.0


def test_an_agent_request_is_queued_and_not_run(env):
    tmp, notices = env
    bus = tr.make_bus(config={"schedules": [], "folders": []})
    dispatch = tr.make_dispatch()
    assert dispatch("list the newest files in my Downloads folder") is True
    rows = q.queued_runs()
    assert len(rows) == 1 and rows[0]["source"] == "trigger" and rows[0]["status"] == "queued"
    assert q.latest(("running",)) is None                          # nothing started by itself
    assert notices and notices[0][0] == "Queued for you"


def test_a_plain_notice_is_shown_and_queues_nothing(env):
    tmp, notices = env
    dispatch = tr.make_dispatch()
    assert dispatch("Good morning. Here is your day.") is True
    assert q.queued_runs() == []
    assert notices == [("Lumi", "info")]


def test_nothing_is_dispatched_while_halted(env):
    tmp, notices = env
    automation_stop.halt("test")
    dispatch = tr.make_dispatch()
    assert dispatch("list my files") is False
    assert q.queued_runs() == [] and notices == []


def test_the_bus_keeps_a_trigger_until_the_halt_clears(env):
    tmp, notices = env
    # its own database and no game/Gaming Mode check: the real ones would decide this test
    bus = tr.make_bus(config={"schedules": [], "folders": []}, db_path=str(tmp / "bus.db"),
                      should_yield=lambda: False)
    bus.submit("schedule", "list my files", "k-halt")
    automation_stop.halt("test")
    assert bus.drain() == 0
    automation_stop.clear()
    assert bus.drain() == 1
    assert len(q.queued_runs()) == 1


def test_start_runs_the_bus_only_when_switched_on(env, monkeypatch):
    started = []
    monkeypatch.setattr("modules.trigger_bus.TriggerBus.start", lambda self, interval_s=30.0: started.append(interval_s))
    monkeypatch.setattr(tr, "_bus", None)
    monkeypatch.setenv("LUMI_TRIGGERS", "1")
    bus = tr.start()
    assert bus is not None and started == [tr.TICK_S]
    assert tr.start() is bus                              # started once
    tr.stop()


def test_the_queue_gets_a_source_column_on_an_old_database(tmp_path):
    old = tmp_path / "old.db"
    conn = sqlite3.connect(str(old))
    conn.execute("CREATE TABLE runs (session_id TEXT PRIMARY KEY, goal TEXT NOT NULL, status TEXT NOT NULL,"
                 " budgets_json TEXT NOT NULL, steps INTEGER NOT NULL DEFAULT 0, summary TEXT NOT NULL DEFAULT '',"
                 " created_at REAL NOT NULL, updated_at REAL NOT NULL)")
    conn.execute("INSERT INTO runs VALUES ('old-1','old goal','done','{}',0,'',1,1)")
    conn.commit()
    conn.close()
    sid = q.enqueue("a new trigger goal", db_path=str(old))
    assert q.get("old-1", str(old))["source"] == "user"
    assert q.get(sid, str(old))["source"] == "trigger"
    assert [r["goal"] for r in q.queued_runs(db_path=str(old))] == ["a new trigger goal"]


def test_a_restart_pauses_running_runs_but_leaves_queued_ones(tmp_path):
    db = str(tmp_path / "r.db")
    running = q.start("cut off", db_path=db)
    queued = q.enqueue("waiting", db_path=db)
    assert q.recover_on_boot(db) == 1
    assert q.get(running, db)["status"] == "paused"
    assert q.get(queued, db)["status"] == "queued"
