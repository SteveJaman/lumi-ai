# Known Limitations

Lumi is designed as a localized, single-process AI companion. While
highly capable, the architecture makes specific trade-offs regarding
external platform integrations, state management, and rendering.

**Note on security.** Prior to Phase 9 this file listed prompt
injection, command execution, SDK auth, and memory poisoning as known
gaps. All of those are now closed. See [security.md](security.md) for
the current threat model and the guards that back it. The last one, the
Minecraft bot's unauthenticated control API, was closed in v1.0.1 (a token
on every request; see [security.md](security.md#minecraft-bot-control-api)).
Everything else here is architectural.

## Discord Voice Bridge (DAVE E2EE)

* **Frame drops on session boundaries:** Discord voice drops 15–20% of
  frames during DAVE session boundaries. Any frame arriving during a key
  rotation or a speaker's join transition is dropped by the receiving
  session. This is an inherent property of the E2EE protocol and cannot
  be fixed at the application layer. Since v1.0.1 the decryptor follows the
  connection's current DAVE session, so a re-key no longer leaves her deaf;
  the drop rate is in `!voice_stats` (`dave_frame_drop_pct`), and windows
  with 5% drops or more are logged.

* **Barge-in cuts mid-word:** Talking over Lumi stops her (the local mic,
  Discord voice, or hold-to-talk in the web chat), including the reply she
  was still writing. The audio stops where it is, so the last word can be
  cut off. Typing in the chat doesn't interrupt her. With the local mic she
  waits to hear real words first (1.2 s of speech, or "wait" / "stop"), so a
  "yeah" doesn't stop her; Discord voice and hold-to-talk still stop her at
  once. If you pause mid-thought and go on within 2.5 s, the second half counts
  as the same turn and only "wait", "stop", "hold on" and similar words stop
  her (`LUMI_CONTINUATION_S`); a pause longer than that starts a new turn.
  A transcript that sounds trailed off is held 1.5 s before she answers. A finished question
  (ending in "?" or "!") isn't held, nor is one that ends with a period on "that", "I", "we",
  "you" or "they" ("...the code I gave you."); a real trailing phrase ("and then I went to
  the", "um", "...") still is.

* **Not true full duplex:** She can't speak and listen to new words at the
  same time inside one model; the pipeline is still listen, think, speak,
  with the overlaps handled by rules (modules/duplex.py). The echo guard is
  suppression, not acoustic echo cancellation. Since v1.0.1 it also checks
  the mic against her playback, which helps with loud speakers, but talking
  quietly over her may still not register. Headphones avoid it. Barge-in
  needs 1.2 s of sustained speech (or "wait" / "stop"), so a one-word
  "what?" over her no longer stops her.

* **State-dependent roster events:** `signals.voice_context` relies on
  Discord's gateway. If Discord's `on_voice_state_update` event lags
  during gateway hiccups, the roster will be stale for a few seconds
  until the next update.

* **Reconnects are a full rebuild, and rationed.** The old rule (never
  reconnect at runtime, restart the process) is gone since v1.0.1. A
  reconnect (`!voice_reconnect`, or the `VoiceWatch` watchdog after two
  windows of 80%+ DAVE drops or 15 s disconnected) builds a new voice client
  and sink, so she misses what is said for the few seconds it takes. The
  watchdog waits at least 60 s between reconnects and stops after 3 in an
  hour until you run `!voice_reconnect` yourself. Never reattach an old sink
  to a new connection. If voice still fails after a reconnect, restart Lumi.
  See [discord-voice.md](discord-voice.md#reconnects-v101).

## Visual & Avatar Rendering

* **VTube Studio is still the main avatar.** Expressions, accessory
  toggles and hotkeys only exist in VTube Studio (`modules/vtubeStudio.py`;
  Lumi's on port 8001, Lux's own on 8002 since v1.1.0). Since v1.0.1, while
  VTube Studio is closed or reconnecting, the web chat shows her Live2D (or
  VRM) model in a panel, rendered in the browser (`web/vts-fallback.js`),
  with mouth and motion from her own frames; it goes when VTS connects.
  Since v1.1.2 Lux gets her own slot beside Lumi's while her VTS is down and
  she's in the chat (Duo or Lux). Limits of the fallback:
  - It's only in the web chat on this PC: not on a remote device (the model
    files are host only), and not in the Island.
  - Nothing shows at boot before the first connect, when VTS is turned off
    in Lumi, without a model on this PC, or in Lite Mode.
  - Lux's slot needs her model folder in `data/avatars/live2d_lux.json`.
    Without it, and without a second VTube Studio on 8002, her lines move
    Lumi's model.

* **VTS state drift on manual hotkey presses.** The expression state
  tracker in `modules/vtubeStudio.py` records each toggle flip it
  performs, but it cannot observe hotkeys the user presses directly in
  VTS. If you toggle an expression by hand, Lumi's idea of the current
  state is stale until the next `set_expression` call. Use
  `!expressions` to see what she thinks the state is.

## Audio & VAD Pipeline

* **FFmpeg silent no-ops:** The `discord.FFmpegPCMAudio` sink can
  silently fail if the system FFmpeg installation is broken (e.g., a
  dead conda shim shadowing a valid winget build). The `after` callback
  will report a clean completion even though no audio is actually
  transmitting to Discord.

## Memory & Local RAG

* **One process per memory folder.** The ChromaDB memory pipeline
  is a persistent local client embedded in `data/memories/`. Running a
  second instance of Lumi, or writing memories from a standalone script
  while she runs, can still hit SQLite lock errors or lose writes. Since
  v1.0.1 every Lumi SQLite file opens in WAL mode with a 5 s busy timeout,
  and the first process holds `data/memories/.lumi.lock`: a second one gets
  a red warning. It is a warning, not an exit, so don't ignore it.

* **The self-reflection filter is heuristic.** Since v1.0.1 the reflection
  pass drops facts in her own voice, facts that only restate her own lines,
  and descriptions of her or Lux's personality (`memory._self_echo`;
  logged as `discarded_self_reflection` in
  `data/tasks/discarded_memories.jsonl`). It matches patterns rather than
  understanding them, so an odd phrasing can still get through, and a real
  fact can occasionally be dropped. Check the discarded log if a memory you
  expected is missing.

## Session & History

* **The model sees a window, not the whole chat.** Each turn sends the
  last 30 messages (`HISTORY_WINDOW`) within a character budget
  (`WINDOW_CHARS`). Past 50 entries (`SUMMARIZE_AT`), `add_message()`
  replaces the older ones with one summary block and keeps the last 30;
  the reply paths cap history at 50 with `signals.cap_history`. On boot
  the last 30 saved entries are loaded. Every message is still kept word
  for word in the chat archive (v1.0.1) and can be paged back with "Load
  older messages", but the model doesn't read the archive; the memory
  reflection pass captures durable facts.

## Web Client

* **Status is polled.** Chat is pushed over socket.io (v1.0.1), and a reply
  grows in its bubble sentence by sentence as she writes it, but status
  still arrives on the next `/api/status` poll (up to 2 s). It has `thinking_speaker`
  (`lumi`, `shadow` for Lux, or empty), and `ai_thinking` is also true while a Duo line is
  being written; the typing bubble uses it to show who is writing.

* **"Load older" starts at v1.0.1.** The chat archive keeps every message from
  then on; messages folded into the summary before it are gone.

* **Revoked sessions keep open sockets.** Revoking a session from
  Settings → Security stops its HTTP requests immediately, but a socket.io
  connection it already opened stays connected until the tab closes. That
  socket can still receive TTS audio and send the legacy control events.

* **Logout has no CSRF check.** `/auth/logout` doesn't verify origin or
  CSRF, so a cross-site page can sign you out. It cannot do anything else.

* **Browser support for voice and motion.** Hold-to-talk needs
  `MediaRecorder` (the button is disabled without it). The smooth mood-accent
  fade needs CSS `@property`; older browsers switch colours instantly.

* **The Dashboard is a snapshot.** The web Dashboard page fetches the log
  hub's events once per visit or Refresh click. The log hub's own page at
  `127.0.0.1:5001` re-polls every 2 seconds and is the live view.

## SDK

* **`actions/force` ignores `priority` and `ephemeral_context`.** Since
  v1.0.1 Lumi answers a force: one model call picks one of the offered
  actions and she invokes it. Both fields are accepted but don't change
  anything yet. A forced `write` or `dangerous` action needs an approval
  screen open (web app or Island); there's no terminal y/n for it.

* **`lumi-sdk` isn't on PyPI.** Install it from a checkout with
  `pip install ./sdk` (v1.0.1). The wheel also carries `server.py`, Lumi's
  own side of the socket, which needs Lumi's modules.

* **A timed-out invocation isn't cancelled on the client.** Lumi waits for
  the action's `timeout_s`, else `LUMI_SDK_INVOKE_TIMEOUT_S` or `LUMI.md`
  `## SDK` `invoke_timeout_s` (default 30 s, 1 to 300). After that her model gets `action timed out` while the client
  may still be working.

## Minecraft

* **No LLM-written skills.** Voyager's curriculum, action and critic
  agents are not used, because they need the OpenAI API. The game agent
  chooses among fixed, hand-written skills (the tech tree, free-play goals,
  house, branch mine). It does not learn new ones.

* **Pathfinding gives up on hard paths.** Mineflayer's pathfinder plans for at
  most `PATH_THINK_MS` (10 s) and then reports "Took to long to decide path to
  goal!", typically for ores behind solid rock or logs high in a canopy. Such
  steps keep whatever they collected, and the agent falls back to branch
  mining or exploring, but a specific block may stay out of reach.

* **Orders are parsed, not understood.** Common phrasings ("get me 5
  diamonds", "follow me", "give me the pickaxe") are handled in code;
  anything else depends on a 3B model's judgment. Diamond tools,
  enchanting, farming and the Nether aren't supported.

* **`/tp` needs cheats.** Getting unstuck on the way back to you, or
  returning when you're out of tracking range, uses `/tp`, which a LAN world
  only allows with cheats on.

* **`look_at_minecraft` shows your client.** It captures the Minecraft window
  on this PC, which is *your* view, and the small vision model embellishes.
  LumiBot's own view is the live viewer.

* **The live viewer is memory-hungry.** It serializes every chunk for each
  open browser. A watchdog pauses it above `VIEWER_HEAP_LIMIT_MB`; with
  several viewer tabs open it pauses often.

* **A custom skin needs a client mod.** A vanilla LAN world can't receive a
  skin from an offline-mode bot. CustomSkinLoader shows it on your screen
  only, and other players need the mod and the file too.

* **Some HUD items have no icon.** The HUD uses the textures bundled with
  prismarine-viewer. Blocks without a flat item icon fall back to a face
  texture, and a few (a chest, for example) show their name instead. The HUD
  refreshes every 2 seconds, so it lags the game slightly.

* **Long skills outrun Lumi's timeout.** Mining or exploring often
  takes longer than the SDK's 30 s, so Lumi reports a timeout while the
  bot finishes the job. The autonomous agent waits up to 135 s.

* **No bow combat.** `minecrafthawkeye` isn't installed, so `shoot()`
  and `killMob` with a bow in hand fail. Melee works.

* **LAN discovery needs the local network.** Worlds are found from
  Minecraft's UDP announcement on `224.0.2.60:4445`. If that port is taken or
  firewalled, or the world is on another network, type the host and port.

* **Survival is best-effort.** Drowning and lava are handled within half a
  second, but a lava escape needs a safe spot within 6 blocks, the water-bucket
  landing needs a bucket in the inventory and some luck with timing, and
  there's no handling for suffocation, starvation without food, or the void.
  Dropped items despawn 5 minutes after death, so a far-away death may be
  unrecoverable.

* **One bot per `bot.js`.** Each process controls one account, and two
  processes need different `BOT_CONTROL_PORT` values.

## Singing and Duo

- Converting a song takes a while (about 100 s for a 60 s song on an RTX 2080 Ti) and unloads Ollama's
  models, so the next reply is slow. It doesn't run in Gaming Mode.
- Transcribed lyrics have mistakes. An `.lrc` beside the source song is used instead.
- The result only sounds as good as the voice sample; a sung, clean sample works best.
- Seed-VC is no longer maintained.
- Duo banter on a small local model can repeat itself or mix up who said what.

## Model Behavior

* **Model pickiness on tool call format.** Small models occasionally
  emit tool calls as prose, as bracketed pseudo-calls, or as malformed
  JSON. The prompter has a multi-format recovery chain (see
  [architecture.md](architecture.md)) but the recovery isn't perfect.
  When the model refuses to emit a properly formatted call, the turn
  ends with a prose response instead of a tool result.

* **VTS multi-item fabrications.** If a user asks Lumi to change several
  appearance items at once, she may claim to have done all of them after
  only calling one tool. Low priority.