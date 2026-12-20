"""Cancelling an agent run (docs/voice-hotkey-mode.md): the Alt chord and a spoken "stop" end the
harness between steps, with termination_reason "cancelled" and nothing run after the request."""

import asyncio
from types import SimpleNamespace

import pytest

from modules import voice_handoff
from modules.harness.hooks import HookRegistry
from modules.harness.loop import AgentHarness
from modules.harness.tasks import TaskStore
from modules.llm_providers import LLMResponse, ToolCall


@pytest.fixture(autouse=True)
def _clean_handoff_state():
    voice_handoff.end()
    yield
    voice_handoff.end()


def tc(name, **a):
    return LLMResponse(tool_calls=[ToolCall(name=name, arguments=a)])


def _harness(tmp_path, chat, dispatch):
    return AgentHarness(chat, dispatch, store=TaskStore(str(tmp_path / "lumi_tasks.json")),
                        tasks_dir=str(tmp_path), rules="1. Always call task_next.",
                        hooks=HookRegistry(str(tmp_path / "hooks")), mutating_tools={"write_file"})


def _run(h):
    return asyncio.run(h.run("tidy the folder", [{"role": "system", "content": "SYS"},
                                                 {"role": "user", "content": "tidy the folder"}]))


def test_cancel_before_the_first_step_runs_nothing(tmp_path):
    calls = []

    def chat(messages, tools):
        calls.append(1)
        return tc("task_add", description="sort files")

    voice_handoff.begin()
    voice_handoff.request_cancel("the Alt keys")
    res = _run(_harness(tmp_path, chat, lambda n, a: "ok"))
    assert res.termination_reason == "cancelled"
    assert calls == []                      # not even one model call


def test_cancel_during_a_run_stops_between_steps(tmp_path):
    ran = []

    def dispatch(name, args):
        ran.append(name)
        voice_handoff.request_cancel("you said stop")      # the user says stop during the first tool
        return "ok"

    script = [tc("task_add", description="sort files"), tc("task_next"),
              tc("write_file", path="a.txt", content="x"), tc("write_file", path="b.txt", content="y")]
    replies = iter(script)

    def chat(messages, tools):
        return next(replies, LLMResponse(content="done"))

    voice_handoff.begin()
    res = _run(_harness(tmp_path, chat, dispatch))
    assert res.termination_reason == "cancelled"
    assert ran == ["write_file"]            # task tools never reach dispatch; the running write finished, the next didn't
    assert res.steps <= 3


def test_a_run_without_cancel_is_unchanged(tmp_path):
    voice_handoff.begin()
    replies = iter([tc("task_add", description="one"), tc("task_next"), tc("task_complete", id=1, result="ok")])
    res = _run(_harness(tmp_path, lambda m, t: next(replies, LLMResponse(content="done")), lambda n, a: "ok"))
    assert res.termination_reason != "cancelled"


def test_spoken_stop_during_agent_work_cancels_it(monkeypatch):
    from modules.mic_input import MicInput
    mic = MicInput.__new__(MicInput)            # tests build MicInput without __init__, as the other mic tests do
    mic.signals = SimpleNamespace(call_muted=False)
    voice_handoff.begin()
    assert mic._deliver("stop") is False         # not posted as a turn
    assert voice_handoff.cancel_requested() is True
    assert voice_handoff.cancelled_by() == "you said stop"


def test_stop_with_no_agent_work_is_an_ordinary_turn(monkeypatch):
    from modules.mic_input import MicInput
    posted = []
    mic = MicInput.__new__(MicInput)
    mic.signals = SimpleNamespace(call_muted=False)
    monkeypatch.setattr(mic, "_post_turn", lambda text: posted.append(text))
    monkeypatch.setattr(mic, "_turnhold", lambda: SimpleNamespace(final=lambda text, now: text,
                                                                 hold=lambda *a: None))
    mic._deliver("stop")
    assert posted == ["stop"]
