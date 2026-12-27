# Lumi 1.10.2
December 25, 2026

This update moves Lumi and Lux to a stronger language model and a much shorter prompt, so they follow the conversation better. In our tests, lines that missed the point dropped from about six in ten to one in ten.

## Before you update
- Download the new model, about 7 GB: `ollama pull gemma4:12b-it-qat`. Until you do, Lumi keeps working as in 1.10.1.
- Ollama can use up to 7 GB of ordinary memory for this model. [Two settings](../model-roster.md#vram-11-gb) bring that under 3 GB.
- Installed copies also receive everything in 1.10.1, which had no release of its own.

## Conversations
- They answer what was just said, stay on the subject and are easier to tell apart.
- They stop what they are talking about when you say something.
- After bad news or an honest complaint, each says one thing and then listens until you move on.
- Sums, dates, riddles and code questions are worked out for a few seconds before Lumi answers.

## Memory
- If you ask about something you never told them, they nearly always say they don't know, also when your question takes it for granted.
- Lumi finds what you told her when you ask in different words.
- When two memories disagree, the newer one counts.
- If you ask about something you had her delete, she says it was deleted.

## Removed
- The job tracker with its page, search and form filler. Saved files stay in `data/tasks/jobs/` until you delete them.

## Bug fixes
- Part of Lumi's description was included in Lux's instructions.
- Something one sister said could count as something you had said.

## Known issues
- Questions about you take about a second longer, because she looks the answer up first.
- While a game is running she writes about half as fast as before.
- A Raspberry Pi can't run this model at talking speed and keeps the small one.
- [All known limitations](../known-limitations.md) and [test results](../quality-review-1.10.2.md)
