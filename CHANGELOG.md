# Changelog

All notable changes to Lumi. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and versions follow [Semantic Versioning](https://semver.org/). Each version links to its full
release notes; module and setting names are the ones in [CLAUDE.md](CLAUDE.md) and [docs/](docs/README.md).

## [1.2.0] - 2026-12-17

### Added
- Stateful chat cards (`modules/chat_cards.py`, `web/chat_cards.js`): approval, agent task,
  timer, image and co-op cards after their message; `cards_join` / `chat_card` /
  `card_action`, `GET /api/cards`, `/api/cards/image/<id>`; `data/tasks/chat_cards.json`.
  `LUMI_CHAT_CARDS`.
- Shared-memory approval (`modules/shared_memory_gate.py`): `save_relation` and
  `add_shared_fact` ask through a `share_memory` card (never always-allowed);
  `data/tasks/shared_memory_decisions.jsonl`. `LUMI_SHARED_MEMORY_APPROVAL`,
  `LUMI_SHARED_MEMORY_APPROVAL_TIMEOUT_S`.
- Soul container: `persona_registry.persona_transform(persona_id, stage, payload)` with
  `pre_prompt` / `post_response` chains, `register_transform`, a 50 ms budget, no model calls;
  `modules/emotion_tags.py`; `other()` / `duo_key()`.
- Co-op Minecraft (`modules/coop.py`, `!coop`): her own goal from game events, orders through
  `GameManager.send_directive`, progress card. `LUMI_COOP`.
- Speaking profile in `VtubeStudio.compute_frame` (VTS and web): eased sway and eye contact,
  per-avatar Follow speech. `LUMI_SPEAKING_PROFILE`, `LUMI_FOLLOW_SPEECH`.

### Changed
- Avatar touch: one gate per avatar (`avatar_touch.gate_for`) shared by her VTS and web faces,
  one reaction per `LUMI_TOUCH_COOLDOWN_S` (20 s), nothing while a reply plays.
- History eviction by whole turns (`signals.split_turns`): window, cap, hard cap, summary and
  boot load cut between turns; limits unchanged (30 / 50 / 200).
- Duo and the chat reply cleanup go through the persona hook; outputs unchanged (snapshot test).
- Island 1.2.0.

### Fixed
- `agent_tools._safe_path` refuses absolute paths outside the workspace on every OS
  (drive-relative `C:foo` and UNC included).

Notes: [RELEASE_NOTES_v1.2.0.md](RELEASE_NOTES_v1.2.0.md)

## [1.1.2] - 2026-12-15

### Added
- Two-slot web fallback avatar: Lux's own Live2D model shows beside Lumi's in the chat while
  her VTube Studio (port 8002) is down and she's in the chat (Duo or Lux). Model folder in
  `data/avatars/live2d_lux.json`; routes `/api/avatar/live2d/lux/{status,file/...}`.
- `/api/status`: `chat_mode` and `vts_lux` (`state`, `detail`, `connected`).
- `StageMotion(persona=...)` and the `avatar_frame_lux` socket event; `avatar_stage_on/off`,
  `avatar_touch` and `avatar_reaction` carry `who` (absent means Lumi, so old clients still work).

### Changed
- Each web avatar's mouth moves only on her own lines (`signals.speaking_as`); Lumi's still
  moves for Lux while Lux has no face on screen.
- `web/live2d-stage.js` draws every model of a panel on one shared canvas (`mount(host, {scene})`),
  which resizes with its element, not only with the window.

### Fixed
- A second Live2D canvas drew nothing: `pixi-live2d-display` keeps one global shader set tied
  to the first WebGL context.

Notes: [RELEASE_NOTES_v1.1.2.md](RELEASE_NOTES_v1.1.2.md)

## [1.1.1] - 2026-12-15

### Fixed
- Duo: Lumi's speculative draft was claimed before name routing, so a message naming Lux got
  Lumi's reply. `prompter._claim_speculative` drops it when Lux or both are named.
- Speculative drafts that are empty, errored, unbuilt or echo the system prompt are rejected
  (`speculative.unusable`, `echoes_prompt`).
- `duplex.trails_off` no longer holds a final ending in `?`/`!`, or a period on
  that/I/we/you/they (`ENDS_A_SENTENCE`).
- Web typing bubble names whoever is writing (`/api/status` `thinking_speaker`).
- Relational recall reads entries directly when Chroma's vector index lags a fresh write.

Notes: [RELEASE_NOTES_v1.1.1.md](RELEASE_NOTES_v1.1.1.md)

## [1.1.0] - 2026-12-15

### Added
- Split speech: continuation window (`CONTINUATION_S`, 2.5 s) and trail-off hold
  (`HOLD_REPLY_S`, 1.5 s); only strong words barge in; `[Turn]` timing log.
- Lux's own `HybridIndex` (`lux_memory`) with ownership checks on recall.
- Second VTube Studio controller for Lux (port 8002, `vts_lux_status`, `LUMI_VTS_LUX`).
- Persona registry (`modules/persona_registry.py`) and relational memory
  (`relational_memories`, per-sister views).
- Autonomy layer, no model calls: persona state files, theory of mind, `LiveEvent`,
  `## Prosody` (`LUMI_TOM`); `scripts/migrate_persona_state.py`.

### Changed
- Curiosity notes have an owner; each sister surfaces only her own.

Notes: [RELEASE_NOTES_v1.1.0.md](RELEASE_NOTES_v1.1.0.md)

## [1.0.1] - 2026-12-14

### Security
- Minecraft bot control API (127.0.0.1:5058) requires `X-Lumi-Token` (`MC_API_TOKEN`).

### Added
- Chat archive in SQLite with "Load older messages"; socket push instead of history polling.
- Web avatar while VTube Studio is down; Lite Mode for small GPUs and Raspberry Pi.
- `actions/force` in the SDK; `pip install ./sdk`.

### Fixed
- Discord voice survives DAVE resets and reconnects; barge-in ignores coughs; memory
  reflection drops her own words.

Notes: [RELEASE_NOTES_v1.0.1.md](RELEASE_NOTES_v1.0.1.md)

## [1.0.0] - 2026-12-14

First complete release: Lumi and Lux together (profiles, Duo routing, separate memories),
custom personas, voice and loop fixes, and a phone-ready web app.

Notes: [RELEASE_NOTES_v1.0.md](RELEASE_NOTES_v1.0.md)

[1.1.2]: https://github.com/SteveJaman/lumi-ai/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/SteveJaman/lumi-ai/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/SteveJaman/lumi-ai/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/SteveJaman/lumi-ai/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/SteveJaman/lumi-ai/releases/tag/v1.0.0
