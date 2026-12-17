# Lumi v1.3.0

Presence and continuity. Lumi sleeps on the day and remembers what matters, wakes to her
name, takes a call, lets you watch her browse, and can be on stream without your whole screen.
Every new feature has a switch to turn it off, and none of them adds a resident model: the
nightly memory pass uses the existing Researcher model on demand (keep_alive 30 s), and
everything else runs on the CPU.

## New

- **Memory consolidation (sleep cycle).** Once a day (at or after 3 a.m., once you've been
  away 30 minutes, never in Gaming Mode) each sister reads her last 24 hours and writes a
  short first-person diary entry plus up to 5 lasting facts about you. A fact both sisters
  would share is never saved on its own: it waits and asks with the usual approval card the
  next time you're at the PC. Faded short-term memories (old and unimportant) are pruned,
  never your manual notes, core facts, diaries, lasting facts or anything important. The
  first scheduled night only shows what it would prune; pruning starts the night after.
  Progress shows in a chat card, and the Memory page has a **Diary** filter. Try it first
  with `!consolidate dry` or `python -m modules.memory_consolidation --dry-run`.
  `LUMI_MEMORY_CONSOLIDATION=0` turns it off. [docs](docs/memory-consolidation.md)
- **Wake word.** With `LUMI_WAKE_WORD=1`, the mic only passes speech to her after "Hey Lumi"
  (or "Hey Lux"). Background talk starts nothing, not even a barge-in. The phrase is
  stripped from your message, her own voice never wakes her, and a "Listening…" pill shows
  the state. Works with no new package (it matches what Whisper already hears);
  openWakeWord is optional for faster wake-ups (`pip install ".[wake]"`, needs a custom
  model). Push to talk is unchanged. [docs](docs/voice.md#wake-word)
- **Call mode.** `!call` or the Call button opens a full-screen call: the mic stays open,
  barge-in and the 2.5 s continuation window work as usual, with a timer, who's speaking,
  live captions, Mute, Push to talk and a red Hang up that stops her voice at once. On a
  phone over Tailscale it's a remote control with captions for the PC's mic and speakers,
  plus push-to-talk clips. Calls end by themselves after 60 minutes. She can ring you after
  you've been idle, but only if you turn that on, and the mic never opens until you answer.
  `LUMI_CALL_MODE=0` turns it off. [docs](docs/voice.md#call-mode)
- **Live browser view.** With `LUMI_LIVE_BROWSER=1`, when she uses her browser a chat card
  shows the page live (3 fps by default) with "Lumi is controlling", and you can Take over,
  Hand back or Close. A site not on your allow list, and any form submit, asks first; typing
  into a password field is refused. Frames are never saved. [docs](docs/duet.md#live-browser-card)
- **OBS overlays.** `/overlay/avatar`, `/overlay/captions` and `/overlay/now-playing` are
  transparent pages for OBS Browser Sources: her avatar (speaking-profile aware), what she
  is saying, and what's playing. Local only, read only, optional token
  (`LUMI_OVERLAY_TOKEN`). `LUMI_OVERLAYS=0` turns them off. [setup](docs/obs-overlay.md)

## New settings

| Feature | Settings |
|---|---|
| Memory consolidation | `LUMI_MEMORY_CONSOLIDATION`, `LUMI_CONSOLIDATION_HOUR`, `LUMI_CONSOLIDATION_IDLE_MIN`, `LUMI_CONSOLIDATION_WINDOW_H`, `LUMI_CONSOLIDATION_MAX_FACTS`, `LUMI_CONSOLIDATION_PRUNE_DAYS`, `LUMI_CONSOLIDATION_PRUNE_FLOOR`, `LUMI_CONSOLIDATION_EPISODIC_CAP` |
| Wake word | `LUMI_WAKE_WORD`, `LUMI_WAKE_WORD_PHRASE`, `LUMI_WAKE_WORD_SENSITIVITY`, `LUMI_WAKE_WORD_ENGINE`, `LUMI_WAKE_ARM_S`, `LUMI_WAKE_WORD_MODEL`, `LUMI_WAKE_VOICEPRINT` (reserved) |
| Call mode | `LUMI_CALL_MODE`, `LUMI_CALL_MAX_MINUTES`, `LUMI_CALL_IDLE_TRIGGER`, `LUMI_CALL_IDLE_MIN`, `LUMI_CALL_RING_S` |
| Live browser | `LUMI_LIVE_BROWSER`, `LUMI_LIVE_BROWSER_FPS`, `LUMI_LIVE_BROWSER_MAX_SESSION_MIN`, `data/tasks/browser_domains.json` |
| OBS overlays | `LUMI_OVERLAYS`, `LUMI_OVERLAY_TOKEN`, `LUMI_OVERLAY_THOUGHTS` |

All are documented in [docs/configuration.md](docs/configuration.md) and `.env.example`.
Defaults: consolidation, call mode and overlays are on (overlays are loopback-only and read
only; a call only starts when you start it); wake word and the live browser view are off.

## Known limitations

- No telephony: call mode runs over Lumi's own web app. `CallAdapter` is the seam for
  Twilio/SIP later.
- Wake word: false triggers depend on `LUMI_WAKE_WORD_SENSITIVITY`; there's no voiceprint
  yet, so anyone in earshot can wake her. openWakeWord's pretrained models are
  non-commercial (CC BY-NC-SA); there's no pretrained "hey lumi".
- Overlays are localhost-only by default; OBS on another PC isn't supported.
- Diary and fact quality depend on your local Researcher model.

More in [docs/known-limitations.md](docs/known-limitations.md).

## Needs a check on the real PC

Real microphone (wake phrase, false triggers with the TV on, her own voice through
speakers), a live call on the desktop and on the phone over Tailscale, the browser card
against real Chromium, the three overlays added as real OBS Browser Sources with a real
Live2D model, and a first real `!consolidate dry`.

## For developers

New modules: `memory_consolidation.py`, `wake_word.py`, `call_mode.py`, `live_browser.py`,
`overlays.py`; web: `wake.js`, `call.js`/`call.css`, `live_browser_card.js`,
`memory_consolidation.css`, `web/overlay/`. New card kinds `browser` and `consolidation`;
`/api/memories` takes `type=` and `persona=`; `/api/status` has `wake`; new routes
`/api/call`, `/api/wake`, `/api/browser/live/input`, `/overlay/*`. The SDK protocol and the
Event API are unchanged. Optional extra `wake` (openWakeWord).
Screenshots: [docs/screenshots/v1.3](docs/screenshots/v1.3/README.md).

Tests: full suite on Windows (lumi env, Python 3.11): 2988 passed, 4 skipped, 0 failed
(v1.2.0: 2811 passed). The skips are optional installs (`sqlite_vec`, the Minecraft bot's
`node_modules`).
