# Lumi v1.8.0

Lumi can work on code now, alone or with her agent team, and you see each change before it happens.

## New

- **She can code.** Ask her to change something in Lumi's folder and she reads the files, edits them and runs the tests.
  Changes to her own code always ask first, and the card shows exactly what will change.
- **The agent team works on files.** In a chat with the team on, the Coder can make and change files and run commands,
  and the Checker looks over the result. Every change and command asks you. The list of changed files under the answer
  comes from what was really written.
- **See what the team thinks.** Each agent's thoughts show in the chat as they are written, and stay folded above the
  finished answer. Only on this PC, never on your phone. Thinking level low turns it off and is faster.

## Changed

- **Any program, with your OK.** Lumi used to be limited to a fixed list of commands. Anything outside it now always
  shows its card, even in YOLO mode.
- **A better coding model.** Code now uses `qwen3.5:9b` with four times the reading room.
- **One Claude tab in the Island**, with a switch between Claude and Codex.

## Fixed

- **Keys stay private.** Her file tools can no longer open or search `.env`, saved keys and tokens, her memories or her
  browser profiles. A command that names a key file asks first.
- **Approval cards show the whole command.** One too long to show is refused.
- The team no longer repeats the same search, makes results up, or counts unfinished work as done.
- She no longer opens a file in her own folder as a web page.

## Good to know

- Small edits work best. In our tests she got 10 of 10 short edit jobs right, but a full new theme took the team about
  15 minutes and still needed fixes by hand.
- The approval system, money and PC-control code, secrets and the installer stay locked to her file tools.

Full list: [CHANGELOG.md](../../CHANGELOG.md).
