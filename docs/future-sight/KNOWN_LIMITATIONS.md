# Known limitations

## Faults that matter first

1. **The board is not read.** The app never teaches zone art, so every zone is unseen: lines are worked
   out from your hand and deck as if the field were empty, and the answer says the board was not read.
   With only some zones taught, the untaught ones are also taken as empty. A taught zone that then shows
   something unrecognised still stops all lines.
2. **No way to report what happened**: a response, a play made, the field or the Graveyard.
3. **OCR can be wrong or blank** on small text: a wrong LP was accepted and short phase labels were not
   read in drawn pictures.

## Checked on the real game once, and what that leaves

29 Dec 2026, one Solo duel, Turn 1, Main Phase 1, 1920x1080, one duel field: window found, both LP and
the phase read, a hovered card's name read ([VALIDATION_REPORT.md](VALIDATION_REPORT.md)).

Never checked: other resolutions and fields, other phases, LP that changes, replays, card rules, lines
played out in the game, the banlist, frame rate, and the Island menu on screen.

## Coverage

- One archetype (Maliss). 6 cards supported, 23 partial, 40 unsupported; every hand trap is unsupported.
- No opponent turn or prediction, no battle, no Fusion, Ritual or Pendulum, no missed timing.
- Hand, deck, Graveyard, banished and Extra Monster Zones are not read from the screen.
- English names and phase labels only. No screen to calibrate regions or import a card database
  (the importer is a script you run).

## Speed

Replan uses up to 1.8 s (target 500 ms). Lookup with a full database takes 55 to 66 ms (target 10 ms).
The first look takes 420 to 500 ms (target 200 ms). See [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md).

## Judgement

The score is a preference for certain boards, not a chance of winning. Lines from a stopped search may
not be the best. Lumi's wording of the facts was not tested with a model.
