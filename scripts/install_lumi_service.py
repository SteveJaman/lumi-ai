"""
Start Lumi's watchdog (scripts/lumi_service.py) when you sign in, hidden, so Lumi runs whenever
the computer is on and comes back after a restart or a night switched off.

    python scripts/install_lumi_service.py              start Lumi at sign-in
    python scripts/install_lumi_service.py --remove     stop doing that
    python scripts/install_lumi_service.py --status     show whether it is set up
    python scripts/install_lumi_service.py --dry-run    print what would be registered

It adds a "Lumi" value to your account's Run list (HKCU\\Software\\Microsoft\\Windows\\
CurrentVersion\\Run), the same place apps like Discord use. That needs no admin rights (a Task
Scheduler logon task would). pythonw.exe keeps it windowless; Lumi's output goes to
data/tasks/service.log. Turn it off any time in Settings > Apps > Startup, or with --remove.
To stop Lumi now: python scripts/lumi_service.py --stop.

macOS: a launchd agent, ~/Library/LaunchAgents/ai.lumi.service.plist (RunAtLoad).
Linux: a systemd user unit, ~/.config/systemd/user/lumi.service (enabled), or, without systemd,
an autostart entry, ~/.config/autostart/lumi.desktop. None of them needs root.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Lumi"
LABEL = "ai.lumi.service"
SERVICE = os.path.join(ROOT, "scripts", "lumi_service.py")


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


# ── macOS and Linux ─────────────────────────────────────────────────────

def unix_paths(home: str) -> dict:
    return {
        "plist": os.path.join(home, "Library", "LaunchAgents", f"{LABEL}.plist"),
        "unit": os.path.join(home, ".config", "systemd", "user", "lumi.service"),
        "desktop": os.path.join(home, ".config", "autostart", "lumi.desktop"),
    }


def launchd_plist(python: str = None) -> str:
    python = python or sys.executable
    args = "".join(f"\n    <string>{escape(a)}</string>" for a in (python, SERVICE))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key>
  <array>{args}
  </array>
  <key>WorkingDirectory</key><string>{escape(ROOT)}</string>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Interactive</string>
</dict>
</plist>
"""


def systemd_unit(python: str = None) -> str:
    python = python or sys.executable
    return f"""[Unit]
Description=Lumi, your AI companion (watchdog)
After=network-online.target

[Service]
Type=simple
WorkingDirectory={ROOT}
ExecStart="{python}" "{SERVICE}"
ExecStop="{python}" "{SERVICE}" --stop
Restart=on-failure

[Install]
WantedBy=default.target
"""


def desktop_entry(python: str = None) -> str:
    python = python or sys.executable
    return f"""[Desktop Entry]
Type=Application
Name=Lumi
Comment=Start Lumi, your AI companion
Exec="{python}" "{SERVICE}"
Path={ROOT}
Terminal=false
X-GNOME-Autostart-enabled=true
"""


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def unix_status(platform: str, home: str) -> str:
    p = unix_paths(home)
    for key in (("plist",) if platform == "darwin" else ("unit", "desktop")):
        if os.path.isfile(p[key]):
            return p[key]
    return ""


def unix_install(platform: str, home: str, runner=subprocess.run, have=shutil.which) -> str:
    """Register Lumi to start at login; returns the file written. Never starts a second copy now."""
    p = unix_paths(home)
    if platform == "darwin":
        _write(p["plist"], launchd_plist())
        return p["plist"]          # RunAtLoad: launchd starts it at the next login
    if have("systemctl"):
        _write(p["unit"], systemd_unit())
        runner(["systemctl", "--user", "daemon-reload"], check=False)
        runner(["systemctl", "--user", "enable", "lumi.service"], check=False)
        return p["unit"]
    _write(p["desktop"], desktop_entry())
    return p["desktop"]


def unix_remove(platform: str, home: str, runner=subprocess.run, have=shutil.which) -> bool:
    p, removed = unix_paths(home), False
    if platform != "darwin" and os.path.isfile(p["unit"]) and have("systemctl"):
        runner(["systemctl", "--user", "disable", "lumi.service"], check=False)
    for key in ("plist", "unit", "desktop"):
        try:
            os.remove(p[key])
            removed = True
        except OSError:
            pass
    return removed


def main(argv=None, winreg=None, platform=None, home=None, runner=subprocess.run, have=shutil.which) -> int:
    ap = argparse.ArgumentParser(description="Start Lumi when you sign in.")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--remove", action="store_true")
    g.add_argument("--status", action="store_true")
    g.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    platform = platform or sys.platform
    if winreg is None and not platform.startswith("win"):
        home = home or os.path.expanduser("~")
        if args.dry_run:
            print(launchd_plist() if platform == "darwin" else systemd_unit())
            return 0
        if args.status:
            where = unix_status(platform, home)
            print(f"Starts at login: {'yes' if where else 'no'}" + (f"\n  {where}" if where else ""))
            return 0
        if args.remove:
            print("Removed: Lumi won't start at login." if unix_remove(platform, home, runner, have) else "It wasn't set up.")
            return 0
        where = unix_install(platform, home, runner, have)
        print(f"Lumi will start at every login (log in data/tasks/service.log).\n  {where}\n"
              "Turn it off with: python scripts/install_lumi_service.py --remove")
        return 0
    if args.dry_run:
        print(f"HKCU\\{RUN_KEY}\\{NAME} = {run_command()}")
        return 0
    if winreg is None:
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
