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
| `coding` | the context watcher is on (Settings, AI & models, "Notice which app you’re in"; `CONTEXT_WATCHER`) and a code editor (VS Code, Cursor, PyCharm…) is in front | top-right |
| `corner` | otherwise | bottom-right |

The window title is read only while the context watcher is on, and only the spot
name leaves the module.

`main.rs` `pet_move` glides the window to the spot on a worker thread with
`cubic-bezier(0.25, 1, 0.5, 1)` over 0.9 s, inside the screen's work area so the
taskbar stays clear. `pet.css` adds a slight bob once she's there. With
reduced motion she moves at once, without the bob or the spin.

## Off switches

- Island settings (the gear): "Floating Lumi on the desktop".
- `LUMI_PET=0` on Lumi's side.

She also hides in Gaming Mode, while Island is offline, and on an island paired
to another PC. The window is click-through, so she never takes a click.
