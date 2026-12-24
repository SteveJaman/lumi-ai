"""Lumi Duet: background tasks she works on while you're away, behind standing permission rules.

Queue a task ("!duet find three cheap flights to Tokyo in March and compare them") and Lumi works
on it in the background with the agent harness (modules/harness/), using read-only tools only:
web search, her own browser (read, scroll, back; no clicking, no typing, so no forms, logins or
payments), memory and the library. When it's done the result is a notice on the dashboard and
Lumi Island and `!duet` shows it.

Standing rules decide every tool call before it runs (`decide`):
    allow  read-only tools (search, read pages, memory, library, files read-only, signal scans)
    ask    writing files, commands, sending anything: an Approve / Reject card (hitl_server)
    deny   blocked outright
`!duet allow|ask|deny <tool>` sets a rule (data/tasks/duet_tasks.db). Writes, commands and
messages can never be set to allow.

Courtesy: tasks wait while Gaming Mode is on and while she's answering you, so a background task
never competes with you for the GPU. A task left running at shutdown starts over at the next boot.

Storage: data/tasks/duet_tasks.db (SQLite: tasks, task_steps, standing_rules, channels), each
task's harness DAG in data/tasks/duet/<id>.json, saved reports in data/tasks/duet_reports/.
`LUMI_DUET=0` turns the worker off.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sqlite3
import threading
import time
from typing import Callable, Optional

from modules.module import Module

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASKS_DIR = os.path.join(ROOT, "data", "tasks")
DB_PATH = os.path.join(TASKS_DIR, "duet_tasks.db")
SCHEMA_VERSION = 3
CHANNELS = ("general", "research", "coding", "gaming")

ALLOW, ASK, DENY = "allow", "ask", "deny"
# Read-only: run without asking.
READ_ONLY = frozenset({
    "web_search", "browse_url", "browser_read", "browser_scroll", "browser_back",
    "recall_memory", "search_library", "search_library_text", "read_file", "list_dir",
    "search_files", "calculate",
})
# Can never be set to allow: they write, run things or reach other people.
_PROTECTED = re.compile(r"write|edit|run_command|run_in_terminal|send|mail|message|post|reply|"
                        r"calendar|event|trade|order|buy|sell|pay|transfer|delete|desktop|"
                        r"claude|click|type", re.I)
# What a Duet task is offered (the harness adds its task_* tools).
TOOL_NAMES = ("web_search", "browse_url", "browser_read", "browser_scroll", "browser_back",
              "recall_memory", "search_library")
REPORT_TOOL = "save_report"
# Lumi's own folder, for the agent team (modules/team.py): reading runs freely, changing a file or running a
# command shows its card every time (CHANGE_TOOLS are protected, so no standing rule can allow them).
FILE_TOOLS = ("read_file", "list_dir", "search_files")
CHANGE_TOOLS = ("edit_file", "write_file", "run_command")
APPROVAL_TIMEOUT_S = 15 * 60
# Background research only reads, and the harness doesn't count reading as progress: give it
# more room before "stagnant", with a step cap and a time budget that doesn't count waiting.
STAGNATION_CYCLES = 12
MAX_STEPS = 40
TIME_BUDGET_S = 30 * 60
POLL_S = 3.0
KEEP_ALIVE = "2m"
THINKING_ANSWER_TOKENS = 6144          # the answer after a thought; the thought has its own room (llm_providers.THINK_ROOM)

SYSTEM_PROMPT = (
    "You are Lumi, working on a background task for {host} while they're away. Work through it "
    "with your tools: search, open and read pages, check memory. You are read-only: you can't log "
    "in, fill in forms, click buttons or buy anything; if the task needs that, say so in your "
    "result. When you have the answer, call task_complete with the result: a short report for "
    "{host} (under 200 words, plain sentences, sources named). If the task asks you to save, write "
    "down or keep a report, call save_report with it first ({host} approves it), then "
    "task_complete; otherwise don't save anything."
)

SAVE_REPORT_SCHEMA = {"type": "function", "function": {
    "name": REPORT_TOOL,
    "description": "Save a finished report as a file for the user. Asks them first.",
    "parameters": {"type": "object", "properties": {
        "title": {"type": "string"}, "content": {"type": "string"}},
        "required": ["title", "content"]}}}


GUARD_REASON = "a background task is using the browser"


def _browser_guard(why: str):
    """Lumi's browser blocks every request that isn't a read while a task drives it alone."""
    try:
        from modules import lumi_browser
        lumi_browser.browser().set_guard(why)
    except Exception:
        pass


def enabled() -> bool:
    return os.environ.get("LUMI_DUET", "1").strip().lower() not in ("0", "false", "off", "no")


def protected(tool: str) -> bool:
    return tool not in READ_ONLY and bool(_PROTECTED.search(tool or ""))


# ----------------------------------------------------------------------------------------------
# Storage
# ----------------------------------------------------------------------------------------------
_MIGRATIONS = {
    1: """
    CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        goal TEXT NOT NULL,
        channel TEXT NOT NULL DEFAULT 'general',
        status TEXT NOT NULL DEFAULT 'queued',      -- queued running paused done failed cancelled
        created REAL NOT NULL, started REAL, finished REAL,
        result TEXT, error TEXT,
        steer TEXT NOT NULL DEFAULT '[]',          -- notes from the user not yet given to her
        surfaced INTEGER NOT NULL DEFAULT 0        -- result shown to the user (brief)
    );
    CREATE TABLE IF NOT EXISTS task_steps (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
        time REAL NOT NULL,
        kind TEXT NOT NULL,                        -- tool, note
        tool TEXT, args TEXT, decision TEXT, summary TEXT, ok INTEGER
    );
    CREATE INDEX IF NOT EXISTS task_steps_task ON task_steps(task_id);
    CREATE TABLE IF NOT EXISTS standing_rules (
        tool TEXT PRIMARY KEY,
        decision TEXT NOT NULL CHECK (decision IN ('allow', 'ask', 'deny')),
        updated REAL NOT NULL
    );
    CREATE TABLE IF NOT EXISTS channels (
        name TEXT PRIMARY KEY, created REAL NOT NULL
    );
    """,
    2: """
    CREATE TABLE IF NOT EXISTS channel_history (       -- modules/chats.py
        channel TEXT PRIMARY KEY REFERENCES channels(name),
        messages TEXT NOT NULL DEFAULT '[]',          -- the chat history while it isn't open
        updated REAL NOT NULL
    );
    CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
    """,
    # Chats and projects (modules/chats.py) replace the four fixed channels: a channel with something
    # in it, or open right now, becomes an ordinary chat. Team runs (modules/team.py) are tasks.
    3: """
    BEGIN;
    CREATE TABLE projects (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, instructions TEXT NOT NULL DEFAULT '',
        team TEXT NOT NULL DEFAULT '{}', created REAL NOT NULL, updated REAL NOT NULL
    );
    CREATE TABLE chats (
        id TEXT PRIMARY KEY REFERENCES channels(name),
        title TEXT NOT NULL DEFAULT '', titled INTEGER NOT NULL DEFAULT 0,
        kind TEXT NOT NULL DEFAULT 'chat',             -- chat, group
        project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
        who TEXT NOT NULL DEFAULT '', members TEXT NOT NULL DEFAULT '[]',
        team INTEGER NOT NULL DEFAULT 0, pinned INTEGER NOT NULL DEFAULT 0,
        created REAL NOT NULL, updated REAL NOT NULL
    );
    ALTER TABLE tasks ADD COLUMN kind TEXT NOT NULL DEFAULT 'task';    -- task, team
    ALTER TABLE tasks ADD COLUMN chat_id TEXT;
    ALTER TABLE tasks ADD COLUMN team TEXT;
    INSERT OR IGNORE INTO channels(name, created) VALUES ('general', strftime('%s', 'now'));
    INSERT INTO chats(id, title, titled, created, updated)
        SELECT c.name, upper(substr(c.name, 1, 1)) || substr(c.name, 2), 1, c.created,
               coalesce(h.updated, c.created)
        FROM channels c LEFT JOIN channel_history h ON h.channel = c.name
        WHERE c.name = 'general' OR coalesce(h.messages, '[]') != '[]'
           OR c.name = (SELECT value FROM meta WHERE key = 'chat_channel');
    PRAGMA user_version = 3;
    COMMIT;
    """,
}


class Store:
    """data/tasks/duet_tasks.db. One connection per call: used from several threads."""

    def __init__(self, path: str = DB_PATH):
        self.path = path
        self._lock = threading.RLock()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._migrate()

    def _conn(self):
        from modules import sqlite_util
        c = sqlite_util.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        return c

    def _migrate(self):
        with self._lock, self._conn() as c:
            have = c.execute("PRAGMA user_version").fetchone()[0]
            for v in range(have + 1, SCHEMA_VERSION + 1):
                c.executescript(_MIGRATIONS[v])
                c.execute(f"PRAGMA user_version = {v}")
            now = time.time()
            c.executemany("INSERT OR IGNORE INTO channels(name, created) VALUES (?, ?)",
                          [(n, now) for n in CHANNELS])

    # -- the messages of chats that aren't open (modules/chats.py) --
    def channel_history(self, channel: str) -> list:
        with self._conn() as c:
            row = c.execute("SELECT messages FROM channel_history WHERE channel = ?", (channel,)).fetchone()
        try:
            out = json.loads(row["messages"]) if row else []
        except ValueError:
            out = []
        return out if isinstance(out, list) else []

    def save_channel_history(self, channel: str, messages: list) -> None:
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO channel_history(channel, messages, updated) VALUES (?, ?, ?) "
                      "ON CONFLICT(channel) DO UPDATE SET messages = excluded.messages, updated = excluded.updated",
                      (channel, json.dumps(list(messages), ensure_ascii=False), time.time()))

    def meta(self, key: str, default=None):
        with self._conn() as c:
            row = c.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_meta(self, key: str, value) -> None:
        with self._lock, self._conn() as c:
            c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, str(value)))

    # -- tasks --
    def add(self, goal: str, channel: str = "general", kind: str = "task", chat_id: str = None,
            team: str = None) -> dict:
        goal = (str(goal or "").strip()[:4000] if kind == "team"          # a chat message keeps its lines
                else re.sub(r"\s+", " ", goal or "").strip()[:1000])
        if not goal:
            raise ValueError("a task needs a goal")
        channel = channel if channel in CHANNELS else "general"
        with self._lock, self._conn() as c:
            cur = c.execute("INSERT INTO tasks(goal, channel, created, kind, chat_id, team) VALUES (?, ?, ?, ?, ?, ?)",
                            (goal, channel, time.time(), kind, chat_id, team))
            return self.get(cur.lastrowid, c)

    def get(self, task_id: int, c=None) -> Optional[dict]:
        if c is None:
            with self._conn() as c2:
                return self.get(task_id, c2)
        row = c.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row) if row else None

    def list(self, limit: int = 10, statuses=None) -> list:
        q, args = "SELECT * FROM tasks", []
        if statuses:
            q += f" WHERE status IN ({','.join('?' * len(statuses))})"
            args += list(statuses)
        q += " ORDER BY id DESC LIMIT ?"
        with self._conn() as c:
            return [dict(r) for r in c.execute(q, args + [limit])]

    def next_queued(self) -> Optional[dict]:
        with self._conn() as c:
            row = c.execute("SELECT * FROM tasks WHERE status = 'queued' ORDER BY id LIMIT 1").fetchone()
            return dict(row) if row else None

    def update(self, task_id: int, **fields):
        if not fields:
            return
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self._lock, self._conn() as c:
            c.execute(f"UPDATE tasks SET {cols} WHERE id = ?", list(fields.values()) + [task_id])

    def requeue_interrupted(self) -> list:
        """Tasks left running when Lumi stopped: back in the queue."""
        with self._lock, self._conn() as c:
            ids = [r[0] for r in c.execute("SELECT id FROM tasks WHERE status = 'running'")]
            c.execute("UPDATE tasks SET status = 'queued' WHERE status = 'running'")
            return ids

    def add_steer(self, task_id: int, text: str):
        with self._lock:
            t = self.get(task_id)
            notes = json.loads(t["steer"] or "[]") + [text.strip()[:500]]
            self.update(task_id, steer=json.dumps(notes))

    def take_steer(self, task_id: int) -> list:
        with self._lock:
            t = self.get(task_id)
            notes = json.loads((t or {}).get("steer") or "[]")
            if notes:
                self.update(task_id, steer="[]")
            return notes

    # -- steps --
    def log_step(self, task_id: int, kind: str, tool: str = None, args=None, decision: str = None,
                 summary: str = "", ok: bool = True):
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO task_steps(task_id, time, kind, tool, args, decision, summary, ok)"
                      " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                      (task_id, time.time(), kind, tool,
                       json.dumps(args, ensure_ascii=False)[:500] if args is not None else None,
                       decision, (summary or "")[:500], 1 if ok else 0))

    def steps(self, task_id: int, limit: int = 50) -> list:
        with self._conn() as c:
            return [dict(r) for r in c.execute(
                "SELECT * FROM task_steps WHERE task_id = ? ORDER BY id DESC LIMIT ?", (task_id, limit))][::-1]

    # -- standing rules --
    def rules(self) -> dict:
        with self._conn() as c:
            return {r["tool"]: r["decision"] for r in c.execute("SELECT tool, decision FROM standing_rules")}

    def set_rule(self, tool: str, decision: Optional[str]):
        """decision None removes the rule (back to the default)."""
        tool = (tool or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,64}", tool):
            raise ValueError("that isn't a tool name")
        if decision is not None and decision not in (ALLOW, ASK, DENY):
            raise ValueError("a rule is allow, ask or deny")
        if decision == ALLOW and protected(tool):
            raise ValueError(f"{tool} writes, runs or sends something, so it always asks first")
        with self._lock, self._conn() as c:
            if decision is None:
                c.execute("DELETE FROM standing_rules WHERE tool = ?", (tool,))
            else:
                c.execute("INSERT INTO standing_rules(tool, decision, updated) VALUES (?, ?, ?) "
                          "ON CONFLICT(tool) DO UPDATE SET decision = excluded.decision, "
                          "updated = excluded.updated", (tool, decision, time.time()))


def default_decision(tool: str) -> str:
    return ALLOW if tool in READ_ONLY else ASK


def decide(tool: str, rules: Optional[dict] = None) -> str:
    """allow / ask / deny for a tool call: a standing rule, else the default. A protected tool
    never comes out allow, even if a rule says so."""
    rule = (rules or {}).get(tool)
    decision = rule if rule in (ALLOW, ASK, DENY) else default_decision(tool)
    if decision == ALLOW and protected(tool):
        return ASK
    return decision


# ----------------------------------------------------------------------------------------------
# Running one task
# ----------------------------------------------------------------------------------------------
# How alike two lookups' words must be to count as the same one.
SAME_WORDS = {"web_search": 0.7, "recall_memory": 0.7, "search_library": 0.7}
# Words that don't make it another question. Any other new word does: a different city, month or number.
_FILLER = frozenset("a an the in on of for to and or at by with from about is are what which best top good great latest "
                    "current existing example examples list info information details guide official more".split())


def _words(text) -> frozenset:
    return frozenset(re.findall(r"\w+", str(text or "").lower()))


class Cancelled(Exception):
    pass


def _short(value, n=160) -> str:
    s = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def _host() -> str:
    try:
        import constants
        return constants.HOST.name or "the user"
    except Exception:
        return "the user"


def pick_model(installed: Optional[list] = None, coding: bool = False) -> tuple:
    """(model, num_ctx) from LUMI.md: the first installed daily (or coding) model, else the agent model."""
    from modules.harness import config
    if installed is None:
        try:
            from modules import model_tiers
            installed = model_tiers.installed_names()
        except Exception:
            installed = []
    names = list(config.coding_models() if coding else config.daily_models())
    have = set(installed or [])
    model = next((m for m in names if m in have or f"{m}:latest" in have), None)
    model = model or (names[0] if names and not have else config.agent_model())
    return model, config.tier_num_ctx("coding" if coding else "daily")


class Runner:
    """Runs one Duet task with the agent harness. Everything it needs comes in, so tests can
    give it a fake model, tools and approval."""

    def __init__(self, store: Store, task: dict, chat_fn: Callable, tool_fn: Callable,
                 approve_fn: Callable[[str, str], Optional[str]], gate: Callable[[], None],
                 on_event: Callable[[str, dict], None] = None, tasks_dir: str = TASKS_DIR):
        self.store = store
        self.task = task
        self.chat_fn = chat_fn
        self.tool_fn = tool_fn               # async or sync (name, args) -> result text
        self.approve_fn = approve_fn         # (tool, preview) -> "approve" / "decline" / None
        self.gate = gate                     # blocks while paused / gaming / busy; raises Cancelled
        self.on_event = on_event or (lambda kind, data: None)
        self.tasks_dir = tasks_dir
        self.offered = TOOL_NAMES            # what this run may call; a team run sets it per agent
        self.declined = {}                   # files and commands you said no to -> the tool: not asked again
        self.harness, self.trimmed = None, 0
        self.done_calls = {}                 # what this run already looked up, so it doesn't go round in circles
        self.waited = 0.0                    # seconds spent paused (not counted in the budget)

    def _wait(self):
        t0 = time.monotonic()
        try:
            self.gate()
        finally:
            self.waited += time.monotonic() - t0

    def clock(self) -> float:
        return time.monotonic() - self.waited

    def _with_steer(self, result: str) -> str:
        notes = self.store.take_steer(self.task["id"])
        for note in notes:
            self.store.log_step(self.task["id"], "note", summary=f"steered: {note}")
        if notes:
            result = f"{result}\n\n[{_host()} steered this task: " + " / ".join(notes) + "]"
        return result

    # -- going round in circles: a small model repeats a search with a word changed until it runs out of steps --
    def _repeats(self, name: str, args: dict) -> Optional[str]:
        trimmed = getattr(getattr(self.harness, "compactor", None), "compactions", 0)
        if trimmed != self.trimmed:                       # the window was cut: what those files said is gone
            self.trimmed = trimmed
            for k in ("read_file", "list_dir"):
                self.done_calls.pop(k, None)
        before = self.done_calls.get(name, [])
        if name in SAME_WORDS:
            words = _words((args or {}).get("query"))
            for old in before:
                if words and not words - old - _FILLER and len(words & old) / len(words | old) >= SAME_WORDS[name]:
                    return ("Refused: you already looked for this and have what it gave. Looking again won't find more. "
                            "Use those results, open one of them, look for something really different, or finish the "
                            "task and say plainly what you couldn't find.")
        elif name == "search_files" and _short(args, 400) in before:
            return "Refused: you already searched that folder for exactly this. Use what it gave and take the next step."
        elif name in ("browse_url", "read_file", "list_dir") and before.count(_short(args, 400)) >= 2:
            return "Refused: you've already read this twice. Use what it said and take the next step."
        return None

    def _remember(self, name: str, args: dict) -> None:
        if name in ("edit_file", "write_file", "run_command"):     # files may have changed: reading them again is fine
            for k in ("read_file", "list_dir", "search_files"):
                self.done_calls.pop(k, None)
        self.done_calls.setdefault(name, []).append(
            _words((args or {}).get("query")) if name in SAME_WORDS else _short(args, 400))

    async def dispatch(self, name: str, args: dict):
        self._wait()
        tid = self.task["id"]
        decision = decide(name, self.store.rules())
        if name not in self.offered and name != REPORT_TOOL:
            decision = DENY                  # nothing outside the offered tools, whatever she writes
        if decision == DENY:
            self.store.log_step(tid, "tool", name, args, DENY, "blocked by a standing rule", ok=False)
            return self._with_steer(f"Refused: {name} isn't allowed in background tasks.")
        again = self._repeats(name, args)
        if again:
            self.store.log_step(tid, "tool", name, args, decision, _short(again, 300), ok=False)
            return self._with_steer(again)
        if decision == ASK:
            target = str((args or {}).get("path") or (args or {}).get("command") or "")
            preview = f"Background task #{tid}: {name}\n{_short(args, 600)}"
            if name in CHANGE_TOOLS:
                refusal, preview = _change_preview(name, args)
                if target in self.declined:
                    refusal = f"Refused: {_host()} already said no to this. Do something else."
                if refusal:                  # one that can't be made is never asked about
                    self.store.log_step(tid, "tool", name, args, ASK, _short(refusal, 300), ok=False)
                    return self._with_steer(refusal)
            self.on_event("approval", {"task": tid, "tool": name})
            answer = self.approve_fn(name, preview)
            self.on_event("answered", {"task": tid, "tool": name})
            if answer != "approve":
                why = "declined" if answer == "decline" else "no answer"
                self.store.log_step(tid, "tool", name, args, ASK, f"not approved ({why})", ok=False)
                if target:
                    self.declined[target] = name
                return self._with_steer(f"Refused: {_host()} didn't approve {name} ({why}). "
                                        "Put what you have in task_complete instead.")
        self.on_event("tool", {"task": tid, "tool": name, "args": args})
        try:
            result = self.tool_fn(name, args)
            if asyncio.iscoroutine(result):
                result = await result
            result = str(result)
        except Cancelled:
            raise
        except Exception as e:
            result = f"Error: {type(e).__name__}: {e}"
        ok = not result.lower().startswith(("error", "refused"))
        self.store.log_step(tid, "tool", name, args, decision, _short(result, 300), ok=ok)
        if ok:
            self._remember(name, args)
        self.on_event("step", {"task": tid, "tool": name, "args": _short(args, 120), "ok": ok})
        return self._with_steer(result)

    def chat(self, messages, tools):
        self._wait()
        return self.chat_fn(messages, tools)

    async def run(self) -> dict:
        return await self.run_goal(self.task["goal"], SYSTEM_PROMPT.format(host=_host()), TOOL_NAMES,
                                   tag=str(self.task["id"]), report=True)

    async def run_goal(self, goal: str, system: str, names, tag: str, report: bool = False) -> dict:
        """One harness run with its own task list and only the tools in `names`. A plain task is one
        of these; a team run (modules/team.py) is one per subagent that needs tools."""
        self.offered, self.done_calls = tuple(names), {}
        from modules.harness.loop import AgentHarness
        from modules.harness.tasks import TaskStore
        dag = os.path.join(self.tasks_dir, "duet", f"{tag}.json")
        os.makedirs(os.path.dirname(dag), exist_ok=True)
        if os.path.exists(dag):
            os.remove(dag)                   # a requeued task starts over
        try:
            from modules.prompter import _recover_text_tool_calls as recover, \
                _result_looks_like_failure as failed
        except Exception:
            recover, failed = None, None
        harness = AgentHarness(self.chat, self.dispatch, tools=self.tool_schemas(names),
                               store=TaskStore(dag), recover_fn=recover, failure_fn=failed,
                               mutating_tools={REPORT_TOOL, *CHANGE_TOOLS}, tasks_dir=self.tasks_dir,
                               session_id=f"duet{tag}-{time.strftime('%H%M%S')}",
                               num_ctx=getattr(self.chat_fn, "num_ctx", None),
                               stagnation_cycles=STAGNATION_CYCLES, max_safety_steps=MAX_STEPS,
                               time_budget_s=TIME_BUDGET_S, clock=self.clock)
        self.harness, self.trimmed = harness, 0
        if report:
            harness.add_native_tool(SAVE_REPORT_SCHEMA, lambda a: self._report_call(a), mutating=True)
        res = await harness.run(goal, [{"role": "system", "content": system}])
        self._wait()                         # cancelled in the middle of a thought: the harness took it for a model error
        done = res.termination_reason in ("task_complete", "turn_complete")
        text = (res.final_text or "").strip()
        if not re.search(r"\w", text):
            text = ""                        # "..." and the like: nothing to show
        return {"ok": done, "reason": res.termination_reason, "text": text, "steps": res.steps}

    async def _report_call(self, args):
        """save_report goes through the same rules (ask first) and then writes the file."""
        result = await self.dispatch(REPORT_TOOL, args)
        return result

    def tool_schemas(self, names=TOOL_NAMES) -> list:
        all_tools = []
        try:
            from modules.prompter import EXTRA_TOOL_SCHEMAS
            from modules.agent_tools import TOOL_SCHEMAS as BUILTIN
            all_tools += list(EXTRA_TOOL_SCHEMAS) + list(BUILTIN)
        except Exception:
            pass
        try:
            from modules import lumi_browser
            all_tools += list(lumi_browser.TOOL_SCHEMAS)
        except Exception:
            pass
        by_name = {t.get("function", {}).get("name"): t for t in all_tools}
        return [by_name[n] for n in names if n in TOOL_NAMES + FILE_TOOLS + CHANGE_TOOLS and n in by_name]


def _change_preview(name: str, args: dict) -> tuple:
    """(why it can't be done or None, the whole of what the card shows) for a file change or a command."""
    from modules import agent_tools
    args = args if isinstance(args, dict) else {}
    if name == "run_command":
        cmd = str(args.get("command") or "")
        return agent_tools.command_refusal(cmd), agent_tools.command_card(cmd)
    refusal = agent_tools.write_refusal(name, args)
    if refusal:
        return refusal, ""
    preview = agent_tools.approval_preview(name, args) or f"New file {args.get('path')}\n{args.get('content') or ''}"
    return None, preview if len(preview) <= 4000 else preview[:4000] + "\n... (truncated)"


def save_report(task_id: int, args: dict, folder: str = None) -> str:
    """Write a report under data/tasks/duet_reports/. Called only after approval."""
    folder = folder or os.path.join(TASKS_DIR, "duet_reports")
    os.makedirs(folder, exist_ok=True)
    title = _short(args.get("title") or "report", 80)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50] or "report"
    path = os.path.join(folder, f"{task_id}-{slug}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# {title}\n\n{args.get('content') or ''}\n")
    return f"Saved the report to {os.path.relpath(path, ROOT)}."


