# Lumi: Ask Lumi to fix

A tiny VS Code extension for your local Lumi. On an error or warning, open the lightbulb
(Ctrl+.) and pick **Ask Lumi to fix**, or run **Lumi: Ask Lumi to fix the problem here**.
It sends that one diagnostic and the lines around it (12 above and below by default) to
Lumi's Event API on `127.0.0.1:5057`. Her proposed fix opens as a diff. Nothing changes until
you click **Apply**, and it's only applied if those lines haven't changed since you asked.

Install it by copying this folder into VS Code's extensions folder (no build step), then
reload VS Code (Developer: Reload Window):

```powershell
Copy-Item -Recurse -Force .\extension\vscode-lumi "$env:USERPROFILE\.vscode\extensions\lumi-local.lumi-fix-0.1.0"
```

See `docs/vscode-bridge.md`.
