"""Phase 2 of the autonomy plan: intent routing, the run record (pause, resume, steer, cancel, restart),
the loop's control checks and partial summaries (no bare '...')."""

import asyncio

import pytest

from modules import autonomous_queue as q
from modules import intent
from modules import voice_handoff
from modules.harness.hooks import HookRegistry
from modules.harness.loop import AgentHarness
from modules.harness.tasks import TaskStore
from modules.llm_providers import LLMResponse, ToolCall


# ---------- intent: no magic phrase needed ----------

@pytest.mark.parametrize("text,want", [
    ("list the 3 newest files in my Downloads folder", "agent_goal"),
    ("Lumi, can you list my files", "agent_goal"),
    ("please check my email", "agent_goal"),
    ("play some jazz on spotify", "agent_goal"),
    ("set a timer for 5 minutes", "agent_goal"),
    ("open a new tab", "agent_goal"),
    ("use your tools to look up the weather", "agent_goal"),
    ("agent: summarize the news", "agent_goal"),
    ("pause the video", "fastpath"),
    ("what is 12 times 7", "fastpath"),
    ("what is the capital of France?", "chat"),
    ("how do I open a PDF in python?", "chat"),
    ("tell me about the history of Rome", "chat"),
    ("I think the weather is nice today", "chat"),
    ("read the room", "chat"),
    ("", "chat"),
])
def test_intent_routes_without_a_magic_phrase(text, want):
    assert intent.classify(text) == want


def test_a_question_about_a_tool_target_stays_chat():
    assert intent.classify("can you tell me how my email inbox works?") == "chat"


# ---------- run record ----------

@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "queue.db")


def test_start_and_read_back_with_budgets(db):
    sid = q.start("tidy the folder", {"max_steps": 40, "max_wall_time_sec": 600}, db_path=db)
    r = q.get(sid, db)
    assert r["status"] == "running" and r["goal"] == "tidy the folder"
    assert r["budgets"] == {"max_steps": 40, "max_wall_time_sec": 600}


def test_budgets_are_clamped(db):
    sid = q.start("x", {"max_steps": 10**6, "max_retries": -3}, db_path=db)
    assert q.get(sid, db)["budgets"] == {"max_steps": 2000, "max_retries": 0}


def test_pause_then_control_reports_it(db):
    sid = q.start("goal", db_path=db)
    assert q.pause(sid, db) is True
    assert q.control(sid, db)["pause"] is True
    assert q.get(sid, db)["status"] == "paused"


def test_cancel_only_from_running_or_paused(db):
    sid = q.start("goal", db_path=db)
    q.finish(sid, "task_complete", "done", 3, db)
    assert q.cancel(sid, db) is False
    sid2 = q.start("goal2", db_path=db)
    assert q.cancel(sid2, db) is True
    assert q.control(sid2, db)["cancel"] is True


def test_steer_is_read_once_in_order(db):
    sid = q.start("goal", db_path=db)
    assert q.steer(sid, "use the Desktop folder", db) is True
    assert q.steer(sid, "skip the old files", db) is True
    first = q.control(sid, db)
    assert first["steers"] == ["use the Desktop folder", "skip the old files"]
    assert q.control(sid, db)["steers"] == []          # each note reaches the model once


def test_steer_refused_once_the_run_has_ended(db):
    sid = q.start("goal", db_path=db)
    q.finish(sid, "task_complete", "", 1, db)
    assert q.steer(sid, "too late", db) is False


def test_restart_marks_running_runs_paused(db):
    a = q.start("first", db_path=db)
    b = q.start("second", db_path=db)
    q.finish(b, "task_complete", "", 1, db)
    assert q.recover_on_boot(db) == 1
    assert q.get(a, db)["status"] == "paused"
    assert "restarted" in q.get(a, db)["summary"]
    assert q.get(b, db)["status"] == "done"


def test_finish_maps_terminations_to_statuses(db):
    cases = {"task_complete": "done", "turn_complete": "done", "cancelled": "cancelled",
             "paused": "paused", "error": "failed", "safety_cap": "stopped", "stagnant": "stopped"}
    for reason, status in cases.items():
        sid = q.start(reason, db_path=db)
        assert q.finish(sid, reason, "", 0, db) == status


