# Lumi v1.9.0

> This version stops with an error on start. Use [1.9.1](RELEASE_NOTES_v1.9.1.md) instead.

Lumi and Lux talk like two people now, and the app is tidier around them.

## New

- **No more taking turns.** Each sister decides when she has something to say, or that she doesn't. She listens and gets
  her answer ready while the other is talking, and can cut in.
- **They notice things.** What happens on your screen, in your games and in your music reaches both of them, if you have
  those features on, and each reacts her own way.
- **Long talks you can join.** Press **Let them talk**, or type `!duo 30m` and a topic, for up to 3 hours. Speak up any time
  and they carry on afterwards. The same menu sets how often they start by themselves.
- **One Code page.** Claude, Codex and Lumi's own agents, with your changes, a review button and a terminal. Every command
  shows its card first.
- **A switch for each optional app.** Steam, Minecraft, karaoke, stream chat, Holodex, music making, Jobs and Robinhood.
  One you haven't set up stays hidden. They're under **Settings, Connections**.
- **An illustrated office** with a room for each agent team, and **Fog**, a tenth theme.

## Changed

- Web, encyclopedia, weather and news lookups share one system. Web searches and weather have a second source if the
  first fails, and weather uses your city from Settings.
- An agent team can look up two things at once.
- The Tasks page also lists what you started from the chat in agent mode.

## Removed

- **Placing Robinhood orders.** The page is read only: your portfolio, the scanner and stock research stay.
- Old code nothing used any more. [The list](../history/v1.9.md).

## Fixed

- The agent team stops going in circles, and Cancel works while a card is waiting.
- The Island's chat tab keeps asking until your messages arrive.

## Good to know

- Duo uses the local model `qwen3:8b`. Without it, she uses your chat model.
- They can still circle a joke or answer beside the point. What we measured is in
  [conversation-evaluation.md](../conversation-evaluation.md).

Full list: [CHANGELOG.md](../../CHANGELOG.md).
