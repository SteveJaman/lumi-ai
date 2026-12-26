# Configuration

Three files control Lumi's behavior. Everything else is code.

| File | Purpose | Tracked in git? | Edited via |
|---|---|---|---|
| `.env` | Secrets and provider keys | No | Integrations page, Models → Providers, or by hand |
| `config/lumi.yaml` | Persona, traits, rules, dialogue | No (ship `.example`) | Persona page |
| `constants.py` | Paths, model names, runtime constants | Yes | Settings page, Models → Routing, or by hand |

`constants.py` also holds `DATA_ROOT`, `CONFIG_ROOT`, and `YAML_PATH`,
so every path in the codebase resolves through it. If a path ever looks
wrong, that's the first file to check.

## `.env`

Lives at the workspace root. Copy `.env.example` to start:

```powershell
Copy-Item .env.example .env
```

### Keys

```
# --- Text to speech (Fish Audio) ---
FISH_API_KEY=your_fish_audio_key
FISH_REFERENCE_ID=your_voice_reference_id

# --- Discord (optional) ---
DISCORD_BOT_TOKEN=your_bot_token
DISCORD_VOICE_CHANNEL_ID=000000000000000000
DISCORD_CHANNEL_ID=000000000000000000

# --- Cloud LLM providers (all optional) ---
# OPENAI_API_KEY=
# ANTHROPIC_API_KEY=
# GEMINI_API_KEY=
# GROQ_API_KEY=
# OPENROUTER_API_KEY=

# --- Base-URL overrides for self-hosted or proxy endpoints ---
# OPENAI_BASE_URL=
# ANTHROPIC_BASE_URL=
# GEMINI_BASE_URL=
# GROQ_BASE_URL=
# OPENROUTER_BASE_URL=

# --- Cloud throttling overrides (optional, per provider) ---
# GEMINI_RPM=5            requests per minute
# GEMINI_TPM=200000       tokens per minute
# GEMINI_RPD=100          requests per day (or "unlimited")
# GEMINI_RATE_LIMIT=off   disable throttling for this provider
# LLM_MAX_TOOL_CHARS=6000 cap on each tool result sent to a throttled
#                         OpenAI-compatible provider

# --- Remote access (see remote-access.md) ---
# LUMI_PUBLIC_ORIGINS=https://lumi.example.com   written by setup_tunnel.py
# CF_ACCESS_TEAM_DOMAIN=yourteam.cloudflareaccess.com
# CF_ACCESS_AUD=          Access application audience tag
#                         (both only read with TRUST_CLOUDFLARE_ACCESS)
```

`FISH_API_KEY` and `FISH_REFERENCE_ID` are required for voice output.
Everything else is optional. The remote-access keys, and the
`TUNNEL_PORT`, `REMOTE_ALLOW_REGISTRATION`, and `TRUST_CLOUDFLARE_ACCESS`
constants, are covered in [remote-access.md](remote-access.md).

