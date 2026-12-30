"""
The local card database (SQLite under data/master_duel/, never committed).

Every row keeps where it came from. A card is "verified" (executable by rules.py) or "descriptive"
(known, but no rule acts on it). Asking for verified is not enough: unknown rule data stays descriptive.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .formats import Banlist
from .rules import validate_card

SCHEMA_VERSION = 1
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "master_duel" / "knowledge.db"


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
        if version < 1:
            with self.db:
                self.db.execute("CREATE TABLE cards (id TEXT PRIMARY KEY, status TEXT NOT NULL, "
                                "data TEXT NOT NULL, problems TEXT NOT NULL, source TEXT NOT NULL, "
                                "retrieved TEXT NOT NULL)")
                self.db.execute("CREATE TABLE banlists (effective TEXT PRIMARY KEY, limits TEXT NOT NULL, "
                                "source TEXT NOT NULL, retrieved TEXT NOT NULL)")
                self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self) -> None:
        self.db.close()

    def import_json(self, data) -> dict:
        """Import a dict or a JSON file: {source, retrieved, cards, banlists}. All or nothing."""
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
                self.db.execute("INSERT OR REPLACE INTO cards VALUES (?, ?, ?, ?, ?, ?)",
                                (card["id"], status, json.dumps(stored), json.dumps(problems),
                                 source, retrieved))
                report[status] += 1
            for ban in data.get("banlists", ()):
                parsed = Banlist.make(ban["effective"], ban["limits"], source)
                self.db.execute("INSERT OR REPLACE INTO banlists VALUES (?, ?, ?, ?)",
                                (parsed.effective.isoformat(), json.dumps(parsed.limits), source, retrieved))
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

    def banlists(self) -> list:
        return [Banlist.make(e, json.loads(l), s)
                for e, l, s in self.db.execute("SELECT effective, limits, source FROM banlists")]
