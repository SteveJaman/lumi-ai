# Future Sight: visual recognition

`modules/master_duel/perception/` turns pictures of the Master Duel window into observed values. Off
by default, run only by the Master Duel helper (`modules/master_duel_app.py`), checked against
the real game **once**, on one duel field at 1920x1080.

## What it does and never does

- Reads one window's own client area with `PrintWindow` (window title `masterduel`, class
  `UnityWndClass`, both exact). Nothing lying over the game is in the picture. There is no
  screen-grab (`mss`) fallback, on purpose.
- No clicks, keys, memory reading, packets or game files. No picture is written to disk or sent
  anywhere. Text that matches nothing is dropped, not logged.
- Konami's terms name no rule on screen capture and give no permission either (see PROGRESS.md).
  Live competitive assistance stays disabled; this is for replays and permitted practice.

## Use

```python
watcher = Watcher(db.cards(), enabled=True)     # disabled by default
reconciler = Reconciler(GameState())
seen = watcher.step()                           # None: disabled or no window
if seen:
    reconciler.apply(seen)
```

The caller sets the pace; there is no thread or timer. Disabled: no window search, picture, OCR
process or fingerprint file.

| File | Job |
|---|---|
| `capture.py` | Find the window, take its picture |
| `regions.py` | Regions as fractions of the centred 16:9 picture |
| `ocr.py` | `read(image)` and `close()`; the Windows built-in OCR in one long-lived PowerShell worker |
| `recognize.py` | Tolerant change check, LP and phase text, card name matching, art fingerprints |
| `watcher.py` | Read only regions that changed and then held still for one more look |
| `reconcile.py` | Put observations into a `GameState` |

## Confidence

- Card name: exact after normalising (1.0), or similarity at least 0.88 and 0.04 ahead of the next
  card. Two cards with one name, or a close pair, give no answer. Matching is only as good as the
  knowledge DB: a card missing from it can be taken for a very similar one.
- LP and phase: accepted only when the whole text is a number (up to 5 digits) or a known phase
  label. Windows OCR reports no confidence, so there is no score. LP must also read the same from a
  second, enlarged grey copy, and 0 is never believed; after three tries it is reported as not read.
- Field in plain view (`recognize.board_showing`): both LP boxes must show bright digits on a background
  that isn't dark. Behind menus, dimmed screens, full-screen animations and the end of a duel they don't,
  and then nothing is read, taught or removed (`Observation(board=False)`).
- Turn owner (`recognize.turn_of`): the colour of the phase button, blue yours and red theirs, the same in
  two looks running. A line asked for in the opponent's turn says it is for your own Main Phase.
- A zone's own lesson: at most 24 of 256 hash bits and a close colour grid, with no other card nearly as
  close. Card art in any zone: see below.
- State: recognised cards are "seen". Nothing unrecognised or face-down is ever added. A card leaves
  a zone only when the zone is recognised as empty or as another card. A zone that changed into
  something unrecognised keeps its card as "inferred" and is listed in `Reconciler.uncertain`;
  callers must not solve from the state while that set is non-empty. A zone never taught and holding no
  card is unseen (`Observation.untaught`): it is not listed, and nothing is added for it.
- A change of turn owner starts a new turn. Only while the owner has never been read does a phase earlier
  than the last one do so.

## Learning art

Fingerprints are numbers only, in `data/master_duel/fingerprints.json` (gitignored).

**Card art, learned once, used in every zone** (the `art` rows: an 8x8 colour grid per lesson):

- By itself from the detail panel: click a card so its details show, then read the screen. It is learned
  when the name matches at 0.95 or better beside still art, and zones that were unknown are read again.
- From a zone you teach: the middle of the card is added too, so the other zones know it.
- A zone is searched with 30% of its width added on each side, at five art sizes, 25 places and four
  quarter turns, so Defense position, the opponent's side and small cards need no lesson of their own.
  Brightness and even tints are taken out before comparing.
