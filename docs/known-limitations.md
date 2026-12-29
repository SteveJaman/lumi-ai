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
  be fixed at the application layer.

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
  with the overlaps handled by rules (modules/duplex.py). What you say over her is kept without
  her words. For a short "wait" or "stop" under loud speakers her own playback
  is subtracted from the mic first (v1.10.1); in a simulated room that heard 75
  of 80, "hold on" least often. Anything else you say still comes from the
  untouched mic, and her own echo can now and then still stop her. Not tested
  with a real speaker and microphone. Headphones avoid all of it. Barge-in
  needs 1.2 s of sustained speech (or "wait" / "stop"), so a one-word
  "what?" over her no longer stops her.

* **State-dependent roster events:** `signals.voice_context` relies on
  Discord's gateway. If Discord's `on_voice_state_update` event lags
  during gateway hiccups, the roster will be stale for a few seconds
  until the next update.

* **Strict no-reconnect rule:** Disconnecting and reconnecting the voice
  client at runtime leaves the DAVE session out of sync with the sink's
  SSRC mapping, causing the bot to silently go deaf. If voice receive
  fails, the entire process must be restarted. No runtime reconnect
  logic should be added to `modules/discordClient.py`.

## Visual & Avatar Rendering

* **External VTube Studio Dependency:** Unlike browser-native VTuber
  frameworks, Lumi does not contain a native WebGL/Three.js rendering
  engine. She relies entirely on an external VTube Studio instance for
  2D Live2D rendering, managed via `modules/vtubeStudio.py`. If VTube
  Studio crashes or the local websocket drops, visual lip-sync and
  emotional expressions will fail silently until the connection is
  restored.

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

* **Single-process database lock:** The ChromaDB memory pipeline
  initializes as a persistent local client embedded directly in the
  `data/memories/chroma.db` directory. It is strictly locked to the
  active Python process. Running a second instance of Lumi
  simultaneously, or attempting to write memories from a standalone
  script while the main agent loop is running, will trigger SQLite
  database lock errors.

* **Memory reflection prompt lets through facts about Lumi herself.**
  The reflection pass occasionally extracts a fact whose subject is the
  assistant rather than the user ("Lumi is sarcastic"). The poisoning
  guards in Phase 9.8 reject imperative phrasing and URL patterns but do
  not yet reject self-referential facts outright. Low-impact — these
  facts are rarely retrieved — but a known quality issue.

## Session & History

* **Old turns collapse into a summary.** When `signals.add_message()`
  pushes history past 50 entries, `quantize_history()` replaces the older
  turns with one summary block and keeps the newest whole turns (up to 30
  messages) verbatim. Since v1.2 every cut (the model's window, the 50-entry
  cap, the 200-entry hard cap, the summary and the history loaded at boot)
  falls between turns: a turn is your message plus her reply and any Duo,
  game or tool lines after it, so a reply is never kept without the message
  it answers. The windows are still counted in messages, not turns, so a
  long Duo exchange leaves room for fewer turns. Only microphone and Discord
  input go through `add_message()`; the terminal, web chat, and the
  prompter's replies append to `signals.history` directly and don't trigger
  the collapse themselves. Long conversations lose verbatim context; the
  memory reflection pass captures durable facts first.
* **One turn bigger than the window.** If your newest turn alone is over 30
  messages or the character budget (a very long Duo exchange or paste), its
  newest messages are kept one by one, the way every cut worked before v1.2.

## Web Client

* **Status is polled.** Chat is pushed over socket.io (v1.0.1), but status
  still arrives on the next `/api/status` poll (up to 2 s). It has `thinking_speaker`
  (`lumi`, `shadow` for Lux, or empty), and `ai_thinking` is also true while a Duo line is
  being written; the typing bubble uses it to show who is writing.

* **"Load older" starts at v1.0.1.** The chat archive keeps every message from
  then on; messages folded into the summary before it are gone.

