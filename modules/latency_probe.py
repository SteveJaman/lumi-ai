"""Latency diagnostics for your turns: timestamps from the end of your speech to the verified action or
her first sound, one JSON line per turn in data/tasks/latency.jsonl. Times only, never a word that was said.

Stages (each is a monotonic time, stored as seconds after speech end):
  speech_end   the recorder stopped the utterance (its own silence endpoint has already passed)
  stt_done     the transcript came back from the recorder (transcription = stt_done - speech_end)
  turn_start   the prompter picked the message up
  route        the intent router decided on a direct command (no model)
  tool_sent    the command was queued for the Firefox add-on
  tool_done    the add-on's result came back
  reply_done   the spoken/written outcome was recorded
A turn the model answers goes on (follow()) to her first sound:
  prompt_ready     routed, looked up, memories and notes gathered
  first_token      the first text from the model
  first_clause     the first piece of it went to the voice
  tts_first_audio  the first sound data came back from the voice service
  audible          it started playing
A stop you caused is its own line, route "interrupt": `stopped` is how long after you started talking.

LUMI_LATENCY=0 turns it off. LUMI_LATENCY_PATH overrides the file (tests).
`python -m modules.latency_probe` prints median and p95 per stage from the file.
"""
from __future__ import annotations

import json
import os
import statistics
import threading
import time
from typing import Dict, List, Optional

_lock = threading.Lock()
_cur: Optional[Dict] = None          # the utterance being timed (one at a time: a voice turn)
_last_speech_end: Optional[float] = None
_turn = 0                            # numbers the turns, so a line can be matched to what was running
FOLLOW_S = 60.0                      # sound later than this isn't the answer to that turn any more


def enabled() -> bool:
    return os.environ.get("LUMI_LATENCY", "1") != "0"


def path() -> str:
    default = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "tasks", "latency.jsonl")
    return os.environ.get("LUMI_LATENCY_PATH", default)


def speech_end(now: Optional[float] = None) -> None:
    """The recorder stopped an utterance: a new voice command starts here."""
    global _cur, _last_speech_end, _turn
    if not enabled():
        return
    _flush()
    t = time.monotonic() if now is None else now
    with _lock:
        _turn += 1
        _cur = {"source": "voice", "t0": t, "marks": {}, "turn": _turn}
        _last_speech_end = t


def start_if_idle(source: str, now: Optional[float] = None) -> None:
    """Start timing a typed command, unless a voice command is already being timed."""
    global _cur, _turn
    if not enabled():
        return
    if _cur is not None and _cur.get("route"):       # the last turn's answer never made a sound
        _flush()
    t = time.monotonic() if now is None else now
    with _lock:
        if _cur is None:
            _turn += 1
            _cur = {"source": source, "t0": t, "marks": {}, "turn": _turn}


def follow(route: str = "model") -> None:
    """Not a direct command: the same turn goes on to her first sound (heard())."""
    with _lock:
        if _cur is not None:
            _cur["route"] = route


def heard(now: Optional[float] = None) -> None:
    """Something of hers started playing: the end of a followed turn, unless it's far too late to be its answer."""
    cur = _cur
    if cur is None or not cur.get("route") or "first_clause" not in cur["marks"]:
        return
    t = time.monotonic() if now is None else now
    if t - cur["t0"] <= FOLLOW_S:
        mark("audible", t)
    _flush()


def interrupted(since: float, now: Optional[float] = None) -> None:
    """You talked over her and she stopped: `since` is when you started."""
    if not enabled():
        return
    t = time.monotonic() if now is None else now
    _write({"ts": time.time(), "source": "voice", "route": "interrupt", "outcome": "ok",
            "stages": {"stopped": round(max(0.0, t - since), 4)}})


def _flush() -> None:
    cur = _cur
    if cur is not None and cur.get("route"):
        finish(cur["route"], "ok" if "audible" in cur["marks"] else "no_sound")


def _write(rec: Dict) -> None:
    try:
        p = path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with _lock, open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def mark(stage: str, now: Optional[float] = None) -> None:
    """Record one stage of the current command. Ignored when no command is being timed."""
    if not enabled():
        return
    t = time.monotonic() if now is None else now
    with _lock:
        if _cur is None or stage in _cur["marks"]:
            return
        _cur["marks"][stage] = t


def finish(route: str, outcome: str = "ok") -> Optional[Dict]:
    """Close the current command: write one line with the stage times and return it."""
    global _cur
    if not enabled():
        return None
    with _lock:
        cur, _cur = _cur, None
    if cur is None:
        return None
    t0 = cur["t0"]
    rec = {"ts": time.time(), "source": cur["source"], "route": route, "outcome": outcome,
           "turn": cur.get("turn", 0), "stages": {k: round(v - t0, 4) for k, v in cur["marks"].items()}}
    _write(rec)
    return rec


def _read(p: Optional[str] = None) -> List[Dict]:
    p = p or path()
    if not os.path.exists(p):
        return []
    out = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def summary(route: Optional[str] = None, p: Optional[str] = None) -> Dict[str, Dict[str, float]]:
    """Median and 95th percentile seconds per stage, over the commands on this route (all if None)."""
    rows = [r for r in _read(p) if route is None or r.get("route") == route]
    per: Dict[str, List[float]] = {}
    for r in rows:
        for k, v in (r.get("stages") or {}).items():
            per.setdefault(k, []).append(float(v))
    out = {}
    for k, vals in per.items():
        vals.sort()
        p95 = vals[min(len(vals) - 1, int(round(0.95 * (len(vals) - 1))))]
        out[k] = {"n": len(vals), "median": round(statistics.median(vals), 3), "p95": round(p95, 3)}
    return out


if __name__ == "__main__":
    import sys
    route = sys.argv[1] if len(sys.argv) > 1 else None
    rows = _read()
    print(f"{len(rows)} commands in {path()}")
    for stage, s in summary(route).items():
        print(f"  {stage:12s} n={s['n']:<4d} median={s['median']:.3f}s  p95={s['p95']:.3f}s")
