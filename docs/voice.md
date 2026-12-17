# Voice

Lumi listens through the local mic (RealtimeSTT with Whisper tiny on the CPU), speaks through
Fish Audio, and lets you talk over her (barge-in, see `modules/duplex.py`). This page covers the
voice features added in v1.3. Push to talk in the web app is unchanged by all of them.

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
