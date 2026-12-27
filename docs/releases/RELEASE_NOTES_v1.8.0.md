# Lumi 1.8.0
December 23, 2026

This update lets Lumi and her agent team edit code and run commands, and shows you every change before it happens.

## Coding
- **Lumi can edit code.** Ask for a change in her folder and she reads the files, edits them and runs the tests. Changes to her own code always ask first and show exactly what will change.
- **Agent team.** The Coder changes files and runs commands, and the Checker reviews the result. Each change asks you first, and the list of changed files comes from what was really written.
- **Agent thoughts** show in the chat while they work, on this PC only.
- Any program can run with your approval. Before, only a fixed list was possible.
- Coding uses `qwen3.5:9b`, which can read four times as much at once.

## Island
- Claude and Codex share one tab.

## Bug fixes
- Lumi's file tools can no longer open saved keys, tokens, her memories or browser profiles.
- Approval cards show the whole command. One that is too long to show is refused.
- The team no longer repeats a search, makes up results or counts unfinished work as done.

## Known issues
- Small edits work best: 10 of 10 short jobs succeeded in our tests. A full new theme took about 15 minutes and still needed fixes by hand.
