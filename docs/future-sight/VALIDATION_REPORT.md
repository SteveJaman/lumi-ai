# Validation report

30 Dec 2026. `pytest tests/test_master_duel_*.py`: **134 passed**, none failed or skipped, on this PC.
The duel log reader also read one saved 1920x1080 picture of an open log in full, the same when the picture
was resized to 1280x720 and 2560x1440 (turn, three phases, two Draw blocks and whose, one Special Summon).
The full Lumi suite was not run for this report.

| File | Tests | Shows |
|---|---|---|
| `test_master_duel_rules.py` | 12 | Summons, chains, negation and once-per-turn, database, deck validation |
| `test_master_duel_legality.py` | 26 | Plays the engine must not offer; honest search limits |
| `test_master_duel_solver.py` | 4 | Line, interruption, new line; deadline; inputs unchanged |
| `test_master_duel_maliss.py` | 14 | A reported 29-step line replays; Veiler, Impermanence, Ash, Droll, Nibiru; inside 2 s |
| `test_master_duel_perception.py` | 38 | Regions, matching, reconciliation, Extra Monster Zones and their owner, covered field, LP read twice, turn colour; Windows OCR and window capture on test pictures |
| `test_master_duel_app.py` | 31 | Teaching and forgetting zones, noted Graveyard and banished cards, card data read once, off by default, no worker, live refused, silent unless the host asks, untaught zones do not block, web and Island gates |
| `test_master_duel_import.py` | 9 | Card database import |

## Recognition on drawn pictures (benchmark, default Pillow font, 720p)

| Region | Read correctly |
|---|---|
| Card name | 30 of 30 |
| Zone art, taught from the same picture | 30 of 30 |
| LP | 24 of 30. Some gave nothing; in a separate check 7500 was read as **7600** and 7100 as 700 |
| Phase, short labels "DP"/"BP" | **0 of 30** (nothing returned) |

This table is from before LP was read twice; a wrong LP was accepted then. These show the OCR path is weak for small
text; they do not tell how it does with the game's font.

With a drawn window and no zone art taught, no zone is marked uncertain, a line is worked out and the
answer says the board was not read. A taught zone that then shows something unrecognised still stops lines.

## On the real game (29 Dec 2026)

One Solo duel against the computer, Turn 1, Main Phase 1, 1920x1080. Lumi only looked: no click or key
went to the game.

- The first try read nothing: the estimated screen boxes were wrong, and the game's constant shimmer
  defeated the exact change check. Boxes were measured and the check made tolerant.
- After that: window found, LP 8000 and 8000, phase Main 1, about 2 s after switching on. A hovered
  card's name was read.
- 20 zones taught as empty (in memory, by the test) all matched, with no wrong result in 18 more looks.
- Off by default; replay or practice must be chosen first; "live" and "ranked" refused; silent in ordinary
  chat; Lumi's notes held lines and recovery, Lux's held risks; off stopped the worker.
- "What line should I play?" and a ranked question were not recognised at first; both are now, with tests.
- The web page ran against the game in a throwaway server: switch, modes, deck, hand, off, 390 px width.
  A list with an unknown card is saved but fails validation and names the card.
- Cost: 3.6% of one core while watching. The game's own CPU use did not change in short samples.

## Saved pictures of a second duel (29 Dec 2026)

A Solo duel of three turns, played through Claude's computer use to learn the screens (Lumi itself never
clicks). 149 pictures were run through the real watcher offline, four looks each:

- Before the fixes LP 5100 was read as 6100 in 12 pictures and as 0 in some, a monster's ATK/DEF label
  reached into the opponent's Spell & Trap boxes, and two covered pictures showed zones as empty.
- After: LP was only ever 8000, 7700, 5100 (all true) or not read. 5100 was often not read at this size.
- The 15 pictures judged covered were menus, dimmed screens, animations and the end of the duel.
- The turn changed at the two right pictures and nowhere else.
- Three opponent zones stayed not recognised: one held a card, two were empty but lit up by the game.

These pictures were also used to choose the thresholds, so this is not an independent test. They show
card art and are not committed.

## Not validated

The fixes above in the live game, other resolutions and duel fields, replays, card rules, a line played out in the game, the
banlist, the answers Lumi and Lux actually word from the notes (no model was run), the Island on screen,
and frame rate.
