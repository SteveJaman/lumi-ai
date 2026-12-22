# CLAUDE.md — working on Lumi

Lumi is a local AI companion (voice, VTuber avatar, games, tools) written in Python.
`main.py` boots the modules; `modules/prompter.py` runs every model turn. This file is
what a Claude Code session needs to work on the repo cold. Read it fully before editing.

## Environment

- Windows 11, RTX 2080 Ti (11 GB VRAM, shared by Ollama, vision, STT and games).
- Python: the **`lumi` conda env**, Python 3.11. `python` on PATH is a *different*
  interpreter (3.12, system). Always call it explicitly:
  `C:/Users/anguy/anaconda3/envs/lumi/python.exe`
- Models are served by local Ollama at `http://127.0.0.1:11434` (not `localhost`).
- Run the full suite (≈4 min):
  `C:/Users/anguy/anaconda3/envs/lumi/python.exe -m pytest tests -q -p no:cacheprovider -rfE`
- Pre-harness baseline (recorded in `data/tasks/baseline_tests.txt`): **829 passed,
  1 failed**. The harness added `tests/test_harness_*.py` and `tests/test_mode_shapes.py`.
- Current count (v1.4.0): **3029 passed, 1 skipped, 0 failed** on Windows (with
  `data/memories/sdk_token.txt` present; in a fresh worktree without it,
  `tests/test_minecraft_governor.py` gives 6 errors, since the file only exists after Lumi has run once).
  Skips are optional installs (`sqlite_vec`, the Minecraft bot's `node_modules`). There are no known failures. Any failure is a regression.

## Repo map (the parts that matter for the agent)

| Path | What it is |
|---|---|
| `modules/prompter.py` | Every turn. `run_conversational` (chat mode), `run_agent_turn` (agent mode), `_run_tool` (tool dispatch + approval gate), `_confirm` (HITL approval) |
| `modules/agent_tools.py` | Built-in tools (`read_file`, `write_file`, `list_dir`, `search_files`, `run_command`, `run_in_terminal`), `CONFIRM_REQUIRED_TOOLS`, `_safe_path` sandbox |
| `modules/llm_providers.py` | `chat_sync(model, messages, tools=…)` → `LLMResponse` for Ollama / OpenAI-compatible / Anthropic |
| `modules/hitl_server.py` | Approval UI bridge (web/island); terminal y/n fallback |
| `modules/harness/` | The autonomous agent harness (spec below) |
| `sdk/`, `modules/sdk.py` | External SDK (Neuro-SDK wire format). **Do not change the protocol** |
| `plugin/` | SDK client processes (reference plugin, Minecraft agent, Voyager submodule) |
| `data/memories/` | ChromaDB memories, users.db, session state (gitignored) |
| `data/tasks/`, `data/hooks/`, `data/workflows/` | Harness persistence, hooks, workflow scripts |
| `LUMI.md` | Lumi's own behavioral rules + the `## Model` config the harness reads |
| `modules/activity_feed.py`, `modules/activity_wiring.py` | Agent Activity Feed (dashboard + Island) and the boot wiring for the Cove-style extras (`docs/activity-feed.md`) |
| `modules/event_server.py` | Local Event API on **127.0.0.1:5057** (`POST /notify`, `POST /progress`, `GET /health`); CLI `scripts/lumi-notify.cmd`, `scripts/lumi-progress.cmd` |
| `modules/mc_token.py`, `sdk/examples/minecraft/control_auth.js` | bot.js's control API is on **127.0.0.1:5058** (5057 is the Event API) and answers only Lumi: `X-Lumi-Token: MC_API_TOKEN` (made on first use, kept in `.env`, passed to bot.js and the game agent at spawn, never printed) on every route, no CORS, any `Origin` refused, localhost `Host` only. The `:5002` dashboard forwards for its page (`/bot/*`). Tests use `MC_API_TOKEN=test-mc-token` (`docs/security.md`) |
| `modules/chat_archive.py` | Every chat message in SQLite (`data/tasks/chat_archive.db`, WAL) as it lands (`signals._History` append; `sync` on save picks up streamed replies), each entry tagged `archive_id`; `GET /api/history/older?before_id=&limit=50` (phone allowed) and Island `chat_history` page back per channel; web and Island "Load older messages". `LUMI_CHAT_ARCHIVE=0` off (off in tests) |
| `signals.py` history window, `modules/sqlite_util.py` | The model sees the last `HISTORY_WINDOW` (30) messages within `WINDOW_CHARS` (`signals.recent_window`, chat and legacy agent turns); the reply paths keep at most `SUMMARIZE_AT` (50) with `signals.cap_history` (never a bare `history[-20:]`), and `add_message` past 50 summarizes all but the last 30. v1.2: every cut is whole turns (`signals.turn_starts`/`split_turns`/`_turn_cut`: your message plus everything after it until your next; the window, `cap_history`, the 200 hard cap, `quantize_history` and `load_history`), still counted in messages; a newest turn bigger than the window falls back to its newest messages. The memory reflection drops facts in her own voice or only in her own lines (`memory._self_echo`) and follows the last message reflected on by identity. Every Lumi SQLite file opens through `sqlite_util.connect` (WAL, `synchronous=NORMAL`, 5 s busy timeout) |
| `sdk/pyproject.toml`, `actions/force` | `pip install ./sdk` gives `lumi_sdk` (imports inside `sdk/` are relative; Lumi still imports `sdk`). `actions/force` (`SDKServer._handle_force`): approved client, its own actions only, one at a time; `_choose_forced` makes one tools-only model call (text-call recovery, one retry), then the normal invoke with `is_action_allowed` and `action_needs_confirm` (approval card; none open means no). Invoke timeout (1-300 s): the action's `timeout_s` (wire extension) else `LUMI_SDK_INVOKE_TIMEOUT_S` (environment / `.env`) else `invoke_timeout_s` in LUMI.md `## SDK` else 30. Additive only (`sdk/README.md`) |
| `modules/discordClient.py` voice health | `DaveDecryptor` reads the connection's DAVE session on every frame (a new one: `dave_resets`+1), `dave_frame_drop_pct` in `!voice_stats`/`!voice_debug`; `_reconnect` rebuilds voice client and sink (only Whisper is reused; never reattach an old sink); `discord_extras.VoiceWatch` reconnects after two ≥150-frame windows at ≥80% drops or 15 s down (60 s apart, 3 an hour, then gives up until `!voice_reconnect`) (`docs/discord-voice.md`) |
| `lumi_platform/`, `pyproject.toml` | Cross-platform step 1 (`docs/cross-platform-plan.md`): `lumi_platform` (not `platform`: that would hide the stdlib module) has one adapter per OS (`windows.py`, `macos.py`, `linux.py`) with `PROBES` per capability; `feature_available(id)` / `unavailable_reason(id)` ("Desktop tools: not available on macOS yet") gate desktop tools, the mic mute hotkey, clipboard and notification watchers; `idle_seconds()` serves the phone relay; boot prints `PLATFORM: …`, the Connections card lists the same. `LUMI_PLATFORM=macos|linux` pretends (tests). `pyproject.toml` install profiles (core deps, extras `voice`/`discord`/`avatar`/`desktop`/`gpu-cuda`/`dev`/`all`; metadata only, version from `constants.LUMI_VERSION`); `requirements.txt` still drives the installers and updater, `tests/test_pyproject.py` keeps both in step. `lumi_platform.extras.load_optional` gives main.py a switched-off `NotInstalled` stand-in for Discord, VTube Studio and the mic when their extra is missing (`FEATURES: …` line). `requirements.lock.txt` is UTF-8 |
| `modules/lite_mode.py`, `modules/rag/vec_store.py` | Lite Mode: under 6 GB VRAM (`LUMI.md` `vram_gb` or nvidia-smi), `LUMI_ENV=pi`, an ARM board with no NVIDIA GPU, or `LUMI_LITE=1` (`LUMI_LITE=0` forces full; set in tests). `constants.py` applies it before modules copy names: one small model (`lite_models` in `LUMI.md` `## Model`, else qwen2.5:1.5b / llama3.2:1b) for chat, agent, roster roles (not Claude Code) and the harness chains (`harness/config._lite_model`); Piper voice when set up (`VOICE_ENGINE = "piper"`, `tts._fetch_piper`); no VTube Studio module; avatar status endpoints report no model; HybridIndex vectors in sqlite-vec when installed. Boot prints `PROFILE: …` (`docs/lite-mode.md`) |
| `modules/duplex.py` v1.0.1, `_clause_cut` | Barge-in commits after `BARGE_IN_COMMIT_MS` (1200, `LUMI_BARGE_IN_COMMIT_MS`) of voiced words, or at once on "wait"/"stop"; a short final (≤2 words under the commit time) is dropped. The echo guard also correlates the mic's loudness envelope with her playback reference (`EchoGuard.correlates`, `PlaybackLevel.samples`). `_SpokenStream` speaks a reply's first clause at once and cuts run-on sentences at a clause (`LUMI_TTS_CLAUSES=0` off). Split speech: talking again within `CONTINUATION_S` (2.5 s) of your last final continues that turn (no barge-in except wait/stop/hold on/actually; she finishes her line and yields, `TTS.yield_turn`); a trailing-off final holds the message (and the model call) `HOLD_REPLY_S` (1.5 s) (`duplex.TurnHold`, `MicInput._deliver`); `duplex.trails_off` doesn't hold a final ending in "?" or "!", nor one ending with a period on that/I/we/you/they (`ENDS_A_SENTENCE`); `[Turn]` timing lines in `modules/turn_log.py` (`LUMI_TURN_LOG=0` off, off in tests) |
| `single_instance.hold_data_lock` | Memory takes an OS lock on `data/memories/.lumi.lock`; a second process opening her memory gets a red warning (not an exit). Rejected self-reflections are tagged `discarded_self_reflection` in the log and `data/tasks/discarded_memories.jsonl`. `LUMI_DATA_LOCK=0` (tests) skips the lock |
| Chat push (`signals._History` listeners, `SocketIOServer._on_history`) | The web chat gets `chat_message` / `chat_edit` / `chat_reset` over socket.io, one event per history change (no `web_message`, no history polling loop); a streamed reply calls `history.touched(entry)` per sentence, `save_history` tells any other in-place edit. The Island gets `chat_edit` too. `/api/history` is read on entry, after a reset, and every 1.5 s only while the socket is down |
| `modules/vtubeStudio.py` avatars | Two VTube Studio controllers (Milestone 2): Lumi's on 8001 (`vts_status`, old token file) and Lux's on 8002 (`persona="lux"`, "Lux VTS Plugin", `data/vts_lux_token.txt`, its state as `signals.vts_lux_*` and `vts_lux_status`); `constants.VTS_AVATARS`, `LUMI_VTS_LUX=0` off. `vtubeStudio.pick(modules, speaker)` gives the speaker's controller (Lumi's when Lux's isn't running); TTS sets `signals.speaking_as` per line so only that avatar talks; the module map keeps `vtube_studio` for Lumi's, `vtube_studio_lux` for Lux's (`docs/lux.md`) v1.2: touch policy (`avatar_touch.gate_for(avatar)` shared by her VTS and web faces, one reaction per `LUMI_TOUCH_COOLDOWN_S` (20), none while a reply plays) and speaking profile in `compute_frame` (sway eases out and eye contact in, blinks and saccades kept; `LUMI_SPEAKING_PROFILE=0` old switch; per-avatar `LUMI_FOLLOW_SPEECH` nod) |
| `web/vts-fallback.js` | While VTube Studio is closed or reconnecting (`vtubeStudio._announce_status` pushes `vts_status`), her Live2D/VRM web avatar shows in a chat panel; it goes when VTS connects, Close hides it for the tab; nothing without a model, at boot, or when VTS is off in Lumi. Two slots: Lux's own Live2D model (`data/avatars/live2d_lux.json`, `/api/avatar/live2d/lux/status|file/...`) shows beside Lumi's while Lux's VTS is down (`vts_lux_status`, `/api/status` `vts_lux`) and she's in the chat (Duo or Lux; `chat_mode`, `lumi:chatmode`); her frames are `avatar_frame_lux` (`StageMotion(persona="lux")`), each mouth moves only on her own lines (Lumi's also on Lux's while Lux has no face shown). Both models draw on one shared canvas (`live2d-stage.js` `scene`): the Live2D plugin's global shader set can't draw on a second WebGL context |
| `modules/job_tracker.py`, `modules/job_search.py`, `modules/job_kits.py`, `modules/job_apply.py` | Job tracker: resume -> matches from public boards and LinkedIn/Handshake/Indeed job-alert emails (never logins or scraping) -> applications whose status follows the user's mail; bulk actions; Claude-CLI resume + cover letter kits; a form filler that never clicks, presses Enter or submits, and skips sensitive questions; web Jobs page, Island `job_update`/`job_kit` popups (`docs/job-tracker.md`) |
| `modules/robinhood.py` | Each Lumi user's own Robinhood, read only: OAuth (PKCE, dynamic registration) to Robinhood's agent MCP server, only read tools listed or called, web Robinhood page (`docs/robinhood.md`). Never add trading or money tools |
| `modules/trading_scanner.py` | Preview-only signal scanner on the read-only Robinhood data: EMA20/VWAP/RSI14 on 15m + daily bars, $25/$50 sizing, +4%/−2% brackets, JSON log with matches `PREVIEWED`; `ExecutionAdapter` with only `PreviewAdapter` built in; `run_trade_scanner` everyday tool, weekday schedule, Robinhood page card (`docs/trading-scanner.md`). Never add order code |
| `modules/vts_toggle_manager.py`, `modules/vts_personality_animator.py` | Avatar accessory toggles (defaults + LUMI.md `## VTube Studio Toggles`, fired by key combo, state tracked, `vtube_set_expression` / alias `vts_toggle_accessory`) and the mood attitude layer (mood_engine -> smug/annoyed/sleepy/curious offsets and mischief flicks, added in `compute_frame`) (`docs/vts-toggles-and-attitude.md`) |
| `modules/claude_hooks.py`, `modules/quick_timer.py`, `modules/sports.py`, `modules/system_status.py`, `modules/cove_routes.py`, `modules/github_ci.py`, `modules/notification_mirror.py`, `modules/file_shelf.py`, `modules/holodex.py`, `extension/` | More Cove parity: Claude Code hooks (live sessions, recap, permission prompts as Lumi approval cards that defer to Claude Code when unanswered; `scripts/install_claude_hooks.py`), `lumi-run` and `/event`, quick timers, class links + Join + due soon (in `calendar_awareness.py`), ESPN scores, camera/mic dot, battery and Bluetooth; GitHub Actions (Re-run/Deploy only from dashboard buttons), opt-in Windows notification mirror and clipboard (memory only), file shelf/finder/converter, Claude Code reply, Holodex favorites card (HOLODEX_API_KEY, read only), chat-tab browser extension (`POST /browser` needs extension Origin + pairing token) (`docs/activity-feed.md`) |
| `modules/rag/`, `scripts/rag_eval.py` | Retrieval for memories and the library: `HybridIndex` keeps `nomic-embed-text` cosine vectors (`<name>_v2`) and an SQLite FTS5 keyword table (`data/memories/rag_index.sqlite3`) beside the Chroma collection, which stays the store of record; built in the background, used once 90% embedded, else Chroma's own vectors. Ranking is close vector matches first, then keyword hits (`fusion.vector_first`; RRF lost on the eval). `recall_memory` ranks by relevance; one `search_library_text` serves chat and agent mode. `LUMI_RAG_VECTORS=0` (set in tests) skips Ollama. `rag_eval.py` scores the synthetic set or your own `data/tasks/rag_eval.jsonl` (`docs/rag-upgrade.md`) |
| `modules/live_knowledge.py` | Chat-mode lookups and news: `needs_lookup` (no model call) picks messages that need outside facts, `lookup` runs Wikipedia + plain-HTTP Bing (Firefox fallback) + wttr.in beside the router within `LUMI_LOOKUP_BUDGET_S`, and `news_block` adds Google News headlines refreshed in the background; both go in the chat system prompt as data. Off in tests via `tests/conftest.py` (`docs/live-knowledge.md`) |
| `modules/router.py`, `modules/researcher.py` | Chat-mode model roster (LUMI.md `## Model Roster`): patterns, then a resident `qwen2.5:1.5b-instruct` classifier (200 ms budget, CASUAL on timeout) sort each message into CASUAL / RESEARCH / REASONING / CODE_LIGHT / CODE_HEAVY, and its model and keep_alive answer it (CODE_HEAVY offers Claude Code). RESEARCH goes through the researcher: `web_rag` ChromaDB notes embedded with `nomic-embed-text`, memory only / web only / hybrid. `LUMI_MODEL_ROSTER=0` turns it off; off in tests (`docs/model-roster.md`) |
| `modules/quick_math.py` | Lumi's calculator: plain arithmetic questions are solved exactly without a model (router sorts them CASUAL, `gather_injections` adds an `EXACT MATH` block, agent mode answers them as a chat turn) and the `calculate` agent tool (no approval). AST-only, nothing executed, results over 2,000 digits refused |
| `modules/duo.py` | Lumi and Lux in one chat: the **Lumi / Duo / Lux** switch (web chat bar, Island chat tab; `POST /api/stage/shadow {mode}`, `shadow_set {mode}`). In Duo she answers after each chat reply (Lumi sometimes comes back); a message naming only one of them goes to her alone (`duo.named`: no chime-in, no comeback, no dead air for `SOLO_HOLD_S`), one naming both (or "you two") is judged by one short model call (`duo.judge`: who answers, who first; the second answers via `second_answer`), `!duo <topic>` / "Let them talk" makes them talk between themselves, `!duo stop`; one conversation at a time (a new one retires the older and waits for it to stop; counters and lock released in `finally`); lines are history entries with `speaker: "shadow"`, shown to the other one as said-to-you, spoken one at a time. `modules/room_manager.py` gives each line a turn type (1-3 word backchannel, one-sentence snipe, 3-6 sentence monologue that streams by sentence, reply) and a target (`[Target: User|Lumi|Lux]`), and keeps the pace (REFLECTIVE after a monologue: wait for it to end, Lumi 500-800 ms before answering you; RAPID after three snipes; CHAOTIC on overlap); delays are `skip_threshold_ms` in `## Duo Pacing` of LUMI.md / LUX.md. The stream room (`LUMI_DUO_STREAM=0` off, off in tests): at most 8 lines without you (a shot at the other sister is answered, up to 3 clap-backs; otherwise 70% for each line past two; the last a punchline at you; then locked until you speak or 60 s pass), a hidden counter (8 extra lines a minute, Lux chimes in on Lumi's reply only 15 s after her last line, a 1-2 s beat after each line is spoken), an urge to speak starts a new exchange (`room_manager.UrgeScorer`: each sister's 0-1 score rises 0.05/s in quiet, +0.3 when you mention one of her interests (`## Interests` in LUMI.md / LUX.md, else defaults; her name counts), −0.1/s while you type or talk, 0 when she speaks; past 0.8 she goes first via `DuoStream`/`dead_air_monitor`; at most 2 unanswered, none before you've spoken or 15 min after, none for 5 min after "stop"), targets you 50%, `[Current Topic: ...]` anchor; typing (`POST /api/chat/typing`, Island `chat_typing`) or starting to talk stops their next line; the heartbeat stays quiet in Duo. Who said what: `duo.attributed` labels every line with speaker and addressee (entries keep `to`), each sister sees the last 4 lines as `[Lumi]: ...` / `[Lux]: ...` / `[<host>]: ...` (`CONTEXT_LINES`) plus a last-line note and an `IDENTITY` line, and Lumi's reply labels Lux's lines "not <host>". One sister at a time: `room_manager.TURN` is held from a line's generation until it has been spoken (`[Duo] Lock acquired/released by ...`); while held the urges freeze and dead air waits, and a dead-air start resets both urges. Duo lines (only) send Ollama `frequency_penalty`/`presence_penalty` 0.5 and `repeat_penalty` 1.15 (`duo.PENALTIES`); her own name as an opening address and her own recent phrase are redone (`docs/lux.md`). Speculative drafts: `Prompter._claim_speculative` drops one when the message names Lux or both (`prompter._duo_not_lumis`) so the routing picks who answers, and `speculative.unusable(run)` rejects an empty, errored, unbuilt or prompt-echoing (`echoes_prompt`, 40+ chars) draft (`[Speculative] dropped: <reason>`). Typing speaker: `/api/status` `thinking_speaker` (`lumi`/`shadow`/"", `socketIO._thinking_speaker`), `ai_thinking` is also true while `signals.duo_thinking` is set (Duo lines and `shadow._interject`), and the web typing bubble in `web/app.js` shows Lux's name, avatar and styling on her turns |
| `modules/chat_cards.py`, `web/chat_cards.js` | Stateful chat cards (v1.2): approval (hitl observer; buttons answer via `hitl_server.resolve_threadsafe`), agent task (activity_feed listener: goal, step, tool, elapsed), timer (Cancel via `quick_timer`) and image (screen look, thumbnail in memory only) cards, drawn after their anchor message (archive_id), one bubble per anchor + tool. Not history: the model never sees them. `data/tasks/chat_cards.json` (last 200); pending approvals become expired after a restart; socket `cards_join`/`chat_card`/`card_action` (host only), `GET /api/cards`; an open chat counts as an approver. `LUMI_CHAT_CARDS=0` off, off in tests |
| `modules/coop.py` | Co-op Minecraft (v1.2): `!coop on [goal]|off|goal|skip`; her own goal as a plan of ordinary orders (`GOALS`), chosen by rules from the agent's status line and events (`sdk/server.py` `_coop` -> `observe_soon`, MinecraftAgent status and events, MinecraftBot events only; your order first, death/low health/danger hold, done->next, failed twice->skip, lost after 180 s->resend, one order per 20 s), sent through `GameManager.send_directive(source="lumi")` (token path), progress in one `coop` chat card (Skip step / Stop co-op). Off by default and then a no-op; `data/tasks/coop_state.json`; `LUMI_COOP=0` off (off in tests). No plugin or bot.js changes |
| `modules/temporal_memory.py` | Recent rhythm: the last 5 user messages with the mood_engine state at each, summed up in one `[RECENT RHYTHM]` line in the chat prompt (template, no model call; `data/tasks/temporal_buffer.json`; `LUMI_TEMPORAL=0` off, off in tests) |
| `modules/shadow.py`, `LUX.md` | Lux: `!lux_on`/`!lux_off` or the Island Home switch swap the chat persona for `LUX.md` on the same router-picked model (agent mode keeps Lumi's); while off, a 5% chance (180 s cooldown, not in Gaming Mode, not cloud) of one snarky line after a reply, spoken in her own Fish voice (`VoiceLine` carries the reference id through `tts_queue`). Red Island accent, red pet (VTube Studio is not tinted). `data/tasks/shadow_state.json`; `LUMI_SHADOW=0`, `LUMI_SHADOW_INTERJECT=0` (both off in tests) (`docs/lux.md`) |
| `modules/heard.py` | Barge-in keeps only what you heard: the prompter notes each sentence it sends to the voice, TTS reports lines that played to the end, and a cut-off reply's history entry becomes those sentences plus `[Interrupted by user]` (mid-writing in the prompter, after writing in `TTS.interrupt`) |
| `modules/memory.py` namespaces | Lumi's memories (`neuro_collection`, kept under its old name so nothing is re-embedded), Lux's (`lux_memories`) and shared core facts (`shared_facts`, your name; read by both, written only by `add_shared_fact`). `save_memory(fact, persona)` / `recall_memory(query, persona)`; the reflection splits the conversation by who was in it; Lux's chat turns and Duo lines read her own. Each sister has her own `HybridIndex` (`index` = `memory`, `lux_index` = `lux_memory`; `index_for(persona)`), and recall drops any hit tagged with the other sister's persona (`_owned`) |
| `modules/persona_registry.py`, relational memory | The sisters in one table (Milestone 3): id, display name, history speaker (`""` Lumi, `"shadow"` Lux, kept so old history loads; `by_speaker` maps aliases), memory collection and index, VTS avatar, prompt file, voice. Soul container (v1.2): `persona_transform(id, stage, payload)` with `pre_prompt` (base prompt from her prompt file, recalled memory block, `want_lore`) and `post_response` (her own label, emotion tags via `modules/emotion_tags.py`) chains of `fn(entry, payload)`; `register_transform` adds steps; synchronous, no model calls, warns over 50 ms; Duo and `_clean_reply` go through it, and `other()`/`duo_key()` replace the lumi/shadow branches. `tests/test_persona_transform.py` snapshots the old Duo/chat shapes `memory.py` builds each sister's collection and `HybridIndex` from it (`mem.indexes`), Duo's name matching reads it (`normalize_names`, `first_named`). Relational memory: `relational_memories` (gag/grudge/promise/argument between two sisters; shared text plus each one's own `view_<id>`; `save_relation`, `recall_relations` returns only her own view and drops pairs she isn't in, `prune_relations` past 200 by strength x recency). Written only by the reflection when both sisters spoke (`RELATION_PROMPT`, `_self_echo(relational=True)`); read in `recall_block` and, for Lumi, only when Lux is in the conversation. Curiosity notes have an owner (`persona`, old rows Lumi's); each sister surfaces her own. Shared-memory approval (v1.2): `save_relation` and `add_shared_fact` ask first through `modules/shared_memory_gate.py` (HITL card `share_memory`, never always-allowed; only approve writes; decisions in `data/tasks/shared_memory_decisions.jsonl`; the reflection waits in a worker thread; `LUMI_SHARED_MEMORY_APPROVAL=0` off, off in tests) |
| `modules/autonomy.py`, `persona_state.py`, `live_events.py`, `prosody.py` | Milestone 4, no model calls: each sister's state file `data/tasks/persona_state/<id>.json` (versioned, atomic, `.bak` before each write; goals, mood, last topic, theory-of-mind row per sister: trust/annoyance/jealousy 0-1, expected reaction, intent provoke/comfort/ignore). Every Duo line nudges the listener's row (`RoomState.note_line` -> `autonomy.observe`, keyword heuristics); her intent weights her free turn-type and target choice (an explicit roll is untouched) and adds one `[How you feel about ...]` line to her Duo prompt. Game events become a `LiveEvent` (id, ts, source user/vts/game/discord/system, kind, text, tags, to, salience) filtered through her state into the commentator prompt. `## Prosody` (pace, pause_ms, backchannel_rate) in LUX.md (stripped from her prompt, kept on save like `## Duo Pacing`; Lumi uses defaults) scales the beat before her Duo lines and her backchannel odds. `scripts/migrate_persona_state.py` (dry run default, `--apply`, `--rollback <id>|all`). `LUMI_TOM=0` off (off in tests) |
| `modules/personas.py`, `web/personas_page.js` | Who is in the chat: Lumi (her profile, read only here), Lux (`LUX.md` + `LUX_LORE.md`, editable; `## Duo Pacing` kept on save) and your own (`data/tasks/personas.json`: name, tagline, colour, personality, backstory, voice). One of yours takes chat turns like Lux (prompt swap, `speaker: <id>` on her lines, her voice); agent mode stays Lumi, Duo is Lumi + Lux only, and Lumi/Duo/Lux turn yours off. Web Personas page, dashboard cast strip, chat switch buttons; `/api/personas*` host only + CSRF. `LUMI_PERSONAS=0` off |
| `modules/streamer_mode.py` | Streamer Mode: `!stream_on twitch:<ch> youtube:<video>` reads chat read only (anonymous Twitch IRC; YouTube Data API with `YOUTUBE_API_KEY`), filters links/bots/commands/spam, answers at most one message per 5 s with a tools-free call that wraps it as `<viewer_chat>` data. Viewer messages never reach the prompter (no commands, tools or agent mode). `LUMI_STREAMER=0` (off in tests) (`docs/streamer-mode.md`) |
| `modules/singing.py`, `scripts/sing_convert.py` | Songs in a sampled voice: `!karaoke voice|add <file>` or Stage uploads (`POST /api/stage/voice|song`, host + CSRF); a worker runs Demucs → Seed-VC → mix → lyrics in a separate env under `~/lumi-singing` (`LUMI_SINGING_DIR`, not in the repo), saving `<song> (Lumi voice).flac`/`.lrc` to the songs folder; unloads Ollama first, refuses in Gaming Mode (`docs/karaoke.md`) |
| `modules/karaoke.py` | `!karaoke <song>`: audio + `.lrc`/`.json` from `Documents\Lumi Songs` (`LUMI_SONGS_DIR`), played on her TTS audio queue (mouth sync, Discord, barge-in stops it); Island `karaoke_start`/`karaoke_stop` and a `karaoke` state that lights the sung words (`docs/karaoke.md`) |
| `modules/ide_bridge.py`, `extension/vscode-lumi/` | VS Code "Ask Lumi to fix": `POST /ide/diagnostic` + `GET /ide/fix/<id>` on the Event API (its checks unchanged); one call to the roster's Coder for a minimal JSON fix; the extension shows a diff and applies only on Apply and only if the lines are unchanged. Lumi never opens the file (`docs/vscode-bridge.md`) |
| `modules/stage.py`, `web/stage_page.js` | The controls for the rows above: web **Stage** page (host only; `GET /api/stage`, `POST /api/stage/shadow|stream|karaoke`, login + same-origin + CSRF, not in the remote allowlist) in tabs: karaoke songs with live lyrics and "Teach her a song", stream chat channels and recent replies, recent VS Code fixes and game lines (Lux's switch and voice moved to the chat); Island: Streamer Mode switch on Home, Karaoke shelf in Media (`stage_get`; `stream_set`, `karaoke_play`, `karaoke_stop` from this PC's island only). `streamer_mode.turn_on(twitch, youtube)` is the structured start both use |
| `modules/game_events.py` | Additive SDK command `game/event` (or flat `game_event`), approved clients only: per-game buffer, one tools-free in-character line per game every 20 s, most important event first, nothing older than 30 s; speaks in Gaming Mode, not in DND. The rest of the SDK protocol is unchanged (`sdk/README.md`) |
| `modules/thinking_level.py` | Thinking level low/medium/high (`data/tasks/thinking_level.json`): low skips the thinking pass, high sends REASONING and photo turns to the Professor with thinking on; also sets how closely photos are read. Web chat 🧠 chip (`/api/thinking`, allowed from the phone), `!think`, Discord `!think` / `/think` (Manage Server to change). Discord photos go through `read_image_vlm` like web uploads; photo math is solved by `quick_math.from_image_report` (`docs/model-roster.md`) |
| `modules/chat_vision.py` | Screen vision in chat mode (no `!agent_on`): an outright ask ("Lumi, what's on my screen?") is looked at first by MultiModal without a prompt; a message that only points at the screen offers the chat model one tool, `capture_screen_context` (approval asked). That is chat mode's whole tool allowlist. Looks use agent mode's `qwen2.5vl` with keep_alive 30 s. `LUMI_CHAT_VISION=0` turns the tool off |
| `modules/screen_lasso.py` | Circle-to-Ask: Alt+Shift+C freezes the monitor under the mouse (mss), you drag a loop on a topmost tkinter overlay (Esc cancels), a 2 s preview takes a spoken follow-up (mic pill, hotkey held or pressed again: MicInput hands its next transcript over via `signals.voice_capture`), the padded crop goes to `qwen3.5:9b` (vision, think off, keep_alive 30 s; `qwen2.5vl` fallback) and her answer streams into the chat and voice with thoughts and tags stripped. Crops stay in memory; `LUMI_LASSO=0` off, `LUMI_LASSO_HOTKEY`, `LUMI_LASSO_MODEL` (`docs/screen-lasso.md`) |
| `modules/duet_agent.py` | Lumi Duet: `!duet <task>` queues a background task (SQLite `data/tasks/duet_tasks.db`: tasks, task_steps, standing_rules, channels) that a worker runs one at a time with the agent harness (own DAG in `data/tasks/duet/`) on the daily model, read-only tools only (search, browser open/read/scroll/back, memory, library; no click or type). Standing rules gate every call: allow (reads), ask (writes, commands, sending, `save_report`: hitl card), deny; writes/commands/sending can never be allow. Waits in Gaming Mode and while she's answering; pause/resume/steer/cancel; results as activity-feed notices. Tasks drawer: web `web/tasks_page.js` (`/api/duet`, host + local, CSRF) and Island Tasks tab (`duet_state/action/frame/input`; frames and input local only); her browser streams only while watched (~4 fps cap, `LumiBrowser.watch`), Take over pauses the task and lifts the read-only guard (`LumiBrowser.set_guard`: non-GET requests blocked while a task drives alone). `LUMI_DUET=0` off (`docs/duet.md`) |
| `modules/daily_brief.py` | Daily brief (Duet): morning (08:00–12:00), evening (21:00–24:00) and welcome back (after `idle_return_min`, default 45, of no input; only with news; 2 h cooldown) fire the first time you're at the PC, never in Gaming Mode or while she talks. Gathers unseen Duet results (marked `surfaced`), unsurfaced curiosity notes (marked), Google + class calendar, due soon, cached unread mail, timers, morning headlines; unconnected calendar/mail are left out, not "empty". Daily model writes the opener (template fallback). One card on Island Home (`brief_latest/now/settings/dismiss`), a dashboard notice, a chat message (`source: brief`). `!brief`, settings in `data/tasks/brief_settings.json`, last 20 in `data/tasks/briefs.json`; `LUMI_BRIEF=0` off (`docs/duet.md`) |
| `modules/chats.py`, `modules/group_chat.py`, `modules/team.py`, `web/chats.js` | Chats, group chats and projects (replaced the old channels). Each chat has its own history; memory (ChromaDB) and mood are shared. The open chat is `signals.history` (and `chat_history.json`); opening another saves it to `channel_history` in `duet_tasks.db` (schema v3: `chats`, `projects`; `meta.chat_channel` = open chat) and loads the other, so every client follows; refused while she's answering; an untouched New chat is dropped when you leave it. Groups are 2-5 personas (Lumi + Lux = Duo, other mixes `group_chat.py`). A project adds its instructions to the prompt (`ChatContext`) and has its own team. Agent team on: the message becomes a Duet task run by `TeamRunner` (planner -> at most 6 steps, one agent at a time, read-only tools, standing rules apply -> answer posted into that chat). `GET/POST /api/chats` (CSRF; a phone may only open/new), Island `chats`/`chat_open`/`chat_new`/`chats_update`, `!chat [new|name]` (`docs/duet.md`) |
| `modules/lumi_browser.py`, `web/browser_page.js` | Lumi's own browser: one headless Chromium (Playwright, profile `data/lumi_browser/`, not committed) behind `web_search`, `browse_url` and the harness-only `browser_click/type/scroll/back/read` tools; no window opens, private and local hosts are refused, it closes after 15 min idle. The web Browser page (host only) shows it live through a CDP screencast and lets you click, type and scroll in it (e.g. a bot check); `!searchbrowser` loads Bing there. The old visible Firefox is only a fallback for search when Chromium can't start |
| `modules/voices.py`, `web/voices_page.js` | Fish Audio voices: a saved list in `data/voices.json` (not committed), one active, read per sentence by `tts.py` so a switch is live (also writes `FISH_REFERENCE_ID` in `.env`); web Voice page (host only, CSRF) with Fish Audio library search and "My voices" through the API key, read only; `!voice [name|id|link]` in chat |
| `modules/desktop_pet.py`, `modules/tool_status.py`, `modules/editor_layout.py`, `island/src/pet.*` | Desktop pet: a click-through second Island window (Tauri `pet_move` glides it on a worker thread, `cubic-bezier(0.25, 1, 0.5, 1)`) at bottom-right, beside VS Code's terminal when its Terminal tab shows (UI Automation, layout only), top-right while another code editor is in front (context watcher on only) or centre-bottom while you chat; a failed PowerShell command (`scripts/lumi_terminal_hook.ps1` -> Event API `POST /terminal`, exit code and program name only) makes her react (`pet_react`), and she cheers when that program then succeeds; a bubble shows `lumi_status` thinking / tool_use (tool kind + label from the tool's name only, set by `_dispatch_tool_call` via `signals.AI_tool`) / idle. you can drag her anywhere (she stays there; double-click to let her roam), click-through except over her face. "Floating Lumi" switch on Island Home and in web Settings (`data/tasks/pet_settings.json`), `LUMI_PET=0` off (`docs/desktop-pet.md`) |
| `modules/claude_chat.py` | Quick Claude (`!claude`, web Claude page under the sidebar's AI assistants section with Codex, Ctrl+Shift+K; Island Claude tab); `/model` pins the model for Lumi's Claude Code hand-offs too |
| `modules/codex_chat.py`, `web/codex_page.js` | Quick Codex: web **Codex** page (host only, CSRF; `/api/codex_chat*`, `register()` in socketIO) runs the `codex` CLI from the Codex desktop app (found via `Get-AppxPackage`, PATH, or `LUMI_CODEX_CLI`) headless (`codex exec --json`, resume per session) on your ChatGPT sign-in only: an API-key sign-in is refused and `OPENAI_API_KEY`/`CODEX_API_KEY` are stripped from its env. Always `-s read-only` (on Windows the CLI falls back to read-only for workspace-write; never `--dangerously-bypass-approvals-and-sandbox`). `/model` (your plan's list from `~/.codex/models_cache.json`), `/effort`, sessions in `data/tasks/codex_chat.json`; Codex threads on this PC listed read only (one from Lumi's folder continues here); plan usage (5-hour and weekly windows) read from the rate-limit lines in `~/.codex/sessions` logs, no request; `auth.json` is read for its mode only |
| `scripts/lumi_service.py`, `scripts/install_lumi_service.py`, `scripts/setup_tailscale.py`, `web/manifest.json` | Lumi 24/7 and on the phone: a watchdog that restarts `main.py --audio local` (started at sign-in from the HKCU Run list, no admin; log in `data/tasks/service.log`), Tailscale Serve of the remote tier (5080) at the PC's `ts.net` address added to `LUMI_PUBLIC_ORIGINS`, and Home Screen install for the web app (`docs/always-on-and-phone.md`) |
| `modules/updater.py`, `scripts/release.py`, `site/`, `installer/windows/`, `scripts/lumi_open.py`, `.github/workflows/` | Website, installers and self-updates: GitHub Pages serves `site/` (Project Lumi landing page, the `site/try/` browser demo where visitors pick WebGPU, their Ollama or their API key, `install.ps1` and `install.sh`); `LumiSetup.exe` (Inno Setup, built by `release.yml` on each `vX.Y.Z` tag and attached to the GitHub release) runs `install.ps1` with the wizard's choices; installs go to `%LOCALAPPDATA%\Lumi` or `~/.local/share/lumi` on the newest tag with `LUMI_AUTO_UPDATE=1`, start at sign-in (Run key, launchd agent or systemd user unit) and open `/setup`; `release.py X.Y.Z -m notes --push` bumps `LUMI_VERSION` and tags; installed copies (detached on a tag, under the watchdog) check every 6 h, wait until idle, check out the tag, reinstall packages if needed (rolling back on failure), restart and post what changed. A checkout on a branch is never moved. `platforms.yml` install-checks Ubuntu, macOS and Windows (`docs/install-and-updates.md`) |
| `modules/live_browser.py`, `web/live_browser_card.js` | Live browser card (v1.3 M4, `LUMI_LIVE_BROWSER=1`, off by default and then a no-op): model browser calls (`prompter._run_tool` -> `live_browser.run`) open a `browser` chat card (states running/ended; Take over / Hand back / Close via `chat_cards.act`), frames forwarded from `lumi_browser`'s own screencast over the socket (`live_browser_frame`, `LUMI_LIVE_BROWSER_FPS` 3, 1-5, only while a tab sends `live_browser_watch`, never stored), your input `POST /api/browser/live/input` (host, CSRF, after Take over only), session ends after `LUMI_LIVE_BROWSER_MAX_SESSION_MIN` (15). Domain policy `data/tasks/browser_domains.json` (`allow`/`deny`, deny wins, unlisted asks via `browser_domain` approval), password fields refused and non-GET form submits ask (`browser_submit`) in `lumi_browser`; no new tools in chat mode (`docs/duet.md`) |
| `modules/wake_word.py`, `web/wake.js` | Wake word (v1.3 M2, `LUMI_WAKE_WORD=1`, off by default and then a no-op): while on, mic speech is delivered only while armed by "Hey Lumi"/"Hey Lux" (`LUMI_WAKE_WORD_PHRASE`) for `LUMI_WAKE_ARM_S` (8, kept alive while you talk or she answers); the phrase is stripped, a lone phrase only arms, unarmed speech starts no draft, backchannel or barge-in; a hit in her own playback (EchoGuard / her recent words) never arms. Engines: `transcript` (fuzzy match on STT text, no dependency) and `openwakeword` (extra `wake`, CPU, custom `LUMI_WAKE_WORD_MODEL`; its pretrained models are CC BY-NC-SA), `LUMI_WAKE_WORD_ENGINE=auto` falls back to transcript. "Hey Lux" -> Lux in Duo/Lux mode (message carries "Lux, "). `/api/status` `wake`, socket `wake_state`, web pill. No voiceprint (`LUMI_WAKE_VOICEPRINT` reserved) (`docs/voice.md`) |
| `modules/memory_consolidation.py`, `web/memory_consolidation.css` | Memory sleep cycle (v1.3 M1, `LUMI_MEMORY_CONSOLIDATION=0` off, off in tests): `ConsolidationJob` once a day at/after `LUMI_CONSOLIDATION_HOUR` (3) once input idle >= `LUMI_CONSOLIDATION_IDLE_MIN` (30), never in Gaming Mode or while she thinks/talks, caught up later the same day, state `data/tasks/consolidation_state.json`; per sister `run_once(persona, dry_run)`: last `LUMI_CONSOLIDATION_WINDOW_H` (24) of her short-term memories, relational memories and her room lines (`chat_archive.since`), one Researcher-tier JSON call (`router.for_background('RESEARCH')`, keep_alive 30 s) -> diary (`type: diary`) + up to `LUMI_CONSOLIDATION_MAX_FACTS` (5) facts (`_is_poisoned_fact`, `_self_echo`, confidence >= 0.6, near-duplicates dropped; private ones `type: semantic`). Shared facts are never auto-written: queued in `data/tasks/consolidation_pending.json`, asked through `add_shared_fact` (approval card) when you are back; gate off = skipped. Pruning only old `short-term` rows (faded or over `LUMI_CONSOLIDATION_EPISODIC_CAP`; never core/manual/diary/semantic, importance >= 0.8, the window, fact sources). Dry run: `python -m modules.memory_consolidation --dry-run`, `!consolidate [dry]`. Log `data/tasks/memory_consolidation.jsonl`, errors `data/logs/memory_consolidation.log`; `consolidation` chat card; Memory page Diary filter (`/api/memories?type=&persona=`); `recall_memory` skips diary rows (`docs/memory-consolidation.md`) |
| `modules/call_mode.py`, `web/call.js`, `web/call.css` | Call mode (v1.3 M3, `LUMI_CALL_MODE=0` off, off in tests): `CallSession` idle/ringing/active/ended (timer, muted, captions from the history, persona from `signals.speaking_as`), `!call [end|mute|unmute|status]` and the web Call chip; start sets `signals.call_active`, opens `signals.mic_input` (restored at hang-up), mute sets `signals.call_muted` (`MicInput._hearing`/`_deliver`), hang-up or a spoken "hang up" runs `TTS.interrupt` and emits `call_ended`; barge-in is duplex.py unchanged. `GET/POST /api/call` (phone allowed, CSRF) and `call_*` socket events (room `call`); `CallScheduler` enforces `LUMI_CALL_MAX_MINUTES` (60) and the opt-in `LUMI_CALL_IDLE_TRIGGER` ring (never opens the mic). The PC's mic and speakers carry the call; a phone is remote control + captions + push-to-talk clips. `CallAdapter`/`LocalAdapter` is the telephony seam (`docs/voice.md`) |
| `modules/overlays.py`, `web/overlay/` | OBS overlays (v1.3 M5, `LUMI_OVERLAYS=0` off): Browser Source pages `/overlay/avatar?persona=lumi\|lux\|active`, `/overlay/captions?max_lines=`, `/overlay/now-playing` on the host listener only (non-local, proxy-header or non-loopback Host = 403; remote tier never), read-only socket namespace `/overlay` with no login (not an approver, no chat_mode, no history/tool args/memory); optional `LUMI_OVERLAY_TOKEN` (`?token=`, constant time, HttpOnly cookie for model files, wrong = visible "Overlay token invalid" + 403); captions from `tts.py` hooks `overlays.line_started/line_ended`; `LUMI_OVERLAY_THOUGHTS=1` adds the thought bubble; `web/live2d-stage.js` `passive` option (`docs/obs-overlay.md`) |

## Operational rules (mandatory)

1. **Branch discipline (tiered).** Changes to the agent harness (`modules/harness/`,
   the harness paths in `modules/prompter.py`, `data/hooks/`, `data/workflows/`, `LUMI.md`)
   go on a branch and are merged once the suite is green. Everything else (docs, fixes,
   other modules) may be committed straight to `main`. Either way, run the full suite
   before committing.
2. **Test discipline (tiered).** While iterating, run *only* the specific test file you
   touched (e.g., `pytest tests/test_harness_tasks.py`). Run the full 4-minute suite
   **only once** right before a final commit. If any test that passes in
   `data/tasks/baseline_tests.txt` fails, stop and report before doing anything else.
3. **Scope discipline.** Do not touch `sdk/examples/minecraft/` or
   `plugin/minecraft_bot.py`. Ask first if a change seems to need them.
4. **Model discipline.** Model names and context sizes for the agent harness come
   from the `## Model` section of `LUMI.md` (parsed by `modules/harness/config.py`),
   never hard-coded in harness source. `constants.py` values are only the fallback.
5. **Code style.** Every new agent tool has a description (docstring) under two
   sentences and a JSON schema — the local model reads these to decide when to call it.
6. New persistence lives under `data/tasks/` and `data/hooks/` (and declarative
   workflows under `data/workflows/`) only.

## Claude Token-Saving & Routing Rules (For Claude Developer Only)

1. **Use `haiku` sub-agents for noisy work.** Whenever you need to search the codebase, read large test logs, or inspect `data/tasks/sessions.log`, spawn a sub-agent using the `haiku` model and have it return only a 3-bullet summary. Never dump raw log files into the main chat.
2. **Stay on `sonnet` for coding.** Do all file edits, bug fixes, and isolated `pytest` runs on `sonnet`. Only ask to escalate to `opus` if designing a brand-new module in `modules/harness/` or debugging a multi-file race condition.
3. **Never run the full test suite until the very end.** While iterating, run only the specific test file you touched. Run the full suite once right before committing.

## Harness specification

The agent mode used to be a 6-step, single-agent loop whose context was rebuilt from the
last 10 chat messages each turn. The harness replaces it with a long-horizon loop
architecturally like Claude Code. The local model is 14B-class and **will** misbehave:
answer in prose instead of calling a tool, repeat failed actions, forget the plan. Each
behavior below exists to counter one of those failure modes; none is optional.

Routing: session agent mode (`!agent_on`) runs the harness
(`Prompter._run_harness_turn`). One-shot agent turns (`!agent <task>`, a Minecraft
mention while the game is on) keep the bounded legacy loop in `run_agent_turn`; that
legacy path is the "plan mode" the shape regression test covers. `!agent <task>` stays
on the legacy bounded loop on purpose; do not route it through the harness.

Switches (environment, read at call time):
- `LUMI_HARNESS=0` — fall back to the legacy loop (kill switch; default is on).
- `LUMI_AGENT_YOLO=1` — skip the human approval prompt for `write_file`, `run_command`
  and `run_in_terminal` while the harness runs. `PreToolUse` hooks still run first and
  can deny. Email, calendar, finance, desktop and Claude Code tools always ask.
- `LUMI_HARNESS_MAX_STEPS`, `LUMI_HARNESS_TIME_BUDGET_S` — override the safety cap / budget.
- `LUMI_TOOL_TIMEOUT_S` (default 120), `LUMI_WEB_TOOL_TIMEOUT_S` (default 60, `web_search`,
  `browse_url`, the browser tools) — deadline on a tool's own work in every mode
  (`prompter._TimedLoop` around `_run_tool`'s executor calls; approval prompts and Claude Code
  hand-offs are outside it, `0` turns it off). A timeout comes back as an `Error: …` tool result
  (a failure for hooks), clears the tool bubble and is logged to `events.log`; the worker
  thread can't be stopped and finishes in the background.

Local-model compensation: qwen2.5-coder writes tool calls as JSON text, not structured
`tool_calls`. Both the main loop and subagents run `_recover_text_tool_calls`
(prompter.py) on text-only replies before treating them as text.

Open tasks persist across runs, but a new request comes first: it is added as a task
and every task still open from earlier runs is set to `parked`, so a stalled
"resume my spotify music" can't hijack "find a restaurant". Parked tasks aren't picked
by `task_next` and don't keep a run going. "continue" adds nothing: it un-parks them
(back to `pending`) and resumes.

### Change 1 — Persistent task DAG (`modules/harness/tasks.py`)
- Store: `data/tasks/lumi_tasks.json`, atomic writes (temp file + `os.replace`) under a lock.
- Task: `{id, description, status: pending|in_progress|done|failed|blocked|parked,
  depends_on: [ids], acceptance_criteria, result, attempts, last_error}`.
- Tools: `task_list`, `task_add`, `task_next`, `task_complete(id, result)`, `task_fail(id, reason)`.
- `task_next` returns the in-progress task if there is one (resume), else the first
  pending task whose dependencies are all `done`, and marks it `in_progress`.
- Every write validates the DAG: rejects cycles and unknown dependency ids. A task whose
  dependency failed becomes `blocked`.
- The loop reads the current task from the store, never from conversation context.

### Change 2 — Goal-driven loop (`modules/harness/loop.py`)
- `MAX_AGENT_STEPS` is no longer a limit (it remains only for the `LUMI_HARNESS=0` legacy path).
- Termination, checked every cycle:
  a. `task_next` is empty after a `task_complete`/`task_fail` → `task_complete`
     (`task_failed` if the last resolution was a failure).
  b. Text-only turn (zero tool calls, after text-form tool-call recovery): with a task
     `in_progress`, re-prompt once (`CONTINUE_PROMPT`): if the request is done, call
     `task_complete` with the message to the user in `result` (that is the reply the
     user sees); otherwise take the next concrete action or `task_fail`. Two
     consecutive text-only turns → `model_stalled`.
     Exception (b'): when a non-task tool already succeeded for the open task this
     run, a text reply finishes that task with the text as the reply (counted in
     `finished_by_reply`): at once if it reads as finished, else on the second text
     reply instead of stalling. A reply that promises more work ("let me…", "I'll…"),
     asks the user a question, or copies one of the harness's own status lines
     ("(I stopped: …)") gets the re-prompt first. When that text reply came right after a
     real work tool (not a task tool), the re-prompt is `TOOL_THEN_TEXT_PROMPT`, a system
     note: "Tool executed. If the task is done, you MUST call `task_complete`…".
     Forced finish: if that second text-only turn has no usable text (e.g. an empty reply)
     but the task's work succeeded, one last call with no tools offered
     (`FINAL_ANSWER_PROMPT`) asks for the answer from the tool results, and that finishes
     the task (`forced_finishes`); only if that is empty too is it `model_stalled`.
     With no task in progress, a text turn ends the run → `turn_complete`.
  c. No progress in 5 consecutive cycles → `stagnant`. Progress is a mutating tool, or any
     other tool call that succeeded and isn't just looking (`spotify_play`,
     `click_button`…; reads, searches and "now playing" don't count; `is_progress`).
     If the open task's tools did succeed (she searched and read but never wrote the
     answer), the harness first makes the `FINAL_ANSWER_PROMPT` call and finishes the task
     with that answer (`forced_finishes`); only an empty answer ends the run `stagnant`.
  - A reply that only copies the task line back ("… (acceptance: …)", `echoes_task`) is
    never her answer. A `task_fail` on this run's own request, before any work tool ran,
    whose reason says it was only conversation (`is_only_chat`) gets one no-tools call
    (`CHAT_REPLY_PROMPT`) and finishes the task with that chat reply.
  - `run_command` / `run_in_terminal` calls that would be refused anyway (Linux-only, not
    allowlisted, metacharacters; `agent_tools.command_refusal`) are refused before the
    approval prompt, and a refused web fetch points to `web_search`.
  d. `max_safety_steps = 200` → `safety_cap`.
  e. Wall-clock budget (default 2 h) → `time_budget`.
- Every termination is logged (session id, reason, steps, duration) to `data/tasks/sessions.log`.
- Task isolation: when `task_next` moves the run from one task to a different one, the
  transcript is archived and the window is cut to the system prompt, the `LUMI.md` rules
  and a brief of the new task, so an earlier task (and the chat history it came with)
  can't steer it. The run's first task keeps its chat context.
- Model calls: each may take `agent_timeout_s` (`LUMI.md`, default 300). A timeout is
  retried once on the same model; a second one ends the run (`error`) with a clear
  message. Never a smaller model.

### Change 3 — Hook registry (`modules/harness/hooks.py`)
- Events: `PreToolUse`, `PostToolUse`, `PostToolUseFailure`.
- Hooks are Python files in `data/hooks/*.py`. A file defines any of
  `pre_tool_use(event)`, `post_tool_use(event)`, `post_tool_use_failure(event)`.
  `event = {"tool", "args", "session_id", "result"?, "error"?}`.
- `PreToolUse` returning `{"deny": true, "reason": "..."}` blocks the call, even in YOLO
  mode; the reason goes back to the model as the tool result.
- `PostToolUseFailure`: the registry counts failures per tool+args (and, for a
  `run_command`/`run_in_terminal` refused as "not on the command allowlist", per
  program, so `ipconfig` and `ipconfig /all` count together). At 2 it injects
  "STOP TRYING THIS COMMAND. … You must use a different tool or tell the user you cannot
  do this", and a further identical call is denied before it runs (the stop message is
  the tool result).
- Hooks run outside model context (zero tokens). Shipped: `data/hooks/block_rm_rf.py`.

### Change 4 — Context management (`modules/harness/context.py`)
- Tool output is truncated before entering history: max 4,000 chars plus
  `\n[truncated; N chars omitted]`; `run_command` keeps only the last 200 lines first.
  The full output goes to `data/tasks/tool_outputs/<session>/<tool>_<n>.log`.
- Before each model call, history tokens are estimated (chars/4). At 80% of the model's
  context window (`num_ctx` from `LUMI.md`), older turns are compacted into a structured
  block: current task, decisions, open questions, last 3 tool outputs, `LUMI.md` rules.
- Archive first: the full transcript is appended to `data/tasks/transcripts/<session>.jsonl`
  before compacting. `LUMI.md` is re-injected after compaction.

### Change 5 — Subagents (`modules/harness/subagents.py`)
- `spawn_subagent(role, prompt, tools_allowed, timeout)`: fresh history, own tool
  allowlist, returns only the final response (one tool message in the parent).
- Roles: `Explore` (`read_file`, `search_files`, `list_dir`) → file map + snippets;
  `Plan` (`read_file`, `search_files`, `task_add`, `task_list`) → task DAG as JSON;
  `Verify` (`read_file`, read-only `run_command`) → `{"pass": bool, "evidence": str}`.
- "Read-only `run_command`" (`command_is_read_only` in `subagents.py`):
  - **No output redirection or substitution:** any `>`, `tee`, backtick or `$(` rejects the
    whole command.
  - **No mutating commands:** every segment of a compound command (split on `&&`, `||`,
    `;`, `|`) must start with an allowlisted read-only command:
    - git `status`, `diff`, `log`, `show`, `branch`, `rev-parse`, `ls-files`
    - `pytest`, or `python -m` with `pytest`, `pyflakes`, `py_compile` or `compileall`
    - `ls`, `dir`, `type`, `cat`, `head`, `tail`, `wc`, `find`, `findstr`, `grep`, `rg`,
      `where`, `which`, `echo`
    - pip `list`, `show`, `freeze`; `node --version`; npm `ls`, `test`
    - `Get-ChildItem`, `Get-Content`, `Select-String`, `Test-Path`
  - Anything else (installs, `git push`, deletes, running arbitrary scripts) is denied
    before dispatch.
- Every call is logged to `data/tasks/subagents.log` (role, prompt hash, duration, tokens).

### Change 6 — Workflow scripts (`modules/harness/workflows.py`)
- `data/workflows/*.json`: ordered subagent steps with `{{inputs.x}}` / `{{steps.id}}`
  bindings and optional `until` / `max_iterations` loops. Tool: `workflow_run(name, inputs)`.

### Activity feed and event server (not the harness)
- `_run_harness_turn` reports run start, each step, each tool call and the result to
  `modules/activity_feed.py`; the feed never feeds back into the loop or the model context.
- The Event API (127.0.0.1:5057) is its own stdlib HTTP server, independent of the SDK
  websocket (5056). No token: loopback bind, Host must be 127.0.0.1/localhost, requests with
  `Origin`/`Sec-Fetch-Site` are refused, JSON only, 16 KB cap. Keep those checks.
- "Always allow" (`hitl_server.can_always_allow`) is session-only and never covers
  `run_command`, `run_in_terminal`, `write_file`, mail/calendar writes, money, desktop or
  Claude Code; the phone relay uses the same rule for its Allow/Deny buttons and never sends
  tool arguments. Don't widen either.

### Scope constraints
- Changes 2–4 apply only to agent mode. Chat mode (and the legacy agent loop) keep their
  message-history shapes; `tests/test_mode_shapes.py` asserts this against a snapshot.
- Do not change the SDK plugin protocol. Do not auto-approve destructive `run_command`;
  hooks gate it. Do not remove the approval-gate UX; extend it.