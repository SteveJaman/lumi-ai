from types import SimpleNamespace

import pytest

from modules import runtime_state as rs


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def st():
    clock = Clock()
    s = rs.RuntimeState(clock)
    s.clock = clock
    return s


def ids(snap):
    return [x["id"] for x in snap["stages"]]


def test_a_deterministic_command_trail_has_no_model_stage(st):
    st.begin("voice")
    st.stage("listening")
    st.stage("transcribing")
    st.stage("intent", "pause", route="command")
    st.stage("executing", tool="Firefox")
    st.finish("complete")
    snap = st.snapshot()
    assert ids(snap) == ["listening", "transcribing", "intent", "executing", "complete"]
    assert snap["route"] == "command" and snap["model"] is None
    assert "inference" not in ids(snap)


def test_a_chat_trail_names_the_real_model_and_keeps_the_end_last_after_speech(st):
    st.begin("voice")
    st.stage("listening")
    st.stage("transcribing")
    st.stage("inference", model="qwen2.5:7b", route="chat")
    st.finish("complete")
    live = SimpleNamespace(AI_speaking=True, AI_tool="", speaking_as="shadow", duo_thinking="")
    snap = st.snapshot(live)
    assert ids(snap) == ["listening", "transcribing", "inference", "speaking", "complete"]
    assert snap["model"] == "qwen2.5:7b"
    assert snap["character"] == "shadow" and snap["speaking"] is True and snap["active"] is True


def test_the_same_stage_twice_updates_instead_of_repeating(st):
    st.begin("typed")
    st.stage("executing", "scroll")
    st.stage("executing", "scroll down")
    snap = st.snapshot()
    assert ids(snap) == ["executing"] and snap["stages"][0]["detail"] == "scroll down"


def test_stages_after_the_turn_ended_are_ignored_except_speech(st):
    st.begin("typed")
    st.stage("intent")
    st.finish("error", "no tab")
    st.stage("executing")
    assert ids(st.snapshot()) == ["intent", "error"]
    st.finish("complete")                         # the first outcome stands
    assert st.snapshot()["outcome"] == "error"


def test_idle_before_anything_happens(st):
    snap = st.snapshot()
    assert snap["active"] is False and snap["stages"] == [] and snap["outcome"] is None


def test_a_finished_trail_lingers_then_goes_inactive(st):
    st.begin("typed")
    st.stage("intent")
    st.finish("complete")
    assert st.snapshot()["active"] is True
    st.clock.t += rs.LINGER_S + 1
    assert st.snapshot()["active"] is False


def test_a_dropped_utterance_cannot_leave_it_stuck_on_listening(st):
    st.begin("voice")
    st.stage("listening")
    assert st.snapshot()["active"] is True
    st.clock.t += rs.STALE_S + 1
    snap = st.snapshot()
    assert snap["active"] is False and snap["stages"] == []


def test_a_running_tool_or_speech_keeps_a_quiet_turn_alive(st):
    st.begin("voice")
    st.stage("planning")
    st.clock.t += rs.STALE_S + 5
    busy = SimpleNamespace(AI_speaking=False, AI_tool="browse_url", speaking_as="", duo_thinking="")
    snap = st.snapshot(busy)
    assert snap["active"] is True and snap["tool"] == "browse_url"


def test_approvals_are_counted_and_shown(st):
    st.begin("typed")
    st.approval(True)
    assert st.snapshot()["approval"] is True and "approval" in ids(st.snapshot())
    st.approval(False)
    assert st.snapshot()["approval"] is False


def test_subscribers_get_each_change_and_a_bad_one_cannot_break_it(st):
    seen = []
    st.subscribe(lambda s: (_ for _ in ()).throw(RuntimeError("boom")))
    st.subscribe(seen.append)
    st.begin("typed")
    st.stage("intent")
    st.finish("cancelled")
    assert [ids(s)[-1] if s["stages"] else None for s in seen] == [None, "intent", "cancelled"]
    assert seen[-1]["seq"] > seen[0]["seq"]


def test_unknown_stages_are_refused(st):
    st.begin("typed")
    st.stage("haiku")
    assert st.snapshot()["stages"] == []


def test_switched_off_records_nothing(st, monkeypatch):
    monkeypatch.setenv("LUMI_RUNTIME_STATE", "0")
    st.begin("typed")
    st.stage("intent")
    assert st.snapshot()["stages"] == []
