"""Connect Claude Code to Lumi: add Lumi's hooks to ~/.claude/settings.json.

  python scripts/install_claude_hooks.py            add (or refresh) the hooks
  python scripts/install_claude_hooks.py --remove   take them out again
  python scripts/install_claude_hooks.py --dry-run  print the result, change nothing

A copy of the old file is saved next to it first (settings.json.lumi-backup-<time>). Other
hooks and settings are left alone; Lumi's entries are the ones whose command runs
lumi_claude_hook.py. Takes effect in Claude Code sessions started afterwards.
"""
import argparse
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "lumi_claude_hook.py")
MARK = "lumi_claude_hook.py"
EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Notification", "Stop",
          "SessionEnd")
TOOL_EVENTS = ("PreToolUse", "PostToolUse", "PermissionRequest")


def settings_path() -> str:
    return os.path.join(os.path.expanduser("~"), ".claude", "settings.json")


def _cmd(python: str, permission: bool) -> str:
    return f'"{python}" "{HOOK}"' + (" --permission" if permission else "")


def strip(settings: dict) -> dict:
    """settings without Lumi's hook entries (and without hook groups left empty)."""
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        return settings
    for event in list(hooks):
        groups = hooks[event] if isinstance(hooks[event], list) else []
        kept = []
        for g in groups:
            inner = [h for h in (g.get("hooks") or []) if MARK not in str(h.get("command", ""))] \
                if isinstance(g, dict) else []
            if inner:
                kept.append({**g, "hooks": inner})
        if kept:
            hooks[event] = kept
        else:
            hooks.pop(event)
    if not hooks:
        settings.pop("hooks")
    return settings


def add(settings: dict, python: str) -> dict:
    settings = strip(settings)
    hooks = settings.setdefault("hooks", {})
    for event in EVENTS + ("PermissionRequest",):
        perm = event == "PermissionRequest"
        group = {"hooks": [{"type": "command", "command": _cmd(python, perm), "timeout": 120 if perm else 5}]}
        if event in TOOL_EVENTS:
            group = {"matcher": "*", **group}
        hooks.setdefault(event, []).append(group)
    return settings


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--remove", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--settings", default=settings_path())
    p.add_argument("--python", default=sys.executable, help="the Python that runs the hook")
    a = p.parse_args(argv)
    try:
        with open(a.settings, "r", encoding="utf-8") as f:
            current = json.load(f)
    except FileNotFoundError:
        current = {}
    except ValueError as e:
        print(f"{a.settings} isn't valid JSON ({e}); fix it first. Nothing changed.")
        return 1
    new = strip(dict(current)) if a.remove else add(json.loads(json.dumps(current)), a.python)
    text = json.dumps(new, indent=2) + "\n"
    if a.dry_run:
        print(text)
        return 0
    os.makedirs(os.path.dirname(a.settings), exist_ok=True)
    if os.path.exists(a.settings):
        backup = f"{a.settings}.lumi-backup-{time.strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(a.settings, backup)
        print(f"Backup: {backup}")
    tmp = a.settings + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, a.settings)
    print("Removed Lumi's Claude Code hooks." if a.remove else
          "Claude Code now reports to Lumi (new sessions). Undo: install_claude_hooks.py --remove")
    return 0


if __name__ == "__main__":
    sys.exit(main())
