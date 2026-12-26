"""
Idle curiosity (Phase 5): while you're away, Lumi may read up on something and keep one
or two notes for later. Strictly read-only: web search and page reads, never a form,
never a login, never a POST.

    should_run(idle_s, gaming, idle_minutes=10) -> bool   idle long enough and not gaming
    safe_url(url) -> bool                                  https only, no private or local hosts
    pick_topic(pool, rng) -> str | None                    a seed from interests, memory or curated feeds
    CuriosityStore(path)                                   discoveries, tagged source=idle_curiosity,
                                                           surfaced=0 until Lumi mentions them
    run_once(store, pool, search, now, ...) -> int         one pass, with the search injected

The search function is passed in (the web_search module in production), so this file never
reaches the network by itself, and the tests need none.
"""

from __future__ import annotations

import ipaddress
import os
import random
import sqlite3
import threading
import time
from typing import Callable, Iterable, List, Optional
from urllib.parse import urlparse

from constants import DATA_ROOT

IDLE_CURIOSITY_MINUTES = 10
PATH = os.path.join(DATA_ROOT, "curiosity.db")
MAX_NOTES_PER_RUN = 2
_BLOCKED_HOSTS = {"localhost", "localhost.localdomain"}


def should_run(idle_s: float, gaming: bool, idle_minutes: float = IDLE_CURIOSITY_MINUTES) -> bool:
    return (not gaming) and float(idle_s) >= float(idle_minutes) * 60.0


def safe_url(url: str) -> bool:
    try:
        u = urlparse(str(url or ""))
    except ValueError:
        return False
    if u.scheme != "https" or not u.hostname:
        return False
    host = u.hostname.lower()
    if host in _BLOCKED_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast)
    except ValueError:
        return True                       # a name, not a literal address


def pick_topic(pool: Iterable[str], rng: Optional[random.Random] = None) -> Optional[str]:
    items = [str(p).strip() for p in pool if str(p).strip()]
    if not items:
        return None
    return (rng or random).choice(items)


