# Shadow Lumi

Lumi's other half: chaotic, villainous as a bit, sarcastic, a little unhinged. Her persona is
`SHADOW_LUMI.md` at the repo root; edit it freely (`{host}` becomes your name).

## Duo: both of them in one chat

The switch above the chat (**Lumi / Duo / Shadow**, also on Lumi Island's chat tab) decides who
is there. In **Duo**:

- You message them both; Lumi answers, Shadow answers after her, and about half the time Lumi
  comes back once more.
- Start a message with her name ("shadow, rate my code") and only she answers.
- **Let them talk** (or `!duo <topic>`) has the two of them go back and forth for six lines.
  Speaking or typing cuts in; `!duo stop` ends it.

Each has her own name, avatar colour and bubble, and speaks in her own voice (pick Shadow's
beside the switch), one after the other. Every extra line is one short call on the model already
loaded. `!duo` is host only. Code: `modules/duo.py`.

## Turning her on

- `!shadow_on` / `!shadow_off` in chat, the **Shadow Lumi** switch on Lumi Island's Home
  (only the Island on the PC running Lumi can flip it), or the switch above the web chat
  (host only), which also picks her voice from your saved voices.
- `!shadow` shows the status. `!shadow voice <saved voice name | Fish Audio id | off>` gives
  her her own voice; until then she uses Lumi's.

While she's on, chat turns use her persona as the system prompt. The model doesn't change:
whatever the router picked for that message answers, so nothing extra loads into VRAM. Agent
mode keeps Lumi's rules. The Island takes a red-dark accent, the floating pet turns red, and
VTube Studio tints the model red (`ColorTintRequest`, undone when she's off).

## Interjections

While Shadow is **off**, after Lumi writes a chat reply there's a 5% chance Shadow butts in
with one snarky sentence about it. It's one short call on the same model, made after Lumi's
reply is written (never while she generates), at most every 180 s, never in Gaming Mode,
never on the cloud model and never on an error reply. Her line is spoken in her voice after
Lumi's sentences, and shows in chat as `[Shadow Lumi] …`.

State: `data/tasks/shadow_state.json` (`active`, `voice`, `chance`, `cooldown_s`; edit
`chance`/`cooldown_s` there). Switches: `LUMI_SHADOW=0` forces her off,
`LUMI_SHADOW_INTERJECT=0` stops interjections. Code: `modules/shadow.py`.
