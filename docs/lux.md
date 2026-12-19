# Lux

Lumi's little sister: a brat who competes with her, keeps a rigged score and goes quiet if you
really ignore her. Her persona is `LUX.md` at the repo root and her backstory is `LUX_LORE.md`,
added to the prompt only when you ask about her past or her sister; edit both freely (`{host}`
becomes your name). Lumi's side of it is the "Little Sister" note in `config/lumi.yaml`.

## Duo: both of them in one chat

The switch above the chat (**Lumi / Duo / Lux**, also on Lumi Island's chat tab) decides who
is there. In **Duo**:

- You message them both; Lumi answers, Lux answers after her, and about half the time Lumi
  comes back once more.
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
- **Let them talk** (or `!duo <topic>`) has the two of them go back and forth for six lines.
  Speaking or typing cuts in; `!duo stop` ends it.

While either of them is writing a line, the web chat's typing bubble shows her name, avatar and
colours (Lux's on her turns, including her interjections), not always Lumi's.

Each has her own name, avatar colour and bubble, and speaks in her own voice (pick Lux's
beside the switch), one after the other. Every extra line is one short call on the model already
loaded. `!duo` is host only. Code: `modules/duo.py`.

## Pacing: snipes, speeches and who waits

Duo lines aren't all the same length any more (`modules/room_manager.py`). Before each line the
room picks a turn type:

| Type | Length | When |
|---|---|---|
| Snipe | one sentence | the room is heated (insults, "no, you", quick short lines), or right after the other one's speech, to answer its ending |
| Monologue | three to six sentences | two lines left in a `!duo` talk and no speech in the last minute; Lumi's own long answers (a story, an explanation) count too |
| Reply | one or two sentences | the line before was a question for her |
| Backchannel | one to three words | 30% of the rest ("mm", "ugh, fine") |

The room also keeps a pace. After a monologue it's **reflective**: the next one waits until the
speech has been spoken to the end, and Lumi takes 500-800 ms before answering you. Three snipes
in a row make it **rapid**: the next snipe is written while the last is still being spoken. A
line written over the other one's voice like that makes it **chaotic**. A Duo monologue streams:
each sentence is spoken as soon as it's written, and the other one hears the first sentence at
once. Lux never waits before answering you.

Turn types are guided more than policed. A snipe is "one quick, snarky sentence" (35 words at
most), a reply 1-3 sentences (60 words), a monologue up to six sentences (180 words). A
monologue that comes back as a single sentence is sent back once ("Your response was too
short…") and the extra sentences are added and spoken; in the stream room a reply under five
words is asked once for a little more. Anything longer stands: concise is fine. A line that
repeats one just said (the small model parrots her sister) is asked for again once, then
dropped;
that goes for Lumi's own answer to a story or explanation too, and a refusal still counts as her
monologue, so Lux still snipes its ending. A snipe that's only filler ("Sure, sure sure.") is asked
for again. When one sister takes a shot at the other (aimed at her, or naming her), or you set
them against each other ("Lux, you're way better than Lumi"), the other one gets one snipe back
before it's your turn again: up to three clap-backs per message from you
(`room_manager.CLAPBACKS`), so they can trade a couple of snipes each.

Each line is also aimed at someone, shown to the model as `[Target: User]`, `[Target: Lumi]` or
`[Target: Lux]`: you right after you speak (and then she must answer you herself, never hand your request to her sister); after Lumi, Lux snipes at her (60%) or turns to you.

The reply delays are `skip_threshold_ms` in the `## Duo Pacing` section of `LUMI.md` (500-800)
and `LUX.md` (0). That section is left out of Lux's prompt.

## Who said what

With three of you in one chat, every line is attributed before either sister sees it
(`duo.attributed`): who said it (you, Lumi or Lux) and who it was for. Duo lines keep their
target on the chat entry (`to`). Your messages are read for a name (only Lux's is to her, only
Lumi's to her; no name in Duo is to both of them). Lumi's own replies are to you. Each sister
sees the last four lines, each starting with who said it, plus a note on who spoke last and the
line she should build on:

    [Anthony]: what are you two arguing about?
    [Lumi]: A technical discussion.
    [Lux]: she's lying, she's bored.

Her prompt says who she is ("You are Lumi. You are talking to your sister Lux and the user
Anthony ..."). Only one of them is active at a time: a turn lock is held from writing a line
until it has been spoken (`[Duo] Lock acquired by Lumi` / `released`), and the urge to speak
doesn't build meanwhile.

She also gets a note on who spoke last and to whom ("The last line was said by Lux, to you.
Lux said it, not Anthony"). In Lumi's own replies, Lux's lines read "(Lux, your little sister,
not Anthony, said to you: ...)" and yours "(Anthony, to Lux:) ...".

## The stream room

In Duo they act like two streamers with one viewer (you). It's on by default;
`LUMI_DUO_STREAM=0` turns it off and Duo goes back to a line or two after each reply.

- **Exchanges, Neuro-and-Evil sized.** After your message Lumi answers and Lux may jump in,
  then they bounce off each other. A shot at the other sister always gets answered (up to
  three times); otherwise each line past the second has a 70% chance of another. Five lines
  without you at most, the last a punchline aimed at you, then they wait.
- **A hidden counter and cooldowns.** At most 8 extra lines (Lux chiming in, comebacks, dead
  air) in any minute. After Lux has said something, she doesn't chime in on Lumi's next reply
  for 15 seconds, so quick messages from you get Lumi alone. Every line waits for the last one
  to be spoken to the end, then a 1-2 second beat: nobody talks over anybody. None of this is
  shown to the model or in the chat (`room_manager.MAX_LINES_PER_MIN`, `CHIME_COOLDOWN_S`,
  `LINE_GAP_S`).
- **Dead air.** Twenty seconds without anyone talking and one of them starts, about what just
  happened or a new topic, and the other may answer. After a wound-down exchange the wait is a
  minute. If you ignore two in a row, they wait for you.
- **Asking Lux.** A message naming only her goes to her, wherever her name is ("well Lux, ...",
  "what do you think, lux?"). A real question gets a real answer, and her backstory comes from
  her lore (`LUX_LORE.md`). Your message ends whatever they were in the middle of.
- **Her profile.** The web **Profiles** page has a Lumi / Lux switch; Lux's tab edits `LUX.md` in
  sections (add or remove them), her backstory and her voice. Her Duo Pacing settings are kept.
- **They look at you.** Once the other sister has spoken, a line is aimed at you half the time
  and at her the rest. The prompt tells them to use you to back them up, or as a prop.
- **One topic.** `[Current Topic: ...]` is what you last said, or what one of them explicitly
  pivoted to ("let's talk about..."). They must stay on it or pivot out loud, and never repeat a
  joke or point already made.
- **You come first.** Typing in the web or Island chat, or starting to talk into the mic, stops
  them before their next line. Talking over a line that's playing is a barge-in, which stops it.
  Nothing starts while you type, while either of them is speaking, in Gaming Mode or in Do Not
  Disturb. The heartbeat's unprompted lines are off while the stream room is on, so the two
  don't both fill the silence.
- In the stream room a bare grunt ("mmhm", "ehh?") is never a whole line: they're asked once
  for a real one.

## What Duo shares and what stays hers

- **Hers alone:** her memories (`lux_memories`, with Lumi's in `neuro_collection`), her persona state file
  (goals, her own mood note, how she feels about Lumi), her voice, her avatar and her prompt.
- **Shared:** core facts you approve to share (`shared_facts`, your name for example, asked through an
  approval card), the relational memories between the two of them (a gag, grudge, promise or argument, each
  sister keeping her own view), the chat history, and the app's one overall mood (`data/mood_state.json`).
- **Across chat channels** (#general, #research, #coding, #gaming) memory and mood carry over: channels
  split topics, not memories. The website's chat caption means channels; Lumi and Lux still keep their own.

## Her art and stickers

Lux has her own avatar and her half of the Alt Rig pack: eight emotes (headshots), four
stickers (full body) and two extra emotes (curious, thinking), plus the older moods that are kept for old messages and servers. See
[the art pack](art-pack.md) for the list, the export workflow (`scripts/build_alt_rig_art.py`) and the
Discord upload list.

Her current look is crimson and silver hair, cat ears, a crimson halo and one crimson crystal wing,
in a black and crimson cropped jacket with a pleated skirt and tall black boots. Note: the look
written into `LUX.md` (and Lumi's `appearance` in `config/lumi.yaml`) still describes the earlier
design with the "ALLIUM" jacket; that text is part of her prompt, so it is left as is until it is
rewritten on purpose.

- **Chat (web and Island):** her messages use her face, and a tagged reply sometimes carries her
  sticker. The web picker has a Lumi set and a Lux set, each split into Emotes, Stickers and More moods.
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

Each sister keeps a small state file, `data/tasks/persona_state/<id>.json`: her goals,
mood, last topic, and how she feels about her sister (trust, annoyance, jealousy, each
0-1) with an intent for her next turn: provoke, comfort or ignore. No model call keeps
it up to date: every Duo line nudges the listener's numbers (a snipe at her raises
annoyance, praise raises trust, you praising her sister makes her jealous). Her intent
then tilts what she does next (more snipes at her sister when she means to provoke her,
replies to her sister when she means to comfort her, lines at you when she's ignoring
her), and one line about it goes in her prompt. Game events reach her the same way, as
an event she filters through her own mood.

How she sounds in Duo is the `## Prosody` section of LUX.md (pause before her lines,
how often she grunts a short reaction); it's a setting, not part of her personality,
and the Personas page keeps it when you save. Lumi uses the defaults.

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
