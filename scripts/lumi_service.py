"""
Keep Lumi running 24/7: start main.py, and start it again if it stops.

    python scripts/lumi_service.py            run in this terminal (Ctrl+C stops Lumi and the watchdog)
    python scripts/lumi_service.py --stop     ask a running watchdog to stop Lumi and exit

scripts/install_lumi_service.py registers this as a Windows logon task, so Lumi comes back
after a reboot without a terminal open. Lumi's output goes to data/tasks/service.log (the last
5 MB are kept, the older half moves to service.log.1).

Restarts wait 5 s, doubling up to 5 min while Lumi keeps crashing quickly; a run that lasted
10 minutes resets the wait. Creating data/tasks/service.stop (what --stop does) ends it.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from typing import Callable, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASKS = os.path.join(ROOT, "data", "tasks")
LOG_PATH = os.path.join(TASKS, "service.log")
STOP_PATH = os.path.join(TASKS, "service.stop")
PID_PATH = os.path.join(TASKS, "service.pid")
LOG_MAX = 5 * 1024 * 1024
FIRST_WAIT, MAX_WAIT, HEALTHY_RUN = 5.0, 300.0, 600.0


def python_exe() -> str:
    """The console python next to the one running this (pythonw.exe -> python.exe)."""
    exe = sys.executable
    folder, name = os.path.split(exe)
    if name.lower() == "pythonw.exe":
        alt = os.path.join(folder, "python.exe")
        if os.path.isfile(alt):
            return alt
    return exe


def lumi_command(extra: Optional[List[str]] = None) -> List[str]:
    return [python_exe(), "-u", os.path.join(ROOT, "main.py"), "--audio", "local", *(extra or [])]


def next_wait(wait: float, ran_for: float) -> float:
    """How long to wait before the next start."""
    if ran_for >= HEALTHY_RUN:
        return FIRST_WAIT
    return min(MAX_WAIT, max(FIRST_WAIT, wait * 2))


def rotate(path: str = LOG_PATH, limit: int = LOG_MAX) -> None:
    try:
        if os.path.getsize(path) > limit:
            os.replace(path, path + ".1")
    except OSError:
        pass


def log(msg: str) -> None:
    os.makedirs(TASKS, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(f"[service {time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")


def stop_requested() -> bool:
    return os.path.exists(STOP_PATH)


def run_forever(command: Optional[List[str]] = None, spawn: Callable = subprocess.Popen,
                sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.time,
                max_starts: Optional[int] = None) -> int:
    """Start Lumi, restart it when it exits, until service.stop appears. Returns the start count."""
    command = command or lumi_command()
    try:
        os.remove(STOP_PATH)
    except OSError:
        pass
    os.makedirs(TASKS, exist_ok=True)
    with open(PID_PATH, "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))
    wait, starts = FIRST_WAIT, 0
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "LUMI_SERVICE": "1"}
    while not stop_requested() and (max_starts is None or starts < max_starts):
        rotate()
        starts += 1
        log(f"starting Lumi (start #{starts})")
        began = clock()
        with open(LOG_PATH, "ab") as out:
            proc = spawn(command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                         env=env, **kw)
            code = None
            while code is None:
                code = proc.poll()
                if code is None:
                    try:
                        stop = stop_requested()
                        if not stop:
                            sleep(1.0)
                            continue
                    except KeyboardInterrupt:          # Ctrl+C: Lumi has no console of its own
                        stop = True
                    if stop:
                        open(STOP_PATH, "w").close()
                        log("stop requested: stopping Lumi")
                        proc.terminate()
                        try:
                            proc.wait(timeout=20)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                        code = proc.wait()
                        break
        ran_for = clock() - began
        if stop_requested():
            break
        wait = next_wait(wait, ran_for)
        log(f"Lumi exited with code {code} after {int(ran_for)} s; restarting in {int(wait)} s")
        end = clock() + wait
        while clock() < end and not stop_requested():
            sleep(1.0)
    log("watchdog stopped")
    try:
        os.remove(PID_PATH)
    except OSError:
        pass
    return starts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Keep Lumi running 24/7.")
    ap.add_argument("--stop", action="store_true", help="stop a running watchdog and Lumi")
    args = ap.parse_args(argv)
    if args.stop:
        os.makedirs(TASKS, exist_ok=True)
        open(STOP_PATH, "w").close()
        print("Asked the watchdog to stop Lumi (it checks every second).")
        return 0
    try:
        run_forever()
    except KeyboardInterrupt:
        open(STOP_PATH, "w").close()
        log("stopped from the keyboard")
    return 0


if __name__ == "__main__":
    sys.exit(main())
