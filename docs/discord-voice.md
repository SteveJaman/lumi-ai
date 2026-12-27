# Discord Voice

Lumi joins Discord voice channels, hears every speaker, knows who's in
the room, and talks back — with Discord's DAVE end-to-end encryption
correctly decrypted in pure Python.

## Why this was hard

Discord enforces **DAVE E2EE** on all non-Stage voice channels. The
rollout completed 2026-03-02 — every voice channel now requires it.

The Python ecosystem was not ready:

- `discord.py` 2.7+ implements DAVE for the **send** path only.
- `discord-ext-voice-recv` predates enforcement and has no receive-side
  DAVE support at all.
- Existing workarounds used a C# sidecar process, which is a large
  maintenance burden for a hobby project.

Lumi bridges the gap in pure Python with a `DaveDecryptor` layer that:

1. Reads the `DaveSession` `discord.py` already negotiated on the
   connection.
2. Decrypts each received frame with the Python `davey` module — the
   same Rust implementation AIRI uses, with a maintained Python binding.
3. Feeds the decoded Opus to a per-SSRC decoder pool before VAD and
   faster-whisper.

No sidecar. No C#. One dependency (`davey`) and one extra layer.

## Receive pipeline

```
Opus frame (transport-decrypted by voice_recv)
  │
  ▼
DAVE MLS decrypt (davey.DaveSession.decrypt)
  │
  ▼
Opus decode (one decoder per SSRC)
  │
  ▼
Stereo → mono downmix at 48 kHz
  │
  ▼
RMS VAD with hysteresis
  │
  ▼
Buffer until 500 ms silence
  │
  ▼
Resample to 16 kHz
  │
  ▼
faster-whisper transcription
  │
  ▼
signals.add_message("user", "Name: text", source="discord_voice")
```

Each stage is a separate class so a failure in one doesn't cascade.
`DaveDecryptor` is lazy — it resolves the session on first decrypt
because at sink construction time the voice client isn't attached yet.

**One Opus decoder per SSRC.** Opus decoders carry inter-frame state,
so mixing two speakers through one decoder corrupts both. The pool
creates a decoder per SSRC on demand and clears on disconnect.

## Send path

```
Fish Audio WAV bytes
  │
  ▼
Write to data/temp_discord_audio_{0|1}.wav  (double-buffered)
  │
  ▼
discord.FFmpegPCMAudio
  │
  ▼
Discord VoiceClient
```

Temp files alternate between two slots so a new utterance doesn't
overwrite the file currently being played. Both are under `data/` and
gitignored.

The `after` callback on `vc.play()` fires with an error if playback
failed. A common failure mode is **FFmpeg silently no-op'ing** — the
callback reports clean completion while nothing reaches Discord. If
voice send doesn't work but the logs say it did, verify FFmpeg.

## VAD design

Speech detection runs at 48 kHz with RMS-based hysteresis:

| Parameter | Value | Why |
|---|---|---|
| `rms_start` | 0.020 | User has begun speaking |
| `rms_stop` | 0.010 | Hysteresis — must drop here to end |
| `min_speech_ms` | 250 | Discards utterances shorter than this |
| `silence_ms` | 500 | Half a second of quiet ends the buffer |
| `frame_duration_ms` | 20 | One Opus frame |

**Why RMS, not peak amplitude.** Peak-amplitude VAD is too spiky — a
single loud sample trips it, so breath sounds and background noise hold
the buffer open between words. RMS is smoother and matches the local
mic path's feel.

**Why hysteresis.** With a single threshold, the buffer opens and closes
on ambient noise around the boundary. Two thresholds (higher to start,
lower to stop) mean once speech begins, it takes genuine silence to end
it.

**Why 500 ms.** The old 800 ms window merged "Hello... Hello." into one
transcript. 500 ms matches typical conversational VAD (300–500 ms range)
and fires transcription half a second after you stop talking.

## Barge-in

When a user starts talking, Lumi stops mid-sentence. Same behavior as
the local mic path. The VAD fires on speech start, not on transcription
— so the interruption feels instant. It's a full stop (`TTS.interrupt`):
the clip playing in the channel, the clips queued behind it, the reply she
was still writing, and her local and browser playback. Her next reply
knows she was cut off. See [architecture.md](architecture.md).

