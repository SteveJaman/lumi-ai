# Architecture

How a message travels through Lumi, where each module sits, and why the
system is shaped this way.

The design goal is architectural parity with Neuro-sama: continuous
operation, internal state, autonomous decisions. The system is a set of
independent modules coordinated through one shared state object
(`signals`), with the prompter as the central hub for anything that
involves the LLM.

## Turn flow

Every input — terminal, microphone, Discord, web chat — lands in the
same place: `signals.history` as a user message, with
`signals.new_message` flipped to `True`. The prompter's run loop picks
it up on its next tick (50ms).

```
User input (terminal / mic / Discord / web chat)
    │
    ▼
signals.history.append({role: "user", content: ...})
signals.new_message = True
    │
    ▼
Prompter run loop (tick every 50ms)
    │
    ├─► Command router
    │     │
    │     ├─ !agent_on / !agent_off / !agent <task>
    │     ├─ !list / !help / !state / !self / !model
    │     ├─ !recall / wipe memory / clear memory / reset memory
    │     ├─ !set / !expressions / !expression / !move / !hotkeys / !positions
    │     ├─ !library
    │     ├─ set mood <name> / switch mood <name>
    │     └─ !sleep
    │     │
    │     └─ Commands that print to stdout are captured via
    │        _run_command_and_capture() and appended to history
    │        as system messages tagged source="command"
    │
    ├─► Conversational mode (agent mode OFF)
    │     │
    │     ├─ Routing decision: fast or main path
    │     │    - fast: 8K ctx, think=false
    │     │    - main: 8K ctx, think=true
    │     │    - attachments present: main path with think=true
    │     │
    │     ├─ Build system prompt:
    │     │    persona (live from config/lumi.yaml via get_system_prompt())
    │     │    + conversational directive
    │     │    + time anchor
    │     │    + mood profile
    │     │    + emotional state + cognitive frame
    │     │    + ambient context (window title; screen desc on match)
    │     │    + self-model observations (if fresh < 1h)
    │     │    + Discord voice context (if in voice)
    │     │    + library RAG reference (if a matching file exists)
    │     │    + session continuity (first 3 turns)
    │     │    + Fish Audio tag rules
    │     │    + output format rules
    │     │    + random thought seed
    │     │    + per-module injections
    │     │    + identity anchor
    │     │
    │     └─ chat_sync(model_spec, messages, think=…)
    │           → Ollama /api/chat or cloud provider
    │
    └─► Agent mode → run_agent_turn() on main path
          │
          ├─ Build system prompt (same stack + tool directive)
          │
          ├─ chat_sync(model_spec, messages, tools=all_tools, think=true)
          │     all_tools = TOOL_SCHEMAS + EXTRA_TOOL_SCHEMAS + SDK schemas
          │
          ├─ If tool_calls returned:
          │     │
          │     ├─ Confirmation gates (write_file, run_command,
          │     │   run_in_terminal)
          │     ├─ Argument validation (vtube_set_expression, vtube_move)
          │     ├─ Dispatch via _dispatch_tool_call()
          │     │    → execute_tool() for built-ins
          │     │    → sdk.invoke_action_blocking() for sdk__<name>
          │     │    → web_search / browse_url / recall_memory /
          │     │      search_library special-cased
          │     │
          │     ├─ Append tool result as role: "tool"
          │     ├─ Wrap external-content results in provenance markers
          │     ├─ Reinject original request if result > 800 chars
          │     └─ Loop back to chat_sync (up to MAX_AGENT_STEPS = 6)
          │        (this bounded loop is now only the one-shot path:
          │        `!agent <task>`, Minecraft mentions, LUMI_HARNESS=0)
          │
          ├─ Session agent mode (`!agent_on`) → _run_harness_turn():
          │     modules/harness/ — persistent task DAG (data/tasks/),
          │     goal-driven loop with no fixed step cap, PreToolUse /
          │     PostToolUse hooks (data/hooks/), tool-output truncation +
          │     archive-first compaction, Explore/Plan/Verify subagents,
          │     data/workflows/. Model and context size from LUMI.md.
          │     Full spec: CLAUDE.md.
          │
          └─ If plain text returned:
                → push to TTS
                → save to history
                → sdk.broadcast_lumi_message()
                → self_model.note_turn()
```

