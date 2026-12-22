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
    monkeypatch.setattr(rg, "_current", SimpleNamespace(mode="game"))
    assert gaming_mode.keep_alive("10m") == rg.GAME_KEEP_ALIVE and gaming_mode.keep_alive(-1) == rg.GAME_KEEP_ALIVE and gaming_mode.keep_alive(0) == 0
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
