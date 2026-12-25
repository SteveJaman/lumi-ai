# Voice mode on a hotkey, with on-demand agent work

Status: plan, built in stages on branch `feature/voice-hotkey`.

## What the user gets

- **Left Alt + Right Alt together** starts a voice conversation with Lumi. Pressing them again ends it.
- Voice conversation answers fast, with no tools, like a chat app's voice mode.
- **Agent work is on demand.** Saying "go find…", "use your tools to…" or "agent:" runs one agent task for
  that request, without turning agent mode on for everything. Lumi says "On it." straight away.
- **Stop** during agent work: press the Alt chord again, or say "stop" / "cancel that". The agent stops
  between steps and says what it had done.
- Approvals do not change. Anything that writes, sends, buys, deletes, clicks a risky thing or runs a command
  still asks first, in every mode.

## What already exists (reused, not rebuilt)

| Piece | Where | Used for |
|---|---|---|
| Call mode: mic stays open, barge-in, timer, hang up | `modules/call_mode.py` `CallSession.start/end` | the voice conversation itself |
| Global key listening with pynput | `modules/screen_lasso.py` (`pynput.keyboard`) | the chord |
| The chat model (`gemma4:12b-it-qat` since v1.10.2, before it `qwen2.5:7b-instruct`; kept 10 min) | `modules/router.py` roster, CASUAL | voice conversation answers |
| Agent harness, one turn | `Prompter.run_agent_turn` / `_run_harness_turn` | agent work |
| Force agent for one turn | `force_agent` in the prompter turn loop | handoff |

## What is new

1. `modules/voice_hotkey.py`
   - `ChordDetector`: pure logic. Both Alt keys down within 150 ms, no other key while they are held,
     fires once per press, re-arms after both are released. Auto-repeat and Alt+Tab, Alt+Shift+C and
     similar combos never fire it.
   - `VoiceHotkey`: a pynput listener that feeds the detector. A chord toggles the call. A chord during
     agent work cancels the agent run.
   - Switch: `LUMI_VOICE_HOTKEY` (default on for the desktop, off in tests). `LUMI_CALL_MODE=0` also turns it off.
2. Handoff phrases: `modules/voice_handoff.py`
   - `wants_agent(text)`: true only for clear requests for tools ("go …", "use your tools", "agent:",
     "look up … on my computer" and the like). Plain questions stay in chat.
   - The prompter sends that one turn through the agent path with an immediate spoken acknowledgement.
3. Cancel for the agent harness (`modules/harness/loop.py`, on this branch)
   - A cancel flag checked before each model call and each tool call. A tool already running finishes or
     times out (its own deadline still applies). The run ends with `termination_reason = "cancelled"`
     and the reply says what finished.
4. "Stop" and "cancel that" in call mode, and the chord, both set the cancel flag when agent work is running.

## Known limits (stated up front)

- While agent work runs, other voice turns wait until it finishes or is cancelled.
- Pressing Alt alone shows Firefox's menu bar. The chord is designed so a real chord does not trigger the
  menu; this is tested live and noted if it still happens.
- The mic can't be tested by sending a real voice here. Voice turns are tested with the same text path the
  mic feeds, and the chord is tested by sending real Alt key presses on this PC.
- Speed: measured from `[Turn]` timing lines before and after; no latency claim until then.

## Tests

- `tests/test_voice_hotkey.py`: chord timing, other keys cancelling it, repeats, re-arm, toggle start/end,
  cancel during agent work, switch off.
- `tests/test_voice_handoff.py`: which messages go to the agent and which stay in chat.
- `tests/test_harness_cancel.py`: the harness stops between steps with a fake model and tools.
- Live: real Alt chord on this PC (start, end, chord during a fake long run), then the full suite.
