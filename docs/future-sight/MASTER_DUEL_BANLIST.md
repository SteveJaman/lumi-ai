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

`scripts/future_sight_import.py` ([how](CARD_KNOWLEDGE_SCHEMA.md#card-importer)) stores lists for the whole
game. Older and announced lists are kept: a later import replaces only a list of the same format and date.

- **Master Duel:** the yaml-yugi list, effective on the date it gives, marked UNVERIFIED third party. Each
  built-in list dated after it is stored too, as that list with the built-in limits for the built-in cards.
- **OCG and TCG:** from YGOPRODeck's ban status. It gives no date, so the list is dated the day fetched.
- A masterduelmeta list imported earlier with a later date still wins from that date; the importer says so.

With `--masterduelmeta`, the Master Duel list comes from masterduelmeta's card statuses instead. It takes
effect on the day you fetched it, and its source says UNVERIFIED third party.

- **The site shows announced changes before they take effect.** On 29 Dec 2026 its statuses were already the
  2027-01-08 list. So the list for the day you fetch takes, for each built-in card, the **stricter** of the
  site's limit and the built-in one in effect (Radiant Typhoon Eldam stays Semi-Limited until 8 Jan).
- **Cards outside the built-in data still get the site's early status** (section 4 of
  [MALISS_KNOWLEDGE.md](MALISS_KNOWLEDGE.md) lists the announced changes). Nothing corrects those.
- **Each built-in list dated after that day is stored too**, as the site's list with the built-in limits for the
  built-in cards. Otherwise the Maliss-only list for 2027-01-08 would take over and leave other cards
  unrestricted.
- The stricter rule also holds on a later run: if the site lifts a limit before the built-in data says so, the
  built-in limit stays until `banlist.json` is updated.
