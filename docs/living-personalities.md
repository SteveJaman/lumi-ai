# Living personalities (v1.10.3)

What Lumi and Lux keep about themselves, how much of a talk they see, and what they may do on their own.
How they talk to each other: [conversation.md](conversation.md). Lux: [lux.md](lux.md).

## Their own memory

`modules/memory.py` remembers you. It drops what only a sister said, so her guesses don't become facts about you.
`modules/inner_life.py` is the other half: what each of them thinks, plans and jokes about. It lives in its own file,
`data/tasks/inner_life.db`, and nothing about you is read from it.

| Kind | What it is | Fades after |
|---|---|---|
| `opinion` | what she thinks about something, and why | never (a newer view replaces it) |
| `taste` | what she likes or can't stand | never (a newer one replaces it) |
| `interest` | something she wants to know more about | 90 days |
| `plan` | something she said she'd bring up or do in a talk | 21 days |
| `open` | a question, bet or dare left undecided | 21 days |
| `joke` | a bit worth coming back to | 45 days |
| `moment` | something that happened in a talk: who gave in, an apology | 180 days |

Each entry belongs to Lumi or Lux. `open`, `joke` and `moment` can belong to both. The days count from the last time
the entry changed or came up.

Each entry also says what kind of truth it is (`basis`):

| Basis | Meaning |
|---|---|
| `meant` | she said it and meant it. It's her opinion, not proof of anything about the world |
| `played` | a joke. It is always told to her as an old joke, not as something that happened |
| `happened` | it took place in the talk, and the lines show it |
| `yours` | you wrote or changed it |

### How something gets in

The memory reflection runs after 10 new messages. If own memory is on, one background call to the model they talk with
reads up to the last 60 lines of you, Lumi and Lux (characters of your own are left out). It needs at least 4 lines
from the sisters. The model only proposes. `inner_life.accept` decides, without a model, and refuses a note when:

- it names no line that shows it, or she didn't say any of those lines;
- the lines don't share enough words with it;
- it was said within a few lines of something painful you told them;
- it was said in play (a game, a story, an exaggeration) and isn't a `joke`;
- it tells of a past ("last week", "used to") or of eating, going somewhere or buying something (jokes excepted);
- it is an opinion, taste or interest that mentions you by name or "the user".

At most 4 notes are kept from one stretch. Saying the same thing again raises its count instead of adding a copy. A
changed view replaces the old one, which is kept as what she used to think. A view you wrote is not replaced this way.
The model can also mark a `plan`, `interest` or `open` question as done, which removes it.

