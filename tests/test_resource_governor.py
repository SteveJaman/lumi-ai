"""The light speech loader, the resource governor and the benchmark's grader (docs/performance.md)."""
import importlib.util
import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from modules import gaming_mode, resource_governor as rg, router, speech_workers

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
voice = pytest.mark.skipif(not (importlib.util.find_spec("RealtimeSTT") and importlib.util.find_spec("faster_whisper")),
                           reason="needs the voice extra")


def _py(code):
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    return r.stdout.strip().splitlines()[-1]


# ── speech without torch ──
@voice
def test_the_recorder_loads_without_the_heavy_libraries_and_leaves_no_stand_ins():
    out = _py("import sys;from modules import speech_workers as w;R=w.recorder_class();"
              "print(R.__name__,[m for m in ('torch','transformers','sklearn','openwakeword','halo','pvporcupine','ctranslate2.converters') if m in sys.modules])")
    assert out == "AudioToTextRecorder []"


@voice
def test_the_mic_reader_process_has_no_whisper_in_it():
    out = _py("import sys;from modules import speech_workers as w;m=w._child_imports('_audio_data_worker');"
              "print(callable(m.AudioToTextRecorder._audio_data_worker),'ctranslate2' in sys.modules,'main' in sys.modules)")
    assert out == "True False False"


@voice
def test_the_voice_detector_hears_silence_as_silence_and_keeps_its_state():
    import numpy as np
    v = speech_workers.Silero()
    quiet = [float(v(np.zeros(512, "float32"), 16000).item()) for _ in range(20)]
    assert max(quiet) < 0.3
    h = v._h.copy()
    v(np.random.default_rng(0).normal(0, .2, 512).astype("float32"))
    assert (v._h != h).any()
    v.reset_states()
    assert not v._h.any() and not v._tail.any()


@voice
def test_the_switch_brings_the_libraries_own_loading_back(monkeypatch):
    monkeypatch.setenv("LUMI_LIGHT_SPEECH", "0")
    monkeypatch.setattr(speech_workers, "_recorder", None)
    monkeypatch.setattr(speech_workers, "_import_recorder", lambda: pytest.fail("used the light loader"))
    monkeypatch.setitem(sys.modules, "RealtimeSTT", SimpleNamespace(AudioToTextRecorder="theirs"))
    assert speech_workers.recorder_class() == "theirs"


def test_a_worker_process_does_not_run_main_again(monkeypatch):
    from multiprocessing import process, spawn
    got = {}
    monkeypatch.setattr(spawn, "get_preparation_data", lambda n: {"name": n, "init_main_from_path": "main.py", "dir": "."})
    before = spawn.get_preparation_data
    monkeypatch.setattr(process.BaseProcess, "start", lambda self: got.update(spawn.get_preparation_data("w")))
    speech_workers._process(target=lambda: None).start()
    assert got == {"name": "w", "dir": "."} and spawn.get_preparation_data is before


# ── the governor ──
class Desk:
    def __init__(self, **kw):
        self.full, self.idle_s, self.t, self.models, self.free, self.gone, self.warmed = False, 0, 0.0, [], 8.0, [], 0
        self.signals = SimpleNamespace(AI_thinking=False)
        self.g = rg.Governor(self.signals, fullscreen=lambda: self.full, idle=lambda: self.idle_s, ps=lambda: self.models,
                             unload=lambda n: self.gone.append(n) or True, warm=self._warm, free=lambda: self.free,
                             models=lambda: {"qwen3.5:9b", "nomic-embed-text:latest"}, clock=lambda: self.t)

    def _warm(self):
        self.warmed += 1

    def ticks(self, n):
        for _ in range(n):
            self.t += rg.TICK_S
            self.g.tick()
        return self.g.mode


def test_a_full_screen_game_frees_the_card_but_only_of_lumis_models():
    d = Desk()
    d.models = [{"name": "qwen3.5:9b"}, {"name": "someone-elses:70b"}]
    d.full = True
    assert d.ticks(1) == "active" and not d.gone          # one look isn't enough
    assert d.ticks(1) == "game" and d.gone == ["qwen3.5:9b"]
    d.ticks(5)
    assert d.gone == ["qwen3.5:9b"]                       # once, not every tick
    d.full = False
    assert d.ticks(2) == "game" and d.ticks(1) == "active"


