"""Lumi and Lux remember on their own; both read the shared core facts (modules/memory.py)."""
import types

import pytest

from modules import memory as M


@pytest.fixture
def mem(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_CHROMA_PATH", str(tmp_path / "chroma.db"))
    monkeypatch.setattr(M, "_MEMORY_INIT_PATH", str(tmp_path / "none.json"))
    return M.Memory(types.SimpleNamespace(history=[], terminate=False), enabled=False)


def test_a_secret_told_to_lumi_stays_hers(mem):
    mem.save_memory("The user's secret: they are afraid of geese.", persona="lumi")
    mem.save_memory("The user lost a bet to Lux about pancakes.", persona="lux")
    lumi = [h["text"] for h in mem.recall_memory("secret geese afraid", persona="lumi")]
    lux = [h["text"] for h in mem.recall_memory("secret geese afraid", persona="lux")]
    assert any("geese" in t for t in lumi)
    assert not any("geese" in t for t in lux)
    assert any("pancakes" in t for t in lux)
    assert not any("pancakes" in t for t in [h["text"] for h in mem.recall_memory("pancakes bet", persona="lumi")])


def test_both_read_the_shared_core_facts(mem):
    for persona in ("lumi", "lux"):
        hits = mem.recall_memory("what is the user's name", persona=persona)
        assert any(h["source"] == "shared" and "name is" in h["text"] for h in hits)
    with pytest.raises(ValueError):
        mem.save_memory("x", persona="shared")


def test_reflection_splits_the_conversation_by_who_was_in_it(monkeypatch):
    monkeypatch.setenv("LUMI_SHADOW", "1")
    msgs = [{"role": "user", "content": "lux, I have a secret just for you"},
            {"role": "assistant", "content": "Ooh tell me.", "speaker": "shadow"},
            {"role": "user", "content": "Lumi, what's the weather?", "to": "lumi"},
            {"role": "assistant", "content": "Sunny."}]
    parts = M.split_by_persona(msgs)
    assert [m["content"] for m in parts["lux"]] == ["lux, I have a secret just for you", "Ooh tell me."]
    assert "Ooh tell me." not in [m["content"] for m in parts["lumi"]]
    assert M.split_by_persona(msgs[2:])["lux"] == []          # Lux said nothing: nothing for her


def test_extracted_memories_go_to_her_own_collection(mem):
    mem._store_extracted_memories('{"fact": "The user collects red sneakers.", "importance": 0.6}', persona="lux")
    assert mem.lux_collection.count() == 1 and mem.collection.count() == 0
