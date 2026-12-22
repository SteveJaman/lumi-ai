# Lumi v1.5.0

A redesigned web app and Island, separate chats and projects, clear commands that run at once, and
shortcuts you can set yourself.

## New

- **Chats, groups and projects.** Start separate chats, put two to five characters in a group, or
  make a project with its own instructions. A project can have an agent team: one agent plans, the
  others look things up, and the answer is posted in that chat.
- **Instant control.** "Pause", "go back ten seconds", "scroll down": clear commands go straight to
  the video or page in your Firefox, with no AI model in between. Needs the Firefox add-on
  ([guide](../firefox-browser.md)). See Settings, Instant control ([guide](../instant-control.md)).
- **Your own Firefox.** Lumi can search, open, read and scroll in it, and control the video that is
  playing. Clicks and typing need your yes each time.
- **Hotkeys you can change.** Settings, Hotkeys shows a keyboard with Lumi's keys marked. Click a
  shortcut, press the new keys, and it works at once. It tells you when keys are already taken, and
  Undo puts the old ones back.
- **Mic button and sound mixer.** Turn the PC mic on or off from the web app or the Island, and set
  the volume of Lumi, Lux, songs and your other apps.
- **A voice for everyone.** Give Lux and your own characters their own Fish Audio voice, and import
  your voices from your Fish Audio account.
- **Nine themes** that share one layout and each look like themselves, on the web app and the Island.
- **Safer agent work.** Every action is sorted by risk first, file changes can be undone (`!undo`), a
  declined action stays declined, and Ctrl+Alt+M stops her at any time.

## Changed

- The web app has six main pages and a compact sidebar with your chats and projects. They replace
  the old channels.
- The Island is simpler, and its pet reacts to your voice.
- There is no Agent mode button any more: she decides per request (`!agent_on` still works).
- The Hotkeys and Instant control settings are redesigned, and every change saves by itself.
- The website shows the themes and the new shortcuts.

## Fixed

- The mic shortcut works with any keys you pick. Before, only `\` worked.
- Settings on a phone: the section list no longer covers the page.
- The Live2D avatar in the web app moves again.
- Task runs no longer add the same task twice.

## Off unless you turn them on

`LUMI_TRIGGERS=1` (triggers), `LUMI_VISION_ACTOR=1` (clicking by sight) and
`LUMI_DESKTOP_OVERLAY=1` (desktop overlay) are early and off by default.

Full list: [CHANGELOG.md](../../CHANGELOG.md).