def test_latest_finds_the_live_run(db):
    q.start("old", db_path=db)
    sid = q.start("new", db_path=db)
    assert q.latest(("running",), db)["session_id"] == sid


def test_run_command_replies(db):
    assert "No runs" in q.command("!run", db)["reply"]
    assert "Nothing is running to pause" in q.command("!run pause", db)["reply"]
    sid = q.start("tidy the folder", db_path=db)
    assert q.command("!run steer", db)["reply"].startswith("Tell me what")
    assert "Noted" in q.command("!run steer use Desktop", db)["reply"]
    assert q.control(sid, db)["steers"] == ["use Desktop"]
    out = q.command("!run cancel", db)
    assert out["cancel_now"] is True and q.get(sid, db)["status"] == "cancelled"
    assert "Try:" in q.command("!run frobnicate", db)["reply"]


# ---------- the loop: control, notes, partial summaries ----------

@pytest.fixture(autouse=True)
def _clean_handoff():
    voice_handoff.end()
    yield
    voice_handoff.end()


def tc(name, **a):
    return LLMResponse(tool_calls=[ToolCall(name=name, arguments=a)])


def _harness(tmp_path, chat, dispatch, control_fn=None):
    return AgentHarness(chat, dispatch, store=TaskStore(str(tmp_path / "lumi_tasks.json")),
                        tasks_dir=str(tmp_path), rules="1. Always call task_next.",
                        hooks=HookRegistry(str(tmp_path / "hooks")), mutating_tools={"write_file"},
                        control_fn=control_fn)


def _run(h):
    return asyncio.run(h.run("tidy the folder", [{"role": "system", "content": "SYS"},
                                                 {"role": "user", "content": "tidy the folder"}]))


def test_pause_before_the_first_step_runs_nothing(tmp_path):
    calls = []

    def chat(messages, tools):
        calls.append(1)
        return tc("task_add", description="sort files")

    h = _harness(tmp_path, chat, lambda n, a: "ok", control_fn=lambda: {"pause": True})
    res = _run(h)
    assert res.termination_reason == "paused"
    assert calls == []
    assert "Say \"resume\"" in res.final_text


def test_cancel_after_a_write_reports_what_was_done(tmp_path):
    ran = []

    def dispatch(name, args):
        ran.append(name)
        return "Created notes.md"

    script = [tc("task_add", description="sort files"), tc("task_next"), tc("write_file", path="notes.md", content="x")]
    chat = lambda messages, tools: script.pop(0) if script else tc("task_add", description="more")
    h = _harness(tmp_path, chat, dispatch, control_fn=lambda: {"cancel": bool(ran)})
    res = _run(h)
    assert res.termination_reason == "cancelled"
    assert ran == ["write_file"]
    assert "Done so far" in res.final_text and "write_file" in res.final_text
    assert res.final_text != "..."


def test_cancel_before_anything_says_so_instead_of_dots(tmp_path):
    h = _harness(tmp_path, lambda m, t: tc("task_add", description="x"), lambda n, a: "ok",
                 control_fn=lambda: {"cancel": True})
    res = _run(h)
    assert res.termination_reason == "cancelled"
    assert res.final_text == "I stopped before doing anything."


def test_a_steer_note_reaches_the_next_model_call(tmp_path):
    seen = []
    script = [tc("task_add", description="sort files")]

    def chat(messages, tools):
        seen.append([m.get("content", "") for m in messages])
        return script.pop(0) if script else LLMResponse(content="done")

    notes = iter([{"steers": ["use the Desktop folder"]}])
    h = _harness(tmp_path, chat, lambda n, a: "ok",
                 control_fn=lambda: next(notes, {}))
    _run(h)
    assert any("use the Desktop folder" in c for c in seen[0])
    assert any("[Note from the user" in c for c in seen[0])


def test_no_control_fn_keeps_the_old_behaviour(tmp_path):
    h = _harness(tmp_path, lambda m, t: LLMResponse(content="hi there"), lambda n, a: "ok")
    res = _run(h)
    assert res.termination_reason != "paused" and res.termination_reason != "cancelled"


# ---------- critic model pass, snapshots, undo, yielding, resident model ----------

import asyncio as _asyncio  # noqa: E402

from modules import action_journal as aj  # noqa: E402
from modules import automation_stop, standing_rules as sr  # noqa: E402
import constants as _constants  # noqa: E402
from modules import gaming_mode  # noqa: E402
from modules.prompter import Prompter  # noqa: E402


