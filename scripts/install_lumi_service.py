"""
Start Lumi's watchdog (scripts/lumi_service.py) when you sign in to Windows, hidden, so Lumi runs
whenever the PC is on and comes back after a restart or a night switched off.

    python scripts/install_lumi_service.py              start Lumi at sign-in
    python scripts/install_lumi_service.py --remove     stop doing that
    python scripts/install_lumi_service.py --status     show whether it is set up
    python scripts/install_lumi_service.py --dry-run    print what would be registered

It adds a "Lumi" value to your account's Run list (HKCU\\Software\\Microsoft\\Windows\\
CurrentVersion\\Run), the same place apps like Discord use. That needs no admin rights (a Task
Scheduler logon task would). pythonw.exe keeps it windowless; Lumi's output goes to
data/tasks/service.log. Turn it off any time in Settings > Apps > Startup, or with --remove.
To stop Lumi now: python scripts/lumi_service.py --stop.
"""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Lumi"


def pythonw() -> str:
    folder = os.path.dirname(sys.executable)
    alt = os.path.join(folder, "pythonw.exe")
    return alt if os.path.isfile(alt) else sys.executable


def run_command() -> str:
    """The command Windows runs at sign-in."""
    return f'"{pythonw()}" "{os.path.join(ROOT, "scripts", "lumi_service.py")}"'


def current(winreg) -> str:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, NAME)[0]
    except OSError:
        return ""


def install(winreg) -> str:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, run_command())
    return current(winreg)


def remove(winreg) -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, NAME)
        return True
    except OSError:
        return False


def main(argv=None, winreg=None) -> int:
    ap = argparse.ArgumentParser(description="Start Lumi when you sign in to Windows.")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--remove", action="store_true")
    g.add_argument("--status", action="store_true")
    g.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if args.dry_run:
        print(f"HKCU\\{RUN_KEY}\\{NAME} = {run_command()}")
        return 0
    if winreg is None:
        if os.name != "nt":
            print("This installer is for Windows. On macOS/Linux, run scripts/lumi_service.py from "
                  "launchd or a systemd user unit.")
            return 1
        import winreg as winreg_mod
        winreg = winreg_mod
    if args.status:
        cmd = current(winreg)
        print(f"Starts at sign-in: {'yes' if cmd else 'no'}" + (f"\n  {cmd}" if cmd else ""))
        return 0
    if args.remove:
        print("Removed: Lumi won't start at sign-in." if remove(winreg) else "It wasn't set up.")
        return 0
    install(winreg)
    print("Lumi will start at every sign-in (hidden; log in data/tasks/service.log).\n"
          "Turn it off any time in Settings > Apps > Startup, or with --remove.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
