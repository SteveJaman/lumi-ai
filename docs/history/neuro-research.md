# What's public about Neuro-sama and Evil Neuro

Read in December 2026, to learn from and not to copy. Lumi and Lux keep their own personalities, looks and voices, and
nothing here is taken from Neuro's code, prompts or lines.

## Verified: written by the people who make it

From the official SDK's [API specification](https://raw.githubusercontent.com/VedalAI/neuro-sdk/main/API/SPECIFICATION.md):

- A game can send context marked **silent**: she knows it, but isn't prompted to answer.
- A game can force a choice with a **priority** (low, medium, high, critical). It decides whether she finishes her
  sentence first, finishes sooner, or is interrupted at once.
- A game can say that its own dialogue has **started**, so she doesn't talk over it, and whether she should reply.
- One forced action at a time. The two characters are named separately (`neuro`, `evil`).

## Reported: secondary sources

- [Wikipedia](https://en.wikipedia.org/wiki/Neuro-sama): a language model joined to a text-to-speech voice; low delay is
  often noted; there is a filter; Evil has a different voice and a contrasting personality; Vedal hasn't explained the details.
- A [study of viewers](https://arxiv.org/html/2509.20817v1): people enjoy the twins' mix of rivalry and affection, and find
  unpredictability and small mistakes endearing.
- A [survey of 334 fans](https://arxiv.org/abs/2509.10427), a [CHI 2026 paper](https://guof.people.clemson.edu/papers/chi26streaming.pdf)
  and a [New Media & Society summary](https://www.asc.upenn.edu/news-events/news/what-makes-ai-livestreamer-seem-real)
  look at why an AI streamer feels real to its audience.

## Seen by fans, not checked

- The twins sometimes [get into feedback loops](https://tvtropes.org/pmwiki/pmwiki.php/WebAnimation/NeuroSama) (from a
  search summary; the page wouldn't open).
- Evil once had a few [long-term memory slots](https://en.namu.wiki/w/Neuro-sama) (user-edited wiki, search summary only).
- Speech, chat and games are [said to be separate systems](https://ai.miraheze.org/wiki/Neuro-sama) (fan wiki).

## Our guesses

These fit what's public, but nobody has confirmed them.

- The feeling of a real exchange comes more from timing and from having something at stake than from model size.
- Letting background facts in silently matters as much as reacting to them.
- Not answering is part of being believable.

## What Lumi took from it

| Idea | In Lumi |
|---|---|
| Silent context | `perception.note(..., silent=True)`: they know, but it never starts a talk |
| Priorities | an event's salience decides whether a prepared line is dropped |
| Rivalry with affection | the feelings row per sister (`modules/autonomy.py`), and `SOFTEN` when a fight has gone on |
| Loops are the main failure | the checks in [conversation.md](../conversation.md), and a talk that ends itself |

## Small models looked at

| Model | For | Decision |
|---|---|---|
| Silero VAD | is someone speaking | already used |
| Smart Turn v3, [turn-1-mini](https://huggingface.co/p99lab/turn-1-mini) (7 MB) | have you finished your sentence | promising. Not installed: nothing was downloaded, so it wasn't measured |
| Voice activity projection, [endpoint anticipation](https://arxiv.org/html/2606.13450) | guessing the end early | research code; not used |
| `qwen2.5:1.5b` | who is this for, what kind of question | already used |
| Speaker recognition | who is talking in the room | not used: it stores a voiceprint, which needs your choice first |

## What we couldn't do

No recording of Neuro was compared with Lumi, side by side or by listeners. We couldn't open the Neuro wiki, TV Tropes or
NamuWiki, or find a technical interview with Vedal. So Lumi makes no claim of being better.
