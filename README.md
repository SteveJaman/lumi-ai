<div align="center">

<img src="site/art/readme-lumi.webp" alt="Lumi sitting cross-legged with her laptop" height="260">

# Project Lumi

**An AI companion who lives on your computer.**<br>
She talks with you out loud, moves an avatar, remembers what matters, plays games with you
and gets real work done, all on your own PC, with your own models.

[Try her in your browser](https://stevejaman.github.io/lumi-ai/try/) ·
[Website](https://stevejaman.github.io/lumi-ai/) ·
[Dev log](https://stevejaman.github.io/lumi-ai/devlog/) ·
[Download](https://github.com/SteveJaman/lumi-ai/releases/latest) ·
[Documentation](docs/README.md) ·
[Discord](https://discord.gg/by3EZ8uAdx) ·
[SDK](sdk/README.md)

[![Release](https://img.shields.io/github/v/tag/SteveJaman/lumi-ai?label=release&color=5CF2D2&labelColor=0D1322)](https://github.com/SteveJaman/lumi-ai/releases)
[![Install check](https://img.shields.io/github/actions/workflow/status/SteveJaman/lumi-ai/platforms.yml?label=install%20check&labelColor=0D1322)](https://github.com/SteveJaman/lumi-ai/actions/workflows/platforms.yml)
![Python 3.11](https://img.shields.io/badge/python-3.11-3572A5?labelColor=0D1322)
![Windows | macOS | Linux](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-8FD3C8?labelColor=0D1322)
[![MIT](https://img.shields.io/badge/license-MIT-C2F5F7?labelColor=0D1322)](LICENSE)
[![Discord](https://img.shields.io/badge/Discord-Lumi's%20Lounge-5865F2?logo=discord&logoColor=white&labelColor=0D1322)](https://discord.gg/by3EZ8uAdx)

<img src="site/art/banner-wide.webp" alt="Lumi and Lux over a night city skyline" width="100%">

</div>

> [!TIP]
> On Windows, install Lumi with one line in PowerShell (no admin rights needed):
>
> ```powershell
> irm https://stevejaman.github.io/lumi-ai/install.ps1 | iex
> ```
>
> On macOS or Linux: `curl -fsSL https://stevejaman.github.io/lumi-ai/install.sh | bash`.
> Or grab `LumiSetup.exe` from the [latest release](https://github.com/SteveJaman/lumi-ai/releases/latest).

## What's new

### New in 1.10.2

Not released yet.

- **A real conversation.** Lumi and Lux answer each other in plain words, stay on the subject, and sound like two different people.
- **Honest about the past.** Ask about something you never told them, and they nearly always say they don't know instead of playing along.
- **Hard questions get thought about.** Sums, dates, riddles and code are worked out for a few seconds before she answers.
- **Kinder at the right moment.** After bad news they drop the jokes and the game chatter.
- It needs a new model: `ollama pull gemma4:12b-it-qat` (about 7 GB, for cards with 10 GB or more).
  [Release notes](docs/releases/RELEASE_NOTES_v1.10.2.md) · [What was tested](docs/quality-review-1.10.2.md)

### New in 1.10.1

On `main` now; installed copies get it with the next release.

- **Better listeners.** Lumi and Lux no longer give the same answer twice in a row, and a subject you ask them to drop stays dropped.
- **Longer talks.** The two of them no longer go quiet for minutes, and go over the same point less often.
- **Less made up.** Ask what you had for lunch, and she says she doesn't know instead of inventing it.
- **Talk over her on speakers** and she keeps what you said, without her own words in it. Stop ends everything she had planned to say.
- **Talk to each other**, a switch in the chat: off, they only answer you.
- **Easier to use** with a screen reader, on a phone and in light themes.
  [Release notes](docs/releases/RELEASE_NOTES_v1.10.1.md) · [What was tested](docs/quality-review-1.10.1.md)

### New in 1.10.0

- **Snowy Christmas.** Snow falls over a pine forest and rests on every card: a winter morning in light mode, Christmas Eve in dark.
- **A new wake-up screen.** Lux chases Lumi for her tablet while everything starts, then they squeeze out through your screen.
- **A personal Home.** What needs your answer, agent progress, chats, today, and who's live on YouTube, Twitch and Holodex.
- **Watch inside Lumi.** Browse and discover on YouTube and Twitch, and look through Steam's store.
- **Live Claude and Codex conversations** from their desktop apps, beside your own.
  [Release notes](docs/releases/RELEASE_NOTES_v1.10.0.md) · [Dev log](https://stevejaman.github.io/lumi-ai/devlog/).

<table>
<tr>
<td width="50%"><img src="site/art/app/home-snow-1200.webp" alt="Home in the Snowy Christmas theme, dark mode: Lumi and Lux above cards with snow on their edges"><br><sub>Home in Snowy Christmas, dark (sample data)</sub></td>
<td width="50%"><img src="site/art/app/home-snow-day-1200.webp" alt="The same Home page in light mode, over pale snowy pines"><br><sub>The same page in light mode</sub></td>
</tr>
<tr>
<td width="50%"><img src="site/art/app/chase-1200.webp" alt="The wake-up screen: chibi Lux chases a laughing Lumi, who hugs her tablet, along a bay at night"><br><sub>Waking up: Lux wants her tablet back</sub></td>
<td width="50%"><img src="site/art/app/wake-1200.webp" alt="Lumi and Lux pull themselves up over the edge of the screen, eyes squeezed shut"><br><sub>And then they climb out</sub></td>
</tr>
</table>

### New in 1.9.1

- **They talk like two people.** Lumi and Lux each decide when they have something to say, listen while the other speaks,
  notice what happens on your screen and in your games, and pick up again after you join in. [How it works](docs/conversation.md).
- **One Code page.** Claude, Codex and Lumi's own agents, with your changes, a review button and a terminal beside them.
- **Less in the way.** Steam, Minecraft, karaoke, stream chat, Holodex, music tools and Jobs have a switch each,
  and stay hidden until you use them.
  [Release notes](docs/releases/RELEASE_NOTES_v1.9.1.md).

### New in 1.8.0

- **She can code.** Lumi edits files and runs commands in her own folder, and shows you each change before she makes it.
- **An agent team that builds.** The Coder writes, the Checker checks, and you can read what they're thinking.
- **Safer by default.** Her file tools can't open your keys, sign-ins or her memories.
  [Release notes](docs/releases/RELEASE_NOTES_v1.8.0.md).

### New in 1.7.0

- **Sooner answers.** Her first word in a long chat took 0.6 s instead of 2.8 s on our test PC.
- **Less memory.** Lumi herself uses about 1 GB at rest instead of 2.5 GB.
- **Steadier games.** She leaves more of the graphics card to a full-screen game, even while she writes.
  [Release notes](docs/releases/RELEASE_NOTES_v1.7.0.md).

### New in 1.6.0

- **PC control.** Say or type "open Notepad and write a packing list", or press Ctrl+Alt+C, and Lumi clicks and types in your apps while you watch.
- **Steam.** Your whole library with achievements and screenshots, the store, and a price watch.
- **Live English subtitles** for Japanese streams, made on your own PC.
- **A chats-first sidebar**, with every page in **Apps**.
  [Release notes](docs/releases/RELEASE_NOTES_v1.6.0.md).

<table>
<tr>
<td width="50%"><img src="site/art/app/pc-1200.webp" alt="The PC control page while Lumi writes a packing list in a Notes window"><br><sub>PC control: every step shown, take over any time</sub></td>
<td width="50%"><img src="site/art/app/steam-1200.webp" alt="The Steam page with a sample library"><br><sub>Steam, with a sample library</sub></td>
</tr>
</table>

### New in 1.5.0

- **Chats, groups and projects.** Separate chats, groups of characters, and projects with their own agent team.
- **Instant control.** "Pause" or "scroll down" runs in your Firefox at once, with no AI model.
- **Your own hotkeys.** Click a shortcut in Settings, press the new keys, done.
- **A new web app and Island** with ten themes, a mic button, a sound mixer and a voice per character.
  [Release notes](docs/releases/RELEASE_NOTES_v1.5.0.md).

<table>
<tr>
<td width="50%"><img src="site/art/app/themes-1200.webp" alt="One page of the web app in five themes"><br><sub>Themes on one layout, eleven of them now</sub></td>
<td width="50%"><img src="site/art/app/hotkeys-1200.webp" alt="The Hotkeys settings with a keyboard that marks Lumi's keys"><br><sub>Hotkeys: click a shortcut and press the new keys</sub></td>
</tr>
</table>

### New in 1.4.0

- **Codex page.** Chat with Codex on your ChatGPT plan, not an API key. It shows your plan
  usage and your Codex threads, and sits with Claude under **AI assistants** in the sidebar.
- **A new website**, and the fixes from the 1.3.0 audit. [Release notes](docs/releases/RELEASE_NOTES_v1.4.0.md).

### New in 1.3.0

Presence and continuity: she sleeps on the day, wakes to her name, takes calls, browses where
you can watch, and goes on stream. [Release notes](docs/releases/RELEASE_NOTES_v1.3.0.md).

- **Memory consolidation.** Once a night she writes a short diary and keeps a few lasting facts
  about you, then lets old, faded memories go. Shared facts still wait for your OK.
- **Wake word.** "Hey Lumi" (or "Hey Lux") arms the mic, so the room and the TV don't count.
- **Call mode.** An open-mic call with a timer, live captions, mute and hang up, on the PC or your phone.
- **Live browser.** When she browses, a chat card shows the page live with "Lumi is controlling".
- **OBS overlays.** Avatar, captions and now-playing as transparent Browser Sources.

<table>
<tr>
<td width="50%"><img src="docs/screenshots/v1.3/v1.3-call-panel-desktop.png" alt="The call panel with a timer, live captions, Mute, Push to talk and Hang up"><br><sub>Call mode: the mic stays open and you can talk over her</sub></td>
<td width="50%"><img src="docs/screenshots/v1.3/v1.3-live-browser.png" alt="The live browser card in the chat with a Lumi is controlling indicator"><br><sub>Live browser: watch her browse, take over any time</sub></td>
</tr>
<tr>
<td colspan="2"><img src="docs/screenshots/v1.3/v1.3-consolidation-card.png" alt="Memory consolidation cards in the chat with a diary entry"><br><sub>Sleep cycle: a diary entry, facts kept, facts waiting for your OK, memories pruned</sub></td>
</tr>
</table>

| | v1.2.0 | v1.3.0 |
|---|---|---|
| Long-term memory | Facts from each chat, kept forever | Nightly diary + lasting facts; faded short-term memories pruned (`LUMI_MEMORY_CONSOLIDATION`) |
| Listening | Always on, or hold to talk | Optional "Hey Lumi" wake word (`LUMI_WAKE_WORD=1`) |
| Voice conversation | Chat with voice on | Call mode: timer, captions, mute, hang up, phone view (`!call`) |
| Her browser | Separate Browser page | Live card in the chat; new sites and form submits ask first (`LUMI_LIVE_BROWSER=1`) |
| Streaming | Capture the whole screen | OBS Browser Sources: avatar, captions, now playing (`/overlay/*`) |
| Memory page | Lumi's memories only | A Diary filter with both sisters' entries |

#### Earlier: 1.2.0

Cards in the chat, a calmer avatar, whole-turn memory, and Lumi playing Minecraft with a goal
of her own. [Release notes](docs/releases/RELEASE_NOTES_v1.2.0.md).

<table>
<tr>
<td width="50%"><img src="docs/screenshots/v1.2/v1.2-approval-card.png" alt="A tool approval as a card in the chat"><br><sub>Approvals, tasks and timers are cards in the chat</sub></td>
<td width="50%"><img src="docs/screenshots/v1.2/v1.2-coop-card.png" alt="The co-op Minecraft progress card"><br><sub>Co-op Minecraft: her own goal, your orders first</sub></td>
</tr>
<tr>
<td colspan="2"><img src="docs/screenshots/v1.2/v1.2-speaking-profile.png" alt="Idle, speaking and idle frames on both avatars with motion traces"><br><sub>Speaking profile: the sway eases out and eye contact eases in while she talks</sub></td>
</tr>
</table>

| | v1.1.2 | v1.2.0 |
|---|---|---|
| Tool approvals | Terminal or Island prompt | A card in the chat with Approve / Deny, keyboard-friendly |
| Agent tasks and timers | Log lines | Live cards: step, tool, elapsed time, Cancel |
| Memories both sisters share | Saved straight away | Saved only after you approve the card |
| Persona logic | `if speaker == "shadow"` branches | One `persona_transform` hook per sister (same prompts, byte for byte) |
| Avatar touch | One reaction per zone every 2 s | One per sister every 20 s, never during a reply |
| Avatar while talking | Sway cut to 85% at once | Sway eases out, eye contact eases in, and back |
| Chat history cuts | Could split a turn | Always between turns (same 30 / 50 limits) |
| Minecraft | She follows and takes your orders | Co-op: she also works on a goal of her own (`!coop on`) |
| Windows file tools | `C:\...` outside the project slipped through | Refused on every OS |

Earlier: **v1.1.2** gave Lux her own avatar in the web chat while VTube Studio is down;
**v1.1.1** made the sister you name answer in Duo; **v1.1.0** brought split speech, Lux's own
avatar and memory, and sisters who remember each other.

See the [changelog](CHANGELOG.md) for every release, or the
[latest release](https://github.com/SteveJaman/lumi-ai/releases/latest) for the download.

## What's special about Lumi?

Most AI companions live on someone else's server. Lumi runs on yours. Her brain is a local
model through Ollama (cloud models are optional and your choice), her memories sit in a local
database you can read and edit, and anything that writes files, runs commands or touches your
mail asks you first.

She uses **real structured tool calls**: when she says she did something, it ran, and you can
check the log. When a request needs tools, she switches to a long-running loop with a task list,
subagents and hooks by herself, built to keep a 14B local model on track. There is no Agent mode
button to press: simple commands run instantly, questions get answered, and bigger jobs hand off.
`!agent_on` stays as an advanced override. See [docs/instant-control.md](docs/instant-control.md).

## Gallery

<table>
<tr>
<td width="33%" align="center"><img src="site/art/scene-voice.webp" alt="Lumi laughing at a podcast mic"><br><b>Talks out loud</b><br><sub>Whisper ears, Fish Audio voices, Discord voice</sub></td>
<td width="33%" align="center"><img src="site/art/scene-agent.webp" alt="Lumi ticking off a holographic checklist"><br><b>Gets work done</b><br><sub>Agent harness with tasks, subagents and approvals</sub></td>
<td width="33%" align="center"><img src="site/art/scene-memory.webp" alt="Lumi reading among floating photos"><br><b>Remembers you</b><br><sub>Long-term memory and a library with hybrid search</sub></td>
</tr>
<tr>
<td align="center"><img src="site/art/scene-games.webp" alt="Lumi playing a block game"><br><b>Plays with you</b><br><sub>Her own Minecraft bot, mini games, a pixel office</sub></td>
<td align="center"><img src="site/art/chibi-phone.webp" alt="Chibi Lumi texting"><br><b>On your phone</b><br><sub>Web app over Tailscale, Lumi Island on the desktop</sub></td>
<td align="center"><img src="site/art/chibi-approve.webp" alt="Chibi Lumi holding a check and a cross"><br><b>Asks first</b><br><sub>Writes, commands, mail and calendar changes wait for your yes</sub></td>
</tr>
</table>

<p align="center"><img src="site/art/scene-duo.webp" alt="Lumi and Lux at one desk, sharing a monitor while Lux points at the screen" width="80%"></p>

The Alt Rig pack: eight emotes (headshots) and four stickers (full body) for each of Lumi and Lux, plus matching curious and thinking emotes for both. The chat's sticker picker has one group for each of them, and the [website](https://stevejaman.github.io/lumi-ai/models/) has a gallery and both models to download for VTube Studio. Where the originals and the Discord exports live, how to rebuild them and what to upload to a server: [`docs/art-pack.md`](docs/art-pack.md).

<div align="center">
<img src="site/art/mood-happy.webp" height="84" alt="happy">
<img src="site/art/mood-smug.webp" height="84" alt="smug">
<img src="site/art/mood-curious.webp" height="84" alt="curious">
<img src="site/art/mood-thinking.webp" height="84" alt="thinking">
<img src="site/art/mood-annoyed.webp" height="84" alt="annoyed">
<img src="site/art/mood-sleepy.webp" height="84" alt="sleepy">
<img src="site/art/mood-flustered.webp" height="84" alt="flustered">
<br><sub>Her moods are real state: they tint the chat, drive the avatar and pick her stickers.</sub>
</div>

## What she can do

<table>
<tr><td valign="top" width="50%">

**Brain**
- [x] Local models through Ollama, with a model roster that routes each message
- [x] Cloud models by choice: OpenAI, Anthropic, Gemini, Groq, OpenRouter
- [x] Long-term memory and a file library with hybrid vector and keyword search
- [x] Asks before sharing: a memory both sisters would read waits for your approval card
- [x] Chat cards: approvals, agent progress, timers and screen looks show as cards in the chat that keep their state
- [x] Live lookups and news for questions that need fresh facts
- [x] Agent harness: persistent task list, subagents, hooks, workflows
- [x] Hands coding tasks to your Claude Code, with your approval

</td><td valign="top">

**Ears and mouth**
- [x] Whisper speech recognition, hold-to-talk or always listening
- [x] Fish Audio voices you can switch live
- [x] Full-duplex-style turn taking ("mm-hm", barge-in, echo ignore); a mid-sentence pause doesn't cut you off
- [x] Discord voice with DAVE end-to-end encryption, in pure Python
- [x] Chat stickers for both of you
- [x] Karaoke with synced lyrics, and songs re-sung in a voice sample you give her

</td></tr>
<tr><td valign="top">

**Body**
- [x] VTube Studio, Live2D and VRM avatars, with a second one for Lux
- [x] Moods, blinks, accessory toggles and an attitude layer
- [x] Lumi Island, an always-on-top desktop companion
- [x] Eleven themes, and holiday looks on top of them
- [ ] Full-body VRM motion

**Stage**
- [x] Lux, her bratty little sister: alone, or talking with Lumi in the same chat
- [x] Duo knows who you're talking to: one name, one answer; both names, both answer
- [x] Characters page: Lumi, Lux and your own, with their profiles and voices
- [x] The sisters remember gags, grudges and promises, and feel something about each other
- [x] Streamer Mode: she reads Twitch and YouTube chat and banters (read only)
- [x] Comments on your games through the SDK

</td><td valign="top">

**Hands**
- [x] Her own headless browser, files and allowlisted commands
- [x] Calendar, Gmail, Spotify, timers, class links
- [x] YouTube, Twitch, Holodex and Steam on Home (she can only read them)
- [x] Clicks and types in your apps when you ask, on Windows
- [x] Minecraft bot, external SDK for your own plugins
- [x] "Ask Lumi to fix" in VS Code, and circle-to-ask on your screen
- [x] Background tasks while you're away, and a daily brief

</td></tr>
</table>

## Documentation

| If you want to... | Read |
|---|---|
| Install, update, run 24/7 or use her on your phone | [install-and-updates.md](docs/install-and-updates.md), [always-on-and-phone.md](docs/always-on-and-phone.md) |
| Pick models for your GPU, or use cloud providers | [models.md](docs/models.md), [model-roster.md](docs/model-roster.md) |
| Understand a turn, the threads and the web server | [architecture.md](docs/architecture.md) |
| Change her persona and settings | [configuration.md](docs/configuration.md) |
| Know what she may and may not do | [security.md](docs/security.md) |
| Fix something | [troubleshooting.md](docs/troubleshooting.md), [known-limitations.md](docs/known-limitations.md) |
| Run a duo chat, karaoke or a stream | [lux.md](docs/lux.md), [karaoke.md](docs/karaoke.md), [streamer-mode.md](docs/streamer-mode.md) |
| Fix code from VS Code, or give her background tasks | [vscode-bridge.md](docs/vscode-bridge.md), [duet.md](docs/duet.md) |
| Follow YouTube and Twitch, or see Claude and Codex live | [home-channels.md](docs/home-channels.md), [desktop-sync.md](docs/desktop-sync.md) |
| Build a plugin | [sdk/README.md](sdk/README.md) |

The full index is [docs/README.md](docs/README.md).

## Requirements

- Windows 10/11, macOS 13+ or Linux
- An NVIDIA GPU with 8 GB or more for local models (11 GB is comfortable), or a cloud API key
- [Ollama](https://ollama.com) (the installers offer to add it)
- Optional: VTube Studio, FFmpeg for Discord voice, Node.js 18+ for the Minecraft bot

## Quick start on your PC

1. Install Lumi: the one-line command at the top of this page, or `LumiSetup.exe` from the
   [latest release](https://github.com/SteveJaman/lumi-ai/releases/latest).
2. Install [Ollama](https://ollama.com) if the installer didn't, and pull a model that fits your
   GPU (`ollama pull qwen3:8b` for 8 GB, and `ollama pull gemma4:12b-it-qat` too for 11 GB or more: Lumi and Lux talk
   much better with it; see [model-roster.md](docs/model-roster.md)).
3. Start Lumi. She opens `http://127.0.0.1:5000/`, where the setup wizard creates your account
   and asks for optional keys (Fish Audio voice, Spotify, Discord).
4. Talk to her in the chat, or turn on voice and the mic from the chips above the message box.
   The Lumi Island (the floating bar and desktop pet) starts with her on Windows.

### Two avatars (optional)

Lumi's avatar uses VTube Studio's API on port 8001. To give Lux her own, start a second
VTube Studio instance, load her model, set its API port to **8002** and, when it asks, allow
"Lux VTS Plugin". Each line then moves the avatar of whoever says it. If Lux's isn't running,
her lines move Lumi's. `LUMI_VTS_LUX=0` turns it off. Details in [lux.md](docs/lux.md).

## On your phone

Lumi stays on your PC; your phone opens her web app over a private link.

1. Install [Tailscale](https://tailscale.com) on the PC and the phone, signed in to the same
   account.
2. On the PC: `python scripts/setup_tailscale.py --on`. It prints an address like
   `https://my-pc.tailnet-name.ts.net`.
3. Open that address on the phone and sign in. In Safari use **Share → Add to Home Screen**; in
   Chrome, **Install app**. She then opens full screen like an app.
4. Tap **🔊 Voice** once to let her speak on the phone (phones only play sound a tap started),
   and **🎤 Tap to speak** to talk: tap to start, tap again to send. Talking over her stops her.

The microphone needs the HTTPS address above; a plain `http://` LAN address won't get mic
access. More in [always-on-and-phone.md](docs/always-on-and-phone.md).

## Troubleshooting

| You see | Try |
|---|---|
| "Ollama isn't reachable" or no replies | Start Ollama and check `http://127.0.0.1:11434` opens. Lumi uses `127.0.0.1`, not `localhost`. |
| Out of VRAM, very slow replies, a game stutters | Use a smaller model ([models.md](docs/models.md)), close other GPU apps, or turn on Gaming Mode, which unloads her models while you play. |
| A reply ends with "the connection to the model dropped" | Ollama restarted or ran out of memory mid-reply. Send the message again; if it keeps happening, use a smaller model. |
| "… timed out after 60 s" in agent mode | A tool (often a slow web page) didn't answer. She moves on by herself; raise the limits with `LUMI_WEB_TOOL_TIMEOUT_S` / `LUMI_TOOL_TIMEOUT_S` if you need to. |
| No voice on the phone | Tap **Voice** once (it shows "tap to hear" when the browser blocked sound), and check the phone isn't on silent. |
| Lux's lines move Lumi's avatar | Lux's VTube Studio isn't running or hasn't allowed "Lux VTS Plugin" on port 8002. See [Two avatars](#two-avatars-optional). |
| Spotify stopped working | Reconnect it under Integrations → Accounts; Lumi refreshes the token herself, but a revoked one needs a new sign-in. |
| The avatar check says VTube Studio is closed | Open VTube Studio and allow the Lumi plugin; she carries on without the avatar until then. |

Everything else: [troubleshooting.md](docs/troubleshooting.md).

## Development

```bash
git clone --recurse-submodules https://github.com/SteveJaman/lumi-ai
cd lumi-ai
conda create -n lumi python=3.11 -y
conda activate lumi
pip install -r requirements.txt
playwright install chromium
ollama pull qwen3:8b
python main.py
```

The first run asks how to route audio, then opens the web app at `http://127.0.0.1:5000/`,
which starts with a setup wizard. Secrets go in `.env` (see
[configuration.md](docs/configuration.md)). Run the tests with
`python -m pytest tests -q`.

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and
[SECURITY.md](SECURITY.md) to report a vulnerability. Questions, ideas and Lumi chat live in
[Lumi's Lounge on Discord](https://discord.gg/by3EZ8uAdx), where she hangs out too.

### Useful chat commands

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

## Credits

Built as a personal project. Architecture inspired by Neuro-sama (Vedal987), and the README
and site by [AIRI](https://github.com/moeru-ai/airi).

- Character art: Lumi's own branding in [`assets/branding/`](assets/branding/); the Alt Rig pack (24 emotes and stickers, plus two extras each) is described in [`docs/art-pack.md`](docs/art-pack.md)
- VTube model: [Arii / Ariu (Booth)](https://booth.pm/en/items/5879420)
- SDK protocol modeled on Vedal's Neuro SDK (VedalAI/neuro-sdk)
- Discord voice receive owes a lot to `davey` and AIRI's TypeScript implementation
- Minecraft control primitives from [Voyager](https://github.com/MineDojo/Voyager) (MIT), on
  [mineflayer](https://github.com/PrismarineJS/mineflayer)

Built with Ollama, ChromaDB, Faster-Whisper, Fish Audio, Playwright, pyvts, aiohttp,
python-socketio, discord.py, davey and Tauri.

## Star history

[![Star history](https://api.star-history.com/svg?repos=SteveJaman/lumi-ai&type=Date)](https://star-history.com/#SteveJaman/lumi-ai&Date)

---

<sub>Lumi is an experimental, personal-use AI companion. A language model writes every reply,
so how she behaves depends on the model you choose. Use at your own risk. MIT licensed.</sub>
