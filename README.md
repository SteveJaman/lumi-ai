<div align="center">

<img src="site/art/readme-lumi.webp" alt="Lumi sitting cross-legged with her laptop" height="260">

# Project Lumi

**An AI companion who lives on your computer.**<br>
She talks with you out loud, moves an avatar, remembers what matters, plays games with you
and gets real work done, all on your own PC, with your own models.

[Try her in your browser](https://stevejaman.github.io/lumi-ai/try/) ·
[Website](https://stevejaman.github.io/lumi-ai/) ·
[Patch notes](https://stevejaman.github.io/lumi-ai/patch-notes/) ·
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

## New in 1.12.3

- **A tidier place to watch.** Paste a link into the search bar, keep your place when you switch tabs, and past YouTube streams get a
  Replay tab (it can stay empty for now; the Firefox button still opens the replay).
- **Speaker labels in live subtitles.** In a collab, each voice gets its own colour, a label you can rename and its own language.
  It is still rough: two voices are often taken for one.

[Patch notes](https://stevejaman.github.io/lumi-ai/patch-notes/#v1.12.3)

## 1.12.2

- **Future Sight** is now visual: card pictures, a step by step combo walkthrough and a counter library.

[Patch notes](https://stevejaman.github.io/lumi-ai/patch-notes/#v1.12.2)

## 1.12.1

- **Future Sight** now looks up community Yu-Gi-Oh! combos and counters when you ask. It no longer reads your screen.

[Patch notes](https://stevejaman.github.io/lumi-ai/patch-notes/#v1.12.1)

## 1.12.0

- **Future Sight** (off until you turn it on): reads your Yu-Gi-Oh! Master Duel screen in practice duels and replays and suggests lines. You play every move.
- **A New Year look** for the app, the Island and the desktop pet.

[Patch notes](https://stevejaman.github.io/lumi-ai/patch-notes/#v1.12.0)

## New in 1.11.0

- **Answers sooner when you talk,** and keeps her facts about you up to date.
- **Recovers by herself** when her microphone, avatar or Discord voice fails.

[Patch notes](https://stevejaman.github.io/lumi-ai/patch-notes/#v1.11.0)

## New in 1.10.8

- **Search in Settings.** Type a setting's name or an everyday word for it, and Lumi opens the right page and marks the setting.

<p align="center"><img src="site/art/app/settings-search-1200.webp" alt="Settings with the word game in the search box and eight results, each with the page it is on" width="100%"><br><sub>Search in Settings</sub></p>

[Patch notes](https://stevejaman.github.io/lumi-ai/patch-notes/#v1.10.8)

## New in 1.10.7

- **Every theme has a new look,** in light and dark, on one shared layout. Each has its own art of Lumi, Lux and the two of them.
- **YouTube with everything around it.** Live chat, comments, likes, speed, and a line to move through the video.
- **Twitch chat with your emotes.** 7TV, BetterTTV and FrankerFaceZ, plus writing in the chat and clips.
- **A brighter Lumi theme.** The night sky shows through behind every page.

<p align="center"><img src="site/art/app/theme-grid-1200.webp" alt="All eleven themes on Home, each cut in half to show light on the left and dark on the right" width="100%"><br><sub>All eleven themes, light and dark</sub></p>

<table>
<tr>
<td width="50%"><img src="site/art/app/home-rooftop-1200.webp" alt="Home in the Lumi theme: Lumi and Lux on a rooftop above cards for agents, chats and the day"><br><sub>Home in the Lumi theme</sub></td>
<td width="50%"><img src="site/art/app/theme-picker-1200.webp" alt="Settings, Appearance: a grid of themes, each with a picture"><br><sub>Pick a theme in Settings, Appearance</sub></td>
</tr>
<tr>
<td width="50%"><img src="site/art/app/youtube-video-1200.webp" alt="A video on the YouTube page with comments beside it and Like, Dislike and Speed below"><br><sub>YouTube with comments and likes (sample data)</sub></td>
<td width="50%"><img src="site/art/app/twitch-emotes-1200.webp" alt="A stream on the Twitch page with the chat beside it and the emote list open"><br><sub>Twitch chat with emotes (sample data)</sub></td>
</tr>
</table>

[Patch notes with all pictures](https://stevejaman.github.io/lumi-ai/patch-notes/#v1.10.7)

## New in 1.10.6

- **Subtitles in eight languages.** English, Japanese, Vietnamese, Chinese, Korean, Spanish, French and German, translated into any of
  them on your own PC. They show up when a language you don't understand is spoken.
- **A proper place to watch.** For you, YouTube, Twitch and Holodex each have their own page, search and lists.
- **Four player sizes.** Standard, theater, mini and full screen, without restarting the video.
- **Watch together.** Lumi, Lux or both can watch with you and talk about it. Off until you turn it on.

[Patch notes](https://stevejaman.github.io/lumi-ai/patch-notes/#v1.10.6)

## New in 1.10.5

- **Safe with friends.** People on Discord can talk to Lumi and Lux without getting at your memories, chats, files or PC. Six privacy
  holes are closed.
- **They pay attention.** They look at whoever is talking, comfort the right person, and still know what you said hours ago.
- **Subtitles while you watch.** Live English subtitles under any YouTube, Twitch or Holodex video, on or off with one button.
- **Duets.** Songs can have a second voice or a harmony, with every part saved for FL Studio.

[Patch notes](https://stevejaman.github.io/lumi-ai/patch-notes/#v1.10.5)

## New in 1.10.4

- **They play to win.** In ten games a game brain picks their moves while they do the talking, and their seat says so. You can still let
  them think for themselves.
- **They can see your drawings.** In Wonky Lines they used to guess blind. They also know 264 things to draw.
- **A calmer Game Room** that fills the window, and no more long waits when the graphics card is full.

[Patch notes](https://stevejaman.github.io/lumi-ai/patch-notes/#v1.10.4)

## New in 1.10.3

- **The Game Room.** Twelve games to play with Lumi and Lux, against them, or to watch: chess, trivia, liar's dice, a mystery to
  solve, a drawing game and more.
- **A mind of their own.** They remember what they think, plan and joke about, and pick it up the next day. You can read, change and delete all of it.
- **They talk more like people.** Shorter lines, quick reactions, half sentences.
- **Longer memory in a chat.** They still know what you said an hour ago.

<table>
<tr>
<td width="50%"><img src="site/art/app/gameroom-1200.webp" alt="The Game Room with Lumi and Lux above a grid of games"><br><sub>The Game Room, under Activities</sub></td>
<td width="50%"><img src="site/art/app/trivia-1200.webp" alt="The end of a trivia match: Lumi first with 2740 points, Lux second with 2680"><br><sub>A real match: Lumi beat Lux by 60 points</sub></td>
</tr>
<tr>
<td width="50%"><img src="site/art/app/mystery-1200.webp" alt="A solved case in Mystery Detective with the reasoning step by step"><br><sub>Mystery Detective: one answer, and how it follows</sub></td>
<td width="50%"><img src="site/art/app/own-1200.webp" alt="A list of opinions, plans and jokes Lumi and Lux keep about themselves, each with Edit and Delete"><br><sub>What they keep about themselves (sample data)</sub></td>
</tr>
</table>

[Patch notes for every version](https://stevejaman.github.io/lumi-ai/patch-notes/)

## What she is

Most AI companions live on someone else's server. Lumi runs on yours: a local model through [Ollama](https://ollama.com), memories
in a database you can read and edit, and a card that asks you before she writes files, runs commands or touches your mail.
Cloud models are optional.

| | |
|---|---|
| **Talks** | Out loud with Fish Audio voices, "Hey Lumi", calls, Discord voice. Talk over her and she stops to listen. |
| **Two of them** | Lumi, and Lux, her bratty little sister. Chat with one or both, or let them talk to each other. |
| **Remembers** | Each sister has her own memories and a nightly diary. What both may know waits for your yes. |
| **Plays** | Twelve games in the Game Room, her own Minecraft bot, and comments on the games you play. |
| **Works** | Files, code, web search, calendar, mail, background tasks and a team of agents. On Windows she can use your apps while you watch. |
| **Shows up** | VTube Studio, Live2D and VRM avatars, a desktop pet, OBS overlays, eleven themes in light and dark, your phone. |
| **Watches along** | YouTube, Twitch, Holodex and Steam on one Home page, with chat, comments and emotes, and live subtitles in eight languages. |

<p align="center"><img src="site/art/scene-duo.webp" alt="Lumi and Lux at one desk, sharing a monitor while Lux points at the screen" width="70%"></p>

## Get started

You need Windows 10/11, macOS 13+ or Linux, and an NVIDIA card with 8 GB or more (11 GB is comfortable) or a cloud API key.

1. Install Lumi with the line at the top of this page, or `LumiSetup.exe` from the [latest release](https://github.com/SteveJaman/lumi-ai/releases/latest).
2. Install [Ollama](https://ollama.com) if the installer didn't, then get two models: `ollama pull qwen3:8b`, and
   `ollama pull gemma4:e4b-it-qat` for talking. Lumi and Lux talk much better with it.
3. Start Lumi. `http://127.0.0.1:5000/` opens a setup wizard for your account and optional keys (voice, Spotify, Discord).
4. Say hello.

On your phone, she opens over your own private network: [how to set that up](docs/always-on-and-phone.md).

## Read more

| If you want to... | Read |
|---|---|
| Install, update or run her all day | [install-and-updates.md](docs/install-and-updates.md), [always-on-and-phone.md](docs/always-on-and-phone.md) |
| Pick models for your graphics card | [models.md](docs/models.md), [model-roster.md](docs/model-roster.md) |
| Play games with them | [game-room.md](docs/game-room.md), [minecraft.md](docs/minecraft.md) |
| Know what they keep about themselves | [living-personalities.md](docs/living-personalities.md) |
| Change her character and settings | [configuration.md](docs/configuration.md), [lux.md](docs/lux.md) |
| Know what she may and may not do | [security.md](docs/security.md) |
| Fix something | [troubleshooting.md](docs/troubleshooting.md), [known-limitations.md](docs/known-limitations.md) |
| Build a plugin | [sdk/README.md](sdk/README.md) |
| Work on the code | [development.md](docs/development.md), [CONTRIBUTING.md](CONTRIBUTING.md) |

Everything else is in [docs/README.md](docs/README.md). Type `!list` in the chat for every command. Report a vulnerability through
[SECURITY.md](SECURITY.md); questions and Lumi chat live in [Lumi's Lounge on Discord](https://discord.gg/by3EZ8uAdx).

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
