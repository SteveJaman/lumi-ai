# Card knowledge schema (version 1)

Two layers: the built-in Maliss definitions (Python data) and an optional local SQLite database over
them. A database card replaces a built-in one if it is verified or the id is new. The database is
gitignored and only fills when you import into it; the app itself downloads nothing.

## Tables (`knowledge.py`, `PRAGMA user_version = 1`)

| Table | Columns |
|---|---|
| `cards` | `id` (key), `status` (verified or descriptive), `data` (JSON), `problems` (JSON), `source`, `retrieved` |
| `banlists` | `effective` (key), `limits` (JSON), `source`, `retrieved` |

A database from a newer schema version is refused.

## Import

`KnowledgeDB.import_json({"source", "retrieved", "cards", "banlists"})`, a dict or a file, all or nothing.
Source and date are required; every card needs `id` and `name`. A card asking to be verified with rule
data the engine does not understand is stored as descriptive, with the reasons. A plain description never
replaces verified rules. There is **no import screen**: call it from Python, or run the importer below.

## Card importer (masterduelmeta.com)

`python scripts/future_sight_import.py [--db PATH]`, run by hand; nothing in Lumi runs it. The source is a
third party, not Konami. It reads `https://www.masterduelmeta.com/api/v1/cards` in pages of 3,000 until an
empty one, at most one request a second, with the User-Agent `card-importer/1.0` and no personal data. A
failed or unexpected reply imports nothing.

- Every card is **descriptive**. A card already verified in the database is kept.
- A card with the same name as a built-in one gets the built-in id (the site's "Maliss P ..." is matched to
  "Maliss ..."), so the built-in definition stays in use. So does a verified card of your own. Others get
  `mdm_<name>`. Alternate arts are one card, with the strictest ban status among them.
- Its banlist: see [MASTER_DUEL_BANLIST.md](MASTER_DUEL_BANLIST.md#imported-lists).

Run on 29 Dec 2026: 15,203 records, 14,593 cards, all 69 built-in ids matched.

## Card and effect fields

The accepted keys, triggers, conditions, costs and actions are listed in
[ARCHITECTURE.md](ARCHITECTURE.md#card-data) and at the top of `rules.py`; anything else makes the card
unsupported. A `text` field is allowed for local data. The built-in definitions have none.

"verified" means the engine may execute the data. It does not mean the card was checked in the game:
`confirmed_in_game` and `unmodelled` are notes about that.

Speed note: the database is read and checked once, then kept until its file or the day changes
([PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md)).
