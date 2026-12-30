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
