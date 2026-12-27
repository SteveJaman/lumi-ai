# Autonomy, phases 3 to 5

What each module does, what is wired, the flags that switch it on, and what still needs a live check
on Windows. Branch: `feature/autonomy-wire` (not merged to `main`, not pushed).

## Flags at a glance

| Flag | Default | What it switches on |
|---|---|---|
| `LUMI_TRIGGERS` | `0` | the trigger bus (schedule, folder, idle-return triggers), queued only, never run unattended |
| `LUMI_DISCORD_APPROVALS` | `1`, and needs an owner id | Approve / Deny / Cancel buttons on Discord (`0` turns them off) |
| `LUMI_DESKTOP_OVERLAY` | `0` | the Tauri click-through overlay window (Windows, needs the Island built) |
| `LUMI_LIVE_BROWSER` | `0` | live browser card, takeover on CAPTCHA or 2FA |
| `LUMI_VISION_ACTOR` | `0` | `vision_click`, the last-resort clicker; also sets per-monitor DPI awareness at boot |
| `LUMI_VISION_ACTOR_MODEL` | `lumi-reflex` if installed, else `qwen3.5:9b` | the one vision model (every other loaded model is unloaded first) |

## Commits on `feature/autonomy-wire`

| Commit | What it adds |
|---|---|
| `6d458de` | Discord approval buttons wired to Lumi's approval cards (`modules/discord_approval_bridge.py`, `discordClient.py` attaches on ready) |
| `b3c7274` | trigger bus runtime (`modules/trigger_runtime.py`), off unless `LUMI_TRIGGERS=1` |
| `a57c984` | trigger tests use a temp database and a fixed yield check |
| `5be5cc2` | Firefox parity: video rate, captions, jump, undo (jumps only), tabs |
| `840a443` | desktop overlay: Tauri window, off unless `LUMI_DESKTOP_OVERLAY=1` |
| `dd8998a` | live browser: a CAPTCHA or 2FA page hands the browser to you |
| `9120e0a` | vision clicking, off unless `LUMI_VISION_ACTOR=1` |
| (next commit) | DPI-aware vision clicks, `voice_handoff` note, this doc |

## Phase 3: triggers and Discord approvals

- `modules/trigger_bus.py`: schedule, folder and idle-return triggers, stored in
  `data/tasks/autonomous_queue.db` (table `triggers`). Injection-looking text is dropped, a game in
  front defers, duplicates never fire twice. Triggers are queued; nothing runs them unattended.
  Folder watching is polled (standard library), not `watchdog`; schedules use a 30-second tick.
- `modules/discord_approvals.py`: Approve / Deny / Cancel for `ASK_ON_SCREEN` and `USER_TAKEOVER`
  actions. Only the owner's Discord id (`OWNER_DISCORD_ID`) decides, a TTL auto-denies, the first
  decision wins (Discord or Island), and voice is never a decision.
- `modules/discord_approval_bridge.py`: connects those buttons to Lumi's approval cards.

## Phase 4: video, browser takeover, native UIA

- `modules/video_transcript.py`: "skip to the part about X". Chapter titles first, then cached
  captions (BM25). Seeks to `max(0, t - 2)`.
- `modules/firefox_control.py` and `extension/firefox/`: video rate, captions, jump and undo for
  jumps only. Plain skips are not undone.
- `modules/browser_handoff.py`: a job pauses at a CAPTCHA or 2FA page (`USER_TAKEOVER`), notifies
  listeners, and resumes on Hand back. Login alone does not pause (most pages mention signing in).
  Password, OTP and 2FA fields are never filled.
- `modules/live_browser.py`: each browser call opens a live card; the model's calls answer "taken
  over" while you hold the browser.
- `modules/desktop_uia.py`: read a window's controls, click one through the policy. Blocked windows
  and takeover-type controls are refused.

**Not done:** the MV3 Chrome extension RPCs (`video.set_rate`, captions, fullscreen, theater). The
Chrome extension was excluded earlier.

## Phase 5: lessons, vision fallback, overlay

- `modules/lessons_memory.py`: a cancel, denial, override or correction writes one lesson to
  `data/tasks/lessons.db`. The harness turn adds the top matches to planning as a note.
- `modules/vision_click.py` (`LUMI_VISION_ACTOR=1`): the last-resort clicker. One tool,
  `vision_click(target)`. Order of checks: the flag, `halted()` (Ctrl+Alt+M or double Esc), Gaming
  Mode and fullscreen games, the per-monitor DPI check, then one model only (every other loaded
  Ollama model is unloaded first). The whole virtual screen is captured in memory, the model gets a
  copy scaled to 1280 px on its long side, and its box is mapped back with the exact ratio. The box is
  drawn on the overlay, the person approves (never always-allowed), `halted()` is checked again, then
  the box centre is clicked.
- `modules/dpi_map.py`: the coordinate rules. Capture and click must use the same space. Awareness is
  set once at boot (`main.py`, only when `LUMI_VISION_ACTOR=1`, before any window exists), never mid-run:
  mss tries to set it on every capture session and ignores the result, and setting it after a window
  exists fails. If the process is not per-monitor aware, `vision_click` refuses rather than clicking in
  the wrong space. Tested at 100%, 125% and 150%, and with a monitor left of the primary (negative
  origin).
- `modules/desktop_overlay.py`: box and status annotations with a TTL, sent as
  `overlay_annotation` events to the Tauri window when `LUMI_DESKTOP_OVERLAY=1`.

**Not verified here:** the scaling and multi-monitor tests are arithmetic, run on any OS. A real click on
a real scaled screen is a Windows live check (see below).

## Build and run (Windows)

```powershell
cargo build --manifest-path island\src-tauri\Cargo.toml
```

No dependency was added to `island/src-tauri/Cargo.toml`. The overlay calls Win32 through FFI.

## Live checks still needed (you)

- Discord: tap Approve on a real card from your phone.
- Firefox: run the commands, and a YouTube jump.
- `LUMI_TRIGGERS=1`: a trigger fires after idle, and nothing runs unattended.
- Voice and the Alt chord.
- The overlay: start with `LUMI_DESKTOP_OVERLAY=1` and check that it draws and doesn't take focus.
- A background job reaching a real CAPTCHA or 2FA page, then Hand back resuming it.
- Vision click on a real window at 100%, 125% and 150% scaling, and Ctrl+Alt+M or double Esc stopping
  it mid-run. Check a second monitor as well.
- VRAM: measure `qwen3.5:9b` plus Whisper under load. The 0.7–1.2 GB headroom is an estimate.
