"""
Four-tier policy for every tool call (Phase 1 of the autonomy plan).

    AUTO_ALLOW        reads and looks: files, web search, memory, the page she's reading, git status/diff
    PREAPPROVED_RULE  a scoped standing rule the user made (a path prefix or a domain); nothing else
    ASK_ON_SCREEN     anything that writes, sends, runs or changes something, and every unknown tool
    USER_TAKEOVER     logins, passwords, 2FA, CAPTCHAs, checkout and payment: she never touches these

Unknown tools and unknown domains default to ASK_ON_SCREEN. A standing rule can only widen a
write to PREAPPROVED_RULE inside its own scope; it can never widen a takeover or an unknown tool.
Rules live in SQLite (`standing_rules` table, data/tasks/standing_rules.db).
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlparse

from modules import sqlite_util

AUTO_ALLOW = "AUTO_ALLOW"
PREAPPROVED_RULE = "PREAPPROVED_RULE"
ASK_ON_SCREEN = "ASK_ON_SCREEN"
USER_TAKEOVER = "USER_TAKEOVER"
TIERS = (AUTO_ALLOW, PREAPPROVED_RULE, ASK_ON_SCREEN, USER_TAKEOVER)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "tasks", "standing_rules.db")
OUTPUT_DIR = os.path.join(ROOT, "lumi_output")          # where scoped summaries may be written

# Tools that only read or look. Anything not listed here is not automatically safe.
READ_ONLY_TOOLS = frozenset({
    "read_file", "list_dir", "search_files", "web_search", "browse_url", "calculate",
    "recall_memory", "search_library_text", "task_list", "task_next", "get_active_window_info",
    "browser_firefox_read", "browser_firefox_search_read", "browser_firefox_video_status",
    "run_trade_scanner_status", "weather", "get_time",
})
# Write tools: their path argument decides whether a standing rule may cover them.
PATH_WRITE_TOOLS = frozenset({"write_file", "edit_file", "save_report"})
# Shell commands that only read the repo.
READ_ONLY_COMMANDS = (
    re.compile(r"^git\s+(status|diff|log|show|branch|rev-parse)\b"),
    re.compile(r"^(dir|ls|type|cat|where|which)\b"),
)
# Words in a tool name or its arguments that mean a human must do it.
TAKEOVER_WORDS = re.compile(
    r"\b(password|passwd|passcode|2fa|two[- ]factor|one[- ]time code|otp|captcha|recaptcha|hcaptcha|"
    r"sign[- ]?in|log[- ]?in|login|checkout|check out|payment|credit card|card number|cvv|"
    r"bank|banking|brokerage|buy now|place order)\b", re.I)
# Domains she never acts on without a human: banks, brokers, sign-in and payment hosts.
BLOCKED_DOMAIN_WORDS = ("bank", "chase.com", "wellsfargo", "bankofamerica", "paypal.com", "stripe.com",
                        "robinhood.com", "schwab", "fidelity", "coinbase", "accounts.google.com",
                        "login.", "signin.", "auth.", "sso.")


CODE_EXTENSIONS = (".py", ".js", ".ts", ".jsx", ".tsx", ".css", ".html", ".rs", ".java", ".c", ".cpp", ".h",
                   ".cs", ".go", ".rb", ".php", ".lua", ".sql")


@dataclass
class Decision:
    tier: str
    reason: str
    rule_id: Optional[int] = None

    def __post_init__(self):
        assert self.tier in TIERS, self.tier


def _conn(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite_util.connect(path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS standing_rules ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " tool TEXT NOT NULL,"                     # a tool name, or "*" for any write tool
        " scope_kind TEXT NOT NULL,"               # "path_prefix" | "domain"
        " scope_value TEXT NOT NULL,"
        " note TEXT DEFAULT '',"
        " created_at REAL NOT NULL,"
        " active INTEGER NOT NULL DEFAULT 1)")
    return conn


def add_rule(tool: str, scope_kind: str, scope_value: str, note: str = "", db_path: Optional[str] = None) -> int:
    """A scoped rule the user made, e.g. write_file under lumi_output/. Never a whole-disk or wildcard scope."""
    if scope_kind not in ("path_prefix", "domain"):
        raise ValueError("scope_kind must be path_prefix or domain")
    value = str(scope_value or "").strip()
    if not value or value in ("*", "/", "\\") or len(value) < 3:
        raise ValueError("a standing rule needs a specific scope, not everything")
    full = os.path.abspath(value) if scope_kind == "path_prefix" else value
    if scope_kind == "path_prefix" and os.path.dirname(full) == full:
        raise ValueError("a drive or disk root is too broad for a standing rule")
    with _conn(db_path) as c:
        cur = c.execute("INSERT INTO standing_rules (tool, scope_kind, scope_value, note, created_at) VALUES (?,?,?,?,?)",
                        (str(tool), scope_kind, value, str(note)[:200], time.time()))
        return int(cur.lastrowid)


def rules(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with _conn(db_path) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute("SELECT * FROM standing_rules WHERE active = 1 ORDER BY id")]


def remove_rule(rule_id: int, db_path: Optional[str] = None) -> None:
    with _conn(db_path) as c:
        c.execute("UPDATE standing_rules SET active = 0 WHERE id = ?", (int(rule_id),))


def _path_of(args: Dict[str, Any]) -> str:
    return str(args.get("path") or args.get("file") or args.get("filename") or "")


def _resolve(path: str) -> Optional[str]:
    """The real file the write tool would touch: the same resolver (agent_tools._safe_path), so a relative
    path means the same place here as there. None when the tool would refuse it (it's outside the workspace)."""
    try:
        from modules import agent_tools
        return os.path.normcase(os.path.realpath(agent_tools._safe_path(path)))
    except Exception:
        return None


def _inside(path: str, folder: str) -> bool:
    if not path:
        return False
    target = _resolve(path)
    if target is None:
        return False
    base = os.path.normcase(os.path.realpath(folder))
    return target == base or target.startswith(base + os.sep)


def _domain_of(args: Dict[str, Any]) -> str:
    url = str(args.get("url") or "")
    if not url:
        return ""
    host = urlparse(url if "://" in url else "https://" + url).hostname or ""
    return host.lower()


def _blocked_domain(host: str) -> bool:
    return any(w in host for w in BLOCKED_DOMAIN_WORDS)


def is_takeover(tool: str, args: Dict[str, Any]) -> bool:
    """A login, password, 2FA, CAPTCHA, checkout or payment step: a person does this."""
    text = " ".join([str(tool)] + [str(v) for v in (args or {}).values()])
    return bool(TAKEOVER_WORDS.search(text)) or _blocked_domain(_domain_of(args or {}))


def _is_code_write(tool: str, args: Dict[str, Any]) -> bool:
    """A write to a source file whose takeover words are only in the code, not in its path."""
    path = _path_of(args)
    return (tool in ("write_file", "edit_file") and path.lower().endswith(CODE_EXTENSIONS)
            and not is_takeover(tool, {"path": path}) and is_takeover(tool, args))


def classify(tool: str, args: Optional[Dict[str, Any]] = None, db_path: Optional[str] = None) -> Decision:
    """The tier for one tool call. Takeover first, then reads, then standing rules, else ask."""
    args = dict(args or {})
    host = _domain_of(args)
    if tool in READ_ONLY_TOOLS and not (host and _blocked_domain(host)):
        return Decision(AUTO_ALLOW, "read-only")      # a search for "log in" is still a search
    if _is_code_write(tool, args):
        # Source code may mention a login or a password; that isn't a sign-in step. It always asks.
        return Decision(ASK_ON_SCREEN, "code that mentions a sign-in or payment word")
    if is_takeover(tool, args):
        return Decision(USER_TAKEOVER, "a login, password, code, CAPTCHA, checkout or payment step: a person does this")
    if tool == "run_command":
        cmd = str(args.get("command") or "").strip()
        if any(p.match(cmd) for p in READ_ONLY_COMMANDS):
            return Decision(AUTO_ALLOW, "a read-only command")
        return Decision(ASK_ON_SCREEN, "a command outside the read-only list")
    if tool in PATH_WRITE_TOOLS:
        path = _path_of(args)
        for rule in rules(db_path):
            if rule["tool"] in (tool, "*") and rule["scope_kind"] == "path_prefix" and _inside(path, rule["scope_value"]):
                return Decision(PREAPPROVED_RULE, f"standing rule: writes inside {rule['scope_value']}", rule["id"])
        return Decision(ASK_ON_SCREEN, "a write outside any standing rule")
    host = _domain_of(args)
    if host:
        for rule in rules(db_path):
            if rule["scope_kind"] == "domain" and rule["tool"] in (tool, "*") and host.endswith(rule["scope_value"]):
                return Decision(PREAPPROVED_RULE, f"standing rule: {rule['scope_value']}", rule["id"])
    return Decision(ASK_ON_SCREEN, "not a read-only tool and no standing rule covers it")


def downgrade(decision: Decision, reason: str) -> Decision:
    """A failed check makes any non-read decision ask on screen. A takeover stays a takeover."""
    if decision.tier in (AUTO_ALLOW, USER_TAKEOVER):
        return decision
    return Decision(ASK_ON_SCREEN, f"{decision.reason}; {reason}")


def evaluate(tool: str, args: Optional[Dict[str, Any]] = None, db_path: Optional[str] = None) -> Decision:
    """The tier for a call before the critic runs. The critic (modules/action_critic.py) may only downgrade it."""
    return classify(tool, args, db_path)


def describe(decision: Decision) -> Dict[str, Any]:
    return {"tier": decision.tier, "reason": decision.reason, "rule_id": decision.rule_id}
