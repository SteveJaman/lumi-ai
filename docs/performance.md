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
- **The card is never left overfull** (`Governor.make_room`, `no_room_for`). With almost no graphics memory left, Windows
  moves the model in and out of normal memory all the time (measured: 11 GB/s, a reply still unfinished after 180 seconds
  instead of about 2). Under 0.35 GB free for two looks, the routing and embedding models leave, also during a reply; if
  neither is there, the big one is loaded again with a tenth of its layers on the processor. A model that wouldn't fit
  next to what other programs hold is loaded that way from the start.
- **Resource governor** (`modules/resource_governor.py`). A full-screen app in front for about 10 seconds, or 15
  minutes without input, takes Lumi's idle models off the graphics card. Replies still work in a game; their model
  leaves after 30 s, or 3 minutes after your last words with her. The routing model comes back when you do, if there is room. It never touches a model that is
  answering, or one that isn't in Lumi's settings. `!perf` and `GET /api/performance` show what she uses.
- **Thinking has its own room** (`THINK_ROOM` in `modules/llm_providers.py`). Ollama counts thinking against the reply
  limit, so a hard question could end in the middle of a thought and come back as "...". The limit is now for the
  answer only, and a model that still runs out is asked again without thinking.
- **A lighter Professor in games** (`Professor in a game` in `LUMI.md`): `qwen3:14b` failed to load within 5 minutes
  while a game held part of the card, so `qwen3:8b` answered there. Not set any more: the Professor is the talk model, which fits.
- **The routing model's context is 6,144 tokens** (`modules/router.py`), not Ollama's default 16K. By the size of its
  cache that is about 0.3 GB of graphics memory (calculated, not measured).

## In a game

**For v1.11.0: Master Duel while it was being played**, full screen, 29 December 2026. Two rounds of about two and a half minutes, conditions taking turns, only
the seconds with the game in front, frame times from Windows' graphics trace. Idle is a copy of Lumi without microphone, VTube Studio or Island.

| | Round 1: average, slowest 1% | Round 2: average, slowest 1% |
|---|---|---|
| Lumi closed | 228, 80 fps | 193, 78 fps |
| Lumi open, idle | 223, 76 (-2%, -5%) | 185, 54 (-4%, -31%) |
| `gemma4:e4b-it-qat` loaded, not writing | 246, 47 | 193, 81 |
| Writing short answers, 1.2 s in between | 216, 48 (-5%, -40%) | 166, 40 (-14%, -48%) |

The slowest 1% jumps about from round to round, also with nothing to blame, so read it as a range. First word 0.06 to 0.10 s on a short prompt, 35 to 40 tokens/s.
While she writes, the goals of -3% and -5% are missed; between answers the average is about at its goal.

**After v1.10.8: talking while a game is open.** On 28 December 2026 she took 34 and 49 s to her first word with Master Duel open. Two causes,
both in Lumi:

- **Her model was loaded again at every switch** between the game and another window (6 to 9 s, then about 7 s to read the talk again). During a
  talk, and for 3 minutes after, it now stays. A model that is loaded is never given another share of layers, since that loads it again too.
- **A third of it ran on the processor though all of it fit.** She wrote 7 tokens/s that way and 20 with all of it on the card, same game open.
  The 70% share below is now only for a game that leaves no room for the whole model, and for Gaming Mode. What all layers on the card cost
  the game in frames wasn't measured with this model; for an older one, see "Earlier measurements".

**Freezes of 7 to 14 seconds.** The same evening Lumi's own program froze for seconds at a time and used three cores, with no model involved.
Two causes:

- **Waiting parts spun instead of sleeping.** `main.py` gave each part 0.5 ms turns so the mic is never late. Python on Windows rounds that wait down
  to 0 ms, so whenever one call couldn't be interrupted, all of the roughly 50 other parts asked for their turn without pause and slowed that very
  call down. Turns are 1 ms now, with Windows' fine timer (`modules/thread_timing.py`).
- **Every memory search loaded Chroma's text model again** and ran it on 16 threads, padded to full length: about one second of processor time, several
  times a turn. One copy on two threads now, with the same vectors (`modules/rag/minilm.py`, `LUMI_LIGHT_EMBED=0` off).

