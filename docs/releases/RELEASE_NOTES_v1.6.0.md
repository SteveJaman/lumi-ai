# Lumi v1.6.0

Lumi can use your PC for you, your Steam library lives in the web app, and Japanese streams get live
English subtitles.

## New

- **PC control.** Press Ctrl+Alt+C in any app and type or say what you need. Lumi clicks and types in your
  apps while you watch. Correct her, stop her or take over at any time. Her own model, Codex or Claude picks the
  steps. She asks before sending, saving or deleting; passwords, sign-ins and payments are always yours. Windows
  only ([guide](../pc-control.md)).
- **Steam.** Every game you've played with hours, achievements, news and your screenshots, plus the store with
  trailers, reviews and a price watch. Play, install and uninstall from there; buying stays in Steam. No key or
  sign-in ([guide](../steam.md)).
- **Live English subtitles for Japanese**, made on your own graphics card: Watch with subtitles on the Holodex card, or
  Subtitles for any sound on your PC ([guide](../activity-feed.md)).
- **Robinhood orders.** Preview and place a stock order yourself from the Robinhood page. Off until you turn it
  on, with a limit per order, and sent only by your own click. Lumi and Lux can't place one ([guide](../robinhood.md)).
- **Help me choose**, on the same page: an AI you pick reads real prices and news and explains up to three choices,
  plus waiting, in plain words. It can be wrong and isn't financial advice.
- **Clicking by sight is faster and more careful** when the small Reflex model is installed in Ollama: it says when
  something isn't on the screen instead of clicking anyway ([guide](../vision-click.md)).

## Changed

- A new sidebar: your chats and projects first, with Search chats, **Apps** and **Settings** on top. Every page is in
  the Apps panel, where the pin keeps one in the sidebar.
- The floating Quick tools button is gone. Screenshots, Files, Clipboard and Connections are in Apps.
- The website shows PC control and Steam, and its app pictures are new.

## Fixed

- Push to talk: the switch in Settings, Hotkeys now controls the mic, letting go of a function key ends the hold,
  and changing another shortcut no longer turns it off.
- Holodex: clicks no longer get lost when the card redraws, and adding, removing and refreshing groups works.
- On a phone, the ☰ menu no longer opens as a sliver behind the page.
- A see-through game overlay or the empty desktop no longer counts as a fullscreen app.

## Off unless you turn them on

Robinhood orders (on the Robinhood page) and `LUMI_VISION_ACTOR=1` (clicking by sight).

Full list: [CHANGELOG.md](../../CHANGELOG.md).
