"""Run a command with a live timer in Lumi's activity feed, then a done / error notice.

  lumi-run python train.py --epochs 50
  lumi-run --name "Swarm sim" -- ros2 launch swarm sim.launch.py

The command runs in this terminal as usual (its output isn't captured or sent anywhere); Lumi
only sees the name, the elapsed time and the exit code. Works when Lumi isn't running too: the
command still runs. Standard library only. Exits with the command's exit code.
"""
import argparse
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lumi_events import post  # noqa: E402

TICK_S = 5


def _fmt(s: float) -> str:
    s = int(s)
    return f"{s // 3600}h {s % 3600 // 60}m" if s >= 3600 else f"{s // 60}m {s % 60:02d}s"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    p = argparse.ArgumentParser(prog="lumi-run", description="Run a command with a live timer in Lumi.")
    p.add_argument("--name", default=None, help="what to call it in the feed (default: the command)")
    p.add_argument("command", nargs=argparse.REMAINDER)
    a = p.parse_args(argv)
    cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not cmd:
        p.error("give a command to run")
    name = (a.name or " ".join(cmd))[:80]
    nid = f"run-{os.getpid()}"
    start = time.time()
    stop = threading.Event()

    def tick():
        while not stop.wait(TICK_S):
            post("/event", {"id": nid, "kind": "running", "title": name, "body": f"Running · {_fmt(time.time() - start)}"},
                 timeout=2)

    post("/event", {"id": nid, "kind": "running", "title": name, "body": "Running · 0m 00s"}, timeout=2)
    threading.Thread(target=tick, daemon=True).start()
    try:
        code = subprocess.call(cmd, shell=(os.name == "nt" and len(cmd) == 1))
    except FileNotFoundError:
        code = 127
        print(f"lumi-run: command not found: {cmd[0]}", file=sys.stderr)
    except KeyboardInterrupt:
        code = 130
    stop.set()
    took = _fmt(time.time() - start)
    if code == 0:
        post("/event", {"id": nid, "kind": "done", "title": name, "body": f"Finished in {took}"}, timeout=3)
    else:
        post("/event", {"id": nid, "kind": "error", "title": name, "body": f"Exit code {code} after {took}"}, timeout=3)
    return code


if __name__ == "__main__":
    sys.exit(main())