## Group awareness

`signals.voice_context` carries the channel roster, human count, and
mode:

```python
{
    "active": True,
    "guild_name": "Some Server",
    "guild_id": "12345...",
    "channel_name": "general-voice",
    "roster": [
        {"id": "...", "display_name": "Anthony", "is_bot": False},
        {"id": "...", "display_name": "Lumi", "is_bot": True},
    ],
    "human_count": 1,
    "mode": "solo",   # or "group" if human_count > 1
}
```

The prompter injects a `[Discord Voice Context]` block on every turn.
The persona's "GROUP AWARENESS" rule tells her she's in a room, not on a
call. When a message starts with `<Name>: `, that's who's talking.

Roster is refreshed via `on_voice_state_update` whenever anyone joins,
leaves, or moves in a guild the bot is connected to. The roster never
goes stale.

## Other people in the channel

Your friends can talk to Lumi and Lux; they can't get at you through them (`modules/company.py`, v1.10.5).

- **Who is who.** Every message and spoken line is marked with who said it and where. You are the account in
  `DISCORD_OWNER_ID`, or the owner of the bot; if neither is known, everybody counts as a guest.
- **A guest's message never reaches** your memories, documents, chat history, notes, tools, agent mode, commands, the screen
  or PC control. It is answered from a short prompt with only what was said in that channel and the guest's name.
- **You, with friends listening:** she answers you from the same short prompt, so nothing private is said aloud. What you type on
  the PC, daily briefs and unprompted lines aren't sent to the channel while somebody else is in it.
- **When she answers.** A line said to her, or a question to the room that nobody else takes within 4 s. Friends talking to each
  other are left alone.
- **People she has met** are kept as a name, dates and notes you add (`!who <name>: <note>`) in `data/tasks/people.json`; `!who` on the PC lists them, and
  `!who forget <name>` removes one.

## Text chat, slash commands and her status

The pieces that don't need a connection live in `modules/discord_extras.py` (tested in
`tests/test_discord_extras.py`).

**Who she answers.** Everything in her home channel (`DISCORD_CHANNEL_ID`), and an
@mention of her in any other channel of a server she's in (the mention is taken out of
the text). Other bots and direct messages are ignored. Messages, @mentions and `/ask` all
go through the same rate limit (10 a minute per person) and injection filter.

**While she thinks.** The channel shows "Lumi is typing…" until her reply is sent (at most
2 minutes); `/ask` shows Discord's "Lumi is thinking…" and, if no reply comes, says she
got distracted.

**Her replies.** A reply to your message, without the mood tags (`[happy]`, `[smug]`, …).
The mood shows as a reaction on your message instead (😊, 😏, 🧐, 😴, …). `/ask` answers
quote the question and lead with the mood emoji.

**Slash commands** (synced to each server when she starts, so they show at once):

| Command | What it does |
|---|---|
| `/ask question` | Ask her something from any channel |
| `/join`, `/leave` | Join your voice channel / leave it (`!join`, `!leave` still work) |
| `/mood` | Her mood: the last mood tag plus energy, curiosity, smugness and annoyance bars |
| `/nowplaying` | What's playing on her Spotify, with the cover |

Slash commands need the bot invited with the **`applications.commands`** scope as well as
`bot`. If the log says "slash command sync failed … Missing Access", re-invite it from the
Developer Portal (OAuth2 > URL Generator: `bot` + `applications.commands`).

**Her status** (refreshed every 30 s and on every change), first match wins:
"💭 thinking…", "🎙️ in voice with 2 people in #channel", "Listening to *song — artist*"
from Spotify, "😏 feeling smug" from her last mood, else "✨ hanging out".

## PC + Discord without echo

`python main.py` starts in **PC + Discord** ("both") without asking. `--audio local`,
`--audio discord` or `LUMI_AUDIO_MODE` pick another mode; `--audio ask` shows the old menu.

In this mode, while **you** are in the voice channel Lumi is in (`modules/audio_route.py`):

- her voice goes **only to Discord**, not the PC speakers, so you don't hear her twice;
- the **PC mic pauses** (the terminal says "MIC: paused…"), because Discord already hears
  you; otherwise everything you say would reach her twice.

