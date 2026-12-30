# Card knowledge schema (version 2)

Two layers: the built-in Maliss definitions (Python data) and an optional local SQLite database over
them. A database card replaces a built-in one if it is verified or the id is new. The database is
gitignored and only fills when you import into it; the app itself downloads nothing.

## Tables (`knowledge.py`, `PRAGMA user_version = 2`)

| Table | Columns |
|---|---|
| `cards` | `id` (key), `status` (verified or descriptive), `data` (rule data, JSON), `problems` (JSON), `source`, `retrieved`, `name_key` (indexed) |
| `details` | `id` (key), `konami_id`, `password`, `md`, `ocg`, `tcg` (1, 0 or empty for unknown), `md_date`, `ocg_date`, `tcg_date`, `data` (descriptive fields, JSON), `source`, `retrieved` |
| `banlists` | `format` (md, ocg or tcg) and `effective` (together the key), `limits` (JSON), `source`, `retrieved` |

A version 1 database is upgraded in place when opened (its lists become `md` ones). A newer version is
refused, so an older Lumi cannot read an upgraded file.

`details` is separate from the rule data, so a verified card gets availability too without changing what
the engine reads.

## Lookups

The app holds only the built-in and verified cards. `CardMap` reads any other card when it is asked for,
by id or by the name index. The reader's name index still reads every card name once when watching starts.

## Coverage

`KnowledgeDB.coverage()` counts cards only **described** and cards that are **executable** (verified)
separately, and the cards in each format. A described card is known, not playable by the engine.

## Legality

Deck validation is for Master Duel. A card marked as not in Master Duel, over its limit (0 is forbidden)
or unknown is an error. When availability is not known (no database, no format information, or no Konami
id to match the list with) it is a warning, not an error. OCG and TCG availability and lists are stored
and can be queried; no deck is validated against them.

## Import

`KnowledgeDB.import_json({"source", "retrieved", "cards", "details", "banlists"})`, a dict or a file, all
or nothing. Source and date are required; every card needs `id` and `name`. A card asking to be verified
with rule data the engine does not understand is stored as descriptive, with the reasons. A plain
description never replaces verified rules. There is **no import screen**: call it from Python, or run the
importer below.

## Card importer

`python scripts/future_sight_import.py [--db PATH]`, run by hand; nothing in Lumi runs it. It asks once
for each of these, a second apart, with the User-Agent `card-importer/1.0` and no personal data. Both are
third parties, not Konami.

- `https://db.ygoprodeck.com/api/v7/cardinfo.php?misc=yes`: cards, formats, Konami ids, OCG and TCG
  release dates and ban status.
- `https://dawnbrandbots.github.io/yaml-yugi-limit-regulation/master-duel/current.vector.json`: the dated
  Master Duel list, by Konami id.

`--cards-file FILE --banlist-file FILE` import saved copies of the two replies instead. A failed or
unexpected reply imports nothing, so the last import stays.

- Every card is **descriptive**. A card already verified in the database is kept and only gets details.
- A card keeps the id it already has. One named like a built-in or verified card gets that id (the site's
  "Maliss <P> ..." is matched to "Maliss ..."). New cards get `card_<name>`.
- Skill cards and tokens are skipped. Pictures, printings and prices are not stored.
- There is no Master Duel release date in either source, so `md_date` stays empty.
- Lists: see [MASTER_DUEL_BANLIST.md](MASTER_DUEL_BANLIST.md#imported-lists).

`--masterduelmeta` imports card statuses from `https://www.masterduelmeta.com/api/v1/cards` instead, in
pages of 3,000. It adds no availability information.

## Card and effect fields

The accepted keys, triggers, conditions, costs and actions are listed in
[ARCHITECTURE.md](ARCHITECTURE.md#card-data) and at the top of `rules.py`; anything else makes the card
unsupported. A `text` field is allowed for local data. The built-in definitions have none.

"verified" means the engine may execute the data. It does not mean the card was checked in the game:
`confirmed_in_game` and `unmodelled` are notes about that.

Speed note: the database is checked once, then kept until its file or the day changes. The figures in
[PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md) are from version 1, which loaded every card.