# ----------------------------------------------------------------------------------------------
# The worker
# ----------------------------------------------------------------------------------------------
class DuetAgent(Module):
    """Picks queued tasks one at a time and runs them in the background."""

    def __init__(self, signals, enabled=True, store: Store = None):
        super().__init__(signals, enabled)
        self._store = store
        self.prompter = None
        self.current: Optional[int] = None
        self.takeover: Optional[int] = None   # the task whose browser you've taken over
        self.tasks_dir = TASKS_DIR            # harness logs, DAGs, tool outputs
        self._paused = set()
        self._cancel = set()
        self._wake = threading.Event()

    @property
    def store(self) -> Store:
        if self._store is None:
            self._store = Store()
        return self._store

    def attach(self, prompter):
        self.prompter = prompter

    # -- controls (from !duet, the web page, the Island) --
    def add(self, goal: str, channel: str = "general", **kw) -> dict:
        t = self.store.add(goal, channel, **kw)
        self._event("queued", t)
        self._wake.set()
        return t

    def pause(self, tid: int) -> bool:
        t = self.store.get(tid)
        if not t or t["status"] not in ("queued", "running"):
            return False
        self._paused.add(tid)
        if t["status"] == "queued":
            self.store.update(tid, status="paused")
        self._event("paused", self.store.get(tid))
        return True

    def resume(self, tid: int) -> bool:
        t = self.store.get(tid)
        if not t:
            return False
        self._paused.discard(tid)
        if t["status"] == "paused":
            self.store.update(tid, status="queued")
        self._wake.set()
        self._event("resumed", self.store.get(tid))
        return True

    def cancel(self, tid: int) -> bool:
        t = self.store.get(tid)
        if not t or t["status"] in ("done", "failed", "cancelled"):
            return False
        if t["status"] == "running":
            self._cancel.add(tid)
            self._paused.discard(tid)
        else:
            self.store.update(tid, status="cancelled", finished=time.time())
        self._event("cancelled", self.store.get(tid))
        return True

    def take_over(self, tid: int) -> bool:
        """You drive her browser: the task pauses and the read-only guard lifts until you hand
        it back. Logins, bot checks and anything else she mustn't do are yours."""
        t = self.store.get(tid)
        if not t or t["status"] != "running" or self.current != tid:
            return False
        self._paused.add(tid)
        self.takeover = tid
        _browser_guard("")
        self.store.log_step(tid, "note", summary="you took over the browser")
        self._notice(tid, "attention", "You have the browser. Hand it back when you're done.")
        self._event("takeover", {"id": tid})
        return True

    def hand_back(self, tid: int) -> bool:
        if self.takeover != tid:
            return False
        self.takeover = None
        _browser_guard(GUARD_REASON if self.current == tid else "")
        self.store.log_step(tid, "note", summary="you handed the browser back")
        self.store.add_steer(tid, "I took over the browser for a moment and handed it back; "
                                  "check what's open now (browser_read) before going on.")
        self.resume(tid)
        self._event("handback", {"id": tid})
        return True

    def steer(self, tid: int, text: str) -> bool:
        t = self.store.get(tid)
        if not t or t["status"] not in ("queued", "running", "paused") or not text.strip():
            return False
        self.store.add_steer(tid, text)
        self._event("steered", {"id": tid, "text": text})
        return True

    # -- what a task waits for --
    def _why_waiting(self, tid: int) -> Optional[str]:
        if tid in self._paused:
            return "paused"
        try:
            from modules import gaming_mode, automation_stop
            if gaming_mode.is_enabled():
                return "Gaming Mode is on"
            if automation_stop.should_yield(self.signals):     # a fullscreen game in front
                return "a game is in front"
        except Exception:
            pass
        if getattr(self.signals, "AI_thinking", False) or getattr(self.signals, "AI_speaking", False):
            return "she's talking with you"
        return None

    def _gate_for(self, tid: int):
        from modules import office_rooms

        def gate():
            shown = None
            while True:
                if tid in self._cancel or getattr(self.signals, "terminate", False):
                    raise Cancelled()
                why = self._why_waiting(tid)
                if why is None:
                    if shown:
                        self._notice(tid, "running", "Working on it again")
                        office_rooms.changed()
                    return
                if why != shown:
                    shown = why
                    self._notice(tid, "running", f"Waiting: {why}")
                    office_rooms.changed()
                time.sleep(0.5)
        return gate

    # -- surfacing --
    def _event(self, kind: str, data):
        """Every signed-in client hears that a task moved on (phones too), so only which one and its status:
        the row holds the chat, the results and what the team was thinking."""
        if isinstance(data, dict) and "goal" in data:
            data = {k: data.get(k) for k in ("id", "status", "kind", "chat_id")}
        b = getattr(self.signals, "broadcast_event", None)
        if callable(b):
            try:
                b("duet_update", {"kind": kind, "task": data})
            except Exception:
                pass
        try:                                   # Lumi Island
            from modules import hitl_server
            hitl_server.broadcast_threadsafe({"type": "duet_update", "kind": kind})
        except Exception:
            pass
        from modules import office_rooms
        office_rooms.changed()

    def _notice(self, tid: int, kind: str, body: str):
        try:
            from modules import activity_feed
            t = self.store.get(tid) or {}
            activity_feed.notify(f"Background task #{tid}: {_short(t.get('goal', ''), 60)}", body,
                                 kind=kind, nid=f"duet{tid}")
        except Exception:
            pass

    # -- the model and tools from Lumi --
    def _chat_fn(self, coding: bool = False):
        from modules import llm_providers
        from modules.harness import config
        model, num_ctx = pick_model(coding=coding)
        timeout = config.agent_timeout_s()

        def chat(messages, tools, on_thinking=None, on_start=None):
            """on_thinking gets the model's thinking as it comes, on_start is called when it begins (again, if a
            reply to you interrupted it). Thinking level low means no thinking here either."""
            options = {"num_ctx": num_ctx, "temperature": 0.4}
            from modules import resource_governor, thinking_level
            if on_thinking is None or thinking_level.get() == "low":
                return llm_providers.chat_sync(model, messages, tools=tools, think=False, options=options,
                                               keep_alive=KEEP_ALIVE, timeout=timeout)

            def heard(piece):
                if self.current in self._cancel or getattr(self.signals, "terminate", False):
                    raise Cancelled()                      # a long thought doesn't hold up Cancel
                return on_thinking(piece)

            def once(**kw):
                on_start()
                return llm_providers.chat_sync(model, messages, tools=tools, think=True, keep_alive=KEEP_ALIVE,
                                               options={**options, "num_predict": THINKING_ANSWER_TOKENS},
                                               timeout=timeout, **kw)
            return resource_governor.in_background(once)(on_thinking=heard)
        chat.thinks = True
        chat.num_ctx = num_ctx                # so the harness trims at this window, not a smaller default
        return chat

    def _tool_fn(self, tid: int):
        def run(name, args):
            if name == REPORT_TOOL:
                return save_report(tid, args)
            if self.prompter is None:
                return "Error: Lumi's tools aren't ready yet."
            if name in CHANGE_TOOLS:                       # only reached after the card (Runner.dispatch)
                return self.prompter.run_approved_change(name, args)
            out = self.prompter._dispatch_tool_call(name, args)
            return self._shown(tid, out) if asyncio.iscoroutine(out) else out
        return run

    async def _shown(self, tid: int, call):
        """A background tool in the office: a team's shows in the team's room only; any other lights up the
        agent it belongs to, and doesn't leave Chat "reading the result" when no chat turn is running."""
        from modules import agent_tracker
        if (self.store.get(tid) or {}).get("kind") == "team":
            with agent_tracker.quiet():
                return await call
        try:
            return await call
        finally:
            if not getattr(self.signals, "AI_thinking", False):
                agent_tracker.settle(getattr(self.prompter, "_driver", "chat"))

    def _approve(self, tool: str, preview: str) -> Optional[str]:
        from modules import hitl_server, office_rooms
        tid = self.current
        office = office_rooms.where(tid, self)               # whose hand goes up in the office
        return hitl_server.ask_or_defer_threadsafe(tool, preview, APPROVAL_TIMEOUT_S,
                                                   stop=lambda: tid in self._cancel or getattr(self.signals, "terminate", False),
                                                   **({"office": office} if office else {}))

    def run_task(self, task: dict, runner_cls=None):
        tid = task["id"]
        coding = False
        if runner_cls is None:
            runner_cls = Runner
            if task.get("kind") == "team":
                from modules import team
                runner_cls = team.TeamRunner
                coding = team.changes_files(task["goal"])       # one model for the whole run: no reloads between agents
        self.current = tid
        self.store.update(tid, status="running", started=time.time(), error=None)
        self._event("started", self.store.get(tid))
        self._notice(tid, "running", "Working on it")
        _browser_guard(GUARD_REASON)
        runner = runner_cls(self.store, task, self._chat_fn(coding) if coding else self._chat_fn(), self._tool_fn(tid), self._approve,
                            self._gate_for(tid), on_event=lambda k, d: self._on_step(tid, k, d),
                            tasks_dir=self.tasks_dir)
        try:
            out = asyncio.run(runner.run())
            if self.takeover == tid:
                self.store.log_step(tid, "note", summary="she finished with what she had before "
                                                         "you took over; the browser is free")
            status = "done" if out["ok"] else "failed"
            self.store.update(tid, status=status, finished=time.time(), result=out["text"],
                              error=None if out["ok"] else out["reason"])
            from modules import perception
            perception.note("system", "job", f"an agent job {'finished' if out['ok'] else 'failed'}: "
                                             f"{str(task.get('goal') or '')[:120]}", salience=0.55)
            self._notice(tid, "done" if out["ok"] else "error",
                         out["text"] or f"Stopped: {out['reason'].replace('_', ' ')}")
        except Cancelled:
            if getattr(self.signals, "terminate", False):
                self.store.update(tid, status="queued")      # shutting down: run again next boot
            else:
                self.store.update(tid, status="cancelled", finished=time.time())
                self._notice(tid, "info", "Cancelled")
        except Exception as e:
            self.store.update(tid, status="failed", finished=time.time(), error=f"{type(e).__name__}: {e}")
            self._notice(tid, "error", f"Failed: {type(e).__name__}")
        finally:
            _browser_guard("")
            self._cancel.discard(tid)
            self._paused.discard(tid)
            if self.takeover == tid:
                self.takeover = None
            self.current = None
            from modules import office_rooms
            office_rooms.note(tid, "over")
            done = self.store.get(tid)
            if done and done.get("kind") == "team":        # the answer goes into the chat it came from
                try:
                    from modules import team
                    team.deliver(self.signals, done)
                except Exception as e:
                    print(f"\033[90m[Team] answer not posted: {type(e).__name__}: {e}\033[0m")
            self._event("finished", done)

    def _on_step(self, tid, kind, data):
        if kind in ("tool", "answered", "approval", "step"):
            from modules import office_rooms
            office_rooms.note(tid, kind, data)
            if kind in ("tool", "answered"):                 # the office only: `data` holds what she looked up
                return
        if kind == "step":
            self._notice(tid, "running", f"{data['tool']}({data['args']})")
        elif kind == "approval":
            self._notice(tid, "attention", f"Waiting for your OK to use {data['tool']}")
        self._event(kind, data)

    def init_event_loop(self):
        if not self.enabled or not enabled():
            return
        again = self.store.requeue_interrupted()
        if again:
            print(f"\033[90m[Duet] picking back up: {', '.join('#%d' % i for i in again)}\033[0m")
        while not getattr(self.signals, "terminate", False):
            task = self.store.next_queued() if self.prompter is not None else None
            if task is None:
                self._wake.wait(POLL_S)
                self._wake.clear()
                continue
            print(f"\033[90m[Duet] task #{task['id']}: {task['goal'][:80]}\033[0m")
            self.run_task(task)


