# Instant control and the live activity feed

## What runs with no model

A message from this PC (typed or spoken) that is nothing but one clear browser command skips the model:

- video: pause, play, go back/forward N seconds, go to a time, go to the beginning, mute/unmute, volume, speed, captions, full screen
- page: scroll up/down, refresh the page

Messages that name the video ("pause the video") work anywhere. **Bare** commands ("pause", "scroll down")
only count when you said them into the mic with Firefox in front, or within the control window of a command
that just worked (default 120 s), so "pause" in a normal conversation never grabs the browser. "stop",
"start" and "like" are never read as bare commands. Discord, the phone and stream chat never run them.

On success nothing is written or spoken (the activity trail still shows it). A failure is written and spoken.
Firefox must be connected; otherwise the message goes to the model as usual. Purchases, logins, payment forms,
password fields and anything that submits are not part of this path and still ask.

## Speed

A message that is already a complete command ends your turn after 0.35 s of silence instead of the usual
0.9-2 s, and it does not wait for her to finish speaking. Typed commands skip the speech wait entirely.
`python -m modules.latency_probe` prints the median and p95 per stage from `data/tasks/latency.jsonl`
(`LUMI_LATENCY=0` turns the log off). Measure on your own PC: the numbers depend on Firefox and the mic.

## Settings

Web: Settings -> Instant control (host only). Each change saves at once, in `data/tasks/instant_control.json`.
A value set in the environment (`.env`) wins; the page says so.

| Setting | Default | Environment |
|---|---|---|
| Run clear commands instantly | on | `LUMI_INSTANT_ACTIONS` |
| Write it in the chat (when a command works) | off | `LUMI_SILENT_SUCCESS` (the opposite: 1 = don't write) |
| Say "Done." out loud | off | `LUMI_ACKNOWLEDGE` |
| Listen for follow-ups (10-3600 s) | 120 | `LUMI_CONTROL_WINDOW_S` |
| Wait before running it (0.15-1.5 s) | 0.35 | `LUMI_COMMAND_SILENCE_S` |

How long she stays armed after "Hey Lumi" is `LUMI_WAKE_ARM_S` (docs/voice.md).

## No Agent mode button

She decides per request: a command runs directly, a question is answered, and a request that needs tools
starts the agent loop for that request (with the same approvals, kill switch and takeover as before).
`!agent_on` / `!agent_off` remain as an advanced override. Claude Code hand-offs are offered during any
agent task and always ask first.

## The activity feed (web and Island)

The web chat bar and the Island show what is really happening, from one shared feed
(`modules/runtime_state.py`, pushed as `runtime_state` and included in `/api/status`):
Listening, Transcribing, Intent recognized, Using Firefox / browser / desktop, Screen analysis, Local
inference, Planning, Awaiting approval, Speaking, Complete. Only stages that happened appear: a direct
command shows no model stage. The model shown is the one actually running, as reported by the backend.
Events carry a sequence number (stale ones are dropped), the feed clears when the backend disconnects, and
a finished run lingers a few seconds. The kill switch ends a run as Cancelled.

The Island is a compiled app: after updating, rebuild it
(`cargo build --release --manifest-path island/src-tauri/Cargo.toml`) and restart it, or it keeps showing
the old interface it was built with.
