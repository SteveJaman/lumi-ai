"""
Start Lumi's watchdog (scripts/lumi_service.py) when you sign in to Windows, hidden, so Lumi runs
24/7 and comes back after a reboot.

    python scripts/install_lumi_service.py              register the "Lumi" logon task
    python scripts/install_lumi_service.py --remove     take it out again
    python scripts/install_lumi_service.py --dry-run    print the schtasks command only

It is a Task Scheduler task for your account only ("at log on", no admin rights needed), using
pythonw.exe so no window stays open. Lumi's output goes to data/tasks/service.log. To stop Lumi:
python scripts/lumi_service.py --stop (the task stays, so she starts again at the next sign-in).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from typing import List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASK = "Lumi"


def pythonw() -> str:
    folder = os.path.dirname(sys.executable)
    alt = os.path.join(folder, "pythonw.exe")
    return alt if os.path.isfile(alt) else sys.executable


def create_command() -> List[str]:
    script = os.path.join(ROOT, "scripts", "lumi_service.py")
    action = f'"{pythonw()}" "{script}"'
    return ["schtasks", "/Create", "/TN", TASK, "/TR", action, "/SC", "ONLOGON", "/RL", "LIMITED", "/F"]


def remove_command() -> List[str]:
    return ["schtasks", "/Delete", "/TN", TASK, "/F"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    cmd = remove_command() if args.remove else create_command()
    if args.dry_run:
        print(subprocess.list2cmdline(cmd))
        return 0
    if os.name != "nt":
        print("This installer is for Windows. Run scripts/lumi_service.py from systemd or cron instead.")
        return 1
    r = subprocess.run(cmd, capture_output=True, text=True)
    print((r.stdout or r.stderr).strip())
    if r.returncode == 0 and not args.remove:
        print("Lumi will start at your next sign-in. To start her now without signing out:\n"
              f'  schtasks /Run /TN {TASK}')
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
