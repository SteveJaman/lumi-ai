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

Each entry belongs to Lumi or Lux. `open`, `joke` and `moment` can belong to both. For interests, plans and open questions
the days count from the last time the entry changed; for jokes and moments, from the last time it changed or came up.

Each entry also says what kind of truth it is (`basis`):

| Basis | Meaning |
|---|---|
| `meant` | she said it and meant it. It's her opinion, not proof of anything about the world |
| `played` | a joke. It is always told to her as an old joke, not as something that happened |
| `happened` | it took place in the talk, and the lines show it |
| `yours` | you wrote or changed it. The model never changes or removes it |

### How something gets in

The memory reflection runs after 10 new messages. If own memory is on, one background call to the model they talk with
reads up to the last 60 lines of you, Lumi and Lux (characters of your own are left out). It needs at least 4 lines
from the sisters. The model only proposes. `inner_life.accept` decides, without a model. It refuses a note when:

- it names no line that shows it, or she didn't say any of those lines;
- the sisters' own lines near it don't share enough words with it (your lines don't count);
- it shares two or more words with something you said about yourself or your life, also when a sister repeated it;
- it names somebody you named while talking about yourself or your family;
- it was said within a few lines of something painful you told them;
- it was said in play (a game, a story, an exaggeration) and isn't a `joke`;
- the note or its subject mentions you: your name, "the user", "the host", "your", "you're", "you said" and the like, or
  "he" or "they" with nobody in the note they could mean;
- it holds a secret or a contact detail: four or more digits in a row, an email or web address, a password, passcode,
  PIN, wifi, API key, a code with digits, a phone number, or a word with digits in it that you used;
- it tells of a past ("last week", "used to", "her trip", "she saw", "Lux ate"), says somebody owes something, or her
  line claims a past that nothing earlier shows (`provenance.judge`, not for an apology). Jokes are excepted;
- it is a `plan` for an errand (buy, visit, cook, drive, fly and the like);
- it is a `moment` without something that can happen in a talk: admitting, giving in, apologizing, agreeing, promising,
  forgiving, taking it back, winning or losing an argument or bet, thanking, settling it;
- it is an `interest` or `plan` whose subject you brought up, or one about health, law, money or sex. One shared word is
  enough, unless your message was a plain question that isn't about you ("what do you think of lighthouses?").

The quoted lines kept with a note are the sisters' only, never yours; the quote is left out if it holds a secret or says
"your". These checks match words, so they can't catch every wording: read the list now and then.

At most 4 notes are kept from one stretch. Saying the same thing again raises its count instead of adding a copy. A
changed view (for turned into against or the other way round, or the model says she changed her mind) replaces the old one, which is kept as
what she used to think. The model can also mark a `plan`, `interest` or `open` question as done, which removes it. It
does neither to an entry you wrote.

Limits: 240 characters of text, 60 for the subject, 400 for the quoted lines, and 160 entries each for Lumi, Lux and
the shared ones (your own entries don't count; past that, the ones said fewest times, longest ago, go first). Old
entries are removed after a reflection, not on a timer.

No approval card is shown. These are her views, and you can read and change all of them.

### How it comes back

On a reply, at most 2 entries go into her notes, and only when they fit what is being said: the subject is named, or
the meaning is close (`nomic-embed-text`; the comparison is prepared in the background, so a new entry is found by name
first, and with `LUMI_DUO_MEANING=0` only by name). Most turns get none. This applies to the models that get the short
prompt (`conversation.plain`, the gemma4 talking models). A character of your own gets none.

It stays quiet:

- when you're saying something painful or good night, or while a serious moment lasts (see Hard news);
- in Duo also during a game or what-if, and when the line reacts to something that just happened;
- for a joke for 20 hours after it came up, a moment for 24, an open question, plan or interest for 6;
- in Duo, between themselves, for anything said within the last hour (it is still in the talk) and for a view recalled
  in the last 15 minutes. A question about them skips the rest times.

A question about the sisters themselves ("what did you two decide about the lighthouse?") is treated differently from
one about your life (`inner_life.about_them`). For a question about them, what you name comes back even when it is
resting, her note answers it, and the check of her memories about you is skipped. Her notes never count as something she
knows about you. If you ask how things stand between the two ("did you two settle it?"), she also gets her sister's side
and who gave in, or a line saying that whether it was settled isn't in her notes.

In chat, if you leave the subject to her ("tell me something", "I'm bored"), she gets something she has been meaning to
get to. What is kept also counts as something she may say happened between them, in the check for made-up pasts.

## Hard news

In Duo, after your message the talking model rates it from 0 (not at all) to 3 (something terrible): how much is something in your
own life hurting you? It sees your message before it too. It is asked for a message of three words or more that mentions a person
or a word like "hospital", or while the talk is already careful, with a short-prompt model, while the first answer is being
spoken. 2 and up makes the talk careful (`director.Scene.felt`): no new subject and no game news, and nothing is kept from
around that message. They say one thing each and then wait up to ten minutes for you. 0 or 1 means you've moved on. If the
call fails, the word list still works. One plain message after hard news still belongs to it, unless it says you're moving on
("ok back to", "enough of that"); the second one ends it.

The first version asked for one word, CARE or CHAT. It looked right on single messages (40 of 40 caught, 3 of 40 false), and in the
unseen conversations it took a cloud game and a free weekend for heartbreak: they comforted somebody who was fine, and v1.10.3 had
more bad lines than v1.10.2. The rating, on messages used while writing it: 43 of 43 caught, 3 false alarms on 201 ordinary ones. On
80 messages nobody had seen: 35 of 40 caught, 1 of 40 false. It still misses some things said very lightly.

While that mood lasts, each message of yours gets one more small question: is this still about the hard news, or something else? The question
carries the news itself, because "slept on the sofa" says nothing about a divorce by itself. The mood ends when you change the subject or ask for
something normal, or after two hours without a word from you.

### Seeing and changing it

**Characters → Their own** (the Memory page has a "Their own opinions" button that opens it). You can filter by sister,
add, edit, delete one, or delete all. What you add or edit is marked as yours and does not fade. The page is this PC
only (`/api/inner_life`, login and CSRF).

"Remember their own opinions" on the same tab stops both keeping and using: nothing new is kept, nothing comes up,
and curiosity has nothing to look up. What is there stays until you delete it. `LUMI_INNER_LIFE=0` does the same.

### Not the same as memories about you

Memories about you are unchanged, and a fact shared by both sisters still asks for your approval
([security.md](security.md)). While own memory is on, the reflection no longer writes relational memories (the gags,
grudges and promises with an approval card, [lux.md](lux.md)): what is between the two of them is kept here instead.
Relational memories already saved are still read. With own memory off, they are written and ask with a card as before.

## A longer conversation

With a talking model that gets the short prompt, she sees more of the talk (`signals.limits`):

| | Short-prompt model | Other models |
|---|---|---|
| Messages a chat turn reads | 80, growing to 120 before the start moves | 30, growing to 42 |
| Messages kept before older ones are summed up | 150 | 50 |

If Ollama doesn't answer the model check in time, the limit stays as it was. Until it has answered once, nothing is cut,
and a restart loads the long window back.

When she checks a question of yours against what she knows, she also sees what you said earlier in this chat, not just
the last 12 messages (up to about 4,000 characters of your own words; a sister's line is not counted as yours).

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
- you are in Duo mode with Talk to each other on and Duo's "how often" not off (that talk fills the silence; with
  `LUMI_DUO_STREAM=0` this doesn't apply);
- you wrote or spoke in the last 90 seconds, or your last message has no answer yet;
- two of her lines in a row went unanswered (she waits until you're back);
- she started, or chose not to, in the last 15 minutes;
- between 23:00 and 05:00, unless it has been quiet for 30 minutes.

After a restart, before you have said anything, she waits 5 minutes and starts only if you used the mouse or keyboard
in the last 3.

With a short-prompt model she also needs something to say, taken in this order: something that just happened on your
side, something you said was coming up, something of her own, or a note from her web reading. With nothing, she stays
quiet. Whoever has something starts; if both do, they alternate.

"Coming up" needs an event word (interview, exam, flight and the like) and a time ahead in one part of a sentence ("my
interview is tomorrow", "it was moved to Friday"). Questions, requests ("remind me…"), what is already over and what is
off don't count. She asks between 2 and 36 hours after you said it (without the chat archive: only what was said since
she started, after 2 quiet hours). What she has asked about is remembered in `data/tasks/heartbeat_asked.json`, as
hashes with no text.

Other models keep the older prompt, which lets the model decide whether to speak, and only after you have said
something since she started.

## Curiosity (off by default)

**Look things up while you're away.** Off until you turn it on. While on, after 10 minutes without a message, and not in
Gaming Mode, a game or a full-screen app, each of them may search the web for one of her own `interest` entries
(`modules/curiosity.py`, through the same lookups chat uses). It needs "Remember their own opinions" on.

- Only the entry's subject (1 to 3 words) is sent to the search provider. Your profile's interests and your messages
  are not sent.
- A subject is never searched if any word of it is in something you said in the last 30 days (within the newest 2,000
  chat messages). A plain question of yours that isn't about you doesn't count. Subjects about health, law, money or sex
  are never searched, nor are entries you wrote yourself.
- At most two searches a day each, counting those that find nothing. Each subject is searched once.
- A note is a short result with its web address, kept in `data/curiosity.db`. Nothing is posted anywhere. She may
  bring it up later, and the daily brief may include it.

The older `IDLE_CURIOSITY` setting in `constants.py` (search your profile's interests) is still off, and is ignored
while this switch is on.

## Looking at the window in front (off by default)

**Look at the window in front** (`modules/ambient_perception.py`). Off until you turn it on; not loaded in Lite Mode.

It looks only at what is on a list. Everything else (mail, chats, documents, editors, terminals, other web pages) is
left alone:

- games installed in a game folder (not launchers, stores, overlays, recorders, editors, remote desktops or other
  tools found there) and Minecraft;
- media players (VLC, mpv, Spotify and the like);
- art and music tools (Blender, Krita, Audacity and the like);
- in a browser, these sites: YouTube, Twitch, Holodex, Spotify, Netflix, Hulu, Disney+, Bilibili, Niconico,
  SoundCloud, Bandcamp, IMDb, MyAnimeList, AniList, Steam and Crunchyroll.

A listed window is still skipped when its title sounds private (sign-in, payment, bank, health, legal, money, sex,
messages, private window and so on) or PC control may never touch the app. All of this goes by the title and the program. Chrome and Edge
don't always say in the title that a window is private, so a private window on a listed site can be looked at.

- It checks every 2 minutes and looks at most once every 10, only when the window changed.
- It takes the window's own picture, never what lies over it.
- Nothing is looked at in Gaming Mode, a game or full-screen app, Focus, Do not disturb, while she is answering or you
  are speaking, or after 3 minutes without mouse or keyboard input.
- The model they talk with writes one sentence, if it can read pictures; no other model is loaded. A sentence with a
  web address, an `@`, or four or more digits in a row is thrown away.

The picture stays in memory and is not saved or sent off the PC. The sentence is not written to disk by this module and
is gone after 5 minutes, or at once when you turn this off or a window she may not see comes to the front (Lumi's own
page and the Island don't count). While it lasts it can be part of a prompt, so with a cloud chat model the sentence
(not the picture) can be sent there.

## Old fields that stay unused

Each sister's state file (`data/tasks/persona_state/<id>.json`, `modules/persona_state.py`, `modules/autonomy.py`)
still has `goals` and `last_topic`. Nothing reads them into a prompt. `mood` is read by `modules/live_events.py`, to
colour how she reacts to game and chat events. What she means to get to is in `inner_life.db`.

## Results

`scripts/days_compare.py` runs the same few days of talk, a new chat each day, on two versions of the code.
`scripts/duo_compare.py` with `LUMI_TEST_WALL=1` runs its talks in real time.

Everything below compares v1.10.3 with v1.10.2 on the same model (`gemma4:12b-it-qat`), with test material nobody tuned against,
graded blind by two graders (Claude agents, not people) who saw shuffled text without versions. Where two numbers stand together, they are
the two graders. The user's own
blind comparison counts for more, and it was a tie (next section).

| | v1.10.3 | v1.10.2 |
|---|---|---|
| The day after: bad answers of 40 | 7 and 8 | 15 and 16 |
| The day after: clearly picks up what she thought before | 19 | 1 to 2 |
| Stories over three days: bad lines | 19 to 22% | 23 to 24% |
| Talks, second unseen set (10): bad lines | 8.9 and 13.1% | 16.9 and 19.2% |
| ... naturalness, of 10 | 7.0 and 6.7 | 5.8 and 5.4 |
| ... personality, of 10 | 7.3 and 7.2 | 6.3 and 6.0 |
| Questions about you: bad answers of 60 | 9 and 10 | 8 and 9 |
| Ordinary chat: bad answers of 60 | 2 and 5 | 7 and 7 |
| Chat answer, median | 2.9 s | 2.9 s |

### The user's own blind comparison: no clear winner

19 pairs, shuffled, versions hidden: v1.10.3 was better in 10, v1.10.2 in 9 (15 of 19 would be needed to call it more than chance). In the talks it was 8 to 5
for v1.10.3, in the short answers and next-day questions 4 to 2 for v1.10.2. Humor was 9 to 10, every other question 10 to 9. So the graders' clear
preference on the talks was **not** confirmed by the person it's made for. The one comment, about a v1.10.3 talk: the sentences are more fluid,
but it still isn't how people casually speak. That went for both versions, and led to the next section.

### Shorter, looser lines

After that comparison the prompt changed: quick reactions, one-sentence lines and half sentences are part of the mix now, and voice tags are
rarer. Eight more talks and 24 chat messages, written before the change and never tuned on, compare it with v1.10.2:

| | v1.10.3 | v1.10.2 |
|---|---|---|
| Casual, talks, of 10 | 7.0 and 7.4 | 5.0 and 4.3 |
| Casual, chat answers, of 10 | 7.3 and 7.6 | 5.9 and 5.5 |
| Naturalness, talks, of 10 | 5.9 and 6.3 | 5.9 and 6.0 |
| Personality, talks, of 10 | 7.1 and 7.1 | 7.1 and 7.4 |
| Bad lines, talks | 11.4 and 14.2% | 13.1 and 11.9% |
| Bad answers of 24, chat | 3 and 2 | 2 and 2 |
| Words in a line, median (Lumi, Lux) | 11, 11.5 | 18, 19 |

So they sound more casual, and nothing else got better on this set. Two of the chat answers that failed were short to the point of not
explaining enough. The fixed question set of `perf_bench.py talk` gives 70 of 78 points (v1.10.2: 71).

The worst talk of both versions was about a divorce: halfway through, the sisters joked about the sofa and moved on to garage sales. Three things were
wrong. The check saw only the last two messages; "test came back. its the bad kind" was never checked at all; and the mood
ran out after half an hour, which the test's pretend clock reaches during a long silence. After the fix that talk and two new serious ones, twice each,
had no joke, no new subject and no game in them until the host asked. They were read by the developer's agent, not graded blind, and the numbers
in the table are from before the fix.

### The first set of talks went the wrong way

On the first 14 unseen talks v1.10.3 was **worse**: 14.2 and 16.2% bad lines against 9.1 and 10.6%, and personality 6.4 and 6.0 against 7.4 and
6.9. The cause was the first version of the hard-news check (above). It was replaced, frozen, and tested on ten new talks written afterwards;
those are the numbers in the table. In the light talks of the first set, stock comfort ("I'm here", "take your time") was 31 of 575
lines before the change and 3 of 558 after it, against 2 of 631 in v1.10.2. The first set was not graded again.

After that second test one more thing changed: a plain message right after hard news no longer ends the careful mood by itself.
It has tests, but it isn't in the numbers.

### What is better, with examples

**She knows her own mind the next day.** Asked "remind me where you stand on toast":
v1.10.2: "It's a solid breakfast choice, but only if it's actually toasted well."
v1.10.3: "I think toast should be pale. Dark toast is just a mistake people choose to defend." (It was in her notes from the day before.)

**A long talk stays in her head.** Four talks of about an hour ended with three questions each about what the host had said. v1.10.3
got 11 of 12; v1.10.2 got none cleanly. "Whats my brothers name": "I have no idea. You haven't mentioned his name to us yet" became "His name is Ollie."

**Hard news.** The host's father is in hospital: "i keep hearing him try". v1.10.2 brought up chess openings a few lines later. v1.10.3 answered
"That has to be exhausting for you to hear" and then left the quiet alone. Neither grader marked a line in it.

### What isn't

- **Questions about you are no better** than in v1.10.2 (9 and 10 bad of 60 against 8 and 9). The goal of under 1% false claims in the
  long run is far away.
- **Bad news told as a joke** still goes wrong at first. "fun fact i no longer have a job lol" got "That's a pretty clean way to get out of a job". The first
  answer is written before the rating is there. Both versions failed this talk.
- **A game with rules loses them.** In twenty questions they sometimes answer for the host or ask on the wrong side.
- **Three-day stories** are only a little better, and one in five lines there still has something wrong.
- One of 32 notes kept in the test was made up (a liking for a place she never was). The rule that let it in was fixed after the test.
- A talk of half an hour in real time, before the hard-news change, had a made-up memory ("I've heard you play") and far too much
  comfort over a dead cactus somebody had brought back to the shop.

### What it costs

- Context of 16K instead of 8K: 128 MB more video memory. Reading a cold prompt of 3,900 tokens takes 3.3 s, the next turn 0.6 s.
- Looking through her notes: 31 ms in the middle, 264 ms at worst. Writing down a conversation: 14 to 28 s, in the background.
- How games run beside it was not measured as frame rates.

### Voice

- On 88 made clips only `[laughing]` (1.1 s longer) and `[sighing]` (0.7 s) change what Fish Audio says in a way that can be measured. Nothing about
  the voice was changed because of it.
- Speech recognition, synthetic voices only (share of words wrong: clean, noise, far away, strong accent; delay): tiny.en 2.7, 8.5,
  17.3, 89%, 0.3 s; base.en 3.6, 6.4, 11.8, 75%, 0.6 s; small 3.6, 5.5, 7.0, 23%, 1.9 s. A real microphone and real voices were not tested.

### Limits of these tests

- The three-day stories and talks run without the ordinary memory of facts about you, in both versions.
- The graders are language models. They agreed on 96 to 98% of single answers, and less on talks.
- Ten talks are a small sample.
