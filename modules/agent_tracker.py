"""
Agent tracker: what each of Lumi's agents is doing right now, for the Pipeline
view (web app and Lumi Island).

The team is ROSTER, one character per kind of work Lumi actually does:

    chat       talks with you: every chat reply, her voice and persona
    plan       agent mode: turns a request into tasks, tracks them, hands work
               to the others and to subagents, checks it's done
    research   finds things out: web search, memory, the library, reading files,
               deals, meetings
    browser    her own browser (modules/lumi_browser.py): opens, reads, clicks
               and types in pages you can watch on the Browser page
    build      makes and changes things: files, the terminal, Claude Code, MCP
               tools
    operate    uses your apps and PC: desktop windows, email & calendar,
               finance, Spotify, VTube Studio, Minecraft (via the SDK)

Adding an agent later is one Role here (its tools and tool-name prefixes say
which calls it shows), a seat in web/pixel-office/office.js (its "agents" map)
and, optionally, a sprite sheet (scripts/lumi_pixel_art.py --agents <id>);
without a sheet the Pipeline draws a placeholder in its accent colour.

Older names still work (LEGACY): lead and main -> chat, office -> build,
minecraft and system -> operate.

Each agent has:
    status      idle | thinking | executing | waiting_approval | error
    task        what it's doing, in a few words
    progress    0-100
    model       the routed tier: haiku | sonnet | opus (or None)
    model_name  the model that actually runs it, e.g. "qwen3:8b" or
                "Claude Code (opus)", so the tier label never misleads
    label, role, order   from ROSTER, so pages can list the team without
                         keeping their own copy
    station, visual_state   where it works and how the pixel character looks:
                         any waiting_approval -> waving, any error -> alarm

update(...) is thread-safe and calls every registered callback with a fresh
snapshot when something changed. The approval server registers one that pushes
{"type": "agent_update", "agents": {...}} to the island.
"""

from __future__ import annotations

import contextlib
import contextvars
import copy
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Tuple


@dataclass(frozen=True)
class Role:
    id: str
    label: str
    role: str                               # one line: what it does
    station: str                            # desk | whiteboard | bookshelf | workbench | server_rack
    working: str = "typing"                 # visual_state while thinking or executing
    resting: str = "sitting"                # visual_state while idle
    tools: FrozenSet[str] = frozenset()     # built-in tools it shows
    prefixes: Tuple[str, ...] = ()          # tool-name prefixes it shows (mcp__, sdk__)


ROSTER: Tuple[Role, ...] = (
    Role("chat", "Chat", "Talks with you: every reply, her voice and persona", "desk"),
    Role("plan", "Plan", "Agent mode: splits a request into tasks, tracks them, hands work out",
         "whiteboard", working="typing", resting="standing",
         tools=frozenset({"task_list", "task_add", "task_next", "task_complete", "task_fail",
                          "spawn_subagent", "workflow_run"})),
    Role("research", "Research", "Finds things out: web search, memory, the library, files",
         "bookshelf", working="reading",
         tools=frozenset({"web_search", "recall_memory", "search_library",
                          "read_file", "list_dir", "search_files"})),
    Role("browser", "Browser", "Her own browser: opens, reads and clicks pages you can watch",
         "desk", working="reading",
         tools=frozenset({"browse_url", "browser_click", "browser_type", "browser_scroll",
                          "browser_back", "browser_read"})),
    Role("build", "Build", "Makes things: files, the terminal, Claude Code, MCP tools",
         "workbench", tools=frozenset({"write_file", "edit_file", "run_command", "run_in_terminal"}),
         prefixes=("mcp__",)),
    Role("operate", "Operate", "Uses your apps and PC: mail, calendar, Spotify, avatar, games",
         "server_rack", working="blinking", resting="standing",
         tools=frozenset({"dispatch_game_command", "look_at_minecraft", "vtube_move",
                          "vtube_set_expression"}),
         prefixes=("sdk__",)),
)
ROLES: Dict[str, Role] = {r.id: r for r in ROSTER}
AGENTS = tuple(r.id for r in ROSTER)
DEFAULT_AGENT = "chat"
LEGACY = {"lead": "chat", "main": "chat", "office": "build", "minecraft": "operate", "system": "operate"}
STATUSES = ("idle", "thinking", "executing", "waiting_approval", "error")
MODELS = ("haiku", "sonnet", "opus")
MAX_TASK_CHARS = 140

STATIONS = {r.id: r.station for r in ROSTER}

# Built-in tools by who does them (everyday tools carry their own AGENT).
PLAN_TOOLS = ROLES["plan"].tools
RESEARCH_TOOLS = ROLES["research"].tools
BROWSER_TOOLS = ROLES["browser"].tools
BUILD_TOOLS = ROLES["build"].tools
OPERATE_TOOLS = ROLES["operate"].tools


