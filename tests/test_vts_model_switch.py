"""Lumi re-learns the VTS model when it changes (Lumi -> Lux, or one loaded late)."""
import asyncio
import types

from modules import vtubeStudio as V


def _vts(keys):
    """A VtubeStudio with fakes for the VTS calls, answering CurrentModelRequest from keys."""
    v = V.VtubeStudio.__new__(V.VtubeStudio)
    v.signals = types.SimpleNamespace()
    v._model_key = None
    v._last_model_check = 0.0
    v._expr_owners = {}
    v.learned = 0
    seq = iter(keys)

    async def current():
        return next(seq)

    async def learn():
        v.learned += 1
        v._model_key = await current()

    async def reapply():
        pass
    v._current_model_key, v._learn_model, v._reapply_expressions = current, learn, reapply
    return v


def test_switching_to_lux_relearns(monkeypatch):
    monkeypatch.setattr(V, "hub_emit", lambda *a, **k: None)
    v = _vts([(True, "lux"), (True, "lux")])
    v._model_key = (True, "lumi")
    assert asyncio.run(v._check_model(now=100.0)) is True
    assert v.learned == 1 and v._model_key == (True, "lux")


def test_model_loaded_after_connect_is_learned(monkeypatch):
    monkeypatch.setattr(V, "hub_emit", lambda *a, **k: None)
    v = _vts([(True, "lux"), (True, "lux")])
    v._model_key = (False, "")               # no model when Lumi connected: 0 hotkeys
    assert asyncio.run(v._check_model(now=100.0)) is True
    assert v.learned == 1


def test_same_model_and_rate_limit(monkeypatch):
    monkeypatch.setattr(V, "hub_emit", lambda *a, **k: None)
    v = _vts([(True, "lumi")])
    v._model_key = (True, "lumi")
    assert asyncio.run(v._check_model(now=100.0)) is False
    assert asyncio.run(v._check_model(now=101.0)) is False     # within MODEL_CHECK_S: not asked
    assert v.learned == 0


def test_unknown_answer_keeps_what_was_learned(monkeypatch):
    monkeypatch.setattr(V, "hub_emit", lambda *a, **k: None)
    v = _vts([None])
    v._model_key = (True, "lumi")
    assert asyncio.run(v._check_model(now=100.0)) is False
    assert v._model_key == (True, "lumi") and v.learned == 0
