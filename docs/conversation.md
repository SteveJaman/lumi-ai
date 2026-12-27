# How Lumi and Lux talk

One engine runs their conversation everywhere: typing, voice, calls, Discord, games, karaoke, watching your screen.
Each integration only adds what it saw or heard; none has its own way of making them talk.

```
 you (chat, voice)   screen, games, music, finished jobs
        │                      │
        │              modules/perception.py     one shared list; each sister has her own taste
        ▼                      ▼
 modules/director.py   after every line, both sisters bid to speak, and so does silence
        │ who, and what she's after (answer, disagree, tease, bring something up, drop it...)
        ▼
 modules/duo.py say    her own prompt, memories, feelings and view of the scene → the words are hers
        │                      ▲ the next line is prepared while this one is being spoken
        ▼                      │
 modules/tts.py  ──►  modules/heard.py    what was actually said out loud
```

## Nobody takes turns

After each line `director.bid` scores both sisters: was she asked or teased, does the subject or something on screen
interest her, how long has she been quiet, did she just talk, how does she feel about her sister. `quiet_bid` scores
saying nothing. The highest wins. So one may carry on, the other may jump in, or it may go quiet.

The winner picks an intention (`director.KINDS`). The two have different odds: Lux disagrees, schemes and teases more,
Lumi builds, asks and concedes more. When a fight has gone on, either can let it go. The director never writes a line.

A new subject is, every other time, something of her own (an open question, plan, interest or old view,
[living-personalities.md](living-personalities.md)); otherwise a note from her web reading, a headline, something the two
left open, or one of her interests or listed subjects. `data/tasks/duo_topics.json` remembers used ones for days. When the subject changes, the old lines are left out of
her prompt, because a small model keeps dragging the old jokes along.

## Listening while talking

While one sister's voice plays, the other already has the text. She can prepare her answer, make a short sound over the
top ("mm.", a laugh), or cut in when she's heated and was the one aimed at. She comes in early or late like people do
([natural-talk.md](natural-talk.md)). If she cuts in, she only knows the sentences that were really spoken, and the cut-off line is trimmed in the chat to what you heard.

A prepared line is thrown away when you speak, the subject changes, or something new happens on screen. Every line
carries the speech epoch it was made in (`signals.speech_epoch`), so an old one can't play late.

## You can join any time

Your message goes to whoever you name, or to both. The scene (subject, stances, jokes, loose ends) outlives your
message, so they pick up again afterwards instead of starting over. What you say holds the floor: for their next four lines
they don't start another subject. If you say you're stepping
out for a bit, they don't take it as good night. After you tell them something about yourself, they're asked to put that
first if it's bad news. The model is also asked whether your message was hard news, so it needn't use a word on a list
([living-personalities.md](living-personalities.md)).

## What stops them repeating themselves

Before a line is spoken, code checks it: a phrase borrowed from her sister, her own words again (against the last 160
lines), a question tossed straight back, a made-up memory, a sentence that trails off, "You're right" for the third time.
Each problem is sent back once with what to change. Her rejected draft isn't shown to her again, since she'd write the same
one. If that fails, the good part is kept or she says nothing. Words used too often lately are listed as worn out.

An old joke is brought back only when it touches what was just said, and once.

**The same point in other words** (`duo.same_point`). The line's meaning is compared (`nomic-embed-text`, cosine 0.79 or
more) with her own earlier lines in this talk and her sister's, except the last two lines, which she is answering. Lines
under six words are skipped, and so are lines aimed at you or going back to something on purpose. She is asked to move on
from the point; if the new line makes it again, she says nothing. Without the embedding model the check is skipped (and
tried again after 5 minutes). `LUMI_DUO_MEANING=0` turns it off.

