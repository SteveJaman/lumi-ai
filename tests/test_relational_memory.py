"""Relational memory (Milestone 3): what happened between Lumi and Lux, one view each."""
import json
import types

import pytest

from modules import duo
from modules import memory as M


@pytest.fixture
def mem(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_CHROMA_PATH", str(tmp_path / "chroma.db"))
    monkeypatch.setattr(M, "_MEMORY_INIT_PATH", str(tmp_path / "none.json"))
    return M.Memory(types.SimpleNamespace(history=[], terminate=False), enabled=False)


@pytest.fixture
def discarded(monkeypatch):
    log = []
    monkeypatch.setattr(M, "_log_discarded", lambda fact, reason, persona: log.append((fact, reason, persona)))
    return log


def _save(mem, **kw):
    args = dict(pair=("lumi", "lux"), kind="gag", text="The sisters keep arguing about the last pancake.",
                views={"lumi": "Lux stole my pancake again.", "lux": "Lumi is dramatic about one pancake."})
    args.update(kw)
    return mem.save_relation(**args)


def test_registry_builds_collections_and_indexes(mem):
    assert set(mem.indexes) == {"lumi", "lux"}
    assert mem.index_for("lumi") is mem.index and mem.index_for("lux") is mem.lux_index
    assert mem.collection_for("lumi") is mem.collection and mem.collection_for("lux") is mem.lux_collection
    assert mem.relational_collection.name == M.RELATIONAL_COLLECTION == "relational_memories"
    with pytest.raises(ValueError):
        mem.collection_for("shared")


def test_each_sister_recalls_her_own_view_never_the_others(mem):
    _save(mem)
    lumi = mem.recall_relations("lumi", "pancake")
    lux = mem.recall_relations("lux", "pancake")
    assert [h["text"] for h in lumi] == ["Lux stole my pancake again."]
    assert [h["text"] for h in lux] == ["Lumi is dramatic about one pancake."]
    assert lumi[0]["with"] == "lux" and lux[0]["with"] == "lumi"
    assert lumi[0]["kind"] == "gag" and lumi[0]["pair"] == "lumi|lux"
    assert not any("dramatic" in h["text"] for h in lumi)
    assert not any("stole" in h["text"] for h in lux)


def test_shared_text_when_she_has_no_view(mem):
    _save(mem, views={"lumi": "Mine only."})
    assert mem.recall_relations("lumi", "pancake")[0]["text"] == "Mine only."
    assert mem.recall_relations("lux", "pancake")[0]["text"].startswith("The sisters keep arguing")


def test_recall_updates_last_used(mem):
    rid = _save(mem)
    mem.relational_collection.update(ids=[rid], metadatas=[{"last_used": "2000-01-01T00:00:00"}])
    mem.recall_relations("lumi", "pancake")
    assert mem.relational_collection.get(ids=[rid])["metadatas"][0]["last_used"] > "2000-01-01T00:00:00"


def test_pair_order_and_case_do_not_matter(mem):
    rid = _save(mem, pair=("LUX", "lumi"))
    assert mem.relational_collection.get(ids=[rid])["metadatas"][0]["pair"] == "lumi|lux"


def test_user_scoping(mem, monkeypatch):
    _save(mem)
    monkeypatch.setattr(M, "_current_user_id", lambda: "someone-else")
    assert mem.recall_relations("lumi", "pancake") == []


def test_empty_query_or_empty_collection(mem):
    assert mem.recall_relations("lumi", "pancake") == []
    _save(mem)
    assert mem.recall_relations("lumi", "   ") == []
    with pytest.raises(ValueError):
        mem.recall_relations("shared", "pancake")


def test_a_relation_is_invisible_to_a_persona_not_in_it(mem):
    # Misfiled: tagged member_lux, but its pair says it is between two Lumis (garbage).
    uid = M._current_user_id()
    mem.relational_collection.upsert(
        ids=["bad"], documents=["Lumi secretly hates Lumi."],
        metadatas=[{"pair": "lumi|lumi", "kind": "grudge", "member_lux": True, "member_lumi": True,
                    "user_id": uid, "strength": 0.9, "last_used": "2026-01-01T00:00:00"}])
    assert mem.recall_relations("lux", "hates") == []
    # And a pair that is simply someone else's:
    mem.relational_collection.upsert(
        ids=["bad2"], documents=["A grudge between two strangers."],
        metadatas=[{"pair": "alice|bob", "kind": "grudge", "member_lux": True, "user_id": uid,
                    "strength": 0.9, "last_used": "2026-01-01T00:00:00"}])
    assert mem.recall_relations("lux", "grudge strangers") == []


def test_query_result_for_a_non_member_is_dropped(mem, monkeypatch):
    class FakeCol:
        def count(self):
            return 1

        def query(self, **kw):
            return {"ids": [["x"]], "documents": [["not yours"]],
                    "metadatas": [[{"pair": "lumi|lumi", "kind": "gag"}]]}

        def update(self, **kw):
            raise AssertionError("nothing was used")
    monkeypatch.setattr(mem, "relational_collection", FakeCol())
    assert mem.recall_relations("lux", "anything") == []


def test_invalid_kind_pair_and_view_raise(mem):
    with pytest.raises(ValueError):
        _save(mem, kind="friendship")
    with pytest.raises(ValueError):
        _save(mem, pair=("lumi", "lumi"))
    with pytest.raises(ValueError):
        _save(mem, pair=("lumi", "shared"))
    with pytest.raises(ValueError):
        _save(mem, pair=("lumi",))
    with pytest.raises(ValueError):
        _save(mem, views={"bob": "hi"})
    with pytest.raises(ValueError):
        _save(mem, text="   ")
    assert mem.relational_collection.count() == 0


def test_strength_is_clamped(mem):
    rid = _save(mem, strength=7)
    assert mem.relational_collection.get(ids=[rid])["metadatas"][0]["strength"] == 1.0


def test_prune_keeps_the_strongest_and_most_recent(mem):
    now = M.datetime.datetime.now()
    old = (now - M.datetime.timedelta(days=400)).isoformat(timespec="seconds")
    fresh = now.isoformat(timespec="seconds")
    rows = {"strong_new": (0.9, fresh), "weak_new": (0.1, fresh),
            "strong_old": (0.9, old), "mid_new": (0.5, fresh)}
    for rid, (strength, used) in rows.items():
        mem.relational_collection.upsert(
            ids=[rid], documents=[f"doc {rid}"],
            metadatas=[{"pair": "lumi|lux", "kind": "gag", "member_lumi": True, "member_lux": True,
                        "user_id": M._current_user_id(), "strength": strength, "last_used": used}])
    assert mem.prune_relations(keep=2) == 2
    left = set(mem.relational_collection.get()["ids"])
    assert left == {"strong_new", "mid_new"}
    assert mem.prune_relations(keep=5) == 0


def test_save_prunes_past_the_cap(mem, monkeypatch):
    monkeypatch.setattr(M, "RELATION_MAX", 2)
    real = mem.prune_relations          # its `keep` default was bound at import: pass the cap
    monkeypatch.setattr(mem, "prune_relations", lambda keep=2: real(keep=keep))
    for i in range(3):
        _save(mem, text=f"Event number {i} between the sisters.", strength=0.1 * (i + 1))
    assert mem.relational_collection.count() == 2


# ── extraction filter ──
def _line(**kw):
    obj = dict(kind="grudge", text="Lux still holds a grudge about the borrowed hairbrush.",
               lumi_view="Lux keeps bringing up the hairbrush.", lux_view="Lumi never gave back my hairbrush.",
               strength=0.8)
    obj.update(kw)
    return json.dumps(obj)


def test_extraction_keeps_facts_about_the_sisters(mem, discarded):
    assert mem._store_extracted_relations(_line(), ["Lux: whatever"], ["user: hi"]) == 1
    assert discarded == []
    assert mem.recall_relations("lux", "hairbrush")[0]["text"] == "Lumi never gave back my hairbrush."
    assert mem.recall_relations("lumi", "hairbrush")[0]["text"] == "Lux keeps bringing up the hairbrush."


def test_extraction_discards_own_voice(mem, discarded):
    raw = _line(text="I am so annoyed at her about the hairbrush.")
    assert mem._store_extracted_relations(raw, [], []) == 0
    assert discarded and discarded[0][1] == "written in her own voice" and discarded[0][2] == "relational"
    assert mem.relational_collection.count() == 0


def test_extraction_discards_own_voice_in_any_view(mem, discarded):
    # Suspected bug (memory.py:757-758): `next(gen, "")` returns the FIRST view's result even
    # when it is "" (clean), so own voice in the second view (lux_view) slips through.
    raw = _line(lux_view="I never gave it back and I won't.")
    assert mem._store_extracted_relations(raw, [], []) == 0
    assert discarded and mem.relational_collection.count() == 0


def test_extraction_discards_a_near_verbatim_copy(mem, discarded):
    copied = "Lux promised Lumi a rematch tomorrow evening."
    raw = _line(kind="promise", text=copied)
    assert mem._store_extracted_relations(raw, [copied], []) == 0
    assert discarded and discarded[0][1] == "a copy of one of their lines"
    assert mem.relational_collection.count() == 0


def test_extraction_skips_bad_lines_and_kinds(mem, discarded):
    raw = "\n".join(["not json at all", "{broken", _line(kind="friendship"), _line(text=""),
                     _line(strength="lots"), "  " + _line(text="Lux owes Lumi a fresh hairbrush.") + ","])
    assert mem._store_extracted_relations(raw, [], []) == 2          # bad strength falls back to 0.5
    assert mem.relational_collection.count() == 2
    assert discarded == []


# ── prompt blocks ──
def test_recall_block_includes_relations(mem):
    _save(mem)
    block = mem.recall_block("lux", "pancake")
    assert "Between you and your sister:" in block
    assert "(gag with Lumi) Lumi is dramatic about one pancake." in block
    assert "stole my pancake" not in block
    assert block.endswith("End of memory recall.")
    assert "(gag with Lux) Lux stole my pancake again." in mem.recall_block("lumi", "pancake")


def test_recall_block_empty_without_anything(mem):
    assert mem.recall_block("lux", "pancake") == "" or "Between you" not in mem.recall_block("lux", "pancake")


# ── Lumi's injection gating ──
@pytest.fixture
def gated(mem, monkeypatch):
    _save(mem)
    monkeypatch.setattr(M, "speaking_persona", lambda: "lumi")
    monkeypatch.setattr(mem, "_fact_injection", lambda: types.SimpleNamespace(text=""))
    monkeypatch.setattr(duo, "running", lambda: False)
    return mem


def _inject(mem, history):
    mem.signals.history = history
    return mem.get_prompt_injection().text


def test_lumi_gets_no_relations_when_her_sister_is_absent(gated):
    text = _inject(gated, [{"role": "user", "content": "who ate the last pancake?"}])
    assert "Between you and your sister" not in text


def test_lumi_gets_relations_when_lux_is_named(gated):
    text = _inject(gated, [{"role": "user", "content": "Lux, who ate the last pancake?"}])
    assert "Between you and your sister:" in text and "Lux stole my pancake again." in text
    assert "dramatic" not in text


def test_lumi_gets_relations_when_an_alias_is_named(gated):
    text = _inject(gated, [{"role": "user", "content": "did evil lumi eat the pancake?"}])
    assert "Between you and your sister:" in text


def test_lumi_gets_relations_when_lux_spoke(gated):
    text = _inject(gated, [{"role": "user", "content": "who ate the last pancake?"},
                           {"role": "assistant", "content": "Not me.", "speaker": "shadow"}])
    assert "Between you and your sister:" in text


def test_lumi_gets_relations_when_duo_is_running(gated, monkeypatch):
    monkeypatch.setattr(duo, "running", lambda: True)
    text = _inject(gated, [{"role": "user", "content": "who ate the last pancake?"}])
    assert "Between you and your sister:" in text


def test_no_history_means_no_relations(gated, monkeypatch):
    monkeypatch.setattr(duo, "running", lambda: True)
    assert "Between you" not in _inject(gated, [])


def test_recall_reads_directly_when_the_vector_search_fails(mem, monkeypatch):
    mem.save_relation(("lumi", "lux"), "gag", "Lux calls Lumi a toaster.", views={"lux": "Lumi is a toaster."})
    def broken(*a, **k):
        raise RuntimeError("Error creating hnsw segment reader: Nothing found on disk")
    monkeypatch.setattr(mem.relational_collection, "query", broken)
    hits = mem.recall_relations("lux", "toaster")
    assert hits and hits[0]["text"] == "Lumi is a toaster."
    assert mem.recall_relations("lumi", "toaster")[0]["text"] == "Lux calls Lumi a toaster."
