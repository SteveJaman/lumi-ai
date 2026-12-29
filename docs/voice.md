# Voice

Lumi listens through the local mic (RealtimeSTT with Whisper on the CPU), speaks through
Fish Audio, and lets you talk over her (barge-in, see `modules/duplex.py`). This page covers the
voice features added in v1.3. Push to talk in the web app is unchanged by all of them.

## Speech recognition model

`LUMI_STT_MODEL` picks the Whisper model that writes down your finished sentence: `tiny.en`, `base.en`,
`small.en` or `small`. Not set: `base.en` when it's on the PC already, else `tiny.en`; nothing is downloaded for it. Anything else falls back to `tiny.en` with a warning. Live partial words and the stop-word check
stay on `tiny.en`. Restart Lumi after changing it.

Word error rate on synthetic voices, CPU (lower is better), and the typical delay:

| Model | Clean | Noise | Far | Accented | Delay (median) |
|---|---|---|---|---|---|
| `tiny.en` | 2.7% | 8.5% | 17.3% | 89% | 0.32 s |
| `base.en` | 3.6% | 6.4% | 11.8% | 75% | 0.57 s |
| `small` | 3.6% | 5.5% | 7.0% | 23% | 1.85 s |

`small.en` was not measured. "Accented" is Japanese Windows voices reading English, which is an extreme case. No real
voice or microphone was used. A second, small test (10 clips, four voices, names given as Lumi gives them): `tiny.en` got 2.7% of
words wrong over clean, noisy, quiet and fast speech, `base.en` 0.4%, for 0.36 s more.

## Talking over her

Headphones work best. On speakers the mic hears her too, and one recording can hold the end of her line and then your
words. Her words are cut from the front (`duplex.without_her`) and yours are sent. Her line alone shouldn't stop her
(it still does now and then, see below), and neither does a "Yeah". Stopping a reply ends the whole reply and any Duo line that would have followed.

Tested with synthetic voices through the real mic path, recogniser and echo guard. Nothing was played aloud and nobody
listened. With no echo and with moderate echo, all six situations tried came out right. "Wait, stop" cut her off after
0.74 s without echo and 2.1 s with it. A whole sentence cut her off after about 1.5 to 1.75 s.

### A short "wait" under loud speakers

Her voice can bury a short word, so the recogniser never hears it. While she plays, her own playback is fitted to the
last 2 s of the mic (delay and room) and subtracted, four times a second (`duplex.EchoCanceller`). Only if a voice is left
over does the small Whisper model that is already loaded listen to it, and only "wait", "stop", "hold on", "hang on" and
"shut up" stop her. Your message then starts at that word. Headphones, a muted mic and an unarmed wake word skip all of
this, and other speech goes the usual way. `LUMI_ECHO_CANCEL=0` turns it off.

Tested in a simulated room (delay, reverb, slight speaker distortion) with computer voices; no real speaker, microphone or
person. Twenty tries a level: "wait", "stop", "wait, stop" and "hold on" from five voices. "Before" counts only the tries
where her own echo hadn't already stopped her.

| Her echo, against your voice | Heard before | Heard now | Typical time to stop now (longest) |
|---|---|---|---|
| 12% | 9 of 17 | 17 of 20 | 1.2 s (2.1 s) |
| 25% | 7 of 14 | 18 of 20 | 1.1 s (2.4 s) |
| 40% | 4 of 12 | 20 of 20 | 1.2 s (2.2 s) |
| 60% | 7 of 14 | 20 of 20 | 1.1 s (2.6 s) |

With nobody talking over her, her own echo stopped her 5 times in 9.4 minutes, down from 17 in 8.7. None of the 5 came
from the new check.

Limits:

* Her own echo can still stop her now and then on speakers. Headphones avoid it.
* While the check listens to a leftover voice, live transcription is about a quarter of a second slower.
* The check needs about a second of her talking before it can start.
* "Hold on" is the weakest: 15 of 20, because the small recogniser mishears it ("Cool done").
* A thought spoken in two halves can still arrive as two messages.
* Her words are removed by matching text, so a badly misheard recording may keep some of hers or lose some of yours.

