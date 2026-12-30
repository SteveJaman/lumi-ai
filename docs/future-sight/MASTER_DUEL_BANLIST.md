# Banlist data

**Status: UNVERIFIED.** No Konami notice was read. It is reconstructed from masterduelmeta card statuses
(method and caveats: [MALISS_KNOWLEDGE.md](MALISS_KNOWLEDGE.md), section 4). Retrieved 29 Dec 2026.

File: `modules/master_duel/archetypes/maliss/banlist.json`. It covers **only the cards defined in the
Maliss data**, not the whole game. A card from outside it is reported as unknown by validation.

## Lists

| Limit | Effective 2026-12-04 | Change effective 2027-01-08 |
|---|---|---|
| Forbidden | Maliss Red Ransom | none |
| Limited | Maliss White Rabbit, Dormouse, Chessy Cat, Maliss in Underground, Maxx "C", Gold Sarcophagus, Allure of Darkness, Bystial Magnamhut, Crossout Designator, Perfectron Hydradrive Dragon, Radiant Typhoon Vision, Reinforcement of the Army | none |
| Semi-Limited | Droll & Lock Bird, Radiant Typhoon Chant, Radiant Typhoon Eldam | Eldam becomes unlimited |

## How it is applied

- `formats.banlist_for` takes the latest list in effect on the day. With none, validation **fails**
  ("limits not checked"); it never passes by default.
- A local database (`data/master_duel/knowledge.db`) may add lists; one with the same effective date
  replaces the built-in one.
- While the source says UNVERIFIED, the turn notes say the banlist is unverified.
- Nothing updates the list by itself.

## Imported lists

`scripts/future_sight_import.py` ([how](CARD_KNOWLEDGE_SCHEMA.md#card-importer-masterduelmetacom)) adds a list
for the whole game from masterduelmeta's card statuses. It takes effect on the day you fetched it, and its
source says UNVERIFIED third party.

- **The site shows announced changes before they take effect.** On 29 Dec 2026 its statuses were already the
  2027-01-08 list: 113 Forbidden, 80 Limited, 18 Semi-Limited. So until 8 Jan it lets you run 3 copies of
  Radiant Typhoon Eldam, which is still Semi-Limited (the only difference among the built-in cards). The same
  announcement changes cards outside the built-in data (section 4 of [MALISS_KNOWLEDGE.md](MALISS_KNOWLEDGE.md)).
- **A later built-in list wins over an earlier import.** From 2027-01-08 the built-in Maliss-only list is the
  newer one, and cards outside it are treated as unrestricted. Run the importer again on or after that day.
