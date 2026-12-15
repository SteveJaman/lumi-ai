"""Keyword (BM25) search over SQLite FTS5: the exact-word half of hybrid retrieval.

Vector search misses names, model numbers, error codes and file names; this finds them.
One table per index, rows (id, user_id, hash, text). Stdlib only.
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from typing import Dict, Iterable, List, Optional, Tuple

_WORD = re.compile(r"[\w][\w.\-]*[\w]|\w", re.UNICODE)
_STOP = frozenset("""
a an and are as at be but by can could did do does for from had has have how i if in into is it
its just me my of on or our so than that the their them then there these they this to was we were
what when where which who why will with would you your about tell know remember said say
""".split())
MAX_TERMS = 16


def terms(query: str) -> List[str]:
    """The words worth matching: lowercased, stopwords and one-letter words dropped, in order."""
    out, seen = [], set()
    for w in _WORD.findall(query or ""):
        w = w.lower().strip(".-")
        if len(w) < 2 or w in _STOP or w in seen:
            continue
        seen.add(w)
        out.append(w)
        if len(out) >= MAX_TERMS:
            break
    return out


def fts_query(query: str) -> str:
    """An FTS5 MATCH expression: any of the terms, each quoted so punctuation is literal."""
    return " OR ".join('"' + t.replace('"', '""') + '"' for t in terms(query))


class KeywordIndex:
    def __init__(self, path: str, table: str):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table):
            raise ValueError(f"bad table name {table!r}")
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.table = table
        self._lock = threading.Lock()
        from modules import sqlite_util
        self._db = sqlite_util.connect(path, check_same_thread=False)
        with self._lock:
            self._db.execute(
                f"CREATE VIRTUAL TABLE IF NOT EXISTS {table} USING fts5("
                "id UNINDEXED, user_id UNINDEXED, hash UNINDEXED, text, "
                "tokenize='porter unicode61')")
            self._db.commit()

    def hashes(self) -> Dict[str, str]:
        with self._lock:
            return dict(self._db.execute(f"SELECT id, hash FROM {self.table}").fetchall())

    def hashes_of(self, ids: Iterable[str]) -> Dict[str, str]:
        ids = list(ids)
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        with self._lock:
            return dict(self._db.execute(f"SELECT id, hash FROM {self.table} WHERE id IN ({marks})", ids).fetchall())

    def count(self) -> int:
        with self._lock:
            return int(self._db.execute(f"SELECT count(*) FROM {self.table}").fetchone()[0])

    def upsert(self, rows: Iterable[Tuple[str, str, str, str]]) -> None:
        """rows: (id, user_id, hash, text)."""
        rows = list(rows)
        if not rows:
            return
        with self._lock:
            self._db.executemany(f"DELETE FROM {self.table} WHERE id = ?", [(r[0],) for r in rows])
            self._db.executemany(
                f"INSERT INTO {self.table} (id, user_id, hash, text) VALUES (?, ?, ?, ?)", rows)
            self._db.commit()

    def delete(self, ids: Iterable[str]) -> None:
        ids = list(ids)
        if not ids:
            return
        with self._lock:
            self._db.executemany(f"DELETE FROM {self.table} WHERE id = ?", [(i,) for i in ids])
            self._db.commit()

    def clear(self) -> None:
        with self._lock:
            self._db.execute(f"DELETE FROM {self.table}")
            self._db.commit()

    def search(self, query: str, k: int = 10, user_id: Optional[str] = None) -> List[Tuple[str, float]]:
        """[(id, bm25)] best first (lower bm25 is better). Empty when nothing matches."""
        match = fts_query(query)
        if not match:
            return []
        sql = f"SELECT id, bm25({self.table}) AS s FROM {self.table} WHERE {self.table} MATCH ?"
        args: list = [match]
        if user_id is not None:
            sql += " AND user_id = ?"
            args.append(user_id)
        sql += " ORDER BY s LIMIT ?"
        args.append(int(k))
        try:
            with self._lock:
                return [(r[0], float(r[1])) for r in self._db.execute(sql, args).fetchall()]
        except sqlite3.OperationalError:
            return []
