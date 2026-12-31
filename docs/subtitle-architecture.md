# Live subtitles: how they work (v1.10.6)

Subtitles for what plays on this PC, in eight languages (English, Japanese, Vietnamese, Chinese, Korean, Spanish, French,
German), translated into any of them. Everything runs on the processor; nothing that is heard leaves the PC.
Which models were tried and why these were chosen: [subtitle-model-comparison.md](subtitle-model-comparison.md).
Every number: [subtitle-benchmarks-1.10.6.md](subtitle-benchmarks-1.10.6.md).

## The path of a sentence

```
this PC's sound, without Lumi's own process     modules/app_audio.py       Windows process loopback, 16 kHz
  -> louder than silence?                        live_translate.Segmenter   costs nothing while it is quiet
  -> speech? (Silero VAD)                        in steps, so nothing is heard twice; music and noise stop here
  -> which language? (Whisper base)              at 2 s of speech, then ever less often; or at once when a phrase sounds odd
  -> who? (CAM++)                                a voice print per phrase; cut where the voice changes
  -> words                                       one of two models, never both working on the same phrase
       SenseVoice      English Japanese Chinese Korean      hears the growing phrase again and again
       Nemotron 3.5    Vietnamese Spanish French German     a streaming model: every piece of sound once
  -> translation (Hy-MT3 1.8B in Ollama)          the earlier lines stay in its cache, so only the new one is read
  -> the page                                    translate_line {id, voice, lang, text, out, done, unsure}
```

A line has one `id` for its life. The page updates that line's own element, so nothing flickers and nothing appears twice.

## Which language

- The first answer needs 1.8 s of speech at 70% certainty. After that a change needs 6 s, or one phrase of at least 2.5 s
  that already *sounded* wrong and that the language model is at least 85% sure of. One foreign word changes nothing.
- "Sounded wrong": the quick model answers in another language, or one line mixes two scripts. It knows four languages and
  forces everything else into them, so Vietnamese first showed up as Chinese nonsense. Such a phrase is asked about alone, heard
  again by the right model, and the wrong line is taken away.
- The Vietnamese/Spanish/French/German model writes whatever it hears in the language it was told and gives nothing away.
  While it works, the language is asked about every six seconds or so.
- A language that isn't in the list is named ("This sounds like Italian, which Lumi can't subtitle yet"), never guessed at.

## Collabs: who is speaking

CAM++ (`3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx`, 28 MB, on the processor) makes a voice print of each
phrase (`live_translate.Speakers`). Without that file, or if it won't load, subtitles work as they did before, unlabelled.

- Voices are numbered as they are first heard (at least 1.5 s of speech, at most twelve, or the number you set under People talking; your corrections in the settings can merge or remove a voice, or move one of the last lines to another or a new one). Labels show once there are two: a
  colour and "Speaker 1", or a name you give in the settings. Names last until the subtitles stop.
- Each voice keeps its own language and its own language checks, so a change of speaker changes language at once. A new
  voice starts in the previous one's language until it has been asked about (1.8 s, 70% certainty). A fixed
  **Spoken language** applies to everyone.
- Without a pause: from 3 s into a phrase, its last 1.5 s are compared with what came before every half second. When they
  are two people, the phrase is cut where the two sides differ most. A known voice also gets its language while it talks.
- Two voices at once are not separated. A print that lies between voices marks the line unsure, teaches nothing and
  switches no language.
- Voice prints stay in memory. They are never written, sent or put in a transcript, and go when the subtitles stop.
- Same 0.55 and new 0.45 were set on one hololive collab (50 phrases) and one solo chat stream; change 0.3 only on made-up prints. On real streams one voice and two voices often score alike, so labels can be wrong: the collab gave four main voices offline and only two in a live run, and nobody checked line by line who spoke.

### Better speaker labels (optional)

