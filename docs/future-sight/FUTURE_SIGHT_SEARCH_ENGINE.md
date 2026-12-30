# Search engine

`solver.py`: anytime best-first search over legal plays, with a transposition table.

## Limits

| Setting | Value |
|---|---|
| Deadline | 1.7 s (`DEADLINE_S`); in the helper 1.2 s for the lines and 0.4 s for the retry |
| Steps in a line | 20 |
| Positions | 50,000 |
| Choices per effect or summon | 64 |

The deadline is checked after each position, so it is cooperative: one very wide step could overrun it.
The slowest seen in the benchmark was 1.71 s.

## Ranking

A board score: the weights of met goals (`maliss.GOALS`: a preference), plus monsters on the field, plus
a little per card in hand. **It is not a win probability**, and the best line is the best one found, not
the best possible.

## Result

Up to 3 lines (the helper asks for 2), each with its steps, text, score, resulting state and limits
(unsupported cards, unmodelled effects, assumed deck contents, unknown cards, early stop). `stopped` is
"complete", "deadline", "nodes", "depth" or "choices". Nothing is returned if no line beats the start.

In 30 made-up positions, 18 used the whole deadline. Stopping at 0.5 s gave the same best score (or the
same "no line") in 20 to 21 of the 30: see [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md).