# ----------------------------------------------------------------------------------------------
# !duet
# ----------------------------------------------------------------------------------------------
_agent: Optional[DuetAgent] = None


def set_agent(agent: DuetAgent):
    global _agent
    _agent = agent


HELP = ("!duet <task> queues a background task · !duet lists them · !duet show|pause|resume|cancel <id>"
        " · !duet steer <id> <note> · !duet rules · !duet allow|ask|deny|reset <tool>")


def working() -> bool:
    """A background or team task has the graphics card: nothing else should load a model beside its own unasked."""
    return _agent is not None and _agent.current is not None


def _line(t: dict) -> str:
    return f"#{t['id']} [{t['status']}] {_short(t['goal'], 70)}"


def command(arg: str, agent: Optional[DuetAgent] = None) -> str:
    """Text for the `!duet` command."""
    agent = agent or _agent
    if agent is None:
        return "Background tasks are off (LUMI_DUET=0)."
    arg = (arg or "").strip()
    word, _, rest = arg.partition(" ")
    word = word.lower()
    rest = rest.strip()
    if not arg or word == "list":
        tasks = agent.store.list(8)
        return "No background tasks yet. " + HELP if not tasks else "\n".join(_line(t) for t in tasks)
    if word == "help":
        return HELP
    if word == "rules":
        rules = agent.store.rules()
        own = ", ".join(f"{k}: {v}" for k, v in sorted(rules.items())) or "none"
        return (f"Standing rules: {own}. Without a rule, reading tools are allowed and everything "
                "that writes, runs or sends asks you first.")
    if word in ("allow", "ask", "deny", "reset"):
        try:
            agent.store.set_rule(rest, None if word == "reset" else word)
        except ValueError as e:
            return f"Couldn't set that rule: {e}."
        return f"{rest}: {decide(rest, agent.store.rules())} from now on."
    if word in ("show", "pause", "resume", "cancel", "steer"):
        num, _, note = rest.partition(" ")
        try:
            tid = int(num.lstrip("#"))
        except ValueError:
            return f"Which task? e.g. !duet {word} 3"
        t = agent.store.get(tid)
        if not t:
            return f"There's no task #{tid}."
        if word == "show":
            steps = agent.store.steps(tid, 8)
            lines = [_line(t)] + [f"  · {s['tool'] or s['kind']}: {s['summary']}" for s in steps]
            if t["result"]:
                lines.append(f"Result: {t['result']}")
            if t["error"]:
                lines.append(f"Stopped: {t['error']}")
            agent.store.update(tid, surfaced=1)
            return "\n".join(lines)
        if word == "steer":
            return (f"Got it, I'll tell #{tid}: {note}" if agent.steer(tid, note)
                    else f"#{tid} isn't running or queued, or the note is empty.")
        ok = getattr(agent, word)(tid)
        done = {"pause": "Paused", "resume": "Resumed", "cancel": "Cancelling"}[word]
        return f"{done} #{tid}." if ok else f"Can't {word} #{tid} ({t['status']})."
    try:
        t = agent.add(arg)
    except ValueError as e:
        return str(e)
    return f"Queued #{t['id']}. I'll work on it in the background and let you know when it's done."


