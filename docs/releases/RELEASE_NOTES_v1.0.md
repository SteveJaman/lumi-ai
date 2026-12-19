# Lumi 1.0

Lumi is an AI companion that lives on your PC: she talks with you out loud, moves an avatar,
remembers what matters, plays games with you and does real work with tools, on your own models
through Ollama (cloud models are optional). 1.0 is the first release we consider complete: no
big new features, a hardening pass over the whole codebase, and a web app that works on a phone.

## What's in Lumi 1.0

**Conversation**
- Chat mode with a model roster: each message is sorted (casual, research, reasoning, light or
  heavy code) and answered by the model that fits, with a resident classifier and a 200 ms budget.
- Live knowledge: messages that need outside facts get Wikipedia, web and weather lookups as data
  in the prompt; headlines refresh in the background.
- Exact arithmetic without a model (`quick_math`), and a `calculate` tool.
- Thinking levels (low, medium, high) from the chat, `!think` or Discord.
- Recent rhythm: the last five messages and her mood at each, summed up in one line.

**Lumi and Lux**
- Lux, her younger sister, with her own persona (`LUX.md`), voice, colours and lore.
- The Lumi / Duo / Lux switch. In Duo they answer together with turn types (backchannel, snipe,
  reply, monologue), targets, clap-backs, a stream-room pace (dead air, topic anchor, wind-down,
  a hidden line counter and cooldowns) and speaker attribution, so neither takes the other for you.

**Voice and avatar**
- Local Whisper speech-to-text, Fish Audio voices you can switch live, barge-in, backchannels.
- VTube Studio avatar with mood-driven expressions, accessory toggles and an attitude layer;
  Live2D and VRM stages in the web app.
- Karaoke with synced lyrics, and songs re-sung in a sampled voice.

**Agent mode**
- A long-horizon harness for a 14B-class local model: persistent task DAG, goal-driven loop with
  explicit termination reasons, hooks (`PreToolUse`, `PostToolUse`, `PostToolUseFailure`),
  context compaction with archived transcripts, subagents (Explore, Plan, Verify) and workflow
  scripts. Every write, command, mail, calendar, money, desktop or Claude Code action asks first.
- Duet background tasks with standing rules, her own headless browser, and a daily brief.
- Claude Code hand-offs, a VS Code "Ask Lumi to fix" bridge, MCP servers.

**Your PC and your accounts**
- Lumi Island: a floating bar and a desktop pet that follows who is talking and thinking.
- Spotify, Google calendar and mail, GitHub Actions, Discord, Twitch and YouTube chat (read only),
  a job tracker that never submits anything, and Robinhood read only with a preview-only scanner.
  There is no trading or money-moving code.
- Games through the SDK (Neuro-SDK wire format), including Minecraft.
- Lumi 24/7 with a watchdog, self-updates on release tags, and installers for Windows, macOS
  and Linux.

## New in 1.0

**Reliability**
- **Tool deadlines.** A tool that hangs no longer freezes agent mode: its work gets 120 s (60 s
  for web and browser tools), then the model reads a timeout error and moves on, the tool bubble
  clears and the event log records it. Approval prompts and Claude Code hand-offs are outside the
  deadline. `LUMI_TOOL_TIMEOUT_S`, `LUMI_WEB_TOOL_TIMEOUT_S`; `0` turns it off.
- **Dropped model streams.** If Ollama restarts or runs out of memory mid-reply, the text so far
  is kept with a note that it was cut short, instead of passing as a full reply; a stream that
  drops before any text raises a connection error the callers already handle.
- **One history cap.** Chat history is capped at 200 entries in the list itself (the turn paths
  still keep 20), so no writer can grow it without bound.
- Memory reflection, chat uploads and Discord audio files no longer block their event loops.

**Phones**
- The web app on a phone: a ☰ menu drawer instead of a top bar that overflowed onto the chat,
  every control at least 44 × 44 px, mode chips on one scrolling line, and the round dock and
  notices buttons lifted off the Send button.
- Installable: a service worker (`/sw.js`) makes the web app installable to the Home Screen and
  shows a "can't reach Lumi" page when the PC is off. Pages and files still come from the network
  first; API calls, sign-in and the live socket are never cached.
- **Tap to speak:** on touch screens a tap starts a voice message and a second tap sends it
  (holding still works). Her voice plays through one audio engine unlocked by your first tap; if
  the browser blocked sound, the Voice chip says "tap to hear".
- The avatar stages stop drawing when scrolled off screen (as well as in a hidden tab), and on
  phones drop antialiasing and render at a lower pixel density. Both stay capped at 30 fps.

**Docs**
- README: quick start on a PC, phone access over Tailscale, and a troubleshooting table for
  VRAM and API errors.

## Breaking changes

None to the SDK protocol, the Event API, the data files or chat commands. Behaviour you may notice:

- A tool call that runs past its deadline now fails with `Error: <tool> timed out after N s`
  instead of waiting forever. Raise the limits with the variables above if a tool needs longer.
- Version numbers jump to 1.0.0: `constants.LUMI_VERSION` and the Island (`package.json`,
  `tauri.conf.json`, `Cargo.toml`).

Nothing was switched off for 1.0.

## Known limitations

- A timed-out tool's worker thread can't be stopped from Python; it finishes in the background.
- The Island has no tray icon; it sits on the desktop as a transparent, always-on-top window and
  stays out of the taskbar.
- On a phone the microphone needs the HTTPS (Tailscale) address, and sound needs one tap first;
  interrupting her there is by tapping the mic (there is no always-listening voice detection in
  the browser; that runs on the PC's microphone).
- One test fails on Windows only: `test_agent_tools.py::test_safe_path_rejects_absolute_outside_root`
  (`/etc/passwd` is not an absolute path there).

## Architecture

```
main.py                 boots every module on its own thread and event loop
signals.py              shared state: chat history (capped), flags pushed to the Island
modules/
  prompter.py           every model turn: chat mode, agent mode, tool dispatch and deadlines
  harness/              agent mode: tasks.py (DAG), loop.py, hooks.py, context.py,
                        subagents.py, workflows.py, config.py (reads LUMI.md ## Model)
  llm_providers.py      Ollama / OpenAI-compatible / Anthropic, one chat_sync()
  router.py, researcher.py, model_router.py   the model roster and VRAM-aware routing
  memory.py, rag/, temporal_memory.py         memories, retrieval, recent rhythm
  duo.py, room_manager.py, shadow.py          Lumi and Lux
  tts.py, mic_input.py, vtubeStudio.py        voice in and out, the avatar
  socketIO.py           web app and API on 127.0.0.1:5000 (remote tier on 5080)
  hitl_server.py, island_bridge.py            approvals and the Lumi Island
  event_server.py       local Event API on 127.0.0.1:5057
  sdk.py                SDK websocket (5056) for games and plugins
web/                    the web app (index.html, app.js, style.css, sw.js, manifest.json)
island/                 Lumi Island (Tauri): floating bar and desktop pet
sdk/, plugin/           SDK and plugin clients
data/                   your data: memories, users, tasks, logs (gitignored except examples)
LUMI.md, LUX.md         their rules and model configuration
```

## Upgrading

Installed copies update themselves when a new `vX.Y.Z` tag is published, and the `v*` tag also
builds `LumiSetup.exe`. This release is on `main` with the version already at 1.0.0, so
`scripts/release.py` (which bumps the version) isn't needed: tag that commit when you're ready
for installed copies to pick it up:

```
git tag -a v1.0.0 -m "Lumi 1.0"
git push origin v1.0.0
```
