# Agent Activity Feed, Event API, and Quick Claude

Inspired by [Cove](https://github.com/jvthomas702/Cove) (MIT), a macOS notch app for people
who run AI agents. Lumi's version lives on the web **Dashboard** and in the **Island**, and
everything stays on this PC unless you turn on phone pings.

| Piece | Where | Module |
|---|---|---|
| Agent Activity Feed | Dashboard (host tabs), Island Pipeline tab | `modules/activity_feed.py` |
| Always allow | Dashboard and Island approval cards | `modules/hitl_server.py` |
| Local Event API + CLI | `http://127.0.0.1:5057`, `scripts/lumi-notify.cmd`, `scripts/lumi-progress.cmd` | `modules/event_server.py`, `scripts/lumi_events.py` |
| Screenshot Shelf | Dashboard | `modules/screenshot_shelf.py` |
| Calendar badge + tool | Dashboard, Island strip, `calendar_next_event` | `modules/calendar_awareness.py` |
| Phone pings (opt-in) | ntfy app | `modules/phone_relay.py` |
| Quick Claude | Floating **✳ Claude** button (Ctrl+Shift+K), Island **Claude** tab, `!claude` | `modules/claude_chat.py` |

`modules/activity_wiring.py` starts all of them at boot. Each one fails soft: if port 5057 is
taken, for example, Lumi still starts and says so in the terminal.

## Agent Activity Feed

While agent mode (`!agent_on`) is working, the feed shows:

- the current step and task, and the tool that's running, with its arguments shortened;
- tools waiting for approval, with **Approve**, **Always allow** and **Deny**;
- a result banner when the run ends: Done, Failed, Stalled or Error, plus Lumi's reply;
- notices and progress bars from the Event API;
- the last 10 runs from `data/tasks/sessions.log`;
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

## Quick Claude

Quick Claude is a chat with your installed Claude Code. It uses your own Claude login, as
described in [claude-code.md](claude-code.md). You can open it three ways:

- the floating **✳ Claude** button, or **Ctrl+Shift+K**, on any page of the web app (host only);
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
