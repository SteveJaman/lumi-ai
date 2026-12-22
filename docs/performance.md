# Performance

What Lumi costs to run, what was changed to lower it, how to measure it again and how to undo each change.
Measured on 2026-12-22 on an i7-10700K (8 cores), 32 GB RAM and an RTX 2080 Ti (11 GB) at 144 Hz, with a game
running throughout.

## Before and after

Lumi, the Island and Ollama with all their child processes, idle for 30 seconds, no model loaded:

| | Before | After |
|---|---|---|
| Memory in use (resident), everything | 3,239 MB | 1,689 MB |
| of which Lumi herself | 2,543 MB | 999 MB |
| Memory reserved (private), everything | 8,606 MB | 3,662 MB |
| CPU, share of the whole PC | 3.0% | 1.3% |
| GPU | 8.9% | 1.4% |
| Loading `main.py` | 12.8 s | 5.5 s |
| Speech recorder ready | 23.1 s | 4.3 s |

Reflexes (median / 95th percentile): direct commands 0.001 / 0.007 ms, exact maths 0.08 / 0.16 ms, sorting a
message by pattern 0.04 / 0.08 ms. They were under 10 ms before too; nothing was changed there.

Resident memory counts pages shared between processes once per process, so the totals are upper bounds.

## What changed

- **Speech without torch** (`modules/speech_workers.py`). RealtimeSTT imported torch, transformers and
  scikit-learn, and each of its two worker processes loaded all of `main.py` again. Whisper needs none of that.
  The Silero voice detector now runs from the ONNX file that ships with faster-whisper. Same transcripts and the
  same 1.9 s on three test clips; the two detectors agree on 98% of frames, clean or noisy.
- **One maths thread** (`OPENBLAS_NUM_THREADS=1` in `main.py`): each extra thread reserved about 30 MB per library.
- **The desktop pet bobs in 8 steps** (`island/src/pet.css`) instead of being redrawn 144 times a second for a
  6-pixel movement: 9.0% of the GPU before, 1.1% after, in a test page.
- **Resource governor** (`modules/resource_governor.py`). A full-screen app in front for about 10 seconds, or 15
  minutes without input, takes Lumi's idle models off the graphics card. Replies still work in a game; their model
  leaves after 30 s. The routing model comes back when you do, if there is room. It never touches a model that is
  answering, or one that isn't in Lumi's settings. `!perf` and `GET /api/performance` show what she uses.
- **Thinking has its own room** (`THINK_ROOM` in `modules/llm_providers.py`). Ollama counts thinking against the reply
  limit, so a hard question could end in the middle of a thought and come back as "...". The limit is now for the
  answer only, and a model that still runs out is asked again without thinking.
- **A lighter Professor in games** (`Professor in a game` in `LUMI.md`): `qwen3:14b` failed to load within 5 minutes
  while a game held part of the card, so `qwen3:8b` answers there.
- **The routing model's context is 6,144 tokens** (`modules/router.py`), not Ollama's default 16K. By the size of its
  cache that is about 0.3 GB of graphics memory (calculated, not measured).

## In a game

Yu-Gi-Oh! Master Duel, full screen at 144 Hz, while it was being played, in recordings of about 18 seconds (22 with a
reply), taken with Lumi open, then closed, then open again. Frame times come from Windows' own graphics trace.

| | Recordings | Average | Slowest 1% of frames | Frames over 33 ms |
|---|---|---|---|---|
| Lumi closed | 2 | 139 fps (135–143) | 52 fps | 0–1 |
| Lumi open, not answering | 4 | 134 fps (129–136) | 50 fps | 0 |
| Chat model loading and writing a reply | 1 | 99 fps | 24 fps | 39 |

Open or closed is within the difference between two recordings of the same kind. A reply is felt: loading the model took
4 s and writing 330 tokens 11 s, longer than most chat replies (240 at most). Voice wasn't part of that recording. This
is one light game; a game that fills the graphics card will lose more. There is no recording from before the changes.

## Which model, and why

The graded set is 36 questions checked by code (`tests/fixtures/perf_iq.json`). It is small: one question is 3 points.

| Model | Right | Median answer | Writes | On the card (8K) |
|---|---|---|---|---|
| `qwen2.5:7b-instruct` (chat, research) | 29/36 | 0.9 s | 31 tokens/s | 5.1 GB |
| `qwen3:8b` | 33/36 | 1.6 s | 27 | 6.3 GB |
| `qwen3.5:9b` (agent) | 33/36 | 2.8 s | 26 | 5.9 GB |
| `qwen3.5:9b`, thinking | 35/36 | 34 s | 26 | 5.9 GB |

The 15 maths and logic questions again, with Lumi's own prompt:

| Model | Right | Median |
|---|---|---|
| `qwen3:14b`, thinking inside a 240-token limit (as before) | 2 of the 3 asked, 1 empty | 24 s |
| `qwen3:14b`, with room to think (now) | 15/15 | 32 s |
| `qwen3:8b`, with room to think (now, in games) | 14/15 | 15 s |

- **Chat stays on `qwen2.5:7b-instruct`.** `qwen3:8b` scores higher, but with Lumi's prompt it made up things she did
  and spoke her delivery tags aloud.
- **`qwen3.5:9b` without thinking is not used for hard questions**: with her prompt it rushed and got most wrong. With
  thinking it once used 1,400 tokens and never answered.

## Tried and left alone

- **Ollama settings.** Memory use matches flash attention being on already (Ollama decides by itself). A compressed
  cache (`OLLAMA_KV_CACHE_TYPE=q8_0`) saved 0.1–0.2 GB on models that fit; `qwen3:14b` wrote 12.5 instead of 9.9 tokens/s.
  Its effect on accuracy wasn't tested, so it isn't set.
- **Vision.** Lumi only looks at the screen when asked (background looking is off), so there are no repeated frames to
  skip. A look takes 48 ms to capture (median).
- **Order of the chat prompt.** The clock and recalled memories come before the conversation, so Ollama reads the
  conversation again each turn (700–870 tokens/s here). Moving them would be faster but changes what the model sees.

## Not reached, or not measured

- Everything together is 1.7 GB at idle; Lumi alone is at the 1 GB goal, the Island adds 0.56 GB (WebView2).
- While a local model writes, the GPU is close to 100%. Under 30% holds only between replies.
- No local model here is at the level of the large cloud models, and this set doesn't measure that.
- Not measured: a demanding game, voice delay end to end with a real microphone, long runs.

## Measure it again

```
python scripts/perf_bench.py idle --label after
python scripts/perf_bench.py import
python scripts/perf_bench.py reflex
python scripts/perf_bench.py llm --models qwen2.5:7b-instruct
python scripts/perf_bench.py iq --models qwen3.5:9b+think
```

`--label` saves to `data/tasks/perf/<label>.json` (not committed).

## Undo

| Change | How |
|---|---|
| Light speech loading | `LUMI_LIGHT_SPEECH=0` |
| Governor | `LUMI_GOVERNOR=0` |
| Maths threads | set `OPENBLAS_NUM_THREADS` yourself; it wins |
| Lighter Professor in games | remove its line in `LUMI.md` |
| Pet, thinking room, routing context | revert the commit that names it |