def agent_id_for(name: str) -> str:
    """An agent id, or an older name for one (lead, main, office, ...), as today's id."""
    return LEGACY.get(name, name)


def agent_for_tool(name: str) -> str:
    """Which character shows a built-in tool running (chat when nobody claims it)."""
    for r in ROSTER:
        if name in r.tools or any(name.startswith(p) for p in r.prefixes):
            return r.id
    return DEFAULT_AGENT


def visual_state(agent_id: str, status: str) -> str:
    agent_id = agent_id_for(agent_id)
    if status == "waiting_approval":
        return "waving"
    if status == "error":
        return "alarm"
    r = ROLES.get(agent_id)
    if r is None:
        return "standing"
    return r.resting if status == "idle" else r.working


def _fresh(r: Role, order: int) -> Dict[str, Any]:
    return {"status": "idle", "task": "", "progress": 0, "model": None, "model_name": None,
            "label": r.label, "role": r.role, "order": order,
            "station": r.station, "visual_state": visual_state(r.id, "idle"), "updated": time.time()}


class AgentTracker:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._callbacks: List[Callable[[dict], None]] = []
        self._agents: Dict[str, Dict[str, Any]] = {r.id: _fresh(r, i) for i, r in enumerate(ROSTER)}

    def register(self, fn: Callable[[dict], None]) -> None:
        """fn(snapshot) runs after every change, from whichever thread made it."""
        self._callbacks.append(fn)

    def unregister(self, fn: Callable[[dict], None]) -> None:
        try:
            self._callbacks.remove(fn)
        except ValueError:
            pass

    def snapshot(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._agents)

    def get(self, agent_id: str) -> Dict[str, Any]:
        agent_id = agent_id_for(agent_id)
        with self._lock:
            return dict(self._agents[agent_id])

    def update(self, agent_id: str, status: str, task: Optional[str] = None,
               progress: Optional[int] = None, model: Optional[str] = None,
               model_name: Optional[str] = None) -> bool:
        """Set an agent's state. Fields left as None keep their value, except
        that going idle clears the task and progress. Returns True if anything
        changed (and the callbacks ran)."""
        agent_id = agent_id_for(agent_id)
        if agent_id not in AGENTS:
            raise ValueError(f"unknown agent {agent_id!r}; expected one of {AGENTS}")
        if status not in STATUSES:
            raise ValueError(f"unknown status {status!r}; expected one of {STATUSES}")
        if model is not None and model not in MODELS:
            raise ValueError(f"unknown model {model!r}; expected one of {MODELS}")
        with self._lock:
            cur = self._agents[agent_id]
            new = dict(cur)
            new["status"] = status
            if status == "idle":
                new["task"] = "" if task is None else " ".join(str(task).split())[:MAX_TASK_CHARS]
                new["progress"] = 0 if progress is None else _clamp(progress)
            else:
                if task is not None:
                    new["task"] = " ".join(str(task).split())[:MAX_TASK_CHARS]
                if progress is not None:
                    new["progress"] = _clamp(progress)
            if model is not None:
                new["model"] = model
            if model_name is not None:
                new["model_name"] = str(model_name)[:60]
            new["visual_state"] = visual_state(agent_id, status)
            if {k: v for k, v in new.items() if k != "updated"} == {k: v for k, v in cur.items() if k != "updated"}:
                return False
            new["updated"] = time.time()
            self._agents[agent_id] = new
            snap = copy.deepcopy(self._agents)
        for fn in list(self._callbacks):
            try:
                fn(snap)
            except Exception:
                pass
        return True

    def settle(self, agent_id: str) -> None:
        """End of a piece of work: back to idle, unless it ended in an error
        (that stays on show until the agent's next piece of work)."""
        agent_id = agent_id_for(agent_id)
        with self._lock:
            status = self._agents[agent_id]["status"]
        if status != "error":
            self.update(agent_id, "idle")


def _clamp(value: Any) -> int:
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError):
        return 0


tracker = AgentTracker()


_quiet = contextvars.ContextVar("agent_tracker_quiet", default=False)


@contextlib.contextmanager
def quiet():
    """Work that shows somewhere else (an agent team has its own room, modules/office_rooms.py) doesn't
    light up Lumi's six agents. Only for the code inside, not for a chat turn running meanwhile."""
    token = _quiet.set(True)
    try:
        yield
    finally:
        _quiet.reset(token)


def update(agent_id, status, task=None, progress=None, model=None, model_name=None) -> bool:
    if _quiet.get():
        return False
    return tracker.update(agent_id, status, task, progress, model, model_name)


def snapshot():
    return tracker.snapshot()


def unregister(fn) -> None:
    tracker.unregister(fn)


def register(fn) -> None:
    tracker.register(fn)


def get(agent_id):
    return tracker.get(agent_id)


def settle(agent_id) -> None:
    if _quiet.get():
        return
    tracker.settle(agent_id)