class CuriosityStore:
    def __init__(self, path: str = PATH):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._lock = threading.Lock()
        from modules import sqlite_util
        self._conn = sqlite_util.connect(path, check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS discoveries ("
            " id INTEGER PRIMARY KEY, topic TEXT, note TEXT, url TEXT,"
            " source TEXT NOT NULL DEFAULT 'idle_curiosity', surfaced INTEGER NOT NULL DEFAULT 0,"
            " timestamp REAL NOT NULL,"
            " persona TEXT NOT NULL DEFAULT 'lumi')")
        cols = [r[1] for r in self._conn.execute("PRAGMA table_info(discoveries)").fetchall()]
        if "persona" not in cols:
            self._conn.execute("ALTER TABLE discoveries ADD COLUMN persona TEXT NOT NULL DEFAULT 'lumi'")
        self._conn.commit()

    def add(self, topic: str, note: str, url: str, now: float, persona: str = "lumi") -> None:
        from modules import persona_registry
        if persona not in persona_registry.ids():
            raise ValueError(f"unknown persona: {persona!r}")
        with self._lock:
            self._conn.execute(
                "INSERT INTO discoveries (topic, note, url, source, surfaced, timestamp, persona)"
                " VALUES (?, ?, ?, 'idle_curiosity', 0, ?, ?)", (topic, note[:600], url[:300], now, persona))
            self._conn.commit()

    def unsurfaced(self, limit: int = 5, persona: Optional[str] = None) -> List[dict]:
        """persona=None: every owner's notes; otherwise only that owner's."""
        sql = "SELECT id, topic, note, url, timestamp, persona FROM discoveries WHERE surfaced = 0"
        args: list = []
        if persona is not None:
            sql += " AND persona = ?"
            args.append(persona)
        sql += " ORDER BY timestamp DESC LIMIT ?"
        args.append(int(limit))
        with self._lock:
            rows = self._conn.execute(sql, args).fetchall()
        return [{"id": r[0], "topic": r[1], "note": r[2], "url": r[3], "timestamp": r[4], "persona": r[5]}
                for r in rows]

    def mark_surfaced(self, ids: Iterable[int]) -> None:
        with self._lock:
            self._conn.executemany("UPDATE discoveries SET surfaced = 1 WHERE id = ?", [(int(i),) for i in ids])
            self._conn.commit()


def run_once(store: CuriosityStore, pool: Iterable[str], search: Callable[[str], List[dict]],
             now: Optional[float] = None, rng: Optional[random.Random] = None,
             persona: str = "lumi") -> int:
    """One pass: pick a topic, search, keep up to MAX_NOTES_PER_RUN safe results. Returns how many were kept."""
    topic = pick_topic(pool, rng)
    if not topic:
        return 0
    now = time.time() if now is None else now
    kept = 0
    for hit in search(topic) or []:
        url = str(hit.get("href") or hit.get("url") or "")          # web_search gives href/body
        note = str(hit.get("body") or hit.get("snippet") or hit.get("title") or "").strip()
        if not note or not safe_url(url):
            continue
        store.add(topic, note, url, now, persona)
        kept += 1
        if kept >= MAX_NOTES_PER_RUN:
            break
    return kept


PER_DAY = 2                                 # looks at the web a day, for each of them


def _looks(store: CuriosityStore):
    """Every look counts, also one that found nothing: else the same search went out again a minute later."""
    store._conn.execute("CREATE TABLE IF NOT EXISTS own_looks (persona TEXT NOT NULL, topic TEXT NOT NULL, at REAL NOT NULL)")
    return store._conn


def looked_today(store: CuriosityStore, persona: str, now: float) -> int:
    with store._lock:
        return int(_looks(store).execute("SELECT COUNT(*) FROM own_looks WHERE persona = ? AND at > ?", (persona, now - 86400)).fetchone()[0])


def her_question(persona: str, store: CuriosityStore, yours: tuple = ()) -> Optional[dict]:
    """The oldest thing she got curious about herself (modules/inner_life.py) that she hasn't looked up. Your interests, your name
    and anything you said are never searched for."""
    from modules import inner_life
    with store._lock:
        done = {r[0] for r in _looks(store).execute("SELECT topic FROM own_looks WHERE persona = ?", (persona,)).fetchall()}
    if not inner_life.enabled():
        return None
    for x in reversed(inner_life.items(persona, "interest")):
        if x["who"] == persona and x["basis"] != "yours" and x["about"] not in done and not inner_life.private_subject(x["about"]) and not inner_life.from_you(x["about"], list(yours)):
            return x
    return None


def look_up_own(store: CuriosityStore, persona: str, now: Optional[float] = None, find: Optional[Callable] = None, yours: tuple = ()) -> int:
    """One look at something she wonders about, through the same lookups chat uses (modules/retrieval.py)."""
    now = time.time() if now is None else now
    if looked_today(store, persona, now) >= PER_DAY:
        return 0
    x = her_question(persona, store, yours)
    if x is None:
        return 0
    with store._lock:
        _looks(store).execute("INSERT INTO own_looks VALUES (?, ?, ?)", (persona, x["about"], now))
        store._conn.commit()
    if find is None:
        from modules import retrieval
        find = lambda q: retrieval.find("web", q, limit=3)     # noqa: E731
    hits = [{"href": r.get("url") or r.get("href") or "", "body": r.get("snippet") or r.get("text") or r.get("body") or r.get("title") or ""}
            for r in (getattr(find(x["about"]), "results", None) or [])]
    return run_once(store, [x["about"]], lambda q: hits, now, persona=persona)


_shared_store: Optional["CuriosityStore"] = None
_shared_lock = threading.Lock()


def shared_store() -> "CuriosityStore":
    global _shared_store
    with _shared_lock:
        if _shared_store is None:
            _shared_store = CuriosityStore()
        return _shared_store


def pending_cue(limit: int = 2, persona: Optional[str] = None) -> str:
    """Notes she kept while you were away, for the next chat prompt. Each note is handed over
    once: it's marked surfaced when it goes into a prompt, so she mentions it once, not every turn."""
    try:
        store = shared_store()
        rows = store.unsurfaced(limit, persona=persona)
        if not rows:
            return ""
        store.mark_surfaced([r["id"] for r in rows])
    except Exception:
        return ""
    lines = [f"- about {r['topic']}: {r['note'][:200]}" for r in rows]
    return ("[Something you read up on while the user was away; mention it only if it fits, in your own words]\n"
            + "\n".join(lines))
