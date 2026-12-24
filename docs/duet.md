# Lumi Duet: background tasks

Give Lumi a task and she works on it in the background while you do something else, or while
you're away. She searches, reads pages and checks her memory, and when she's done the result shows
up as a notice on the dashboard and on Lumi Island.

    !duet find three cheap flights from Atlanta to Tokyo in March and compare them
    !duet                       list your tasks
    !duet show 3                her steps so far and the result
    !duet steer 3 only nonstop  a note she gets with her next step
    !duet pause 3 · resume 3 · cancel 3

Only you (the host) can give her tasks. You can also give them on the **Tasks** page of the web
app or the **Tasks** tab of Lumi Island.

## The Tasks page and the Tasks tab

Both show your tasks, what she did step by step (and which standing rule let each step through),
her result, and **her browser live** while a task uses it. The web page is in the sidebar (on this
PC only); the Island tab is the checklist icon.

- **Pause / Resume**: she stops before her next step.
- **Steer**: a note she gets with her next step ("only nonstop flights"). On Island, type it in the
  box while a task is running; start with `+` to queue a new task instead.
- **Take over**: she pauses and the browser is yours. Click, scroll and type in the picture (on
  Island, the box types into her page). Use it for a login, a bot check or anything she must not
  do. **Hand back** and she carries on, told to look at the page again first.
- **Cancel**.
- **Standing rules** (web page): pick allow / ask first / deny for each tool.

The picture streams only while the page or tab is open, about 3 frames a second, and stops a few
seconds after you close it. The live browser and Take over work only on this PC, not over the
remote Island or the tunnel.

### Read-only while she works alone

While a task drives her browser by itself, every request that isn't a read (`POST`, `PUT`,
`DELETE` and the like) is blocked, so no form is ever sent even if a page tries. The page and the
Island tab say "Read-only: no forms can be sent". Take over lifts it until you hand back; it's off
when no task is running.

Runs you started from the chat in agent mode are listed there too, with the same Pause, Cancel and Steer
(`modules/agents.py`). There is one agent engine, `modules/harness/`; agent mode, background tasks and teams are ways into it.

## What she can and can't do

A background task only gets read-only tools: web search, her own browser (open a page, read it,
scroll, go back), memory and the library. She can't click, type, log in, fill in forms or buy
anything, so no form is ever submitted. If a task needs that, she says so in her result.

Every tool call goes through the **standing rules** first:

| Rule | What happens | Default for |
|---|---|---|
| allow | runs | reading tools: search, pages, memory, library, read-only files, signal scans |
| ask | an Approve / Reject card on the web app, Island or phone; nothing runs until you approve | writing files, running commands, sending anything, saving a report |
| deny | refused | anything outside her background tool set |

`!duet rules` shows your rules; `!duet allow|ask|deny <tool>` sets one, `!duet reset <tool>`
removes it. Rules can always make a tool stricter. Writing, running and sending can never be set to
allow. `save_report`, which writes only to `data/tasks/duet_reports/`, can be.

If you don't answer an approval card within 15 minutes, she carries on without that step and says
so in her result.

## Sharing the PC

A task waits while **Gaming Mode** is on and while she's answering you, so it never competes with
you or a game for the GPU. It uses the daily model from `LUMI.md` (`qwen3.5:9b`) and lets it unload
2 minutes after its last step. Tasks run one at a time; inside a team, up to two looking-up steps that don't need each
other run side by side, and anything that writes files runs alone. A task still running when Lumi stops starts
over at the next boot. A task gets up to 40 steps and 30 minutes of work; time spent waiting
(paused, Gaming Mode, Take over) doesn't count.

## The daily brief

A **morning brief**, an **evening brief** and a **welcome back** when you return to the PC. Each
is one card at the top of Lumi Island's Home tab (and a notice on the dashboard, and a message in
the chat), with:

- background tasks that finished or stopped since you last saw them (tap one to open it in the
  Tasks tab) and how many are still going;
- what she read up on by herself while you were away (tap to ask her about it);
- today's events from Google Calendar and your class calendar (tomorrow's in the evening; tap
  for the Join link or the calendar), assignments due soon;
- unread mail (from what Lumi already has, nothing is fetched), running timers;
- a few headlines in the morning.

The daily model writes the opening line in her voice. If it fails, a plain line is used, so the
lists always arrive. Each task result and note is in one brief only. A calendar or mailbox that
isn't connected is left out, rather than reported as empty.

**When:**

| Brief | Fires |
|---|---|
| Morning | the first time you're at the PC between 08:00 and 12:00 |
| Evening | the first time you're at the PC between 21:00 and midnight |
| Welcome back | when you come back after 45 minutes with no keyboard or mouse input, only if there's something to tell you; at most every 2 hours, not within an hour of another brief |

