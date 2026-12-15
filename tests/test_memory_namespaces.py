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


# ── Milestone 1: Lux's own hybrid index, ownership enforced ──
def test_lux_has_her_own_index(mem):
    assert mem.lux_index is not mem.index
    assert mem.index_for("lux") is mem.lux_index and mem.index_for("lumi") is mem.index
    assert mem.lux_index.name == "lux_memory" and mem.index.name == "memory"
    with pytest.raises(ValueError):
        mem.index_for("shared")


def test_lux_recall_goes_through_her_index(mem, monkeypatch):
    mem.save_memory("The user's cat is named Zephyrine.", persona="lux")
    seen = []
    real = mem.lux_index.search
    monkeypatch.setattr(mem.lux_index, "search", lambda *a, **k: seen.append(a[0]) or real(*a, **k))
    monkeypatch.setattr(mem.index, "search", lambda *a, **k: pytest.fail("searched Lumi's index"))
    hits = mem.recall_memory("Zephyrine", persona="lux")
    assert seen == ["Zephyrine"]
    assert any("Zephyrine" in h["text"] and h["source"] == "lux" for h in hits)


def test_lux_finds_an_exact_word_by_keyword(mem):
    mem.save_memory("The user's cat is named Zephyrine.", persona="lux")
    mem.save_memory("The user likes rainy mornings.", persona="lux")
    found = mem.lux_index.search("Zephyrine", k=3, user_id=M._current_user_id())
    assert found and "Zephyrine" in found[0]["text"] and found[0]["why"] in ("keyword", "both")


def test_a_misfiled_memory_is_dropped_from_the_wrong_sister(mem):
    mem.lux_collection.upsert(ids=["misfiled"], documents=["The user's secret: they are afraid of geese."],
                              metadatas=[{"persona": "lumi", "user_id": M._current_user_id(),
                                          "type": "short-term", "importance": 0.5}])
    lux = [h["text"] for h in mem.recall_memory("secret geese afraid", persona="lux")]
    assert not any("geese" in t for t in lux)


def test_index_falls_back_to_plain_chroma(mem, monkeypatch):
    mem.save_memory("The user plays the cello on Sundays.", persona="lux")
    def broken(*a, **k):
        raise RuntimeError("index down")
    monkeypatch.setattr(mem.lux_index, "search", broken)
    assert any("cello" in h["text"] for h in mem.recall_memory("cello", persona="lux"))
