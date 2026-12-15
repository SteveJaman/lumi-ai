"""Per-persona prosody profiles (Milestone 4). Pure stdlib.

Read from a ``## Prosody`` section of the persona's .md file (LUMI.md for Lumi, LUX.md for Lux;
the file comes from the registry's ``prompt_file``, "" meaning LUMI.md):

    ## Prosody
    - pace: 1.0            (0.7..1.4)
    - pause_ms: 250        (0..1500)
    - backchannel_rate: 0.3  (0..1)

Missing or non-numeric values use the persona's defaults; out-of-range numbers are clamped.
"""
from __future__ import annotations

import os
import random
import re
import threading
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from modules import persona_registry

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = _ROOT   # overridable for tests

PACE_RANGE = (0.7, 1.4)
PAUSE_RANGE = (0, 1500)
RATE_RANGE = (0.0, 1.0)


@dataclass(frozen=True)
class Prosody:
    pace: float
    pause_ms: int
    backchannel_rate: float


DEFAULTS: Dict[str, Prosody] = {
    "lumi": Prosody(1.0, 250, 0.25),
    "lux": Prosody(1.1, 180, 0.4),
}
_FALLBACK = DEFAULTS["lumi"]

_CACHE: Dict[str, Tuple[float, Prosody]] = {}
_LOCK = threading.Lock()


def default_for(pid: str) -> Prosody:
    return DEFAULTS.get((pid or "").strip().lower(), _FALLBACK)


def persona_path(pid: str) -> str:
    e = persona_registry.require(pid)
    return os.path.join(ROOT, e.prompt_file or "LUMI.md")


def _num(raw: str) -> Optional[float]:
    try:
        f = float(raw.strip().strip("`'\""))
    except (TypeError, ValueError, AttributeError):
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


def parse(text: str, pid: str = "lumi") -> Prosody:
    """Parse the ``## Prosody`` section of ``text`` into a profile (defaults for ``pid``)."""
    d = default_for(pid)
    m = re.search(r"^##[ \t]+Prosody[ \t]*$(.*?)(?=^##[ \t]|\Z)", text or "", re.M | re.S | re.I)
    if not m:
        return d
    vals: Dict[str, float] = {}
    for line in m.group(1).splitlines():
        lm = re.match(r"\s*[-*]\s*(pace|pause_ms|backchannel_rate)\s*:\s*([^#\s]+)", line, re.I)
        if lm:
            n = _num(lm.group(2))
            if n is not None:
                vals[lm.group(1).lower()] = n
    pace = d.pace if "pace" not in vals else max(PACE_RANGE[0], min(PACE_RANGE[1], vals["pace"]))
    pause = d.pause_ms if "pause_ms" not in vals else int(round(max(PAUSE_RANGE[0], min(PAUSE_RANGE[1], vals["pause_ms"]))))
    rate = d.backchannel_rate if "backchannel_rate" not in vals else max(RATE_RANGE[0], min(RATE_RANGE[1], vals["backchannel_rate"]))
    return Prosody(pace, pause, rate)


def profile(pid: str, path: Optional[str] = None) -> Prosody:
    """The persona's prosody, cached by the file's mtime (a missing file gives defaults)."""
    pid = persona_registry.require(pid).id
    p = path or persona_path(pid)
    try:
        mtime = os.path.getmtime(p)
    except OSError:
        return default_for(pid)
    key = f"{pid}|{os.path.abspath(p)}"
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and hit[0] == mtime:
            return hit[1]
    try:
        with open(p, "r", encoding="utf-8") as fh:
            prof = parse(fh.read(), pid)
    except OSError:
        return default_for(pid)
    with _LOCK:
        _CACHE[key] = (mtime, prof)
    return prof


def clause_pause_s(pid: str, path: Optional[str] = None) -> float:
    """Seconds to wait between clauses of her speech (``pause_ms`` / 1000)."""
    return profile(pid, path).pause_ms / 1000.0


def should_backchannel(pid: str, rng: Optional[random.Random] = None, path: Optional[str] = None) -> bool:
    """True with probability ``backchannel_rate`` (``rng.random()`` < rate)."""
    r = (rng or random).random()
    return r < profile(pid, path).backchannel_rate
