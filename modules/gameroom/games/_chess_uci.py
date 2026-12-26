"""Your own Stockfish, when you have one: a separate program Lumi talks to over UCI. Nothing of it is part of Lumi.

It's looked for in LUMI_STOCKFISH (the path of the program) and then on the PATH. It runs only while it's thinking about one
question (or one analysis) and is always closed afterwards; if it hangs, it's ended.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
from typing import List, Optional, Sequence

_found = {"key": None, "at": 0.0, "path": None}


def command() -> Optional[List[str]]:
    """How to start it, or None when there isn't one."""
    key = (os.environ.get("LUMI_STOCKFISH", ""), os.environ.get("PATH", ""))
    if key != _found["key"] or time.monotonic() - _found["at"] > 60:
        path = key[0].strip().strip('"')
        if not path:
            path = shutil.which("stockfish") or ""
            if path and os.path.dirname(os.path.abspath(path)) == os.getcwd():
                path = ""                         # only the real PATH, not whatever lies in the current folder
        _found.update(key=key, at=time.monotonic(), path=os.path.abspath(path) if path and os.path.isfile(path) else None)
    return [_found["path"]] if _found["path"] else None


class Trouble(RuntimeError):
    """It didn't start, stopped or didn't answer in time. Lumi's own engine does it then."""


class Uci:
    """with Uci(seconds) as e: e.best(...). The whole visit takes at most `seconds`; then the program is ended."""

    def __init__(self, seconds: float):
        cmd = command()
        if cmd is None:
            raise Trouble("no engine")
        try:
            self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                                      bufsize=1, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            raise Trouble(str(e)) from e
        self.guard = threading.Timer(seconds, self.p.kill)      # a read can't wait for ever: the pipe closes with the program
        self.guard.daemon = True
        self.guard.start()

    def __enter__(self) -> "Uci":
        try:
            self._say("uci")
            self._until("uciok")
            for k, v in (("Threads", max(1, min(4, (os.cpu_count() or 2) // 4))), ("Hash", 64)):
                self._say(f"setoption name {k} value {v}")
            self._say("isready")
            self._until("readyok")
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def close(self) -> None:
        try:
            self.p.stdin.write("quit\n")
            self.p.stdin.flush()
        except (OSError, ValueError):
            pass
        try:
            self.p.wait(1.0)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait(2.0)
        finally:
            self.guard.cancel()
            for pipe in (self.p.stdin, self.p.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass

    def _say(self, line: str) -> None:
        try:
            self.p.stdin.write(line + "\n")
            self.p.stdin.flush()
        except (OSError, ValueError) as e:
            raise Trouble("it stopped") from e

    def _until(self, word: str) -> List[str]:
        out = []
        for line in self.p.stdout:
            out.append(line.strip())
            if out[-1].split(" ", 1)[0] == word:
                return out
        raise Trouble("it stopped or took too long")

    def best(self, start: str, moves: Sequence[str], seconds: float, lines: int = 1) -> List[tuple]:
        """[(score, move)] for the side to move, best first; mate in n is 30000 - 2n + 1, being mated the same below zero."""
        self._say(f"setoption name MultiPV value {lines}")
        self._say(f"position fen {start}" + (" moves " + " ".join(moves) if moves else ""))
        self._say(f"go movetime {max(5, int(seconds * 1000))}")
        got = {}
        out = self._until("bestmove")
        for line in out:
            w = line.split()
            if w[:1] == ["info"] and "score" in w and "pv" in w and w.index("pv") + 1 < len(w):
                i = w.index("score")
                try:
                    n = int(w[i + 2])
                    rank = int(w[w.index("multipv") + 1]) if "multipv" in w else 1
                except (ValueError, IndexError):
                    continue
                score = n if w[i + 1] == "cp" else (30001 - 2 * n if n > 0 else -30000 - 2 * n)
                got[rank] = (score, w[w.index("pv") + 1])
        last = out[-1].split()
        if not got and len(last) > 1 and last[1] not in ("(none)", "0000"):
            got[1] = (0, last[1])
        return [got[k] for k in sorted(got)]
