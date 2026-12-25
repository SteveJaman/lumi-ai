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
| `qwen3.5:9b` | | | | | rambles |
| `mistral-nemo:12b` | 12.2B, Apache 2.0 | 7.1 GB file | | | greets again and again |

24 questions can't separate 23 from 24, so the Professor stays `qwen3:14b` for hard questions.

**Everyday load.** Gemma, the sorting model and the embedding model stay in card memory together: 10.4 of 11.3 GB in use,
desktop included. Sorting takes 0.03 s, and her first word 0.3 s, once they are loaded.

### Model or prompt?

| | Old prompt | Short prompt, real turns |
|---|---|---|
| `qwen3:8b` | copies, nonsense | loops |
| `gemma4:12b-it-qat` | purple metaphors, invented past, 2.5 s a line | coherent, distinct, 1.4 to 2 s a line |

### A check that made things worse

1.10.1 held back right answers. "What did I say I wanted to learn?" got "You said you wanted to learn the cello", the check
called it made up, and the second try denied that you had ever said anything. The check now looks at what her answer *adds*
and lets it through when that is something you said.

### Lux was told she was Lumi

When Lux had the chat, a block meant for Lumi ("You are Lumi, … older sister") was in her prompt too. It is gone.