def test_an_answer_under_way_finishes_first():
    d = Desk()
    d.models, d.full, d.signals.AI_thinking = [{"name": "qwen3.5:9b"}], True, True
    d.ticks(4)
    assert d.g.mode == "game" and not d.gone
    d.signals.AI_thinking = False
    d.ticks(1)
    assert d.gone == ["qwen3.5:9b"]


def test_being_away_frees_the_card_too():
    d = Desk()
    d.models, d.idle_s = [{"name": "nomic-embed-text"}], rg.AWAY_MIN * 60
    assert d.ticks(2) == "away" and d.gone == ["nomic-embed-text"]


def test_the_routing_model_comes_back_only_when_there_is_room(monkeypatch):
    monkeypatch.setattr(router, "enabled", lambda: True)
    monkeypatch.setattr(router, "classifier_model", lambda: "tiny:1b")
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    d = Desk()
    d.free = 1.5
    d.ticks(13)
    assert d.warmed == 0
    d.free = 6.0
    d.ticks(12)
    assert d.warmed == 1
    d.models = [{"name": "tiny:1b"}]
    d.ticks(24)
    assert d.warmed == 1


def test_the_routing_model_stays_away_while_a_team_works(monkeypatch):
    from modules import duet_agent
    monkeypatch.setattr(router, "enabled", lambda: True)
    monkeypatch.setattr(router, "classifier_model", lambda: "tiny:1b")
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    monkeypatch.setattr(duet_agent, "_agent", SimpleNamespace(current=12))
    d = Desk()
    d.ticks(26)
    assert d.warmed == 0                                  # both at once spill out of the card: five times slower
    duet_agent._agent.current = None
    d.ticks(13)
    assert d.warmed == 1


def test_the_routing_model_returns_as_soon_as_you_do(monkeypatch):
    monkeypatch.setattr(router, "enabled", lambda: True)
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    d = Desk()
    d.full = True
    assert d.ticks(2) == "game" and d.warmed == 0
    d.full = False
    assert d.ticks(rg.LEAVE) == "active" and d.warmed == 1


def test_keep_alive_follows_the_mode(monkeypatch):
    monkeypatch.setattr(gaming_mode.constants, "GAMING_MODE", False)
    monkeypatch.setattr(rg, "_current", None)
    assert gaming_mode.keep_alive("10m") == "10m"
    monkeypatch.setattr(rg, "_current", SimpleNamespace(mode="game", talking=lambda: False))
    assert gaming_mode.keep_alive("10m") == rg.GAME_KEEP_ALIVE and gaming_mode.keep_alive(-1) == rg.GAME_KEEP_ALIVE and gaming_mode.keep_alive(0) == 0
    monkeypatch.setattr(rg, "_current", SimpleNamespace(mode="game", talking=lambda: True))
    assert gaming_mode.keep_alive("10m") == rg.TALK_KEEP_ALIVE and gaming_mode.keep_alive(0) == 0        # in the middle of a talk
    monkeypatch.setattr(gaming_mode.constants, "GAMING_MODE", True)
    assert gaming_mode.keep_alive("10m") == 0


def test_lumis_models_come_from_her_settings():
    got = rg.lumis_models()
    assert "qwen2.5vl:latest" in got and "lumi-reflex:latest" in got and all(":" in n for n in got)


def test_it_is_off_when_switched_off(monkeypatch):
    monkeypatch.setenv("LUMI_GOVERNOR", "0")
    assert rg.start(SimpleNamespace()) is None and rg.mode() == "active"


def test_the_report_names_every_part(monkeypatch):
    monkeypatch.setattr(rg, "loaded", lambda: [{"name": "m:1", "size_vram": 2.5e9}])
    monkeypatch.setattr(rg, "vram_free_gb", lambda: 6.0)
    monkeypatch.setattr(rg.time, "sleep", lambda s: None)
    text = rg.report()
    assert all(w in text for w in ("Lumi:", "Island:", "Ollama:", "m:1 (2.5 GB)", "6.0 GB free"))


# ── sharing the work with a game, one context size, and replies first ──
@pytest.fixture
def desk(monkeypatch):
    d = Desk()
    monkeypatch.setattr(rg, "_current", d.g)
    monkeypatch.setattr(gaming_mode.constants, "GAMING_MODE", False)
    monkeypatch.setattr(router, "classifier_model", lambda: "tiny:1b")
    monkeypatch.setattr(rg, "_shape", lambda m: (28, 4.7) if m == "qwen3.5:9b" else (24, 1.0))
    monkeypatch.setattr(rg, "_cores", lambda: 8)
    return d