## Testing it with your own voice

`python scripts/mic_guide.py --her <clip of her voice>.wav` takes you through seven steps in about six minutes: the room, six
sentences, whispering, music, thinking out loud, her voice alone on your speakers, and saying "stop" over her. It uses her own
speech models, echo canceller and stop rule. Close Lumi first. Recordings and a summary stay in `Documents\Lumi mic test`.

## Wake word

Off by default. Set `LUMI_WAKE_WORD=1` and the mic only passes speech to Lumi while she is
armed. Say "Hey Lumi" (or "Hey Lux") to arm her. Background talk is dropped before it reaches
the model, and it starts no speculative draft, backchannel or barge-in.

How it behaves:

* **Arm window.** After the wake word she listens for `LUMI_WAKE_ARM_S` (8) seconds. The window
  moves out while you keep talking and stays open while she is thinking or speaking, so a
  conversation does not need the word every turn.
* **Phrase stripped.** "Hey Lumi, what's the time" reaches her as "what's the time". The phrase
  alone ("Hey Lumi") just arms her; ask in the next breath.
* **Who answers.** "Hey Lux" goes to Lux when she is in the chat (Duo or Lux mode); in Lumi
  mode it goes to Lumi. In Duo the message is delivered as "Lux, ..." so the normal Duo
  name routing picks who answers.
* **No barge-in from the wake word.** A detection only arms. Talking over her while you are
  not armed does not stop her. Once armed, the normal duplex rules apply.
* **No arming from her own voice.** While she plays, an audio detection counts only when the
  mic is clearly louder than her echo (`EchoGuard`). A transcript that is just something she
  said in the last 30 seconds never arms her.
* **Status.** `/api/status` has `wake: {enabled, engine, state, persona, error}`. `state` is
  `off`, `waiting`, `listening` or `unavailable`. Changes are pushed as the socket event
  `wake_state`. The web chat shows a pill in the status row: "Say 'Hey Lumi'", "Listening...
  (Lumi)", or "Wake word unavailable" with the reason under it. The pill is a button (Enter or
  Space shows what it means) and is 44 px tall on phones.
