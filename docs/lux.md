# Lux

Lumi's little sister: a brat who competes with her, keeps a rigged score and goes quiet if you
really ignore her. Her persona is `LUX.md` at the repo root and her backstory is `LUX_LORE.md`,
added to the prompt only when you ask about her past or her sister; edit both freely (`{host}`
becomes your name). Lumi's side of it is the "Little Sister" note in `config/lumi.yaml`.

## Duo: both of them in one chat

The switch above the chat (**Lumi / Duo / Lux**, also on Lumi Island's chat tab) decides who
is there. In **Duo**:

- You message them both and Lumi usually answers first. After that nobody takes turns: whoever has something to say
  says it, or it goes quiet ([conversation.md](conversation.md)).
- **Name one of them** anywhere in your message ("lux, rate my code", "I love Lumi's hair") and
  only she answers: no chime-in, no comeback, and the other one doesn't fill the next minute's
  quiet.
- **Name both** ("Lumi and Lux, who's the better cook?") and both answer, in the order you named
  them. "Lux, tell Lumi ..." has Lux answer and Lumi answer back; comparing them ("Lux cooks
  better than Lumi") gets both. Anything else with both names is judged by one short model call
  that reads the sentence (`duo.judge`); the log says who answers (`[Duo] both named; ...`).
- **The one you name answers, even by voice.** Lumi starts drafting a reply while you're still
  talking (the speculative turn). That draft is dropped when your message names Lux or both of
  them (`prompter._duo_not_lumis`, in `Prompter._claim_speculative`), so "Lux, what's the code I
  gave you?" is answered by Lux, not by Lumi's draft. Duo then picks who answers as above.
- Speech recognition is told their names (`modules/stt_names.py`), so "Lumi and Lux" isn't
  heard as "okay, let me".
- **Pick a topic** (or `!duo <topic>`, `!duo 30m <topic>`) starts a longer talk between them, 10 minutes unless you
  change it. Speak or type and you're in it; they pick it up again afterwards. `!duo stop` ends it.
- **Talk to each other** is a switch beside it (or `!duo off` / `!duo on`). Off stops them at once, mid-line too, and they
  only answer you until you switch it on again. It's remembered, and starting a talk with `!duo <topic>` switches it on.

While either of them is writing a line, the web chat's typing bubble shows her name, avatar and
colours (Lux's on her turns, including her interjections), not always Lumi's.

Each has her own name, avatar colour and bubble, and speaks in her own voice (pick Lux's beside the switch). `!duo` is
host only. Code: `modules/duo.py`, `modules/director.py`.

## Pacing

How a line is said (`modules/room_manager.py`):

| Type | Length |
|---|---|
| Snipe | one sentence, up to 35 words |
| Reply | one to three sentences, up to 60 words |
| Monologue | three to six sentences, spoken as it's written |
| Backchannel | one to three words, often over the other one's voice |

Who speaks and why is the director's part ([conversation.md](conversation.md)). `skip_threshold_ms` in the `## Duo Pacing`
section of `LUMI.md` and `LUX.md` sets how long each waits before answering you. A shot at the other sister can be
answered, at most three times per message from you (`room_manager.CLAPBACKS`).

## Who said what

With three of you in one chat, every line is attributed before either sister sees it
(`duo.attributed`): who said it (you, Lumi or Lux) and who it was for. Duo lines keep their
target on the chat entry (`to`). Your messages are read for a name (only Lux's is to her, only
Lumi's to her; no name in Duo is to both of them). Lumi's own replies are to you. Each sister
sees the last eight lines, each starting with who said it, plus a note on who spoke last and the
line she should build on:

    [Anthony]: what are you two arguing about?
    [Lumi]: A technical discussion.
    [Lux]: she's lying, she's bored.

Her prompt says who she is, and that Lumi is the older sister. One of them has the floor at a time
(`[Duo] Lock acquired by Lumi` / `released`), but the other can be writing her answer meanwhile.

She also gets a note on who spoke last and to whom ("The last line was said by Lux, to you.
Lux said it, not Anthony"). In Lumi's own replies, Lux's lines read "(Lux, your little sister,
not Anthony, said to you: ...)" and yours "(Anthony, to Lux:) ...".

## The stream room

In Duo they act like two streamers with one viewer (you). It's on by default;
`LUMI_DUO_STREAM=0` turns it off and Duo goes back to a line or two after each reply.

- **After your message** they carry on for a while: up to 8 lines without you on normal initiative (2 when off, 4 low,
  14 high), then they leave you the floor. The Duo menu above the chat sets it.
- **Dead air.** Twenty seconds without anyone talking and one of them starts, about what just
  happened or a new topic, and the other may answer. After a wound-down exchange the wait is a
  minute. If you ignore two in a row, they wait for you.
- **Asking Lux.** A message naming only her goes to her, wherever her name is ("well Lux, ...",
  "what do you think, lux?"). A real question gets a real answer, and her backstory comes from
  her lore (`LUX_LORE.md`). Your message ends whatever they were in the middle of.
- **Her profile.** The web **Characters** page has a tab for each sister; Lux's edits `LUX.md` in
  sections (add or remove them), her backstory and her voice. Her Duo Pacing settings are kept.
- **They look at you.** Once the other sister has spoken, a line is aimed at you half the time
  and at her the rest. The prompt tells them to use you to back them up, or as a prop.
- **One topic.** `[Current Topic: ...]` is what you last said, or what one of them explicitly
  pivoted to ("let's talk about..."). They must stay on it or pivot out loud, and never repeat a
  joke or point already made.
- **You come first.** Typing in the web or Island chat, or starting to talk into the mic, stops
  them before their next line. Talking over a line that's playing is a barge-in, which stops it.
  Nothing starts while you type, while either of them is speaking, in Gaming Mode or in Do Not
  Disturb. The heartbeat's unprompted lines are off while you're in Duo with the switch on,
  "how often" not off and the stream room enabled, so the two don't both fill the silence.
- In the stream room a bare grunt ("mmhm", "ehh?") is never a whole line: they're asked once
  for a real one.

## What Duo shares and what stays hers

- **Hers alone:** her memories (`lux_memories`, with Lumi's in `neuro_collection`), her persona state file
  (her own mood note, how she feels about Lumi), her voice, her avatar and her prompt.
- **Shared:** core facts you approve to share (`shared_facts`, your name for example, asked through an
  approval card), the relational memories between the two of them (a gag, grudge, promise or argument, each
  sister keeping her own view), open questions, jokes and moments in their own memory
  ([living-personalities.md](living-personalities.md)), the chat history, and the app's one overall mood (`data/mood_state.json`).
- **Across chats** memory and mood carry over: chats and projects split topics, not memories. Lumi and Lux
  still keep their own.

## Her art and stickers

Lux has her own avatar and her half of the Alt Rig pack: eight emotes (headshots), four
stickers (full body) and two more emotes (curious, thinking), plus the older moods that are kept for old messages and servers. See
[the art pack](art-pack.md) for the list, the export workflow (`scripts/build_alt_rig_art.py`) and the
Discord upload list.

Her current look is crimson and silver hair, cat ears, a crimson halo and one crimson crystal wing,
in a black and crimson cropped jacket with a pleated skirt and tall black boots. Note: the look
written into `LUX.md` (and Lumi's `appearance` in `config/lumi.yaml`) still describes the earlier
design with the "ALLIUM" jacket; that text is part of her prompt, so it is left as is until it is
rewritten on purpose.

- **Chat (web and Island):** her messages use her face, and a tagged reply sometimes carries her
  sticker. The web picker has two groups, Lumi and Lux.
- **Discord:** her replies sometimes attach her sticker. If the server has emoji named
  `lux_<mood>` (upload them from `assets/branding/discord/emoji/`), she reacts with those.

## Turning her on

- `!lux_on` / `!lux_off` in chat, the **Lux** switch on Lumi Island's Home
  (only the Island on the PC running Lumi can flip it), or the switch above the web chat
  (host only), which also picks her voice from your saved voices.
- `!lux` shows the status. `!lux voice <saved voice name | Fish Audio id | off>` gives
  her her own voice; until then she uses Lumi's.
- She used to be called Shadow Lumi: the `!shadow` commands and \"shadow, ...\" still work, and the
  code, state file and `LUMI_SHADOW` switches keep that name.

While she's on, chat turns use her persona as the system prompt. The model doesn't change:
whatever the router picked for that message answers, so nothing extra loads into VRAM. Agent
mode keeps Lumi's rules. The Island takes a red-dark accent, the floating pet turns red, and
VTube Studio is not tinted (no `ColorTintRequest`); the model keeps its own colours.

## Her own avatar (two VTube Studio instances)

Lux can have her own VTube Studio model beside Lumi's. Run a second VTube Studio
instance, load Lux's model in it, and set its API port to **8002** (Settings → "Start
API", port field); Lumi's stays on **8001**. The first time Lumi starts with it running,
that instance asks you to allow "Lux VTS Plugin"; her token is kept in
`data/vts_lux_token.txt`, apart from Lumi's.

- Each line moves the avatar of whoever says it: Lux's lines (in Duo, interjections or
  while she has the chat) lip-sync and get emotion tags on her model, and Lumi's idles
  meanwhile; Lumi's lines move Lumi's. Your own personas use Lumi's avatar.
- If Lux's instance isn't running, Lumi logs once that it isn't, and Lux's lines move
  Lumi's model as before.
- Each connection has its own state: `vts_status` stays Lumi's, Lux's is
  `vts_lux_status` with `"persona": "lux"`.

### Her web avatar while VTube Studio is down

The web chat's fallback panel has a slot for each sister. While Lux's VTube Studio is
closed or reconnecting and she's in the chat (Duo, or Lux has it), her own Live2D model
shows beside Lumi's (or alone, if Lumi's VTS is fine); each slot goes when that sister's
VTS connects again, and Close hides the panel for the tab. Point it at her model folder
in `data/avatars/live2d_lux.json`, the same shape as Lumi's `live2d.json`:

```json
{ "folder": "E:\\...\\Live2DModels\\Lux" }
```

Each face moves only on her own lines (Lumi's also on Lux's while Lux has no face
shown), and a poke on Lux's model gets Lux's reaction. Without that file Lux's slot
never shows; Lumi's model is never used for her.

Since v1.2 each slot follows the same rules as that sister's VTube Studio face:

- **Touch.** One reaction per sister every `LUMI_TOUCH_COOLDOWN_S` (20 s), shared by her
  slot and her VTS model, so poking Lux's slot doesn't use up Lumi's cooldown. Taps while
  either sister is talking are ignored and never cut a line short.
- **Speaking profile.** Each slot's sway eases out and eye contact eases in while that
  sister talks, then back; `LUMI_FOLLOW_SPEECH=lux` makes only Lux nod along with her
  words. See [architecture.md](architecture.md#touch-policy-and-speaking-profile).
- Ports, plugin names and token files are in `constants.VTS_AVATARS`.
  `LUMI_VTS_LUX=0` turns Lux's controller off; Lite Mode starts neither.
- Agent work (pondering, tool poses) shows only on Lumi's avatar.

## What's between them (relational memory)

Since 1.10.3 new entries are written here only while their own memory is off; otherwise what's between them is kept
in [their own memory](living-personalities.md), without a card. Saved entries are still read.

Besides her own memories, each sister remembers what happened between the two of them:
running gags, grudges, promises and arguments. They live in their own collection,
`relational_memories`. Each entry has the shared story plus each sister's own version
of it, and a sister only ever reads her own version (or the shared text), never the
other's. After a stretch where both of them talked, the background reflection makes
one extra call to find these; it writes in the third person, and a line that's just
copied from the chat or written as "I ..." is thrown away (logged in
`data/tasks/discarded_memories.jsonl`). Lux reads them on her turns and in Duo; Lumi
only while Lux is part of the conversation. Past 200 entries the weakest and least
used are dropped.

## How they feel about each other (Milestone 4)

Each sister keeps a small state file, `data/tasks/persona_state/<id>.json`: her mood (old `goals`
and `last_topic` fields are unused) and how she feels about her sister (trust, annoyance, jealousy, each
0-1) with an intent for her next turn: provoke, comfort or ignore. No model call keeps
it up to date: every Duo line nudges the listener's numbers (a snipe at her raises
annoyance, praise raises trust, you praising her sister makes her jealous). Her intent
then tilts what she does next (more snipes at her sister when she means to provoke her,
replies to her sister when she means to comfort her, lines at you when she's ignoring
her), and one line about it goes in her prompt. Game events reach her the same way, as
an event she filters through her own mood.

How she sounds in Duo is the `## Prosody` section of LUX.md (pause before her lines,
how often she grunts a short reaction); it's a setting, not part of her personality,
and the Characters page keeps it when you save. Lumi uses the defaults.

The state files are written atomically with a `.bak` first.
`scripts/migrate_persona_state.py` shows what it would create from older data (dry run),
`--apply` writes the files, `--rollback lux` (or `all`) restores the backups.
`LUMI_TOM=0` turns all of this off.

## Interjections

While Lux is **off**, after Lumi writes a chat reply there's a 5% chance Lux butts in
with one snarky sentence about it. It's one short call on the same model, made after Lumi's
reply is written (never while she generates), at most every 180 s, never in Gaming Mode,
never on the cloud model and never on an error reply. Her line is spoken in her voice after
Lumi's sentences, and shows in chat as `[Lux] …`.

State: `data/tasks/shadow_state.json` (`active`, `voice`, `chance`, `cooldown_s`; edit
`chance`/`cooldown_s` there). Switches: `LUMI_SHADOW=0` forces her off,
`LUMI_SHADOW_INTERJECT=0` stops interjections. Code: `modules/shadow.py`.
