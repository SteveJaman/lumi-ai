# Voice

How Lumi listens and talks.

## Call mode

Call mode is a call-style voice session. The mic stays open (no hold-to-talk), barge-in works, and a
full-screen call panel in the web app shows the timer, who is speaking, live captions, mute, hang up and a
push-to-talk fallback. Code: `modules/call_mode.py`, `web/call.js`, `web/call.css`.

**Start it:** the **Call** chip in the web chat bar, or `!call` (host only). **End it:** Hang up, `!call end`,
or say "hang up" / "end the call" on its own.

**What the call does**
- Continuous listening. Starting a call turns the PC mic on. Hanging up puts it back how it was (a mic you had
  muted with the `\` hotkey is muted again).
- Barge-in follows `modules/duplex.py` unchanged: sustained speech stops her, "wait" or "stop" stops her at
  once, a "yeah" does not, and talking again within 2.5 s of your last words continues your turn.
- Hang up flushes her speech (playback, queued lines and the reply being written) and sends an explicit
  `call_ended` socket event to every open tab.
- Mute stops the mic from being heard or delivered. The call stays up. A sentence cut off mid-way by mute is
  not sent.
- A call hangs up by itself after `LUMI_CALL_MAX_MINUTES` (60) and says so in the chat.
- Esc in the panel minimises it to a red "On call" pill. It never hangs up.

**Where the audio really flows**
- On the PC: the call is the PC's mic (MicInput) and the PC's speakers (TTS). Open the panel on the PC and it
  works end to end. With a Live2D model set up, the panel shows it; otherwise it shows her portrait with a
  speaking ring.
- On a phone over Tailscale: the panel is a **remote control plus captions**. The PC's mic and speakers still
  carry the call. Her voice also plays in the phone tab when "Hear her here" is on (the same `tts_audio`
  push as the chat's Voice button). The phone's own mic goes in as **push-to-talk clips**: hold the button, or
  tap once to start and again to send; the clip goes to `/api/voice_message`. The web app does not stream the
  phone's mic continuously, so hands-free listening is the PC's mic only.
- Starting a call from the phone opens the PC's mic. The phone must be signed in, and the remote allowlist
  covers only `GET` and `POST /api/call`.

**Incoming call (opt-in).** With `LUMI_CALL_IDLE_TRIGGER=1`, after `LUMI_CALL_IDLE_MIN` minutes with no
keyboard or mouse input she rings once per idle stretch: the panel opens with Answer and Decline. It never
opens the mic by itself. Nothing rings in Gaming Mode, Do Not Disturb, or while she is talking. An unanswered
ring ends as a missed call after `LUMI_CALL_RING_S`.

**Interfaces.** `GET /api/call` (state), `POST /api/call {action}` with `start`, `accept`, `decline`, `end`,
`mute`, `unmute`, `interrupt` (login + CSRF; phone allowed). Socket: send `call_join`, `call_start`,
`call_end`, `call_accept`, `call_decline`, `call_mute {muted}`; receive `call_state` and `call_ended` (only
tabs that joined the `call` room).

**Telephony is out of scope.** `CallAdapter` (start, end, send_audio, on_audio) is the seam. Only
`LocalAdapter` exists, and it does nothing because audio already flows through MicInput and TTS. A Twilio or
SIP adapter can implement it later without changing call-mode code.

`LUMI_CALL_MODE=0` turns call mode off: the routes answer 404 and the Call chip is hidden.