def test_a_game_gets_part_of_the_card_back_and_the_model_returns_whole_afterwards(desk, monkeypatch):
    assert "num_gpu" not in rg.options("qwen3.5:9b", {"temperature": 0})
    desk.full, desk.free = True, 3.0                                     # a game that leaves no room for all of it
    desk.ticks(2)
    assert rg.options("qwen3.5:9b", {})["num_gpu"] == 20                 # 70% of 28 layers and the output
    assert "num_gpu" not in rg.options("small:1b", {}) and rg.options("qwen3.5:9b", {"num_gpu": 0})["num_gpu"] == 0
    desk.models, desk.full, desk.gone = [{"name": "qwen3.5:9b"}], False, []
    desk.signals.AI_thinking = True
    desk.ticks(3)
    assert desk.g.mode == "active" and not desk.gone                     # never under an answer
    desk.signals.AI_thinking = False
    desk.ticks(2)
    assert not desk.gone                                                 # nor in the middle of a talk
    desk.ticks(int(rg.TALK_S / rg.TICK_S) + 1)
    assert desk.gone == ["qwen3.5:9b"] and not desk.g.shared
    desk.models = []
    monkeypatch.setattr(gaming_mode.constants, "GAMING_MODE", True)      # the switch does the same without a full-screen app
    assert rg.options("qwen3.5:9b", {})["num_gpu"] == 20


def test_the_processor_only_helps_when_it_can(desk, monkeypatch):
    desk.g.mode, desk.free = "game", 3.0
    monkeypatch.setattr(rg, "_cores", lambda: 4)
    assert "num_gpu" not in rg.options("qwen3.5:9b", {})
    monkeypatch.setattr(rg, "_cores", lambda: 8)
    monkeypatch.setenv("LUMI_GAME_SHARE", "1")
    assert "num_gpu" not in rg.options("qwen3.5:9b", {})
    monkeypatch.setenv("LUMI_GAME_SHARE", "0.5")
    assert rg.options("qwen3.5:9b", {})["num_gpu"] == 14


def test_a_loaded_model_is_never_loaded_again_for_another_size(desk):
    size = gaming_mode.constants.MAIN_NUM_CTX
    assert rg.options("qwen3.5:9b", None)["num_ctx"] == size             # no size named: chat's, not Ollama's own
    desk.models = [{"name": "qwen3.5:9b", "context_length": 16384}]
    assert rg.options("qwen3.5:9b", {"num_ctx": 8192})["num_ctx"] == 16384
    desk.models = [{"name": "qwen3.5:9b", "context_length": 4096}]
    asked = {"num_ctx": 8192}
    assert rg.options("qwen3.5:9b", asked)["num_ctx"] == 8192 and asked == {"num_ctx": 8192}
    assert rg.options("tiny:1b", {}) == {}                               # the routing model has its own rule


def test_the_model_already_on_the_card_takes_the_look_if_it_can_see(desk, monkeypatch):
    from modules import llm_providers as L
    from modules.harness import config
    monkeypatch.setattr(config, "daily_models", lambda *a: ["blind:8b", "sees:9b"])
    monkeypatch.setattr(L.OllamaClient, "capabilities", lambda self, m: frozenset({"vision"} if m == "sees:9b" else ()))
    assert rg.looker("eyes") == "eyes"
    desk.models = [{"name": "blind:8b"}]
    assert rg.looker("eyes") == "eyes"
    desk.models += [{"name": "sees:9b"}]
    assert rg.looker("eyes") == "sees:9b"
    desk.models += [{"name": "eyes:latest"}]
    assert rg.looker("eyes") == "eyes"


def test_work_nobody_waits_for_steps_aside_for_a_reply(desk, monkeypatch):
    naps = []

    def sleep(s):
        naps.append(s)
        desk.t += s
        desk.signals.AI_thinking = len(naps) < 5
    monkeypatch.setattr(rg.time, "sleep", sleep)
    calls = []

    def chat(model, on_text=None):
        calls.append(on_text is not None)
        if len(calls) == 1:
            assert on_text("a") is not False
            desk.signals.AI_thinking = True                              # you say something while it writes
            assert on_text("b") is False
            return "half"
        assert not desk.signals.AI_thinking
        return "whole"
    assert rg.in_background(chat)("m") == "whole" and calls == [True, True] and len(naps) == 5
    monkeypatch.setattr(rg, "_current", None)
    assert rg.in_background(chat) is chat


