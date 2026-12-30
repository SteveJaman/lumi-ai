# Known limitations

## Faults that matter first

1. **Watching a game window stops all lines.** Zone art is never taught by the app, so every zone reads as
   "changed, not recognised" and no line is worked out. Reproduced with a drawn picture. Without a window
   (hand and deck only) lines work.
2. **No way to report what happened**: a response, a play made, the field or the Graveyard.
3. **OCR can be wrong or blank** on small text: a wrong LP was accepted and short phase labels were not
   read in drawn pictures.

## Never checked

The real game in any way: capture, layout, fonts, rules, lines, banlist, frame rate.

## Coverage

- One archetype (Maliss). 6 cards supported, 23 partial, 40 unsupported; every hand trap is unsupported.
- No opponent turn or prediction, no battle, no Fusion, Ritual or Pendulum, no missed timing.
- Hand, deck, Graveyard, banished and Extra Monster Zones are not read from the screen.
- English names and phase labels only. No screen to calibrate regions or import a card database.

## Speed

Replan uses up to 1.7 s (target 500 ms). Lookup with a full database takes about 55 ms (target 10 ms).
The first look takes about 420 ms (target 200 ms). See [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md).

## Judgement

The score is a preference for certain boards, not a chance of winning. Lines from a stopped search may
not be the best. Lumi's wording of the facts was not tested with a model.
