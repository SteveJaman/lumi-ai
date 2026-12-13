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
- Start a message with her name ("lux, rate my code") and only she answers.
- **Let them talk** (or `!duo <topic>`) has the two of them go back and forth for six lines.
  Speaking or typing cuts in; `!duo stop` ends it.

Each has her own name, avatar colour and bubble, and speaks in her own voice (pick Lux's
beside the switch), one after the other. Every extra line is one short call on the model already
loaded. `!duo` is host only. Code: `modules/duo.py`.

## Her art and stickers

Lux has her own avatar and 17 stickers, built by `python scripts/build_art_assets.py` from
`assets/branding/Lux_Separated_Art_Assets/`. The build puts each one on an even white sticker
border like Lumi's (the source cut-outs have a ragged edge).

Her look, written into `LUX.md` so she describes herself the way the art shows her: crimson twin
tails with an X clip, cat ears, a crooked pink halo, one pink eye and one amber, pink crystal
wings, and an oversized black "ALLIUM" jacket over a white shirt and red tie. Lumi's own look
(silver-white hair with a mint streak, ice-blue eyes, a mint halo, ice wings and a white
"ALLIUM" jacket) is in `config/lumi.yaml` under `appearance`.

- **Chat (web and Island):** her messages use her face, and a tagged reply sometimes carries her
  sticker. The web picker has a Lumi set and a Lux set.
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
VTube Studio tints the model red (`ColorTintRequest`, undone when she's off).

## Interjections

While Lux is **off**, after Lumi writes a chat reply there's a 5% chance Lux butts in
with one snarky sentence about it. It's one short call on the same model, made after Lumi's
reply is written (never while she generates), at most every 180 s, never in Gaming Mode,
never on the cloud model and never on an error reply. Her line is spoken in her voice after
Lumi's sentences, and shows in chat as `[Lux] …`.

State: `data/tasks/shadow_state.json` (`active`, `voice`, `chance`, `cooldown_s`; edit
`chance`/`cooldown_s` there). Switches: `LUMI_SHADOW=0` forces her off,
`LUMI_SHADOW_INTERJECT=0` stops interjections. Code: `modules/shadow.py`.
