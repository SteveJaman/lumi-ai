<div align="center">

<img src="site/art/lumi-standing.webp" alt="Lumi" height="240">

# Project Lumi

**An AI companion who lives on your computer.**<br>
She talks with you out loud, moves an avatar, remembers what matters, plays games with you
and gets real work done, all on your own PC, with your own models.

[Try her in your browser](https://stevejaman.github.io/lumi-ai/try/) ·
[Website](https://stevejaman.github.io/lumi-ai/) ·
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

<img src="site/art/banner-wide.webp" alt="Lumi lounging over the ALLIUM skyline" width="100%">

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

## What's special about Lumi?

Most AI companions live on someone else's server. Lumi runs on yours. Her brain is a local
model through Ollama (cloud models are optional and your choice), her memories sit in a local
database you can read and edit, and anything that writes files, runs commands or touches your
mail asks you first.

She uses **real structured tool calls**: when she says she did something, it ran, and you can
check the log. Agent mode is a long-running loop with a task list, subagents and hooks, built
to keep a 14B local model on track.

## Gallery

<table>
<tr>
<td width="33%" align="center"><img src="site/art/scene-voice.webp" alt="Lumi laughing at a podcast mic"><br><b>Talks out loud</b><br><sub>Whisper ears, Fish Audio voices, Discord voice</sub></td>
<td width="33%" align="center"><img src="site/art/scene-agent.webp" alt="Lumi ticking off a holographic checklist"><br><b>Gets work done</b><br><sub>Agent harness with tasks, subagents and approvals</sub></td>
<td width="33%" align="center"><img src="site/art/scene-memory.webp" alt="Lumi reading among floating photos"><br><b>Remembers you</b><br><sub>Long-term memory and a library with hybrid search</sub></td>
</tr>
<tr>
<td align="center"><img src="site/art/scene-games.webp" alt="Lumi playing a block game"><br><b>Plays with you</b><br><sub>Her own Minecraft bot, mini games, a pixel office</sub></td>
<td align="center"><img src="site/art/chibi-phone.webp" alt="Chibi Lumi waving from a tablet"><br><b>On your phone</b><br><sub>Web app over Tailscale, Lumi Island on the desktop</sub></td>
<td align="center"><img src="site/art/chibi-approve.webp" alt="Chibi Lumi holding a check and a cross"><br><b>Asks first</b><br><sub>Writes, commands, mail and money wait for your yes</sub></td>
</tr>
</table>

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
- [x] Live lookups and news for questions that need fresh facts
- [x] Agent harness: persistent task list, subagents, hooks, workflows
- [x] Hands coding tasks to your Claude Code, with your approval

</td><td valign="top">

**Ears and mouth**
- [x] Whisper speech recognition, hold-to-talk or always listening
- [x] Fish Audio voices you can switch live
- [x] Full-duplex-style turn taking ("mm-hm", barge-in, echo ignore)
- [x] Discord voice with DAVE end-to-end encryption, in pure Python
- [x] Chat stickers for both of you
- [x] Karaoke with synced lyrics, and songs re-sung in a voice sample you give her

</td></tr>
<tr><td valign="top">

**Body**
- [x] VTube Studio, Live2D and VRM avatars
- [x] Moods, blinks, accessory toggles and an attitude layer
- [x] Lumi Island, an always-on-top desktop companion
- [ ] Full-body VRM motion

**Stage**
- [x] Shadow Lumi, her other half: alone, or talking with Lumi in the same chat
- [x] Streamer Mode: she reads Twitch and YouTube chat and banters (read only)
- [x] Comments on your games through the SDK

</td><td valign="top">

**Hands**
- [x] Her own headless browser, files and allowlisted commands
- [x] Calendar, Gmail, Spotify, timers, class links
- [x] Job tracker that follows your applications (never submits)
- [x] Read-only Robinhood view (never trades)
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
| Run a duo chat, karaoke or a stream | [shadow-lumi.md](docs/shadow-lumi.md), [karaoke.md](docs/karaoke.md), [streamer-mode.md](docs/streamer-mode.md) |
| Fix code from VS Code, or give her background tasks | [vscode-bridge.md](docs/vscode-bridge.md), [duet.md](docs/duet.md) |
| Build a plugin | [sdk/README.md](sdk/README.md) |

The full index is [docs/README.md](docs/README.md).

## Requirements

- Windows 10/11, macOS 13+ or Linux
- An NVIDIA GPU with 8 GB or more for local models (11 GB is comfortable), or a cloud API key
- [Ollama](https://ollama.com) (the installers offer to add it)
- Optional: VTube Studio, FFmpeg for Discord voice, Node.js 18+ for the Minecraft bot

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
| `!agent_on` / `!agent_off` | Turn agent mode on or off |
| `!agent <task>` | One agent turn, then back to chat |
| `!recall <query>` | Search her long-term memory |
| `!state` | Her mood, traits and current frame |
| `!voice [name]` | Switch her voice |
| `!shadow_on` / `!shadow_off` | Swap to Shadow Lumi and back |
| `!duo <topic>` / `!duo stop` | Lumi and Shadow Lumi talk between themselves |
| `!karaoke [song]` / `!karaoke stop` | List songs, sing one, stop |
| `!karaoke voice <file>` / `!karaoke add <file>` | Give a voice sample, then a song to re-sing in it |
| `!stream_on twitch:<channel>` / `!stream_off` | Streamer Mode |
| `!list` | Every command |

## Credits

Built as a personal project. Architecture inspired by Neuro-sama (Vedal987), and the README
and site by [AIRI](https://github.com/moeru-ai/airi).

- Character art: Lumi's own branding in [`assets/branding/`](assets/branding/)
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