When you leave the channel, the speakers and the PC mic come back on their own. Friends in
the channel without you still hear her in Discord while she also talks on the PC.

"You" is the bot's owner in the Discord Developer Portal, or `DISCORD_OWNER_ID` in `.env`
if someone else's account should count.

## Setup

### Required `.env`

```
DISCORD_BOT_TOKEN=your_bot_token
DISCORD_VOICE_CHANNEL_ID=000000000000000000
DISCORD_CHANNEL_ID=000000000000000000
```

`DISCORD_VOICE_CHANNEL_ID` is optional — if set, the bot auto-joins on
boot. Manual `!join` / `!leave` always work.

`DISCORD_CHANNEL_ID` is her home text channel: she reads every message there. Elsewhere
she answers only when @mentioned.

### Dependencies

```
discord.py>=2.7
davey
discord-ext-voice-recv
faster-whisper
```

Install:

```powershell
pip install "discord.py>=2.7" davey
```

The module's `_dave_preflight()` checks for `davey.DaveSession.decrypt`
and `davey.MediaType` before connecting. A missing or outdated `davey`
raises a clear error rather than failing silently.

### FFmpeg

FFmpeg must be on PATH. Verify:

```powershell
ffmpeg -version
```

A broken installation — commonly a dead conda shim shadowing a working
winget build — makes `FFmpegPCMAudio` silently no-op. No error, no
audio, and the `after` callback fires "cleanly." Verify FFmpeg **before**
debugging anything else.

If FFmpeg isn't installed:

```powershell
winget install Gyan.FFmpeg
```

Restart the terminal afterwards so the PATH update takes effect.

### First boot

On first voice connect, Discord asks the bot to authorize as a plugin.
The auth flow is handled by `discord.py` and `davey` transparently — no
user interaction needed.

## Reconnects (v1.0.1)

Before v1.0.1 a reconnect made Lumi deaf without an error. The DAVE
decryptor looked up the connection's DAVE session once and kept it. After
a reconnect, or a re-key, the connection had a new session, and every
frame failed against the old one. The only fix was a restart.

Now:

- **The decryptor follows the connection.** It reads the connection's
  current session on every frame. When the session changes, `dave_resets`
  goes up by one and decryption carries on with the new session.
- **A reconnect rebuilds everything.** `_reconnect` stops listening,
  force-disconnects, and joins the same channel with a new voice client
  and a new sink: new decryptor, decoders, buffers and counters. Only the
  loaded Whisper model is kept. Never attach an old sink to a new
  connection.
- **A watchdog reconnects on its own** (`discord_extras.VoiceWatch`). It
  checks every 5 s and reconnects in two cases:
  - Two windows in a row of at least 150 frames each lost 80% or more to
    DAVE: she's deaf.
  - The connection has been down for 15 s.

  Automatic reconnects are at least 60 s apart, at most 3 an hour. After
  that it says so once in the log and stops until you reconnect by hand.
- **`!voice_reconnect`** does the same rebuild on demand.
- **Drop telemetry.** Each measured window with 5% or more DAVE drops is
  logged to the `discord` channel as one structured line, a warning from
  15% up:
  `dave_frame_drop_pct=17.5 window_frames=240 dave_resets=0 channel='General'`.

If voice receive fails:

1. Check `!voice_stats`. A high `dave_frame_drop_pct` while people talk,
   or `frames_in` climbing while `decoded` stays at 0, means DAVE is out
   of sync.
2. Run `!voice_reconnect`. The watchdog does this itself within about
   10 s of sustained drops.
3. If it still fails, restart Lumi.

## Diagnostics

Discord bot commands:

| Command | Effect |
|---|---|
| `!join` | Joins the voice channel the caller is in |
| `!leave` | Leaves the current voice channel |
| `!ping` | Bot latency check |
| `!voice_debug` | Full voice state, roster, DAVE status, sink counters |
| `!voice_stats` | One-line snapshot |
| `!voice_reconnect` | Rebuild the voice connection: new voice client, sink and DAVE decryptor |
| `!test_play` | 2-second 440 Hz tone that bypasses Fish Audio |
| `!test_url` | Streams a known-good MP3 from the internet |