* **In a call** (`!call`, call mode below) the wake word does not gate: the mic is open for the whole call.
* **Mic muted or paused** (the `\` hotkey, or you are in her Discord channel): nothing is heard,
  as before.

### Engines

`LUMI_WAKE_WORD_ENGINE` is `auto` (default), `openwakeword` or `transcript`.

| Engine | Needs | How it hears | Cost |
|---|---|---|---|
| `transcript` | nothing new | Matches the phrase at the start of what Whisper already transcribed. Fuzzy: "hi loomy", "hey lumie", "okay lux" count; "I told her hey lumi" does not. | No extra CPU or RAM. Arms after you finish the sentence (the end-of-turn silence), not at the first word. |
| `openwakeword` | `pip install ".[wake]"` | Scores 80 ms audio frames with a small ONNX model. Arms within about a quarter second. | About 1-3 % of one CPU core and roughly 50-100 MB RAM. Never uses the GPU or Ollama. |
| `auto` | | openWakeWord if it loads, else `transcript`. | |

openWakeWord has no pretrained "hey lumi". Either train or get a model and point
`LUMI_WAKE_WORD_MODEL` at its `.onnx` (or `.tflite`) file, or use `transcript`. With no custom
model, `auto` uses `transcript`. With `LUMI_WAKE_WORD_ENGINE=openwakeword` and the engine
missing, the state is `unavailable` with the reason shown and voice from the mic stays blocked
until you fix it or switch to `auto`. Push to talk still works.

Licences: openWakeWord's code is Apache-2.0. Its pretrained models are CC BY-NC-SA 4.0
(non-commercial). A model you train yourself is yours. Porcupine is not used (licensing).

### Setting up a custom openWakeWord model

1. `pip install ".[wake]"` in the `lumi` env.
2. Download the shared feature models once:
   `python -c "import openwakeword; openwakeword.utils.download_models()"`.
3. Train "hey lumi" with the openWakeWord training notebook (synthetic speech, a few
   minutes on a free GPU) and save the `.onnx` file.
4. Set `LUMI_WAKE_WORD_MODEL=C:/path/hey_lumi.onnx`, `LUMI_WAKE_WORD=1`. A file name with
   "lux" in it arms Lux; anything else arms Lumi.
5. Restart Lumi. The pill should read "Say 'Hey Lumi'".

### Tuning false triggers

`LUMI_WAKE_WORD_SENSITIVITY` is 0 to 1 (default 0.5). Higher hears more and mistakes more.

* openWakeWord: the score threshold is `0.9 - 0.8 * sensitivity` (0.5 gives 0.5).
* transcript: how close a heard name has to sound. 0.5 accepts "loomy" and "lumie" but not
  "look" or "lemon". Above 0.9 the ending check is dropped.

If she wakes to the TV, lower it by 0.1. If she misses you, raise it by 0.1, or use a closer
mic. Look at the log hub's `wake` category: it lists each arming, and each detection ignored
as her own playback.

### Not in 1.3

`LUMI_WAKE_VOICEPRINT` is reserved. There is no speaker check in the repo and none was added:
anyone in the room can wake her. Follow-up work.

The real-mic behaviour is manual to check on the PC (see known limitations).

## Mic switch and audio mixer

On this PC the web app has a mic button in the sidebar (every page) and in the chat bar, and Lumi Island has one in its header (compact and open). Muted means Lumi hears
nothing; a sentence cut off by muting isn't sent. It's the same switch as the `\` hotkey, and during a call it is
the call's mute. **Mixer** in the chat bar sets how loud Lumi, Lux and songs are on this PC's speakers (heard at
once, even mid-sentence), her voice in this tab while Voice is on, and each app that has sound open. App levels
are the Windows mixer's own and only change when you move them. Discord keeps its own volume.

Code: `modules/audio_mixer.py`, `web/audio_mixer.js`; levels in `data/tasks/audio_mixer.json`;
`GET/POST /api/audio` is host only (login, same origin, CSRF). `LUMI_AUDIO_MIXER=0` turns it off.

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
- Starting or answering a call opens the PC's mic, so by default only the PC can do it; the phone can
  end, mute and follow a call. Set `LUMI_CALL_REMOTE_START=1` to let a signed-in phone start or answer one
  too. The remote allowlist covers only `GET` and `POST /api/call`.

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

## Fish Audio cues

Measured on 88 clips of her voice with Fish Audio's free model. Only cues that make a sound did anything measurable:
`[laughing]` added 1.1 s and `[sighing]` 0.7 s. Whispering, soft, shouting, sad, excited, sarcastic and free-form cues
made no measurable difference. No cue was read out loud. The free model only allows speed 1.0. No voice code was changed
as a result. Other models and voices were not tested.

## Which microphone

She listens on the system's default microphone. To pin one, set `LUMI_MIC_DEVICE` in `.env` to its number or a part of its name
(`LUMI_MIC_DEVICE=Focusrite`).

## How long a turn takes

Each turn writes one line of times (never words) to `data/tasks/latency.jsonl`, in seconds after the end of your speech: `stt_done`, `turn_start`,
`prompt_ready`, `first_token`, `first_clause`, `tts_first_audio`, `audible`. A stop has its own line. For medians and 95th percentiles:

    python -m modules.latency_probe model
    python -m modules.latency_probe interrupt

`LUMI_LATENCY=0` turns it off.

Your finished sentence is written out 0.2 s after you go quiet, while she still waits to see whether you're done; if you go on, that version is
thrown away. `LUMI_EARLY_TRANSCRIPT=0` waits until the end instead. Measured on 16 synthetic sentences with the real recorder and no other load
from Lumi: 0.60 s from the end of the wait to the text before, 0.03 s now (slowest 0.30), the same words.

`python scripts/voice_delay.py --code . --out delays.json` measures the next part, from the text in the chat to the first piece for the voice, on a
made-up talk of 24 turns: 0.26 s (95% within 0.93) with the sorting model loaded, 0.52 s (1.20) before.