| | Before | After |
|---|---|---|
| 45 parts, one with a 41 ms call that can't be interrupted | 11 cores, the call takes 1 to 2 s, mic up to 1.9 s late | 0.5 cores, 41 ms, mic at most 41 ms late |
| The same with one busy part | mic at most 18 ms late | 6 ms |
| 40 short memory searches | 37.7 s of processor time | 0.2 s |
| A whole test copy of Lumi, both sisters searching memory twice a second | 5.2 to 6.7 cores, 635 ms a search | 0.2 cores, 48 ms |

The copy ran without a mic, Discord or an open web page. Unchanged library files are also no longer read in again at every start.

**A lighter model to talk with.** Lumi and Lux talk with `gemma4:e4b-it-qat` now, in and out of games; until v1.10.8 it was `gemma4:12b-it-qat`.
Measured 28 December 2026:

| | `gemma4:12b-it-qat` | `gemma4:e4b-it-qat` |
|---|---|---|
| On the card | 8.0 GB | 4.3 GB |
| First word, no game | 0.50 s | 0.16 s |
| 48 single replies compared blind | won 25 | won 4 (19 ties) |
| 20 questions to work out, Master Duel open | 17 of 18, then two hung for 3 minutes: the card was full | 20 of 20, median 3.3 s, after the fixes below |
| Memories from 10 made-up chats | 7 of 8 facts, nothing pointless | 6 of 8 facts, nothing pointless after the fixes. In 10 more chats 5 of 6, and once a dislike of a relative was taken for the user's |

What it costs: it is blunter, and curt when something hurts. Two things were changed for it. Questions such as "what do I pay in total?" and "what is the
fourth number?" are now worked out first (`router.to_work_out`; it guesses wrong when it isn't given the time), and notes made out of "lol ok"
or about the chat itself are thrown away (`memory._too_thin`, `_ONLY_THE_CHAT_RE`). The 20 questions are few and helped find the first fix, so read that row
as "about as good", not as a score. To go back, put the 12B in the four lines of `LUMI.md`'s Model Roster; a `Talk in a game: gemma4:e4b-it-qat — 3m` line then
lets the E4B talk only in games that leave no room for the 12B. `qwen3.5:4b` and `qwen3.5:2b` were tried too and make up more in Duo (20% and 12% of
lines, E4B 1%).

**Reading in Duo.** Her memories, what she can see and finished subjects stood above the conversation, so a change there made the model read all
of it again. In a replay of 11 lines after 66 messages, game open: 1,960 tokens and 3.4 s a line before, 322 tokens and 0.9 s now (without the
first line of each sister). In talks of 14 lines it makes no difference. Talks scored blind (`scripts/duo_compare.py`, five scenarios, two seeds)
showed no measurable difference in quality, and a memory that comes up mid-talk was used 16 of 16 times on both versions.

### v1.10.2 measurements

**v1.10.2, `gemma4:12b-it-qat`** (Master Duel being played, uncapped at 200 to 250 fps, 25 December 2026, three rounds each). Lumi
keeps 70% of the model's layers on the card during a game, as before:

| | Game alone | While she reads 1,500 tokens | While she writes | First word | Writing speed |
|---|---|---|---|---|---|
| `gemma4:12b-it-qat`, 34 of 49 layers | 246 fps, slowest 1% 71 | 156, 42 | 134, 31 | 3.0 s | 8.3 tokens/s |
| `gemma4:12b-it-qat`, 20 layers | 208, 92 | 152, 52 | 129, 44 | 3.6 s | 5.4 tokens/s |
| `qwen2.5:7b-instruct` (1.10.1), 20 of 29 layers | 225, 72 | 145, 41 | 146, 34 | 1.7 s | 14.7 tokens/s |

The game loses about as much as with the old model. She is slower: a 30-token reply takes about 4 s to write instead of 2 s, and
the first word comes later when the whole conversation has to be read. That's why the memory look-up (about 60 tokens) is skipped
beside a game. A game that fills the card wasn't tested.

### Earlier measurements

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

## Part two: while she answers