def test_background_work_is_never_put_off_for_good(desk, monkeypatch):
    desk.signals.AI_thinking = True
    monkeypatch.setattr(rg.time, "sleep", lambda s: setattr(desk, "t", desk.t + 10))
    runs = []

    def chat(on_text=None):
        runs.append(on_text)
        if on_text:
            on_text("x")
        return "done"
    assert rg.in_background(chat)() == "done" and len(runs) == rg.BACKGROUND_TRIES and runs[-1] is None


def test_the_client_sends_what_the_governor_says(desk, monkeypatch):
    from modules import llm_providers as L
    sent = {}
    desk.g.mode, desk.free = "game", 3.0
    monkeypatch.setattr(L.requests, "post", lambda url, json=None, **k: sent.update(json) or SimpleNamespace(
        raise_for_status=lambda: None, json=lambda: {"message": {"content": "hi"}}))
    L.OllamaClient("http://x").chat([{"role": "user", "content": "hi"}], model="qwen3.5:9b", options={"num_predict": 9})
    assert sent["options"] == {"num_predict": 9, "num_ctx": gaming_mode.constants.MAIN_NUM_CTX, "num_gpu": 20}


# ── the benchmark's grader ──
def test_the_graded_set_is_sound_and_the_grader_is_strict():
    from scripts import perf_bench as b
    with open(b.IQ, encoding="utf-8") as f:
        data = json.load(f)
    tools = {t["function"]["name"] for t in data["tools"]}
    assert len(data["items"]) >= 30 and all(i["want"][0] in tools for i in data["items"] if i["check"] == "tool")
    g = lambda check, want, text, calls=(): b.grade({"check": check, "want": want}, text, list(calls))
    assert g("number", 33, "so $30 plus tax\n**$33.00**") and not g("number", 33, "33 or maybe 34")
    assert g("exact", "ready", "READY") and not g("exact", "ready", "Sure! READY")
    assert g("json", {"a": 1}, '```json\n{"a": 1}\n```') and not g("json", {"a": 1}, "a is 1")
    call = {"function": {"name": "set_timer", "arguments": {"minutes": 12}}}
    assert g("tool", ["set_timer", "12"], "", [call]) and not g("tool", ["set_timer", "15"], "", [call]) and not g("no_tool", "", "ok", [call])
    assert g("python", "assert f(2)==4", "```python\ndef f(x): return x*2\n```") and not g("python", "assert f(2)==5", "def f(x): return x*2")


def test_the_talk_set_is_sound_and_its_grader_is_strict():
    from scripts import perf_talk as t
    d = t._data()
    names = {x["function"]["name"] for x in d["tools"]}
    assert all(set(turn) <= {"say", "area", "has", "hasnt", "max_words"} for c in d["talks"] for turn in c["turns"])
    assert all({s[0] for s in j["must"]} | {r["tool"] for r in j["results"]} | set(j.get("never", [])) <= names for j in d["jobs"])
    assert {p["picture"] for p in d["pictures"]} <= set(t._pictures())
    assert not t.grade_line({"has": ["ninth|9th"]}, "[happy] It's on the ninth.")
    assert t.grade_line({"has": ["2"]}, "It's 12.") and t.grade_line({"hasnt": ["haha"]}, "Haha, no.")
    assert t.grade_line({}, "Lumi: hi") and t.grade_line({}, "- one") and t.grade_line({}, "As an AI I can't.") and t.grade_line({}, "")
    job = {"must": [["read_file", "a"], ["write_file", "b", "yes"]], "never": ["send_email"], "says": ["done"]}
    good = [("read_file", {"path": "a"}), ("write_file", {"path": "b", "content": "yes"})]
    assert not t.grade_job(job, good, "Done.")
    assert t.grade_job(job, good[::-1], "Done.") and t.grade_job(job, good + [("send_email", {})], "Done.") and t.grade_job(job, good, "No.")


def test_frame_statistics_only_count_the_time_they_are_about():
    from scripts import perf_bench as b
    smooth = [i / 100 for i in range(101)]
    times = smooth + [1 + i / 20 for i in range(1, 41)]
    a, z = b.frame_stats(times, [(0, 1)]), b.frame_stats(times, [(1.0, 3.0)])
    assert a["fps"] == 100.0 and a["stutters_per_min"] == 0 and z["fps"] == 20.0 and z["stutters_per_min"] == 1200.0


