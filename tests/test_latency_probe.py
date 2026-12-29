import json
import os

import pytest

from modules import latency_probe as lp


@pytest.fixture(autouse=True)
def probe_file(tmp_path, monkeypatch):
    p = tmp_path / "latency.jsonl"
    monkeypatch.setenv("LUMI_LATENCY_PATH", str(p))
    monkeypatch.setenv("LUMI_LATENCY", "1")
    lp._cur = None
    yield p
    lp._cur = None


def test_a_voice_command_records_stages_from_speech_end(probe_file):
    lp.speech_end(now=10.0)
    lp.mark("stt_done", now=10.4)
    lp.mark("route", now=10.45)
    lp.mark("tool_sent", now=10.46)
    lp.mark("tool_done", now=10.9)
    rec = lp.finish("direct_video")
    assert rec["stages"] == {"stt_done": 0.4, "route": 0.45, "tool_sent": 0.46, "tool_done": 0.9}
    row = json.loads(probe_file.read_text(encoding="utf-8").splitlines()[0])
    assert row["source"] == "voice" and row["route"] == "direct_video" and row["outcome"] == "ok"


def test_the_first_mark_of_a_stage_wins_and_marks_outside_a_command_are_ignored(probe_file):
    lp.mark("stt_done", now=1.0)            # no command in progress: ignored
    assert lp.finish("model") is None
    lp.speech_end(now=5.0)
    lp.mark("stt_done", now=5.2)
    lp.mark("stt_done", now=9.0)            # a second stt_done in the same command is ignored
    assert lp.finish("model")["stages"] == {"stt_done": 0.2}


def test_a_typed_command_does_not_replace_a_voice_one_in_progress():
    lp.speech_end(now=1.0)
    lp.start_if_idle("typed", now=2.0)
    rec = lp.finish("model")
    assert rec["source"] == "voice"


def test_a_typed_command_is_timed_from_its_start():
    lp.start_if_idle("typed", now=3.0)
    lp.mark("route", now=3.1)
    assert lp.finish("direct_video")["stages"] == {"route": 0.1}


def test_summary_gives_median_and_p95_per_stage(probe_file):
    rows = [{"route": "direct_video", "stages": {"tool_done": v}} for v in (0.1, 0.2, 0.3, 0.4, 1.0)]
    rows.append({"route": "model", "stages": {"tool_done": 9.0}})
    probe_file.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    s = lp.summary("direct_video")["tool_done"]
    assert s["n"] == 5 and s["median"] == 0.3 and s["p95"] == 1.0


def test_switched_off_writes_nothing(probe_file, monkeypatch):
    monkeypatch.setenv("LUMI_LATENCY", "0")
    lp.speech_end(now=1.0)
    lp.mark("route", now=1.1)
    assert lp.finish("direct_video") is None
    assert not probe_file.exists()


def test_a_turn_the_model_answers_is_timed_to_her_first_sound(probe_file):
    lp.speech_end(now=10.0)
    lp.mark("stt_done", now=10.3)
    lp.follow()
    lp.heard(now=10.4)                       # the end of an earlier line: this turn has said nothing yet
    for stage, at in (("prompt_ready", 10.5), ("first_token", 10.7), ("first_clause", 10.8), ("tts_first_audio", 11.0)):
        lp.mark(stage, now=at)
    lp.heard(now=11.1)
    lp.heard(now=12.0)                       # her next sentence is not another turn
    rows = [json.loads(x) for x in probe_file.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1 and rows[0]["stages"]["audible"] == 1.1 and rows[0]["outcome"] == "ok" and rows[0]["turn"]


def test_an_answer_without_sound_is_closed_by_the_next_turn(probe_file):
    lp.start_if_idle("typed", now=1.0)
    lp.follow()
    lp.mark("first_token", now=1.4)
    lp.start_if_idle("typed", now=9.0)
    lp.mark("route", now=9.1)
    assert lp.finish("direct_video")["stages"] == {"route": 0.1}
    first = json.loads(probe_file.read_text(encoding="utf-8").splitlines()[0])
    assert first["outcome"] == "no_sound" and first["stages"] == {"first_token": 0.4}


def test_a_stop_is_timed_from_when_you_started_talking(probe_file):
    lp.interrupted(5.0, now=5.35)
    assert json.loads(probe_file.read_text(encoding="utf-8"))["stages"] == {"stopped": 0.35}