Limits: 240 characters of text, 60 for the subject, 400 for the quoted lines, and 160 entries per sister (your own
entries don't count; past that, the ones said fewest times, longest ago, go first). Old entries are removed after a
reflection, not on a timer.

No approval card is shown. These are her views, and you can read and change all of them.

### How it comes back

On a reply, at most 2 entries go into her notes, and only when they fit what is being said: the subject is named, or
the meaning is close (`nomic-embed-text`; with `LUMI_DUO_MEANING=0` only the named match works). Most turns get none.
This applies to the models that get the short prompt (`conversation.plain`, the gemma4 talking models).

It stays quiet:

- when you're saying something painful or good night, or while a serious moment lasts;
- in Duo also during a game or what-if, and when the line reacts to something that just happened;
- for a joke for 20 hours after it came up, a moment for 24, an open question, plan or interest for 6;
- in Duo, for anything said within the last hour (it is still in the talk) and for a view recalled in the last 15
  minutes.

In chat, if you leave the subject to her ("tell me something", "I'm bored"), she gets something she has been meaning to
get to. If you ask what she thinks and she has a note on it, the check of her memories about you is skipped.

### Seeing and changing it

**Characters → Their own** (the Memory page has a "Their own opinions" button that opens it). You can filter by sister,
add, edit, delete one, or delete all. What you add or edit is marked as yours and does not fade. The page is this PC
only (`/api/inner_life`, login and CSRF).

"Remember their own opinions" on the same tab stops new entries. What is already kept can still come up: delete it if
you don't want that. `LUMI_INNER_LIFE=0` turns both keeping and recalling off.

### Not the same as memories about you

Memories about you are unchanged, and a fact shared by both sisters still asks for your approval
([security.md](security.md)). While own memory is on, the reflection no longer writes relational memories (the gags,
grudges and promises with an approval card, [lux.md](lux.md)): what is between the two of them is kept here instead.
Relational memories already saved are still read. With own memory off, they are written and ask as before.

## A longer conversation

With a talking model that gets the short prompt, she sees more of the talk (`signals.limits`):

| | Short-prompt model | Other models |
|---|---|---|
| Messages a chat turn reads | 80, growing to 120 before the start moves | 30, growing to 42 |
| Messages kept before older ones are summed up | 150 | 50 |

The character limit (about 14,000) is unchanged, so long messages mean fewer of them. In Duo,
`conversation.window` reads at least 80 lines (before: 40), up to 14,000 characters, and lets that grow by 40 lines
before the start moves. A start that stays put means the model doesn't reread the whole talk each turn. Agent turns
still read 30 messages.

## Where subjects come from

When one of them changes the subject (`director.new_topic`):

1. Every other time, something of her own: an open question or plan, then an interest, then an opinion or taste not
   touched for two days. Entries from the last hour wait.
2. Otherwise, by chance: a note from her web reading, a headline, something the two left unfinished in this talk, or a
   subject from the list and her `## Interests`.

## Who may start talking

Two separate switches:

- **Talk to each other** (`talk`): Lumi and Lux carry on between themselves.
- **Start talking to you** (`reach_out`, on by default): one of them may speak when it has been quiet
  (`modules/heartbeat.py`). Turning one switch off does not turn the other off.

She does not start when any of these is true:

- Start talking to you is off;
- Focus Mode, Gaming Mode, Do not disturb, or a full-screen app;
- she is thinking, speaking or running a task, you are speaking, or the two are mid-talk;
- you are in Duo mode with Talk to each other on (that talk fills the silence; with `LUMI_DUO_STREAM=0` this doesn't
  apply);
- you wrote or spoke in the last 90 seconds, your last message has no answer yet, or you haven't said anything since
  she started;
- two of her lines in a row went unanswered (she waits until you're back);
- she started, or chose not to, in the last 15 minutes;
- between 23:00 and 05:00, unless you've been quiet for 30 minutes.

With a short-prompt model she also needs something to say, taken in this order: something that just happened on your
side, something you said was coming up ("my interview tomorrow", asked about at least 2 hours later), something of her
own, or a note from her web reading. With nothing, she stays quiet. Whoever has something starts; if both do, they
alternate. Other models keep the older prompt, which lets the model decide whether to speak.

## Curiosity (off by default)

**Look things up while you're away.** Off until you turn it on. While on, after 10 minutes without a message, and not in
Gaming Mode, a game or a full-screen app, each of them may search the web for one of her own `interest` entries
(`modules/curiosity.py`, through the same lookups chat uses).

- Only the entry's subject (1 to 3 words, or what you typed) is sent to the search provider. Your profile's interests
  and your messages are not sent.
- The limit is two lookups a day each that keep a note. A lookup that returns nothing usable is not counted.
- A note is a short result with its web address, kept in `data/curiosity.db`. Nothing is posted anywhere. She may
  bring it up later, and the daily brief may include it.

The older `IDLE_CURIOSITY` setting in `constants.py` (search your profile's interests) is still off, and is ignored
while this switch is on.

## Looking at the window in front (off by default)

**Look at the window in front** (`modules/ambient_perception.py`). Off until you turn it on; not loaded in Lite Mode.

- It checks every 2 minutes and looks at most once every 10, only when the window changed.
- It captures the front window only, not the whole screen.
- Nothing is looked at in Gaming Mode, a game or full-screen app, Focus, Do not disturb, while she is answering or you
  are speaking, or after 3 minutes without mouse or keyboard input.
- Skipped by window title: sign-in, bank, payment, tax and medical pages, password managers, mail and messaging apps,
  private browser windows, Lumi's own windows, and apps PC control may never touch. This works from the title, so a
  private page with a plain title can still be looked at.
- The model they talk with writes one sentence, if it can read pictures; no other model is loaded. A sentence with a
  web address, an `@`, or four or more digits in a row is thrown away.

The picture stays in memory and is not saved or sent off the PC. The sentence is not written to disk by this module and
expires after a few minutes. While it lasts it can be part of a prompt, so with a cloud chat model the sentence (not
the picture) can be sent there.

## Old fields that stay unused

Each sister's state file (`data/tasks/persona_state/<id>.json`, `modules/persona_state.py`, `modules/autonomy.py`)
still has `goals` and `last_topic`. Nothing reads them into a prompt. `mood` is read by `modules/live_events.py`, to
colour how she reacts to game and chat events. What she means to get to is in `inner_life.db`.

## Results

RESULTS PENDING
