"""Hybrid retrieval (modules/rag): keyword index, rank fusion, the index beside a Chroma
collection, and the memory / library paths that use it. No Ollama: a fake embedder."""

import hashlib
import math
import types

import chromadb
import pytest
from chromadb.config import Settings

from modules import memory as M
from modules.rag import HybridIndex, KeywordIndex, fts_query, rank_relevance, rrf, terms


# ── a fake nomic: bag of words hashed into 64 dims ──────────────────────────

def fake_embed(texts, *, kind="document", timeout=0):
    out = []
    for t in texts:
        v = [0.0] * 64
        for w in terms(t):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append([x / n for x in v])
    return out


@pytest.fixture
def client(tmp_path):
    return chromadb.PersistentClient(path=str(tmp_path / "chroma"), settings=Settings(anonymized_telemetry=False))


def _seed(col, rows):
    col.upsert(ids=[r[0] for r in rows], documents=[r[1] for r in rows],
               metadatas=[{"user_id": r[2] if len(r) > 2 else "u1"} for r in rows])


ROWS = [
    ("a", "Anthony's GPU is an RTX 2080 Ti with 11 GB of VRAM."),
    ("b", "Error 0x80070005 means access denied on Windows Update."),
    ("c", "Lumi's favourite food is strawberry cake."),
    ("d", "The Minecraft server runs on port 25565."),
    ("e", "Anthony studies at Kennesaw State University."),
]


# ── keyword index ───────────────────────────────────────────────────────────

def test_terms_drop_stopwords_and_keep_codes():
    assert terms("What is the error 0x80070005?") == ["error", "0x80070005"]
    assert fts_query("") == ""
    assert '"rtx"' in fts_query('the "RTX" card')       # quotes can't break the MATCH


def test_keyword_index_finds_exact_words_per_user(tmp_path):
    kw = KeywordIndex(str(tmp_path / "k.sqlite3"), "t")
    kw.upsert([("1", "u1", "h", "error 0x80070005 access denied"), ("2", "u2", "h", "error 0x80070005 too"),
               ("3", "u1", "h", "strawberry cake")])
    assert [i for i, _ in kw.search("0x80070005", user_id="u1")] == ["1"]
    assert kw.search("nothing-like-it", user_id="u1") == []
    kw.delete(["1"])
    assert kw.search("0x80070005", user_id="u1") == []
    assert kw.count() == 2


def test_rrf_rewards_agreement():
    fused = [i for i, _ in rrf([["x", "y", "z"], ["y", "q"]])]
    assert fused[0] == "y"                      # in both lists beats first in one
    assert set(fused) == {"x", "y", "z", "q"}
    assert rank_relevance(0) == 1.0 and rank_relevance(4) == 0.5


def test_vector_first_lets_keywords_in_only_after_close_matches():
    from modules.rag.fusion import vector_first
    vec = [("v1", 0.2), ("v2", 0.45), ("far", 0.8)]
    assert vector_first(vec, ["k1", "v2"]) == ["v1", "v2", "k1", "far"]
    # nothing close (e.g. an error code the embedder can't place): the keyword hit leads
    assert vector_first([("far", 0.7)], ["code"]) == ["code", "far"]
    # Chroma's old space is 2 x cosine
    assert vector_first([("a", 0.9), ("b", 1.2)], ["k"], "legacy") == ["a", "k", "b"]


# ── the index beside a collection ───────────────────────────────────────────

