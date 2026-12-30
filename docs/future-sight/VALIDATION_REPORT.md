# Validation report

29 Dec 2026. `pytest tests/test_master_duel_*.py`: **91 passed**, none failed or skipped, on this PC.
The full Lumi suite was not run for this report.

| File | Tests | Shows |
|---|---|---|
| `test_master_duel_rules.py` | 12 | Summons, chains, negation and once-per-turn, database, deck validation |
| `test_master_duel_legality.py` | 26 | Plays the engine must not offer; honest search limits |
| `test_master_duel_solver.py` | 4 | Line, interruption, new line; deadline; inputs unchanged |
| `test_master_duel_maliss.py` | 14 | A reported 29-step line replays; Veiler, Impermanence, Ash, Droll, Nibiru; inside 2 s |
| `test_master_duel_perception.py` | 19 | Regions, matching, reconciliation; Windows OCR and window capture on test pictures |
| `test_master_duel_app.py` | 16 | Off by default, no worker, live refused, silent unless the host asks, web and Island gates |

## Recognition on drawn pictures (benchmark, default Pillow font, 720p)

| Region | Read correctly |
|---|---|
| Card name | 30 of 30 |
| Zone art, taught from the same picture | 30 of 30 |
| LP | 24 of 30. Some gave nothing; in a separate check 7500 was read as **7600** and 7100 as 700 |
| Phase, short labels "DP"/"BP" | **0 of 30** (nothing returned) |

A wrong LP is accepted, since Windows OCR gives no confidence. These show the OCR path is weak for small
text; they do not tell how it does with the game's font.

Also reproduced: with a window found and no zone art taught, all 20 zones are marked uncertain and
**no line is worked out**. No test covers this yet.

## Not validated

Anything on the real game: capture, window title, screen positions, fonts, card rules, the replayed line,
the banlist, the answers Lumi and Lux actually word from the notes, the web page and Island in use, and
frame rate.
