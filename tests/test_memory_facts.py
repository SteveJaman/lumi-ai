"""Facts about you that repeat or replace each other (modules/memory_facts.py), and the end of a session that used to be forgotten."""

import datetime
import json
import types

import pytest

from modules import memory as M, memory_facts as F


@pytest.fixture(autouse=True)
def sam(monkeypatch):
    import constants
    monkeypatch.setattr(constants.HOST, "name", "Sam", raising=False)


@pytest.mark.parametrize("new, old", [
    ("Moved to Portland last week", "Lives in Denver"), ("Sam lives in Oslo", "Sam moved to Bergen"),
    ("Favorite color is green", "Favorite color is orange"), ("Works at a bakery", "Works at Target"),
    ("Quit coffee", "Drinks coffee every morning"), ("Quit smoking", "Smokes on weekends"),
    ("No longer works at Target", "Works at Target as a cashier"), ("Birthday is on May 4", "Birthday is October 9"),
    ("Doesn't play Valorant anymore", "Plays Valorant with a friend"), ("No longer likes sushi", "Likes sushi")])
def test_a_newer_fact_replaces_the_old_one(new, old):
    assert F.replaces(new, old) and not F.same(new, old)


@pytest.mark.parametrize("new, old", [
    ("Wants to move to Japan", "Lives in Denver"), ("Sister lives in Oslo", "Lives in Denver"), ("Mina lives in Oslo", "Lives in Denver"), ("Stopped by the bakery", "Works at a bakery"),
    ("Quit coffee", "Likes coffee ice cream"), ("Quit coffee", "Bought a coffee grinder"), ("Favorite food is ramen", "Favorite color is green"),
    ("Moved to the next level", "Lives in Denver"), ("Lives in Portland, Oregon", "Lives in Portland"), ("Has a cat", "Has a dog"),
    ("Used to live in Rome", "Lives in Denver"), ("Quit the chess club", "Plays chess with Dana"), ("Plays guitar", "Plays piano")])
def test_facts_that_can_both_be_true_both_stay(new, old):
    assert not F.replaces(new, old)


def test_the_same_fact_and_nearly_the_same():
    assert F.same("Has a cat named Miso", "Has a cat named Miso.") and F.same("Sam has a cat called Miso", "Has a cat called Miso")
    assert not F.same("Has a cat named Miso", "Has a cat named Biscuit")
    assert not F.same("Has 2 cats", "Has 3 cats") and not F.same("Likes tea", "Does not like tea")


@pytest.fixture
def mem(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_CHROMA_PATH", str(tmp_path / "chroma.db"))
    return M.Memory(types.SimpleNamespace(history=[], terminate=False), enabled=False)


def _told(mem, *facts, persona="lumi"):
    for fact in facts:
        mem._store_extracted_memories(json.dumps({"fact": fact, "importance": 0.8}), persona=persona)


def _rows(mem):
    got = mem.collection.get()
    return dict(zip(got["documents"], got["metadatas"]))


def test_stored_facts_repeat_and_replace(mem):
    _told(mem, "Lives in Denver", "Has a cat named Miso", "Has a cat named Miso", "Moved to Portland")
    rows = _rows(mem)
    assert len(rows) == 3 and rows["Has a cat named Miso"]["told"] == 2
    assert rows["Lives in Denver"]["superseded_by"] and rows["Lives in Denver"]["valid_until"]          # kept, not deleted
    now = mem.recall_block("lumi", "where do I live")
    assert "Portland" in now and "Denver" not in now
    before = mem.recall_block("lumi", "where did I live before that")
    assert "Lives in Denver" in before and "(not true any more)" in before


def test_each_sister_keeps_her_own_and_yours_are_never_marked(mem):
    _told(mem, "Lives in Denver", persona="lux")
    ok = mem.API.create_memory("Lives in Denver")
    assert ok
    _told(mem, "Moved to Portland")
    assert not any(m.get("superseded_by") for m in mem.lux_collection.get()["metadatas"])
    assert not _rows(mem)["Lives in Denver"].get("superseded_by")


def test_writing_a_memory_anew_makes_it_count_again(mem):
    _told(mem, "Lives in Denver", "Moved to Portland")
    i = next(i for i, d in zip(*[mem.collection.get()[k] for k in ("ids", "documents")]) if "Denver" in d)
    assert mem.API.get_by_id(i)["replaced"] is True
    assert mem.API.update_memory(i, document="Lives in Denver")[0]
    assert mem.API.get_by_id(i)["replaced"] is False


def test_what_was_said_before_a_restart_is_still_to_be_read(monkeypatch, tmp_path):
    from modules import chats
    monkeypatch.setattr(M, "_CHROMA_PATH", str(tmp_path / "chroma.db"))
    history = [{"role": "user", "content": f"msg {i}", "archive_id": i + 1} for i in range(8)]
    marks = {}
    fake = types.SimpleNamespace(meta=lambda k, d=None: marks.get(k, d), set_meta=lambda k, v: marks.__setitem__(k, str(v)))
    monkeypatch.setattr(chats, "store", lambda: fake)
    monkeypatch.setattr(chats, "active", lambda: "general")
    monkeypatch.setattr(chats, "_cursors", {})
    chats.mark_reflected("general", history[:3])
    chats._cursors.clear()                                    # Lumi was closed
    mem = M.Memory(types.SimpleNamespace(history=list(history), terminate=False), enabled=False)
    assert mem.processed_count == 3
    marks.clear(), chats._cursors.clear()                     # never kept a mark yet: as before, nothing old is read again
    assert M.Memory(types.SimpleNamespace(history=list(history), terminate=False), enabled=False).processed_count == 8


def test_a_short_talk_is_read_once_it_has_been_quiet():
    say = {"role": "user", "content": "I adopted a kitten called Pip yesterday"}
    assert not M._worth_reading([say] * 2 + [{"role": "assistant", "content": "Aw."}], quiet_s=30)
    assert M._worth_reading([say, {"role": "assistant", "content": "Aw."}], quiet_s=M.QUIET_S + 1)
    assert not M._worth_reading([{"role": "user", "content": "lol"}, {"role": "assistant", "content": "Yeah."}], quiet_s=9999)
    assert M._worth_reading([say] * M.MIN_NEW_MESSAGES, quiet_s=0)
    assert datetime