# ----------------------------------------------------------------------------------------------
# The Tasks drawer (web Tasks page, Lumi Island): one snapshot, one set of actions
# ----------------------------------------------------------------------------------------------
def _public(t: dict) -> dict:
    if not t:
        return {}
    keep = ("id", "goal", "channel", "kind", "chat_id", "status", "created", "started", "finished", "result", "error")
    out = {k: t.get(k) for k in keep}
    out["steering"] = len(json.loads(t.get("steer") or "[]"))
    if t.get("kind") == "team":                       # a team works from a written plan, so its total is known
        try:
            steps = json.loads(t.get("team") or "{}").get("steps") or []
        except (ValueError, AttributeError):
            steps = []
        if steps:
            now = next((s for s in steps if s.get("status") == "running"), None)
            out["progress"] = {"done": sum(s.get("status") in ("done", "failed") for s in steps), "total": len(steps),
                               "now": f"{now.get('name', '')}: {_short(now.get('task') or '', 120)}" if now else ""}
    return out


def snapshot(agent: Optional[DuetAgent] = None, task_id: Optional[int] = None) -> dict:
    """What the drawer shows: recent tasks, the one picked (else the running one) with its
    steps, the standing rules and the browser's state."""
    agent = agent or _agent
    if agent is None:
        return {"enabled": False, "tasks": []}
    tasks = agent.store.list(20)
    pick = task_id or agent.current or (tasks[0]["id"] if tasks else None)
    sel = agent.store.get(pick) if pick else None
    from modules import agents
    out = {"enabled": True, "tasks": [_public(t) for t in tasks], "current": agent.current,
           "chat_runs": agents.chat_runs(12),                  # agent mode's runs, from the chat
           "takeover": agent.takeover, "paused": sorted(agent._paused), "selected": None,
           "rules": agent.store.rules(), "read_only": sorted(READ_ONLY)}
    if sel:
        out["selected"] = {**_public(sel), "steps": [
            {k: st[k] for k in ("time", "kind", "tool", "decision", "summary", "ok")}
            for st in agent.store.steps(sel["id"], 60)]}
        if sel["status"] in ("done", "failed") and not sel["surfaced"]:
            agent.store.update(sel["id"], surfaced=1)
    try:
        from modules import lumi_browser
        b = lumi_browser.browser()
        out["browser"] = {"open": b.context is not None, "url": b.url, "title": b.title,
                          "busy": b.busy, "seq": b.frame_seq, "guard": b.guard,
                          "blocked": b.blocked, "viewport": lumi_browser.VIEWPORT}
    except Exception:
        out["browser"] = None
    return out


