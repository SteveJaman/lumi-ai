"""
Self-updates for installed copies of Lumi: every release installs itself when Lumi is idle.

A release is a git tag vX.Y.Z (scripts/release.py makes one and bumps constants.LUMI_VERSION).
Every 6 hours, and once a few minutes after start, the updater:
  1. fetches tags from origin and finds the newest vX.Y.Z above LUMI_VERSION;
  2. waits until Lumi is idle: no message for 10 minutes, not thinking or speaking, no agent run;
  3. checks the release out (`git checkout <tag>`; a conflict with local edits aborts it);
  4. reinstalls packages if requirements.txt changed (a failure puts the old version back);
  5. records the update and shuts Lumi down cleanly, so the watchdog starts the new version;
     after the restart a notice says what changed.

It only acts on an installed copy:
  * LUMI_AUTO_UPDATE=1 (the website installer sets it);
  * Lumi runs under the watchdog (scripts/lumi_service.py sets LUMI_SERVICE=1), so a restart
    brings her back;
  * the checkout is on a release tag (detached HEAD), never on a branch, so a development
    checkout like the one on main is never moved.
Otherwise it only reports that an update exists (dashboard notice, once per version).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from typing import Callable, List, Optional, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_PATH = os.path.join(ROOT, "data", "tasks", "update_state.json")
CHECK_EVERY_S = 6 * 3600
FIRST_CHECK_S = 180
IDLE_S = 600
_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")

Version = Tuple[int, int, int]


def parse_version(text: str) -> Optional[Version]:
    m = _TAG.match("v" + str(text).lstrip("v").strip())
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def newest(tags: List[str], current: str) -> Optional[str]:
    """The newest vX.Y.Z tag above the current version, or None."""
    cur = parse_version(current) or (0, 0, 0)
    best = None
    for t in tags:
        v = parse_version(t) if _TAG.match(t.strip()) else None
        if v and v > cur and (best is None or v > best[0]):
            best = (v, t.strip())
    return best[1] if best else None


def kind_of(old: str, new: str) -> str:
    a, b = parse_version(old) or (0, 0, 0), parse_version(new) or (0, 0, 0)
    return "major" if b[0] != a[0] else "minor" if b[1] != a[1] else "patch"


def git(*args: str, runner=None) -> Tuple[int, str]:
    if runner is not None:
        return runner(list(args))
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=120, **kw)
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)
    return r.returncode, (r.stdout + r.stderr).strip()


def enabled() -> bool:
    return os.environ.get("LUMI_AUTO_UPDATE", "").strip().lower() in ("1", "true", "yes", "on")


def under_watchdog() -> bool:
    return os.environ.get("LUMI_SERVICE") == "1"


def on_release_tag(runner=None) -> bool:
    """True when HEAD is detached (an installed copy on a tag), False on a branch (development)."""
    code, _ = git("symbolic-ref", "-q", "HEAD", runner=runner)
    return code != 0


def available(current: str, runner=None) -> Optional[str]:
    git("fetch", "--tags", "--force", "--quiet", "origin", runner=runner)
    code, out = git("tag", "-l", "v*", runner=runner)
    return newest(out.splitlines(), current) if code == 0 else None


def release_notes(old: str, new: str, runner=None) -> str:
    code, out = git("tag", "-l", "--format=%(contents)", new, runner=runner)
    notes = out.strip() if code == 0 else ""
    if not notes:
        code, out = git("log", "--format=- %s", f"v{old.lstrip('v')}..{new}", runner=runner)
        notes = out.strip() if code == 0 else ""
    return notes[:1500]


def apply(new: str, current: str, runner=None, pip: Optional[Callable[[], Tuple[int, str]]] = None) -> Tuple[bool, str]:
    """Check out the release and install its packages. (ok, message). On failure nothing changes."""
    code, old_head = git("rev-parse", "HEAD", runner=runner)
    if code != 0:
        return False, "couldn't read the current version from git"
    code, changed = git("diff", "--name-only", old_head, new, "--", "requirements.txt", runner=runner)
    code, out = git("checkout", "--quiet", new, runner=runner)
    if code != 0:
        return False, f"git couldn't switch to {new} (local changes in the way?): {out[:300]}"
    if changed.strip():
        pip = pip or (lambda: _pip_install())
        pcode, pout = pip()
        if pcode != 0:
            git("checkout", "--quiet", old_head, runner=runner)
            return False, f"installing {new}'s packages failed, so Lumi stayed on {current}: {pout[-300:]}"
    return True, f"switched to {new}"


def _pip_install() -> Tuple[int, str]:
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", os.path.join(ROOT, "requirements.txt")],
                           cwd=ROOT, capture_output=True, text=True, timeout=3600, **kw)
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)
    return r.returncode, (r.stdout + r.stderr).strip()


def save_state(data: dict, path: str = STATE_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def load_state(path: str = STATE_PATH) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def announce_after_restart(current: str, notify=None, path: str = STATE_PATH) -> Optional[str]:
    """After a restart into a new version, post one 'Lumi updated' notice. Returns its text."""
    st = load_state(path)
    pending = st.get("applied")
    if not pending or pending.get("to", "").lstrip("v") != current.lstrip("v") or pending.get("announced"):
        return None
    text = (f"Lumi updated from {pending.get('from')} to {current} ({pending.get('kind', 'update')})."
            + (f"\n{pending['notes']}" if pending.get("notes") else ""))
    if notify is None:
        from modules import activity_feed
        notify = activity_feed.notify
    notify(f"Updated to {current}", text.split("\n", 1)[1] if "\n" in text else "", "done", "lumi-update")
    pending["announced"] = True
    save_state(st, path)
    return text


def is_idle(signals, now: Optional[float] = None, busy_run: Optional[Callable[[], bool]] = None) -> bool:
    now = time.time() if now is None else now
    if signals is not None:
        if getattr(signals, "AI_thinking", False) or getattr(signals, "AI_speaking", False):
            return False
        if now - float(getattr(signals, "last_message_time", 0) or 0) < IDLE_S:
            return False
    if busy_run is None:
        from modules import activity_feed
        busy_run = lambda: bool(activity_feed.snapshot().get("current"))
    return not busy_run()


def _arm_exit(after_s: float = 90) -> None:
    t = threading.Timer(after_s, lambda: os._exit(0))
    t.daemon = True
    t.start()


class Updater(threading.Thread):
    def __init__(self, signals=None, current: Optional[str] = None):
        super().__init__(name="lumi-updater", daemon=True)
        self.signals = signals
        if current is None:
            import constants
            current = constants.LUMI_VERSION
        self.current = current
        self._told: set = set()
        self.state_path = STATE_PATH

    def check_once(self, runner=None, notify=None) -> str:
        """One check. Returns what happened (for logs and tests)."""
        new = available(self.current, runner=runner)
        if not new:
            return "up to date"
        if notify is None:
            from modules import activity_feed
            notify = activity_feed.notify
        kind = kind_of(self.current, new)
        if not (enabled() and under_watchdog() and on_release_tag(runner=runner)):
            if new not in self._told:
                self._told.add(new)
                notify(f"Lumi {new.lstrip('v')} is out", f"A {kind} update. Installed copies update themselves; "
                       "this one is a development checkout (git pull to update).", "info", "lumi-update")
            return f"{new} available (not applied here)"
        if not is_idle(self.signals):
            return f"{new} waiting for Lumi to be idle"
        notes = release_notes(self.current, new, runner=runner)
        ok, msg = apply(new, self.current, runner=runner)
        if not ok:
            notify("Update didn't install", msg, "error", "lumi-update")
            return f"failed: {msg}"
        save_state({"applied": {"from": self.current, "to": new.lstrip("v"), "kind": kind, "notes": notes,
                                "at": time.time()}}, self.state_path)
        notify(f"Updating to {new.lstrip('v')}", "Lumi restarts in a moment.", "running", "lumi-update")
        if self.signals is not None:
            self.signals.terminate = True       # main.py shuts down; the watchdog starts the new version
        _arm_exit()                             # in case something holds the shutdown
        return f"applied {new}"

    def run(self):
        try:
            announce_after_restart(self.current)
        except Exception as e:
            print(f"[update] {type(e).__name__}: {e}")
        time.sleep(FIRST_CHECK_S)
        while not getattr(self.signals, "terminate", False):
            try:
                result = self.check_once()
                if "waiting" in result:
                    time.sleep(300)             # idle check again soon
                    continue
                print(f"[update] {result}")
            except Exception as e:              # never take Lumi down
                print(f"[update] {type(e).__name__}: {e}")
            time.sleep(CHECK_EVERY_S)


_updater: Optional[Updater] = None


def install(signals=None) -> None:
    global _updater
    if _updater is None:
        _updater = Updater(signals)
        _updater.start()