def test_hybrid_index_mirrors_source_and_finds_both_ways(client, tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_RAG_VECTORS", "1")
    src = client.get_or_create_collection("src", embedding_function=None, metadata={"hnsw:space": "cosine"})
    src.upsert(ids=[r[0] for r in ROWS], documents=[r[1] for r in ROWS], embeddings=fake_embed([r[1] for r in ROWS]),
               metadatas=[{"user_id": "u1"}] * len(ROWS))
    idx = HybridIndex(client, lambda: src, "mem", fts_path=str(tmp_path / "rag.sqlite3"), embed_fn=fake_embed)
    idx.sync(embed=False)
    assert idx.embed_pending() == len(ROWS)
    assert idx.using_v2() and idx.coverage() == 1.0

    hits = idx.search("what does 0x80070005 mean", k=3, user_id="u1")
    assert hits[0]["id"] == "b" and hits[0]["why"] == "both" and hits[0]["space"] == "cosine"
    assert hits[0]["text"].startswith("Error 0x80070005")
    assert idx.search("what does 0x80070005 mean", k=3, user_id="someone-else") == []

    # an edit is re-indexed (keyword now, vector on the next embed pass); a delete drops it
    src.update(ids=["c"], documents=["Lumi's favourite food is mango pudding."], embeddings=fake_embed(["mango pudding"]))
    idx.mark_dirty()
    hits = idx.search("mango", k=3, user_id="u1")
    assert "c" in [h["id"] for h in hits]
    assert next(h for h in hits if h["id"] == "c")["why"] == "keyword"   # old vector of "c" is stale
    if idx._embed_thread:                       # the search started a background embed
        idx._embed_thread.join(10)
    idx.embed_pending()
    assert idx.embed_pending() == 0             # nothing stale is left
    assert [h["why"] for h in idx.search("mango", k=3, user_id="u1") if h["id"] == "c"] == ["both"]
    src.delete(ids=["d"])
    assert "d" not in [h["id"] for h in idx.search("Minecraft server port 25565", k=5, user_id="u1")]
    assert "d" not in (idx.vec.get(include=[]).get("ids") or [])


def test_falls_back_to_source_vectors_when_embedding_is_off(client, tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_RAG_VECTORS", "0")
    src = client.get_or_create_collection("src2", embedding_function=None)
    src.upsert(ids=[r[0] for r in ROWS], documents=[r[1] for r in ROWS], embeddings=fake_embed([r[1] for r in ROWS]),
               metadatas=[{"user_id": "u1"}] * len(ROWS))

    def boom(*a, **k):
        raise AssertionError("must not embed")
    idx = HybridIndex(client, lambda: src, "mem2", fts_path=str(tmp_path / "rag.sqlite3"), embed_fn=boom)
    # the source collection has no embedding function here, so its own query can't run:
    # keyword search still answers
    hits = idx.search("Kennesaw State", k=2, user_id="u1")
    assert hits and hits[0]["id"] == "e" and hits[0]["why"] == "keyword" and hits[0]["distance"] is None


def test_an_embedding_failure_backs_off_to_the_old_vectors(client, tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_RAG_VECTORS", "1")
    src = client.get_or_create_collection("src3", embedding_function=None)
    src.upsert(ids=["a"], documents=["hello world"], embeddings=fake_embed(["hello world"]), metadatas=[{"user_id": "u1"}])

    def down(*a, **k):
        raise ConnectionError("ollama is off")
    idx = HybridIndex(client, lambda: src, "mem3", fts_path=str(tmp_path / "rag.sqlite3"), embed_fn=down)
    assert idx.embed_pending() == 0
    assert "ollama is off" in idx.stats["last_error"]
    assert not idx.using_v2()
    assert [h["id"] for h in idx.search("hello", k=1, user_id="u1")] == ["a"]


# ── memory and library through the Memory module ───────────────────────────

@pytest.fixture
def mem(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "_CHROMA_PATH", str(tmp_path / "chroma.db"))
    monkeypatch.setattr(M, "_MEMORY_INIT_PATH", str(tmp_path / "none.json"))
    monkeypatch.setattr(M, "_current_user_id", lambda: "u1")
    m = M.Memory(types.SimpleNamespace(history=[], terminate=False), enabled=False)
    return m


def test_recall_ranks_by_relevance_and_finds_exact_terms(mem):
    for text in ["Anthony likes hiking on weekends.", "The router password hint is the cat's name.",
                 "Anthony's laptop shows error 0xC000021A on boot.", "Lumi learned a new song today."]:
        mem.API.create_memory(text)
    hits = mem.API.query_temporal("error 0xC000021A", limit=3)
    assert hits and "0xC000021A" in hits[0]["fact"]
    # only "since": everything since then, oldest first
    assert len(mem.API.query_temporal("", since="today", limit=10)) == 4


def test_memory_update_is_searchable_at_once(mem):
    mid = mem.API.create_memory("Anthony's favourite colour is blue.")
    assert mem.API.query_temporal("colour", limit=1)[0]["fact"].endswith("blue.")
    ok, _ = mem.API.update_memory(mid, document="Anthony's favourite colour is teal.")
    assert ok
    assert mem.API.query_temporal("teal", limit=1)[0]["fact"].endswith("teal.")


def test_prompt_injection_uses_the_hybrid_index(mem):
    mem.API.create_memory("Anthony's cat is called Mochi.")
    mem.API.create_memory("Anthony's GPU is an RTX 2080 Ti.")
    mem.signals.history = [{"role": "user", "content": "what's my cat's name?"}]
    text = mem.get_prompt_injection().text
    assert "Mochi" in text and text.startswith(f"{M.AI_NAME} remembers")


def test_library_search_finds_file_names_and_passages(mem):
    mem.API.index_library_file("networking_notes.md", "x", "fp", ["Port 25565 is Minecraft's default.",
                                                                  "DNS resolves names to addresses."])
    mem.API.index_library_file("recipes.txt", "y", "fp", ["Strawberry cake needs cream."])
    hits = mem.API.search_library("networking_notes", top_k=2)
    assert hits and hits[0]["source"] == "networking_notes.md"
    hits = mem.API.search_library("strawberry cake", top_k=1)
    assert hits[0]["source"] == "recipes.txt" and hits[0]["chunk"] == "Strawberry cake needs cream."
    # re-indexing a file replaces its chunks in the index too
    mem.API.index_library_file("recipes.txt", "y", "fp2", ["Mango pudding needs coconut milk."])
    assert all("Strawberry" not in h["chunk"] for h in mem.API.search_library("strawberry", top_k=3))
    ok, _ = mem.API.delete_library_file("networking_notes.md")
    assert ok and all(h["source"] != "networking_notes.md" for h in mem.API.search_library("DNS", top_k=3))


def test_library_relevance_rule():
    assert M.library_hit_relevant({"why": "both", "distance": None})
    assert not M.library_hit_relevant({"why": "keyword", "distance": None})
    assert M.library_hit_relevant({"why": "vector", "distance": 0.3, "space": "cosine"})
    assert not M.library_hit_relevant({"why": "vector", "distance": 0.6, "space": "cosine"})
    assert M.library_hit_relevant({"why": "vector", "distance": 0.9, "space": "legacy"})


def test_search_library_tool_text_is_shared_and_numbered(mem):
    from modules.agent_tools import handle_search_library, search_library_text
    mem.API.index_library_file("recipes.txt", "y", "fp", ["Strawberry cake needs cream."])
    plain = search_library_text(mem, {"query": "strawberry cake", "top_k": 1})
    assert plain.startswith("[1] recipes.txt\nStrawberry cake")
    wrapped = handle_search_library({"query": "strawberry cake"}, types.SimpleNamespace(memory_module=mem))
    assert wrapped.startswith("[FROM LIBRARY]") and plain in wrapped
    assert search_library_text(mem, {"query": ""}).startswith("Error:")