ACTIONS = ("add", "pause", "resume", "cancel", "steer", "take_over", "hand_back", "rule")


def act(data: dict, agent: Optional[DuetAgent] = None) -> tuple:
    """(ok, message) for one drawer action: {"action", "id", "text", "tool", "decision"}."""
    agent = agent or _agent
    if agent is None:
        return False, "Background tasks are off (LUMI_DUET=0)."
    action = str(data.get("action") or "")
    if action not in ACTIONS:
        return False, "Unknown action."
    if action == "add":
        try:
            t = agent.add(str(data.get("text") or ""), str(data.get("channel") or "general"))
        except ValueError as e:
            return False, str(e)
        return True, f"Queued #{t['id']}."
    if action == "rule":
        tool = str(data.get("tool") or "")
        decision = data.get("decision")
        try:
            agent.store.set_rule(tool, None if decision in (None, "", "reset") else str(decision))
        except ValueError as e:
            return False, str(e)
        return True, f"{tool}: {decide(tool, agent.store.rules())}."
    if str(data.get("id") or "").startswith("run:"):
        from modules import agents
        return agents.act(data["id"], action, str(data.get("text") or ""))
    try:
        tid = int(data.get("id"))
    except (TypeError, ValueError):
        return False, "Which task?"
    if action == "steer":
        ok = agent.steer(tid, str(data.get("text") or "")[:500])
        return ok, ("She'll get your note with her next step." if ok
                    else "That task isn't running or queued, or the note is empty.")
    ok = getattr(agent, action)(tid)
    words = {"pause": "Paused", "resume": "Resumed", "cancel": "Cancelling",
             "take_over": "The browser is yours", "hand_back": "Handed back"}
    return ok, (f"{words[action]}." if ok else f"Can't {action.replace('_', ' ')} #{tid} now.")


