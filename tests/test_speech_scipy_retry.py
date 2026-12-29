"""Windows refusing scipy's temporary file for a moment doesn't cost her the microphone (modules/speech_workers.py)."""

import types

import pytest

from modules import speech_workers as w


def _refusing(monkeypatch, times):
    calls = []

    def load(name):
        calls.append(name)
        if len(calls) <= times:
            raise OSError("Failed to open file b'scipy-x'")
        return "scipy"
    monkeypatch.setattr(w, "importlib", types.SimpleNamespace(import_module=load))
    return calls


def test_it_tries_again(monkeypatch):
    calls = _refusing(monkeypatch, 2)
    assert w._load_scipy(wait_s=0) == "scipy" and calls == ["scipy.signal"] * 3


def test_a_real_problem_is_still_reported(monkeypatch):
    calls = _refusing(monkeypatch, 99)
    with pytest.raises(OSError):
        w._load_scipy(wait_s=0)
    assert len(calls) == 4
