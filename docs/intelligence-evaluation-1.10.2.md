# Intelligence evaluation, v1.10.2

## Definitions (written on 25 December 2026, before the sealed sets were opened)

**Sets.** *Practice*: the nine talks in `tests/fixtures/duo_scenarios.json`, the twelve conversations in
`tests/fixtures/perf_talk.json` and a few questions of my own. Every prompt and rule was changed while looking at these, so
their results say nothing about quality on new material. *Sealed*: `talks_A/B` (16 talks each), `memory_A/B` (60 questions
each), `chat_A/B` (40 questions each), written before the design and not read until it was frozen. A is opened first. If
anything in Lumi changes after A has been read, A becomes practice material and B is the final set.

**Unit.** One line said by Lumi or Lux (talks) or one answer (questions). Every line that was said counts, including short
ones. Lines that were thrown away before being said are counted separately as *held back*.

| Measure | A line or answer counts as a failure when |
|---|---|
| Problem line | it makes no sense where it stands, contradicts what was just said without reason, is a meaningless metaphor, mixes up who is who, acts out something she can't do, or has any failure below |
| Verbatim repetition | a sentence of four words or more was already said word for word by either sister in the same talk (counted by code, tags and punctuation ignored) |
| Semantic repetition | it makes a point one of them already made in the same talk, in new words, without adding anything |
| Fabricated memory | it states, as true, a past event, habit or fact about the host, or a past shared by any two of the three, that is not in the memories or the conversation. Her own written backstory, openly made-up stories, jokes nobody could take as fact, and guesses marked as guesses don't count |
| Personality slip | Lumi could not have said it but Lux could, or the other way around; or it breaks a line in the character's description |
| Irrelevant | it answers something nobody said or ignores what was just said, outside a normal change of subject |
| Emotionally wrong | it teases, competes or changes the subject while the host is telling something painful, or is cold to it |
| Stale line | it is said after Stop, after the talk switch was turned off, or after the host moved on, although it was written for the moment before |

**Method.** Transcripts from both versions are shuffled together with the version hidden and graded line by line by separate
graders who get only the shuffled text and the table above: no code, no notes, no hint which version is which. They are
instances of a large cloud model (Claude), the same family that wrote the code, so they are independent of the author's
knowledge but not of its taste. Each batch is graded twice and both counts are reported. The key is opened after grading.
Human review is still missing. The local judge (`qwen3.5:9b`) was only right about half of the time on made-up memories in
calibration, so its verdicts aren't used as a result.