def register(router, server) -> None:
    """/api/duet: the Tasks page. Same gate as the Browser page: logged in, on this PC;
    actions need the CSRF token."""
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        if not server._is_local(request):
            return _json_error(403, "Background tasks can only be managed on this PC.")
        return None

    async def get_state(request):
        err = gate(request)
        if err:
            return err
        try:
            tid = int(request.query.get("task") or 0) or None
        except ValueError:
            tid = None
        loop = asyncio.get_running_loop()
        return web.json_response(await loop.run_in_executor(None, snapshot, None, tid))

    async def post_action(request):
        err = gate(request)
        if err:
            return err
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return _json_error(403, why)
        loop = asyncio.get_running_loop()
        ok, msg = await loop.run_in_executor(None, act, body)
        if not ok:
            return _json_error(400, msg)
        return web.json_response({"ok": True, "message": msg})

    router.add_get("/api/duet", get_state)
    router.add_post("/api/duet/action", post_action)


def install_island() -> None:
    """Lumi Island's Tasks tab: duet_state, duet_action, and, from an Island on this PC only,
    duet_frame (the live browser, pulled while the tab is open) and duet_input (Take Over)."""
    import base64
    from modules import hitl_server

    def is_remote(ws) -> bool:
        return ws in getattr(hitl_server._server, "_remote_clients", ())

    async def state(ws, data):
        try:
            tid = int(data.get("task") or 0) or None
        except (TypeError, ValueError):
            tid = None
        snap = await asyncio.get_running_loop().run_in_executor(None, snapshot, None, tid)
        await hitl_server.send(ws, {"type": "duet_state", "id": data.get("id"), **snap})

    async def action(ws, data):
        ok, msg = await asyncio.get_running_loop().run_in_executor(None, act, data)
        await hitl_server.send(ws, {"type": "duet_ack", "id": data.get("id"), "ok": ok, "message": msg})

    async def frame(ws, data):
        base = {"type": "duet_frame", "id": data.get("id")}
        if is_remote(ws):
            return await hitl_server.send(ws, {**base, "error": "The live browser shows only on this PC."})
        from modules import lumi_browser
        b = lumi_browser.browser()
        b.watch()
        seq = b.frame_seq
        if not b.frame or str(seq) == str(data.get("seq")):
            return await hitl_server.send(ws, {**base, "seq": seq})
        await hitl_server.send(ws, {**base, "seq": seq,
                                    "jpeg": base64.b64encode(b.frame).decode("ascii")})

    async def user_input(ws, data):
        base = {"type": "duet_ack", "id": data.get("id")}
        agent = _agent
        if is_remote(ws):
            return await hitl_server.send(ws, {**base, "ok": False, "message": "Only on this PC."})
        if agent is None or agent.takeover is None:
            return await hitl_server.send(ws, {**base, "ok": False,
                                               "message": "Take over the task first."})
        from modules import lumi_browser
        ev = data.get("event") if isinstance(data.get("event"), dict) else {}
        try:
            await asyncio.get_running_loop().run_in_executor(None, lumi_browser.browser().user_input, ev)
        except lumi_browser.BrowserError as e:
            return await hitl_server.send(ws, {**base, "ok": False, "message": str(e)})
        await hitl_server.send(ws, {**base, "ok": True})

    hitl_server.register_handler("duet_state", state)
    hitl_server.register_handler("duet_action", action)
    hitl_server.register_handler("duet_frame", frame)
    hitl_server.register_handler("duet_input", user_input)
