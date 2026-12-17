"""Any other OS (FreeBSD, …): the core runs, nothing OS-facing does."""
from __future__ import annotations

PROBES: dict = {}


def idle_seconds() -> float:
    raise NotImplementedError("idle time isn't read on this OS")
