"""LUMI_STT_MODEL picks the model for your finished sentence; partials stay tiny.en.
No mic and no models: the recorder is a stand-in that records what it was given."""
from types import SimpleNamespace

import pytest

from modules import mic_input


@pytest.mark.parametrize("value, expected", [
    (None, "tiny.en"), ("", "tiny.en"), ("base.en", "base.en"), (" Small ", "small"),
    ("small.en", "small.en"), ("large-v3", "tiny.en"), ("../../somewhere", "tiny.en"),
])
def test_final_model_allowlist(monkeypatch, value, expected):
    monkeypatch.setattr(mic_input, "_have_model", lambda name: False)
    if value is None:
        monkeypatch.delenv("LUMI_STT_MODEL", raising=False)
    else:
        monkeypatch.setenv("LUMI_STT_MODEL", value)
    assert mic_input.final_model() == expected


def test_the_better_model_is_used_when_it_is_here_already(monkeypatch):
    monkeypatch.delenv("LUMI_STT_MODEL", raising=False)
    monkeypatch.setattr(mic_input, "_have_model", lambda name: name == "base.en")
    assert mic_input.final_model() == "base.en"
    monkeypatch.setenv("LUMI_STT_MODEL", "tiny.en")           # your own choice wins
    assert mic_input.final_model() == "tiny.en"


def test_a_refused_name_is_said(monkeypatch, capsys):
    monkeypatch.setenv("LUMI_STT_MODEL", "huge")
    mic_input.final_model()
    assert "LUMI_STT_MODEL='huge'" in capsys.readouterr().out


def test_recorder_gets_the_final_model_and_tiny_partials(monkeypatch):
    seen = {}

    def recorder(**kwargs):
        seen.update(kwargs)
        raise RuntimeError("enough")          # init_event_loop stops here

    monkeypatch.setenv("LUMI_STT_MODEL", "base.en")
    monkeypatch.setattr(mic_input, "AudioToTextRecorder", recorder)
    mic = mic_input.MicInput(SimpleNamespace(terminate=False, history=[]), enabled=False)
    mic.enabled = True
    monkeypatch.setattr(mic, "_wants_partials", lambda: True)
    mic.init_event_loop()
    assert seen["model"] == "base.en"
    assert seen["realtime_model_type"] == "tiny.en"
    assert seen["device"] == "cpu"
