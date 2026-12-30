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