* **Replies are not streamed.** The chat client can patch the newest
  bubble in place, but the backend writes each reply to history once, when
  it is complete.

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
- Duo talk runs on one local model for both sisters. They can still take a line for theirs that was meant for you, make the same
  point twice, answer beside the point or tease at the wrong moment; how often is in the
  [evaluation](history/intelligence-evaluation-1.10.2.md). That was measured with `gemma4:12b-it-qat`;
  `gemma4:e4b-it-qat`, which talks now, is quicker but blunter ([performance.md](performance.md)). Without either they talk as in 1.10.1, which is clearly worse
  ([conversation-evaluation.md](conversation-evaluation.md)). With VTube Studio using most of the GPU a line takes about 3 seconds
  to write, so quick back-and-forth depends on lines being prepared while the last one is spoken.
- **No overlapping voices.** Lumi and Lux speak one at a time (`room_manager.TURN`); two
  voices talking over each other at once is out of scope for v1.2. Each avatar's mouth still
  moves only on her own lines.

## Model Behavior

* **Things you said a while ago.** The sisters see about the last 80 messages with the newer talking models (30 with the older ones), fewer when
  messages are long. In a long talk they forget what came before that
  unless it was saved to memory: "what should I wear to it?" fails if the interview came up 14 minutes earlier.
* **Memory questions in 1.10.2.** Before she answers, a short call checks what your message needs against what she knows. It can
  misread an odd question, and it is skipped beside a game, where she is easier to fool. Serious moments, good night and
  made-up games are recognised by words, so unusual wording can be missed.
