"""
Memory vectors in sqlite-vec (Lite Mode, v1.0.1): the part of a ChromaDB collection that
HybridIndex uses for its `<name>_v2` vectors (get, upsert, delete, count, query by embedding
with a `user_id` filter), in one SQLite file with no HNSW index in memory. ChromaDB stays
the store of record; only the vector side moves. Used when Lite Mode is on and the
`sqlite-vec` package is installed (modules/lite_mode.py).

Rows live in `<table>_rows` (id, document, hash, user_id); vectors in a vec0 virtual table
`<table>_vec` with cosine distance, created at the first upsert (that fixes the dimension).
A query over-fetches and filters by user_id in Python, then keeps n_results.
"""

from __future__ import annotations

import re
import threading
from typing import Any, Dict, List, Optional, Sequence


def _ident(name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_]", "_", name)
    return safe if safe and not safe[0].isdigit() else f"t_{safe}"


class SqliteVecCollection:
    """A tiny Chroma-collection lookalike over sqlite-vec."""

    def __init__(self, path: str, name: str, connect=None, vec_module=None):
        import sqlite_vec as _sv
        from modules import sqlite_util
        self._sv = vec_module or _sv
        self.name = name
        self._t = _ident(name)
        self._lock = threading.Lock()
        self._db = (connect or sqlite_util.connect)(path, check_same_thread=False)
        self._db.enable_load_extension(True)
        self._sv.load(self._db)
        self._db.enable_load_extension(False)
        with self._lock:
            self._db.execute(f"CREATE TABLE IF NOT EXISTS {self._t}_rows ("
                             "rid INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, document TEXT, "
                             "hash TEXT, user_id TEXT)")
            self._db.commit()

    # ── helpers ──
    def _has_vec(self) -> bool:
        row = self._db.execute("SELECT name FROM sqlite_master WHERE name = ?", (f"{self._t}_vec",)).fetchone()
        return row is not None

    def _ensure_vec(self, dim: int) -> None:
        if not self._has_vec():
            self._db.execute(f"CREATE VIRTUAL TABLE {self._t}_vec USING vec0("
                             f"embedding float[{int(dim)}] distance_metric=cosine)")

    # ── the Chroma calls HybridIndex makes ──
    def count(self) -> int:
        with self._lock:
            return int(self._db.execute(f"SELECT COUNT(*) FROM {self._t}_rows").fetchone()[0])

    def get(self, ids: Optional[Sequence[str]] = None, include: Optional[List[str]] = None, **_):
        include = include if include is not None else ["metadatas", "documents"]
        with self._lock:
            if ids is None:
                rows = self._db.execute(f"SELECT id, document, hash, user_id FROM {self._t}_rows").fetchall()
            else:
                ids = list(ids)
                marks = ",".join("?" * len(ids)) or "''"
                rows = self._db.execute(f"SELECT id, document, hash, user_id FROM {self._t}_rows "
                                        f"WHERE id IN ({marks})", ids).fetchall()
        out: Dict[str, Any] = {"ids": [r[0] for r in rows]}
        if "documents" in include:
            out["documents"] = [r[1] for r in rows]
        if "metadatas" in include:
            out["metadatas"] = [{"hash": r[2], "user_id": r[3]} for r in rows]
        return out

    def upsert(self, ids, embeddings, documents=None, metadatas=None, **_):
        documents = documents or [None] * len(ids)
        metadatas = metadatas or [{}] * len(ids)
        with self._lock:
            if embeddings:
                self._ensure_vec(len(embeddings[0]))
            for i, emb, doc, meta in zip(ids, embeddings, documents, metadatas):
                meta = meta or {}
                row = self._db.execute(f"SELECT rid FROM {self._t}_rows WHERE id = ?", (i,)).fetchone()
                if row:
                    rid = row[0]
                    self._db.execute(f"UPDATE {self._t}_rows SET document=?, hash=?, user_id=? WHERE rid=?",
                                     (doc, meta.get("hash"), meta.get("user_id"), rid))
                    self._db.execute(f"DELETE FROM {self._t}_vec WHERE rowid = ?", (rid,))
                else:
                    rid = self._db.execute(f"INSERT INTO {self._t}_rows (id, document, hash, user_id) "
                                           "VALUES (?, ?, ?, ?)",
                                           (i, doc, meta.get("hash"), meta.get("user_id"))).lastrowid
                self._db.execute(f"INSERT INTO {self._t}_vec (rowid, embedding) VALUES (?, ?)",
                                 (rid, self._sv.serialize_float32(list(map(float, emb)))))
            self._db.commit()

    def delete(self, ids=None, **_):
        if not ids:
            return
        with self._lock:
            for i in ids:
                row = self._db.execute(f"SELECT rid FROM {self._t}_rows WHERE id = ?", (i,)).fetchone()
                if row:
                    if self._has_vec():
                        self._db.execute(f"DELETE FROM {self._t}_vec WHERE rowid = ?", (row[0],))
                    self._db.execute(f"DELETE FROM {self._t}_rows WHERE rid = ?", (row[0],))
            self._db.commit()

    def query(self, query_embeddings, n_results: int = 10, where: Optional[dict] = None,
              include: Optional[List[str]] = None, **_):
        user = (where or {}).get("user_id")
        out = {"ids": [], "distances": [], "metadatas": [], "documents": []}
        with self._lock:
            has = self._has_vec()
            for qv in query_embeddings:
                ids, dists, metas, docs = [], [], [], []
                if has and n_results > 0:
                    k = n_results * (4 if user is not None else 1)
                    hits = self._db.execute(
                        f"SELECT v.rowid, v.distance, r.id, r.document, r.hash, r.user_id "
                        f"FROM {self._t}_vec v JOIN {self._t}_rows r ON r.rid = v.rowid "
                        f"WHERE v.embedding MATCH ? AND k = ? ORDER BY v.distance",
                        (self._sv.serialize_float32(list(map(float, qv))), int(k))).fetchall()
                    for _rid, dist, i, doc, h, uid in hits:
                        if user is not None and uid != user:
                            continue
                        ids.append(i)
                        dists.append(float(dist))
                        metas.append({"hash": h, "user_id": uid})
                        docs.append(doc)
                        if len(ids) >= n_results:
                            break
                out["ids"].append(ids)
                out["distances"].append(dists)
                out["metadatas"].append(metas)
                out["documents"].append(docs)
        return out


def for_index(fts_path: str, name: str):
    """The vector store HybridIndex should use instead of a Chroma collection, or None."""
    try:
        from modules import lite_mode
        if lite_mode.profile().vector_store != "sqlite-vec":
            return None
        import os
        return SqliteVecCollection(os.path.join(os.path.dirname(fts_path), "vectors_lite.sqlite3"), f"{name}_v2")
    except Exception as e:
        print(f"\033[93mRAG: sqlite-vec store unavailable ({e}); using ChromaDB vectors.\033[0m")
        return None
