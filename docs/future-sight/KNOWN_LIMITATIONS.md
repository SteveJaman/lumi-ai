# Known limitations

## Faults that matter first

1. **The board is read only where you taught it.** On the page's Field card you say what each of the 22
   zones shows. A card is learned per zone, so the same card in another zone must be taught again. Zones
   not known are taken as empty, and the answer says how many are known. A taught zone that shows something
   new stops all lines until you teach it, and so does an empty zone the game lights up. Tried on drawn
   pictures and on saved pictures of one real duel, not yet live.
2. **The duel log is only partly used**: when you ask for it to be read, your Normal Summon, Special Summons,
   once-per-turn effects and locks from this turn count in the search. A line doesn't say which effect was used,
   so all of a card's once-per-turn effects count as used. Chains, costs, negations and card movement are not
   rebuilt from it, and the Graveyard and banished cards are still noted by hand. The reader reads only the lines
   in view (no scrolling), and was built from one picture of one log; other action words have not been seen.
3. **OCR can be wrong or blank** on small text: LP is now read twice and left out when the
   readings differ, so it can be missing. Short phase labels were not read in drawn pictures.

## Checked on the real game, and what that leaves

29 Dec 2026, one Solo duel, Turn 1, Main Phase 1, 1920x1080, one duel field: window found, both LP and
the phase read, a hovered card's name read ([VALIDATION_REPORT.md](VALIDATION_REPORT.md)).

The same day a three-turn Solo duel was played by hand control to learn the screens, and 149 small
pictures of it were run through the reader afterwards. The fixes from it have not run live.

Never checked: other resolutions and fields, a damaging attack, replays, card rules, lines
played out in the game, the banlist, frame rate, and the Island menu on screen.

## Coverage

- One archetype (Maliss). 6 cards supported, 23 partial, 40 unsupported; every hand trap is unsupported as
  your own card. The opponent's are modelled from paraphrases: a trap you name in a question is played on the
  best line, at the step for the card you named or else the first it can answer. It is not the best moment they
  could choose, and no rule of it was confirmed in the game.
- No opponent turn or prediction, no battles between monsters (only direct damage), no Fusion, Ritual or
  Pendulum, no missed timing.
- Hand, deck, and the Graveyard and banished lists are not read from the screen. What you note there is
  used until a reset, a deck change or switching off; it is not updated when a card leaves in the game.
  Only your own lists can be noted.
- The Extra Monster Zone boxes come from two saved pictures of one field (one monster on the left, the
  right bare) and have not run live. How the opponent's monster looks there was never seen.
- English names and phase labels only. No screen to calibrate regions or import a card database
  (the importer is a script you run).

## Speed

Replan uses up to 1.8 s (target 500 ms). Lookup with a full database now takes 1.3 ms (it was 55 to 66 ms).
The first look takes 420 to 510 ms (target 200 ms). See [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md).

## Judgement

The score is a preference for certain boards, not a chance of winning. Lines from a stopped search may
not be the best. Lumi's and Lux's replies are checked for card names, order, summon types and whether the line
stops, not every verb; a reply that fails the check is replaced by the worked-out text, which reads stiffly.
Deck screenshot import was verified on drawn pictures only.
