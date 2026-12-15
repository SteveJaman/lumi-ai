"""
One Lumi at a time. Run before anything binds a port: if Lumi's web port (127.0.0.1:5000) is
already taken, a second copy would boot half-broken (no web app, terminal approvals). When the
taken port belongs to the background copy started at sign-in (scripts/lumi_service.py), offer to
stop it and carry on here; otherwise say what's going on and exit.
"""

from __future__ import annotations

import os
import socket
import sys
import time
from typing import Callable, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASKS = os.path.join(ROOT, "data", "tasks")
PID_PATH = os.path.join(TASKS, "service.pid")
STOP_PATH = os.path.join(TASKS, "service.stop")
PORT = 5000


def port_in_use(port: int = PORT, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def service_running(pid_path: str = PID_PATH) -> bool:
    return os.path.exists(pid_path)


def ensure_single(ask: Optional[Callable[[str], str]] = None, in_use: Callable[[], bool] = port_in_use,
                  watchdog: Callable[[], bool] = service_running, sleep: Callable[[float], None] = time.sleep,
                  stop_path: str = STOP_PATH, wait_s: float = 40) -> str:
    """'free' (go on), 'stopped' (background copy stopped; go on) or 'exit' (don't start)."""
    if not in_use():
        return "free"
    if os.environ.get("LUMI_SERVICE") == "1":       # the watchdog's copy: someone else has the port
        print("Lumi is already running in another window; this background copy will try again later.")
        return "exit"
    if not watchdog():
        print("\nPort 5000 is already in use: another Lumi is probably open in a different window.\n"
              "Close it (or stop whatever uses port 5000), then start Lumi again.")
        return "exit"
    ask = ask or _ask
    print("\nLumi is already running in the background (started at sign-in) at http://127.0.0.1:5000/")
    answer = ask("Stop the background Lumi and run her here instead? [Y/n] ").strip().lower()
    if answer in ("n", "no"):
        print("Leaving the background Lumi running. Open http://127.0.0.1:5000/ to talk to her.")
        return "exit"
    os.makedirs(os.path.dirname(stop_path), exist_ok=True)
    open(stop_path, "w").close()                    # the watchdog checks every second
    print("Stopping the background Lumi...", flush=True)
    waited = 0.0
    while in_use() and waited < wait_s:
        sleep(1.0)
        waited += 1.0
    if in_use():
        print("She didn't stop in time. Try again in a minute, or run: python scripts/lumi_service.py --stop")
        return "exit"
    print("Stopped. She'll start in the background again at your next sign-in.\n")
    return "stopped"


def _ask(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:                                # no console: don't stop anything
        return "n"


def check_or_exit() -> None:
    if ensure_single() == "exit":
        sys.exit(1)


# ── data lock (v1.0.1) ────────────────────────────────────────────
# The port check above catches a second Lumi with a web server. The memory store is what two
# processes actually fight over (ChromaDB's SQLite, the RAG index): "database is locked" and
# lost writes. Whoever opens it holds an OS lock on data/memories/.lumi.lock for its lifetime
# (released by the OS on exit or crash, so nothing goes stale); a second opener gets a warning.

DATA_LOCK = os.path.join(ROOT, "data", "memories", ".lumi.lock")
_held = None


def hold_data_lock(path: str = DATA_LOCK, warn: Callable[[str], None] = print) -> bool:
    """Take the data lock for this process. False (and a warning) if another process holds it."""
    global _held
    if _held is not None:
        return True
    os.makedirs(os.path.dirname(path), exist_ok=True)
    f = open(path, "a+")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        warn("\033[91mWARNING: another Lumi process already has her memory open "
             f"({os.path.dirname(path)}). Two copies writing the same ChromaDB/SQLite files "
             "get 'database is locked' errors and lose memories. Close the other one "
             "(another window, the background service, or a script) and restart.\033[0m")
        return False
    _held = f
    return True


def release_data_lock() -> None:
    """For tests: let go of the lock this process holds."""
    global _held
    if _held is None:
        return
    try:
        if os.name == "nt":
            import msvcrt
            _held.seek(0)
            msvcrt.locking(_held.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    _held.close()
    _held = None
