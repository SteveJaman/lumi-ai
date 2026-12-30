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
  label. Windows OCR reports no confidence, so there is no score.
- Art: at most 24 of 256 hash bits and a close colour grid, with no other card nearly as close.
- State: recognised cards are "seen". Nothing unrecognised or face-down is ever added. A card leaves
  a zone only when the zone is recognised as empty or as another card. A zone that changed into
  something unrecognised keeps its card as "inferred" and is listed in `Reconciler.uncertain`;
  callers must not solve from the state while that set is non-empty. A zone never taught and holding no
  card is unseen (`Observation.untaught`): it is not listed, and nothing is added for it.
- A phase earlier than the last one observed starts a new turn. A turn that passes entirely between
  two looks at the same or a later phase is missed (once-per-turn stays used).

## Learning art

Fingerprints are numbers only, in `data/master_duel/fingerprints.json` (gitignored), per screen place:

- Detail panel: learned by itself when the name matches at 0.95 or better beside still art. It then
  names the inspected card when the name can't be read.
- Field zones: only from you, on the page's Field card: `watcher.teach(zone, card_id)`, and `watcher.teach(zone)` for "this is what
  empty looks like". Until taught, a zone is never recognised. Detail art is not used for zones: the
  field draws cards differently.

`Fingerprints().forget()` erases them.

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

## Not verified, and limits

- Region defaults were measured at 1920x1080 on one duel field. If they are off elsewhere, put your own in
  `data/master_duel/regions.json` (`{"name": [x, y, w, h]}`). There is no calibration screen.
- `PrintWindow`, the window title and class, and the game's fonts worked in that one duel. Not tried:
  exclusive fullscreen (it may give no picture), a single-digit "0" LP, and ultrawide layouts.
- Animated or foil art never holds still, so it is not read. Animations over a taught zone make it uncertain.
- Not read: hand, deck, graveyard, banished, Extra Monster Zones, attack or defence position
  (a rotated card needs its own teaching), turn owner, chain prompts.
- A card placed by the reconciler is not removed from the hand or deck entries already in the state.
- English names and phase labels only.
