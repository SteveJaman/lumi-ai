# Lumi v1.10.2

Lumi and Lux talk like two people in a room now, not two chatbots taking turns.

Released 25 December 2026. Installed copies also get everything in [1.10.1](RELEASE_NOTES_v1.10.1.md), which had no release of its own.

## Before you update

It needs one new model, about 7 GB: `ollama pull gemma4:12b-it-qat`. Until it's there, Lumi keeps the models and the prompt
she had in 1.10.1, so nothing breaks, but nothing improves either.

Ollama can use up to 7 GB of ordinary memory for this model. [Two settings](../model-roster.md#vram-11-gb) bring that under 3 GB.

## Lumi and Lux

- **They stay on the subject.** They answer what was just said, in plain words, and disagree without turning it into riddles.
- **They sound like themselves.** You can tell who is talking without the names.
- **You come first.** Say something, and they drop what they were on about.
- **They notice when it's serious.** After bad news or an honest complaint there are no new subjects and no game chatter. Each says
  one thing and then listens, until you move on.
- **They know whose life it is.** What happens in your game happened to you, not to one of them.
- **Quieter when there's nothing to say.** Fewer lines are written and thrown away.
- **Hard questions get thought about.** Sums, dates, riddles and "what does this code print" are worked out quietly for a few
  seconds before she answers. Most of them used to get a quick guess.

## Memory

- Ask about something you never told them, and they nearly always say they don't know. This also works when you take it for granted
  ("thanks for helping me pick that jacket"), when the name is only similar, or when one sister claims it.
- She finds things you told her even when you ask in other words.
- When two memories disagree, the newer one counts.
- Ask about something you had her delete, and she says it's deleted. Catch her making something up, and she admits it.
- A right answer about something you had said a minute ago is no longer thrown away and denied.
- Saving to shared memory still asks you first.

## Removed

- **The job tracker**, with its page, search and form filler. Your saved resume and applications stay in `data/tasks/jobs/` until you
  delete them.

## Fixed

- When Lux had the chat, part of Lumi's own description was in her instructions too.
- One sister's words could count as something you had said.

## Known limitations

- They still make mistakes: about one line in ten in our tests, where 1.10.1 had six in ten. The numbers are in the [evaluation](../history/intelligence-evaluation-1.10.2.md).
- In a long talk they forget what you said more than about 30 messages ago, unless it was saved to memory.
- Questions about you take about a second longer, because she looks first. Beside a game she skips that and is easier to fool.
- Beside a game she writes about half as fast as before.
- Painful news is recognised by a list of words, so unusual wording can be missed.
- Both sisters use the same model, one line at a time. Two models don't fit on an 11 GB card.
- A Raspberry Pi can't run this model at talking speed. It keeps the small model of Lite Mode.
- More: [known limitations](../known-limitations.md).

## How it was checked

[Quality review](../quality-review-1.10.2.md) · [Evaluation](../history/intelligence-evaluation-1.10.2.md) ·
[How it works](../intelligence-architecture.md) · [Research](../history/intelligence-research-1.10.2.md)