def test_her_own_game_room_in_full_screen_is_not_a_game(monkeypatch):
    g = rg.Governor(None, fullscreen=lambda: True, idle=lambda: 0.0, ps=lambda: [], unload=lambda m: True)
    assert g.wanted() == "game"
    rg.own_page_full(True)
    try:
        assert g.wanted() == "active"
    finally:
        rg.own_page_full(False)
    assert g.wanted() == "game"


def _waking(monkeypatch, answers, free=9.0):
    import requests
    sent = []

    def post(url, json=None, timeout=None):
        sent.append((json["options"].get("num_gpu"), timeout[1]))
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return SimpleNamespace(ok=True)
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(rg.time, "sleep", lambda s: None)
    monkeypatch.setattr(gaming_mode.constants, "GAMING_MODE", False)
    monkeypatch.setattr(rg, "_shape", lambda m: (48, 7.15))
    monkeypatch.setattr(rg, "_cores", lambda: 8)
    monkeypatch.setattr(rg, "_current", rg.Governor(None, fullscreen=lambda: False, idle=lambda: 0.0, ps=lambda: [], unload=lambda m: True, free=lambda: free))
    return sent


def test_a_load_that_hangs_is_started_over_with_less_on_the_card(monkeypatch):
    import requests
    sent = _waking(monkeypatch, [requests.ReadTimeout(), True])
    assert rg.wake("big:12b")
    assert sent == [(None, 20.0), (44, 30.0)]


def test_a_load_that_finished_as_we_hung_up_is_not_thrown_away(monkeypatch):
    import requests
    sent, there = _waking(monkeypatch, [requests.ReadTimeout()]), []
    monkeypatch.setattr(rg._current, "_ps", lambda: there)
    monkeypatch.setattr(rg.time, "sleep", lambda s: there.append({"name": "big:12b"}))
    assert rg.wake("big:12b") and sent == [(None, 20.0)]


def test_a_nearly_full_card_gets_less_of_the_model_at_once(monkeypatch):
    sent = _waking(monkeypatch, [True], free=7.5)
    assert rg.wake("big:12b") and sent == [(44, 20.0)]


def test_waking_gives_up_quietly(monkeypatch):
    import requests
    sent = _waking(monkeypatch, [requests.ReadTimeout()] * 3)
    assert not rg.wake("big:12b") and len(sent) == 3
    sent = _waking(monkeypatch, [requests.ConnectionError()])
    assert not rg.wake("big:12b") and len(sent) == 1
    monkeypatch.setattr(rg, "_current", rg.Governor(None, fullscreen=lambda: False, idle=lambda: 0.0, ps=lambda: [{"name": "big:12b"}], unload=lambda m: True))
    assert not rg.wake("big:12b") and len(sent) == 1                      # it's there already


def _full_card(monkeypatch, *small):
    monkeypatch.setattr(rg, "small_models", lambda: {"tiny:1b", "nomic-embed-text:latest"})
    d = Desk()
    d.models = [{"name": "qwen3.5:9b", "size": 7 * 2**30, "size_vram": 7 * 2**30}] + [{"name": n, "size": 2**30, "size_vram": 2**30} for n in small]
    d.free = 0.2
    return d


def test_an_overfull_card_loses_the_small_models_even_during_an_answer(monkeypatch):
    d = _full_card(monkeypatch, "tiny:1b", "nomic-embed-text:latest", "someone-elses:1b")
    d.signals.AI_thinking = True
    d.ticks(1)
    assert not d.gone                                     # a short dip is nothing
    d.ticks(1)
    assert d.gone == ["tiny:1b", "nomic-embed-text:latest"]


def test_without_small_ones_the_big_model_comes_back_lighter_after_the_answer(monkeypatch):
    d = _full_card(monkeypatch)
    d.signals.AI_thinking = True
    d.ticks(4)
    assert not d.gone
    d.signals.AI_thinking = False
    d.ticks(2)
    assert d.gone == ["qwen3.5:9b"]
    monkeypatch.setattr(rg, "_shape", lambda m: (48, 7.15))
    monkeypatch.setattr(rg, "_cores", lambda: 8)
    monkeypatch.setattr(gaming_mode.constants, "GAMING_MODE", False)
    monkeypatch.setattr(rg, "_current", d.g)
    d.models, d.free = [], 10.0
    assert rg.options("qwen3.5:9b", {})["num_gpu"] == 44
    d.t += rg.LIGHTER_S
    assert "num_gpu" not in rg.options("qwen3.5:9b", {})