@pytest.fixture
def journal(tmp_path, monkeypatch):
    monkeypatch.setattr(aj, "DB_PATH", str(tmp_path / "journal.db"))
    monkeypatch.setattr(aj, "SNAP_ROOT", str(tmp_path / "snaps"))
    monkeypatch.setattr(sr, "DB_PATH", str(tmp_path / "rules.db"))
    from modules import agent_tools
    monkeypatch.setattr(agent_tools, "WORKSPACE_ROOT", str(tmp_path))   # paths resolve inside the temp folder
    return tmp_path


def _prompter(run_id="run-1"):
    p = Prompter.__new__(Prompter)
    p._journal_run_id = run_id
    return p


def test_latest_run_with_changes_is_none_on_an_empty_journal(journal):
    assert aj.latest_run_with_changes() is None
    assert "Nothing to undo" in aj.undo_last()


def test_undo_puts_back_the_file_a_run_changed(journal):
    target = journal / "notes.md"
    target.write_text("before", encoding="utf-8")
    p = _prompter("run-undo")
    p._snapshot_before_write("write_file", {"path": str(target)})   # taken before the write
    target.write_text("after", encoding="utf-8")
    assert aj.latest_run_with_changes() == "run-undo"
    reply = aj.undo_last()
    assert target.read_text(encoding="utf-8") == "before"
    assert "Undid run run-undo" in reply and "restored" in reply
    assert aj.latest_run_with_changes() is None            # nothing left to undo after that


def test_undo_removes_a_file_the_run_created(journal):
    target = journal / "made.md"
    p = _prompter("run-new")
    p._snapshot_before_write("write_file", {"path": str(target)})   # no file yet: undo deletes it
    target.write_text("made by the run", encoding="utf-8")
    aj.undo_last()
    assert not target.exists()


def test_only_write_tools_take_a_snapshot(journal):
    target = journal / "keep.md"
    target.write_text("x", encoding="utf-8")
    _prompter("run-read")._snapshot_before_write("read_file", {"path": str(target)})
    assert aj.entries("run-read") == []


def test_critic_model_pass_runs_for_a_pre_approved_write(journal, monkeypatch):
    monkeypatch.setenv("LUMI_CRITIC_MODEL", "1")
    sr.add_rule("write_file", "path_prefix", str(journal), "notes")
    seen = []
    p = _prompter()
    monkeypatch.setattr(p, "_critic_llm", lambda: (lambda prompt: seen.append(prompt) or
                        '{"approve_to_proceed": false, "risk_level": "medium", "reason": "not a note", "injection": false}'))
    refusal, pre = _asyncio.run(p._policy_gate("write_file", {"path": str(journal / "a.md"), "content": "x"}))
    assert refusal is None
    assert pre is False                       # the critic objected: the usual approval card applies instead
    assert seen                               # and the model was asked


def test_critic_model_pass_is_skipped_in_tests_by_default(journal, monkeypatch):
    monkeypatch.delenv("LUMI_CRITIC_MODEL", raising=False)
    monkeypatch.setenv("LUMI_CRITIC_MODEL", "0")
    sr.add_rule("write_file", "path_prefix", str(journal), "notes")
    p = _prompter()
    called = []
    monkeypatch.setattr(p, "_critic_llm", lambda: called.append(1) or (lambda prompt: ""))
    _asyncio.run(p._policy_gate("write_file", {"path": str(journal / "b.md"), "content": "x"}))
    assert called == []


def test_should_yield_when_gaming_mode_is_on(monkeypatch):
    monkeypatch.setattr(_constants, "GAMING_MODE", True)
    assert automation_stop.should_yield() is True
    monkeypatch.setattr(_constants, "GAMING_MODE", False)
    monkeypatch.setattr(automation_stop, "fullscreen_foreground", lambda: False)
    assert automation_stop.should_yield() is False


def test_resident_model_keeps_alive_except_in_gaming_mode(monkeypatch):
    monkeypatch.setattr(_constants, "GAMING_MODE", False)
    assert gaming_mode.keep_alive(-1) == -1
    monkeypatch.setattr(_constants, "GAMING_MODE", True)
    assert gaming_mode.keep_alive(-1) == 0