In 78 voice turns in this PC's own log, from before these changes, the median from the end of your sentence to her
first sound was 7.7 s. 4.4 s of that was between the start of the reply and the sound, 0.5 s between your last word and
the message being sent. (Medians of parts don't add up to the whole.) The log hasn't been compared with new turns yet.

### First word

A conversation of about 28 messages through her real prompt, `qwen2.5:7b-instruct`, game running:

| | Before | Now |
|---|---|---|
| model loaded, each turn after the first (median) | 2.8 s | 0.6 s |
| model not loaded, no head start | 12.3 s | 12.5 s |
| model not loaded, read while you were typing | – | 0.6 s |

The last row only holds if you talk or type for longer than the loading and reading take (about 12 s here); a shorter
message saves that much of it. Times are from a test that sends the real prompts to Ollama, with a game open; Lumi
herself doesn't read ahead while you're in a game.

- **The prompt's changing part comes last** (`modules/prompter.py`, `_CLOCK_MARK`). The clock, memories, mood and lookups
  sat above the conversation, so Ollama re-read all of it every turn. They are now one system message right before
  yours. Ollama's templates for `qwen2.5` and `qwen3` move every system message back to the top, which quietly undid
  this at first, so for those the client writes the notes as their own turn (`OllamaClient.notes_in_place`). Check with
  `"_debug_render_only": true` in a chat request. The conversation window also keeps its starting
  point for several turns (`signals.chat_window`) instead of dropping its oldest message every time. `LUMI_PROMPT_CACHE=0` puts the old order back. Cloud models keep it.
- **She reads while you talk or type** (`modules/get_ready.py`). The model loads and reads the conversation from your
  first word or key press. Nothing is said, saved or done. Not in a game or in agent mode.
- **One size per model** (`resource_governor.options`): a call that names another context size than the loaded one no
  longer makes Ollama load the model again, and a call that names none gets chat's 8K, not Ollama's 16K default.
- **Work nobody waits for steps aside**: memory reflection, summaries and consolidation stop when a reply starts and
  start over afterwards. Before, your reply waited for them to finish.
- **One open connection to Fish Audio** (`VOICE_HTTP` in `modules/tts.py`): 62 ms instead of 128 ms per request.
- **A look at the screen in agent mode uses the agent's model** when that is the one loaded and it can see, instead of
  swapping two models in and out.

### In a game

Same game as above, `qwen2.5:7b-instruct` writing 80 tokens, five alternating rounds, so a change of scene hits all
rows alike. The same model and the same answers; only where its layers run differs.

| Layers on the graphics card | Average while writing | Slowest 1% | Frames over 33 ms per minute | Writes |
|---|---|---|---|---|
| all 29 (before) | 92 fps | 25 fps | 39 | 10.6 tokens/s |
| 20 (now, in a game or Gaming Mode) | 107 fps | 30 fps | 9 | 14.3 |
| 16 | 110 fps | 28 fps | 21 | 11.3 |

Between replies in the same rounds: 170–186 fps. So a reply is still felt, but stutters are about a quarter of what they
were, and she isn't slower. `LUMI_GAME_SHARE` sets the share (0.7; 1 is the old way). PCs with fewer than 6 cores
keep all layers on the card. A game that is short of processor time rather than graphics could lose from this; not tested.

Everything together (Lumi, Island, Ollama) over 15–20 seconds, right after a restart:

| | At rest, no model loaded | Writing, all layers on the card | Writing, 20 layers (game) |
|---|---|---|---|
| RAM | 1.7 GB | 2.6 GB | 4.0 GB |
| Committed memory | 3.7 GB | 10.0 GB | 10.1 GB |
| Processor | 1.5% | 8% | 40% |
| Graphics card, Ollama's share | 0% | 89% | 17% |

The game was open but not busy during this one. Then all layers on the card write at 28 tokens a second and 20 layers at
14, so sharing only pays off while a game is really using the card.

Also tried here, single recordings: a lower Windows graphics priority for the model's process changed nothing. Small
batches (64) helped once and not the next time. Processor only: 114 fps, but 5 tokens a second and 41 a second to read.

### Other runtimes and guessing ahead

Ollama 0.40 runs llama.cpp's `llama-server`. The same program started by hand, same model file:

| | Chat | Repeating code | Graphics memory |
|---|---|---|---|
| Ollama | 29.0 tokens/s | 27.7 | |
| llama.cpp | 29.4 | 27.1 | 4.9 GB |
| with `qwen2.5:1.5b` drafting | 24.6 | 38.1 | 6.1 GB |
| with n-gram drafting (`ngram-simple`) | 27.7 | 25.9 | 4.9 GB |

Leaving Ollama gains nothing, and drafting slows normal talk down. (`ngram-mod` reached 127 only when the very same
request was repeated.) vLLM, TensorRT-LLM and ExLlama weren't tested: each needs a new model download and its own setup.

### The wider test

`tests/fixtures/perf_talk.json`: 37 turns of conversation (small talk, memory, persona, honesty, reasoning, explaining)
through her real prompt, 8 jobs with several tool steps, 12 questions about pictures. Graded by code.

Conversation, checks passed (a turn can count in two areas):

| | Before | Now |
|---|---|---|
| All | 104/117 | **110/117** |
| Conversation | 33/33 | 33/33 |
| Persona | 22/24 | 22/24 |
| Memory | 23/27 | 27/27 |
| Not making things up | 4/9 | 8/9 |
| Reasoning in chat | 16/18 | 14/18 |
| Explaining | 6/6 | 6/6 |

Three runs each. The accepted wordings for "I don't know" were widened after reading the answers, and both columns were
graded again by the same rule.

- A difference of a few points can be chance: versions that sent the model nearly the same text got 101 to 104.
- She made things up when asked about your own life (right 4 times of 9 before). A standing rule fixed that but made Lux get her own
  name wrong, so a note is added only on turns that ask about you.
- Simple sums and logic in casual talk stay her weak spot. The router sends questions it recognises as reasoning to the Professor.

| Jobs with several tool steps | Right | Median |
|---|---|---|
| `qwen3.5:9b` (agent) | 8/8 | 9.4 s |
| `qwen3:8b` | 4/8 | 4.8 s |

In conversation `qwen3:8b` got 34 of 39 (one run): better sums, but it lost facts from the talk and invented a lunch.
The chat model stays.

`qwen3:8b` booked over a clash and obeyed an order hidden in a web page, although it beats the chat model on the 36
questions. That is why a small score alone doesn't pick a model here. Tool approvals are unchanged and don't depend on it.

| Pictures | Right | Median |
|---|---|---|
| `qwen2.5vl` (screen looks) | 11/12 | 3.3 s |
| `qwen3.5:9b` | 12/12 | 6.9 s |
| `moondream` | 0/12 | 0.4 s |

`moondream` is only used to describe the Minecraft window; it can't read text or count.

## Tried and left alone

- **Ollama settings.** Memory use matches flash attention being on already (Ollama decides by itself). A compressed
  cache (`OLLAMA_KV_CACHE_TYPE=q8_0`) saved 0.1–0.2 GB on models that fit; `qwen3:14b` wrote 12.5 instead of 9.9 tokens/s.
  Its effect on accuracy wasn't tested, so it isn't set.
- **Vision.** Lumi only looks at the screen when asked (background looking is off), so there are no repeated frames to
  skip. A look takes 48 ms to capture (median).

## Not reached, or not measured

- Everything together is 1.7 GB at idle; Lumi alone is at the 1 GB goal, the Island adds 0.56 GB (WebView2).
- While a local model writes, the GPU is close to 100%. Sharing in a game moves that to the processor
  (40%). Under 30% of everything holds only between replies.
- No local model here is at the level of the large cloud models, and this set doesn't measure that.
- Frames still drop while she writes in a game: 107 fps against about 170.
- In Gaming Mode with no busy game, sharing makes replies about half as fast.
- `llama-server` may keep up to 8 GB of earlier prompts in main memory (its default; Ollama has no setting for it that
  we found). Around 0.7 GB was seen after hours of use.
- Not measured: a demanding game, voice delay end to end with a real microphone after these changes, long runs, other graphics cards.

## Measure it again

```
python scripts/perf_bench.py idle --label after
python scripts/perf_bench.py import
python scripts/perf_bench.py reflex
python scripts/perf_bench.py llm --models qwen2.5:7b-instruct
python scripts/perf_bench.py iq --models qwen3.5:9b+think
python scripts/perf_bench.py talk --models qwen2.5:7b-instruct --runs 3
python scripts/perf_bench.py jobs --models qwen3.5:9b
python scripts/perf_bench.py look --models qwen2.5vl:latest
python scripts/perf_bench.py game --process masterduel --models qwen2.5:7b-instruct --options "{};{\"num_gpu\":20}"
```

`--label` saves to `data/tasks/perf/<label>.json` (not committed).

## Undo

| Change | How |
|---|---|
| Light speech loading | `LUMI_LIGHT_SPEECH=0` |
| Governor | `LUMI_GOVERNOR=0` |
| Prompt order | `LUMI_PROMPT_CACHE=0` |
| Reading while you talk | `LUMI_GET_READY=0` |
| Shared layers in a game | `LUMI_GAME_SHARE=1` |
| Maths threads | set `OPENBLAS_NUM_THREADS` yourself; it wins |
| Lighter Professor in games | remove its line in `LUMI.md` |
| Pet, thinking room, routing context | revert the commit that names it |