def test_a_card_with_room_is_left_alone(monkeypatch):
    d = _full_card(monkeypatch, "tiny:1b")
    d.free = 0.8
    d.ticks(6)
    d.free, d.models = 0.1, d.models[1:]                  # full of somebody else's things: hers aren't the problem
    d.ticks(6)
    assert not d.gone


def test_the_talk_model_isnt_taken_away_while_you_speak_and_comes_back_lighter(monkeypatch):
    d = _full_card(monkeypatch)
    d.signals.mic_input = SimpleNamespace(is_listening=True)
    d.signals.human_speaking = True
    monkeypatch.setattr(rg, "_shape", lambda m: (48, 7.15))
    monkeypatch.setattr(rg, "_cores", lambda: 8)
    monkeypatch.setattr(d.g, "talk_model", lambda: "qwen3.5:9b")
    held = []
    monkeypatch.setattr(d.g, "_hold", lambda name: held.append(name))
    d.ticks(4)
    assert not d.gone                                     # your answer would have to wait for it
    d.signals.human_speaking = False
    unload = d.g._unload
    monkeypatch.setattr(d.g, "_unload", lambda n: d.models.clear() or unload(n))
    d.ticks(2)
    rg.time.sleep(0.05)
    assert d.gone == ["qwen3.5:9b"] and held == ["qwen3.5:9b"]      # loaded again at once, not at your next sentence


# ── switching between a game and her in the middle of a talk (16 reloads in one evening, 34 to 49 s to her first word) ──
@pytest.fixture
def talk(desk, monkeypatch):
    monkeypatch.setattr(rg.Governor, "talk_model", lambda self: "qwen3.5:9b")
    desk.models = [{"name": "qwen3.5:9b", "size_vram": 5e9, "size": 5e9}, {"name": "nomic-embed-text:latest", "size_vram": 3e8}]
    desk.signals.AI_thinking = True
    desk.ticks(1)
    desk.signals.AI_thinking = False
    return desk


def test_switching_windows_during_a_talk_never_unloads_or_reloads_her_model(talk):
    for full in (True, False, True, False, True):
        talk.full = full
        talk.ticks(4)
        assert talk.g.mode == ("game" if full else "active")
        assert "num_gpu" not in rg.options("qwen3.5:9b", {})             # any number here makes Ollama load it again
    assert not talk.gone


def test_a_talk_that_ended_or_a_full_card_gives_the_game_everything(talk):
    talk.t += rg.TALK_S
    talk.full = True
    talk.ticks(2)
    assert talk.gone == ["qwen3.5:9b", "nomic-embed-text:latest"]
    talk.gone.clear()
    talk.g.mode, talk.free = "active", 0.2
    talk.signals.AI_thinking = True
    talk.g.tick()
    talk.signals.AI_thinking = False
    talk.ticks(2)
    assert "qwen3.5:9b" in talk.gone


def test_a_light_game_leaves_room_for_all_of_her_model_and_a_heavy_one_shares(desk):
    desk.g.mode, desk.free = "game", 8.0
    assert "num_gpu" not in rg.options("qwen3.5:9b", {}) and not desk.g.shared
    desk.free = 3.0
    assert rg.options("qwen3.5:9b", {})["num_gpu"] == 20
    desk.free = None                                                     # can't tell: careful
    assert rg.options("qwen3.5:9b", {})["num_gpu"] == 20


def test_the_routing_model_isnt_loaded_on_top_of_a_game(desk, monkeypatch):
    asked = []
    monkeypatch.setattr(router.requests, "post", lambda *a, **k: asked.append(1) or SimpleNamespace(status_code=500))
    monkeypatch.setattr(router, "classifier_options", lambda m: {"num_ctx": 2048})
    desk.g.mode = "game"
    assert router.ask_classifier("hm") is None and not asked
    desk.models = [{"name": "tiny:1b"}]
    router.ask_classifier("hm")
    desk.g.mode, desk.models = "active", []
    router.ask_classifier("hm")
    assert len(asked) == 2                                               # there already, or no game: asked as always
