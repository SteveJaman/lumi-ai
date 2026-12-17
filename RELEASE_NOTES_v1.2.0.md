# Lumi v1.2.0

Cards in the chat, sisters with a "soul container", a calmer avatar, whole-turn memory, and
Lumi playing Minecraft with a goal of her own. Inspired in places by
[AIRI](https://github.com/moeru-ai/airi).

## New

- **Chat cards.** Approvals, agent tasks, timers and screen looks show as cards in the web
  chat instead of log lines. Approve, Deny or Cancel right on the card (keyboard too); a
  task card shows its goal, step, tool and elapsed time. Cards never enter the model's
  history. `LUMI_CHAT_CARDS=0` turns them off.
- **Shared memories ask first.** A memory both sisters read (a grudge, a promise, your
  name) is saved only after you approve its card. Nobody answers: it isn't saved.
  `LUMI_SHARED_MEMORY_APPROVAL=0` saves without asking.
- **Co-op Minecraft.** `!coop on iron pickaxe`: Lumi works on her own goal beside you
  (iron pickaxe, house, diamonds, torches, bed), choosing each order from what the game
  tells her. Your orders come first, a death or low health pauses her, and her progress
  shows in a card with Skip step and Stop co-op. Off until you turn it on; `LUMI_COOP=0`.
- **Speaking profile.** While she talks her idle sway eases out and her eyes settle on
  you, then ease back when she's done. Blinks and glances keep going. Optional
  "Follow speech" nod per avatar (`LUMI_FOLLOW_SPEECH`). `LUMI_SPEAKING_PROFILE=0` for
  the old switch.

## Changed

- **Touch cooldown.** Rapid taps on her avatar give one reaction every 20 s per sister
  (`LUMI_TOUCH_COOLDOWN_S`; `0` is the old per-zone 2 s rule), shared by her VTube
  Studio face and her web face. A tap while she's talking never interrupts her.
- **Whole turns in memory.** The chat window, the 50-message cap and the summary now cut
  between turns (your message, her reply and any Duo lines stay together), so she never
  sees her reply without the message it answered. Same 30 / 50 limits.
- **Soul container.** Each sister's prompt assembly, memory block and reply cleanup run
  through one hook (`persona_registry.persona_transform`, `pre_prompt` / `post_response`),
  so a new persona is a registry row instead of `if` branches. What the model sees is
  byte-for-byte the same.

## Fixes

- Windows: an absolute path outside the workspace (`C:\...`, `C:foo`, UNC) is refused by
  the agent's file tools on every OS.

## For developers

New modules: `chat_cards.py`, `shared_memory_gate.py`, `coop.py`, `emotion_tags.py`. New
socket events `cards_join` / `chat_card` / `card_action`, routes `GET /api/cards` and
`/api/cards/image/<id>`. The SDK protocol and the Event API are unchanged. Every new
setting is in [docs/configuration.md](docs/configuration.md) and `.env.example`.
Screenshots: [docs/screenshots/v1.2](docs/screenshots/v1.2/README.md).

Tests: full suite green on Windows (see the release checklist in the CHANGELOG entry).
