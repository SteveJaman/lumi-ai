# Lumi 1.0.1

A hardening release. It closes the gaps found in the 1.0 audit: one real security hole (the
Minecraft bot's open control API), chat that polled and repeated itself, a Discord voice
connection that went deaf after a reconnect, memories she made up about you, and a voice that
stopped at every cough. It also adds Lite Mode for small machines.

## Security

- **The Minecraft bot's control API needs a token.** It moved from port 5057 (which belongs to
  Lumi's Event API) to **127.0.0.1:5058** and answers only Lumi: every route needs the
  `X-Lumi-Token` header (`MC_API_TOKEN`, made on first use and kept in `.env`, never printed),
  any request with an `Origin` header is refused, and only localhost `Host` names are accepted.
  The CORS `*` headers are gone. The `:5002` Minecraft dashboard forwards for its page
  (`/bot/*`), so the browser never sees the token.

## Chat

- **Every message is kept.** A SQLite archive (`data/tasks/chat_archive.db`, WAL) records each
  message as it lands, per channel. The web chat and the Island have **Load older messages**
  (`GET /api/history/older`, 50 at a time) instead of stopping at the last window.
- **Pushed, not polled.** The web chat gets `chat_message`, `chat_edit` and `chat_reset` over
  socket.io, one event per change; a streamed reply grows in place sentence by sentence. The
  duplicate message (one `web_message` emit plus the history broadcast) is gone. The chat only
  polls `/api/history` while the socket is down.
- **A longer memory of the conversation.** The model sees the last 30 messages (was 10), within
  a character budget so long pastes can't push the system prompt out. Past 50 messages the older
  ones become one summary (it was 25, but the reply paths cut history at 20, so it rarely ran).

## Avatar

- **VTube Studio fallback.** While VTube Studio is closed or reconnecting, her Live2D (or VRM)
  avatar appears in a panel beside the web chat, and goes away when VTS connects. Close hides it
  for the tab.

## Voice

- **Barge-in waits for real speech.** Talking over her stops her after **1.2 s** of sustained
  speech with real words (`BARGE_IN_COMMIT_MS`, or `LUMI_BARGE_IN_COMMIT_MS`), or at once on
  "wait", "stop", "hold on". A cough or a short noise no longer cuts her off.
- **A better echo guard for speakers.** A loud sound counts as you only if its loudness doesn't
  rise and fall with her own playback (compared at lags up to 240 ms).
- **She starts talking sooner.** The first clause of a reply goes to the voice as soon as it's
  written, and run-on sentences are split at a clause (`LUMI_TTS_CLAUSES=0` turns it off).

## Discord voice

- **Reconnects work.** The cause of going deaf was the DAVE decryptor keeping the first
  encryption session forever; it now follows the connection's current one. `!voice_reconnect`
  rebuilds the voice connection from scratch, and a watchdog does it on its own after sustained
  decrypt drops (80% or more over two windows) or 15 s disconnected, at most 3 times an hour.
- `!voice_stats` shows `dave_frame_drop_pct`, and windows with 5% drops or more are logged as
  structured lines (warnings from 15%).

## Memory

- **No more memories made of her own words.** The reflection pass drops facts in her own voice,
  facts that only restate something she said, and descriptions of her or Lux's personality,
  unless they're about something that happened with you. Each one is tagged
  `discarded_self_reflection` in the log and in `data/tasks/discarded_memories.jsonl`.
- The reflection no longer stalls once the history is capped.
- Every Lumi SQLite database opens in WAL mode with a busy timeout, and a second Lumi process
  that opens the same memory gets a clear warning.

## SDK

- **`pip install ./sdk`** installs `lumi-sdk` (`import lumi_sdk`). It isn't on PyPI yet.
- **`actions/force` works.** A game offers a choice of its own actions; Lumi picks one with one
  model call and runs it through the usual allowlist and approval checks.
- **Configurable timeouts.** An action can register `timeout_s`; otherwise
  `LUMI_SDK_INVOKE_TIMEOUT_S` (environment or `.env`) or `invoke_timeout_s` under `## SDK` in
  `LUMI.md` sets it (default 30 s, up to 300). Additive: existing clients work unchanged.

## Lite Mode

For a GPU with under 6 GB of VRAM, a Raspberry Pi (`LUMI_ENV=pi`), or `LUMI_LITE=1`: one small
model for everything (`qwen2.5:1.5b-instruct`, or `llama3.2:1b`), Piper as her voice when it's set
up, no VTube Studio and no web avatar, and memory vectors in sqlite-vec when it's installed. The
boot log says which profile is active. See [docs/lite-mode.md](docs/lite-mode.md).

## Breaking changes

None to the SDK protocol, the Event API or the data files. Things you may notice:

- **Scripts that called the Minecraft bot directly** on `127.0.0.1:5057` must use **5058** and
  send `X-Lumi-Token` (the value of `MC_API_TOKEN` in `.env`). Lumi, the game agent and the
  dashboard already do.
- **Custom web clients listening for the `web_message` socket event** must listen for
  `chat_message` / `chat_edit` / `chat_reset` instead.
- **Barge-in needs 1.2 s of speech.** A one-word "what?" over her no longer stops her; say "wait"
  or set `LUMI_BARGE_IN_COMMIT_MS` lower.
- Chat turns send more history (30 messages), so they use a little more context.

## Known limitations

- Lite Mode's Piper voice and sqlite-vec store are only switched on when those packages are
  installed; they weren't tested against the real packages for this release.
- The Island's "Load older messages" wasn't checked by eye in the Tauri app (the web chat's was).
- One test fails on Windows only: `test_agent_tools.py::test_safe_path_rejects_absolute_outside_root`.

Tests: 2500 passed, 1 skipped (the sqlite-vec store, without the package).

## Upgrading

Installed copies update themselves when the `v1.0.1` tag is pushed. Nothing to do by hand: the
Minecraft token is created on first use.
