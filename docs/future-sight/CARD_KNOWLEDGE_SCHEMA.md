# Card knowledge schema (version 1)

Two layers: the built-in Maliss definitions (Python data) and an optional local SQLite database over
them. A database card replaces a built-in one if it is verified or the id is new. The database is
gitignored and nothing downloads into it.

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
replaces verified rules. There is **no import screen**: call it from Python.

## Card and effect fields

The accepted keys, triggers, conditions, costs and actions are listed in
[ARCHITECTURE.md](ARCHITECTURE.md#card-data) and at the top of `rules.py`; anything else makes the card
unsupported. A `text` field is allowed for local data. The built-in definitions have none.

"verified" means the engine may execute the data. It does not mean the card was checked in the game:
`confirmed_in_game` and `unmodelled` are notes about that.

Speed note: every question reloads and checks the whole database, about 55 ms at 13,000 cards
([PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md)).
