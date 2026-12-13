# Desktop pet and thinking states

Lumi Island has a second window: Lumi floating on the desktop with a bubble
above her head showing what she's doing.

## What she shows

`lumi_status` (the Island socket) is `idle`, `thinking`, `tool_use` or `speaking`.
While a tool runs it carries `tool: {tool, kind, label}` from
`modules/tool_status.py` (for example `search` / "Searching the web"). Only the
tool's name is used, never its arguments.

The state comes from `signals.AI_thinking`, `AI_speaking` and `AI_tool`. `AI_tool`
is set by `Prompter._dispatch_tool_call`, which every tool call goes through: chat
mode, the agent harness and the legacy agent loop.

The pet shows a spinning ✳ and "Thinking…", or the tool's icon and label, and
fades the bubble out when she's idle. There is always text beside the icon, and a
quick tool stays up for at least 0.7 s. The top island's status line shows the same
label.

## Where she floats

`modules/desktop_pet.py` picks a spot every 1.5 s and pushes `pet_place` when it changes:

| Spot | When | Where |
|---|---|---|
| `chat` | you sent a message in the last 45 s, or she's thinking or speaking | centre-bottom |
| `terminal` | the context watcher is on, VS Code (or Cursor, Windsurf) is in front and its panel shows the Terminal tab | beside the terminal: just outside the window's right edge, level with the panel, when there's room on the screen; otherwise inside the panel's right end, centred on it |
| `coding` | the context watcher is on (Settings, AI & models, "Notice which app you’re in"; `CONTEXT_WATCHER`) and a code editor (VS Code, Cursor, PyCharm…) is in front | top-right |
| `corner` | otherwise | bottom-right |

The window title is read only while the context watcher is on, and only the spot
name leaves the module.

For `terminal`, `modules/editor_layout.py` reads VS Code's layout through Windows
UI Automation: the editor area and status bar by their ids
(`workbench.parts.editor`, `.statusbar`) and whether the panel's Terminal tab is
selected. It never reads text from the editor or the terminal. The panel's and
window's rectangles go to the island, and `main.rs` (`beside_panel`) places her.
This reading doesn't switch VS Code into its screen reader mode (checked with
`editor.accessibilitySupport` on its default, auto).

`main.rs` `pet_move` glides the window to the spot on a worker thread with
`cubic-bezier(0.25, 1, 0.5, 1)` over 0.9 s, inside the screen's work area so the
taskbar stays clear. `pet.css` adds a slight bob once she's there. With
reduced motion she moves at once, without the bob or the spin.

## Moving her yourself

Drag her anywhere: press on her and move. She stays where you let go, saying "I'll
stay here", and the island keeps that spot (`localStorage` `lumi-island-pet-pin`)
across restarts, as long as it is still on a screen. Double-click her to let her
roam again.

The window is click-through except over her face: `pet.js` reports the face's
rectangle (`pet_hit`), and a thread in `main.rs` turns click-through off only while
the cursor is over it, so the rest of the window never takes a click. Once you've
pressed and moved 4 px, `pet_drag_begin` makes the window follow the real cursor
(the page's own screen coordinates go stale once its window moves) until the left
button is up; then `pet-pinned` [x, y] goes to the island, which sends `pet_place`
spot `pinned` with `at`. Her picture is never draggable, so it can't be dropped on
the desktop as a file.

## Off switches

- Island Home, Lumi's brain card: "Floating Lumi" (`pet_set`, only from Island on
  this PC).
- Web app, Settings, General, "On your desktop": "Floating Lumi" (`desktop_pet`
  in `/api/settings/general`).
- Both save `data/tasks/pet_settings.json` (`{"enabled": bool}`, on by default) and
  tell every island at once.
- `LUMI_PET=0` on Lumi's side wins over both.

She also hides in Gaming Mode, while Island is offline, and on an island paired
to another PC.

## When a terminal command fails

`scripts/lumi_terminal_hook.ps1` wraps your PowerShell prompt. When a command
fails it posts `{"exit", "program"}` to the Event API (`POST /terminal` on
127.0.0.1:5057). It sends only the exit code (for programs) and the program's
bare name, never the rest of the command line, and never waits for Lumi.
`desktop_pet.terminal_failed` then pushes `pet_react` to Island, and the pet
shakes and says it, with a different sticker as the failures pile up:

| In a row (within 3 min) | She says | Sticker |
|---|---|---|
| 1 | "pytest failed (exit 1)" | curious |
| 2 | "pytest again (exit 1)?" | smug |
| 3+ | "3 in a row. Breathe." | annoyed |

When the program that failed then succeeds (within 30 min), the hook sends
`{"ok": true, "program"}` once and she cheers with a hop and a mint outline:
"pytest passed!", "pytest works now!" after two tries, "Finally! pytest
passed" with her laughing sticker after three or more. The streak starts over.
Successes of any other program are never sent, so a `cd` in between doesn't
count and doesn't make her cheer.

Ctrl+C (exit 130 or 0xC000013A, or a stopped cmdlet) isn't a failure. She
reacts at most every 3 s, so a looping script doesn't make her shake
nonstop; the streak still counts every failure. The reaction stays for 5 s,
then she goes back to what she was showing. The shake and the hop are off with
reduced motion. `LUMI_PET=0` turns it off with the pet.

VS Code's shell integration wraps the prompt after your profile loads; the
hook puts itself back on the outside at the first prompt, so it still sees
the result, and VS Code still gets it too.

Install or remove (one marked line in your PowerShell profile; new terminals
only):

    python scripts/install_terminal_hook.py
    python scripts/install_terminal_hook.py --remove

## In Duo

In Duo the pet is whoever is talking: Lux while her line plays, Lumi while hers does, and when
one finishes it turns to the other sister. That's a quick swap with no bubble. Each line tells
the pet who is speaking (`desktop_pet.speaker`, Island `pet_speaker`). While one of them is
writing her line the pet shows her face with the "Thinking…" bubble, and the Island chat's
typing dots carry her avatar: `lumi_status` "thinking" names the `speaker`, from
`signals.duo_thinking` (set by `duo.say`).

## When Lux is on

Switching to **Lux** (the chat's Lumi / Duo / Lux switch, `!lux_on`, or Island Home) turns the
floating pet into her: Lux's own stickers in place of Lumi's, a red glow and bubble edge, and
her own lines when a command fails or passes ("pytest again? lol"). The swap plays a short
spin-pop and a "My turn now" / "I'm back" bubble (no animation with reduced motion). Duo keeps
Lumi on the desktop. Preview it in a browser with `pet.html?lux=1`.
