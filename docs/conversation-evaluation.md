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

## What reads well

- They sound different. Lux bets, boasts and changes the rules. Lumi is drier and more likely to give in.
- "The villain's just a boss in disguise, but what if they're also the hero's dad?" "That's not depth, that's just a
  family tree with more legs than it needs."
- Things on screen come up naturally: a diamond in Minecraft became a joke about cards.

## What doesn't

- An 8B model says odd things ("wool cities" that melt) and sometimes answers beside the point.
- "You're the one who..." came up 16 times in the hour, and one host request to change the subject was answered once and
  dropped. Both were fixed afterwards and checked in a short talk and with tests, not with another full hour.
- They sometimes claim small things about each other that never happened. The check catches many (12 drafts), not all.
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

## Not measured

- Real speech in a room: the hour used a stand-in voice with real timing, not Fish Audio or a microphone.
- Whether people find them funny. Nobody but the author of the test read the hour.
- Neuro-sama. No recording was compared, so there is no claim to match or beat her. See [neuro-research.md](neuro-research.md).
