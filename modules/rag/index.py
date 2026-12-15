"""HybridIndex: vector + keyword search kept beside an existing ChromaDB collection.

The source collection (memories `neuro_collection`, library `library_docs`) stays the
store of record: every write still goes there, and nothing else in Lumi changes. This
index mirrors it:

    <name>_v2      a cosine Chroma collection of `nomic-embed-text` vectors (768-d,
                   search_document:/search_query: prefixes), filled in the background
    <name> (FTS5)  a keyword table in data/memories/rag_index.sqlite3

and answers `search(query)` with the close vector matches first, then keyword matches,
then the rest (fusion.vector_first; RRF lost to it on scripts/rag_eval.py).

Until the vectors cover the source (first run, Ollama down, or LUMI_RAG_VECTORS=0), the
vector list comes from the source collection's own query instead, so results never get
worse than before. Keeping in step: `mark_dirty()` after a write, a check of the row
count on each search, and a full pass in the background every few minutes.
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from typing import Callable, Dict, List, Optional

from modules.rag.fusion import rank_relevance, vector_first
from modules.rag.keyword import KeywordIndex

EMBED_BATCH = 32
VECTOR_COVERAGE = 0.9          # share of rows embedded before the v2 vectors are used
EMBED_BACKOFF_S = 300          # after an embedding failure, use the old vectors this long
QUERY_EMBED_TIMEOUT_S = 3.0
RESYNC_EVERY_S = 600


def vectors_enabled() -> bool:
    return os.environ.get("LUMI_RAG_VECTORS", "1").strip().lower() not in ("0", "false", "off", "no")


def _hash(text: str, user_id: str = "") -> str:
    return hashlib.sha1(f"{user_id}\x1f{text or ''}".encode("utf-8")).hexdigest()


def _owner(meta) -> str:
    return str((meta or {}).get("user_id", ""))


def _default_embed(texts, *, kind="document", timeout=20.0):
    from modules.researcher import embed
    return embed(texts, kind=kind, timeout=timeout)


class HybridIndex:
    """source_fn returns the current source collection (it can be replaced, e.g. on wipe)."""

    def __init__(self, client, source_fn: Callable, name: str, *, fts_path: str,
                 embed_fn: Optional[Callable] = None,
                 doc_text: Optional[Callable[[str, dict], str]] = None):
        self.name = name
        self._client = client
        self._source_fn = source_fn
        self._embed = embed_fn or _default_embed
        self._doc_text = doc_text or (lambda text, meta: text)
        self.kw = KeywordIndex(fts_path, name)
        from modules.rag import vec_store            # Lite Mode + sqlite-vec: vectors in SQLite
        self.vec = vec_store.for_index(fts_path, name) or client.get_or_create_collection(
            name=f"{name}_v2", embedding_function=None, metadata={"hnsw:space": "cosine"})
        self._dirty = True
        self._sync_lock = threading.Lock()
        self._embed_lock = threading.Lock()
        self._embed_down_until = 0.0
        self._embed_thread: Optional[threading.Thread] = None
        self._bg: Optional[threading.Thread] = None
        self.stats = {"synced_at": 0.0, "embedded": 0, "last_error": ""}

    # ── keeping in step with the source ─────────────────────────────────────

    @property
    def source(self):
        return self._source_fn()

    def mark_dirty(self) -> None:
        self._dirty = True

    def _source_rows(self):
        res = self.source.get(include=["documents", "metadatas"])
        ids = res.get("ids") or []
        docs = res.get("documents") or [""] * len(ids)
        metas = res.get("metadatas") or [{}] * len(ids)
        return {i: (d or "", m or {}) for i, d, m in zip(ids, docs, metas)}

    def sync(self, embed: bool = True) -> Dict[str, int]:
        """Bring the keyword table up to date now; queue changed rows for embedding."""
        with self._sync_lock:
            self._dirty = False
            rows = self._source_rows()
            want = {i: _hash(self._doc_text(d, m), _owner(m)) for i, (d, m) in rows.items()}
            have = self.kw.hashes()
            gone = [i for i in have if i not in want]
            changed = [i for i, h in want.items() if have.get(i) != h]
            self.kw.delete(gone)
            self.kw.upsert((i, _owner(rows[i][1]), want[i], self._doc_text(*rows[i]))
                           for i in changed)
            vec_gone = self._vector_ids_not_in(want)
            if vec_gone:
                self.vec.delete(ids=vec_gone)
            self.stats["synced_at"] = time.time()
        if embed and vectors_enabled():
            self._start_embedding()
        return {"rows": len(want), "keyword_changed": len(changed), "removed": len(gone)}

    def _vector_ids_not_in(self, want) -> List[str]:
        try:
            ids = self.vec.get(include=[]).get("ids") or []
        except Exception:
            return []
        return [i for i in ids if i not in want]

    def _start_embedding(self) -> None:
        if self._embed_thread and self._embed_thread.is_alive():
            return
        if time.time() < self._embed_down_until:
            return
        self._embed_thread = threading.Thread(target=self.embed_pending, name=f"rag-embed-{self.name}",
                                              daemon=True)
        self._embed_thread.start()

    def embed_pending(self, limit: Optional[int] = None) -> int:
        """Embed rows whose text changed since they were embedded. Returns how many."""
        with self._embed_lock:
            rows = self._source_rows()
            try:
                got = self.vec.get(include=["metadatas"])
                have = {i: (m or {}).get("hash") for i, m in zip(got.get("ids") or [], got.get("metadatas") or [])}
            except Exception:
                have = {}
            todo = []
            for i, (d, m) in rows.items():
                text = self._doc_text(d, m)
                if text.strip() and have.get(i) != _hash(text, _owner(m)):
                    todo.append((i, text, m))
            if limit is not None:
                todo = todo[:limit]
            done = 0
            for start in range(0, len(todo), EMBED_BATCH):
                batch = todo[start:start + EMBED_BATCH]
                try:
                    vecs = self._embed([t for _, t, _ in batch], kind="document")
                except Exception as e:
                    self._embed_down_until = time.time() + EMBED_BACKOFF_S
                    self.stats["last_error"] = f"embed: {e}"
                    break
                self.vec.upsert(
                    ids=[i for i, _, _ in batch], embeddings=vecs, documents=[t for _, t, _ in batch],
                    metadatas=[{"hash": _hash(t, _owner(m)), "user_id": _owner(m)} for _, t, m in batch])
                done += len(batch)
            self.stats["embedded"] += done
            return done

    def start_background(self, every_s: float = RESYNC_EVERY_S) -> None:
        if self._bg and self._bg.is_alive():
            return

        def loop():
            while True:
                try:
                    self.sync()
                except Exception as e:
                    self.stats["last_error"] = f"sync: {e}"
                time.sleep(every_s)

        self._bg = threading.Thread(target=loop, name=f"rag-sync-{self.name}", daemon=True)
        self._bg.start()

    def coverage(self) -> float:
        try:
            n = self.source.count()
            return 1.0 if n == 0 else min(1.0, self.vec.count() / n)
        except Exception:
            return 0.0

    def using_v2(self) -> bool:
        return (vectors_enabled() and time.time() >= self._embed_down_until
                and self.vec.count() > 0 and self.coverage() >= VECTOR_COVERAGE)

    # ── search ──────────────────────────────────────────────────────────────

    def _vector_list(self, query: str, n: int, user_id: Optional[str]):
        """[(id, distance)], plus which space the distances are in."""
        where = {"user_id": user_id} if user_id is not None else None
        if self.using_v2():
            qv = None
            try:
                qv = self._embed([query], kind="query", timeout=QUERY_EMBED_TIMEOUT_S)[0]
            except Exception as e:           # Ollama down or busy: old vectors for a while
                self._embed_down_until = time.time() + EMBED_BACKOFF_S
                self.stats["last_error"] = f"query embed: {e}"
            if qv is not None:
                for attempt in range(2):     # a just-written collection can fail one read
                    try:
                        total = self.vec.count()
                        res = self.vec.query(query_embeddings=[qv], n_results=min(n, total), where=where,
                                             include=["distances", "metadatas"])
                        ids, dists, metas = res["ids"][0], res["distances"][0], res["metadatas"][0]
                        current = self.kw.hashes_of(ids)    # a vector of text since edited is stale
                        return [(i, d) for i, d, m in zip(ids, dists, metas)
                                if current.get(i) == (m or {}).get("hash")], "cosine"
                    except Exception as e:
                        self.stats["last_error"] = f"vector query: {e}"
                        if attempt == 0:
                            time.sleep(0.2)
        src = self.source
        total = src.count()
        if total == 0:
            return [], "legacy"
        try:
            res = src.query(query_texts=query, n_results=min(n, total), where=where, include=["distances"])
        except Exception as e:
            self.stats["last_error"] = f"legacy query: {e}"
            return [], "legacy"
        return list(zip(res["ids"][0], res["distances"][0])), "legacy"

    def search(self, query: str, k: int = 5, *, user_id: Optional[str] = None,
               keyword_query: Optional[str] = None, fetch: Optional[int] = None) -> List[Dict]:
        """Hits best first: {id, text, meta, rank, relevance, why, distance, space}.

        why: "both" | "vector" | "keyword". distance is the vector distance (None for a
        keyword-only hit); space says which: "cosine" (nomic) or "legacy" (the source's).
        """
        if not query or not query.strip():
            return []
        try:
            if self._dirty or self.kw.count() != self.source.count():
                self.sync()
        except Exception as e:
            self.stats["last_error"] = f"sync: {e}"
        n = max(fetch or k * 3, k)
        vec, space = self._vector_list(query, n, user_id)
        kw = self.kw.search(keyword_query if keyword_query is not None else query, n, user_id)
        vec_ids, kw_ids = [i for i, _ in vec], [i for i, _ in kw]
        ids = vector_first(vec, kw_ids, space)[:k]
        if not ids:
            return []
        dist = dict(vec)
        kwset, vecset = set(kw_ids), set(vec_ids)
        got = self.source.get(ids=ids, include=["documents", "metadatas"])
        by_id = {i: (d, m) for i, d, m in zip(got.get("ids") or [], got.get("documents") or [],
                                               got.get("metadatas") or [])}
        out = []
        for i in ids:
            if i not in by_id:
                continue
            d, m = by_id[i]
            why = "both" if i in kwset and i in vecset else ("vector" if i in vecset else "keyword")
            out.append({"id": i, "text": d or "", "meta": m or {}, "rank": len(out),
                        "relevance": rank_relevance(len(out)), "why": why,
                        "distance": float(dist[i]) if i in dist else None, "space": space})
        return out
