# PC control

Tell Lumi what to do and she clicks and types in your apps until it's done, while you watch.

**Just ask her.** Say or type it to Lumi on this PC: "open Notepad and write a packing list", "in Paint, draw a red
circle", "take control and mute Spotify". She starts by herself, shows the bar described below, and tells you how it went.
She takes it as a task when you name an app this PC has, or say "take control", "use my PC" or "on my computer". Other
sentences stay conversation. A plain "click the Save button" out loud needs her name first, so a video can't start
her. Turn this off with **Start when I ask** on the PC control page. Messages from Discord, your stream's viewers or your
phone never start her, and neither does anything she reads.

**From any app:** press **Ctrl+Alt+C** (change it in Settings > Hotkeys). A small bar opens at the bottom of the
screen. Type the task, or say it if your mic is on. She starts in the app you were using and goes to others as she
needs them. A ring marks each spot before she clicks it. The bar stays for the next task, so "now make it blue"
works, and it closes after three minutes without use.

**From the web app:** **Apps > PC control**, on the PC Lumi runs on, never from the phone. It shows a live picture
and every step. Tick the apps she may use, or **Any app she needs**. `!pc <task>` in chat starts one too; `!pc stop`
ends it.

While she works, type a correction in the bar or on the page and she drops what she was deciding and follows it. By
voice she takes only "stop" and sentences that start with her name ("Lumi, use the red one"), so a video or
someone in the room can't steer her.

## Who decides each step

| Choice | Good for | What leaves the PC |
|---|---|---|
| Lumi's own model (`qwen3.5:9b`) | short, simple tasks | nothing |
| Codex | longer tasks | pictures of the apps you allowed, their window titles and control names, to OpenAI, on your ChatGPT plan |
| Claude | longer tasks | the same, to Anthropic, on your Claude plan |

Lumi's own model is small, so after each step it is asked separately whether the steps were right and the task
is finished, and a number that isn't on the screen doesn't count as a result. It can still get things wrong:
Codex is faster and more reliable.

No API key is used. Codex and Claude run with their own tools off: they only pick the next step.

## What happens in a step

She takes a picture of the allowed app (only that app, even if something lies over it) and a list of its
buttons and boxes, asks the AI for the next action, checks it, does it, and looks again. Codex and Claude may
send up to five plain clicks and keystrokes at once; each is still checked, and she looks again as soon as
something new appears. A new app gets up to six seconds to be ready before she uses it, and where Windows lets her read
a text field (never a password) she checks that what she typed arrived. At most 40 steps or
15 minutes. Pictures are never saved; the action journal keeps what was clicked, never what was typed.

## Staying in charge

- **Stop**: Ctrl+Alt+C again, the Stop button, Esc twice, or Ctrl+Alt+M. A question waiting for your OK goes away with it,
  the steps she still had planned are dropped, and typing ends at the current letter.
- **Take over**: the controls are yours until you press Hand back.
- She waits while you use the mouse or keyboard, and looks again before going on.
- She asks before anything that sends, saves, deletes, confirms, or installs, every time, and
  before opening another app unless you allowed any app. You answer with a click on Lumi Island or the page; saying "yes" never counts.
- Passwords, sign-ins and payments are handed to you.

## What she never does

| Windows | Rule |
|---|---|
| Lumi's own windows and web page, password managers, sign-ins, banks, brokers, wallets, other AI apps, system tools, games | not touched |
| Browsers, terminals, code editors, Windows Settings, game stores | look and scroll only |
| Everything else you ticked | click and type |

The checks are in `modules/pc_control.py` (the bar is `modules/pc_bar.py`), not in the prompt, so text on the screen can't change them. It
doesn't run in Gaming Mode or over a fullscreen app. `LUMI_PC_CONTROL=0` turns it off;
`LUMI_PC_CONTROL_MODEL` picks another local vision model.
