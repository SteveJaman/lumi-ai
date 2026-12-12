# Lumi Duet: background tasks

Give Lumi a task and she works on it in the background while you do something else, or while
you're away. She searches, reads pages and checks her memory, and when she's done the result shows
up as a notice on the dashboard and on Lumi Island.

    !duet find three cheap flights from Atlanta to Tokyo in March and compare them
    !duet                       list your tasks
    !duet show 3                her steps so far and the result
    !duet steer 3 only nonstop  a note she gets with her next step
    !duet pause 3 · resume 3 · cancel 3

Only you (the host) can give her tasks.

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
2 minutes after its last step. Tasks run one at a time. A task still running when Lumi stops starts
over at the next boot.

## Storage

- `data/tasks/duet_tasks.db` (SQLite): `tasks`, `task_steps`, `standing_rules`, `channels`
  (`#general`, `#research`, `#coding`, `#gaming`, for the channel switcher to come).
- `data/tasks/duet/<id>.json`: each task's harness DAG.
- `data/tasks/duet_reports/`: reports she saved, after you approved them.

None of these are committed. `LUMI_DUET=0` turns the worker off.

## Not yet

- The Tasks / Duet drawer on Lumi Island and the web app, with her browser live (2–4 frames a
  second while the drawer is open), **Pause**, **Steer** and **Take Over** buttons.
- The morning / evening brief and the check-in when you come back.
- Channels in the chat sidebar.

## Tests

    C:/Users/anguy/anaconda3/envs/lumi/python.exe -m pytest tests/test_duet_agent.py -q

They include a sample background research task: a fake model searches, reads a page, asks to
save a report (approved, then declined) and finishes.
