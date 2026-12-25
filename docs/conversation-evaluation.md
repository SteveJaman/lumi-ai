# How well do Lumi and Lux talk?

Measured on 23 December 2026 on the PC Lumi runs on (RTX 2080 Ti, 11 GB) with VTube Studio open and using most of the
graphics card. That's how she's really used, and it slows the model: a line takes about 2 to 3 seconds to write.

## The hour

`python scripts/duo_eval.py --minutes 60` runs the real engine and `qwen3:8b`. The voice, the host and the things on screen
are stand-ins, so no memory, chat or setting of yours is used. The host says something 17 times and talks over them 7 times.

| | v1.9, one hour | v1.8, one short talk |
|---|---|---|
| Lines | 321 (Lumi 160, Lux 161) | 36 |
| Who speaks | not fixed: the same sister carried on 12 times | strict turns |
| Gap between them | 1.1 s typical, 4.5 s or less nine times in ten, 25.9 s at worst | not measured |
| The same line twice | never | - |
| Lines sharing five words in a row with an earlier one | 51 (16%) | - |
| Subjects | 43 | stuck on one |
| Different words in 1,200, start to end of the hour | 0.35, 0.35, 0.33, 0.30, 0.34, 0.32 | - |
| Drafts sent back before being spoken | 225 | none |

The talk didn't run down, loop or stop. After the host spoke, the next line came in 5 seconds typically and 13 at most.
Reading them by hand, about 12 of the 17 clearly answered the host; the others were vague or still about the old subject.

## 30 minutes, before and after

Measured on 25 December 2026 on the same PC with `python scripts/duo_eval.py --minutes 30`: the real engine and
`qwen3:8b`, with a stand-in voice, host and screen events. "Before" is 1.10.1 without the fixes, "after" is with them.
Both talks were run through the same repeat checker.

| | Before | After |
|---|---|---|
| Lines | 45 | 171 |
| Longest silence | 203.1 s | 12.2 s |
| Line to line, median | 11.5 s | 10.3 s |
| Line to line, nine in ten within | 171.7 s | 15.4 s |
| Gaps over 60 s | 7 | 0 |
| The same line twice | 0 | 0 |
| Lines making an earlier point again | 6 (13%) | 10 (6%) |
| Made-up claims about the other sister | 2 | 0 |
| Lines sharing five words in a row with an earlier one | 2 | 27 (16%, the same share as the v1.9 hour) |
| Model calls | 84 | 411 |

The silences had two causes. Nine drafts sent back in a row ended a talk for good, and a song that nobody had an answer
for kept forcing the same reaction. Now a talk you asked for takes a 20 s break and changes subject, and the event is
let go.

## What reads well

- They sound different. Lux bets, boasts and changes the rules. Lumi is drier and more likely to give in.
- "The villain's just a boss in disguise, but what if they're also the hero's dad?" "That's not depth, that's just a
  family tree with more legs than it needs."
- Things on screen come up naturally: a diamond in Minecraft became a joke about cards.

## What doesn't

- An 8B model says odd things ("wool cities" that melt) and sometimes answers beside the point.
- "You're the one who..." came up 16 times in the hour, and one host request to change the subject was answered once and
  dropped. Both were fixed afterwards and checked in a short talk and with tests, not with another full hour.
- They can claim small things about each other that never happened. There were none in the 30 minutes after the fixes,
  but the check only compares words, so some can still pass.
- They still go back to a point. "The lights stay on even when the place is empty, like it's waiting for someone..."
  came twice, two lines apart, with a different ending: a line is sent back once or twice, not forever.
- Phrases get reused: 16% of lines shared five words in a row with an earlier one.
- Now and then one takes a game event as her own doing.

## One sister at a time

`python scripts/perf_bench.py talk --models qwen3:8b` holds scripted chats with Lumi alone and with Lux alone, and grades them:
36 of 39 (conversation 11/11, persona 7/8, memory 8/9, honesty 2/3, reasoning 6/6, explaining 2/2). The honesty miss: asked what
you had for lunch, she made something up instead of saying she didn't know.

## Checked by tests

| | Tests |
|---|---|
| Private memories stay private | `tests/test_memory_namespaces.py` |
| Interrupting, and forgetting what wasn't heard | `tests/test_heard.py`, `tests/test_duo_stream.py` |
| Who speaks, joining in, repeats, ending | `tests/test_director.py`, `tests/test_duo_stream.py` |
| What they see, and never making it up | `tests/test_perception.py` |
| The same point again, claims about her sister, a talk going dry | `tests/test_duo.py` |

## Not measured

- Real speech in a room: these talks used a stand-in voice with real timing, not Fish Audio or a microphone.
- Whether people find them funny. Nobody but the author of the test read the hour.
- Neuro-sama. No recording was compared, so there is no claim to match or beat her. See [neuro-research.md](neuro-research.md).
