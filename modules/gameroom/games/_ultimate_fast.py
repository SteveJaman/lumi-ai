"""A fast search for Ultimate Tic-Tac-Toe: Monte Carlo tree search on bit masks, compiled with Numba when it's installed.

It plays hundreds of thousands of games out per second where plain Python manages a thousand, and knows a won or lost position
once it has seen it to the end. Without Numba `best` gives None and ultimate.py uses its own search. Compiling takes a few seconds,
once per install: `ready()` starts it on the side and says whether it's done, so no move ever waits for it.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

NODES = 1_500_000
_LINES = (0o7, 0o70, 0o700, 0o111, 0o222, 0o444, 0o421, 0o124)
_lock, _made, _started = threading.Lock(), None, False


def _build():
    import numpy as np
    os.environ.setdefault("NUMBA_DISABLE_ERROR_MESSAGE_HIGHLIGHTING", "1")     # its colours swap sys.stdout while it loads, under everybody else's prints
    from numba import njit
    win = np.array([any(m & x == x for x in _LINES) for m in range(512)])

    @njit(nogil=True, cache=True)
    def put(s, m, win):
        """s: 0-8 X's cells per board, 9-17 O's, 18 and 19 boards won, 20 boards full, 21 the board to play in (9: any), 22 who moves.
        Gives 0 or 1 when that player has won, 2 for a draw, -1 while it goes on."""
        b, c = m // 9, m % 9
        who = s[22]
        s[who * 9 + b] |= 1 << c
        end = -1
        if win[s[who * 9 + b]]:
            s[18 + who] |= 1 << b
            if win[s[18 + who]]:
                end = who
        elif (s[b] | s[9 + b]) == 511:
            s[20] |= 1 << b
        shut = s[18] | s[19] | s[20]
        if end < 0 and shut == 511:
            x = o = 0
            for i in range(9):
                x += (s[18] >> i) & 1
                o += (s[19] >> i) & 1
            end = 2 if x == o else 0 if x > o else 1
        s[21] = 9 if (shut >> c) & 1 else c
        s[22] = 1 - who
        return end

    @njit(nogil=True, cache=True)
    def moves(s, out):
        n, shut = 0, s[18] | s[19] | s[20]
        for b in range(9):
            if (s[21] == 9 or s[21] == b) and not (shut >> b) & 1:
                full = s[b] | s[9 + b]
                for c in range(9):
                    if not (full >> c) & 1:
                        out[n] = b * 9 + c
                        n += 1
        return n

    @njit(nogil=True, cache=True)
    def run(root, tries, first, count, seen, won, move, known, meta, win):
        """meta: 0 nodes in use, 1 random state. won counts half points for whoever moved into the node; known: 1 that player wins, -1 loses."""
        s, ms, path = np.empty(23, np.int64), np.empty(81, np.int64), np.empty(90, np.int64)
        r = meta[1]
        for _ in range(tries):
            if known[0]:
                break
            s[:] = root
            at, depth, end = 0, 1, -1
            path[0] = 0
            while True:
                if count[at] == 0:
                    if (at and seen[at] < 2) or meta[0] + 81 > len(first):
                        break
                    n = moves(s, ms)
                    first[at], count[at] = meta[0], n
                    for i in range(n):
                        k = meta[0] + i
                        move[k], count[k], seen[k], won[k], known[k] = ms[i], 0, 0, 0, 0
                    meta[0] += n
                f, n = first[at], count[at]
                r ^= (r << 13) & 0x7FFFFFFFFFFFFFFF
                r ^= r >> 7
                r ^= (r << 17) & 0x7FFFFFFFFFFFFFFF
                off, best, pick, log = r % n, -1.0, -1, np.log(seen[at] + 1.0)
                for j in range(n):
                    k = f + (j + off) % n
                    if known[k] == 1:
                        pick = k
                        break
                    if known[k] == -1:
                        continue
                    v = 1e9 if seen[k] == 0 else won[k] / (2.0 * seen[k]) + 0.75 * np.sqrt(log / seen[k])
                    if v > best:
                        best, pick = v, k
                if pick < 0:                       # every answer loses: whoever moved here has won
                    known[at] = 1
                    break
                if known[pick] == 1:
                    known[at] = -1
                    break
                at = pick
                path[depth] = at
                depth += 1
                end = put(s, move[at], win)
                if end >= 0:
                    if end == 1 - s[22]:
                        known[at] = 1
                    elif end == s[22]:
                        known[at] = -1
                    break
            mover = 1 - s[22]
            if end < 0 and known[at]:
                end = mover if known[at] == 1 else 1 - mover
            while end < 0:                         # play it out: take the match or a board when it's there, else anything
                n, who = moves(s, ms), s[22]
                r ^= (r << 13) & 0x7FFFFFFFFFFFFFFF
                r ^= r >> 7
                r ^= (r << 17) & 0x7FFFFFFFFFFFFFFF
                off = r % n
                m, good = ms[off], 0
                for j in range(n):
                    k = ms[(j + off) % n]
                    b = k // 9
                    if win[s[who * 9 + b] | (1 << (k % 9))]:
                        if win[s[18 + who] | (1 << b)]:
                            m = k
                            break
                        if not good:
                            m, good = k, 1
                end = put(s, m, win)
            for i in range(depth - 1, -1, -1):
                k = path[i]
                seen[k] += 1
                won[k] += 1 if end == 2 else 2 if end == mover else 0
                mover = 1 - mover
        meta[1] = r

    def search(root: List[int], seconds: float, seed: int) -> Tuple[List[tuple], int]:
        size = NODES
        first, count, seen, won = np.zeros(size, np.int32), np.zeros(size, np.int16), np.zeros(size, np.int32), np.zeros(size, np.int32)
        move, known = np.zeros(size, np.int16), np.zeros(size, np.int8)
        s, meta = np.array(root, np.int64), np.array([1, seed | 1], np.int64)
        until, step = time.perf_counter() + seconds, 2000
        while True:
            t = time.perf_counter()
            run(s, step, first, count, seen, won, move, known, meta, win)
            now = time.perf_counter()
            kids = range(first[0], first[0] + count[0])
            if now >= until or known[0] or count[0] == 1:
                break
            top = sorted((int(seen[k]) for k in kids), reverse=True)
            if top[0] - top[1] > (until - now) * step / max(1e-6, now - t):      # nothing can overtake it any more
                break
            step = max(500, min(100000, int(step * 0.05 / max(1e-4, now - t))))
        rows = [(1.0 if known[k] == 1 else 0.0 if known[k] == -1 else float(won[k]) / (2 * max(1, int(seen[k]))), int(seen[k]), int(move[k]) // 9, int(move[k]) % 9, int(known[k])) for k in kids]
        return sorted(rows, key=lambda x: (-x[4], -x[1], -x[0])), int(seen[0])

    search([0] * 21 + [9, 0], 0.001, 7)
    return search


def _make() -> None:
    global _made
    try:
        _made = _build()
    except Exception as e:                         # not installed, or this machine can't compile: the plain search it is
        print(f"[GameRoom] Ultimate Tic-Tac-Toe: no fast search ({type(e).__name__})")


def ready(wait: bool = False) -> bool:
    global _started
    with _lock:
        start, _started = not _started, True
    if start:
        t = threading.Thread(target=_make, daemon=True, name="ultimate-search")
        t.start()
        if wait:
            t.join()
    return _made is not None


def best(view: Dict[str, Any], seconds: float, seed: int) -> Optional[Tuple[List[tuple], int]]:
    """([(share of wins, tries, board, cell, 1 won / -1 lost / 0 open)] best first, games played out), or None while there's no fast search."""
    if not ready():
        return None
    cells, big = view["cells"], view["big"]
    root = [sum(1 << c for c in range(9) if cells[b][c] == who) for who in (0, 1) for b in range(9)]
    root += [sum(1 << b for b in range(9) if big[b] == x) for x in (0, 1, "full")] + [9 if view["next"] is None else view["next"], view["to"]]
    return _made(root, seconds, seed)
