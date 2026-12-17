# OBS overlays

Lumi can be on stream without capturing her whole screen. Three Browser Sources, each a small
transparent page: her avatar, live captions and what is playing. They are local and read only.

## Add them in OBS

In OBS: Sources, `+`, Browser. Untick "Local file", then use:

| Source | URL | Size |
|---|---|---|
| Avatar | `http://127.0.0.1:5000/overlay/avatar?persona=active` | 600 x 800 |
| Captions | `http://127.0.0.1:5000/overlay/captions?max_lines=2` | 1280 x 200 |
| Now playing | `http://127.0.0.1:5000/overlay/now-playing` | 480 x 140 |

For each source:

- Leave the custom CSS box as it is. The pages are already transparent.
- Turn **off** "Shutdown source when not visible", so the avatar doesn't reload each time you
  switch scenes. "Refresh browser when scene becomes active" is fine to turn on.
- Lumi must be running. If you start OBS first, right-click the source and choose Refresh.

## Options

- `persona=lumi`, `lux` or `active` (avatar; default `active`, follows whoever is speaking). With
  `active`, if Lux has no model of her own, Lumi's stays on screen.
- `max_lines=1..6` (captions; default 1) lines kept on screen. `hold=1800` is the pause in
  milliseconds after a line ends before the captions fade.
- Captions show the speaker's name and colour (Lumi green, Lux red, your own personas their colour).
  Tags like `[sighing]` and `*actions*` are removed, as in the OBS subtitles file.
- Her inner-thought bubble shows only with `LUMI_OVERLAY_THOUGHTS=1`.
- Now playing shows Spotify (the same state as the web player). It hides when nothing is
  loaded, and after 45 seconds of pause.

## The avatar needs a model

The avatar overlay draws the Live2D model from `data/avatars/live2d.json` (Lux:
`live2d_lux.json`) with the Cubism Core in `web\vendor`, the same setup as the web Stage. Without
them the source shows a short note saying what is missing.

## Keeping it private: the token

The overlays only answer this PC. Nothing is reachable through the tunnel or the network. To also
require a secret (for example on a shared PC), set `LUMI_OVERLAY_TOKEN=some-long-random-text` in `.env`,
restart Lumi, and add `?token=some-long-random-text` to each URL (`...overlay/captions?max_lines=2&token=...`).
A wrong or missing token shows "Overlay token invalid" in the source and the data routes return 403.

## What they can and can't see

Only the line she is speaking now (speaker and text), who is the active persona, the avatar's
face frames and the now-playing track. Never chat history, tool arguments or memories. They send
nothing back, don't count as approvers for approval cards, and don't change the chat mode, so
the dashboard and your phone work as usual while OBS is open.

`LUMI_OVERLAYS=0` turns all of it off (the URLs answer 404).

## Troubleshooting

| You see | Do this |
|---|---|
| "Overlay token invalid" | The URL's `?token=` is missing or wrong. Match `LUMI_OVERLAY_TOKEN`. |
| "Overlays only work on the PC running Lumi" | OBS is on another machine, or the URL uses the tunnel address. Use `127.0.0.1:5000`. |
| "Overlays are turned off" or a blank 404 page | `LUMI_OVERLAYS=0` is set. |
| "Lumi isn't reachable. Retrying..." | Lumi is closed or restarting. It reconnects by itself. |
| "couldn't load socket.io" | The PC is offline: run `npm install` in `web\vendor` (adds a local copy). |
| Avatar note about a missing model or Cubism Core | See "The avatar needs a model". |
| Black box instead of transparency | The source has a custom background colour or an old OBS build; update OBS and clear the CSS box. |
| No captions while she talks | Captions follow her voice playing on this PC. A reply that stays silent (voice off, backchannels) shows nothing. |

Code: `modules/overlays.py`, `web/overlay/`. See also [streamer-mode.md](streamer-mode.md).
