"""
Browser takeover handoff (Phase 4): a background browser job hits a login, a 2FA prompt or a
CAPTCHA. The job pauses at a checkpoint, the state becomes USER_TAKEOVER, Island and Discord are
told, the person finishes it by hand in the headed browser, and the job resumes from its checkpoint.

Credentials never pass through Lumi:
  - a password, one-time code or 2FA field is refused for any automated fill (`may_fill`)
  - a checkpoint drops any key that looks like a credential before it is stored
  - the model is never shown the page's typed values

The page text used to spot a block is untrusted data: it is matched against patterns and never
used as an instruction.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from typing import Callable, Dict, List, Optional

from modules import sqlite_util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "tasks", "autonomous_queue.db")
TAKEOVER = "USER_TAKEOVER"
RESUMED = "resumed"
PAUSED = "paused"

_BLOCKS = [
    ("captcha", re.compile(r"captcha|i'?m not a robot|verify you are human|recaptcha|hcaptcha|cloudflare", re.I)),
    ("2fa", re.compile(r"two.?factor|2.?step verification|verification code|one.?time (?:code|password)|authenticator app", re.I)),
    ("login", re.compile(r"\bsign.?in\b|\blog.?in\b|password", re.I)),
]
_CREDENTIAL_KEY = re.compile(r"pass(word|wd)?|secret|token|otp|one.?time|2fa|code|cookie|session|auth", re.I)
_CREDENTIAL_INPUT = re.compile(r"password|passwd|one.?time|otp|verification|2fa|two.?factor", re.I)


def detect_block(page_text: str, url: str = "") -> Optional[str]:
    """'captcha', '2fa', 'login' or None. Matched only, never acted on."""
    blob = f"{url} {str(page_text or '')[:4000]}"
    for kind, pat in _BLOCKS:
        if pat.search(blob):
            return kind
    return None


def may_fill(input_type: str = "", input_name: str = "") -> bool:
    """False for any password, one-time-code or 2FA field: those are the person's to type."""
    return not (_CREDENTIAL_INPUT.search(input_type or "") or _CREDENTIAL_INPUT.search(input_name or ""))


def _clean_checkpoint(cp: Dict) -> Dict:
    out = {}
    for k, v in (cp or {}).items():
        if _CREDENTIAL_KEY.search(str(k)):
            continue
        out[str(k)] = v
    return out


def _conn(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite_util.connect(path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS handoffs ("
        " job_id TEXT PRIMARY KEY,"
        " state TEXT NOT NULL,"
        " block TEXT NOT NULL,"
        " checkpoint_json TEXT NOT NULL,"
        " updated_at REAL NOT NULL)")
    return conn


class Handoff:
    def __init__(self, db_path: Optional[str] = None, notify: Optional[Callable[[Dict], None]] = None,
                 clock: Callable[[], float] = time.time):
        self.db_path = db_path
        self.clock = clock
        self._listeners: List[Callable[[Dict], None]] = [notify] if notify else []
        self._lock = threading.Lock()

    def on_event(self, fn: Callable[[Dict], None]) -> None:
        """Island and Discord listen here (one call per state change)."""
        self._listeners.append(fn)

    def _emit(self, event: Dict) -> None:
        for fn in list(self._listeners):
            try:
                fn(event)
            except Exception as e:
                print(f"[handoff] listener failed: {e}")

    def pause(self, job_id: str, block: str, checkpoint: Optional[Dict] = None) -> Dict:
        """Pause a job at its checkpoint for a person to finish. Returns the stored record."""
        cp = _clean_checkpoint(checkpoint or {})
        now = self.clock()
        with self._lock, _conn(self.db_path) as c:
            c.execute("INSERT OR REPLACE INTO handoffs (job_id, state, block, checkpoint_json, updated_at)"
                      " VALUES (?,?,?,?,?)", (str(job_id), PAUSED, str(block), json.dumps(cp), now))
        rec = {"job_id": str(job_id), "state": TAKEOVER, "block": str(block), "checkpoint": cp,
               "message": f"{block} needs you: finish it in the browser, then say \"resume\"."}
        self._emit(rec)
        return rec

    def resume(self, job_id: str) -> Optional[Dict]:
        """Hand the job back: returns its checkpoint, or None when it isn't paused."""
        with self._lock, _conn(self.db_path) as c:
            c.row_factory = sqlite3.Row
            r = c.execute("SELECT * FROM handoffs WHERE job_id = ?", (str(job_id),)).fetchone()
            if r is None or r["state"] != PAUSED:
                return None
            c.execute("UPDATE handoffs SET state = ?, updated_at = ? WHERE job_id = ?",
                      (RESUMED, self.clock(), str(job_id)))
        rec = {"job_id": str(job_id), "state": RESUMED, "block": r["block"],
               "checkpoint": json.loads(r["checkpoint_json"])}
        self._emit(rec)
        return rec

    def state(self, job_id: str) -> Optional[str]:
        with _conn(self.db_path) as c:
            r = c.execute("SELECT state FROM handoffs WHERE job_id = ?", (str(job_id),)).fetchone()
        return r[0] if r else None
