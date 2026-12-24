"""The Researcher (modules/researcher.py): memory only / web only / hybrid, and the web_rag notes.
No network, no Ollama: embeddings are faked, ChromaDB runs in memory."""

import time

import pytest

from modules import live_knowledge as lk, retrieval
from modules import researcher as RS


def _fake_embed(texts, kind="document", timeout=None):
    """Bag-of-words vectors over a tiny vocabulary: close texts get close vectors."""
    vocab = ["gta", "rockstar", "trailer", "seahawks", "patriots", "super", "bowl", "pizza", "weather"]
    out = []
    for t in texts:
        low = t.lower()
        v = [float(low.count(w)) for w in vocab] + [0.01]
        out.append(v)
    return out


@pytest.fixture
def store():
    import chromadb
    client = chromadb.EphemeralClient()
    try:
        client.delete_collection(RS.COLLECTION)
    except Exception:
        pass
    return RS.WebNotes(embed_fn=_fake_embed, client=client)


def _lookup():
    return lk.Lookup(query="GTA 6 news",
                     wiki={"title": "Grand Theft Auto VI", "extract": "GTA 6 is a Rockstar game.", "url": "w"},
                     web=[{"title": "GTA 6 trailer", "href": "https://example.com/gta", "body": "Rockstar's GTA trailer."}])


def test_decide_by_closeness_and_age():
    now = time.time()
    close_new = [{"distance": 0.1, "read_at": now - 60}]
    close_old = [{"distance": 0.1, "read_at": now - 2 * 86400}]
    related = [{"distance": 0.35, "read_at": now}]
    assert RS.decide([], fresh=False, now=now) == RS.WEB_ONLY
    assert RS.decide(close_new, fresh=True, now=now) == RS.MEMORY_ONLY
    assert RS.decide(close_old, fresh=True, now=now) == RS.HYBRID          # "latest": 2 days is too old
    assert RS.decide(close_old, fresh=False, now=now) == RS.MEMORY_ONLY
    assert RS.decide(related, fresh=False, now=now) == RS.HYBRID
    assert RS.decide([{"distance": 0.9, "read_at": now}], fresh=False, now=now) == RS.WEB_ONLY


def test_notes_are_saved_tagged_and_found(store):
    saved = RS.remember(store, _lookup(), read_page=lambda url: "")
    assert saved == 2
    got = store.col.get(include=["metadatas"])
    assert {m["source"] for m in got["metadatas"]} == {"web_rag"}
    assert store.col.metadata["hnsw:space"] == "cosine"
    hits = store.search("what's new with the GTA trailer from Rockstar")
    assert hits and "GTA" in hits[0]["text"] and hits[0]["distance"] < 0.4
    RS.remember(store, _lookup(), read_page=lambda url: "")
    assert store.col.count() == 2                                     # same URL + text: stored once


def test_remember_reads_the_top_pages_into_chunks(store):
    page = " ".join(f"Rockstar showed GTA trailer number {i} today." for i in range(60))
    n = RS.remember(store, _lookup(), read_page=lambda url: page)
    assert n > 2 and store.col.count() == n
    repeated = "Rockstar showed a new GTA trailer today. " * 40          # identical chunks: saved once
    assert RS.remember(store, _lookup(), read_page=lambda url: repeated) > 0


def test_web_only_searches_and_saves(store):
    asked = []
    res = RS.research("what's the latest on GTA 6?", None, store=store,
                      look_up=lambda t: asked.append(t) or _lookup(), background=False)
    assert res.mode == RS.WEB_ONLY and asked
    assert "LIVE LOOKUP" in res.block() and "RESEARCH NOTES" not in res.block()
    assert store.col.count() >= 2


def test_memory_only_skips_the_web(store, monkeypatch):
    RS.remember(store, _lookup(), read_page=lambda url: "")
    monkeypatch.setattr(RS, "STRONG", 0.5)
    asked = []
    res = RS.research("GTA Rockstar trailer", None, store=store,
                      look_up=lambda t: asked.append(t) or _lookup(), background=False)
    assert res.mode == RS.MEMORY_ONLY and asked == []
    block = res.block()
    assert "YOUR RESEARCH NOTES" in block and "read 0 min ago" in block and "LIVE LOOKUP" not in block


def test_hybrid_uses_notes_and_the_web(store, monkeypatch):
    RS.remember(store, _lookup(), read_page=lambda url: "")
    monkeypatch.setattr(RS, "STRONG", 0.0)            # related but never close enough on its own
    monkeypatch.setattr(RS, "RELATED", 0.9)
    res = RS.research("GTA Rockstar trailer", _lookup(), store=store, look_up=lambda t: None, background=False)
    assert res.mode == RS.HYBRID
    assert "YOUR RESEARCH NOTES" in res.block() and "LIVE LOOKUP" in res.block()


def test_no_notes_store_means_web_only(monkeypatch):
    monkeypatch.setattr(RS, "notes", lambda: None)     # store=None alone would open Lumi's real notes
    res = RS.research("what's the latest on GTA 6?", _lookup(), store=None, look_up=lambda t: None)
    assert res is not None and res.mode == RS.WEB_ONLY


def test_page_text_drops_scripts_and_chunks_by_sentence():
    html = "<html><script>var x=1;</script><nav>menu</nav><p>First fact here.</p><p>Second one.</p></html>"
    assert RS.page_text(html) == "First fact here. Second one."
    text = "This is a sentence about something interesting. " * 50
    parts = RS.chunks(text, size=200)
    assert parts and all(len(c) <= 200 for c in parts)


def test_forced_lookup_searches_what_the_detector_skipped(monkeypatch):
    monkeypatch.setenv("LUMI_LIVE_LOOKUP", "1")
    retrieval._cache.clear()
    text = "compare the economies of japan and korea"
    assert lk.needs_lookup(text) is None
    res = lk.lookup(text, force=True, wiki_fn=lambda q: None,
                    web_fn=lambda q: [{"title": "Economy", "href": "https://x.com", "body": "GDP."}], budget_s=1)
    assert res is not None and res.web and res.query.startswith("compare")
