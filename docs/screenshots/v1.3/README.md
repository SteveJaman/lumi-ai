# v1.3 screenshots

Retaken in December 2026 with the Lumi and Lux Alt Rig models: the real web server with stubbed
signals, TTS, mic, media and browser frames, and sample chats and diary entries, in headless
Chromium at 2x. Desktop shots are 1280 px wide, phone shots 390 px.

| File | Shows | Milestone |
|---|---|---|
| [v1.3-consolidation-card.png](v1.3-consolidation-card.png) | Memory consolidation cards in chat (1280 px): Lumi's and Lux's done cards with their diary entries open | M1 |
| [v1.3-consolidation-card-mobile.png](v1.3-consolidation-card-mobile.png) | The same cards at 390 px | M1 |
| [v1.3-diary-entry.png](v1.3-diary-entry.png) | Memory page, "Diary (both sisters)" filter: Lumi's and Lux's entries with persona chips | M1 |
| [v1.3-wake-listening-state.png](v1.3-wake-listening-state.png) | The "Listening… (Lumi)" pill after "Hey Lumi" (1280 px) | M2 |
| [v1.3-wake-listening-state-mobile.png](v1.3-wake-listening-state-mobile.png) | The same on a 390 px phone | M2 |
| [v1.3-wake-sequence.png](v1.3-wake-sequence.png) | Waiting → listening → waiting again, three frames | M2 |
| [v1.3-call-panel-desktop.png](v1.3-call-panel-desktop.png) | Call panel at 1280×800: timer, speaking ring, live captions, Mute, Push to talk, Hang up | M3 |
| [v1.3-call-panel-mobile.png](v1.3-call-panel-mobile.png) | The same panel at 390 px | M3 |
| [v1.3-live-browser.png](v1.3-live-browser.png) | The browser card in chat (1280 px): address bar, live frame, "Lumi is controlling · Clicking", Take over and Close | M4 |
| [v1.3-live-browser-mobile.png](v1.3-live-browser-mobile.png) | The same card at 390 px | M4 |
| [v1.3-overlay-avatar.png](v1.3-overlay-avatar.png) | Avatar source (600×800), transparent over a checkerboard: Lumi's real Live2D model driven by the `avatar_frame` stream | M5 |
| [v1.3-overlay-captions.png](v1.3-overlay-captions.png) | Captions source, two lines, Lumi and Lux speaker chips | M5 |
| [v1.3-overlay-nowplaying.png](v1.3-overlay-nowplaying.png) | Now-playing card: art, title, artist, progress | M5 |
| [v1.3-overlay-token-error.png](v1.3-overlay-token-error.png) | Wrong token: the visible "Overlay token invalid" panel | M5 |

Not shown here, because they need real hardware: a real microphone for the wake word, a live
call on a phone over Tailscale, Lumi's own Chromium in the browser card,
and OBS itself. These are manual checks (see the release notes).