- A card needs a likeness of 0.78 and a lead of 0.08 over the next card (0.04 over a card that is not in
  your deck, for your own zones). Otherwise it stays unknown. In an Extra Monster Zone only art from the
  detail panel tells the owner (upright yours, upside down theirs); sideways or zone-taught art is unknown.
- Art is refused when blank, like a card back, or too like another card's.

**Per zone**, as before and looked at first: `watcher.teach(zone, card_id)` for a look art can't cover (a
Set card), and `watcher.teach(zone)` for "this is what empty looks like". Don't teach a zone while a menu
or prompt covers it. "Forget zone" also forgets the art that zone's lessons added;
`Fingerprints().forget()` erases everything.

## Measured (29 Dec 2026, this PC, synthetic pictures)

| Step | Time |
|---|---|
| Picture of a 1280x720 window (a test window, not the game) | 17 ms |
| Crop and hash one zone / all 25 regions | 0.1 ms / 2.6 ms |
| Fingerprint match against 200 prints | 0.3 ms |
| Fuzzy name match against 13,000 made-up names | 1 ms |
| OCR, first read (starts the worker) | 0.4 s |
| OCR of a changed name / LP region | 14 ms / 5 ms |

So a look where nothing changed costs about 20 ms, and a changed region adds under 15 ms.

## Measured: art across zones (30 Dec 2026)

One saved 1920x1080 game picture with five different card arts. Each real card picture was pasted, resized
and turned, on real zones of that picture; other known cards in the "60 others" runs were random colour
patterns, which are easier to tell apart than real art.

| Case | Right | Unknown | Wrong |
|---|---|---|---|
| Art from large pictures, small cards (5 or 65 known) | 100 of 100 | 0 | 0 |
| Art from small log pictures, large cards | 58 of 80 | 22 | 0 |
| The shown card not among the known ones | - | 180 of 180 | 0 |
| No known card there (empty zones and other scenery, 205 known) | - | 123 of 123 | 0 |

The unknowns are mostly hand cards cut off by the screen edge and by the next card. The best wrong likeness
seen was 0.70. A look costs about 50 ms per unrecognised zone with 5 cards known and 130 ms with 65, so a
first read of a full field with a deck learned can take about 3 s.

## Not verified, and limits

- Art matching has not been run live. No saved picture shows the detail panel, a Defense position card or
  an opponent's face-up card: turned cards were made by turning pictures.
- A custom card sleeve is not recognised as a card back. Teaching a Set card with one in a zone adds the
  sleeve as that card's art; "Forget zone" removes it.
- Without an "empty" lesson a card that leaves a zone stays listed as changed ("Teach empty field" at the
  start of a duel covers every zone).
- Two cards with near-identical art (alternate versions of different names) stay unknown.
- The hand is not a region, so hand cards are not read.

- Region defaults were measured at 1920x1080 on one duel field. If they are off elsewhere, put your own in
  `data/master_duel/regions.json` (`{"name": [x, y, w, h]}`). There is no calibration screen.
- `PrintWindow`, the window title and class, and the game's fonts worked in that one duel. Not tried:
  exclusive fullscreen (it may give no picture), a single-digit "0" LP, and ultrawide layouts.
- Animated or foil art never holds still, so it is not read. Animations over a taught zone make it uncertain.
- Extra Monster Zones (`emz:x:0` left, `emz:x:1` right) are taught like other zones; a lesson for the
  opponent's card is stored as `<card>@theirs`, which is how the owner is told. Their boxes were measured
  on two saved 1280x720 pictures of one field, not live.
- The duel log (`duel_log.py`), only on request: the panel is read line by line with places. "Turn N" and
  "... Phase" lines, then each heading (card name or "Draw") with the action words beside its picture. Blue
  blocks are yours, red the opponent's. No open log is assumed without a turn, phase, "Draw" or known card.
- Not read: hand, deck, the Graveyard and banished lists, attack or defence position (a turned card is
  named, but its position is not recorded), chain prompts.
- An empty zone the game lights up (a column highlight, a legal choice) shows as not recognised.
- A card placed by the reconciler is not removed from the hand or deck entries already in the state.
- English names and phase labels only.