**What really happened** (`modules/provenance.py`, no model). Each sentence is sorted: a memory (it's in what she was given:
her memories, her character file, the talk so far), something seen now (an event on screen), fiction or play (you asked
for a story, a what-if, an obvious exaggeration, a tall tale about herself), an opinion, or an unsupported claim about
you, her sister or the two of them together. Only the last kind is stopped: she's asked to say it without inventing the
past, and a sentence that still does is cut. The same check guards her answers about your own life
(`reply_check.made_up`). It compares words, so a vague claim can pass and a figure of speech is sometimes sent back.

**When a talk runs dry.** In a talk you asked for (`!duo <topic>` or Pick a topic), two empty tries in a row change the
subject. After nine, they take a 20 s break and start another one; four such breaks with no line in between end the talk.
A talk they started themselves just ends after an empty try or two. An event nobody had a line for is let go.

Two more checks came from a real evening's chat (v1.10.1, `modules/reply_check.py`), and hold for Lumi's and Lux's own
answers to you as well as for the lines between them:

- **The same answer again.** If the first sentence of a reply is word for word something she already said, and you asked
  something else, nothing of it is shown or spoken; she is asked once more. Asking the same question again, or "say that
  again", is allowed.
- **A subject you closed.** "Forget about the cake", "stop talking about work", "enough about that game": it stays closed
  for both until you bring it up yourself. The model simply stops being shown their old lines about it. Telling it "don't
  mention the cake" made it mention the cake more.

In short chat on the local model, answers to you are checked for two more things:

- **A past you never had** (`untrue`): "last time you sneaked in a candy bar". A made-up opening is asked once more; a later
  sentence like that is left out of the voice and the chat.
- **Remembering what you never told her** (`nothing_told`): you ask "what did I tell you about my grandmother?", nothing she
  was given mentions her, and she answers as if she knew. She is asked once more; if that is invented too, code answers
  "I don't remember that" for her.

## The three layers

| Layer | What it does | Runs on |
|---|---|---|
| Reflex | stop on "wait" or "stop", drop stale speech, who was named, pacing, repeats | plain code |
| Reactive | is that speech (Silero VAD), are you done (`duplex.trails_off`), is that her own echo, is it for Lumi or Lux (`qwen2.5:1.5b`), did the screen change (image hash) | CPU or a small resident model |
| Cognitive | what to say, looking closely at a picture | `gemma4:12b-it-qat` for Duo (the `Duo` role in `LUMI.md`), the vision model |

Bigger models only run when the layer below says it's worth it: a screen change below the threshold never reaches the
vision model.

## What they can see

`modules/perception.py` captures nothing. Whatever is already switched on (the screen sampler, a look you asked for, game
events, the song playing, a finished job) notes what it saw. Notes expire and are never written to disk. Each sister is
told how long ago it was, that it's all she has seen, and that it happened to you, not to her.

## Memory

Private memories stay in each sister's own collection and are never read for the other. Facts about you are shared only
after you approve the card. Each also keeps her own opinions, plans and jokes, without a card
([living-personalities.md](living-personalities.md)); with that switched off, shared gags, grudges and promises keep one
view per sister and ask first. In a talk, memories are looked up only
when you've just spoken or when she wants to bring something up, so they don't crowd every line. See [lux.md](lux.md).

## Controls

| Control | Where |
|---|---|
| How often they start by themselves: off, low, normal, high | the **Duo** menu above the chat, `!duo initiative low` |
| How long "Pick a topic" runs: 1 to 180 minutes | the same menu, `!duo 30m <topic>` |
| Whether they talk to each other at all | the **Talk to each other** switch in the chat, `!duo off` / `!duo on` |
| Whether one of them may start talking to you, keep her own opinions, look things up, or look at the front window | **Characters → Their own** |
| Stop this talk (they may start again later) | the same menu, `!duo stop`, or just talk |
| No unprompted talk at all | `LUMI_DUO_STREAM=0` |

Settings are in `data/tasks/duo_settings.json`. `scripts/duo_eval.py --minutes 5` runs a test talk with a stand-in voice
and host and measures it. Results: [conversation-evaluation.md](conversation-evaluation.md). Where the ideas come from:
[neuro-research.md](history/neuro-research.md).