The throttling keys work for any provider prefix (`OPENAI_`, `GROQ_`, …).
Only Gemini has built-in defaults; other providers are unthrottled unless
you set a value. Daily usage is tracked in `.rate_usage.json` next to
`.env`. See [models.md](models.md#local-and-cloud-routing).

### Feature keys

All optional. `0` turns a feature off.

| Key | What it does |
|---|---|
| `YOUTUBE_API_KEY` | Lets Streamer Mode read YouTube live chat |
| `LUMI_STREAMER` | Streamer Mode |
| `LUMI_SHADOW` / `LUMI_SHADOW_INTERJECT` | Lux (and Duo) / her random one-liners |
| `LUMI_TEMPORAL` | The recent-rhythm line in the chat prompt |
| `LUMI_VTS_LUX` | Lux's own VTube Studio avatar on port 8002 (see [lux.md](lux.md)) |
| `LUMI_CHAT_CARDS` | Approval, agent-task, timer and screen-look cards in the web chat (default on) |
| `LUMI_SHARED_MEMORY_APPROVAL` | Approval card before a memory both sisters read is saved (default on; `0` saves without asking, see [security.md](security.md#shared-memory-approval)) |
| `LUMI_SHARED_MEMORY_APPROVAL_TIMEOUT_S` | Seconds a shared-memory card waits before it counts as no (default 300). Not an on/off key |
| `LUMI_COOP` | Co-op Minecraft: Lumi's own goal in your world (`!coop on`; default off until you turn it on, `0` keeps it off whatever was saved; see [minecraft.md](minecraft.md#co-op-mode-v12)) |
| `LUMI_TOUCH_COOLDOWN_S` | Seconds between touch reactions on one avatar (default 20; each avatar has its own, shared by her VTS and web faces). `0` goes back to the old one-reaction-per-zone-every-2-s rule. Touches during a reply are always ignored |
| `LUMI_SPEAKING_PROFILE` | Speaking profile: sway eases out and eye contact eases in while she talks, and back after (default on; `0` is the old instant switch) |
| `LUMI_FOLLOW_SPEECH` | Avatars whose head nods with their own words: `lumi`, `lux`, `lumi,lux` or `all` (default none; `0` none, over `follow_speech` in `VTS_AVATARS`) |
| `LUMI_TOM` | Each sister's state file, feelings about her sister and game events (off in tests) |
| `LUMI_CONTINUATION_S` / `LUMI_HOLD_REPLY_S` | Split speech: seconds (default 2.5 / 1.5) in which more speech continues your turn / a trailing-off final holds her reply. Not an on/off key |
| `LUMI_BARGE_IN_COMMIT_MS` | Milliseconds of voiced words before barge-in stops her (default 1200) |
| `LUMI_TURN_LOG` | `[Turn]` timing log lines for voice turns (`0` off) |
| `LUMI_SONGS_DIR` | Karaoke song folder (default `Documents\Lumi Songs`) |
| `LUMI_SINGING_DIR` | Singing tools (default `~/lumi-singing`, see [karaoke.md](karaoke.md)) |

### Writing rules

`.env` is written by an atomic, comment-preserving editor:

- Existing comments and key order survive every write
- On POSIX, the file is chmod'd to `0600` after every save
- Keys are masked (`mask_key()`) before ever reaching a UI response
- An empty string removes the key

The writer lives in `modules/llm_providers.py:write_env_var()`. Both
`integrations.py` and `llm_providers.py` use it.

### Rotating a key

1. Generate a new key at the provider's dashboard
2. Open the web client → Integrations (or Models → Providers)
3. Paste the new key, save, click **Test**
4. Delete the old key at the provider

If a key was ever committed to git, assume it's compromised even after
rotation. Purge history with `git filter-repo` before force-pushing.

## `config/lumi.yaml`

The persona file. Loaded by `constants.py:load_profile()` at import,
with `<host>` substituted for the current user's name at load time.

### Structure

| Section | What it controls |
|---|---|
| `name` | Character name |
| `greeting` | Fallback greeting |
| `personality` | Long-form personality description, values list |
| `traits` | Eight numeric traits, 0 to 1 — playfulness, intelligence, chaos, empathy, sarcasm, warmth, curiosity, patience |
| `frames` | Cognitive frame descriptions — play, strategy, chaos, social, learning, threat |
| `identity` | Birthday, presented age, species, pronouns, self-description |
| `personality_modes` | Named modes (troll, unhinged, superiority, …) with descriptions and sample lines |
| `backstory` | Long-form narrative |
| `lore_notes` | List of concept/detail pairs |
| `appearance` | Visual description |
| `appearance_details` | Height, signature item, tells |
| `voice_and_speech` | Cadence, vocabulary, praise/affection style, Fish Audio tag rules |
| `relationship_to_<host>` | Relationship to the current user |
| `duo_dynamic` | "The Dev Dynamic" — how Lumi and the user work together |
| `love_language` | Primary love language and how it manifests |
| `favorites` | Music, food, drink, game, show, season, time of day, color, smell |
| `likes`, `dislikes` | String lists |
| `quirks`, `habits` | String lists |
| `daily_rhythm` | Morning, afternoon, evening, late night |
| `fears`, `insecurities` | String lists |
| `private_wishes`, `private_pride` | String lists |
| `things_she_is_bad_at` | String list |
| `signature_phrases` | Named catchphrases — vocabulary, not scripts |
| `recurring_bits` | Running jokes and habits |
| `example_dialogue` | Style reference — room-mate / tsundere |
| `example_dialogue_extra` | Vulnerability & continuity |
| `example_dialogue_duo` | Duo / partner-in-crime |
| `rules` | Behavioral rules injected as a numbered list |

### Editing

The web client's **Persona** page edits every section with form fields
plus a Raw YAML tab. Save / Revert / Reload buttons. **Preview Prompt**
renders the full system prompt from your draft without saving. Chat and
agent turns send a shorter version of it, so it fits the model's context;
see [architecture.md](architecture.md#prompt-assembly-stack).

Saves are live. The cached system prompt (`_PROMPT_CACHE` in
`constants.py`) is invalidated and rebuilt on the next turn. No restart
needed.

### Comment preservation

Uses `ruamel.yaml` for round-trip. Install it:

```bash
pip install ruamel.yaml
```

Without it, the editor falls back to PyYAML and drops comments on save.
A yellow banner appears in the Persona page when this is the case.

### `<host>` substitution

The persona file uses `<host>` as a placeholder. At load time,
`load_profile(host_name)` reads the file, replaces every occurrence of
`<host>` with the actual name, and parses the result. This keeps the
persona per-user-agnostic — the same file serves any logged-in user.

If you edit the YAML directly, keep the `<host>` placeholders. Removing
them means switching users won't update the persona.

## `constants.py`

Values that never change at runtime are hardcoded. Values the user can
edit through the UI are patched in-place by `settings_manager` and
`model_manager`, both of which use a line-level regex patcher.

### Anchors

```python
WORKSPACE_ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_ROOT      = os.path.join(WORKSPACE_ROOT, "data")
CONFIG_ROOT    = os.path.join(WORKSPACE_ROOT, "config")
DOCS_ROOT      = os.path.join(WORKSPACE_ROOT, "docs")
YAML_PATH      = os.path.join(CONFIG_ROOT, "lumi.yaml")
```

`WORKSPACE_ROOT` self-locates from the file's own path, so the repo
runs from any clone location without editing.

### Model configuration

```python
MODEL_NAME        = "qwen3:8b"   # main path — think=true
FAST_MODEL_NAME   = "qwen3:8b"   # fast path — same weights, think=false
VISION_MODEL_NAME = "qwen2.5vl:latest"
GAME_AGENT_MODEL  = "qwen3.5:9b" # background game agents (Minecraft goal picking)

FAST_MODEL_ENABLED    = True
FAST_MODEL_NUM_CTX    = 8192
MAIN_NUM_CTX          = 8192
FAST_MODEL_KEEP_ALIVE = "30m"
```

Every call to a model has to use the same `num_ctx` as the last one, or
Ollama reloads it (about 8 s for an 8B model). The fast-model calls (chat,
game-event reactions, the heartbeat, memory and session summaries) all use
`FAST_MODEL_NUM_CTX`.

Both paths point at the same weights, so Ollama keeps one copy in VRAM.
The fast path is differentiated by the `think` flag, not by the context
window. `GAME_AGENT_MODEL` is kept small on purpose: it must fit in VRAM
next to `MODEL_NAME`, or every goal pick would evict the chat model and slow
Lumi's replies. Pull it with `ollama pull qwen3.5:9b`; without it the game
agent picks goals at random. Changing `FAST_MODEL_NAME` to a cloud spec (e.g.
`groq:llama-3.3-70b-versatile`) moves all background work off-machine.

See [models.md](models.md) for the full routing story.

### LLM endpoint

```python
LLM_ENDPOINT = "http://127.0.0.1:11434"
```

Use `127.0.0.1`, not `localhost`. On Windows, `localhost` tries IPv6 first
and falls back to IPv4 after about 2 seconds, on every request.

Applies to every Ollama-routed call. Written by the Settings page.

### Timezone

```python
TIMEZONE = "America/New_York"
```

Used by the prompter's time anchor, the heartbeat's late-night gating,
and memory timestamps. Validated with `zoneinfo` before saving.

### Audio routing

```python
AUDIO_OUTPUT_MODE   = "both"        # "local" | "discord" | "both"
OUTPUT_DEVICE_INDEX = [24, 20]      # single int or list
```

Find device indices with:

```powershell
python scripts\check_outputs.py
```

The script prints every PyAudio output device with its index. Copy the
indices you want into `constants.py`.

For a single device:

```python
OUTPUT_DEVICE_INDEX = 24
```

For multiple (e.g. VB-Cable for VTube Studio + headset for your ears):

```python
OUTPUT_DEVICE_INDEX = [24, 20]
```

`scripts/check_mics.py` does the same for input devices.

### Voice engine

```python
VOICE_ENGINE = "fish"        # "fish" | "local_fast"
LOCAL_VOICE  = "af_heart"    # Kokoro voice for local_fast
```

`fish` is Fish Audio. `local_fast` uses Kokoro, a local TTS model, on the GPU
for lower latency, if you have the VRAM. Kokoro isn't installed by default:
`pip install kokoro soundfile` (its model, about 330 MB, downloads on first
use). Until it's installed, `local_fast` says so once and uses Fish Audio.
Either way each sentence is sent as soon as the model has written it.

Whatever engine speaks, slurs are removed from what she says and shows
(`modules/speech_filter.py`), silently: no "[filtered]", nothing she talks
about. Ordinary swearing stays.

### Development games

`LUMI_DEV_GAMES=mock` (environment) adds a game agent that plays nothing to
the Games page, to check the multi-game setup. See
[plugin/README.md](../plugin/README.md#other-games).

### Network binding

```python
ALLOW_LAN_EXPOSURE = False
```

One gate for all three local services: the log hub (`:5001`), the web
client (`:5000`), and the SDK server (`:5056`). When `False`, each binds
strictly to `127.0.0.1`. When `True`, each binds to `0.0.0.0`.

Changing this value has no effect on already-running services. Restart
after toggling. Nothing warns you if you flip it — the exposure is
intentional and silent on the assumption that you meant it.

The Minecraft tools are separate processes that do not read this flag.
`plugin/mc_dashboard.py` (`:5002`), the `bot.js` control API (`:5058`, token in `MC_API_TOKEN`) and
its skin server (`:3001`) always bind to `127.0.0.1`. The live viewer
(`:3000`, prismarine-viewer) binds to all interfaces and can't be configured
otherwise. Set `VIEWER_PORT=0` to turn it off.

### SDK server

```python
SDK_HOST    = "127.0.0.1"
SDK_PORT    = 5056
SDK_VERSION = "0.10.14"
```

The server binds strictly to `127.0.0.1` unless `ALLOW_LAN_EXPOSURE` is
`True`. Token lives at `data/memories/sdk_token.txt`, generated on first
boot. Per-client approval and capability ceilings live at
`data/memories/sdk_allowlist.json`. The allowlist is read each time a
client connects, so after editing it, restart the client. Lumi doesn't
need a restart.

How long Lumi waits for an action's result (v1.0.1, 1 to 300 s, read at
each call): the action's own `timeout_s` if it registered one, else
`LUMI_SDK_INVOKE_TIMEOUT_S` (environment or `.env`), else
`invoke_timeout_s` under a `## SDK` heading in `LUMI.md`, else 30.

### Minecraft tools

The Minecraft bot, agent and dashboard don't use `constants.py`. They are
configured with environment variables:

| Process | Where to set | Variables |
|---|---|---|
| `sdk/examples/minecraft/bot.js` | `sdk/examples/minecraft/.env` | Connection: `MC_HOST`, `MC_PORT`, `MC_USERNAME`, `MC_AUTH`, `MC_VERSION`, `LUMI_HOST`, `LUMI_PORT`, `LUMI_TOKEN_PATH`. Behavior: `MC_OWNER`, `EVENT_REACTIONS`, `AUTO_DEFEND`, `SKILL_TIMEOUT_MS`, `PATH_THINK_MS`, `LAN_DISCOVERY`. Ports and paths: `BOT_CONTROL_PORT`, `VIEWER_PORT`, `VIEWER_DISTANCE`, `VIEWER_HEAP_LIMIT_MB`, `SKIN_PORT`, `SKIN_PATH`, `HOUSE_PATH`, `VOYAGER_DIR` |
| `plugin/minecraft_bot.py` | Shell environment (Lumi passes its own when it starts the agent) | `BOT_API`, `MC_LOOP_INTERVAL`, `MC_ACTION_TIMEOUT`, `MC_GOAL_PICKER`, `MC_GOAL_MODEL`, `MC_GOAL_KEEP_ALIVE`, `MC_STATUS_INTERVAL`, `MC_NARRATE`, `MC_NARRATE_COOLDOWN`, `MC_DEFAULT_MODE`, `MC_VISION_MODEL`, `MC_VISION_EVERY` |
| `plugin/mc_dashboard.py` | Shell environment | `MC_DASH_PORT` |

The game agent's model is `GAME_AGENT_MODEL` in `constants.py` (see
[Model configuration](#model-configuration)); `MC_GOAL_MODEL` overrides it.
The Games page switch is stored in `data/minecraft/autoplay.json`, and the
world picked under **Server connection** in `data/minecraft/server.json`,
which overrides `MC_HOST` and `MC_PORT` at the next start.

Defaults and meanings are in [the Minecraft README](../sdk/examples/minecraft/README.md#configuration-env)
and [plugin/README.md](../plugin/README.md#configuration).

### Version

```python
LUMI_VERSION = "0.10.14"
```

Displayed in the web client's About tab.

### Host object

```python
HOST = _HostState()   # mutable, per-session
```

`HOST.name` and `HOST.user_id` update on web login. Modules register
listeners with `HOST.on_change(callback)` to react to user switches.
`HOST_NAME` remains as a backwards-compat proxy for any module still
reading it directly.

### Persona helpers

`build_system_prompt(host_name=None, profile_dict=None)` assembles the
full system prompt. Passing a `profile_dict` (from the persona editor's
live preview) uses that instead of reading from disk.

`get_system_prompt(host_name=None)` returns a cached prompt per host.
`build_chat_system_prompt()` and `get_chat_system_prompt(agent=False)` are
the shorter version chat and agent turns send.
`invalidate_prompt_cache()` clears all of them after a persona save.

`save_persona_parsed(parsed_data)` and `save_persona_raw(raw_text)`
write through `modules.persona_editor`, then call `reload_profile()`.

### Constants file patching

Both `settings_manager.py` and `model_manager.py` patch top-level
assignments in `constants.py`:

- Only matches lines like `^NAME = ...` at column zero
- Preserves surrounding comments
- `compile()`-checks the patched file before writing
- Saves `constants.py.bak` on every write
- Rebinds live consumers so changes apply without restart

The patcher refuses to write if the result won't parse, or if the target
`NAME = ...` line isn't found.

## Reset procedures

### Full reset — nuke all runtime state

```powershell
# Stop Lumi first
Remove-Item data\* -Recurse -Force -Exclude README.md
```

Next boot recreates the folders it needs, generates a fresh SDK token,
and prompts VTS to re-authorize.

### Targeted resets

The web client's **Settings → Advanced** page has buttons for:

- Chat history (`data/logs/chat_history.json`)
- Session state (`data/memories/session_state.json`)
- Self-model (`data/memories/self_model.json`)
- Events log (`data/logs/events.log`)
- Long-term memory (current user's facts in `data/memories/chroma.db/`)

Each is confined to a server-side allowlist. The client cannot request
an arbitrary path. The memory reset wipes only the currently-logged-in
user's facts; a cross-user wipe needs the full reset above.

### Manual resets

| Goal | Command |
|---|---|
| Force VTS re-auth | `Remove-Item data\vtubeStudio_token.txt` |
| Reset Playwright state | `Remove-Item data\browser_profile -Recurse` |
| Rotate SDK token | `Remove-Item data\memories\sdk_token.txt` |
| Reset SDK approvals | `Remove-Item data\memories\sdk_allowlist.json` |
| Clear the uploaded library | `Remove-Item data\library -Recurse` |
| Force memory re-import from seed | Delete `data\memories\chroma.db\`, place `memoryinit.json` at `data\memories\memoryinit.json`, restart |
| Wipe user accounts | `Remove-Item data\memories\users.db` |
| Start a new Minecraft house | `Remove-Item data\minecraft\house.json` (turn Minecraft AI off first) |
| Stop Minecraft AI starting at boot | Turn it off on the Games page, or set `"minecraft": false` in `data\minecraft\autoplay.json` |

After any of those, restart Lumi — the affected module regenerates its
state on next boot.

## Where each config is read

| Config | Read by |
|---|---|
| `.env` | `integrations.py`, `llm_providers.py`, `tts.py`, `discordClient.py` |
| `config/lumi.yaml` | `constants.py:load_profile()` → prompt assembly |
| `constants.py` | Every module, transitively |
| `HOST` | Prompt assembly, memory filtering, emotional state per-user |

## Related docs

- [models.md](models.md) — model routing and cloud providers
- [architecture.md](architecture.md) — where each config value is used
- [data/README.md](../data/README.md) — what lives under `data/`
- [`config/lumi.yaml`](#configlumiyaml) — the persona file, documented above

## v1.3: live browser view

Lumi's browser can show up as a card in the chat while she drives it. It is off by default.

| Key | Default | What it does |
|---|---|---|
| `LUMI_LIVE_BROWSER` | `0` | `1` opens a `browser` chat card when the model uses `web_search`, `browse_url` or a `browser_*` tool, streams the page into it, and turns on the domain policy. `0`: nothing changes, no card, no frames. |
| `LUMI_LIVE_BROWSER_FPS` | `3` | Most frames a second sent to the card (clamped 1 to 5). Frames go out only while a chat tab shows the card. |
| `LUMI_LIVE_BROWSER_MAX_SESSION_MIN` | `15` | The live view closes this many minutes after it opened. The browser keeps its own 15 minute idle close. |

`data/tasks/browser_domains.json` (made by you, optional): `{"allow": ["example.com"], "deny": ["bad.example"]}`.
A name covers its subdomains. Deny always wins, also for redirects. A site on neither list asks first
(an approval card, no "always allow"). Without the file, only `bing.com` and `wikipedia.org` are allowed.
Local and private addresses stay refused whatever the lists say. See [duet.md](duet.md#live-browser-card).
## v1.3: wake word

Set in the environment or `.env`; read at call time. See [voice.md](voice.md#wake-word).

| Key | Default | What it does |
|---|---|---|
| `LUMI_WAKE_WORD` | `0` | 1 turns the wake word gate on. Off: the mic behaves exactly as before. |
| `LUMI_WAKE_WORD_PHRASE` | `hey lumi,hey lux` | Comma list of phrases. A name with "lux" arms Lux, the rest arm Lumi. |
| `LUMI_WAKE_WORD_SENSITIVITY` | `0.5` | 0 to 1. Maps to the openWakeWord threshold and the transcript match strictness. |
| `LUMI_WAKE_WORD_ENGINE` | `auto` | auto, openwakeword or transcript. |
| `LUMI_WAKE_ARM_S` | `8` | Seconds she stays armed after the wake word (moves out while you talk or she answers). |
| `LUMI_WAKE_WORD_MODEL` | `` | Path to a custom openWakeWord .onnx or .tflite model. |
| `LUMI_WAKE_VOICEPRINT` | `` | Reserved. Not implemented in 1.3. |
## v1.3: memory consolidation

The nightly sleep cycle ([memory-consolidation.md](memory-consolidation.md)). All keys are read at call time.

| Key | Default | What it does |
|---|---|---|
| `LUMI_MEMORY_CONSOLIDATION` | `1` | `0` turns the whole feature off (job, `!consolidate`, command line). |
| `LUMI_CONSOLIDATION_HOUR` | `3` | Earliest hour (0-23) the nightly run starts. A missed hour is made up later the same day. |
| `LUMI_CONSOLIDATION_IDLE_MIN` | `30` | Minutes without keyboard or mouse input before the run may start. |
| `LUMI_CONSOLIDATION_WINDOW_H` | `24` | How many hours back each run reads. |
| `LUMI_CONSOLIDATION_MAX_FACTS` | `5` | At most this many facts kept per sister per run. |
| `LUMI_CONSOLIDATION_PRUNE_DAYS` | `30` | Short-term rows older than this may be pruned if they have faded. |
| `LUMI_CONSOLIDATION_PRUNE_FLOOR` | `0.1` | Faded means importance x recency is below this. |
| `LUMI_CONSOLIDATION_EPISODIC_CAP` | `2000` | Most short-term rows each sister keeps; the weakest go first. |
## v1.3: call mode

Set in the environment or `.env`. Read at call time. See [voice.md](voice.md#call-mode).

| Key | Default | What it does |
|---|---|---|
| `LUMI_CALL_MODE` | `1` | `0` turns call mode off: `/api/call` answers 404, the Call button is hidden, `!call` says it is off. |
| `LUMI_CALL_MAX_MINUTES` | `60` | A call hangs up by itself after this many minutes and posts a notice in the chat. |
| `LUMI_CALL_IDLE_TRIGGER` | `0` | `1` lets her ring you after you have been idle. You must answer; the mic never opens by itself. |
| `LUMI_CALL_IDLE_MIN` | `30` | Idle minutes (no keyboard or mouse) before she rings. |
| `LUMI_CALL_RING_S` | `30` | Seconds an incoming call rings before it counts as missed. |
## v1.3: OBS overlays

| Key | Default | What it does |
|---|---|---|
| `LUMI_OVERLAYS` | `1` | `0` turns the OBS overlays off: `/overlay/*` answers 404 and nothing is emitted. |
| `LUMI_OVERLAY_TOKEN` | empty | When set, every overlay page, model file and socket needs `?token=<value>`. Empty means no token (the overlays are still local only). |
| `LUMI_OVERLAY_THOUGHTS` | `0` | `1` lets the captions overlay show her inner-thought bubble. Off by default: thoughts are never spoken. |

Setup steps are in [obs-overlay.md](obs-overlay.md).

## Useful chat commands

| Command | Effect |
|---|---|
| `!agent_on` / `!agent_off` | Advanced: keep the agent loop on for every message (normally she decides per request) |
| `!agent <task>` | One agent turn, then back to chat |
| `!recall <query>` | Search her long-term memory |
| `!state` | Her mood, traits and current frame |
| `!voice [name]` | Switch her voice |
| `!lux_on` / `!lux_off` | Swap to Lux and back |
| `!duo <topic>` / `!duo 30m <topic>` / `!duo stop` | Lumi and Lux talk between themselves; join in any time |
| `!karaoke [song]` / `!karaoke stop` | List songs, sing one, stop |
| `!karaoke voice <file>` / `!karaoke add <file>` | Give a voice sample, then a song to re-sing in it |
| `!stream_on twitch:<channel>` / `!stream_off` | Streamer Mode |
| `!list` | Every command |