Nothing fires in Gaming Mode or while she's talking; it waits until both are over.

**Settings:** the **Times** link on the card, or in chat:

    !brief                  a brief now
    !brief settings
    !brief morning 7:30     (or off)
    !brief evening 9pm      (or off)
    !brief idle 60          minutes away before a welcome back (or off)
    !brief off · on

`LUMI_BRIEF=0` turns the scheduler off. Code: `modules/daily_brief.py`.

## Chats, groups and projects

**New chat** in the web sidebar (or **+** in Lumi Island's chat tab) starts a separate conversation. It
names itself after your first message; the chat's menu renames, pins, moves or deletes it. Her
long-term memory and mood are the same in every chat. One you never write in isn't kept.

- **Group chat** (the button beside New chat): 2 to 5 of Lumi, Lux and your own personas. Name one and
  only they answer. Lumi + Lux is the usual Duo.
- **Project**: a folder of chats with its own instructions, which she follows in every chat inside it,
  and its own agent team.
- **Agent team** (top of any chat): what you send becomes a background job. An orchestrator plans up to
  six steps, gives each to an agent (researcher, librarian, coder, writer, checker, or the ones you set),
  and posts the answer in that chat. You can pause or cancel it there or in Tasks. Agents run one at a
  time and share one local model. They can read the files in Lumi's folder. The coder (and your own agents, if
  you tick "Can change files and run commands") also makes and changes files and runs commands: each one shows
  its card first, with the diff, and no standing rule can skip that. Locked files stay locked (the approval gate,
  money and PC control, hooks, state, secrets).
- **What they think**: the panel over the message box shows the thoughts of the agent at work as it writes them,
  with what it searched, read and changed in between; click another agent to see its own. The finished answer
  keeps them under "What the team was thinking". Only on this PC, never on the phone, and no agent sees
  another's thoughts. It makes a run slower; set Thinking to low to go without.

In chat: `!chat` lists them, `!chat new`, `!chat <name>`. A phone can open and start chats. You can't
switch while she's answering. Voice and Discord go into whichever chat is open.

The old #general, #research, #coding and #gaming channels became ordinary chats with their messages.
The Office page shows every team at work, a room per chat ([how it's built](architecture.md#the-offices-rooms)).

Code: `modules/chats.py`, `modules/group_chat.py`, `modules/team.py`, `web/chats.js`, `web/team_thinking.js`.

## Storage

- `data/tasks/duet_tasks.db` (SQLite, schema v3): `tasks`, `task_steps`, `standing_rules`,
  `chats`, `projects`, `channel_history` (each closed chat's messages) and `meta` (the open chat).
- `data/tasks/duet/<id>.json`: each task's harness DAG.
- `data/tasks/duet_reports/`: reports she saved, after you approved them.
- `data/tasks/brief_settings.json`, `data/tasks/briefs.json`: brief times and the last 20 briefs.

None of these are committed. `LUMI_DUET=0` turns the worker off.

## Tests

    C:/Users/anguy/anaconda3/envs/lumi/python.exe -m pytest tests/test_duet_agent.py tests/test_lumi_browser.py tests/test_daily_brief.py tests/test_chats.py -q

They include a sample background research task: a fake model searches, reads a page, asks to
save a report (approved, then declined) and finishes.

## Live browser card

With `LUMI_LIVE_BROWSER=1` (off by default) the model's browser calls (`web_search`, `browse_url`,
`browser_click`, `browser_type`, `browser_scroll`, `browser_back`, `browser_read`) open a Live browser
card in the chat: the address, the page as a picture (up to `LUMI_LIVE_BROWSER_FPS` a second, only while the
card is on screen), and who is in control. "Lumi is controlling" shows while an action runs.

- **Take over** gives you the browser: click, type, scroll, Back, Reload or type an address. Her browser tools
  answer with an error meanwhile. **Hand back** returns it. **Close** ends the view (the browser stays open).
- The card shows "Loading the page" until the first picture. If pictures stop for 5 seconds you see
  "Browser stream dropped" with a Reconnect button.
- The view closes after `LUMI_LIVE_BROWSER_MAX_SESSION_MIN` (15) minutes.
- Pictures are not saved, not in the history and not seen by the model. Cookies and storage are never read.
- Your input uses the same code as the Browser page and works only on this PC (login, same origin, CSRF).

Safety rules while the live view is on:

- `data/tasks/browser_domains.json`: `{"allow": [...], "deny": [...]}`. Deny always wins. A site on neither
  list asks first with an approval card (never "always allow"). Private and local addresses stay refused.
- She never types into a password field (`type=password`, `autocomplete` password, or a name like pwd or cvv).
  Take over to type it yourself.
- A click or Enter that submits a form that isn't a plain GET asks first, every time.
- Click, type, scroll and back are still harness-only; this does not add tools to chat mode.
