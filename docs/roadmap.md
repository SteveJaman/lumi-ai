================================================================
  LUMI — COMPANION ARCHITECTURE ROADMAP
  Goal: Move from reactive chatbot to autonomous companion
  Reference: Neuro-sama (Vedal987), Neuro SDK (VedalAI/neuro-sdk)
  Created:  2026-09-19
  Updated:  2026-12-17

  STATUS: All ten architectural phases are complete.
          Released as v1.0.0 (2026-12-14); latest v1.1.2
          (2026-12-15). The remaining work is optional polish.
  (Streaming pipeline excluded by request)
================================================================

The core difference between Lumi and Neuro is not intelligence.
It is ARCHITECTURE. Neuro runs continuously, has internal state,
makes its own decisions, and acts without being prompted.

Lumi waits. Neuro lives.

Every phase below has closed that gap. What's left is tuning —
iteration against real use, not new subsystems.

================================================================
  CHANGELOG
================================================================
  Reverse chronological. What shipped, when, and why.
  Per-release details: CHANGELOG.md and RELEASE_NOTES_v*.md.

  2026-12-15  (v1.1.2)
    - Two-slot web fallback avatar (RELEASE_NOTES_v1.1.2.md): Lux's
      own Live2D model shows beside Lumi's in the web chat while her
      VTube Studio (port 8002) is down and she's in the chat (Duo or
      Lux); folder in data/avatars/live2d_lux.json. Each mouth moves
      only on her own lines. Both models draw on one shared canvas
      (the Live2D plugin's shaders only work on the first one).
    - /api/status adds chat_mode and vts_lux; avatar_frame_lux; the
      avatar socket events carry `who` (none means Lumi).

  2026-12-15  (v1.1.1)
    - Duo and voice fixes (RELEASE_NOTES_v1.1.1.md): the sister you
      name answers (Lumi's speculative draft is dropped when Lux or
      both are named); empty, failed or prompt-echoing drafts are
      thrown away; a finished question isn't held 1.5 s; the web
      typing bubble shows who is writing (thinking_speaker); relational
      recall reads entries directly when Chroma's index lags.

  2026-12-15  (v1.1.0)
    - The sisters grow apart (RELEASE_NOTES_v1.1.0.md): split speech
      (CONTINUATION_S 2.5 s, trail-off hold HOLD_REPLY_S 1.5 s, only
      strong words barge in, [Turn] log); Lux's own HybridIndex with
      ownership checks; Lux's own VTube Studio on port 8002; the
      persona registry and relational memory (gags, grudges, promises,
      each sister's own view); curiosity notes with an owner.
    - Autonomy layer, no model calls: per-sister state files, theory
      of mind (trust / annoyance / jealousy, intent), LiveEvent,
      ## Prosody in LUX.md, scripts/migrate_persona_state.py.

  2026-12-14  (v1.0.1)
    - Hardening release (RELEASE_NOTES_v1.0.1.md): Minecraft control
      API on :5058 with a token; chat archive, "Load older" and
      socket push (no duplicate emit); VTS-down web avatar; Discord
      DAVE follows the session, !voice_reconnect and a watchdog;
      30-message window, summary at 50, reflection self-filter, WAL;
      lumi-sdk package, actions/force, configurable SDK timeouts;
      echo correlation, clause TTS, BARGE_IN_COMMIT_MS = 1200;
      Lite Mode (<6 GB VRAM, LUMI_ENV=pi).

  2026-12-14  (v1.0.0)
    - Lumi 1.0 released: LumiSetup.exe on GitHub, installed copies
      update themselves.
    - Duo routing by name: one name, only she answers; both names
      (or a comparison, or "tell Lumi ...") and both answer; other
      mixes judged by one short model call. Whisper knows the names.
    - One sister at a time (turn lock), a 4-line [Name]: transcript,
      identity lines, Ollama repetition penalties on Duo lines, no
      filler tics, no self-address, no echo questions; Lux's lines
      are full replies about half the time.
    - Profiles page: Lumi / Lux switch, Lux's LUX.md in sections.
    - Also in 1.0: personas (your own characters), separate memories
      for Lumi and Lux, barge-in keeps only what you heard, the urge
      to speak.
  2026-12-12
    - Duo: Lumi and Lux talk in the same chat (Lumi / Duo /
      Lux switch, "lux, ..." for her alone, !duo <topic>).
    - Songs in a voice sample: Demucs + Seed-VC in a separate
      environment, saved to the karaoke folder with timed lyrics.
    - Web Stage page (karaoke, stream chat, editor and games) and
      Island controls; a roomier Island hover.
    - Lux, Streamer Mode, karaoke, the VS Code bridge, game
      events and the recent-rhythm line.
  2026-10-29
    - Talked Minecraft orders need her name ("Lumi, collect wood") and
      are only sent while the Minecraft AI switch is on and the agent
      runs; otherwise she says her game is off. New: "drop" orders and
      "construct a house". Spoken orders from the local mic now work
      (they were never marked as the host's).
  2026-10-28
    - Real barge-in: talking over her (mic, Discord, or hold-to-talk in
      the web chat) stops the audio, the queued sentences, a Fish Audio
      request in flight and the reply still being written, closes the
      avatar's mouth, and her next turn knows she was interrupted.
    - [BODY STATUS] no longer needs the game agent connected, and says
      what she's fighting or escaping, what she holds, and what's near.
      MC_VISION_EVERY (opt-in) lets the agent glance through the viewer
      regularly and use what it sees when picking goals.
    - One Lumi across chat and game: a live [BODY STATUS] line in
      every chat turn, game moments move her mood (clamped), and
      milestones (a house, diamonds, a death) become memories.
    - When her Minecraft body keeps getting stuck, she looks through
      the live viewer and asks the vision model what's in the way.
    - Slurs are removed from what she says, silently; swearing stays.
    - Multi-game groundwork: BaseGameAgent, a game registry on the
      Games page, and a mock agent that plays nothing.
    - VOICE_ENGINE = "fish" | "local_fast" (Kokoro, not installed by
      default). Mood panel over the live view, and a red flash when
      she takes damage.
    - Chat and the game agent are fully separate: in-game "Lumi, …"
      orders go straight to the game agent without a chat turn, and in
      agent mode Lumi has dispatch_game_command, which hands an order
      over and returns at once.
    - Replies are one or two sentences again, like casual talk: a
      casual turn stops after two sentences. Stories, explanations,
      "how" and "why" questions and her backstory can still run long.
    - Talk to Lumi to steer Minecraft: say or type "follow me", "make
      me a stone axe", "go to sleep" in her chat or into the mic, and
      it goes to the game as an order (a "Sent to Minecraft" badge on
      your message) while she answers in a line. Host only. `!mc
      <order>` always sends.
    - Minecraft beds: she makes one (three sheep), sets her respawn
      point at it by day, and sleeps at night, killing monsters that
      are too close first. She gets up in the morning or when needed.
      Orders: "make a bed", "set your spawn", "go to sleep".
    - Minecraft movement: she sprints to catch up with you (not when
      hungry, and walks the last few blocks), swims after you across
      water, flies to you in creative, and glides with an elytra
      (with firework boosts) instead of taking fall damage.
    - In Minecraft she's attached to you by default: she follows you,
      does your orders, and goes back to following after each one,
      until you tell her to do her own thing (`MC_DEFAULT_MODE`).
    - Minecraft tools beyond pickaxes: orders like "make a stone axe"
      or "craft me an iron sword" get the materials and craft that
      tool (before, "stone axe" was read as a cobblestone order). After
      the stone pickaxe she crafts a stone axe and sword like a player
      would, and chops with the axe. Her join message waits for
      health and hunger instead of saying "?/20".
    - Minecraft perception and reflexes adapted from AIRI's
      integration (moeru-ai/airi, MIT): the real damage source on
      1.20+ servers instead of the nearest hostile, damage causes
      (fall, lava, fire, drowning, starving, player, mob, arrow,
      explosion) in her events and death message, crouch-spam and
      player-hit events she reacts to (she crouches back), idle gaze
      at whoever's moving or gesturing, and eating at 6 HP or less
      without waiting for the agent. She no longer fights a nearby
      zombie after a fall, or anything after a player hits her.
  2026-10-24
    - Faster replies, 6-26 s down to about 1-4 s once the model is
      warm: Ollama at 127.0.0.1 (localhost cost 2 s per request on
      Windows), one num_ctx for every fast-model call (a change
      reloaded the model), the heartbeat on the fast model, static
      prompt blocks before the per-turn ones so Ollama's prompt cache
      covers them.
    - Streamed replies: each sentence is spoken as soon as it's
      written and the chat bubble grows live, so she can talk at
      length (a full backstory) and still start in about a second.
      No more cutting long answers to a paragraph.
    - Her backstory and lore are back in the prompt for turns about
      her past, for that turn and the next two.
    - The heartbeat speaks in her persona, and more often: after 90 s
      of quiet, at most every 3 minutes.
    - Game reactions are about herself (LumiBot is her), never the
      same line twice in a row, and may swear.
    - Chat and agent turns send a shorter persona prompt
      (build_chat_system_prompt, about 4k tokens). The full one was
      about 10k tokens in an 8k context, and Ollama dropped half of it.
    - Replies are cleaned before they're shown, spoken and stored:
      invented tags ([glancing], [patience]), trailing tags, emoji,
      parenthetical asides, and a sentence cut off by the cap.
    - Game events get a short reaction from her persona prompt plus a
      one-sentence instruction (run_event_reaction).
    - Prompt leaks fixed: the "TIME CHECK BEFORE YOU WRITE" block is
      gone, and the heartbeat no longer describes the TTS engine or
      lists tags Fish Audio doesn't know.
    - Raw [MINECRAFT EVENT] messages no longer show in the web chat.
    - bot.js: hostile-nearby cooldown 30 s, and at most 3 events of a
      kind per minute.
    - Traits retuned: playfulness 0.8, chaos 0.7, empathy 0.6,
      sarcasm 0.75.
    - She talks the way config/lumi.yaml describes her, not in a
      streamer voice: no lowercase one-liners or catchphrases.
    - scripts/setup_skin.py installs Lumi's skin for CustomSkinLoader:
      copies it to the mod's LocalSkin folder, puts LocalSkin first in
      CustomSkinLoader.json (with a backup), clears the mod's cache,
      and warns when the mod isn't installed. --from-sheet rebuilds
      the skin reproducibly from the reference sheet, which can't
      simply be cropped. Documented in docs/minecraft.md.
    - Minecraft survival and world switching. bot.js survival
      overrides (500 ms): drowning (swim up, dig the ceiling), lava
      and fire (walk to a safe spot), falls (log, water-bucket
      landing); emergencies interrupt skills and the agent waits.
      Movement rules: drops of 3 max, costly water, more blocks
      avoided. Danger sense (cave, hazards, oxygen) in /status, the
      game model's prompt, Lumi's status and minecraft_scan_environment.
      Death spot saved; retrieve_items goes back for dropped items
      within 5 minutes. POST /reconnect pings a world before switching
      and keeps the current one on failure; LAN worlds are discovered
      from Minecraft's UDP announcements and listed on the Games page,
      whose Server connection panel replaces editing .env.
    - Minecraft HUD on the Games page: connection line ("Connected as
      LumiBot (offline mode)"), pixel-art hearts, hunger and armor,
      the 27-slot inventory and hotbar with the held slot, local item
      textures from prismarine-viewer (no CDN), game-style tooltips,
      a Drop 1 / Drop stack menu (only drop_item is forwarded), and
      skin upload with PNG validation and a backup. bot.js /status
      adds slots, held_slot, armor, auth and version without changing
      the inventory list the agent reads; mc_agent_status reports
      armor and the hotbar. A fake-profile skin stays impossible on
      an offline LAN server; CustomSkinLoader still shows it.
    - Minecraft, from bridge to companion. The agent runs in the
      background under modules/game_manager.py, switched from a new
      Games page in the web UI; Lumi starts, watches and stops bot.js
      and plugin/minecraft_bot.py, and kills them if she exits.
      Goal picking moved to GAME_AGENT_MODEL (qwen2.5:3b) so chat
      models stay in VRAM. The fixed curriculum became an inventory-
      based tech tree (any wood type) with free-play goals, cooldowns
      and failure rests. bot.js gained self-defense, game events
      (spoken only for deaths, bosses and top loot by default), a
      7x7 house builder, branch mining, chests, give_item, a live
      viewer, a skin server, and an order inbox. Owner chat starting
      with "Lumi," and the Games page's directive box send orders
      that interrupt the current skill. The agent stays near the
      owner (25-block leash, 64 on projects). SDK events with
      silent:false now start a short spoken turn, held up to 20 s
      while Lumi is busy; SDK context finally reaches the prompt.
      Agent-mode tool look_at_minecraft captures the game window.
      A heap watchdog pauses the viewer after a 4 GB out-of-memory
      crash. Guide: docs/minecraft.md.

  2026-10-17
    - Minecraft integration. sdk/examples/minecraft/bot.js is a
      mineflayer bot registered as SDK client MinecraftBot with 13
      actions. MineDojo/Voyager is a submodule at plugin/voyager, and
      its control primitives (mineBlock, craftItem, smeltItem,
      placeItem, killMob, exploreUntil) run inside bot.js with
      Voyager's own scope. plugin/minecraft_bot.py is an autonomous
      agent (client MinecraftAgent) running a fixed curriculum from
      logs to diamonds, independent of main.py. plugin/mc_dashboard.py
      serves diagnostics on :5002, including a live server switcher
      for LAN worlds. Voyager's OpenAI-based agents are not used.
      (Its control API, then unauthenticated on :5057, needs a token
      on :5058 since v1.0.1.)
    - SDK docs corrected against the code: wire shapes, ping/pong
      direction, allowlist reload behaviour (per connection, no Lumi
      restart), write-tier confirmation, and the builder examples.
    - Web server robustness. A JSON error middleware wraps /api/*
      and /auth/*, so every failure is {"error": ...} and the
      traceback goes to the console. Memory and library calls from
      HTTP handlers moved to a dedicated single-worker executor
      (the web-memory thread); PDF/DOCX extraction moved to the
      default executor. The event loop no longer blocks on ChromaDB.
    - Upload pipeline. Image uploads no longer round-trip base64
      through the browser and chat history (it was unused and
      pushed images over ~750 KB past the 1 MB body limit). The
      duplicate scan only hashes same-size files and caches hashes.
      /api/history returns attachments as {name, kind} only.
    - Browser voice. One socket per page load (extra sockets
      replayed audio), opt-out reaches the server, MediaRecorder
      MIME detection for Safari/Chrome/Firefox, pointer-event
      hold-to-talk for touch, no stuck recording on a quick tap,
      CSRF and a 10 MB cap on /api/voice_message.
    - Web UI. Shared openModal() helper (stacking, Escape, focus
      return; queued duplicate prompts). theme-init.js applies the
      theme before first paint on every page; the theme follows
      the OS until chosen. Mood accents fade via @property and
      respect each theme. Thinking indicator anchored on content.
      Chat keeps scroll position on redraw, patches the newest
      bubble in place, and shows a "Latest" jump button. Real
      links for navigation with deep-link reload, keyboard-
      expandable memory rows, phone layout at <= 760px, broader
      reduced-motion coverage.
    - Docs pass against the code. Removed references to
      tests/test_phase9.py (never committed) and the edge layer
      (removed in babb3fa); documented local/cloud routing, the
      web server internals, and diagnostics telemetry.

  2026-10-12
    - File upload pipeline. Web chat accepts screenshots, PDFs,
      documents, and text files. Images go through the VLM
      (qwen2.5vl, moondream fallback) at upload time; documents
      are parsed directly. Every upload is written into
      data/library/{documents,images,text}/ with an auto-generated
      .meta.md sidecar that contains the extracted content. The
      sidecar is indexed into ChromaDB collection library_docs
      immediately, so uploads are retrievable on future turns
      via the passive library injection (chat mode) or the
      search_library tool (agent mode).
    - Duplicate detection. Byte-identical uploads return HTTP 409.
      The web client shows a Replace/Cancel modal. Replace deletes
      the old file, its sidecar, and its ChromaDB chunks before
      saving the new one.
    - Per-typed subfolder routing under data/library/. Filenames
      are <timestamp>_<original>; collisions get a _1, _2 suffix.
    - LibraryIndexer walker. Rescans every 60 seconds, indexes new
      files, prunes chunks for files deleted from disk.
    - Full documentation pass. Every file under docs/ was rewritten
      or patched against the current codebase. The stale XTTS-era
      models.md was replaced. The root README and per-folder
      READMEs are consistent with the code.
    - requirements.txt cleaned. Legacy-only packages (pydub,
      pynput, pyautogui) moved to a commented legacy block.
      spacy[ja] extra dropped — nothing imports it.

  2026-09-30
    - PHASE 9 COMPLETE. All 14 security hardening items addressed.
      HIGH: provenance markers on external content (9.1), deny-by-
      default SDK allowlist (9.2), per-client capability ceiling
      (9.3). MEDIUM: command allowlist (9.4), realpath sandbox
      (9.5), log scrubber + VLM output filter (9.6), LAN exposure
      gate (9.7), memory poisoning defense (9.8), Discord rate
      limit + injection filter (9.9), self-modification guard
      (9.10). LOW: tool-call anomaly detection (9.11), encryption-
      at-rest recommendation (9.12), dependency pinning (9.13),
      incident response playbook (9.14).
    - Two new test harnesses. tests/test_phase9.py (47 offline
      guard checks) and tests/test_debug.py (14-section project
      health check). [test_phase9.py was never committed to the
      repo; see 2026-10-17.]
    - requirements.lock.txt generated with pip freeze.

  2026-09-29
    - PHASE 9 PARTIAL. realpath sandbox (9.5), ALLOW_LAN_EXPOSURE
      gate (9.7), PROTECTED_PREFIXES for self-modification (9.10).
    - PHASE 8 COMPLETE. External SDK end-to-end. Server on
      127.0.0.1:5056, client library with reconnect, Neuro-shaped
      wire protocol, reference plugin demonstrated with screenshot
      and note-logging actions.

  2026-09-28
    - PHASE 7 COMPLETE. Discord voice with DAVE end-to-end
      encryption solved in pure Python via the davey module.
      DaveDecryptor bridge, per-SSRC Opus decoder pool, RMS VAD
      with hysteresis, roster tracking, group context injection.
    - PHASE 10 COMPLETE. Local web client at 127.0.0.1:5000 with
      chat, dashboard, memory browser, persona editor, model
      manager, cloud provider support, integrations page, settings
      page, setup wizard, voice in browser, per-user memory
      isolation, per-user emotional state isolation.
    - Multi-provider LLM layer. chat_sync("provider:model") with
      Ollama, OpenAI, Anthropic, Gemini, Groq, OpenRouter, and
      any OpenAI-compatible endpoint.
    - constants.py line patcher with compile-check and .bak.
    - .env writer with 0600 perms and masked-key responses.

  2026-09-27
    - PHASE 10 MVP. Web client with auth, chat, dashboard, memory
      browser, agent mode toggle, and shared history with the
      terminal.
    - Memory reflection Qwen3 thinking-mode bug fixed
      (think=False on all structured-extraction tasks).

  2026-09-19
    - Initial roadmap. Phases 1-6.5 complete: heartbeat, emotional
      state, ambient perception, episodic memory, multi-model
      orchestration, self-model, VTube Studio avatar control.

================================================================
  WHAT LUMI IS
================================================================
  A snapshot of the current architecture.

  Core loop
    - Prompter drives every turn. Command router, model routing,
      safety guards, tool dispatch.
    - signals.history is the shared state object. Terminal, mic,
      Discord, and web chat all append to it; the prompter picks
      up new messages on its next 50ms tick.
    - Every LLM call routes through chat_sync() in
      modules/llm_providers.py. Conversational paths, agent turns,
      memory reflection, session summary, self-model reflection,
      heartbeat decision.

  Agent tools
    - Built-in: read_file, write_file, list_dir, search_files,
      run_command, run_in_terminal, web_search, browse_url,
      recall_memory, search_library, vtube_set_expression,
      vtube_move.
    - SDK actions: any action registered by an external websocket
      client, exposed to the model as sdk__<name>.
    - Confirmation gates: write_file, run_command, run_in_terminal.
    - Path sandbox, protected prefixes, protected basenames,
      command allowlist, shell metacharacter refusal.

  Memory
    - ChromaDB collection neuro_collection: personal facts with
      timestamp / importance / valence / session_id / user_id.
    - Retrieval reweights: 0.50 similarity + 0.30 importance +
      0.20 recency (30-day half-life).
    - ChromaDB collection library_docs: uploaded files and their
      sidecars.
    - Per-user isolation on every read and write.

  Inner state
    - EmotionalState: valence, arousal, frustration, curiosity,
      boredom. Trait vector from lumi.yaml. Decay every 30s.
      Per-user instances keyed by HOST.user_id.
    - Six cognitive frames: play, strategy, chaos, social,
      learning, threat.
    - Self-model: emotional snapshots every 60s, behavioral
      pattern reflection every 10 min.
    - Heartbeat: fires every 30s, decides whether to speak
      unprompted. Gates on idle, cooldown, busy, late-night.

  Perception
    - Ambient perception: screen sample every 30s, VLM call only
      on window change or hash delta.
    - MultiModal: on-demand screenshot + VLM description for
      "look at my screen" questions.
    - File upload: VLM analysis of uploaded images at intake
      time.

  Voice
    - Fish Audio cloud TTS with inline emotion tags.
    - faster-whisper STT for local mic and Discord voice.
    - Barge-in via VAD. Multi-language reference selection.
    - Output routing: local speakers, Discord voice, browser
      tabs.

  Discord
    - Text channel reading, voice channel join, DAVE E2EE
      decryption in pure Python. The decryptor follows the
      connection's current DAVE session; !voice_reconnect and the
      VoiceWatch watchdog rebuild the connection (v1.0.1).
    - Per-user rate limit (10 msg / 60s) and injection filter.
    - Group context injection into the prompt.

  Avatar
    - VTube Studio: expression state tracking, keyboard fallback
      for hotkeys that the API silently accepts, parameter probing,
      organic motion, mouth-open sync from TTS envelope.
    - Passive emotion → expression: the first canonical Fish Audio
      tag in each reply drives the avatar.
    - Lux's own VTube Studio on port 8002 (v1.1.0); each line moves
      the avatar of whoever says it.
    - Web fallback: while VTube Studio is down, the web chat shows
      her Live2D/VRM model (v1.0.1), with a slot for Lux (v1.1.2).

  Web client
    - 127.0.0.1:5000, no build step. Local HTML/CSS/JS.
    - Pages: chat, dashboard, memory, persona, models,
      integrations, settings, login, setup wizard.
    - Auth: SQLite, argon2id, sliding sessions, CSRF, origin
      check, login rate limit.
    - Chat pushed over socket.io (chat_message / chat_edit /
      chat_reset, v1.0.1); replies grow in place sentence by
      sentence; status is still polled. Voice in browser over the
      same socket. One socket per tab, server-side opt-in.
    - Chat archive in SQLite with "Load older messages" (v1.0.1).
    - Server: JSON error middleware on /api/* and /auth/*;
      memory/library work on a dedicated background thread.
    - UI: shared modal helper, pre-paint theme, mood-accent fades,
      scroll-preserving chat with a jump button, phone layout.

  External SDK
    - WebSocket server on 127.0.0.1:5056.
    - Token auth, per-client allowlist, capability tiers.
    - Client library and reference plugin.
    - Modeled after Neuro SDK's wire protocol.

  Diagnostics
    - Log hub at 127.0.0.1:5001: secret-scrubbed events in an
      800-entry ring buffer plus data/logs/events.log, served to a
      dashboard that polls /events every 2s.
    - scripts/check_system.py: machine pre-flight.
    - tests/test_debug.py: whole-project health check.
    - tests/test_all_features.py: end-to-end feature smoke test,
      including the sandbox, shell, provenance, and redaction
      guards.
    - tests/test_comprehensive.py: integration + hardware.

================================================================
  PHASES — FINAL STATUS
================================================================

  Phase  1     Heartbeat                           COMPLETE
  Phase  2     Emotional state + frames            COMPLETE
  Phase  3     Ambient perception                  COMPLETE
  Phase  4     Episodic memory                     COMPLETE
  Phase  5     Multi-model orchestration           COMPLETE
  Phase  6     Self-model                          COMPLETE
  Phase  6.5   VTube Studio avatar control         COMPLETE
  Phase  7     Discord voice bridge                COMPLETE
  Phase  8     External SDK                        COMPLETE
  Phase  9     Security hardening                  COMPLETE
  Phase 10     Local web client                    COMPLETE

  Optional, not started:
    Phase 7.6  Silero-VAD for local mic VAD
    Phase 7.7  True presence tracking
    Phase 8.6  SDK packaged as pip-installable library
               (partly: pip install ./sdk since v1.0.1; not on PyPI)
    Phase 8.7  SDKs for TypeScript, C#, other languages

================================================================
  WHAT'S LEFT
================================================================
  Nothing blocking. Everything below is optional polish. Pick
  from this list based on what actually bothers you during use.

  Pending fixes (all optional)
    [ ] Signature phrases copied verbatim.
        Lumi occasionally pastes a signature_phrases line verbatim
        instead of paraphrasing. Fix: add a rule to lumi.yaml
        through the persona editor that signature_phrases describe
        a shape, not a script.

    [x] Memory reflection prompt lets Lumi-facts through.
        Fixed in v1.0.1: the reflection drops facts in her own voice,
        restatements of her lines and descriptions of her or Lux
        (memory._self_echo), logged to
        data/tasks/discarded_memories.jsonl.

    [x] History collapse caps backfill depth.
        Fixed in v1.0.1: the model sees the last 30 messages, the
        summary starts past 50 (it was 25, with replies cut at 20),
        and every message is kept in the chat archive.

    [ ] /auth/logout has no CSRF or origin check.
        A cross-site page can sign the user out. Fix: apply
        _origin_ok() and _require_csrf() as on other POST routes,
        and send the token from doLogout() in web/app.js.

    [ ] Revoked sessions keep their socket.io connection.
        Fix: track sid -> session token and disconnect matching
        sockets when a session is revoked.

    [x] web_message is emitted twice per web chat message.
        Fixed in v1.0.1: web_message and _broadcast_history are gone;
        the history's own listener pushes chat_message once.

    [x] sdk/actions/force is answered.
        Fixed in v1.0.1: one model call picks one of the offered
        actions (only the client's own), then the normal invoke with
        the allowlist policy and the approval gate. priority and
        ephemeral_context are accepted but not used yet.

    [~] SDK client is pip-installable, not on PyPI.
        v1.0.1: sdk/pyproject.toml builds lumi-sdk (import lumi_sdk;
        pip install ./sdk). Publishing to PyPI is still to do.

  Known architectural limitations
    These are not bugs. They are documented behaviors.

    [!] VTS multi-item request fabrications.
        On requests with more than ~3 items, Lumi sometimes
        narrates success in prose instead of firing each tool
        call. Fabrication guard catches most shapes but not all.
        Workaround: use !set terminal commands for batch
        operations.

    [!] VTS state drift on manual hotkey presses.
        If you toggle an expression by hand in VTS, the module's
        internal state tracker goes stale. Workaround: !set
        <name> on/off corrects it idempotently.

    [!] Discord voice reconnects are rationed.
        Before v1.0.1 a reconnect left the DAVE decryptor on the
        old session and the bot went silently deaf, so the rule
        was "restart, never reconnect". That rule is gone: the
        decryptor follows the current session and a reconnect
        rebuilds the voice client and sink. The watchdog
        reconnects at most 3 times an hour, 60 s apart; after
        that, !voice_reconnect by hand, or restart Lumi.

    [!] Host name baked into legacy memory facts.
        Facts imported before the per-user migration carry the
        name "anthony" in their text. New facts carry the current
        HOST.user_id. Low-impact; the read path filters by
        user_id.

    [!] moondream description quality.
        The small VLM used for ambient perception is structurally
        correct but sometimes misnames applications. Cosmetic.

    [!] Duplicate facts across reflection passes.
        The reflection loop can extract the same fact twice from
        different windows. Cosmetic.

    [!] Ambient perception first-run delay.
        The first ambient description takes a few seconds to
        appear while the VLM warms up. Cosmetic.

    [!] Model pickiness on tool-call format.
        Small models occasionally emit tool calls as prose or as
        bracketed pseudo-calls. The prompter has a five-format
        recovery chain, but the recovery is not perfect. Known.

    [!] Log hub port conflicts.
        Ports 5000 (web client), 5001 (log hub), 5056 (SDK), and
        5055 (reserved for a future voice bridge) must all be
        free at boot. Change DEFAULT_PORT in modules/log_hub.py
        if 5001 is occupied.

================================================================
  RECOMMENDED NEXT STEPS
================================================================

  Step 1  ->  USE LUMI.
              Real use drives the next round of tuning. The
              architecture is done. What's left is iteration
              against actual behavior — how she sounds when she's
              bored, how often the heartbeat fires, whether the
              memory reflection quality is good enough.

  Step 2  ->  WHEN READY: PUBLISH THE SDK.
              lumi-sdk already builds from sdk/pyproject.toml
              (pip install ./sdk, v1.0.1). What's left is
              publishing it on PyPI, ideally without server.py,
              which needs Lumi's own modules. This unblocks
              external developer adoption.

  Step 3  ->  OPTIONAL POLISH.
              Pick from the Pending Fixes list based on what
              actually bothers you during use. Nothing there is
              blocking.

  Step 4  ->  IF YOU WANT A V2:
              - silero-vad for local mic VAD (7.6)
              - True presence tracking (7.7)
              - SDKs for TypeScript and C# (8.7)
              - Fine-tune a base model on chat logs

================================================================
  WHAT VEDAL HAS THAT THIS WON'T FULLY CLOSE
================================================================

  - 100+ hours of fine-tuning on chat logs from real viewers
  - A larger base model
  - Years of iterative tuning on the heartbeat threshold
  - A team of collaborators
  - Actual viewer interaction data
  - His own C# Discord library (VedalAI) with native voice
    receive
  - A mature, published SDK with clients in 10+ languages

  The architecture is replicable. The tuning is not.
  You will get 70-80% of the feel with 100% of the
  architecture. The last 20% is data, time, and iteration.

================================================================
  WHAT YOU HAVE CLOSED
================================================================
  The full list of shipped subsystems.

  Autonomy
    ✅ Heartbeat — autonomous initiation with idle, cooldown,
      busy, and late-night gates
    ✅ Emotional state — five variables, trait vector, decay
    ✅ Cognitive frames — six context-aware delivery modes
    ✅ Session continuity across restarts
    ✅ Self-model — pattern tracking, periodic reflection,
      sparse injection

  Voice and presence
    ✅ Canonical Fish Audio emotion tags
    ✅ Non-canonical tag stripping
    ✅ Two-anchor time injection
    ✅ Neuro-adjacent speech cadence
    ✅ Conversational prose enforcement
    ✅ Passive emotion → expression (voice and avatar in sync)
    ✅ Discord voice receive — DAVE solved in pure Python
    ✅ Discord voice send — FFmpeg + server-mute auto-clear
    ✅ Multi-speaker attribution
    ✅ Group context injection
    ✅ Roster awareness
    ✅ Voice in browser

  Memory
    ✅ Episodic memory with timestamps + importance
    ✅ Weighted memory retrieval (similarity + importance +
      recency)
    ✅ Reflection pass reliability (think=False on structured
      extraction)
    ✅ Backfill importer from chat history
    ✅ "When did we..." temporal queries
    ✅ Per-user memory isolation
    ✅ Per-user emotional state isolation

  Perception
    ✅ Continuous screen perception (ambient sampler)
    ✅ On-demand multimodal screen capture
    ✅ File upload analysis via VLM at intake time
    ✅ Library RAG with auto-generated sidecars

  Agentic tool use
    ✅ Structured tool calling via Ollama /api/chat
    ✅ Multi-format tool-call recovery (5 formats)
    ✅ Command filtering, anchored retries
    ✅ Simulated-action detection, intent-announcement guard,
      refusal guard, no-tool-call retry
    ✅ Read-only query gate
    ✅ No-op write guard, duplicate-call guard
    ✅ Protected files and protected prefixes
    ✅ Path sandbox (realpath + normcase)
    ✅ Auto-backup on overwrite
    ✅ Linux-command blocklist
    ✅ Command allowlist
    ✅ Shell metacharacter refusal

  Lumi and Lux (v1.0.0 to v1.1.2)
    ✅ Duo chat with routing by name and one sister at a time
    ✅ Separate memories and hybrid indexes per sister
    ✅ Persona registry and relational memory
    ✅ Per-sister state and theory of mind (no model calls)
    ✅ Lux's own VTube Studio avatar and web fallback slot

  Avatar
    ✅ VTube Studio control
    ✅ Expression state tracking + idempotent toggle
    ✅ Keyboard fallback for VTS hotkey quirks
    ✅ Natural-language alias resolution
    ✅ Fabrication guard for narrated state changes
    ✅ Organic motion, blink scheduler, mouth-open sync

  Model orchestration
    ✅ Multi-model orchestration with VRAM deduplication
    ✅ Fast/full path routing
    ✅ Multi-provider LLM support via chat_sync
    ✅ Cloud providers: OpenAI, Anthropic, Gemini, Groq,
      OpenRouter, any OpenAI-compatible
    ✅ Qwen3 thinking-mode handling per task type

  Web client
    ✅ Auth (SQLite + argon2id + sliding sessions + CSRF +
      rate limit)
    ✅ Chat pushed over socket.io, tag chips, agent-mode toggle
    ✅ Dashboard with live log hub event stream
    ✅ Memory browser with search, edit, delete, export
    ✅ Persona editor with form fields, raw YAML, preview
    ✅ Model manager (list, load, unload, pull, delete,
      routing)
    ✅ Cloud provider setup (API keys, base URL overrides,
      test connection)
    ✅ Integrations page (Ollama, VTS, Discord, Fish Audio,
      Browser)
    ✅ Settings page (General, Security, Advanced, About)
    ✅ Setup wizard
    ✅ File uploads with duplicate detection
    ✅ Voice in browser (single socket, MIME detection, touch)
    ✅ JSON API errors and a background memory thread
    ✅ Shared modal helper, pre-paint theme, mood-accent fades
    ✅ Scroll-preserving chat with jump-to-latest
    ✅ Keyboard navigation and phone layout

  External SDK
    ✅ Server on 127.0.0.1:5056
    ✅ Client library with reconnect
    ✅ Neuro-shaped wire protocol
    ✅ Token auth
    ✅ Per-client allowlist
    ✅ Capability tiers (read / write / dangerous)
    ✅ Confirmation gate for write actions
    ✅ Reference plugin (screenshot + note logging)

  Security
    ✅ Prompt injection provenance markers
    ✅ SDK allowlist + capability policy
    ✅ Command execution sandboxing
    ✅ Filesystem realpath sandbox
    ✅ Log scrubber + VLM output filter
    ✅ Network exposure gate
    ✅ Memory poisoning defense
    ✅ Discord rate limit + injection filter
    ✅ Self-modification guard
    ✅ Tool-call anomaly detection
    ✅ Dependency pinning
    ✅ Incident response playbook

  Diagnostics
    ✅ Structured diagnostics with localhost dashboard
    ✅ Pre-flight system check (scripts/check_system.py)
    ✅ Project health harness (tests/test_debug.py)
    ✅ End-to-end feature harness (tests/test_all_features.py)
    ✅ Integration harness (tests/test_comprehensive.py)
    ✅ Pytest suite for pure-logic modules

  Housekeeping
    ✅ .gitignore covering every runtime path
    ✅ Per-folder READMEs (modules, web, sdk, data, tests)
    ✅ Full docs/ folder with consistent sections
    ✅ .env writer with 0600 perms and masked-key responses
    ✅ constants.py line patcher with compile-check and .bak

================================================================
  WHAT YOU HAVE NOT CLOSED
================================================================
  All optional. Nothing here blocks any current feature.

    ◐ SDK packaging for third parties (Phase 8.6): pip install
      ./sdk works since v1.0.1; not published on PyPI
    ❌ SDKs in other languages (Phase 8.7)
    ❌ Silero-VAD (Phase 7.6 — optional)
    ❌ True presence tracking (Phase 7.7 — optional)
    ❌ Fine-tuning a base model on chat logs

================================================================
  END OF ROADMAP
================================================================