**Better speaker labels** (off by default) has NVIDIA's Nemotron 3 streaming diarization name who spoke each line, up to eight
voices. It is installed by hand, so the switch shows only where it is: `LUMI_TRACKER_DIR` (default `C:/lumi-venvs`) holds
`diar/` (a Python environment with torch for CUDA and a `transformers` that has this model) and `models/diar/` (the model files,
licence [OpenMDW-1.1](https://openmdw.ai/license/1-1/)). Nothing is downloaded by Lumi.

- It runs as a child process (`modules/subtitle_tracker_worker.py`), offline, fed the same sound through a pipe; nothing is written.
- Lines appear as fast as before, unnamed; the name follows when the tracker has been through that stretch (about a second).
- CAM++ still cuts phrases and chooses each voice's language. After a restart of the tracker, its prints give a voice its old name.
- It takes about 0.4 GB of graphics memory (measured once on an RTX 2080 Ti; ready in 9 s, names 0.6 to 1.2 s after the sound).
- In a game, with under 1 GB of graphics memory free, or if it fails, crashes or can't keep up, the labels are CAM++'s as
  before; the lines on screen are renumbered to match. 3 minutes without speech: the process ends until someone talks.
- A failure is printed once and not retried until the subtitles restart or you switch it off and on.

## Modes

| Mode | What you see |
|---|---|
| Automatic | Nothing while a language you understand is spoken; subtitles when another one starts. The button says which language and "not needed" |
| Always on | Every line, translated unless you understand it |
| Original | What was said, in its own language. The translator isn't loaded |
| Translated / Bilingual | The translation alone, or with the original under it |
| Off | Nothing is captured and nothing is loaded |

Mode, languages, what to listen to and what to keep are in `data/tasks/subtitles.json`; size, darkness and place are kept by
each browser. Subtitles stand below or above the picture, never on it: YouTube's and Twitch's rules don't allow anything over their
players. The sites' own full-screen button shows their player alone; Lumi's Full screen keeps the subtitles.

## More exact, on the graphics card

**Hear more exactly** (off by default) hears every finished line once more with Whisper large-v3-turbo, the model of v1.10.5, which makes about half the
mistakes. The growing line still comes from the processor. It takes 1.6 GB of graphics memory, only when that much is free beside Lumi's
own model; otherwise the line stays as it was. During games it is unloaded. The switch shows only where that model is already on the PC.

## Staying out of the way

- In Gaming Mode or a full-screen game: fewer threads, whole phrases instead of growing ones, translation on the processor even if
  you chose the graphics card. The button says "light". They are never switched off without saying so.
- When translation falls behind, lines that are too old are shown in the original, and the button says "Catching up". There is no
  growing queue.
- 3 minutes without speech: the speech model leaves memory. 20 minutes: they stop, and say so. The video ends: they stop.
- One translator in Ollama of its own (`lumi-subtitles`, `num_gpu 0`), so Lumi's talk model is never pushed off the card.
- No extra Python process, except the optional speaker tracker above.

## What the words can't do

- They are other people's words. `modules/live_translate.py` hands them to the page and to nothing else: not to the chat, tools,
  agents, PC control or memory. The one exception is Watch together, which you switch on, and which you allow to read subtitles separately.
- No transcript unless you turn on **Keep a transcript** (a text file a day in `data/tasks/subtitles/`, with a delete button).
- Lumi's and Lux's voices are left out by leaving out Lumi's own process. Where Windows can't do that (before Windows 10 2004),
  listening pauses while they talk. "Also subtitle Lumi and Lux" turns that off.
- **Listen to** can be one program, such as your browser, so a call in Discord isn't heard. A call has other people in it: ask them first.
- The page is `/api/translate`: this PC only, signed in, with the CSRF token. It isn't reachable from the phone address.

## Watch together (`modules/watch_together.py`)

Off by default. Lumi, Lux or both know the title and, if you allow it, the last two minutes of subtitles. They speak when there is a
reason: it starts or ends, a line people react to (laughter, "no way", やばい, trời ơi), or a lot was said since their last remark,
and then only in a pause. A finished line wakes the module and a one-shot timer waits for the pause; nothing polls.

The model call has no tools and runs on this PC only. The words stand in a `<video>` block they can't close. Remarks and answers carry
`source: "watch"`, which `modules/company.py` keeps from every tool, the memory reflection, the diary and what the sisters keep about
themselves. **Remember this** is the only way into memory: one sentence made by code (what, by whom, when), on your click.
They hear and don't see the video, and are told not to claim otherwise.

## Setting up

**Set up subtitles** in the settings downloads up to 2.4 GB once, after you press Download: the speech and voice models to
`~/.cache/lumi-subtitles` (fixed versions, checked against their SHA-256) and the translator into Ollama.

`LUMI_TRANSLATE=0` and `LUMI_WATCH_TOGETHER=0` turn the parts off. `LUMI_SUBTITLE_MODELS` moves the folder,
`LUMI_TRANSLATE_MODEL` names another Ollama model.

## Measuring

`python scripts/subtitle_bench.py <folder>` plays recorded clips into the real engine at real speed. `--set held` is for the final
check only: never tune on it.
