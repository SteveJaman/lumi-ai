# VS Code bridge: Ask Lumi to fix

On an error or warning in VS Code, Lumi proposes a fix that you review as a diff.

## Install

The extension is plain JavaScript in `extension/vscode-lumi/` (no build, no dependencies).
Copy it into VS Code's extensions folder and reload the window:

```powershell
Copy-Item -Recurse -Force .\extension\vscode-lumi "$env:USERPROFILE\.vscode\extensions\lumi-local.lumi-fix-0.1.0"
```

## Use

Put the cursor on a squiggle, press Ctrl+. and pick **Ask Lumi to fix**, or run **Lumi: Ask
Lumi to fix the problem here**. The fix opens as a diff with Apply / Dismiss. Apply writes only
if those lines are still what was sent; otherwise nothing changes.

## What's sent and where

- The extension sends one diagnostic (message, severity, source, code, line) and the lines
  around it (12 above and below, setting `lumi.contextLines`) to `POST /ide/diagnostic` on
  Lumi's Event API, `127.0.0.1:5057` (setting `lumi.port`). The Event API's checks apply:
  loopback only, Host must be local, requests from web pages (Origin / Sec-Fetch-Site) refused,
  JSON only, 16 KB cap.
- Lumi never opens the file. Only its base name reaches the model.
- She asks the roster's Coder (`qwen2.5-coder:7b`, else LUMI.md `agent_model`) once for the
  smallest fix as JSON. One fix runs at a time, three can wait, and jobs expire after 30 min.
  Refused in Gaming Mode. A notice appears in the activity feed when it's ready.
- The extension polls `GET /ide/fix/<id>` → `{status: pending|ready|failed, explanation,
  replacement, start_line, end_line}`.

Code: `modules/ide_bridge.py`, `modules/event_server.py`, `extension/vscode-lumi/`.
