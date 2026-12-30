# Performance report

29 Dec 2026, this PC (Windows 11, Intel family 6 model 165, Python 3.11.15), CPU only.
`python scripts/future_sight_bench.py --json out.json` (about 70 s, `--runs` 30). **Synthetic data:**
drawn 1280x720 pictures, made-up card names, boards built from the rule data. No game, screen capture,
model or graphics card. Other work on the PC was not controlled.

| Metric | Measured (P95) | Target | Result |
|---|---|---|---|
| RAM added, including the OCR process | 166 to 168 MB | 250 MB | met |
| Workers when off (threads and processes) | 0 | 0 | met |
| Cached lookup, built-in cards | 1.5 ms | 10 ms | met |
| Cached lookup, 13,000-card database | 55 to 57 ms | 10 ms | **missed** |
| Recognition per changed region | 21 ms | 200 ms | met |
| First look after starting (starts OCR, reads all) | 421 to 423 ms | 200 ms | **missed**, once per start |
| State update (20 zones and rebuild) | 1.2 ms | 50 ms | met |
| Replan | 1708 to 1711 ms | 500 ms | **missed** |
| Hard deadline, slowest of all | 1.71 s | 2 s | met in these samples |
| Frame rate loss | not measured | | unmeasured |

Second run the same evening, after the screen-reading fix and with Master Duel open: RAM 207 MB, cached
lookup 2.3 ms, 13,000 cards 66 ms (**missed**), changed region 33 ms, first look 502 ms (**missed**), state
update 1.5 ms, replan 1735 ms (**missed**), slowest answer 1.77 s. The game was using the processor, so the
two runs do not show whether the fix itself made anything slower.

Third run, after keeping the card database loaded: 13,000 cards 1.3 ms (**now met**), built-in cards 1.4 ms,
RAM 208 MB, changed region 31 ms, state update 1.6 ms, first look 506 ms (**missed**), replan 1714 ms
(**missed**), slowest answer 1.73 s.

## Search speed, 30 Dec

The search now checks each card's rule data once per search when it looks for effects, and stops at the
first effect that can answer a chain. One benchmark run before and one after, same PC:

| Measure | Before | After |
|---|---|---|
| Replan P95 (deadline 1.7 s) | 1712 ms | 1717 ms (**missed**) |
| First look | 531 ms | 523 ms (**missed**, not worked on) |
| Same 27,347 positions, 30 boards, no deadline | 35.7 s | 22.3 s |
| Median positions searched by the 18 boards that hit 1.7 s | 1283 | 2196 |

With the same position budget the lines, scores and limits are identical to before on those 30 boards. The
replan time does not move because those 18 boards still use the whole deadline; they search further in it,
so their lines can differ from before. The 0.5 s deadline now matches the 1.7 s best score on 20 of 30
(before: 22 of 30), against a deeper 1.7 s search, so the deadline was not lowered.

Not done: `rules.supported` still validates rule data on every other call. Caching it too (tried in a
scratch run, not in the code) gave the same lines, 14.9 s and 3105 positions. That is still short of
searching at 0.5 s what 1.7 s searched before this change.

## Cached rule checks, 30 Dec

This is the "not done" item above, now in the code: rule data is checked once per search, and a position's
key no longer rescans every card for Xyz materials. Before (`e2aebe1`) and after, same PC, same 30 boards:

| Measure | Before | After |
|---|---|---|
| 2000 positions at most per board (36,347 in all) | 22.3 s | 12.8 s |
| Median positions searched by the 18 boards that hit 1.7 s | 2875 | 5002 |
| Replan P95 (deadline 1.7 s) | 1722 ms | 1720 ms (**missed**) |
| Slowest answer | 1.72 s | 1.73 s |
| 0.5 s deadline matches the 1.7 s best score | 20 of 30 | 23 of 30 |
| Peak RAM during one search (total added) | 72 MB (173 MB) | 107 MB (208 MB) |

The deadline boards still use all the time, so replan does not move; they search further in it, which also
takes more memory. The rules changed too (hand traps), so scores are not a like-for-like comparison.

`analyse` with one hand trap, 60 runs on those boards (29 recoveries): main search P95 1.70 s (target 2 s),
recovery P95 0.45 s (target 0.5 s), the whole call P95 2.2 s.

## Detail

- RAM: import 7 MB, watching 44 MB, peak during one search 66 to 69 MB, OCR PowerShell process 99 MB.
  The baseline is Python with Lumi's own settings modules; Pillow and pywin32 are counted as new.
- Workers: 0 before switching on and after off; 1 thread while watching; it stops in about 3 ms.
- Replan: median 1.70 s; 18 of 30 positions run into the 1.7 s deadline. With a 0.5 s deadline the P95 is
  498 ms and the best score is unchanged in 20 to 21 of 30, so meeting the target costs quality.
- A whole uncached answer (lines and the negated retry): median 1.2 s, P95 1.6 s. The turn waits for it.
- The 13,000-card cost was reloading and checking the database on every question. It is now read once and
  again only when the file or the day changes; the first question after that still pays it.
- The original helper looked once a second. The integration now reads two frames 120 ms apart on request.
  See the [handoff](HANDOFF.md) for measurements with the corrected benchmark fixture.
- One earlier measurement on the same day (a test window): capture 17 ms
  ([VISUAL_RECOGNITION.md](VISUAL_RECOGNITION.md)). This benchmark does not capture.

Speed says nothing about correctness: see [VALIDATION_REPORT.md](VALIDATION_REPORT.md).
