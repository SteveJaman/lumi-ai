# Lumi v1.10.0

The holiday update: a snowy theme, a new wake-up screen, and a Home page that keeps up with your day.

![Home in the Snowy Christmas theme, dark mode](../../site/art/app/home-snow-1200.webp)

## New

- **Snowy Christmas**, an eleventh theme for the web app and the Island. Light mode is a winter morning, dark mode is
  Christmas Eve. Turn the snow off under **Settings, Appearance**.
- **A new wake-up screen.** Lux chases Lumi for her tablet while everything starts, then they climb your screen and
  squeeze out through the glass. Press **Skip** to jump ahead, twice to go straight in.
- **A personal Home.** What needs your answer comes first, then agent progress, notifications, recent chats and today.
- **YouTube, Twitch and Holodex.** Sign in once (Lumi can only read) to see who's live and what's new from everyone you
  follow. Browse, discover and watch inside Lumi, with the player in the corner while you do other things.
- **Steam's store in Lumi**, with featured games, deals, categories and filters. Buying stays in Steam.
- **Live Claude and Codex conversations** from their desktop apps, on the Code page and Home.
- **Seasonal looks.** Winter art for both sisters from December 15 to 26, on top of any theme.
- **Say it and she does it.** "Open Notepad and write a packing list" starts PC control straight from the chat or your voice.

## Changed

- One **Characters** page for Lumi, Lux and your own characters, instead of three.
- Lumi opens on Home, and every page has a way back to it.

## Removed

- **Robinhood**: its page, stock research and the trading scanner. Your saved sign-in and logs stay in `data/` until you
  delete them.

## Fixed

- YouTube go-live alerts, which failed every time.

## Good to know

- YouTube sign-in uses your own Google client, and Twitch needs a free Client ID. [Set it up](../home-channels.md).
- With reduced motion on, the wake-up screen is one still picture and the snow holds still.
- The desktop Island gets the new theme too: Lumi rebuilds it herself the next time she starts, if you built it on this PC.

Full list: [CHANGELOG.md](../../CHANGELOG.md). The story behind it: [dev log](https://stevejaman.github.io/lumi-ai/devlog/).
