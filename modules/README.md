# Modules

`modules/` is Lumi's runtime. Every background loop, every input and output path, and every agent tool lives here. `main.py` spawns the live modules, and each one runs in its own thread with its own event loop. Live modules expose `run()`, `init_event_loop()`, and optionally `get_prompt_injection()`, which the prompter calls to add that module's context to the system prompt.

This README is a map of the folder: which file does what, and where it sits in a turn. The SDK server (`sdk/server.py`) and the web client's static files (`web/`) are siblings of this folder, not modules, and are documented in their own READMEs.

**Status column.** `spawned` means `main.py` starts it as a thread. `imported` means another module imports it and it has no thread of its own. `legacy` means nothing spawns or imports it; see [Dead or legacy files](#dead-or-legacy-files).

## Groupings

| Group | Files | Purpose |
|---|---|---|
| [Core loop](#core-loop) | `prompter.py`, `agent_tools.py`, `module.py`, `injection.py` | Turn handling, tools, and shared module plumbing |
| [Memory and state](#memory-and-state) | `memory.py`, `library_indexer.py`, `session_state.py`, `self_model.py`, `emotional_state.py` | What Lumi remembers, what she can retrieve from uploads, and how she feels |
| [Input](#input) | `console_input.py`, `mic_input.py`, `local_input.py` | Terminal and microphone |
| [Output](#output) | `tts.py`, `audioPlayer.py`, `multimodal.py`, `browser_controller.py`, `doc_manager.py` | Speech, screen description, web browsing, document reading |
| [Avatar](#avatar) | `vtubeStudio.py`, `vts_manager.py`, `params.json` | VTube Studio control |
| [Background loops](#background-loops) | `heartbeat.py`, `ambient_perception.py`, `game_manager.py` | Behavior that runs without a user message |
| [Web client backend](#web-client-backend) | `socketIO.py`, `user_auth.py`, `persona_editor.py`, `settings_manager.py`, `model_manager.py`, `integrations.py`, `llm_providers.py` | Everything the browser UI talks to |
| [Discord](#discord) | `discordClient.py`, `streamingSink.py` | Discord text and voice |
| [Utilities](#utilities) | `log_hub.py`, `moods.py`, `stt.py`, `customPrompt.py` | Logging, mood profiles, shared helpers |

### Core loop

The agent loop, the tools it can call, and the shared plumbing every module builds on. Start here.

| File | Role | Status |
|---|---|---|
| `prompter.py` | Agent loop, command router, model routing, safety guards, avatar and SDK tool dispatch | spawned |
| `agent_tools.py` | Tool schemas (`TOOL_SCHEMAS`), dispatch (`_DISPATCH`, `execute_tool`), confirmation gates (`CONFIRM_REQUIRED_TOOLS`), the filesystem path sandbox, the command allowlist, the shell metacharacter guard, provenance markers (`wrap_tool_result`), and the VLM image analyzer (`read_image_vlm`) | imported |
| `module.py` | Base class for spawned modules (thread, event loop, `run()` contract) | imported |
| `injection.py` | Assembles per-module prompt injections into the system prompt | imported |

### Memory and state

Long-term memory, the upload index, and the running internal state that shape each reply. Most of these contribute to the system prompt on every turn.

| File | Role | Status |
|---|---|---|
| `memory.py` | Long-term memory: ChromaDB-backed facts with importance and recency scoring, reflection loop, per-user filtering. Owns both ChromaDB collections, `neuro_collection` and `library_docs` | spawned |
| `library_indexer.py` | Background walker that indexes `data/library/` into the `library_docs` collection and prunes chunks for files no longer on disk | spawned |
| `session_state.py` | Cross-session continuity: focus, unresolved items, session summary on `!sleep` | imported |
| `self_model.py` | Tracks Lumi's own behavioral patterns and reflects on them periodically | spawned |
| `emotional_state.py` | Five state variables, personality traits, cognitive frame selection; one persisted state per user | spawned |

### Input

How text and speech reach the prompter. All of them feed the same `signals.history`.

| File | Role | Status |
|---|---|---|
| `console_input.py` | Prompt-pinned terminal UI; yields stdin during `y/n` confirmations | spawned |
| `mic_input.py` | Microphone capture with VAD and barge-in (`TTS.interrupt()` on speech start), feeds faster-whisper | spawned |
| `local_input.py` | Earlier local input path | legacy |

Web chat and Discord text also reach `signals.history`, through `socketIO.py` and `discordClient.py`.

### Output

Everything Lumi uses to speak, look, browse, and read.

| File | Role | Status |
|---|---|---|
| `tts.py` | Fish Audio client with emotion-tag handling; routes audio to speakers, Discord, and browser tabs. `VOICE_ENGINE = "local_fast"` uses Kokoro when it's installed. Every line passes `speech_filter.strip_slurs` first | spawned |
| `speech_filter.py` | Removes slurs from what Lumi says and shows, silently. Ordinary swearing stays | imported |
| `audioPlayer.py` | Earlier audio playback helper | legacy |
| `multimodal.py` | On-demand screen capture and VLM description for "look at my screen" questions, and the Minecraft window capture behind the `look_at_minecraft` tool | spawned |
| `browser_controller.py` | Playwright Firefox navigation; powers the `browse_url` tool | spawned |
| `doc_manager.py` | Reads PDF, DOCX, TXT, MD, and JSON from the document library | imported |

### Avatar

VTube Studio control. Expression toggles are state-tracked so requests are idempotent.

| File | Role | Status |
|---|---|---|
| `vtubeStudio.py` | Controller: expression state tracking, parameter probing at boot, keyboard fallback, organic motion | spawned |
| `vts_manager.py` | Earlier VTS manager, superseded by `vtubeStudio.py` | legacy |
| `params.json` | Avatar parameter data | data |

### Background loops

Modules that act on a timer instead of a user message.

| File | Role | Status |
|---|---|---|
| `heartbeat.py` | Every 20 seconds, decides whether Lumi should speak unprompted (after 90 s of quiet, at most every 3 min). Uses the fast model and her persona prompt | spawned |
| `ambient_perception.py` | Samples the screen every 30 seconds; calls the VLM only on window or content change | spawned |
| `game_orders.py` | Spots a Minecraft order in what the host says to Lumi (web chat, mic, terminal): `!mc <order>`, "in Minecraft, …", or a short command-verb sentence the agent's parser understands. The prompter passes it on through `game_manager.send_directive(..., source="talk")` and adds a one-turn note so she answers it in a line. See [docs/minecraft.md](../docs/minecraft.md#talking-to-her) | imported |
| `game_manager.py` | Starts, watches and stops the Minecraft game processes (`bot.js`, `plugin/minecraft_bot.py`) for the Games page: output to the log hub and `data/logs/minecraft/`, crash reports, the `autoplay.json` switch, resume at boot, orders from the web, and a Windows job object so the children die with Lumi. Also backs the HUD: shapes `bot.js`'s `/status` into the HUD data, forwards the one allowed HUD action (`drop_item`), finds item textures (`texture_file()`), validates and saves skin uploads, and switches the bot's server (`set_server()`: `bot.js` `/reconnect`, or `data/minecraft/server.json` when it isn't running), listing LAN worlds from `/lan`. Created in `main.py`; see [docs/minecraft.md](../docs/minecraft.md) | imported |

### Web client backend

The Python side of the browser UI. The frontend lives in `web/`.

| File | Role | Status |
|---|---|---|
| `socketIO.py` | aiohttp and python-socketio server, and the largest backend file. Routes cover auth, chat, chat upload, agent toggle, memories, persona, models, providers, integrations, settings, voice, the Games page (`/api/game/*`, and `/api/games/{game}/` directive, HUD action, item textures, skin upload and server switching; all host-only), and static and SPA serving. A JSON error middleware wraps `/api/*` and `/auth/*`; memory and library calls run on a dedicated single-thread executor (`_run_mem()`) so they never block the event loop. See [Web server internals](#web-server-internals) | spawned |
| `stickers.py` | The chat sticker set (`web/stickers/*.webp`, same list as `STICKERS` in `web/app.js`). `POST /api/chat/send` with `sticker` stores words the model reads ("*sends a happy Lumi sticker*") plus the name the chat draws. Rebuild the pictures with `scripts/build_art_assets.py` | imported |
| `user_auth.py` | SQLite user store, argon2id hashing, session tokens, session listing and revocation | imported |
| `persona_editor.py` | ruamel round-trip load, edit, and save of `config/lumi.yaml`, preserving comments | imported |
| `settings_manager.py` | General settings (timezone, Ollama endpoint), About info, and the Advanced reset allowlist | imported |
| `model_manager.py` | Ollama model management and line-patching of routing constants in `constants.py` | imported |
| `integrations.py` | Registry of the five integrations (Ollama, VTube Studio, Discord, Fish Audio, Browser) with probe, test, and config fields | imported |
| `llm_providers.py` | Three provider client classes (`OllamaClient`, `OpenAICompatClient`, `AnthropicClient`), `chat_sync("provider:model")`, retry on 429/5xx, and per-provider rate limiting (`PROVIDER_RATE_LIMITS`) | imported |

### Discord

Discord text and voice. Read the module docstring in `discordClient.py` before touching voice: a reconnect (v1.0.1, `_reconnect`) rebuilds the voice client and sink from scratch, and an old sink must never be attached to a new connection.

| File | Role | Status |
|---|---|---|
| `discordClient.py` | Bot, voice receive with DAVE decrypt, Opus decode, RMS VAD, roster tracking, send path | spawned |
| `streamingSink.py` | Earlier voice-receive sink | legacy |

### Utilities

Small shared pieces.

| File | Role | Status |
|---|---|---|
| `log_hub.py` | Diagnostics telemetry: `emit()` puts secret-scrubbed events into an 800-entry ring buffer and appends them to `data/logs/events.log`; a threaded HTTP server serves the dashboard and `/events` at `127.0.0.1:5001`. Started directly by `main.py`, not through the module list | spawned |
| `moods.py` | Mood profiles (`default`, `bratty`, `brocon`, `soft`) | imported |
| `stt.py` | Earlier speech-to-text helper | legacy |
| `customPrompt.py` | Earlier prompt customization helper | legacy |

## Added since the groupings above

Newer files, each with the first line of its docstring. Read the docstring before editing.

| File | What it does |
|---|---|
| `activity_feed.py` | Agent Activity Feed: one place that knows what Lumi's agent is doing right now. |
| `activity_wiring.py` | Boot-time wiring for the Cove-style features: the local Event API, the Island's copy of the Agent Activity Feed, the Screenshot Shelf watcher, the calendar badge and the… |
| `agent_tracker.py` | Agent tracker: what each of Lumi's agents is doing right now, for the Pipeline view (web app and Lumi Island). |
| `audio_route.py` | Where Lumi's voice goes, and whether the PC mic listens, in PC + Discord ("both") mode. |
| `autonomous_agent.py` | Autonomous tasks (`!auto <goal>`): Lumi works through a goal unsupervised. |
| `avatar_stage.py` | The VRM avatar for the web Stage (Phase 3). |
| `avatar_touch.py` | Touch reactions for Lumi's avatar and desktop pet (Phase 3). |
| `backchannel.py` | Backchannels: Lumi's short "mm-hm"s while you're still talking. |
| `calendar_awareness.py` | Calendar awareness: Lumi knows what's next on your calendar from a local .ics file. |
| `cf_access.py` | Cloudflare Access identity for remote requests. |
| `chat_channels.py` | Chat channels (Lumi Duet): #general, #research, #coding and #gaming, each with its own chat history, while her long-term memory (ChromaDB) and her mood stay the same in… |
| `chat_vision.py` | Screen vision in chat mode (no !agent_on needed). |
| `claude_bridge.py` | Claude bridge: lets Claude Desktop (or Claude Code) talk to Lumi on your Claude plan. |
| `claude_chat.py` | Quick Claude: chat with your installed Claude Code from Lumi's web app, the Island, or her chat. |
| `claude_code.py` | Claude Code as a tool for Lumi: she hands a coding task to your installed Claude Code CLI (`claude -p`, headless) and gets the answer back. |
| `claude_handoff.py` | Hand a hard task to Claude Code when the Claude API can't take it. |
| `claude_hooks.py` | Claude Code on this PC, live in Lumi's activity feed (after Cove's AgentBridge). |
| `claude_router.py` | Claude smart router: send each request to the cheapest Claude tier that can do it. |
| `context_watcher.py` | Foreground window awareness (Phase 5). |
| `cove_routes.py` | Web routes for the dashboard's Cove-style cards (host only: none is on the remote allowlist). |
| `curiosity.py` | Idle curiosity (Phase 5): while you're away, Lumi may read up on something and keep one or two notes for later. |
| `daily_brief.py` | Daily brief and check-in (Lumi Duet): a morning brief, an evening brief, and a "welcome back" when you return to the PC after a while away. |
| `deal_finder.py` | Read-only local deal finder. |
| `desktop_pet.py` | Where the desktop pet (Lumi Island's floating Lumi, island/src/pet.html) sits. |
| `diagnostics.py` | Diagnostics: catch what goes wrong anywhere in Lumi and say how to fix it. |
| `discord_extras.py` | The parts of Lumi's Discord presence that don't need a Discord connection. |
| `duet_agent.py` | Lumi Duet: background tasks she works on while you're away, behind standing permission rules. |
| `duo.py` | Duo: Lumi and Lux in the same conversation. |
| `room_manager.py` | Duo pacing: turn types (snipe, monologue, reply, backchannel), the room's pace, reply delays, `[Target: ...]`; the stream room's topic, wind-down lock and dead-air monitor. |
| `duplex.py` | Full-duplex-style turn taking on top of the cascaded voice pipeline (RealtimeSTT -> LLM -> Fish Audio). |
| `editor_layout.py` | Where VS Code's (or Cursor's) terminal is on screen, for the desktop pet. |
| `email_agent.py` | Proactive email & calendar tools (Pipeline card: System). |
| `event_server.py` | Local Event API: scripts on this PC tell Lumi what they're doing. |
| `everyday_common.py` | Shared plumbing for the "Everyday Life" tool branches (email_agent, finance_agent, meeting_agent, windows_agent). |
| `file_shelf.py` | The shelf (after Cove's ShelfStore, ClipboardMonitor, FileBrowser and FileConverter). |
| `finance_agent.py` | Finance & shopping tools (Pipeline card: System). |
| `fl_studio_tools.py` | FL Studio for Lumi: four music tools that drive the FL Studio MCP server (Zierax/fl-studio-mcp, id "fl-studio" in config/mcp_servers.json). |
| `game_events.py` | Game events: any game can tell Lumi what's happening and she comments in character. |
| `gaming_mode.py` | Gaming Mode: keep Lumi light while a AAA game is running. |
| `github_ci.py` | GitHub Actions and Claude's cloud sessions (after Cove's GitHubActions, CIActions and CloudSessions). |
| `hitl_server.py` | Human-in-the-loop approval server. |
| `holodex.py` | Holodex on the dashboard: who you follow is live or about to go live (replaces the Sports card). |
| `home_info.py` | Home info: display preferences and the weather, for Lumi Island's Home tab (and anything else that wants them). |
| `hybrid_mode.py` | Hybrid AI routing: 100% local, or local with cloud escalation for hard prompts. |
| `ide_bridge.py` | VS Code bridge: the Lumi extension (extension/vscode-lumi/) sends one diagnostic with the lines around it; Lumi asks her coder model for a minimal fix and hands it back. |
| `island_bridge.py` | Lumi Island bridge: the island's mini-apps (Home, Chat, Calendar) over the same authenticated socket as tool approvals (modules/hitl_server.py). |
| `island_manager.py` | Island manager: starts and stops Lumi Island (island/, a Tauri app) for the Settings switch, so it never needs its own terminal. |
| `island_remote.py` | Remote Lumi Island: let an island on another device (your Surface, over Tailscale) connect to this PC. |
| `job_apply.py` | The application form filler: Lumi opens a job's application page in a browser window you can see, fills in what it knows (your contact details, links, education, resume… |
| `job_kits.py` | Application kits: Claude (through the Claude Code CLI, no API key) writes a tailored resume and cover letter for one tracked application, from your real resume and the… |
| `job_search.py` | Job search for the job tracker (modules/job_tracker.py): read a resume, pull openings from public job boards, and score each one against the resume. |
| `job_tracker.py` | Job tracker: your resume -> matching openings -> a tracker that follows each application by itself. |
| `karaoke.py` | Karaoke: `!karaoke <song>` plays a rendered song from Documents\Lumi Songs and shows its lyrics in sync on Lumi Island. |
| `knowledge.py` | Drag-and-drop knowledge base: drop a file on the web app or an island and Lumi learns it. |
| `live_knowledge.py` | Live knowledge for chat mode: Lumi looks things up on her own and knows today's news. |
| `lumi_browser.py` | Lumi's own browser: one headless Chromium that she drives, streamed live to the web app. |
| `mcp_client.py` | MCP client: Lumi uses tools from external Model Context Protocol servers. |
| `mcp_routes.py` | Web routes for MCP servers (modules/mcp_client.py). |
| `media_bridge.py` | Media bridge: Spotify's "now playing" for Lumi Island's Media tab and the web sidebar. |
| `meeting_agent.py` | Meeting intelligence tools (Pipeline card: Main). |
| `minecraft_actions.py` | The Minecraft agent's action surface, compact and in a stable order. |
| `minecraft_governor.py` | Action governor for the Minecraft agent. |
| `minecraft_social.py` | Lumi's social side in Minecraft (used by plugin/minecraft_bot.py). |
| `model_router.py` | Model router: sort a prompt into a tier before Lumi answers it. |
| `model_tiers.py` | The deep model tier: a bigger model for the reasoning-heavy step of an agent run (the harness Plan subagent, which builds the task DAG). |
| `mood_engine.py` | Lumi's mood: a few numbers that persist across restarts and bend how she talks (Phase 4). |
| `mood_sync.py` | Lumi's mood, live, to every open UI: the web app (any page, over socket.io) and every Lumi Island (over the approval server's WebSocket), through ui_sync |
| `notification_mirror.py` | Other apps' notifications in Lumi's feed (after Cove's NotificationMirror). |
| `obs_control.py` | OBS control over obs-websocket v5 (OBS 28+ ships it built in). |
| `phone_relay.py` | Phone notifications through ntfy (opt-in): Lumi pings your phone when you're away. |
| `proactive.py` | When Lumi may speak without being spoken to (Phase 4). |
| `quick_math.py` | Exact arithmetic without a model: Lumi's calculator. |
| `quick_timer.py` | Quick timers (after Cove's QuickTimer): "set a 10 minute timer for the pasta". |
| `researcher.py` | The Researcher: what Lumi answers a RESEARCH message from (modules/router.py sorts it). |
| `robinhood.py` | Robinhood, read only: each Lumi user signs in to their own Robinhood (OAuth) and Lumi shows what Robinhood's agent MCP server lets it read: accounts, positions… |
| `router.py` | Intent router for the multi-model roster: which model answers this chat message? |
| `screen_context.py` | On-demand screen look (Phase 5): capture_screen_context. |
| `screen_lasso.py` | Circle-to-Ask: circle something on screen and Lumi answers about it. |
| `screen_tool.py` | The screen look as an agent tool (Phase 5). |
| `screenshot_shelf.py` | Screenshot Shelf: new screen captures land on the dashboard, one click from Lumi. |
| `shadow.py` | Lux: Lumi's bratty little sister (LUX.md, LUX_LORE.md). |
| `shortcuts_manager.py` | Shortcuts for the Lumi Island Hub: the user's favourite sites, kept in data/shortcuts.json and opened in the default browser by the island (Rust: open_external_url). |
| `singing.py` | Songs in her own voice: give her a voice sample once, then a song, and she gets a karaoke track sung in that voice (docs/karaoke.md). |
| `single_instance.py` | One Lumi at a time. |
| `skills_manager.py` | Procedural memory: learned workflows in data/skills/*.md. |
| `song_analyzer.py` | Lumi listens to a song: music_analyze reads an audio file and reports its tempo, key, the chord loop of each section and the section layout, as a plan music_compose can… |
| `song_composer.py` | Lumi composes whole songs: music_compose turns a short song plan into a multi-track MIDI arrangement and opens it in FL Studio. |
| `song_generator.py` | Lumi makes finished songs, Suno-style: music_generate turns a style prompt and lyrics into a rendered song (vocals and instruments, as audio) with ACE-Step 1.5, a local… |
| `speculative.py` | Speculative turn (SPECULATIVE_TURN_ENABLED, off by default). |
| `sports.py` | Live scores (after Cove's SportsMonitor): NBA, NFL and college football from ESPN's public scoreboard (no account, no key). |
| `spotify.py` | Spotify: see what's playing and control playback with your own account. |
| `stage.py` | Stage: one place the web app (Stage page) and Lumi Island use to see and drive Lux, Streamer Mode, Karaoke, and the VS Code / game-event connections. |
| `stage_directions.py` | Stage directions in Lumi's reply stream (Phase 4). |
| `stage_motion.py` | The face motion for Lumi's web Stage (Phase 3): the same motion engine that drives VTube Studio, but with Live2D parameter names and no VTS connection. |
| `streamer_mode.py` | Streamer Mode: Lumi reads your stream chat (Twitch, YouTube) and banters with it. |
| `subtitles.py` | Live subtitles for OBS. |
| `synthv_project.py` | Synthesizer V songs for sing_song (modules/vocaloid_tools.py, app "synthv"): the .svp project file, the installed voices, and the editor to open it in. |
| `system_status.py` | The PC's privacy dot and battery (after Cove's MediaUseMonitor and BatteryMonitor). |
| `temporal_memory.py` | Temporal context ("Reservoir"): the rhythm of the last few exchanges, not just facts. |
| `theme_store.py` | The UI theme shared by the web app and every Lumi Island. |
| `thinking_level.py` | How hard Lumi thinks: low, medium or high. |
| `tool_status.py` | What Lumi is doing with a tool, in a form the Island and the desktop pet can show: a kind (which icon) and a short label (the words beside it). |
| `trading_scanner.py` | Preview-only trade signal scanner on top of the read-only Robinhood connection (modules/robinhood.py). |
| `tunnel.py` | Cloudflare quick tunnel manager. |
| `ui_routes.py` | Shared UI state for the web app and the islands: theme and hybrid (cloud escalation) switch. |
| `ui_sync.py` | One place that tells every open UI (web app tabs over socket.io, Lumi Islands over the approval server's WebSocket) that shared state changed |
| `updater.py` | Self-updates for installed copies of Lumi: every release installs itself when Lumi is idle. |
| `user_profile.py` | Your profile: a photo, a bio, your birthday and the things you'd like Lumi to know, so she can talk to you as you rather than as "the user". |
| `vocaloid_tools.py` | Lumi sings, through the VOCALOID6 Editor or Synthesizer V: one tool, sing_song, writes the melody and lyrics as a project with an installed voice and opens it in the… |
| `voices.py` | Fish Audio voices for Lumi: a saved list, one of them active, switched live. |
| `vts_motion.py` | Motion engine for Lumi's VTube Studio avatar: everything that decides *what* the face does, with no VTS connection. |
| `vts_personality_animator.py` | Attitude layer for Lumi's avatar: her persistent mood (modules/mood_engine.py) shows in how she holds her face between and during sentences. |
| `vts_toggle_manager.py` | Accessory toggles for Lumi's VTube Studio model (hat, jacket, a frog hat you add later...). |
| `watchdog_agent.py` | Proactive Watchdog (Pipeline card: System). |
| `web_search.py` | Web search for Lumi: Bing, loaded in a headless Playwright Firefox. |
| `windows_agent.py` | Contextual desktop tools (Pipeline card: System). |
| `workspace.py` | Split-view workspace: the web client's right-hand pane (Browser, Terminal, Files tabs). |
| `workspace_hub.py` | Workspace hub: Google Calendar + Gmail and KSU student mail for Lumi. |
| `workspace_routes.py` | /api/workspace/* routes for the web client (Integrations → Accounts and the Workspace view). |
| `harness/` | The long-running agent loop: tasks, hooks, context, subagents, workflows (see `CLAUDE.md`) |
| `rag/` | Hybrid vector and keyword retrieval (`docs/rag-upgrade.md`) |

## Turn flow

How a user message moves through this folder. The full diagram, with the tool and background layers, is in [`../docs/architecture.md`](../docs/architecture.md).

```text
Input: console_input / mic_input / discordClient / socketIO (web chat)
   |
   v
signals.history   (shared state, signals.py)
   |
   v
prompter.py
   |-- command router      (!agent_on, !recall, !set, !model, ...)
   |-- model routing       (fast path or main path)
   |-- system prompt       gather_injections() order:
   |                       persona (get_system_prompt()) + mood
   |                       + emotional_state.py
   |                       + ambient window title / screen context
   |                       + Discord voice context
   |                       + self_model.py observations
   |                       + library RAG reference block
   |-- llm_providers.chat_sync -> Ollama or a cloud provider
   |-- tool calls          agent_tools.py (including search_library),
   |                       vtubeStudio.py, sdk__<action> via signals.sdk
   |-- safety guards       (simulated-action, refusal, fabrication)
   v
tts.py -> speakers / Discord / browser tabs
          (also fans out to opted-in web clients via signals.broadcast_tts_audio)
vtubeStudio.py -> avatar
   |
   v
self_model.note_turn(), signals.history -> web clients poll /api/history
```

## Web server internals

`socketIO.py` runs one aiohttp application on its own thread (started from
`main.py`, not the module list). Three conventions matter when editing it:

| Convention | Detail |
|---|---|
| JSON errors | `_json_error_middleware` turns any unhandled exception or HTTP error on `/api/*` and `/auth/*` into `{"error": "..."}` with the right status, and prints the traceback. Pages, static files, redirects, and socket.io are left alone. Handlers still return expected failures themselves with `_json_error(status, message)` |
| Blocking work | Memory and library calls (`memory.API.*`, `index_single_file`, `delete_library_file`, the duplicate scan) go through `await self._run_mem(fn, ...)`, which runs them on `self._mem_executor`, a single-worker `ThreadPoolExecutor`. One worker keeps them serialized, as they were when they ran inline. PDF/DOCX extraction and model or provider calls use the default executor |
| CSRF | Every state-changing route calls `_require_csrf()` (JSON body) or `_require_csrf_header()` (multipart: `/api/chat/upload`, `/api/voice_message`) after the origin and session checks. `/auth/login` and `/auth/register` rely on the origin check; `/auth/logout` has neither yet |

Upload duplicate detection compares sizes before hashing and caches each
library file's SHA-256 by `(mtime, size)`, so a new upload only hashes
same-size candidates. Image uploads return the VLM text report, not the
image bytes; nothing downstream reads raw image data.

Background loops (`heartbeat.py`, `ambient_perception.py`, `self_model.py`, `emotional_state.py`, `memory.py` reflection, `library_indexer.py`) run independently of this path and feed it through their prompt injections, through the stores they maintain, or by appending unprompted messages.

## Key entry points

| File | Open it when |
|---|---|
| `prompter.py` | You are changing the agent loop, a command, a guard, or model routing |
| `agent_tools.py` | You are adding or changing a tool schema or how a tool executes |
| `memory.py` | You are changing how memories are stored, retrieved, or scored |
| `library_indexer.py` | You are changing how uploaded files become retrievable |
| `self_model.py` | You are changing how Lumi tracks her own patterns |
| `llm_providers.py` | You are adding a provider or changing how model specs are parsed |
| `socketIO.py` | You are adding or changing an HTTP or WebSocket route for the web UI |

**Changing the memory schema.** Beyond `memory.py`, expect to touch:

- `socketIO.py` — the `/api/memories/*` routes that list, search, edit, add, and export facts
- `prompter.py` — the memory injection and the `recall_memory` tool path
- `library_indexer.py` — the `library_docs` collection uses the same metadata conventions (timestamp, source, `user_id`), so a schema change to `index_library_file` in `memory.py` needs a matching change in the indexer's caller
- `scripts/import_chat_history.py` — writes facts in the current schema
- `web/app.js` — the Memory page that renders the fields

## Configuration

Modules read shared settings from `constants.py` and the persona from `config/lumi.yaml`. Two paths anchor everything else:

| Constant | Meaning |
|---|---|
| `DATA_ROOT` | Runtime data: `data/memories/`, `data/logs/`, `data/library/`, `data/notes.txt` |
| `CONFIG_ROOT` | Configuration: `config/lumi.yaml` |

Constants modules most often touch:

| Constant | Used for |
|---|---|
| `WORKSPACE_ROOT` | Root of the filesystem sandbox for agent tools |
| `MODEL_NAME` | Main-path model spec |
| `FAST_MODEL_NAME` | Fast-path and background-task model spec |
| `FAST_MODEL_ENABLED` | Turns fast-path routing on or off |
| `MAIN_NUM_CTX` / `FAST_MODEL_NUM_CTX` | Context sizes for the two paths |
| `FAST_MODEL_KEEP_ALIVE` | How long Ollama keeps the model loaded |
| `LLM_ENDPOINT` | Ollama base URL |
| `TIMEZONE` | Timestamps and time questions |
| `OUTPUT_DEVICE_INDEX` | Audio output device for local playback |
| `HOST` | The active user object; the persona rebuilds when it changes |
| `ALLOW_LAN_EXPOSURE` | Whether the web server is exposed beyond the local machine |
| `LUMI_VERSION` | Version string reported by the About page and other modules |

Persistent files the modules read and write:

| Path | Owner |
|---|---|
| `data/memories/chroma.db` | `memory.py`. Holds two collections: `neuro_collection` (personal memories) and `library_docs` (uploaded files) |
| `data/memories/chroma.db`, collection `library_docs` | `memory.py` API, populated by `library_indexer.py` |
| `data/memories/users.db` | `user_auth.py` |
| `data/memories/session_state.json` | `session_state.py` |
| `data/memories/self_model.json` | `self_model.py` |
| `data/memories/emotional_state/{user_id}.json` | `emotional_state.py` |
| `data/memories/sdk_allowlist.json` | `sdk/server.py` (external, but the file lives under `data/memories/`) |
| `data/memories/sdk_token.txt` | `sdk/server.py` |
| `data/memories/memoryinit.json` | `memory.py` (optional seed) |
| `data/library/{documents,images,text}/` | `socketIO.py` writes, `library_indexer.py` indexes |
| `data/logs/chat_history.json` | `signals.py` (`load_history()` / `save_history()`); written whenever the prompter or the web server appends a message |
| `data/logs/events.log` | `log_hub.py` |

API keys and Discord IDs are read from `.env`, not `constants.py`.

## Dead or legacy files

Nothing in `main.py` spawns or imports these. They are kept for historical reference and are safe to ignore. If you find yourself tracing a bug into one, you are in the wrong file.

| File | Note |
|---|---|
| `audioPlayer.py` | Not spawned. Kept for historical reference. Playback now goes through `tts.py`. |
| `customPrompt.py` | Not spawned. Kept for historical reference. Persona now comes from `config/lumi.yaml`. |
| `stt.py` | Not spawned. Kept for historical reference. Speech-to-text now lives in `mic_input.py`. |
| `streamingSink.py` | Not spawned. Kept for historical reference. Voice receive now lives in `discordClient.py`. |
| `local_input.py` | Not spawned. Kept for historical reference. |
| `vts_manager.py` | Not spawned. Kept for historical reference. `vtubeStudio.py` is the live controller. |
| `sdk.py` | Not spawned or imported. Superseded by the `sdk/` package at the repo root. |

The edge-hardware layer (`modules/edge/`) was removed in commit `babb3fa`.
There is no separate upload analyzer; upload analysis lives inline in
`socketIO.py`.

## See also

- [`../docs/architecture.md`](../docs/architecture.md) — full turn flow and topology diagram
- [`../docs/discord-voice.md`](../docs/discord-voice.md) — DAVE decrypt, VAD, and reconnects
- [`../docs/models.md`](../docs/models.md) — model routing, providers, and thinking-mode handling
- [`../docs/configuration.md`](../docs/configuration.md) — `constants.py`, `config/lumi.yaml`, and `.env`
- [`../sdk/README.md`](../sdk/README.md) — external SDK, which sits outside this folder