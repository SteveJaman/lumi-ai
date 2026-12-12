"""
Add (or remove) Lumi's terminal hook in your PowerShell profile, so the desktop
pet reacts when a command fails (scripts/lumi_terminal_hook.ps1).

    python scripts/install_terminal_hook.py           # add it
    python scripts/install_terminal_hook.py --remove  # take it out
    python scripts/install_terminal_hook.py --status

It adds one marked line that dot-sources the hook, to the profile of Windows
PowerShell and, if installed, PowerShell 7. Nothing else in the profile is
touched. New terminals pick it up; open ones don't.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

MARK = "# lumi-terminal-hook"
HOOK = Path(__file__).resolve().parent / "lumi_terminal_hook.ps1"


def hook_line(hook: Path = HOOK) -> str:
    return f'if (Test-Path "{hook}") {{ . "{hook}" }}  {MARK}'


def add(text: str, hook: Path = HOOK) -> str:
    """The profile text with the hook line (once, at the end)."""
    kept = remove(text)
    if kept and not kept.endswith("\n"):
        kept += "\n"
    return kept + hook_line(hook) + "\n"


def remove(text: str) -> str:
    """The profile text without the hook line."""
    lines = text.splitlines(keepends=True)
    return "".join(l for l in lines if MARK not in l)


def profiles() -> list[Path]:
    out = []
    for exe in ("powershell", "pwsh"):
        if not shutil.which(exe):
            continue
        try:
            p = subprocess.run([exe, "-NoProfile", "-Command", "$PROFILE.CurrentUserCurrentHost"],
                               capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception:
            continue
        if p:
            out.append(Path(p))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--remove", action="store_true")
    g.add_argument("--status", action="store_true")
    args = ap.parse_args(argv)
    found = profiles()
    if not found:
        print("No PowerShell found.")
        return 1
    for prof in found:
        raw = prof.read_bytes() if prof.exists() else b""
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig", errors="replace")
        if args.status:
            print(f"{prof}: {'on' if MARK in text else 'off'}")
            continue
        new = remove(text) if args.remove else add(text)
        if new == text:
            print(f"{prof}: unchanged")
            continue
        prof.parent.mkdir(parents=True, exist_ok=True)
        prof.write_text(new, encoding="utf-8-sig" if bom else "utf-8")
        print(f"{prof}: hook {'removed' if args.remove else 'added'}")
    if not args.status:
        print("Open a new terminal for it to take effect.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