* **What the word checks don't catch** (from 1.10.1; the only ones used by the older models)**:** a reply that says the same thing in other words, and a dropped subject
  under another name ("dessert" for "cake"). She is asked again once, so a second bad answer in a row is said (except
  remembering something you never told her: then she says she doesn't remember).
  A made-up answer to a question about your own life ("what did I have for lunch?") is asked again when hardly a word of it
  is in what she was given; one that borrows a few real words passes. The checks compare words, so a vague
  invention passes, a figure of speech is sometimes sent back, and an invented line already in the chat can be taken as
  true later. Small local models also invent small facts about their own day, and in Duo an earlier point in new words is caught by closeness in meaning, which misses some.

* **Model pickiness on tool call format.** Small models occasionally
  emit tool calls as prose, as bracketed pseudo-calls, or as malformed
  JSON. The prompter has a multi-format recovery chain (see
  [architecture.md](architecture.md)) but the recovery isn't perfect.
  When the model refuses to emit a properly formatted call, the turn
  ends with a prose response instead of a tool result.

* **VTS multi-item fabrications.** If a user asks Lumi to change several
  appearance items at once, she may claim to have done all of them after
  only calling one tool. Low priority.

## Avatar touch and speaking profile (v1.2)

* **The touch cooldown is per avatar.** Lumi and Lux each have one
  cooldown (`LUMI_TOUCH_COOLDOWN_S`, 20 s), shared by that sister's VTube
  Studio face and her web face. Tapping Lumi doesn't use up Lux's, so with
  both on screen you can get one reaction from each within the cooldown.
* **Touches while she talks are dropped, not queued.** A tap during any
  reply does nothing and doesn't start the cooldown; tap again after.
* **Touch comes only from the web face.** VTube Studio sends no click events
  to plugins, so a touch starts on the web Stage or the fallback panel; her
  running VTS model then plays the same reaction.

## v1.3: live browser card

* **Off by default.** Set `LUMI_LIVE_BROWSER=1`. Only model calls open a card; the Browser page works as before.
* **One browser, one view.** There is one tab. If you take over, Lumi's browser tools answer with an error until you hand it back.
* **Domain checks look at the page you are on.** A click or typing is judged by the open page's site; a click that
  leads somewhere else is only caught if the new site is on the deny list.
* **Submit detection is by the page's form.** A click or Enter that submits a form whose method isn't GET asks first;
  a button driven only by JavaScript is not seen as a submit.
* **Click and type tools stay harness-only.** Chat mode does not get them; `browse_url` and `web_search` do.
* **Closing the card ends the view, not the browser.** The next model browser call opens a new card.
* **A restart ends any open view.** The card shows "ended".
## v1.3: wake word

* False triggers and misses depend on `LUMI_WAKE_WORD_SENSITIVITY`, the mic and the room.
* The transcript engine arms only after you finish the sentence, and Whisper tiny can mishear
  the name; openWakeWord is faster but needs a model you train yourself.
* No voiceprint: anyone in earshot can wake her (`LUMI_WAKE_VOICEPRINT` is reserved).
* Tested with synthetic audio and fake transcripts. Real-mic behaviour (echo with speakers,
  a TV in the room) is a manual check on the PC.
* Not armed means no voice barge-in either: say the wake word, then "stop".

## v1.3: memory consolidation

* **Quality depends on the local model.** The diary and facts come from one short call on the Researcher-tier model. A small model can be bland or miss things. The filters drop bad facts, but they cannot add good ones.
* **Run a dry run first.** The first real run should be `!consolidate dry` (or `python -m modules.memory_consolidation --dry-run`). Read what it would keep and prune before letting the night job write.
* **Pruning is permanent.** Pruned short-term rows are deleted, not archived. Raise `LUMI_CONSOLIDATION_PRUNE_DAYS` or lower `LUMI_CONSOLIDATION_PRUNE_FLOOR` to keep more.
* **Lux's diary is read only on the Memory page.** Edit and Delete there work on Lumi's rows only.
* **Diary rows are not recalled in chat.** They are for you to read; only semantic facts come back as memories.
## v1.3: call mode

* **Telephony is out of scope.** No Twilio or SIP. `CallAdapter` is only an interface with a local stub.
* **The phone does not stream its mic.** The web app has no continuous phone audio, so on a phone the call is
  a remote control and captions for the PC's mic and speakers, plus push-to-talk clips from the phone's mic.
* **Audio on the PC is not tested here.** A real call on the desktop and on a phone over Tailscale (mic,
  echo with speakers, barge-in, her voice in the phone tab) has to be checked by hand on the Windows PC.
* **Starting a call from the phone opens the PC's mic.** Anyone signed in on the remote tier can do it. Use
  `LUMI_CALL_MODE=0` if you do not want that.
## v1.3: OBS overlays

* **Local only by default.** The overlays refuse the tunnel and the network. OBS on another PC
  can't use them; `LUMI_OVERLAY_TOKEN` doesn't change that.
* **Live2D only.** The avatar overlay shows the Live2D model (Cubism Core in `web\vendor`, as for
  the web Stage). A VRM-only setup shows a note instead of a face.
* **Needs socket.io from its CDN** (or `npm install` in `web\vendor`), like the web app.
* **Real OBS not tested here.** The screenshots come from headless Chromium; check the three
  sources once in OBS (see [obs-overlay.md](obs-overlay.md)).
## v1.10.7: YouTube and Twitch

* **Likes, comments, writing in Twitch chat and clips** each need one more permission, asked when you first press the button.
* **The dislike count is an estimate** by Return YouTube Dislike. YouTube shows the real number only to the video's owner.
* **Twitch doesn't let another page move a live stream.** Past broadcasts have Twitch's own bar.
* **YouTube makes clips only on its own page,** so the button opens the video there.

## v1.10.6: subtitles and Watch

* **Eight languages.** Any other language is named, not subtitled.
* **They mishear.** Names, slang, singing, shouting over game noise and very fast speech come out wrong most often. "(?)" marks a line
  the model wasn't sure of; a line without it can still be wrong. Game words can be translated too literally ("boss" as in work).
* **A long sentence is translated when it is over.** Until then you read the original as it grows.
* **No speaker names.** Telling speakers apart wasn't reliable enough to show.
* **Several short sentences in different languages, one after another,** can lose a phrase while Lumi finds out what is spoken.
* **Memory.** Speech and translation together use well over 500 MB while they run; most of it is the translator.
* **The sites' own full-screen button hides subtitles.** Use Lumi's Full screen. Quality is set in the site's own menu.
* **YouTube History and Watch Later are not available to other apps;** those tabs are Lumi's own lists.
* **In Watch together they hear, not see.** They follow the subtitles; without them they know only the title.
