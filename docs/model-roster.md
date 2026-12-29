# Model roster: a model per chat message

Chat mode used to answer everything with one model. Now `modules/router.py` sorts each
message into a category, and the model for that category answers it. Models and
`keep_alive` come from `## Model Roster` in `LUMI.md`. Agent mode is separate and keeps
its `## Model` tiers.

| Category | Role | Model | keep_alive |
|---|---|---|---|
| CASUAL | Mouth | `gemma4:e4b-it-qat`, thinking off (4.3 GB in VRAM). Until it's downloaded, `gemma4:12b-it-qat` if you have it, else `qwen2.5:7b-instruct` | 10m |
| (Duo) | Duo | the same model, so going from your answer to their talk loads nothing. Without either, `qwen3:8b` | 10m |
| RESEARCH | Researcher | the same model. Without either, `qwen2.5:7b-instruct` | 10m |
| REASONING | Professor | the same model, which works the question out quietly first. Without either, `qwen3:14b` with thinking on | 10m |
| REASONING in a full-screen game | Professor in a game | not set: the Professor fits beside most games. Meant for a bigger one | |
| Talking in a game that leaves no room for the Mouth | Talk in a game | not set, for the same reason. With a bigger Mouth, `- Talk in a game: gemma4:e4b-it-qat — 3m` | |
| CODE_LIGHT | Coder | `qwen2.5-coder:7b` | 5m |
| CODE_HEAVY | Claude Code | offered with your approval; if you decline, the Coder answers | |
| (sorting) | Classifier | `qwen2.5:1.5b-instruct`, always loaded | -1 |

`ollama pull gemma4:e4b-it-qat` (6.1 GB download) switches the first four over; nothing else has to be set. For better talk and more
waiting, put `gemma4:12b-it-qat` (7.2 GB download, a card with 10 GB or more) in those four lines of `LUMI.md` instead
([what differs](performance.md)). With either, chat and Duo use a much
shorter prompt ([intelligence-architecture.md](intelligence-architecture.md)).

## Sorting a message

1. **Patterns, no model call.** Greetings and small talk are CASUAL. "Write a Python
   script", "bash alias" and "in python" are CODE_LIGHT. "Prove…" and "step by step" are
   REASONING, and so are questions with one right answer to work out: sums, dates, odds, riddles, what a line of code prints
   (`router.to_work_out`). "Refactor the whole app" is CODE_HEAVY. Anything `live_knowledge` sees as
   recent ("who won last night", "latest on…") is RESEARCH.
2. **The classifier** sorts the rest within 200 ms (usually about 60 ms). It's loaded at
   startup with one practice sort, so the long sorting prompt is already cached. On 24
   unclear test messages it got 20 right; the four misses were small code questions,
   which the patterns now catch.
3. **Timeout, error or an unclear answer** means CASUAL.

The categories map onto the old tiers (CASUAL is haiku; RESEARCH and CODE_LIGHT are
sonnet; REASONING and CODE_HEAVY are opus), so the Pipeline card, cloud escalation and
the Claude Code hand-off work as before. A model that isn't installed falls back to
Lumi's usual chat model. Gaming Mode still unloads the model after every reply, and
the classifier isn't loaded at all in Gaming Mode.

## Math goes to the calculator (`modules/quick_math.py`)

A message that is just arithmetic ("what is 9^9?", "20% of 350", "square root of 144",
"12!") never reaches the classifier, the web or a bigger model. The pattern step sorts it
CASUAL, the calculator works out the exact value (a parsed expression of numbers, operators
and math functions: nothing is executed, and results over 2,000 digits are refused), and the
value goes in the prompt as an `EXACT MATH` block, so Lumi's usual chat model just says it.
In agent mode such a message is answered as a chat turn, and the agent has a `calculate`
tool (no approval) for math inside bigger tasks, in place of `run_command("python -c ...")`.

## Photos and the thinking level

**Photos.** A photo sent on the web (📎) or on Discord (attached to a message in her
channel, or with an @mention) is read by the vision model (`qwen2.5vl`, `read_image_vlm` in
`modules/agent_tools.py`) into a text report: the text in it, a description, key details
and a `MATH` section. That report goes in the turn as the photo, so Lumi answers about the
photo, never her screen: a message with a photo skips the screen capture, and in agent mode
it is answered as a chat turn. Arithmetic in the `MATH` section is worked out by the
calculator (`quick_math.from_image_report`) and added as an `EXACT MATH FROM THE PHOTO`
block; equations and word problems are left to the model. Discord photos (at most 3, 12 MB
each) are kept on disk only while the vision model reads them (`data/tasks/discord_photos/`).

**Thinking level** (`modules/thinking_level.py`, saved in `data/tasks/thinking_level.json`):

| Level | Chat turns | Photos |
|---|---|---|
| low | no thinking pass; REASONING stays on the Mouth | read at 1024 px, short report |
| medium (default) | the usual routing above | read at 1600 px |
| high | REASONING and photo turns go to the Professor, who works them out first | read at 2048 px, longest report |

Small talk is the same at every level. Change it with the 🧠 chip in the web chat (also from
the phone; `GET`/`POST /api/thinking`), `!think low|medium|high` in the chat, or `!think` /
`/think` on Discord (anyone can see the level; changing it needs Manage Server).

## The Researcher (`modules/researcher.py`)

On a RESEARCH message it first searches its notes: web pages it has read before, kept in
the `web_rag` ChromaDB collection (`data/memories/chroma.db`) and embedded with
`nomic-embed-text` (768 dimensions).

- **MEMORY ONLY:** a close note that's recent enough (6 hours for "latest" questions, 30
  days otherwise). No web search.
- **HYBRID:** a related note that isn't close or recent enough, so it uses the note and
  the web.
- **WEB ONLY:** nothing related.

New web results and the text of the top two pages are embedded and saved after the
reply, on a background thread, tagged `source="web_rag"` with the URL and date. If notes
search takes more than 3 s, or ChromaDB or the embedder isn't available, it uses the web
only.

## VRAM (11 GB)

The classifier (1 GB), the embedding model (0.3 GB) and `gemma4:e4b-it-qat` (4.3 GB) stay loaded together, about 5.6 GB. Nothing is swapped between chat, research, Duo and hard questions. A bigger model, such as the agent's (6.6 GB), can
push it out, and it takes a few seconds to come back.

**Cap Ollama's snapshots.** For `gemma4:12b-it-qat` (the E4B wasn't measured) Ollama keeps up to 32 snapshots of each conversation, about 320 MB each, in
ordinary memory: 7 GB after an hour of testing. Set two Windows user environment variables and restart Ollama; the speed
stayed the same and it used 2.7 GB:

```powershell
[Environment]::SetEnvironmentVariable('LLAMA_ARG_CTX_CHECKPOINTS', '4', 'User'); [Environment]::SetEnvironmentVariable('LLAMA_ARG_CACHE_RAM', '2048', 'User')
```

`OLLAMA_MAX_LOADED_MODELS` is an Ollama server setting, not a Lumi one. To use it, set it
as a Windows user environment variable and restart Ollama:

```powershell
setx OLLAMA_MAX_LOADED_MODELS 3
```

## Switches

- `LUMI_MODEL_ROSTER=0` returns to the old single-model chat routing.
- The test suite turns the roster off in `tests/conftest.py`. `tests/test_router.py` and
  `tests/test_researcher.py` test it with Ollama and ChromaDB faked.
