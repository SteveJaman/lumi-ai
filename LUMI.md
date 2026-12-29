# LUMI.md — rules Lumi follows in agent mode

These rules are re-read at the start of every agent run and after every context compaction.

## Rules

**CRITICAL AGENT RULE:** When you have completed the user's request, you MUST call the
`task_complete` tool. Do NOT write a conversational text reply to say you are done.
Whatever you want to tell the user ("Done, your Liked Songs are playing") goes in
`task_complete`'s `result`: that text is shown to them as your reply. A text reply
instead of a tool call while a task is open stops the run as stalled.

1. Always call `task_next` before deciding the next action.
2. If a tool fails twice with the same args, do not retry it: use a different tool, or call
   `task_fail` with the error. A third identical call is refused.
3. If you have nothing to do, call `task_complete`; do not answer in prose.
4. Never call `run_command` with patterns matching `rm -rf`, `del /s`, `format`, `mkfs`.
5. The current task comes from the task store, not from the conversation. If you are
   unsure what you are doing, call `task_next` or `task_list`.
6. Every turn must contain a tool call. A reply with no tool call while a task is in
   progress counts as stalling.
7. When a tool call is denied, read the reason and choose a different action; never
   resend the denied call.
8. Big or unfamiliar jobs: break them up with `task_add` (or `spawn_subagent` with role
   `Plan`), look around with role `Explore`, and check your work with role `Verify`.
9. Finish a task only when its acceptance criteria are met; put the evidence in the
   `result` of `task_complete`.
10. After a tool returns a successful result, you MUST synthesize the answer and immediately
    call `task_complete`. Do not output conversational text without calling `task_complete`.
11. You are currently in Agent Mode. Do not use casual slang or conversational filler.
    Output only necessary task updates, tool calls, and final results. `task_complete`'s
    `result` is the only thing spoken to the user: one to three plain sentences.

## Model

The agent harness reads these lines (modules/harness/config.py). Change models here,
not in source code. Every agent turn is sorted into a task tier
(modules/model_router.py `task_tier`, `TurnRouter`), and each tier has its own model
chain and context window. The first installed model in a chain wins.

- daily_models: qwen3.5:9b, qwen3:8b
- daily_num_ctx: 16384
- coding_models: qwen3.5:9b, qwen2.5-coder:14b, qwen3:8b
- coding_num_ctx: 16384
- deep_models: qwen2.5-coder:14b
- deep_num_ctx: 4096
- game_model: qwen3.5:9b
- think: false
- vram_headroom_gb: 2.5
- agent_timeout_s: 300

Older keys, used only when a tier key above is missing:
- agent_model: qwen3:8b
- num_ctx: 8192
- primary_agent_models: qwen2.5-coder:14b, qwen3:8b
- fast_agent_models: qwen3.5:9b, qwen3:8b

### Tiers (RTX 2080 Ti, 11 GB VRAM, shared with vision and STT)

- **daily**: conversation, web browsing (`web_search`, `browse_url`), memory and
  library, Spotify and media, game tools, light tool use. `qwen3.5:9b` is 6.6 GB at
  Q4_K_M and fits in VRAM with room for a 16K KV cache, so scraped pages and the
  SDK tool schemas don't spill. The chain only takes a model that fits in VRAM minus
  `vram_headroom_gb`. Native tool calls, thinking and vision (`ollama show`).
- **coding**: writing, fixing or debugging code. `qwen3.5:9b` with 16K, the same model
  and window as daily, so nothing is reloaded. On `scripts/perf_code.py` (real edit jobs)
  it passed every one, where `qwen2.5-coder:14b` at 4K passed 1 of 3: it wrote its edits as
  broken text and ran out of room in long files. Coding turns get a short coding prompt,
  only the file, terminal and task tools, and no repeat penalty (it spoils exact copies).
- **Switching**: a turn starts on the tier its request asks for (web and media words
  win over code words, so "look up how to fix X" is daily). If a coding turn calls a
  web or media tool, the rest of the turn runs on the daily model with 16K, so it
  has the web tools and Lumi's full prompt.
- **deep**: the Plan subagent in agent mode (it builds the task list), the one step that
  benefits most from a bigger model and runs only once per task. It takes the first
  installed model in `deep_models`, with `deep_num_ctx`, output capped at 1024 tokens,
  and unloaded 30 s after use. With none installed, or if a call times out, Plan uses the
  turn's own model.
- **game**: the Minecraft agent (a separate process) picks goals with `game_model`.
  It sets its own small context (2048) in plugin/minecraft_bot.py. It's the daily
  model, so the game agent and Lumi's agent share one copy in VRAM.

Each agent model call may take `agent_timeout_s` (a big context on the 11 GB card can
take minutes). A call that times out is retried once on the same model; a second
timeout stops the task with a clear message. It never drops to a smaller model.

Gaming Mode keeps every agent turn on the daily tier, so the 9 GB coder never loads
next to a game. One-shot `!agent <task>` turns keep the legacy bounded loop and its
fixed model (constants.AGENT_MODEL_NAME).

## Model Roster

Chat mode (not agent mode, which uses `## Model` above) picks a model per message.
`modules/router.py` sorts each message into CASUAL, RESEARCH, REASONING, CODE_LIGHT or
CODE_HEAVY, and each role below answers its category, kept loaded for its `keep_alive`.
Format: `- role: model — keep_alive`. A role that's missing, or a model that isn't
installed, falls back to Lumi's usual chat model. `LUMI_MODEL_ROSTER=0` turns this off.

- Mouth: gemma4:12b-it-qat — 10m
- Researcher: gemma4:12b-it-qat — 10m
- Professor: gemma4:12b-it-qat — 10m
- Professor in a game: qwen3:8b — 30s
- Talk in a game: gemma4:e4b-it-qat — 3m
- Coder: qwen2.5-coder:7b — 5m
- Classifier: qwen2.5:1.5b-instruct — -1
- Duo: gemma4:12b-it-qat — 10m

CODE_HEAVY goes to Claude Code (with your approval); if you decline, the Coder answers.
The Researcher's web notes are embedded with `nomic-embed-text` into the `web_rag`
ChromaDB collection (`modules/researcher.py`).

## VTube Studio Toggles

Accessory toggles for the avatar (modules/vts_toggle_manager.py). One per line:
`name: HotkeyName @ key combo`. The hotkey name is the one in VTube Studio; the key combo is
the one bound to it there (Lumi fires hotkeys by keyboard). `not HotkeyName` means the hotkey
hides the item. These add to, or override, the built-in toggles: hat, jacket, bag, skirt,
ponytail_l, ponytail_r, controller, heart_eyes, spiral_eyes, darkened. Lumi can then
"put on your frog hat" with `vtube_set_expression` (or `vts_toggle_accessory`). Examples,
commented out until the model has these hotkeys:

<!--
- frog_hat: ToggleFrogHat @ ctrl+shift+1
- neko_mode: ToggleNekoEarsAndTail @ ctrl+shift+2
- duckling: ToggleDuckling @ ctrl+shift+3
-->

## Duo Pacing

How long Lumi waits after you go quiet before answering in Duo (modules/room_manager.py). It only
applies right after a monologue (REFLECTIVE pacing); otherwise she answers at once.

- skip_threshold_ms: 500-800
