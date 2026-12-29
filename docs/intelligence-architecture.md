# How Lumi and Lux think and talk (v1.10.2)

What changed, why, and where it is in the code. Results are in
[intelligence-evaluation-1.10.2.md](history/intelligence-evaluation-1.10.2.md), sources in
[intelligence-research-1.10.2.md](history/intelligence-research-1.10.2.md).

## What was wrong in 1.10.1

Four causes, found by changing one thing at a time on the same talks:

1. **The model.** `qwen3:8b` can't hold a two-sister conversation for more than a few lines. With the old prompt it copies and
   drifts into nonsense; with a short prompt it loops.
2. **The prompt.** It had grown a rule for every past mistake, gave an order for each line ("tease her", "a tangent", "add one
   new thing") and packed the whole talk into one message. A better model with that prompt still wrote purple metaphors and
   invented pasts, because the orders asked for something clever instead of an answer.
3. **Repair instead of prevention.** Most drafts were sent back by a check and rewritten. A rewrite of a bad line is usually
   another bad line, and the time went into it.
4. **Memory answered by the model's nerve.** "Do you remember our movie night?" was left to the model to answer honestly.
   Nothing told it that there was nothing to remember.

Neither the model alone nor the prompt alone fixed it: both were needed.

## The parts

| Part | Job | Where |
|---|---|---|
| Floor and timing | Who speaks next, silence, changing the subject, giving way to you. Rules only, no model call. It never writes or suggests her words | `modules/director.py`, `modules/duo.py` |
| Each sister's own view | Her card, her memories, her mood about the other, and the talk as real turns: her lines are hers, everyone else's arrive with a name | `modules/conversation.py` |
| One voice model | `gemma4:e4b-it-qat` answers for either sister, one line at a time, from that sister's view only | LUMI.md `## Model Roster` |
| What's going on | Game, screen, music and other events with source, time and expiry | `modules/perception.py` |
| Memory look-up | Checks what your message needs her to know against what she does know, before she answers | `conversation.look_up`; without a call: `conversation.recall_note`, `modules/provenance.py` |
| Last check | Word-for-word repeats, copies, claims nobody made, subjects you dropped, cut-off lines | `duo._checked`, `modules/reply_check.py` |

**One model, two separate minds.** Both sisters use the same weights, because two models don't fit on an 11 GB card beside
everything else. Their context is separate: Lux's memories, feelings and card are never in Lumi's prompt, and the other way
around. Neither can read the other's reasons, only what was said out loud. Your messages are heard by both.

**The coordinator doesn't write.** It decides that it's time for another subject, picks one that hasn't been used, and says
so in one note. What she says about it is hers. In the old version it also chose an intention for each line; that is gone for
models that can talk.

## One line, start to finish

1. The floor picks a speaker, or silence.
2. Her view is built: card, what she knows, then at least the last 80 lines as turns (within a character limit). If you just spoke, what your message needs is looked up (with what you said earlier in this chat),
   and a hard question is worked out.
3. At most a few short notes go on the end, only with a reason: something just happened, it's time for another subject, you
   asked what she remembers, lines are getting long.
4. The model writes one line.
5. The check runs. A bad line gets one more try with the same request; if that fails too, only its good sentences are kept, or
   nothing is said.
6. Anything prepared is thrown away if you spoke, pressed Stop or turned the talk switch off meanwhile.

## Memory

When your message could depend on what she knows (`conversation.wants_look`), a short call nobody hears checks it first. It gets her
memories, the chat and your message, and answers three lines: what the message needs, which facts say something about that, and
one word: known, partly, missing, not so, deleted, invented, a story, the world, or nothing to check. Code reads that (`conversation.looked`), throws out your own
newest message as proof, and gives her one note:

| Result | She's told |
|---|---|
| Known | these facts, and to add nothing |
| Partly | what she knows, and that she doesn't remember the rest |
| Missing | that she doesn't know, that nothing she or her sister said about it counts, and not to go along with it |
| Not so | which fact says otherwise, and to say that first |
| Deleted | that you told her once and had it removed, so she neither guesses it nor says you never told her |
| Invented | that she said it herself and it wasn't true, so she admits it |
| A story, the world, or nothing to check | nothing: she just answers |

The calendar, timers, the running game and your profile are in front of her too, so they count as known. Her own story (the Choir, who is
older) isn't looked up, and neither is a question with a file, a picture or web results: those are the answer.

What came back as missing, not so or invented counts for her sister too, until your next message: she doesn't bring it back as a joke.

It takes about a second. It's skipped beside a game, where it would take seven, and if it fails. Then these patterns, which also
decide what gets looked up, do the job in code:

- **Nothing matches:** she's told she doesn't know, not what happened and not whether it happened.
- **A memory matches:** she's given those lines and told that is all she knows about it.
- **You said it in this chat:** she answers from the conversation.

- **You take something for granted** ("thanks for helping me pick that jacket", "you promised"): looked up the same way. If
  it isn't there, she's told that she has no memory of it, so she says so instead of playing along.
- **A name she doesn't know** ("Marc" when she knows Mark): she's told those are two different names.
- **Two notes disagree:** they arrive with their age, oldest first, and the newer one counts.
- **You ask what the two of them did:** she's told not to invent an incident. A made-up story you ask for is fine, and stays
  a story when you ask about it later.

Your question is never evidence for itself. Neither is anything the sisters say, so a slip can't become a fact later. Whole
words are compared, never parts of words. Saving to shared memory still asks you first, as before.

The check on her answer had a fault of its own: it held back *right* answers. If you had said in this chat that you wanted
to learn the cello, her correct answer counted as made up, and the second try denied it. It now looks only at what her
answer adds.

## Hard questions

`router.to_work_out` recognises a question with one right answer that has to be worked out. The model first solves it in short
notes, in a call of its own that is never shown or spoken (`conversation.work_out`), then answers in her voice with those notes
in front of her. It takes about 4 seconds more. Weekdays of dates come from the calendar. This replaced a second, larger model
(`qwen3:14b`) that took 20 to 90 seconds and pushed everything else off the graphics card. Pressing Stop ends it at once.

## Hard moments and whose life it is

- After something painful ("I failed my exam", a death, a breakup, a migraine) no new subject and no game news comes up, and each
  of them says one thing and then listens: at most a line every two minutes until you speak. It lasts until you change the
  subject or joke, or for three more messages that don't mention it. The same goes when you tell one of them something in earnest
  ("Lux, that really hurt"): she's asked to own up, and her sister not to defend her. The words that count are a fixed list
  (`director.PAINFUL`), so unusual wording can miss.
- Good night gets a goodbye from each and nothing new (`director.LEAVING`).
- A line one sister says to you isn't for the other: she's told so, and that your life isn't hers.
- "What if the moon was our landlord" stays a game for your next few messages: they make things up instead of saying they don't
  know (`director.PLAY`).
- What happens in your game happened to you. For the few lines after a reaction, each sister is reminded of that.

## Two real bugs found on the way

- When Lux had the chat, a block written for Lumi ("You are Lumi … older sister") went into her prompt as well.
- Lines from one sister counted as things you had said when the other looked for evidence.

## When the new model isn't there

`router.STAND_IN` falls back to `gemma4:12b-it-qat` if that is installed, else to the 1.10.1 models (`qwen2.5:7b-instruct` for chat, `qwen3:8b` for Duo), and those keep the
older prompt with its checks: `conversation.plain(model)` decides by model name. `LUMI_TALK_STYLE=classic` or `plain` forces
one for every model. Changing the model on the Models page or in LUMI.md works as before.

## Tried and rejected

| Idea | Why not |
|---|---|
| Mistral Nemo 12B | Greets again and again, loops |
| `qwen3.5:9b` for talking | Rambles |
| `qwen3:14b` for talking | Loops, invents memories, 2.25 s a line |
| Thinking before every line | Seconds of waiting per line, no better lines |
| A private plan ("what's on your mind") for each sister | Lines became about the plan |
| Several drafts, keep the best | Already lost its blind comparison in 1.10.1; not repeated |
| Asking for a longer reply when one is short | Produced the purple endings |
| `gemma4:26b-a4b-it-qat` | Talks no better than the 12B, and fills the card on its own |
| Deciding what to look up by word patterns alone | Went along with 5 of 60 false claims in the first sealed test |
| Gemma's own thinking mode for hard questions | Minutes on some sums, still wrong |
