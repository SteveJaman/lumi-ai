# v1.3 screenshots

Taken with headless Chromium at 2x from the real `web/` code. Desktop shots are 1280 px wide,
phone shots 390 px. How each was made: M3 (call mode) and M5 (overlays) booted the real web
server with stubbed signals, TTS, mic and media; M1, M2 and M4 used a harness page that loads
the real `web/` JS and CSS with a mocked socket (M1 also ran a real consolidation on a
temporary Chroma with the model mocked). Browser consoles were clean apart from missing
optional vendor files in the sandbox.

| File | Shows | Milestone |
|---|---|---|
| [v1.3-consolidation-card.png](v1.3-consolidation-card.png) | Memory consolidation cards in chat (1280 px): a dry run with the diary open, then Lumi's and Lux's done cards | M1 |
| [v1.3-consolidation-card-mobile.png](v1.3-consolidation-card-mobile.png) | The same cards at 390 px | M1 |
| [v1.3-diary-entry.png](v1.3-diary-entry.png) | Memory page, "Diary (both sisters)" filter: Lumi's and Lux's entries with persona chips | M1 |
| [v1.3-wake-listening-state.png](v1.3-wake-listening-state.png) | The "Listening… (Lumi)" pill after "Hey Lumi" (1280 px) | M2 |
| [v1.3-wake-listening-state-mobile.png](v1.3-wake-listening-state-mobile.png) | The same on a 390 px phone | M2 |
| [v1.3-wake-sequence.png](v1.3-wake-sequence.png) | Waiting → listening → waiting again, three frames | M2 |
| [v1.3-call-panel-desktop.png](v1.3-call-panel-desktop.png) | Call panel at 1280×800: timer, speaking ring, live captions, Mute, Push to talk, Hang up | M3 |
| [v1.3-call-panel-mobile.png](v1.3-call-panel-mobile.png) | The same panel at 390 px | M3 |
| [v1.3-live-browser.png](v1.3-live-browser.png) | The browser card in chat (1280 px): address bar, live frame, "Lumi is controlling · Clicking", Take over and Close | M4 |
| [v1.3-live-browser-mobile.png](v1.3-live-browser-mobile.png) | The same card at 390 px | M4 |
| [v1.3-overlay-avatar.png](v1.3-overlay-avatar.png) | Avatar source (600×800), transparent over a checkerboard; a stand-in sprite driven by the real `avatar_frame` stream (Live2D Core can't load in the build sandbox) | M5 |
| [v1.3-overlay-captions.png](v1.3-overlay-captions.png) | Captions source, two lines, Lumi and Lux speaker chips | M5 |
| [v1.3-overlay-nowplaying.png](v1.3-overlay-nowplaying.png) | Now-playing card: art, title, artist, progress | M5 |
| [v1.3-overlay-token-error.png](v1.3-overlay-token-error.png) | Wrong token: the visible "Overlay token invalid" panel | M5 |

Not shown here, because they need real hardware: a real microphone for the wake word, a live
call on a phone over Tailscale, real Chromium in the browser card, a real Live2D model in the
avatar overlay, and OBS itself. These are manual checks (see the release notes).
