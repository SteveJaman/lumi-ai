"""Install profiles: which optional extra (pyproject.toml) each start-up module needs.

main.py loads the modules that need an extra through `load_optional`. When the extra isn't
installed the module is replaced by a switched-off stand-in, and start-up prints one line with
the pip command, instead of stopping on an ImportError.
"""
from __future__ import annotations

import importlib
from typing import Dict, List, Optional

from lumi_platform._probe import installed

# extra name -> what the person sees, and the top-level packages its start-up module can't run
# without. Other modules import some of these lazily or guarded, so the check is by name first.
EXTRAS: Dict[str, dict] = {
    "voice": {"label": "Voice (mic and speech to text)", "packages": ("RealtimeSTT",)},
    "discord": {"label": "Discord", "packages": ("discord", "faster_whisper")},
    "avatar": {"label": "VTube Studio avatar", "packages": ("pyvts",)},
    "desktop": {"label": "Desktop control", "packages": ("keyboard",)},
}

_skipped: List[dict] = []


def extra_installed(extra: str) -> bool:
    return all(installed(p) for p in EXTRAS[extra]["packages"])


def install_hint(extra: str) -> str:
    return f'pip install -e ".[{extra}]"'


def load_optional(module_path: str, attr: str, extra: str):
    """`from module_path import attr`, or None when a package of `extra` is missing (checked
    by name first, then by the ImportError). Any other ImportError (a real bug) is raised."""
    absent = [p for p in EXTRAS[extra]["packages"] if not installed(p)]
    if absent:
        return _skip(extra, module_path, absent[0])
    try:
        return getattr(importlib.import_module(module_path), attr)
    except ImportError as e:
        top = (getattr(e, "name", None) or "").split(".")[0]
        if top not in EXTRAS[extra]["packages"]:
            raise
        return _skip(extra, module_path, top)


def _skip(extra: str, module_path: str, package: str):
    _skipped.append({"extra": extra, "module": module_path, "package": package,
                     "label": EXTRAS[extra]["label"], "hint": install_hint(extra)})
    return None


def skipped() -> List[dict]:
    """The modules start-up left out this run, with the extra that brings each back."""
    return list(_skipped)


def boot_line() -> Optional[str]:
    """'FEATURES: not installed: Discord (pip install -e ".[discord]")', or None when all are in."""
    seen, parts = set(), []
    for s in _skipped:
        if s["extra"] not in seen:
            seen.add(s["extra"])
            parts.append(f"{s['label']} ({s['hint']})")
    return f"FEATURES: not installed: {'; '.join(parts)}" if parts else None


def reset_for_tests() -> None:
    _skipped.clear()
