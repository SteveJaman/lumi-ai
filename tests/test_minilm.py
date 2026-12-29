"""Chroma's built-in text model, made light: the same vectors, one copy (modules/rag/minilm.py)."""
import os

import numpy as np
import pytest

from modules.rag import minilm

TEXTS = ["how was work", "Sam's dog Biscuit had surgery today", "we talked about the garden and the weather " * 12, "x " * 700, "h\u00e9llo \U0001f600", ""]


@pytest.fixture
def both(monkeypatch):
    mod = pytest.importorskip("chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2")
    M = mod.ONNXMiniLM_L6_V2
    if not os.path.exists(os.path.join(M.DOWNLOAD_PATH, M.EXTRACTED_FOLDER_NAME, "model.onnx")):
        pytest.skip("Chroma's model isn't downloaded here")
    for name in ("model", "tokenizer", "_forward"):           # put back afterwards
        monkeypatch.setattr(M, name, M.__dict__[name])
    had = getattr(M, "_lumi_light", False)
    monkeypatch.setattr(M, "_lumi_light", had, raising=False)
    if had:
        pytest.skip("already light in this process")
    return M


def test_the_vectors_are_the_same(both, monkeypatch):
    monkeypatch.delenv("LUMI_LIGHT_EMBED", raising=False)
    before = np.array(both()(TEXTS))
    assert minilm.install() and minilm.install()              # a second time changes nothing
    after = np.array(both()(TEXTS))
    assert after.shape == before.shape and np.abs(after - before).max() < 1e-5
    assert both().model is both().model and both().tokenizer is both().tokenizer      # one copy for every search


def test_it_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("LUMI_LIGHT_EMBED", "0")
    assert minilm.install() is False
