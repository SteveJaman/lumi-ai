# Autonomy, phases 3 to 5

What each module does, what is wired, and what still needs a live check or your approval.

## Phase 3: triggers and Discord approvals

- `modules/trigger_bus.py`: schedule, folder and idle-return triggers, stored in
  `data/tasks/autonomous_queue.db` (table `triggers`). Injection-looking text is dropped, a game in
  front defers, duplicates never fire twice. Nothing dispatches until a dispatcher is set.
  Folder watching is polled (standard library), not `watchdog`; schedules are checked on a
  30-second tick, not `APScheduler`. Neither package is installed.
- `modules/discord_approvals.py`: Approve / Deny / Cancel for `ASK_ON_SCREEN` and `USER_TAKEOVER`
  actions. Only the owner's Discord id (`OWNER_DISCORD_ID`) decides, a TTL auto-denies, the first
  decision wins (Discord or Island), and voice is never a decision.

**Not wired to the live bot.** Registering the buttons in `modules/discordClient.py` and mirroring
to Island is a live Discord change and needs your approval each time.

## Phase 4: video, browser takeover, native UIA

- `modules/video_transcript.py`: "skip to the part about X". Chapter titles first, then cached
  captions (BM25). Seeks to `max(0, t - 2)`.
- `modules/browser_handoff.py`: a job pauses at login, 2FA or CAPTCHA (`USER_TAKEOVER`), notifies
  listeners, and resumes from its checkpoint. Password, OTP and 2FA fields are never filled, and
  credential-looking checkpoint keys are dropped.
- `modules/desktop_uia.py`: read a window's controls, click one through the policy. Blocked windows
  and takeover-type controls are refused.

**Not done:** the MV3 Chrome extension RPCs (`video.set_rate`, captions, fullscreen, theater,
`browser.scroll`, `browser.tab_action`, undo seek). The Chrome extension was excluded earlier.

## Phase 5: lessons, vision fallback, overlay

- `modules/lessons_memory.py`: a cancel, denial, override or correction writes one lesson to
  `data/tasks/lessons.db`. The harness turn adds the top matches to planning as a note, and a
  cancelled run records one.
- `modules/vision_actor.py`: last-resort clicker. Stops at once when halted (Ctrl+Alt+M or double
  Esc), previews the box, asks, stops again if halted during the ask, then clicks the box centre.
- `modules/desktop_overlay.py`: box and status annotations with a TTL, sent as
  `overlay_annotation` events.

**Not done:** the Tauri click-through window (`WS_EX_NOACTIVATE`) is a Rust change. The VLM locate
step and the real mouse click are injected and tested with fakes. Nothing calls them live.

## Live checks still needed (you)

- Discord button tap from your phone (after the Discord wiring is approved).
- A background job reaching a real login or CAPTCHA page, then resuming.
- A vision click on a real window, and Ctrl+Alt+M or double Esc stopping it mid-run.
- The overlay drawing on screen once the Tauri window is built.
