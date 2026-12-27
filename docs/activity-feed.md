# Agent Activity Feed, Event API, and Quick Claude

Inspired by [Cove](https://github.com/jvthomas702/Cove) (MIT), a macOS notch app for people
who run AI agents. Lumi's version lives on the web **Dashboard** and in the **Island**, and
everything stays on this PC unless you turn on phone pings.

| Piece | Where | Module |
|---|---|---|
| Agent Activity Feed | Dashboard (host tabs), Island Pipeline tab | `modules/activity_feed.py` |
| Always allow | Dashboard and Island approval cards | `modules/hitl_server.py` |
| Local Event API + CLI | `http://127.0.0.1:5057`, `scripts/lumi-notify.cmd`, `scripts/lumi-progress.cmd` | `modules/event_server.py`, `scripts/lumi_events.py` |
| Screenshot Shelf | **Quick access** drawer (Apps, Ctrl+Shift+O) | `modules/screenshot_shelf.py` |
| Calendar badge + tool | Dashboard, Island strip, `calendar_next_event` | `modules/calendar_awareness.py` |
| Phone pings (opt-in) | ntfy app | `modules/phone_relay.py` |
| Quick Claude | Sidebar **Claude** page under AI assistants (Ctrl+Shift+K), Island **Claude** tab, `!claude` | `modules/claude_chat.py` |
| Claude Code live + approvals | Dashboard **Claude Code** card, approval cards | `modules/claude_hooks.py`, `scripts/install_claude_hooks.py` |
| `lumi-run`, Cove's `/event` | `scripts/lumi-run.cmd`, `lumi-notify --kind attention / clear / --progress / --sticky` | `scripts/lumi_run.py`, `modules/event_server.py` |
| Quick timers | Dashboard **Timers**, `timer_start` / `timer_list` / `timer_cancel` | `modules/quick_timer.py` |
| Classes: links, time left, Join, due soon | Dashboard badge and **Classes** card | `modules/calendar_awareness.py` |
| Sports | Dashboard **Sports**, `sports_scores` / `sports_pin` | `modules/sports.py` |
| Camera / mic dot, battery | Dashboard top row | `modules/system_status.py` |

`modules/activity_wiring.py` starts all of them at boot. Each one fails soft: if port 5057 is
taken, for example, Lumi still starts and says so in the terminal.

**Where things are.** The Dashboard keeps what changes during the day: agent activity and
approvals, Claude Code (only while a session is running or finished today), notifications, the
last 5 agent runs, timers and classes (Holodex has its own page). The desk tools open from the sidebar's
**Apps** (or Ctrl+Shift+O): the screenshot shelf, the file shelf, clipboard history and the
**Connections** checklist. Diagnostics, the live numbers and the event log are in
**Settings > Advanced > Debug**.

## Agent Activity Feed

While an agent task is working (she starts one by herself, or `!agent_on`), the feed shows:

- the current step and task, and the tool that's running, with its arguments shortened;
- tools waiting for approval, with **Approve**, **Always allow** and **Deny**;
- a result banner when the run ends: Done, Failed, Stalled or Error, plus Lumi's reply;
- notices and progress bars from the Event API;
- the last 5 runs from `data/tasks/sessions.log`;
- the next calendar event within 24 hours.

The Island shows a compact, collapsible version at the top of its **Pipeline** tab.

### Always allow

**Always allow** approves the tool, then approves it again automatically until Lumi restarts.
It is never saved. It is **never offered** for:

- tools that run commands or write files (`run_command`, `run_in_terminal`, `write_file`);
- mail and calendar changes, and anything that spends money;
- desktop clicks, screen capture, and Claude Code;
- any plugin tool whose name says it sends, deletes, writes, pays or runs something.

Those tools ask every time. The server enforces this rule, so a forged "always" for one of
them is ignored. The decline, timeout and terminal-fallback behaviour is unchanged.

## Local Event API

Scripts on this PC can post to Lumi's feed:

```powershell
scripts\lumi-notify.cmd "Build finished"
```

```powershell
scripts\lumi-notify.cmd --kind error "Backup failed" "Disk D: is full"
```

```powershell
scripts\lumi-progress.cmd train 40 "Training: epoch 4/10"
```

`--id` reuses one notice, so it updates instead of stacking up. `lumi-progress` at 100 marks
the notice done. Raw HTTP works too:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5057/notify -ContentType application/json -Body '{"title":"Hi","kind":"info"}'
```

| Endpoint | Body |
|---|---|
| `POST /notify` | `{"title", "body"?, "kind": "info\|running\|done\|error", "id"?}` |
| `POST /progress` | `{"task_id", "progress": 0-100, "label"?}` |
| `GET /health` | none |

There is no token. Only this machine can reach the API:

- It listens on 127.0.0.1 only.
- The Host header must be `127.0.0.1` or `localhost`, which stops DNS rebinding.
- Requests that carry an `Origin` or `Sec-Fetch-Site` header (web pages) are refused.
- Bodies must be `application/json` and at most 16 KB.

The API is separate from the SDK websocket (5056) and doesn't change the SDK protocol.

## Screenshot Shelf

Lumi watches `Pictures\Screenshots`. It finds that folder through Windows, so it works when
OneDrive has moved Pictures. Set `LUMI_SCREENSHOT_DIR` to watch a different folder.

- New captures are copied to `data/tasks/screenshots/`. The originals are never changed.
- The shelf keeps the newest 50 and shows the newest 10.
- **Refresh** looks for new captures right away.
- Clicking a thumbnail sends the screenshot to Lumi: it goes through the same image analysis as
  a chat upload, and her answer appears in the chat.

The shelf routes are host-only.

## Calendar awareness

Set `LUMI_ICS_PATH` to a local `.ics` file, for example a Google Calendar export or a class
schedule. Then:

- the dashboard shows "Next: Lecture in 25 min" when an event is within 24 hours;
- in agent mode Lumi can call `calendar_next_event` (`count` 1-10).

The parser is built in and needs no new dependency. It supports:

- UTC, `TZID` and floating times, and all-day dates;
- daily and weekly `RRULE` (with `INTERVAL`, `COUNT`, `UNTIL` and `BYDAY`), and `EXDATE`;
- cancelled events, which it skips.

Monthly and yearly repeats count only their first date. Lumi only reads the file; nothing in
it leaves the PC.

## Phone pings (ntfy, opt-in)

Set `LUMI_PHONE_NOTIFY=1`. At startup Lumi prints a topic; subscribe to it in the
[ntfy](https://ntfy.sh) app. Lumi then pings your phone in two cases, both only after 5
minutes with no keyboard or mouse input:

- **A run ends:** done, failed, stalled or error.
- **A tool needs approval.** Tools that may be always allowed get **Allow** and **Deny**
  buttons. Everything else is notify-only, and you answer it at the PC.

How it stays private:

- **The topic is the password.** If `NTFY_TOPIC` is unset or easy to guess (such as
  `lumi-agent`), Lumi uses a random topic and saves it in `data/tasks/phone_relay.json`.
  Delete that file to get a new one.
- **Pings never include a tool's arguments,** because ntfy.sh carries plain text.
- **Buttons answer through ntfy itself:** they post to `<topic>-reply`, which Lumi polls only
  while a ping is open. Nothing on the PC is exposed to the internet.
- **Each button is single-use.** It carries a random token for one request, which expires
  after 15 minutes or when you answer somewhere else.
- **Self-hosting:** use `NTFY_SERVER` and `NTFY_TOKEN` to run your own ntfy server.

Phone answers need an approval screen to be open: the Island or a dashboard tab. With neither
open, approvals use the terminal y/n prompt, as before.

## Desk tools

**Screenshots**, **Files**, **Clipboard** and **Connections** are under Quick tools in the sidebar's
**Apps** (host only) and open the Quick access drawer at that card; Ctrl+Shift+O opens the drawer
from any page.

## Quick Claude

Quick Claude is a chat with your installed Claude Code. It uses your own Claude login, as
described in [claude-code.md](claude-code.md). You can open it three ways:

- **Claude** in the sidebar's Apps, or **Ctrl+Shift+K**, on any page of the web app (host only);
- the Island's **Claude** tab;
- `!claude <message>` in Lumi's chat.

The **claude.ai ↗** button opens the full Claude site in your browser.

| Command | Does |
|---|---|
| `/model` | Shows the model and the choices |
| `/model haiku` / `sonnet` / `opus` | Pins a model, from fewest tokens to strongest |
| `/model auto` | Back to routing: Lumi picks per task, and the chat uses sonnet |
| `/backend code` / `chat` | **Code** (default) can read the project folder; **Chat** is the same Claude CLI with every tool off, plain conversation. Both use your Claude plan, never the API. Switching goes to your latest session of that kind |
| `/edit on` / `off` | In Code mode Claude can **create and change files** in the project folder (default on; the **✎ Edit** button does the same). Secrets, memories and Lumi's protected files stay off limits, there is no shell or web, and Chat mode never edits |
| `/new [title]` | Starts another session; the old ones stay in the list |
| `/sessions`, `/switch <n>` | List your sessions and go to one (the web and Island have a picker) |
| `/rename <title>`, `/delete [n]` | Rename a session, or remove it from Lumi's list (its transcript stays in Claude Code) |
| `/resume` | Prints `claude --resume <id>` for the active session |
| `/usage` | Shows tokens and cost so far in this session |

The web (floating panel and the **Claude** page) and the Island tab show the backend as a
**Code | Chat** switch and the sessions as a picker; opening a session shows its saved chat. The
floating panel is hidden on the Claude page, which has its own chat.

**Claude desktop sessions.** The Claude page's **Claude desktop** card lists your Claude Code
sessions on this PC, newest first, with the titles the Claude desktop app shows: its Code tab,
terminals and IDEs all keep them in `~/.claude/projects`. Click one to read it. A session from
Lumi's own folder has **Continue here**, which adds it to Lumi's list and resumes it; others show
`claude --resume <id>` to run in their folder. Claude desktop's plain chats are stored on
claude.ai, not on this PC, so they can't be listed. Nothing in `~/.claude` is changed. Routes
(host only): `GET /api/claude_chat/desktop`, `GET /api/claude_chat/desktop/history`,
`POST /api/claude_chat/desktop/continue`.

**Sessions are real Claude Code sessions.** Each one is started with a fixed id and the name
`Lumi: <first words>` (`--session-id`, `-n`), so its transcript sits in
`~/.claude/projects/<this project>/` next to your other sessions and `claude --resume <id>`
continues it. Whether the Claude desktop app's sidebar lists sessions started outside it depends
on the app, not on Lumi.

The pinned model also applies to **Lumi's own Claude Code hand-offs** (the `ask_claude_code`
tool and the hard-task hand-off). Use it to trade quality for tokens: `/model haiku` for
cheap questions, `/model opus` for hard ones.

Quick Claude can read the project, but it has no shell, no web access and no edit tools. The
same deny rules as `ask_claude_code` apply: `.env`, credentials, cached mail and memories are
unreadable. The conversation continues between messages until you start a new session. The
pinned model and each session's id, title and usage are kept in `data/tasks/claude_chat.json`.

## More from Cove

### Claude Code, live

Connect it once (Claude Code sessions started afterwards report to Lumi):

```powershell
C:/Users/anguy/anaconda3/envs/lumi/python.exe scripts/install_claude_hooks.py
```

It adds Lumi's hooks to `~/.claude/settings.json` and saves a backup next to it first. Your other
hooks and settings are left alone. `--remove` takes Lumi's hooks out again, and `--dry-run` prints
the result without changing anything.

- The **Claude Code** card shows each running session and what it is doing ("Editing eval.py",
  "$ pytest"), with "Needs you" when Claude is waiting for input.
- When a session finishes, a notice shows Claude's last message, and the run is added to today's
  recap (`data/tasks/claude_recap.json`, today only).
- Claude Code's permission prompts show up as Lumi approval cards: the command, or a red and
  green diff, with **Approve** and **Deny**. **Always allow** is never offered for them.
  If no Lumi window is open, or nobody answers within 100 s, Lumi steps aside and Claude Code asks
  in its own window as usual. Lumi never denies on your behalf.
- The hook script never slows Claude Code down. If Lumi is off, it does nothing, and long tool
  inputs are trimmed to fit the Event API's 16 KB limit.

### Event API: Cove's format and `lumi-run`

```powershell
scripts\lumi-run.cmd python train.py --epochs 50
```

```powershell
scripts\lumi-run.cmd --name "Nightly backup" -- robocopy C:\data D:\backup /MIR
```

`lumi-run` shows a live timer while the command runs, then a done or error notice with the exit
code. The command's output stays in your terminal; Lumi only sees the name, the time and the
exit code.

`POST /event` takes Cove's body: `{"title", "body", "kind", "id", "progress": 0-1, "sticky"}`.
`kind` can also be `attention` (highlighted) or `clear` (removes the notice with that `id`). A
sticky notice stays at the top until it's cleared. `lumi-notify` has matching options:
`--kind attention|clear`, `--progress 0.4` and `--sticky`.

### Quick timers

Start one with the **5 / 10 / 25 min** buttons, your own length and label, or by asking Lumi
("set a 10 minute timer for the pasta"). It counts down on the dashboard, and an attention notice
pops up when it ends (also on your phone, if phone pings are on). Timers are kept in memory, so
restarting Lumi clears them.

### Classes

Paste a calendar link into **Classes and due dates**: a D2L or Canvas calendar feed, or a Google
Calendar "secret address in iCal format". `webcal://` works too. Lumi downloads each link every
30 minutes into `data/tasks/ics_cache/`. A calendar link works like a password, so the dashboard
only shows its site, and errors never include the link. `LUMI_ICS_URLS` (comma-separated) and
`LUMI_ICS_PATH` still work alongside links added on the dashboard.

- **During a class:** "Now: CPE 3000 Lecture, 50 min left".
- **Joining:** the badge has a **Join** button when the event includes a Zoom, Teams, Meet or
  Collaborate link (from 15 minutes before it starts).
- **Heads-up:** a notice 10 minutes before each class.
- **Due soon:** what's due in the next 7 days. That covers to-dos with a due date, zero-length
  events (the way Canvas and D2L export assignments), and all-day items whose title says due,
  assignment, quiz or exam. A timed "Exam 1, 9:00–10:15" counts as a class, not a due date.

### Holodex (a page beside YouTube and Twitch)

**Groups** are added and removed under *Channels and groups*; names are checked against Holodex's own list,
so "vspo" becomes "VSpo" and an unknown name is refused. **↻** always asks Holodex again.

**Watch with subtitles** (under a live stream) plays it in Lumi with live English subtitles; **Subtitles** beside any
video that plays turns them on or off, and **Subtitles for any sound** on the Holodex page covers the rest of this PC. Japanese is
translated, English is shown as it was heard; it takes three clear phrases in a row to change language. It runs locally
(`modules/live_translate.py`): the speakers' own sound -> Silero VAD -> Whisper large-v3-turbo -> one
Ollama model. A line lands about 1.5 to 2.5 s after the phrase ends; it can't be faster than the phrase
itself. Audio stays in memory. Refused in Gaming Mode, stops after 20 minutes without speech.
`LUMI_TRANSLATE=0` removes it, `LUMI_TRANSLATE_MODEL` picks the model.

The **Holodex** page (Apps, or Browse on Home) shows who you follow on Holodex: who is live now, with viewer counts, and
who goes live in the next 24 hours, each with a **Watch** link. When someone you follow goes live,
a notice pops up. Lumi checks every 3 minutes.

Holodex needs an API key, and you set it up once. Lumi never signs in to your Google account.
1. Sign in at holodex.net.
2. Open the account icon, then **Account Settings**, and copy your API key.
3. Add it to `.env`: `HOLODEX_API_KEY=...`
4. Restart Lumi.

Which channels the card shows:
1. Your Holodex favorites. The API key can't read the favorites list itself, so Lumi reads your
   favorites calendar (`holodex.net/favorites.ics`, opened with the same key) once an hour. Then
   Holodex looks up the channel behind each stream in it. Favorite someone on Holodex and they show
   up within the hour. The calendar link contains your key, so Lumi never stores or shows it.
2. Plus any channels you add under **Channels and groups**: a `UC…` id or a youtube.com/channel link.
3. If there are neither, the saved groups listed there (Hololive and Phase Connect by default).

The chips under the header switch the card between **Favorites** and one whole group, like the org
menu on holodex.net: everyone live or starting within 24 hours in Hololive, Phase Connect, Glitch
Star and so on (`GET /api/holodex/org?name=`, cached 2 minutes). The chips are your favorites'
groups (most favorites first) plus the saved groups; add a group by its Holodex name under
**Channels and groups**. The chosen chip is remembered in the browser.

These are saved in `data/tasks/holodex.json`. The card only reads; it never changes your Holodex
account. The ESPN sports tools (`sports_scores`, `sports_pin`) still work in chat, and a pinned
game still shows its score in the top row.

### Sports (chat)

"How are the Rockets doing?" uses `sports_scores`, and "pin the Rockets game" uses `sports_pin`.
The pinned score stays in the top row, and a notice gives the final score. Scores come from
ESPN's public scoreboard, with no account.

### Camera / mic dot and battery

The top row shows a green dot when an app is using the camera and an orange one for the mic,
with the app's name. This comes from the records Windows keeps for Settings > Privacy, and only
apps that are actually running count. On a laptop it also shows the battery level, with a
"Charging" notice when you plug in. Lumi checks every 5 s.

### Bluetooth battery

Headphones and other Bluetooth devices that report a battery level show in the top row
("🎧 Buds 80%"). Lumi checks every 5 minutes.

### GitHub Actions and Claude cloud PRs

Add a token to `.env` as `GITHUB_TOKEN=...`. Use a fine-grained token with Actions read and write,
plus Contents and Pull requests read, for your repos. The card lists the latest workflow runs:
- A failed run has **Re-run** (failed jobs only).
- A passing run has **Deploy**, which asks first and then runs the repo's active workflow with
  "deploy" in its name.

Open pull requests from Claude cloud sessions (`claude/…` branches) are linked underneath. The
repos default to this checkout's `origin`; others go in `data/tasks/github.json`
(`{"repos": ["owner/name"]}`). Only the buttons change anything. Lumi herself only has the
read-only `github_ci_status` tool. Lumi checks every 60 s.

### Windows notifications (opt-in)

With `LUMI_MIRROR_NOTIFICATIONS=1`, toasts from other apps (Discord, Outlook…) also appear under
**Notifications**. Lumi reads a copy of Windows' notification database every 10 s. It keeps the
last 20 in memory only, and starts with what arrives after Lumi starts.

### File shelf, finder and converter

- **Add files:** drop them on the **File shelf** card or click it (50 MB each, 40 files). They
  live in `data/tasks/shelf/`.
- **Convert:** tick files, then press PDF, PNG, JPG or WEBP. "PDF → images" needs PyMuPDF
  (`pip install pymupdf`).
- **Find:** searches your Desktop, Documents, Downloads, Pictures, Videos and Music (OneDrive
  included) by name. **Shelf** copies a result to the shelf, and **Open** opens it in its usual
  app, on this PC only. Programs and scripts are never opened.

### Clipboard history (opt-in)

With `LUMI_CLIPBOARD_SHELF=1`, the last 20 things you copied are listed with a **Copy** button.
They are kept in memory only, and anything that looks like a password, key or token is skipped.

### Reply to Claude Code, hey Claude, Codex

- **Reply:** each item in today's Claude Code recap has a **Reply** button. Lumi resumes that
  session in its folder (`claude -p --resume`), and a notice shows the answer.
- **Hey Claude:** saying or typing "hey Claude, …" (or "ask Claude …") to Lumi works like
  `!claude …`.
- **Codex:** add `notify = ["python", "<repo>/scripts/lumi_codex_notify.py"]` to
  `~/.codex/config.toml`. Codex turns then show in the recap and as notices.

### Approve from the keyboard

With approval cards waiting, **Ctrl+Alt+Y** approves the first one and **Ctrl+Alt+N** denies it.

### Browser extension for AI chat tabs

`extension/` is a small Chrome/Edge/Firefox extension. It tells Lumi when ChatGPT, Claude,
Gemini, DeepSeek, Perplexity or Copilot starts answering, finishes, or needs you.
1. Load `extension/` unpacked at `chrome://extensions` (Developer mode).
2. Copy the pairing token from the **Connections** card in Quick access into the extension's popup.

The Event API accepts `POST /browser` only from an extension origin, and only with that token.
Web pages are still refused. The **Connections** card also shows what else is set up.

### Not ported

- The notch, AirDrop, the fn-key shortcut, Nori and the updater are macOS-only or already covered
  by Lumi (her avatar, voice and the Island).