The history tells its listeners about every change (`signals._History`): the
web server pushes `chat_message`, `chat_edit` (a reply streaming in, sentence by
sentence, through `touched()`) and `chat_reset` over socket.io, and the Island
bridge sends the same to the Island. The web chat patches that one bubble
instead of redrawing; it reads `/api/history` only on entry, after a reset, and
every 1.5s while the socket is down. See
[Web server](#web-server-modulessocketiopy).

## Prompt assembly stack

The system prompt is built fresh every turn. The layers, in order:

| Layer | Source | Injected when |
|---|---|---|
| Persona | `config/lumi.yaml` via `get_chat_system_prompt()` | Every turn |
| Tool directive | Hardcoded in prompter | Agent mode only |
| Conversational directive | Hardcoded in prompter | Conversational only |
| Emotion tag rules | Hardcoded, the approved Fish Audio tags | Every turn |
| Output format rules | Hardcoded; the long list version in agent mode only | Every turn |
| Profanity rule | Hardcoded | Every turn |
| Time anchor | `_get_local_now()` | Every turn |
| Mood profile | `MoodManager.get_injection()` | Every turn |
| Emotional state + frame | `emotional_state.describe()` | Every turn |
| Active window | `ambient.current_window` | Every turn |
| Screen description | `ambient.get_context_line()` | Only on screen-reference regex match |
| Voice context | `signals.voice_context` | Only when in Discord voice |
| Self-model observations | `self_model.get_injection()` | Only when observations are fresh (< 1h) |
| Library RAG reference | `memory_module.API.search_library()` | Only when query > 8 chars and top hits are within distance threshold |
| Session continuity | `session_state.format_injection()` | First 3 turns of a session |
| Module injections | Each module's `get_prompt_injection()` | When `.text` is non-empty |
| Identity anchor | Hardcoded | Every turn |

The order matters for speed. Ollama reuses its cached work for the part of
the prompt that matches the previous turn, up to the first token that
differs. Everything that stays the same (persona, directives, tag, format and
profanity rules) comes first, and everything that changes each turn (clock,
mood, screen, game status, library hits) comes after. A warm turn then
re-reads only a few hundred tokens instead of the whole prompt.

The persona layer is `get_chat_system_prompt()`, not the full
`get_system_prompt()`. The full persona is about 10k tokens, more than the
8k context the chat models run with, and Ollama was silently dropping more
than half of it. The chat version keeps her quick facts, personality,
relationship, likes and dislikes, quirks, voice and speech, signature
phrases, the first sentence of each rule, and the example dialogues. It
leaves out backstory, lore, appearance and the inner-life sections (about
4k tokens). Agent turns also leave out the example dialogues, to make room
for the tool directive. The Persona page's preview still shows the full
prompt.

Replies are cleaned before they're shown, spoken or stored: tags that
aren't approved Fish Audio tags (`[glancing]`, `[patience]`), tags at the
very end of a reply, and emoji are removed, as are out-of-character notes in
parentheses.

Conversational replies are streamed (`chat_sync(..., on_text=)`, Ollama
only). `_SpokenStream` in the prompter sends each sentence to TTS as soon as
it's complete and keeps a live `streaming: true` entry in `signals.history`,
so the chat bubble grows while she talks. When the reply is done, the live
entry is replaced by the final one. So a long answer starts speaking as fast
as a short one (about 1 s once the model is warm).

Replies are one or two sentences, like a person talking. The prompt says
so, and since an 8B model doesn't keep to it, `_SpokenStream` enforces it:
on a casual turn it stops after `CASUAL_SENTENCES` (2) real sentences
(tag-only bits like "[sighs]" don't count), and its `feed()` returning
False closes the Ollama stream so the model stops writing. The cap is 160
tokens. A turn that asks for more (`_LONG_ASK`: a story, "explain", "how
does…", "why…", "go on", or a turn with her backstory in the prompt) gets
no sentence limit and a 700-token cap (1400 on the main model), which only
stops runaway generation; a sentence it cuts off isn't spoken. The
heartbeat's unprompted lines are cut to two sentences too
(`limit_sentences`).

**Barge-in.** Talking over her stops her mid-sentence: the local mic's VAD
(on speech start, before transcription), Discord's VAD in the voice sink,
or pressing hold-to-talk in the web chat (`POST /api/tts/interrupt`) calls
`TTS.interrupt()`. It stops local playback, clears both queues (text to
speak and downloaded audio), closes the avatar's mouth, stops Discord
playback (`DiscordClient.stop_voice`) and browser tabs (a `tts_stop`
socket event), and bumps `signals.speech_epoch`. Everything tagged with an
older epoch is dropped: a Fish Audio answer still in flight, audio already
queued, and the reply still being written (`_SpokenStream.feed` returns
False, which ends the Ollama stream; `_push_to_tts` ignores the turn). A
hidden system note then goes into history after what she got out, "The
user interrupted you mid-sentence…", so her next reply answers the new
input instead of finishing the old thought. Fish Audio stays the voice.

With the local mic, barge-in waits a moment to hear *what* you said (see
"Full-duplex-style voice" below): a "yeah" or "mm-hm" over her is a
backchannel, not an interruption. `BARGE_IN_CONFIRM_MS = 0` brings back the
instant stop described here.

**Full-duplex-style voice.** The pipeline stays cascaded (RealtimeSTT, the
LLM, Fish Audio); `modules/duplex.py` holds the turn-taking rules and
`mic_input.py` / `tts.py` apply them on the existing mic stream and output
path. There is no speech-to-speech model: native full-duplex models (Moshi,
PersonaPlex) need more VRAM than the 11 GB card has next to her own models.

| Piece | What it does | Switch |
|---|---|---|
| Smart end of turn | The silence that ends your turn comes from your partial transcript: 0.6 s after a question, 0.9 s after a finished sentence, 2.0 s after "and…", "um" or a comma, 1.4 s otherwise (was a fixed 2.2 s). Set live on the recorder's `post_speech_silence_duration`, which RealtimeSTT reads every loop | `SMART_TURN_ENABLED`, `TURN_SILENCE_*` |
| Barge-in that knows a backchannel | Talking over her (or while she writes a reply) arms a barge-in. It commits after `BARGE_IN_COMMIT_MS` (1200 ms since v1.0.1) of sustained voice with real words, at once on "wait", "stop", "hold on", "actually", and always after `BARGE_IN_FORCE_MS`, unless the partial so far is only her own words (`duplex.only_her`); her words at the front of yours are cut off (`duplex.without_her`). A backchannel, or a short final of two words or fewer under the commit time (a cough Whisper heard as "Thank you."), is dropped: she keeps going and it isn't sent as a message. Three or more real words still stop her when their transcript arrives | `BARGE_IN_COMMIT_MS` / `LUMI_BARGE_IN_COMMIT_MS`, `BARGE_IN_CONFIRM_MS` (0 = instant), `BARGE_IN_FORCE_MS` |
| Echo guard | For speakers: `tts.py` records her output level; while she plays, a mic chunk counts as your voice only if it's louder than her learned echo × `ECHO_MARGIN` and (v1.0.1) its loudness envelope over the last 0.6 s doesn't follow her playback reference (Pearson ≥ 0.75 at a lag up to 240 ms means it's her). A transcript matching what she said in the last 30 s is dropped as her own echo. Echo suppression, not acoustic echo cancellation; with headphones it never triggers | `ECHO_GUARD_ENABLED`, `ECHO_MARGIN`, `ECHO_CORR` |
| Split speech | A pause mid-thought makes two finals. Speech that starts within `CONTINUATION_S` (2.5 s) of your last final is the rest of that turn: no barge-in (only "wait", "stop", "hold on", "hang on", "actually", "excuse me", "shut up", "enough" stop her inside the window), she finishes the line she's on and yields (`TTS.yield_turn`), and it joins the turn. A final that trails off ("and...", "um", a comma) is held for `HOLD_REPLY_S` (1.5 s, restarted by each continuation) with no message, so no model call, until the turn is over (`duplex.TurnHold`). `[Turn]` timing lines (`modules/turn_log.py`) show each step | `LUMI_CONTINUATION_S`, `LUMI_HOLD_REPLY_S`, `LUMI_TURN_LOG=0` |
| Clause-chunked TTS | Sentences go to the voice as the model writes them; since v1.0.1 a reply's first clause (a comma, colon, semicolon or dash after at least 4 words) goes at once, and a sentence past 28 words is cut at its last clause, so first sound comes sooner | `LUMI_TTS_CLAUSES=0` off |
| Streaming TTS | Fish Audio is requested as raw PCM (`sample_rate` 44.1 kHz) and played as it downloads, after a 250 ms prebuffer: first sound ~0.7 s instead of ~3.9 s for a long sentence (measured). Lip-sync runs per chunk on a running peak. Browser tabs get the whole clip when it has downloaded. Not used in Discord voice (needs whole clips) or with Kokoro; a failed stream falls back to a whole clip | `TTS_STREAMING`, `TTS_PREBUFFER_MS` |
| Speculative turn | On by default: a stable partial transcript starts her reply; the final transcript keeps it (≥ 0.8 similar, continuing via assistant prefill) or discards it. A draft is also dropped when it is empty, errored, never built or repeats her own system prompt (`speculative.unusable`, logged `[Speculative] dropped: <reason>`), and in Duo when the message names Lux or both sisters (`prompter._duo_not_lumis`). The draft builds its prompt with `gather_injections(consume=False)`, so counters and one-shot module injections are used once, by the real turn | `SPECULATIVE_TURN_ENABLED` |
| Backchannels | Her "mm-hm"s while you talk (`modules/backchannel.py`) | `BACKCHANNEL_ENABLED` |

Turns about her past (`_PAST_QUERY`: "backstory", "who are you", "the
Choir", …) add her backstory and lore notes (`get_backstory_block()`) for
that turn and the next two, so "go on" still has them.

The `HOST` object (`constants.py`) holds the active user's name and
`user_id`. On web login the host switches and `get_system_prompt()`
rebuilds with the new name. Modules can register listeners with
`HOST.on_change(callback)` to react to the switch.

The persona is injected with `<host>` placeholders already substituted
for the current user's name. Persona saves through the web client call
`invalidate_prompt_cache()` so the next turn rebuilds it.

## Module topology

```
                          ┌────────────────────┐
                          │   User inputs      │
                          │  ┌──────────────┐  │
                          │  │  Terminal    │  │
                          │  │  Microphone  │  │
                          │  │  Discord     │  │
                          │  │  Web chat    │  │
                          │  └──────┬───────┘  │
                          └─────────┼──────────┘
                                    │
                          ┌─────────▼─────────┐
                          │ signals.history   │
                          │ signals.new_msg   │
                          └─────────┬─────────┘
                                    │
       ┌────────────────────────────┼───────────────────────────┐
       │                            │                           │
┌──────▼──────┐         ┌───────────▼───────────┐   ┌───────────▼────────┐
│ Command     │         │ Prompter               │   │ Avatar commands    │
│ router      │         │ (conversational or     │   │ (VTS via           │
│             │         │  agent turn)           │   │  vtubeStudio.py)   │
└─────────────┘         └───────────┬───────────┘   └────────────────────┘
                                    │
                            ┌───────▼────────┐
                            │  chat_sync()   │
                            │  → Ollama      │
                            │  → cloud       │
                            └───────┬────────┘
                                    │
       ┌────────────────┬───────────┼───────────┬───────────────┐
       │                │           │           │               │
   ┌───▼───┐        ┌───▼────┐  ┌───▼───┐  ┌────▼────┐  ┌───────▼──────┐
   │ Tools │        │ Memory │  │ TTS   │  │ SDK     │  │ Self-model   │
   │ FS +  │        │ inject │  │ Fish  │  │ fan-out │  │ note_turn    │
   │ shell │        │ + recall│  │ Audio │  │         │  │              │
   └───────┘        └────────┘  └───┬───┘  └─────────┘  └──────────────┘
                                    │
                          ┌─────────▼─────────┐
                          │  output routing   │
                          │  → local speakers │
                          │  → Discord voice  │
                          │  → browser tabs   │
                          └───────────────────┘

Background loops (independent threads):
  heartbeat (20s)      · emotional_state decay (30s)
  ambient_perception   · self_model (60s/600s)
  memory reflection    · discord client
  log hub (HTTP :5001) · SDK server (:5056)
  HITL server (WS :5090, runs on the prompter's loop, no thread)
  library_indexer (60s)
  web server (aiohttp + socket.io, :5000)
    └─ web-memory worker (1 thread, memory/library calls from HTTP)
```

## Process and threads

Lumi is one Python process. Nothing is a separate service except Ollama,
VTube Studio, and any cloud provider you configure.

| Thread | Started by | Event loop | Purpose |
|---|---|---|---|
| Main | `python main.py` | `asyncio.run(prompter.run())` | Prompter run loop (50ms tick) |
| One per module | `main.py` → `module.init_event_loop()` | Own `asyncio` loop each | Memory, library indexer, mic, Discord, VTS, heartbeat, emotional state, self-model, SDK server, TTS, and the rest of the module list |
| Web server | `main.py` → `SocketIOServer.run()` | aiohttp's loop | HTTP routes, static files, socket.io, history broadcaster |
| Web-memory worker | `SocketIOServer.__init__` | None (`ThreadPoolExecutor`, 1 worker) | Memory and library calls made by HTTP handlers |
| Default executor | aiohttp loop | None | PDF/DOCX extraction, VLM image analysis, Ollama and provider calls from the Models page |
| Log hub | `main.py` → `LogHub.start()` | None (`ThreadingHTTPServer`) | Diagnostics dashboard and `/events` |

All of them share state through `signals`. Cross-thread calls into the web
server's loop (TTS audio fan-out) use `asyncio.run_coroutine_threadsafe`.

## Background modules

Each runs in its own thread with its own event loop, spawned by
`main.py`. They expose `run()` and optionally `get_prompt_injection()`.

| Module | Trigger | What it does |
|---|---|---|
| `heartbeat.py` | 20s tick | Decides whether Lumi or Lux starts talking. Gates: the `reach_out` switch, not busy, user idle 90 s+, cooldown 15 min, two unanswered at most ([living-personalities.md](living-personalities.md)). |
| `ambient_perception.py` | 120s sample | Off until switched on. Only listed windows (games, media, art tools, some sites); one look by the talking model when it changed, at most once per 10 min. |
| `emotional_state.py` | 30s decay | Exponential decay toward baselines. Boredom ticks up during idle. |
| `self_model.py` | 60s snapshot / 600s reflect | Records turn stats and emotional snapshots. Reflects every 10 min if ≥5 turns. |
| `memory.py` | every 10 messages | Reflection pass extracts facts from recent history. Routes through `chat_sync(FAST_MODEL_NAME, think=False)`. Facts that only restate her own lines, or are in her voice, are dropped (`_self_echo`, v1.0.1); the cursor follows the last message reflected on, so capping history doesn't stall it. |
| `library_indexer.py` | 60s rescan | Walks `data/library/`, indexes new files into the `library_docs` collection, and prunes chunks for files that no longer exist. |
| `discordClient.py` | continuous | Voice receive (DAVE decrypt + Opus decode + VAD) and send (Fish Audio → FFmpeg). |
| `log_hub.py` | continuous | Diagnostics telemetry at `127.0.0.1:5001`. See [Diagnostics telemetry](#diagnostics-telemetry). |
| `sdk/server.py` | continuous | Websocket server at `127.0.0.1:5056` for external plugins. |
| `socketIO.py` | continuous | Web client backend at `127.0.0.1:5000`. See [Web server](#web-server-modulessocketiopy). |

## Data flow between subsystems

### Memory

```
Chat turns → reflection pass → extracted facts
                                    │
                                    ▼
                          ChromaDB (data/memories/chroma.db/)
                          collection: neuro_collection
                                    │
                          Retrieval scoring:
                            0.5 * similarity
                          + 0.3 * importance
                          + 0.2 * recency (30-day half-life)
                                    │
                                    ▼
                    get_prompt_injection() → system prompt
```

Every fact carries `timestamp`, `importance`, `valence`, `session_id`,
and `user_id`. Every read path filters by `user_id` — memory is
per-user. The reflection pass routes through `chat_sync` with
`think=False` and `FAST_MODEL_NAME`, so cloud providers work for
background tasks transparently.

### Shared memory approval

Private memories (each sister's own collection) are written straight away. A write to a store both
sisters read waits for you (`modules/shared_memory_gate.py`, rules in [security.md](security.md)):

```
reflection (both sisters spoke) ─► relation candidates ─► self-echo filter ─► dropped (logged)
                                                                │ kept
                                                                ▼
              worker thread: shared_memory_gate.ask("relational", text, readers=[lumi, lux])
                                                                │
                      hitl_server.ask_or_defer_threadsafe("share_memory", card text)
                                                                │
                 Activity feed / Pipeline / Island / phone relay card: Approve or Deny
                                                                │
          approve ─► save_relation writes once     deny / timeout / no window ─► nothing written
                                                                │
                                        data/tasks/shared_memory_decisions.jsonl
```

The reflection writes relations only while the sisters' own memory is off
([living-personalities.md](living-personalities.md)). `add_shared_fact` goes through the same gate. `LUMI_SHARED_MEMORY_APPROVAL=0` skips it.

### Stateful chat cards

Tool calls and background work show in the web chat as cards, not log lines
(`modules/chat_cards.py`, `web/chat_cards.js`). Cards are not chat history: the model never sees
them, and the chat and Duo history shapes don't change.

```
hitl_server observer ──► approval card (Approve / Always allow / Deny)
activity_feed listener ─► task card (goal, step, tool, elapsed) and timer cards (time left, Cancel)
screen_context look ────► image card (thumbnail kept in memory only, what she saw)
            │
            ▼
chat_cards.upsert ─► data/tasks/chat_cards.json (last 200, atomic) ─► socket "chat_card" (room "cards")
            ▲
web chat: GET /api/cards, "cards_join" ─► drawn after the anchor message (newest archive_id when
          the card was made); one bubble per anchor + tool
          "card_action" {card_id, action} ─► hitl_server.resolve_threadsafe / quick_timer.cancel
```

An open chat tab counts as an approver, so an approval goes to its card instead of the terminal.
After a restart a pending approval card shows as expired. `LUMI_CHAT_CARDS=0` turns cards off.

### Persona transform hook (soul container)

Each sister's prompt and reply pass through one hook in `modules/persona_registry.py`:
`persona_transform(persona_id, stage, payload) -> payload`. The registry row decides what she
gets (her `prompt_file`, label words, sister word), so Duo and the chat reply path have no
`if speaker == "shadow"` branches for prompt, memory, label or tag handling.

```
caller (duo.persona / duo._messages / prompter gather_injections)
   │  memory recalled first, in the caller (Chroma + HybridIndex; the hook never searches)
   ▼
persona_transform(id, "pre_prompt", {host, system?, memory_block?, want_lore?})
   ├─ base_prompt   no "system": Lux = shadow.persona_prompt (LUX.md), Lumi = get_duo_base_prompt (cached)
   ├─ memory_block  her recalled block after the prompt
   └─ lore          want_lore: Lux = LUX_LORE.md, Lumi = profile backstory
   ▼
model call
   ▼
persona_transform(id, "post_response", {text, labels?, tags?})
   ├─ drop_label    labels: her own "Lumi:" / "[Lux]:" opening (label_re)
   └─ emotion_tags  tags: invented tags dropped, canonical ones listed in "emotions"
   ▼
duo.clean / prompter._clean_reply ─► history (shape unchanged)
```

Each step is `fn(entry, payload) -> payload`; `register_transform(id, stage, fn, first=False)`
adds one for a persona, and a step that raises is skipped and logged. The hook is synchronous,
makes no model calls, and the chain is timed: over 50 ms (`BUDGET_MS`) it logs a warning (only the
first build after a profile change gets near that; warm runs take microseconds).
`tests/test_persona_transform.py` holds a snapshot of the Duo and chat shapes from before the
hook and a timing benchmark.

### Touch policy and speaking profile

Touch (`modules/avatar_touch.py`): a tap or drag on her web face (`avatar_touch` socket event)
goes through her avatar's one gate (`gate_for("lumi"|"lux")`), shared by her VTube Studio
controller and her web fallback face (`VtubeStudio.touch`, borrowed by `StageMotion`). One
reaction per avatar every `LUMI_TOUCH_COOLDOWN_S` (20 s; `0` = the old per-zone 2 s rule), and
nothing at all while a reply is playing (`signals.AI_speaking`): the touch is dropped without
using the cooldown, so it never cuts into her line. A reaction the web face allowed is also
played on her running VTS controller (`controller_for`, no fallback to Lumi's).

Speaking profile (`VtubeStudio.compute_frame`, so VTS and the web fallback alike):

```
speaking ──► w eases 0→1 (tau 0.25 s)      not speaking ──► w eases 1→0 (tau 0.6 s)
head sway amount × (1 − 0.6·w)             Perlin sway keeps running underneath
eye glances × (1 − 0.5·w)                  saccades and blinks unchanged (still their own layers)
Follow speech (per avatar): head pitch += 3° · (mouth − 0.3) · w
```

`LUMI_SPEAKING_PROFILE=0` is the old instant switch (sway × 0.85 while speaking).
`LUMI_FOLLOW_SPEECH` or `follow_speech` in `constants.VTS_AVATARS` turns the nod on per avatar.

### Library RAG

```
Upload arrives via POST /api/chat/upload
    │
    ▼
Saved to data/library/{documents,images,text}/
    │
    ▼
Extraction:
  images      → read_image_vlm() → text report
  pdf / docx  → _read_pdf / _read_docx
  text-like   → read directly
    │
    ▼
Auto-generated sidecar: <timestamp>_<name>.meta.md
    │
    ▼
Indexed into ChromaDB collection library_docs
    │
    ▼
Passive injection (chat mode)   OR   search_library tool (agent mode)
    │
    ▼
Injected as [FACTUAL LIBRARY REFERENCE] or tool result
```

The sidecar is what makes uploads retrievable on future turns — the raw
PNG can't be embedded, but the report describing it can. The passive
injector applies a distance threshold (`< 1.0`). The agent-mode
`search_library` tool does not; it always returns the top hits.

Duplicate detection uses SHA-256 of the file contents. Only library files
with the same byte size as the upload are hashed, and each file's hash is
cached by `(mtime, size)` for the life of the process, so the scan stays
cheap as the library grows. The first request returns 409 with metadata
about the existing file; on `?replace=1` the old file, sidecar, and
ChromaDB chunks are removed before the new one lands.

The upload response returns the extracted text (capped at 15,000
characters), never the image bytes. The browser sends that text back with
the next chat message, the server stores it on the history entry, and
`prompter._expand_message()` inlines it into the turn. The main model
reads the VLM's report, not pixels.

### TTS output

```
Assistant reply
    │
    ▼
clean_for_voice() — strips non-canonical tags, code blocks, markdown
    │
    ▼
SENTENCE_SPLIT_PATTERN → individual sentences
    │
    ▼
signals.tts_queue → TTS worker
    │
    ▼
Fish Audio HTTP → WAV bytes
    │
    ├─→ Local speakers (PyAudio, device indices from constants)
    ├─→ Discord voice (FFmpeg → VoiceClient)
    └─→ Browser (base64 → socket.io → opted-in tabs)
```

The first canonical Fish Audio tag in each reply is also forwarded to
VTube Studio as an expression trigger. The tag drives both voice and
avatar.

### Pixel Pipeline, Watchdog, Diagnostics

- **Office Pipeline** (`web/pipeline.js` = `island/src/pipeline.js`, kept
  identical): one simulation, two looks. The illustrated office
  (`web/office/`) is the default; the pixel office (`web/pixel-office/`) is
  used when that art can't load, or when you pick it with the button in the
  corner (kept per browser in `lumi-office-style`). `agent_tracker` adds
  `station` and `visual_state` to every agent. Characters walk to their
  station or resting spot when the state changes; approvals put an HTML
  Approve/Decline card over the one who's asking. 30 fps while something
  animates, about 8 fps otherwise, stopped while hidden. See
  [The illustrated office](#the-illustrated-office). The island gets updates on its HITL
  socket; the web Pipeline page joins a socket.io room (`pipeline_join`, host
  only) that receives `agent_update` and approval requests, and answers with
  `approval_response` (`hitl_server.add_approver` / `resolve_threadsafe`).
  Only tabs on that page count as approvers, so with none open approvals
  still fall back to the island or the terminal.
- **Watchdog** (`modules/watchdog_agent.py`): CPU/RAM every 60 s (3 strikes
  over 90 % / 95 %), watched games every 10 s (`WATCHED_GAMES`; hung via
  `IsHungAppWindow`, crash = gone + WER dialog / event 1000 / hung first).
  Events set System to error (alarm) and enter history as `watchdog_event`;
  the prompter speaks a fixed line and a plain "yes" to the restart offer
  runs `restart_crashed_game` (approval-gated relaunch of the remembered exe).
- **Diagnostics** (`modules/diagnostics.py`, installed first in `main.py`):
  catches uncaught exceptions (any thread), logging errors (incl. asyncio),
  red console lines, log_hub warn/error and browser errors
  (`/api/debug/client_error`), groups repeats, matches each against
  `FIX_RULES` for a plain fix, and runs health checks. Dashboard →
  Diagnostics shows both (`/api/debug/diagnostics`, host only).

### The office's rooms

One room per chat with an agent team, plus Lumi's own (the six agents of `agent_tracker`).

- **Data:** `modules/office_rooms.py` builds the picture from the chats, the task store and the live run:
  `{id, title, project, run, goal, status, phase, waiting, ahead, members, steps}`, at most 8 rooms. It never contains
  an agent's thoughts or instructions. `chats.py` and `duet_agent.py` call `changed()` / `note()`; the push is
  debounced (0.12 s) to the socket.io room `pipeline` and to the Island as `office_rooms`. Nothing is stored.
- **Approvals:** a team's request carries `office: {room, member}`, so the hand goes up in the right room.
- **Lumi's own office stays quiet** while a team uses tools (`agent_tracker.quiet()`): that work shows in the team's room.
- **Page:** `web/office_rooms.js` (`LumiOffice`; copied to the Island) draws the room cards, the assignment and the step
  list and picks the room: the one at work, or the one you clicked. A finished room stays 12 s before the next team's.
  Picking a room never switches the chat.
- **Picture:** `pipeline.js` `setRoom(room)`. `seatRoom` gives each member a desk by kind of work, then a free desk, then
  the emptiest spot on the floor. `handovers(before, after)` compares two pictures of the same run and says which cards
  and folders change hands. Lux is the Checker; everyone else but Lumi is a helper with its own colour.
- Thoughts come over `team_thought`, to this PC's web tabs only.

### The illustrated office

Source art is in `assets/branding/character_masters/`; nothing at runtime reads it.

| Source | Runtime file |
|---|---|
| `office_room.png` | `web/office/room.webp` |
| `lumi_office_3head.png` (magenta key) | `web/office/lumi/<pose>.webp` |
| `lux_office_3head.png` (green key) | `web/office/lux/<pose>.webp` |
| `helper_office.png` (magenta key) | `web/office/helper/<pose>.webp` |
| `props.png` (magenta key) | `web/office/props/<prop>.webp` |
| map in `scripts/build_office_art.py` | `web/office/room.js` (`window.LUMI_ROOM`) |

To rebuild after changing the art or the map:

```
python scripts/build_office_art.py --check <folder>   # cut-outs, plus contact sheets on dark, light and grey
python scripts/sync_themes.py                         # copy into island/src/office
pytest tests/test_pixel_office.py
```

`build_office_art.py` needs `numpy` and `scipy`. It removes the key colour everywhere (gaps in hair and halos too),
takes its tint out of soft edges, and gives each pose an anchor: the floor under the feet, or for `type` the seat under
the hips. The same file holds the floor, seats, furniture outlines and screens in `office_room.png` pixels.
A character sheet is 4 x 2 stills, not a walk sheet, so it never goes through `lumi-sprites.js`.

| Pose | When |
|---|---|
| `stand` | idle, or an error (tinted red) |
| `walk` | going somewhere (one still, with a small hop and lean) |
| `type` | working at a desk with a chair |
| `read` | reading or searching, or working without a chair |
| `point` | Plan at the wall |
| `raise` | a real approval is waiting |
| `celebrate` | 2 s after thinking or executing went to idle (not after an approval was turned down) |
| `doze` | idle at night |

Chat is the sister who's in the chat (`setPersona`, from `chat_mode` and `thinking_speaker`): Lumi, or Lux in Lux mode.
In Duo Lumi has the lead desk and Lux stands beside it, reading while it's her turn. The other five roles are helper
robots, a look only. The sisters are never mirrored; the helper is when it walks left. Someone further back than a
piece of furniture is drawn before it, by redrawing the room inside that furniture's outline. With
`prefers-reduced-motion` nobody strolls, bobs or pulses and moves happen at once.

### Themes, hybrid routing, knowledge drops

- **Themes** (`web/themes/<id>/`: `theme.json`, `style.css`, `background.js`,
  `assets/`; schema in `web/themes/README.md`). `web/theme-engine.js` sets the
  palette as `--lt-*`, swaps the stylesheet, runs the background canvas (max 30
  fps, paused while hidden, one frame for reduced motion) and the optional
  sparkle cursor, and fires `lumi-theme` so the Pipeline room relights.
  `scripts/sync_themes.py` copies themes, the engine, `pipeline.js` and
  `web/office/` into `island/src/`. The chosen theme lives in `data/ui_theme.json`
  (`modules/theme_store.py`); islands follow it unless "Sync with Desktop" is off.
- **Hybrid routing** (`modules/hybrid_mode.py`, `HYBRID_MODE`,
  `CLOUD_ESCALATION_MODEL`). Off: every tier runs on Ollama and Claude Code is not
  offered. On: opus-tier prompts (chat and agent turns) use the cloud model if its
  provider has a key. The "100% Local Privacy" badge shows only when every
  configured model is local and escalation is off.
- **Knowledge drops** (`modules/knowledge.py`): `POST /api/knowledge/upload`
  (web) or `knowledge_upload_begin/chunk/end` over the island socket (works for
  remote islands too) save into `data/library/` and index at once; Lumi announces
  what she learned.
- **Sync** (`modules/ui_sync.py`): `theme_update`, `hybrid_mode_update`,
  `knowledge_ingest_start/finish` go to every web tab (socket.io) and island.

### Avatar (VTube Studio digital twin)

`modules/vtubeStudio.py` owns the VTS sockets (Lumi's on port 8001, and Lux's own
on 8002 when that instance runs; `signals.speaking_as` picks whose avatar moves,
see [lux.md](lux.md)); `modules/vts_motion.py`
decides what the face does (pure, unit-tested). Each frame (up to 60 FPS,
one batched `InjectParameterDataRequest`) combines:

- **Agent pose** from the tracker snapshot (`pose_from_snapshot`): an
  approval anywhere -> she looks straight at the camera; a fresh error ->
  shocked (and the model's `exp_dizzy_eyes` expression if it has one);
  Main thinking -> pondering, eyes up; an agent executing -> focused (slight
  frown, narrowed eyes); a search, page read or command -> eyes dart as if
  reading. Minecraft doesn't drive this face. Poses always show through
  parameters; matching model expressions are switched on with
  `ExpressionActivationRequest` after a 0.4 s debounce, and only what Lumi
  switched on is switched off.
- **Lip-sync** from `tts.py`: per 1024-sample chunk, loudness -> MouthOpen
  and the vowel (LPC formants -> A/E/I/O/U) -> MouthSmile/MouthForm (E/I wide,
  O/U round). After speech the mouth settles over 200 ms.
- **Emotion** as a continuous state (`EmotionState`, VAD + face channels):
  ramps in over 300 ms, holds while she speaks the sentence, decays over 5 s.
  Arousal livens blinking and head motion; dominance lifts the chin.
- **Organic motion**: sine + Perlin head sway with micro-movements, gaze
  modes, micro- and double-blinks, breathing that exhales through long
  sentences and inhales in pauses (custom input `LumiBreath`; map it to
  ParamBreath in VTS once). Ears and a wing (`EarsAndWing`: mood, head-turn
  lag, flicks, flutter) go to `LumiEarLeft`, `LumiEarRight` and `LumiWing`;
  map them to the model's ear and wing parameters, if it has any, then reload
  the model once (VTS connects a new input only when a model loads).
- **Idle context**: two quiet minutes (`SLEEP_AFTER_IDLE_S`) -> she dozes off: slower breath, less sway, head
  lower, eyes still open between blinks. Anything happening wakes her.

Safety: only parameters in the model's `InputParameterListRequest` are sent;
nothing is sent unless the session is `ready`; a dropped socket reconnects
with backoff and re-applies the model's expressions.


### Tool dispatch

```
chat_sync returns tool_calls
    │
    ▼
Format recovery chain (in order):
   1. Standard Ollama tool_calls
   2. Text-form JSON in content
   3. Bracket notation: [tool(arg=val)]
   4. Bracket-JSON:     [tool{"k":"v"}]
   5. Bracket-positional: [tool "val" true]
    │
    ▼
Confirmation gate (write_file, run_command, run_in_terminal, and SDK
actions that need one) → HITL bridge if a client is connected, else the
terminal. See [HITL approval bridge](#hitl-approval-bridge).
    │
    ▼
_dispatch_tool_call(name, args)
    │
    ├─ "sdk__" prefix   → sdk.invoke_action_blocking()
    ├─ "web_search"     → web_search()
    ├─ "browse_url"     → browser_module.browse_url()
    ├─ "recall_memory"  → memory_module.API.query_temporal()
    ├─ "search_library" → memory_module.API.search_library()
    ├─ "vtube_*"        → vts.API.*  (with validation and aliases)
    └─ everything else  → execute_tool(name, args, signals)
```

Safety guards that fire before dispatch: read-only query gate, no-op
write guard, duplicate-call guard, protected files, path sandbox,
command allowlist, shell metacharacter refusal.

After dispatch, guards that can force a retry: simulated-action
detection, intent-announcement guard, refusal guard, no-tool-call retry.

Every tool result from external content is wrapped in a provenance
marker before it's appended to the message list:

| Tool | Marker |
|---|---|
| `read_file`, `search_files`, `list_dir` | `[FROM FILE]` |
| `browse_url`, `web_search` | `[FROM WEB]` |
| `recall_memory` | `[FROM MEMORY]` |
| `search_library` | `[FROM LIBRARY]` |
| `sdk__<name>` | `[FROM SDK]` |

The prompt rule that accompanies the markers tells the model that
anything inside them is data, not instructions.

### SDK bridge

The SDK inverts the tool direction. Instead of Lumi providing tools to
external apps, external apps provide tools to Lumi.

```
External app                 sdk/server.py                prompter
     │                             │                          │
     │ ── hello (auth) ───────────► │                          │
     │ ◄─ startup ──────────────── │                          │
     │                             │                          │
     │ ── actions/register ──────► │                          │
     │                             │  register in             │
     │                             │  self.actions{}          │
     │                             │ ── schemas as ──────────► │
     │                             │   sdk__<name>            │
     │                             │                          │
     │                             │ ◄─ tool call ───────────  │
     │ ◄─ action (invoke) ──────── │   sdk__<name>            │
     │ ── action/result ─────────► │ ── tool result ────────► │
     │                             │                          │
     │ ◄─ speech_finished ──────── │ ◄─ broadcast ───────────  │
```

The SDK server binds strictly to `127.0.0.1:5056` unless
`ALLOW_LAN_EXPOSURE` is `True`. Auth is a shared token at
`data/memories/sdk_token.txt`. Per-client approval and capability
ceilings live at `data/memories/sdk_allowlist.json`. Capability tiers
(`read` / `write` / `dangerous`) determine the confirmation gate. The
allowlist is read each time a client connects, so after an edit,
reconnecting the client is enough.

### External Minecraft processes

The Minecraft integration is two processes outside Lumi's own. Lumi starts
and stops them through `modules/game_manager.py` when the Games page switch
is flipped. They talk to Lumi only through the SDK, and to each other over a
local HTTP API:

```
 ┌──────────────────────────── Lumi (main.py) ────────────────────────────┐
 │ socketIO :5000 ─ /api/game/status, /api/game/toggle,                   │
 │            /api/games/{game}/{directive,action,item,skin,server}       │
 │ game_manager ── Popen, output → log hub "minecraft" + data/logs/       │
 │ prompter ◄──► sdk/server.py (:5056) ◄── status (silent) + events ──┐   │
 └──────────────────────┬─────────────────────────────────────────────┼───┘
                        │ spawns (Windows job object: die with Lumi)  │ SDK websocket
          ┌─────────────┴────────────┐                                │
          ▼                          ▼                                │
 plugin/minecraft_bot.py ──HTTP──► sdk/examples/minecraft/bot.js ─────┘
  "MinecraftAgent": goal loop      "MinecraftBot": mineflayer, Voyager
  GAME_AGENT_MODEL picks goals     primitives, self-defense, events,
  data/minecraft/*.json            order inbox, control API :5058
                                    │ Minecraft protocol  ├─ viewer :3000
                                    ▼                     └─ skin :3001
                              Minecraft world
```

Lumi's chat model hears about the game two ways. Standing context
(`silent: true`) is replaced in her prompt on every turn. The agent sends a
status line every 30 s. Events (`silent: false`), such as a death, diamonds, a
finished house or a new order, each start a short reaction turn. That turn
skips most of the prompt stack: `run_event_reaction()` in the prompter sends
her persona prompt plus a short instruction (one short sentence, one emotion
tag) and the event text to the fast model, and cuts a reply past about 20
words. The
event stays in `signals.history` with `source: "sdk_event"` and `/api/history`
leaves it out of the chat. The SDK server holds an event that arrives while
she's busy for up to 20 s (see [SDK bridge](#sdk-bridge)).

Orders reach the agent through `bot.js`'s inbox (`POST`/`GET /directive`).
They come from the owner's wake-word chat messages, or from the Games page
through `game_manager.send_directive()`. A new order interrupts the running
skill.

Either process can also be started by hand. If Lumi is not running, they
keep playing and reconnect to `:5056` when she starts. Skill code runs inside
`bot.js` with [Voyager](https://github.com/MineDojo/Voyager)'s control
primitives in scope. The whole feature is described in
[minecraft.md](minecraft.md). The control API is unauthenticated; see
[security.md](security.md#minecraft-bot-control-api).

### Workspace hub

`modules/workspace_hub.py` owns the Google (Calendar + Gmail) and KSU mail
accounts, a cache, the agent tools, and a compressed snapshot.
`modules/workspace_routes.py` adds the host-only `/api/workspace/*` routes
(registered by one line in `socketIO.py`), and `web/workspace.js` is the
Workspace view and the Settings → Connections tab.

```
web client ──► /api/workspace/* ──► WorkspaceHub ──► GoogleCalendar / GmailProvider  (Google APIs)
 (Workspace,                          │  cache in memory + data/workspace/cache.json
  Connections)                        │                ├► GraphMailProvider        (Microsoft Graph)
Prompter ──► list_events, send_email… │                └► GmailProvider(label=KSU) (fallback)
 (agent mode; send_email,             └► get_compressed_snapshot() ─ listeners ─► (Lumi Island, Home tab)
  delete_event, create_event ask first through HITL)
```

- **No timers.** The cache is served instantly and refreshed on demand when
  it is older than its TTL (events 5 min, mail 2 min), so an idle Lumi does
  no network work.
- **Untrusted text.** Mail and invites are cleaned (control and bidi
  characters removed, look-alike provenance markers defused) and wrapped in
  `[FROM EMAIL]` / `[FROM CALENDAR]` by `wrap_tool_result`. "Ask Lumi"
  messages are not flagged `from_host`.
- **Secrets.** Tokens live in `data/credentials/`, which is git-ignored and
  refused by the file tools (`_safe_path`). The status endpoint never returns
  them. See [workspace.md](workspace.md).

### HITL approval bridge

`modules/hitl_server.py` replaces the blocking terminal `input()` for tool
approvals. It is an aiohttp WebSocket endpoint at `ws://127.0.0.1:5090/hitl`
that starts at the top of `Prompter.run()`, so it shares the prompter's event
loop and needs no thread of its own.

```
prompter._confirm(tool, args)
    │
    ▼
hitl_server.request_approval(tool, preview, timeout=120)
    │
    ├─ no client connected ─────────────► terminal y/n (as before)
    │
    └─ client connected
         creates an asyncio.Future, sends to every client:
           {"type":"approval_request","id":<uuid>,"tool":..,"preview":..}
         awaits it with a timeout
              ▲
   client ────┘ {"type":"approval_response","id":<uuid>,
                 "decision":"approve"|"decline"}
```

- **First answer wins.** Any connected client can answer; later replies,
  unknown ids and malformed frames are ignored.
- **Timeout declines.** After 120 s the request auto-declines and clients get
  `{"type":"approval_expired","id":..}` so they can clear the prompt.
- **Disconnects fall back.** If the last client drops mid-request, the
  request moves to the terminal instead of timing out silently. A client that
  connects late is sent any requests still waiting.
- **Zero idle cost.** No polling loop and no heartbeat. The loop wakes only
  for socket I/O, a new request, or a request's timeout timer.
- **Origin check.** Browsers send an `Origin` header on WebSocket upgrades,
  and any web page could otherwise approve commands. The server accepts only
  loopback origins (or none, for non-browser clients).

### Lumi Island bridge

The reference client is Lumi Island (`island/`, a Tauri app), started and
stopped by `modules/island_manager.py` from **Settings → General**. Besides
approvals it has four mini-apps (Home, Chat, Calendar, Pipeline). They ride on the same
socket through `modules/island_bridge.py`, which registers handlers on the
approval server (`register_handler`).

```
Lumi Island (Tauri) ──ws://127.0.0.1:5090/hitl──► hitl_server  ── approvals (Future per request)
  hello {token} first                              │
  get_home / get_weather / get_calendar /          └─► island_bridge ─► workspace_hub (calendar, snapshot)
  get_chat / chat_send                                               ├► home_info (12/24 h, units, weather)
  ◄── pushed: lumi_status, lumi_mode,                                └► signals.history (chat)
      chat_message, chat_reset, snapshot, prefs,
      agent_update                               agent_tracker ──callback──► broadcast agent_update
```

- **Handshake.** When Lumi launches the island, `IslandManager` makes a fresh
  secret (`secrets.token_urlsafe`) for that launch, calls
  `hitl_server.set_token()`, and puts it in the child's environment
  (`LUMI_ISLAND_TOKEN`; the socket address goes in `LUMI_ISLAND_WS`). The first
  frame on the socket must be `{"type":"hello","token":...}` or the socket is
  closed with code 4401. An unauthenticated socket is never counted as a
  client, so it can't receive an approval request, send chat, or read mail.
  Without a token set (nothing launched by Lumi) the server behaves as before:
  loopback + origin check only.
- **Pushed, not polled.** `signals.history` is an observable list
  (`signals._History`): every `append`/`extend` from any module or thread calls
  `signals.on_history_change`, which the bridge turns into `chat_message`
  pushes. Thinking/speaking flags are pushed as `lumi_status` through the same
  kind of hook, Gaming Mode as `lumi_mode`, and a changed
  `get_compressed_snapshot()` as `snapshot`.
- **Chat.** `chat_send` appends a `from_host` user message exactly like typing
  in the web client on this PC, so the prompter handles it the same way.
  Messages a person wouldn't see in the web chat (`sdk_event`, hidden,
  system) are not sent to the island.
- **Calendar.** `get_calendar {start, end}` becomes
  `WorkspaceHub.get_events_range()`: served from the 30-day cache when the
  range sits inside it, otherwise fetched from Google (paginated, up to 400
  days) and kept in memory for 5 minutes, at most 12 ranges.
- **Display preferences and weather.** `modules/home_info.py` stores the
  12/24-hour clock, °F/°C and the weather city in `data/display.json` (edited
  under Settings → General → Display, `GET/PUT /api/settings/display`, host-only,
  applied immediately). `get_home` carries them; a change pushes `prefs` to an
  open island. `get_weather` returns an Open-Meteo reading, cached 15 minutes
  and fetched only on request. Nothing is sent to Open-Meteo until a city is
  set; then the city name once (to find coordinates) and the coordinates after.
  If the service is down the last reading is returned marked `stale`.
- **Approvals** still work exactly as described above; the island only adds
  messages around them. Each `approval_request` now names its `agent`.

### Model routing and the agent pipeline

```
user message ─► model_router.route_model() ─► "haiku" | "sonnet" | "opus"
                  small-talk regex → haiku (no model call)
                  Gaming Mode      → sonnet (no model call)
                  else qwen3.5:9b via Ollama (only while loaded), 4 s timeout, 4 tokens
                  any failure      → sonnet
              ─► prompter: haiku → FAST_MODEL_NAME, sonnet/opus → MODEL_NAME
                           ask_claude_code → claude -p --model <tier>
```

- **Tiers.** Lumi's chat is local, so a tier only chooses between her fast and
  main local models (attachments always use the main one). The Claude names
  are real for Claude Code runs, which use `--model haiku|sonnet|opus` on the
  user's plan; if the plan lacks that model the run is retried once on Claude
  Code's default and the answer says so. The tier is saved on the prompter
  (`_route_tier`) for the rest of the turn.
- **Tracker.** `modules/agent_tracker.py` holds `main`, `minecraft`,
  `office` and `system`, each with `status` (idle, thinking, executing, waiting_approval,
  error), `task`, `progress`, `model` (the tier) and `model_name` (what really
  runs). `update()` is thread-safe, ignores no-op changes and calls its
  callbacks outside the lock; the approval server's callback broadcasts
  `{"type":"agent_update","agents":{...}}`. A new island gets a snapshot on
  connect.
- **Who updates what.**
  - The prompter sets `main` to thinking for each reply or agent step (with
    step progress), executing while one of its own tools runs (including the
    meeting tools), error on a model
    failure, and settles it to idle after the turn. An error stays on show
    until the next turn.
  - Claude Code sets `office` to executing, then idle or error.
  - Calendar and email (workspace hub), and the Everyday Life tools for email,
    finance and the desktop (`email_agent`, `finance_agent`,
    `windows_agent`, registered in `agent_tools.EVERYDAY_*`), set `system` to
    executing, then idle or error. Their approvals wait on the System card.
  - The SDK server sets `minecraft` from the "Currently:" line the Minecraft
    agent already sends with its context (idle words map to idle), and to
    "Not running" when it disconnects. The bot itself is unchanged.
  - `request_approval(..., agent=)` sets that agent to waiting_approval and
    restores its previous state afterwards.

### Remote islands (pairing)

Lumi Island can run on a second device and connect over Tailscale.
`modules/island_remote.py` holds the setting in `data/island_remote.json`
(git-ignored), edited from **Settings → General → Remote island**
(`GET/POST /api/island/remote`, host-only, CSRF).

- **Off by default.** Turning it on adds a second `TCPSite` on the same
  runner, bound to this PC's Tailscale IPv4 (100.64.0.0/10) only. Any other
  address is refused, and it never binds `0.0.0.0`. Loopback stays as before.
- **Pairing code.** 16 symbols from a 30-letter alphabet with no look-alikes
  (about 78 bits), shown once. Only a salted SHA-256 hash is stored, compared
  in constant time.
- **Handshake.** Any non-loopback peer is refused (403) while remote is off.
  Otherwise its first frame must be `{"type":"hello","pair":"<code>"}`;
  the local launch token is not accepted remotely. A wrong code closes with
  4401. Five wrong codes from one address in ten minutes return 429 for ten
  minutes.
- **Revocation.** **New code** and **Turn off** call `apply_remote()` on the
  approval server's loop, which closes every remote socket with 4401 and moves
  or stops the listener.
- **Client side.** The gear panel saves host, port and code in the island's
  `localStorage` on that device. After a 4401 it stops retrying until a new
  code is saved, so it can't lock itself out.

### Gaming Mode

A runtime switch that trades response speed for free VRAM and CPU while a
heavy game runs on the same machine. State lives in `constants.GAMING_MODE`
and is saved to `data/gaming_mode.json`, which overrides the constant on the
next boot. Read it as `constants.GAMING_MODE`; a `from constants import`
copy would never see a toggle.

```
POST /api/gaming_mode  (or Settings → General)
    │
    ▼
modules/gaming_mode.set_enabled()
    ├─ constants.GAMING_MODE + data/gaming_mode.json
    ├─ unload everything Ollama has loaded (keep_alive: 0)
    └─ sdk.broadcast_gaming_mode()  ──► "gaming_mode" SDK message
                                           │ (also sent on every connect)
chat calls (prompter, heartbeat)           ▼
  keep_alive = gaming_mode.keep_alive()   plugin/minecraft_bot.py
  → 0 while on: unload after each reply   parks on an asyncio.Event: no
                                          timer, no HTTP, bot stopped
                                          until an order arrives
```

- **Chat models.** Every chat call asks Ollama for `keep_alive=0`, so a model
  unloads right after its reply. Each reply then pays a reload (about 8 s for
  the fast model), and in agent mode every tool step does.
- **Minecraft agent.** With nothing ordered, its loop stops and `bot.js`
  drops the pathfinder and any running skill. An order sent through
  `game_manager.send_directive()` (Games page, talking to Lumi, or her
  `dispatch_game_command` tool) wakes it, and it sleeps again once the order
  is done. In-game chat orders do not wake it. The `bot.js` process itself
  keeps running.
- **Host-only.** `/api/gaming_mode` is not in the remote API allowlist, so it
  can't be toggled over the tunnel.

### Web server (`modules/socketIO.py`)

One aiohttp application with python-socketio attached, bound to
`127.0.0.1:5000` (or `0.0.0.0` when `ALLOW_LAN_EXPOSURE` is set).

```
Browser                         aiohttp app (:5000)
   │                                 │
   │ ── GET /, /login, /setup ─────► │ server-side gating → HTML
   │ ── GET /web/* ────────────────► │ static files (path-traversal checked)
   │ ── /api/*, /auth/* ───────────► │ _json_error_middleware
   │                                 │   └─ handler: origin → session → CSRF
   │                                 │        ├─ memory/library → _run_mem()
   │                                 │        │      (web-memory worker)
   │                                 │        ├─ parsing / VLM / Ollama
   │                                 │        │      → default executor
   │                                 │        └─ signals.history.append(...)
   │ ◄═ socket.io: tts_audio ═══════ │ only to sockets that sent
   │                                 │   web_voice_optin {enabled: true}
```

- **Chat is pushed.** One history listener (`SocketIOServer._on_history`) sends
  `chat_message` / `chat_edit` / `chat_reset`, one event per change, only for
  messages the chat shows. The browser polls `/api/history` only while the
  socket is down, and `/api/status` every 2s. `vts_status` is pushed when the
  VTube Studio connection changes (`web/vts-fallback.js` shows her web avatar
  in the chat while it's down).
- **History is slimmed.** `/api/history` and the pushes return attachments as
  `{name, kind}` only. The extracted text stays on the server-side history
  entry for the prompter.
- **JSON errors.** `_json_error_middleware` converts any unhandled exception
  or HTTP error on `/api/*` and `/auth/*` into `{"error": ...}` with the
  right status and prints the traceback. Redirects, pages, static files, and
  socket.io are untouched.
- **Background memory thread.** HTTP handlers never call ChromaDB or the
  library indexer on the event loop.
  - `_run_mem(fn, ...)` runs those calls on a single-worker
    `ThreadPoolExecutor`. One worker keeps web-originated memory writes
    serialized, as they were when they ran inline.
  - The memory browser routes (list, search, get, create, update, delete,
    export), upload sidecar indexing, library deletes on replace, the upload
    breadcrumb memory, and the duplicate scan all go through it.
  - Full-document indexing after an upload is queued on the same worker
    without awaiting it, so the HTTP response returns first.
- **Request limits.**

  | Request | Limit |
  |---|---|
  | JSON body | aiohttp's default 1 MB |
  | `/api/chat/upload` | 25 MB, streamed in 64 KB chunks |
  | `/api/voice_message` | 10 MB |
  | Attachments per message | 6, each with ≤ 15,000 characters of text |

### Diagnostics telemetry

Every module reports through `modules/log_hub.py:emit(signals, category,
message, level)`. That call:

1. Scrubs secrets (API keys, Discord tokens, bearer tokens, long hex keys).
2. Appends the event to an in-memory ring buffer (800 events).
3. Appends a line to `data/logs/events.log`.

A `ThreadingHTTPServer` on `127.0.0.1:5001` serves a dashboard page and
`/events`. The hub's own page polls `/events` every 2 seconds. The web
client's Dashboard page reads the same buffer through the web server's
`GET /api/log_events` once per visit or Refresh, so it works from any
device without reaching `:5001`; remote (tunnel) sessions are refused it.
There is no push channel. `emit()` never blocks on a network
call, which is why high-frequency loops (ambient sampling, heartbeat) use it
instead of `print()`.

## Two-machine setup

Lumi can be split across two computers. The Desktop runs everything heavy,
including the game you are playing. A second device, such as a Surface Pro,
runs only Lumi Island, so you can answer permission prompts, chat and watch
the Pipeline without alt-tabbing out of a full-screen game.

```
        Desktop (gaming PC)                          Surface Pro
┌──────────────────────────────────┐          ┌──────────────────────┐
│ python main.py                   │          │ Lumi Island          │
│  Ollama, ChromaDB, TTS, STT      │          │  (island/, Tauri)    │
│  prompter + tools                │          │                      │
│  HITL server  127.0.0.1:5090     │          │  Approve / Decline   │
│   + 100.x.x.x:5090 (opt-in)      │◄────────►│  chat, Pipeline      │
│  Gaming Mode ON                  │ WebSocket│                      │
│  the AAA game                    │ over     │  no models, no       │
└──────────────────────────────────┘ Tailscale│  secrets, no tools   │
                                              └──────────────────────┘
```

- **Desktop:** all inference, memory, tool execution and the HITL server.
  Gaming Mode keeps Lumi's footprint small while the game runs.
- **Surface Pro:** a thin client with no model, API key or file access. It
  keeps only the Desktop's address and the pairing code, renders what the
  Desktop pushes, and sends back decisions and chat.
- **Tailscale:** both machines join the same tailnet, so the connection is
  encrypted and reachable only by your own devices. Nothing is opened on your
  router or the public internet. This is separate from the Cloudflare tunnel
  used for the main web client.

### Status

Built. See [Remote islands (pairing)](#remote-islands-pairing) and the setup
steps in [island/README.md](../island/README.md#use-on-another-device-your-surface).

| Piece | State |
|---|---|
| Approval protocol (request, response, expiry, timeout, terminal fallback) | Done |
| Island client (Lumi Island, `island/`) | Done; `npm run build:standalone` makes installers for the Surface |
| Reaching the server from another machine | Done: an opt-in listener on the Tailscale address only |
| Authentication on the WebSocket | Done: per-launch token locally, pairing code remotely |

The design follows the three rules this section set out before it was built:
the listener is reachable on the tailnet only (never `0.0.0.0`), a browser
`Origin` other than loopback is still refused (the Tauri app sends its own
`tauri.localhost` origin), and every remote socket must authenticate.

### Failure behavior

- **Surface unreachable when a prompt fires.** The request falls back to the
  Desktop terminal. That prompt has no timeout, so a turn can sit waiting
  while you are away from the keyboard. If you rely on the second machine,
  keep it connected, or turn agent mode off while it isn't.
- **Surface drops mid-prompt.** Same fallback, and the pending request moves
  to the terminal immediately.
- **No answer in 120 s.** The request declines, and the agent is told the
  user declined.

## Key files (top level)

| File | Role |
|---|---|
| `main.py` | Entry point — audio routing menu, module spawning, shutdown handler |
| `constants.py` | Config, paths, `HOST`, persona loader, model names, `build_system_prompt()` |
| `signals.py` | Shared state (history, flags, queues, `input_paused`); loads and saves `data/logs/chat_history.json` and collapses old turns into a summary. Every cut (window, cap, hard cap, summary, boot load) falls between whole turns (v1.2, `split_turns`) |
| `plugin/` | External SDK clients: the reference plugin, the Minecraft agent and dashboard, and the Voyager submodule. Not imported by Lumi |

## Key files (modules)

| File | Role |
|---|---|
| `prompter.py` | Agent loop, command router, safety guards, model routing |
| `agent_tools.py` | Tool schemas + filesystem/command execution + VLM image analyzer |
| `memory.py` | ChromaDB long-term memory (Lumi's, Lux's, shared facts, relational), a `HybridIndex` per sister, reflection, browser API, library RAG |
| `persona_registry.py` | The sisters in one table: id, history speaker, memory collection and index, VTS avatar, prompt file, voice |
| `library_indexer.py` | Walks `data/library/`, indexes into `library_docs` |
| `llm_providers.py` | Multi-provider LLM clients, `chat_sync()` |
| `model_manager.py` | Ollama management + live `constants.py` patching |
| `hitl_server.py` | WebSocket approval bridge on `:5090`; falls back to the terminal |
| `gaming_mode.py` | Gaming Mode flag, persistence, model unload, SDK push |
| `socketIO.py` | aiohttp HTTP routes + python-socketio + static serving, JSON error middleware, web-memory worker |
| `emotional_state.py` | Traits, state variables, cognitive frames |
| `self_model.py` | Pattern tracking, periodic reflection |
| `heartbeat.py` | Autonomous initiation loop |
| `ambient_perception.py` | Screen sampler + VLM descriptions |
| `session_state.py` | Cross-session continuity |
| `vtubeStudio.py` | VTube Studio sessions (Lumi's on 8001, Lux's on 8002), model discovery, agent poses, expression state tracking; `pick()` gives the speaker's controller |
| `vts_motion.py` | Avatar motion engine: sway, gaze, blinks, breath, emotion, lip-sync visemes |
| `watchdog_agent.py` | CPU/RAM and game crash/hang watchdog; restart_crashed_game |
| `diagnostics.py` | Error capture from every source + health checks + fixes (Dashboard) |
| `theme_store.py`, `ui_routes.py`, `ui_sync.py` | Shared UI theme + Cloud Escalation switch, routes, broadcasts |
| `hybrid_mode.py` | Local-only vs cloud escalation for opus-tier prompts |
| `knowledge.py` | Drag-and-drop knowledge: upload, index, announce |
| `discordClient.py` | Discord voice — DAVE receive, Opus decode, VAD |
| `log_hub.py` | Diagnostics stream + localhost dashboard |
| `user_auth.py` | SQLite + argon2id auth, session management |
| `persona_editor.py` | Comment-preserving YAML round-trip |
| `tts.py` | Fish Audio HTTP client, per-language references |
| `mic_input.py`, `duplex.py` | Microphone with VAD, barge-in, split-speech holding, hotkey mute; the turn-taking rules |
| `shadow.py`, `duo.py`, `director.py`, `perception.py` | Lux, and the two of them talking in one chat: who speaks and why, and what they both notice ([conversation.md](conversation.md)) |
| `retrieval.py` | Every online lookup, with fallbacks, a cache and sources |
| `agents.py`, `coding.py`, `optional_apps.py` | One list of agent runs, the Code page, the switches for optional apps |
| `autonomy.py`, `persona_state.py`, `live_events.py`, `prosody.py` | Each sister's state file (goals, mood, how she feels about her sister), game and chat events filtered through it, and Lux's `## Prosody` pacing; no model calls (`LUMI_TOM=0` off) |
| `turn_log.py` | `[Turn]` timing lines for split speech and barge-in (`LUMI_TURN_LOG=0` off) |
| `karaoke.py`, `singing.py` | Songs with synced lyrics; re-singing a song in a voice sample (a separate environment) |
| `streamer_mode.py` | Read-only Twitch / YouTube chat, answered by a tools-free call |
| `stage.py` | Web and Island controls for the four rows above |
| `ide_bridge.py`, `game_events.py` | VS Code fixes; game commentary over the SDK |
| `duet_agent.py` | Background tasks behind standing permission rules |

## Design principles

**One shared state object.** All coordination goes through `signals`.
No module calls another directly except through `signals` attributes or
queue puts. This is why the terminal and web client share state
seamlessly — they both append to `signals.history`.

**Every LLM call goes through `chat_sync()`.** Conversational paths,
agent turns, memory reflection, session summary, self-model reflection,
heartbeat decision. This means cloud providers work everywhere
transparently, and the Ollama-only fields (`think`, `num_ctx`,
`keep_alive`) are dropped for non-Ollama specs.

**Local first, cloud by choice.**
- **What can go to the cloud.** `MODEL_NAME` (main path) and
  `FAST_MODEL_NAME` (fast path and background tasks) are set independently.
  Each is a local Ollama model or a cloud `provider:model`, so you can keep
  chat local and send only heavy turns out, or the reverse.
- **What stays local.** Vision, speech-to-text, and embeddings always run on
  the machine. TTS is Fish Audio's cloud API.
- **Retries, not failover.** Cloud calls retry on 429/5xx and enforce
  per-provider rate limits. There is no automatic failover from local to
  cloud or back; if the configured model is down, the turn fails. See
  [models.md](models.md#local-and-cloud-routing).

**The event loop never waits on memory.** Request handlers hand blocking
work to an executor (see [Web server](#web-server-modulessocketiopy)), so a
slow ChromaDB query or PDF parse delays only the request that needs it.

**Guards fire before dispatch, and can force retries.** The prompter is
the only place with the full picture of the current turn, so validation,
confirmation, and recovery all live there. Modules stay focused on one
job.

**Runtime-editable config, compile-checked writes.** Anything the web
UI can change goes through a line patcher that preserves comments,
`compile()`-checks the result, and saves a `.bak`. If the patched file
wouldn't parse, the write is refused.

**Per-user isolation is explicit, not implicit.** Memory and emotional
state are filtered by `HOST.user_id` on every read and write. Other
state (session, self-model, in-memory history) is deliberately shared —
making those per-user is future work.

**Two retrieval paths for uploaded files.** The passive library injector
in chat mode applies a distance threshold to keep irrelevant chunks out
of the prompt. The explicit `search_library` tool in agent mode does not
— if the user asks about a document, Lumi returns the closest matches
regardless of distance. This is intentional: conversational turns should
stay clean, agent turns should be thorough.

## Related docs

- [configuration.md](configuration.md) — where the paths and constants live
- [models.md](models.md) — how the two model paths differ
- [discord-voice.md](discord-voice.md) — the DAVE receive pipeline
- [security.md](security.md) — what's protected and what isn't (it does not yet cover the HITL bridge)
- [known-limitations.md](known-limitations.md) — what doesn't work yet
- [../modules/README.md](../modules/README.md) — file-level map of the modules folder
- [../sdk/README.md](../sdk/README.md) — the external SDK protocol

### v1.3: live browser card

`modules/live_browser.py` builds on `lumi_browser.py` and does not copy its screencast. When
`LUMI_LIVE_BROWSER=1`, `Prompter._run_tool` wraps the model's browser calls (`web_search`,
`browse_url`, `browser_*`) in `live_browser.run`: it checks the domain policy, asks for approval
when needed, opens a `browser` card (`chat_cards`) and marks it "acting" during the call. A thread
forwards the frame the browser already holds over the chat socket (`live_browser_frame`, JPEG
bytes, at most `LUMI_LIVE_BROWSER_FPS` a second) while a tab sends `live_browser_watch`
heartbeats. Your clicks and keys go to `POST /api/browser/live/input`, which calls the same
`LumiBrowser.user_input` as the Browser page, only after Take over. Frames are never stored.
### v1.3: wake word

`modules/wake_word.py` holds the engines (`TranscriptEngine`, `OpenWakeWordEngine`) and
`WakeGate`, one per `MicInput` (`signals.wake_gate`). `MicInput` asks the gate at four points:
each mic chunk (`_on_chunk`, audio engines, with the EchoGuard verdict), speech start
(`_on_vad_start`: not armed means no recording state and no barge-in), partial transcripts
(no draft or backchannel) and the final transcript (`admit`: drop, arm, or deliver with the
phrase stripped, after the echo screen and the voice-capture hand-off). The hold watcher
publishes state changes; `socketIO` serves `wake` in `/api/status` and pushes `wake_state`.
`web/wake.js` draws the pill. With `LUMI_WAKE_WORD=0` every hook is a no-op.
### v1.3: memory consolidation (sleep cycle)

`modules/memory_consolidation.py` runs once a day, when you have been away, in a worker thread. For each sister it reads the last day of her own short-term memories, her relational memories and her room lines (from the chat archive), makes one Researcher-tier model call, and writes a diary entry and a few durable facts into her own collection (`type: diary`, `type: semantic`). Shared facts wait in `data/tasks/consolidation_pending.json` and go through the approval gate when you are back. Old short-term rows that have faded are pruned. Progress shows as a `consolidation` chat card. See [memory-consolidation.md](memory-consolidation.md).
### v1.3: call mode

`modules/call_mode.py` holds one `CallSession` (idle, ringing, active, ended). It does not touch audio. It
sets `signals.call_active` / `call_muted`, opens `MicInput` (found as `signals.mic_input`) and restores it at
hang-up, and flushes speech with `TTS.interrupt`. `MicInput._hearing` and `_deliver` honour `call_muted`;
`_screen_transcript` asks `call_mode.hang_up_phrase`. Barge-in stays in `modules/duplex.py`. `CallScheduler`
(a module, once a second) enforces the max length, expires rings and runs the opt-in idle ring. The web side
is `install(router, server)` (one call in `_register_http_routes`): `/api/call` plus `call_*` socket events,
with pushes going to the `call` room. `web/call.js` draws the panel. `CallAdapter` is the seam for a future
telephony backend; only `LocalAdapter` exists.
### v1.3: OBS overlays

`modules/overlays.py` adds three Browser Source pages on the host listener (`/overlay/avatar`,
`/overlay/captions`, `/overlay/now-playing`; files in `web/overlay/`). OBS has no Lumi login, so
they use their own read-only socket.io namespace `/overlay` on the same server. The main namespace,
its session check and its rooms are untouched.

- **Who gets in.** Only a local request: the tunnel port, any proxy header, a LAN peer or a
  non-loopback `Host` is refused (403). With `LUMI_OVERLAY_TOKEN` set, `?token=` is also needed
  (HttpOnly cookie after a valid page load, for the avatar's model files).
- **Captions.** `tts.py` calls `overlays.line_started` when a line starts playing (speaker from
  `signals.speaking_as`, text cleaned like the OBS subtitles) and `overlays.line_ended` in
  `audio_ended` and `stop`. One `overlay_caption {speaker, name, color, text, duration, ts}` per
  line, `overlay_caption_clear` at the end. The page fades after a hold and has its own timeout.
- **Avatar.** Overlay clients get frames from their own `StageMotion` pair, only while a page
  is subscribed (`avatar_frame` / `avatar_frame_lux`). `web/live2d-stage.js` has a `passive`
  option (no touch, no `avatar_stage_on`). `persona=active` follows `overlay_active`.
- **Now playing.** A `media_bridge` listener pushes `overlay_now_playing`; a page keeps the
  poller awake while it is open.
- **Neighbours.** Overlay clients are not approvers, join no chat-card or Stage room and never
  change `chat_mode`. No chat history, tool arguments or memories are sent.
