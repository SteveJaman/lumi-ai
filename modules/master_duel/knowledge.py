"""
The local card database (SQLite under data/master_duel/, never committed).

Every row keeps where it came from. A card is "verified" (executable by rules.py) or "descriptive"
(known, but no rule acts on it). Asking for verified is not enough: unknown rule data stays descriptive.
Where a card exists (Master Duel, OCG, TCG) and its other printed facts are kept apart from the rule data.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path

from .formats import FORMATS, Banlist
from .rules import validate_card

SCHEMA_VERSION = 2
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "master_duel" / "knowledge.db"
DETAIL_KEYS = ("konami_id", "password", "md", "ocg", "tcg", "md_date", "ocg_date", "tcg_date")


def name_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).casefold())


class KnowledgeDB:
    def __init__(self, path=DEFAULT_PATH):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        try:
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
        except sqlite3.Error:           # not a database: let go of the file
            self.db.close()
            raise
        if version > SCHEMA_VERSION:
            self.db.close()
            raise ValueError(f"card database is version {version}; this code reads {SCHEMA_VERSION}")
        if version < SCHEMA_VERSION:
            try:
                self._upgrade()
            except sqlite3.Error:
                self.db.close()
                raise

    def _upgrade(self) -> None:
        """Make a new database, or bring version 1 up in place. All or nothing."""
        run = self.db.execute
        with self.db:
            run("BEGIN IMMEDIATE")
            version = run("PRAGMA user_version").fetchone()[0]     # someone else may just have done it
            if version >= SCHEMA_VERSION:
                return
            if version < 1:
                run("CREATE TABLE cards (id TEXT PRIMARY KEY, status TEXT NOT NULL, data TEXT NOT NULL, "
                    "problems TEXT NOT NULL, source TEXT NOT NULL, retrieved TEXT NOT NULL)")
                run("CREATE TABLE banlists (effective TEXT PRIMARY KEY, limits TEXT NOT NULL, "
                    "source TEXT NOT NULL, retrieved TEXT NOT NULL)")
            run("ALTER TABLE cards ADD COLUMN name_key TEXT NOT NULL DEFAULT ''")
            for card_id, data in run("SELECT id, data FROM cards").fetchall():
                run("UPDATE cards SET name_key = ? WHERE id = ?", (name_key(json.loads(data)["name"]), card_id))
            run("CREATE INDEX cards_name ON cards (name_key)")
            run("CREATE TABLE details (id TEXT PRIMARY KEY, konami_id INTEGER, password INTEGER, md INTEGER, "
                "ocg INTEGER, tcg INTEGER, md_date TEXT, ocg_date TEXT, tcg_date TEXT, data TEXT NOT NULL, "
                "source TEXT NOT NULL, retrieved TEXT NOT NULL)")
            run("ALTER TABLE banlists RENAME TO banlists_1")
            run("CREATE TABLE banlists (format TEXT NOT NULL, effective TEXT NOT NULL, limits TEXT NOT NULL, "
                "source TEXT NOT NULL, retrieved TEXT NOT NULL, PRIMARY KEY (format, effective))")
            run("INSERT INTO banlists SELECT 'md', effective, limits, source, retrieved FROM banlists_1")
            run("DROP TABLE banlists_1")
            run(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self) -> None:
        self.db.close()

    def import_json(self, data) -> dict:
        """Import a dict or a JSON file: {source, retrieved, cards, details, banlists}. All or nothing.
        A banlist may name its format (default "md") and its own source."""
        if not isinstance(data, dict):
            data = json.loads(Path(data).read_text(encoding="utf-8"))
        source, retrieved = data.get("source"), data.get("retrieved")
        if not source or not retrieved:
            raise ValueError("an import needs its source and the date it was retrieved")
        report = {"verified": 0, "descriptive": 0, "kept": 0, "banlists": 0, "problems": {}}
        with self.db:
            for card in data.get("cards", ()):
                if not card.get("id") or not card.get("name"):
                    raise ValueError("every card needs an id and a name")
                problems = validate_card(card) if card.get("verified") else []
                status = "verified" if card.get("verified") and not problems else "descriptive"
                old = self.db.execute("SELECT status FROM cards WHERE id = ?", (card["id"],)).fetchone()
                if old and old[0] == "verified" and not card.get("verified"):
                    report["kept"] += 1             # a plain description never replaces verified rules
                    continue
                if problems:
                    report["problems"][card["id"]] = problems
                stored = dict(card, verified=status == "verified")
                self.db.execute("INSERT OR REPLACE INTO cards (id, status, data, problems, source, retrieved, "
                                "name_key) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                (card["id"], status, json.dumps(stored), json.dumps(problems),
                                 source, retrieved, name_key(card["name"])))
                report[status] += 1
            for d in data.get("details", ()):
                self.db.execute(f"INSERT OR REPLACE INTO details VALUES ({', '.join('?' * 12)})",
                                (d["id"], *(d.get(k) for k in DETAIL_KEYS), json.dumps(d.get("data", {})),
                                 source, retrieved))
            for ban in data.get("banlists", ()):
                fmt = ban.get("format", "md")
                if fmt not in FORMATS:
                    raise ValueError(f"unknown format {fmt!r}")
                parsed = Banlist.make(ban["effective"], ban["limits"], ban.get("source", source))
                self.db.execute("INSERT OR REPLACE INTO banlists VALUES (?, ?, ?, ?, ?)",
                                (fmt, parsed.effective.isoformat(), json.dumps(parsed.limits), parsed.source,
                                 retrieved))
                report["banlists"] += 1
        return report

    def cards(self) -> dict:
        """card_id -> definition, the mapping rules.py and solver.py take."""
        return {i: json.loads(d) for i, d in self.db.execute("SELECT id, data FROM cards")}

    def provenance(self, card_id: str):
        row = self.db.execute("SELECT status, source, retrieved, problems FROM cards WHERE id = ?",
                              (card_id,)).fetchone()
        if not row:
            return None
        return {"status": row[0], "source": row[1], "retrieved": row[2], "problems": json.loads(row[3])}

    def banlists(self, fmt: str = "md") -> list:
        """Every list kept for one format: past, current and announced."""
        return [Banlist.make(e, json.loads(l), s) for e, l, s in
                self.db.execute("SELECT effective, limits, source FROM banlists WHERE format = ? "
                                "ORDER BY effective", (fmt,))]

    def find(self, name: str) -> list:
        """The ids of the cards with this name, by the name index."""
        return [i for i, in self.db.execute("SELECT id FROM cards WHERE name_key = ?", (name_key(name),))]

    def by_password(self, passwords) -> dict:
        """password -> card id, for those that are known."""
        out = {}
        for password in passwords:
            row = self.db.execute("SELECT id FROM details WHERE password = ?", (password,)).fetchone()
            if row:
                out[password] = row[0]
        return out

    def details(self, card_id: str):
        row = self.db.execute(f"SELECT {', '.join(DETAIL_KEYS)}, data, source, retrieved FROM details "
                              "WHERE id = ?", (card_id,)).fetchone()
        if not row:
            return None
        out = dict(zip(DETAIL_KEYS, row))
        for fmt in FORMATS:
            out[fmt] = None if out[fmt] is None else bool(out[fmt])
        return dict(out, data=json.loads(row[-3]), source=row[-2], retrieved=row[-1])

    def coverage(self) -> dict:
        """Cards only described and cards rules.py may execute, counted apart, and cards per format."""
        counts = dict(self.db.execute("SELECT status, COUNT(*) FROM cards GROUP BY status"))
        per = self.db.execute("SELECT SUM(md), SUM(ocg), SUM(tcg) FROM details").fetchone()
        return {"descriptive": counts.get("descriptive", 0), "executable": counts.get("verified", 0),
                **{fmt: n or 0 for fmt, n in zip(FORMATS, per)}}


class CardMap(Mapping):
    """card_id -> definition for rules.py, over a database too big to hold. `base` (the built-in and
    verified cards) stays in memory; any other card is read when it is asked for, then kept."""

    def __init__(self, base: dict, path=None):
        self.base, self.path = dict(base), path
        self._cards, self._available = {}, {}
        self.names: dict = {}           # the base cards' names -> id, or None when two share one
        for card_id, card in self.base.items():
            key = name_key(card.get("name", ""))
            if key:
                self.names[key] = None if key in self.names else card_id
        stored = self._read("SELECT COUNT(*) FROM cards") or [(0,)]
        both = sum(bool(self._read("SELECT 1 FROM cards WHERE id = ?", i)) for i in self.base)
        self._count = len(self.base) + stored[0][0] - both

    def _read(self, sql: str, *args):
        """Rows, or None when there is no database to read. Holds no file open."""
        if self.path is None:
            return None
        try:
            with closing(sqlite3.connect(Path(self.path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
                return db.execute(sql, args).fetchall()
        except sqlite3.Error:
            return None

    def loaded(self, card_id) -> bool:
        return card_id in self.base or card_id in self._cards

    def __getitem__(self, card_id):
        if card_id in self.base:
            return self.base[card_id]
        if card_id not in self._cards:
            rows = self._read("SELECT data FROM cards WHERE id = ?", card_id)
            if rows is None:                # no database now: ask again next time
                raise KeyError(card_id)
            self._cards[card_id] = json.loads(rows[0][0]) if rows else None
        if self._cards[card_id] is None:    # the solver asks for unknown cards over and over
            raise KeyError(card_id)
        return self._cards[card_id]

    def __iter__(self):
        yield from self.base
        for card_id, in self._read("SELECT id FROM cards") or ():
            if card_id not in self.base:
                yield card_id

    def __len__(self):
        return self._count

    def items(self):
        """Every card once, for the reader's name index. Nothing read here is kept."""
        yield from self.base.items()
        for card_id, data in self._read("SELECT id, data FROM cards") or ():
            if card_id not in self.base:
                yield card_id, json.loads(data)

    def find(self, name: str) -> list:
        key = name_key(name)
        if not key:
            return []
        hits = [self.names[key]] if key in self.names else []
        rows = self._read("SELECT id FROM cards WHERE name_key = ?", key) or ()
        return hits + [i for i, in rows if i not in self.base]

    def available(self, card_id: str, fmt: str = "md"):
        """True, False, or None when it isn't known. Without a Konami id a card can't be matched to the
        Master Duel list, so its limit there is not known either."""
        if fmt not in FORMATS:
            raise ValueError(f"unknown format {fmt!r}")
        if (card_id, fmt) not in self._available:
            rows = self._read(f"SELECT {fmt}, konami_id FROM details WHERE id = ?", card_id)
            if rows is None:
                return None
            value, konami = rows[0] if rows else (None, None)
            if value is not None:
                value = None if fmt == "md" and value and konami is None else bool(value)
            self._available[card_id, fmt] = value
        return self._available[card_id, fmt]