### `!voice_stats` output

```
frames_in=1234  decoded=1230  dave_ok=1230  dave_drop=0  dave_frame_drop_pct=0.0  opus_fail=4  speaking=0
```

| Field | Meaning |
|---|---|
| `frames_in` | Opus frames received from the transport layer |
| `decoded` | Successfully DAVE-decrypted and Opus-decoded |
| `dave_ok` | Frames that passed DAVE decryption |
| `dave_drop` | Frames DAVE refused (key rotation, etc.) |
| `dave_frame_drop_pct` | `dave_drop` as a share of all DAVE frames since this sink started, 0-100 |
| `opus_fail` | Frames Opus couldn't decode |
| `speaking` | Users currently in a VAD-active state |

### Reading the numbers

- **`frames_in` climbing, `decoded` stuck at 0** — DAVE out of sync.
  `!voice_reconnect` (the watchdog will too); restart only if that fails.
- **`frames_in` at 0** — sink not attached. Check boot log for
  `voice_recv` errors.
- **`dave_drop` growing during speech** — key rotation in progress.
  Normal for a few frames; not a problem unless it never recovers.
- **`opus_fail` climbing** — corrupted frames. Usually transient.

### `!test_play` vs `!test_url`

- `!test_play` generates a 440 Hz sine wave and plays it. Bypasses Fish
  Audio entirely. Tests the Discord send path only.
- `!test_url` streams a known-good MP3 from the internet. Tests FFmpeg
  and the Discord send path together.

If `!test_play` works but Lumi's voice doesn't, Fish Audio is the
problem. If neither works, FFmpeg is the problem.

## Server-mute auto-clear

If an admin muted the bot on the server side, that mute state persists
across reconnects and **silently drops all outgoing audio**. The client
calls `_clear_server_voice_flags()` on every connect and after every
`!join`.

If voice send doesn't work after joining a new guild, check the debug
output for `server_mute` and `server_deaf`.

## Clean terminal

STT transcripts, Discord text messages, and voice events all route to
the log hub dashboard under `mic` and `discord` categories instead of
printing to the terminal. The console stays reserved for real
conversation.

Live view at `http://127.0.0.1:5001/`, filter by category.

## Known limitations

### Frame drops on session boundaries

Discord voice drops **15–20% of frames** on session boundaries. This is
universal to DAVE — every frame that lands during a key rotation or a
speaker's join transition gets dropped by the receiving session. The
middle of each utterance always decodes cleanly.

Not fixable at the application layer. It's a property of the E2EE
protocol.

### Barge-in cuts the sentence

When someone talks over her, the sentence she was saying stops where it
is; it isn't finished first. A sentence's audio already sent to Discord
stops with it.

### Roster depends on Discord's state

If Discord's roster event is delayed (rare, but happens during gateway
hiccups), `signals.voice_context` lags for a few seconds. The next
`on_voice_state_update` fixes it.

### No reconnect

See the operational rule above. If voice receive fails, restart the
process.

## Files

| File | Role |
|---|---|
| `modules/discordClient.py` | The whole voice bridge, text chat, slash commands and status |
| `modules/discord_extras.py` | Mood reactions, reply cleanup, @mention handling, status text |
| `modules/audio_route.py` | PC + Discord: speaks only in Discord and pauses the PC mic while you are in her VC |
| `modules/signals.py` | `voice_context` and `last_voice_speaker` live here |
| `modules/prompter.py` | Injects the voice context block |
| `config/lumi.yaml` | The "GROUP AWARENESS" persona rule |
| `data/temp_discord_audio_*.wav` | Temp playback files (gitignored) |
| `data/test_tone.wav` | Generated by `!test_play` (gitignored) |

## Related docs

- [architecture.md](architecture.md) — where Discord voice sits in the
  turn flow
- [configuration.md](configuration.md) — `.env` keys for Discord
- [known-limitations.md](known-limitations.md) — frame drop behavior
  and other cross-cutting issues
- [troubleshooting.md](troubleshooting.md) — silent voice receive and
  send debugging
- [`../modules/README.md`](../modules/README.md) — the modules folder