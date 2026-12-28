# Lumi 1.10.6: quality review

Not released. Written December 27, 2026, on the branch `dev/v1.10.6-subtitles`.
Details: [how subtitles work](subtitle-architecture.md), [models compared](subtitle-model-comparison.md),
[every measurement](subtitle-benchmarks-1.10.6.md), [patch notes](releases/RELEASE_NOTES_v1.10.6.md).

## In short

- **Clearly better:** subtitles in eight languages instead of two, without the graphics card, so they also work during games. The YouTube, Twitch
  and Holodex pages are kept apart, and one player keeps the video running through all five sizes.
- **Worse:** by itself the new hearing makes more mistakes than the old one in every language but Chinese. **Hear more exactly** brings the old
  model back for finished lines when the card has room.
- **Targets missed:** memory (about 2.3 to 3 GB with the translator, not 0.5), processor while translating (8 to 19%, not 5), and a finished
  translation in 2 seconds (2.5 to 4.3).
- **Not tried:** a real game, a real stream over an evening, a Raspberry Pi, a Discord call.

## What was built, and how far it is tested

| Area | Change | State |
|---|---|---|
| Languages | Eight, noticed by themselves; one foreign word changes nothing | Tested on recorded clips |
| Automatic mode | Silent while you understand what is said, and on music or noise | Tested |
| Translation | Into any of the eight, with the earlier lines as context | Tested into English; other directions only tried |
| Games | Lighter, says so, never off in silence | Partly: a test scene, no real game |
| Lumi's and Lux's voices | Left out | Tested with recorded sound |
| Privacy | Words reach the page only; transcript only if you ask | Tested |
| Watch pages | Each platform its own sections, search and lists; **For you** mixes them | Tested with made-up data; your accounts only in part |
| Player | Standard, theater, cinema, mini, full screen; the video never restarts | Tested on desktop. On a phone Twitch stops when you leave its page: its player needs 400 by 300 |
| Watch together | Off by default; remarks and answers, no tools, no memory | Tested with Gemma: 2.3 to 3.4 s to a remark, orders hidden in a video refused |
| Intro screen switch | Settings, Appearance; on by default | Tested |
| Island task menus | Readable in every theme, shorter | Tested in a browser; needs an Island rebuild |

## What the sites don't allow

- Nothing may lie over a YouTube or Twitch player, so subtitles stand below or above. A site's own full screen hides them; Lumi's keeps them.
- Picture quality can't be set from outside, and Twitch's own controls exist only in its player.
- YouTube shares neither your History nor your Watch later. Those pages are Lumi's own lists, and say so.

## Tried and dropped

| Idea | Why it went |
|---|---|
| Whisper turbo on the processor | Slower than the speech |
| Whisper small on the processor | Twice the mistakes in Japanese and Vietnamese |
| Qwen3-ASR | 2.4 GB, and nothing to read until the sentence is over |
| One model for everything | None of them is good at all eight |
| Our own trained model | Not needed; it would need your approval |

## Regressions

- Full test suite: 5,889 passed, 4 skipped (optional installs), 0 failed.
- Four hours: 4 h 02 min, 2,434 lines heard, no crash; memory steady after the first hour (accuracy not scored in this run).
- Gemma answers a little later while subtitles run (first word 40 ms later, 12% fewer words a second).

## Before you say yes

Ten minutes of your own are worth more than these clips: a Japanese stream, a Vietnamese video, a game you know with subtitles on, and one
evening with **Automatic**. Wrong names, a wrong language and lines that come late are the things to look for.
