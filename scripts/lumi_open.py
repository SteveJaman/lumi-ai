"""
Open Lumi: start her watchdog if she isn't running, wait for the web app, open it in the browser.

    python scripts/lumi_open.py              what the Start menu / app shortcut runs
    python scripts/lumi_open.py --no-browser start her only

A first-time user lands on the setup page (the web app sends anyone to /setup until the first
account exists). Works on Windows, macOS and Linux; never starts a second watchdog.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PID_PATH = os.path.join(ROOT, "data", "tasks", "service.pid")
URL = os.environ.get("LUMI_OPEN_URL", "http://127.0.0.1:5000/")


def web_up(url: str = URL, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return True
    except urllib.error.HTTPError:
        return True                      # answered (a redirect to /login or /setup counts)
    except Exception:
        return False


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return code.value == 259                                        # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def watchdog_running(path: str = PID_PATH) -> bool:
    try:
        with open(path, encoding="utf-8") as f:
            return pid_alive(int(f.read().strip() or 0))
    except (OSError, ValueError):
        return False


def background_python() -> str:
    exe = sys.executable
    if os.name == "nt":
        alt = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.isfile(alt):
            return alt
    return exe


def start_watchdog(popen=subprocess.Popen) -> None:
    cmd = [background_python(), os.path.join(ROOT, "scripts", "lumi_service.py")]
    if os.name == "nt":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        popen(cmd, cwd=ROOT, creationflags=flags, stdin=subprocess.DEVNULL,
              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    else:
        popen(cmd, cwd=ROOT, start_new_session=True, stdin=subprocess.DEVNULL,
              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)


def main(argv=None, *, up=web_up, running=watchdog_running, start=start_watchdog,
         open_url=webbrowser.open, sleep=time.sleep, wait_s: float = 180.0) -> int:
    ap = argparse.ArgumentParser(description="Start Lumi if needed and open her web app.")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)
    if not up():
        if not running():
            print("Starting Lumi…")
            start()
        waited = 0.0
        while not up() and waited < wait_s:
            sleep(2.0)
            waited += 2.0
        if not up():
            print("Lumi is still starting; the page will load once she's up "
                  f"(log: {os.path.join(ROOT, 'data', 'tasks', 'service.log')}).")
    if not args.no_browser:
        open_url(URL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