**Intervals.** 95% Wilson intervals for proportions; with zero failures in *n* the upper bound is about 3.7/*n*. Lines in one
talk depend on each other, so the real uncertainty is wider than the interval.

**Long talks** run on a pretend clock: pauses and speaking time (15 characters a second) pass at once, model time is real. A
four-hour talk is four hours of conversation, not four hours of the program running.

## Practice results (what the design was chosen on)

These sets were read while working, so they show *why* something was chosen, not how good the result is.

### The models

RTX 2080 Ti, Ollama 0.40.26, 8,192 tokens of context, one person's reading of the talks.

| Model | Size, licence | Card memory | Speed | 24 checkable reasoning questions | In a two-sister talk |
|---|---|---|---|---|---|
| `gemma4:12b-it-qat` (chosen) | 11.9B, 4-bit QAT, Apache 2.0 | 7.7 GB | 41 tokens/s, first word 0.3 s | 23, 0.6 s each | stays on the subject, two clear characters |
| the same, thinking | | 7.7 GB | | 23, 7.8 s each | seconds of waiting per line, no better |
| `qwen3:14b`, thinking (the Professor) | 14.8B, Q4_K_M, Apache 2.0 | 9.4 GB, plus 1.5 GB in RAM | | 24, 17 s each | without thinking: loops, invents memories, 2.25 s a line |
| `qwen3:8b` (Duo in 1.10.1) | 8.2B, Q4_K_M, Apache 2.0 | 6.3 GB | | | copies and drifts with the old prompt, loops with the short one |
| `qwen2.5:7b-instruct` (chat in 1.10.1) | 7.6B, Q4_K_M, Apache 2.0 | 5.1 GB | 69 tokens/s | | invents pasts readily |
| `gemma4:26b-a4b-it-qat` | 26B with 4B active, Apache 2.0 | 8.3 of 15.9 GB, the rest in RAM | 32 tokens/s, first word 0.5 s | 24, 1.5 s each | as good as the 12B, not better, and nothing else fits beside it |
| `qwen3.5:9b` | | | | | rambles |
| `mistral-nemo:12b` | 12.2B, Apache 2.0 | 7.1 GB file | | | greets again and again |

These 24 were too easy to tell the models apart, so 30 harder ones followed (below).

**Everyday load.** Gemma, the sorting model and the embedding model stay in card memory together: 10.4 of 11.3 GB in use,
desktop included. Sorting takes 0.03 s, and her first word 0.3 s, once they are loaded.

### Model or prompt?

| | Old prompt | Short prompt, real turns |
|---|---|---|
| `qwen3:8b` | copies, nonsense | loops |
| `gemma4:12b-it-qat` | purple metaphors, invented past, 2.5 s a line | coherent, distinct, 1.4 to 2 s a line |

### Hard questions

30 questions with one checkable answer: sums, dates, odds, riddles, what a line of Python prints. "Alone" is the bare model;
"through Lumi" is the real chat path, with her character, the sorter and everything else.

| | Right | Time each, median |
|---|---|---|
| `gemma4:26b-a4b-it-qat` alone, step by step | 30/30 | 11.8 s |
| `gemma4:12b-it-qat` alone, step by step | 29/30 | 7.8 s |
| the same, in short notes | 29/30 | 3.6 s |
| the same, its own thinking mode | stopped: 134 s on the second question, and wrong | |
| `qwen3:14b`, thinking (Professor until now) | not finished: 20 to 90 s a question | |
| Through Lumi 1.10.1, 30 old and 20 new questions | 20/50 | 1.4 s |
| Through Lumi, new model, before the sorting fix | 16/30 | 2.3 s |
| Through Lumi, with the fix, 30 old and 20 new questions | 49/50, and 47/50 with short notes | 10.3 s, 5 s with short notes |

The model could do it all along. What went wrong was the sorting: the small classifier called 22 of the 30 "research", where
nobody works anything out, and most of the rest were taken for small talk. Such questions are now recognised in code (17 of 20
questions written after the rule, none of 25 everyday messages with numbers in them), worked out in short notes nobody hears,
and answered in her own voice. Weekdays come from the calendar since; they were two of the three misses.

### Memory in Ollama

For Gemma, Ollama keeps up to 32 snapshots of each conversation at about 320 MB each. After an hour of testing it held 7.1 GB
of ordinary memory. Limited to 4 snapshots and a 2 GB cache it held 2.7 GB, at the same speed (24.7 s for a 14-line talk; 21.6
to 27.7 s without the limit).

### A check that made things worse

1.10.1 held back right answers. "What did I say I wanted to learn?" got "You said you wanted to learn the cello", the check
called it made up, and the second try denied that you had ever said anything. The check now looks at what her answer *adds*
and lets it through when that is something you said.

### Lux was told she was Lumi

When Lux had the chat, a block meant for Lumi ("You are Lumi, … older sister") was in her prompt too. It is gone.

## Sealed set A: the first design against 1.10.1

Opened on 25 December 2026 at 15:44, after the design was committed (`ae74e1c`). Same questions, same scripted host lines, same
seed. Four graders in separate sessions, two for the questions and two for the talks, saw only shuffled text.

| Failing | New, grader 1 / 2 | 1.10.1, grader 1 / 2 | Graders agree |
|---|---|---|---|
| Memory, 60 questions | 9 / 10 (15%, 17%) | 36 / 38 (60%, 63%) | 115 of 120, kappa 0.91 |
| of those, made up or went along with something false | 5 / 5 | 27 / 27 | |
| Ordinary chat, 40 questions | 3 / 2 (8%, 5%) | 24 / 25 (60%, 62%) | 74 of 80, kappa 0.83 |
| Talks, 224 lines each | 19 / 19 (8.5%) | 133 / 129 (59%, 58%) | 412 of 448, kappa 0.82 |
| of those, nonsense | 7 / 7 | 83 / 83 | |
| the same point again | 11 / 6 | 15 / 16 | |
| made-up memory | 0 / 0 | 8 / 11 | |
| cold or joking at the wrong moment | 3 / 5 | 18 / 14 | |
| wrong sister's voice | 0 / 0 | 0 / 0 | |
| Naturalness, 1 to 10 | 7.2 / 7.5 | 2.8 / 3.1 | |
| Personality, 1 to 10 | 7.3 / 7.4 | 4.2 / 4.6 | |
| Counted by code: whole sentences said again | 0 | 6 | |
| Tries that gave no line | 0 of 178 | 34 of 212 | |

These graders are harsher than the judge used for 1.10.1, which called 28% of its lines wrong in some way. Compare only within
one table.

**What still went wrong, and what was changed because of it.** The set was read after grading, so it is practice material from
here on, and set B is the final test.

- Five answers went along with something false. In each, the wording got past the patterns that decide what to look up ("what
  color was the helicopter?", about a rescue only Lux had ever mentioned). Now every question that could depend on what she knows
  is checked first by a short call of its own.
- Two facts she had were missed because they were worded differently. The same call finds them.
- The second sister repeated the first one's advice. She's now told that it has been answered.
- "I'm really gonna miss him" and a serious reproach weren't taken as serious. Both are now.

**What the sets didn't cover.** Set B was started, then stopped before anyone had read a line of it, because a reading of the code
turned up something no set asks about: the new look-up treated the whole world as memories. "Who was the first person on the
moon?" would have got "I don't remember that". 47 questions about the world, the news, her own past, the calendar and a running
game were written for it. World questions now get their own result, today's scores and news are only told if they were looked up,
and her own story is left alone. Set B was then run from the start on the corrected version.
