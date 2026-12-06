"""
GitHub Actions and Claude's cloud sessions (after Cove's GitHubActions, CIActions and CloudSessions).

Needs a GitHub token you create yourself (fine-grained, the repos you want, "Actions: read and
write", "Pull requests: read", "Contents: read") in .env as GITHUB_TOKEN. Lumi never asks for
or stores your GitHub password.

  * Runs: the latest workflow runs of your repos, live; a notice when one finishes (passed or
    failed).
  * Re-run failed jobs on a failed run, and Run Deploy (a workflow whose name or file says
    "deploy") on a passed one: only from the dashboard buttons you click. Lumi's model can read
    the runs (github_ci_status) but cannot re-run or deploy anything.
  * Cloud sessions: open pull requests made by Claude on claude.ai/code (branch claude/...,
    or "Claude Code" in the description), with a link.

Repos: data/tasks/github.json {"repos": ["owner/name", ...]}; by default this project's own
origin remote. Checked every 60 s while a token is set.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from typing import Any, Dict, List, Optional

AGENT = "research"
CONFIRM_TOOLS: frozenset = frozenset()
TASKS = {"github_ci_status": "Checking GitHub Actions"}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "data", "tasks", "github.json")
API = "https://api.github.com"
POLL_S = 60
_REPO = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "github_ci_status",
        "description": "List the latest GitHub Actions runs and Claude cloud pull requests for the user's repos.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
]


class GitHubError(Exception):
    pass


def token() -> Optional[str]:
    t = (os.environ.get("GITHUB_TOKEN") or os.environ.get("LUMI_GITHUB_TOKEN") or "").strip()
    return t or None


def available(ctx=None) -> bool:
    return token() is not None and bool(repos())


def _origin_repo() -> Optional[str]:
    try:
        url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True, text=True,
                             timeout=5, **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {})
                             ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
    return m.group(1) if m else None


def repos() -> List[str]:
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            listed = json.load(f).get("repos") or []
    except (OSError, ValueError, AttributeError):
        listed = []
    out = [r for r in listed if isinstance(r, str) and _REPO.match(r)]
    if not out:
        own = _origin_repo()
        out = [own] if own else []
    return out[:10]


def set_repos(names: List[str]) -> List[str]:
    clean = [n.strip() for n in names if isinstance(n, str) and _REPO.match(n.strip())][:10]
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"repos": clean}, f, indent=1)
    os.replace(tmp, CONFIG_PATH)
    return repos()


def _call(method: str, path: str, body=None, http=None) -> Any:
    t = token()
    if not t:
        raise GitHubError("No GitHub token. Add GITHUB_TOKEN to .env (see docs/activity-feed.md).")
    if http is None:
        import requests
        http = requests.request
    try:
        r = http(method, API + path, json=body, timeout=15,
                 headers={"Authorization": f"Bearer {t}", "Accept": "application/vnd.github+json",
                          "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Lumi"})
    except Exception as e:
        raise GitHubError(f"couldn't reach GitHub ({type(e).__name__})")
    if r.status_code in (401, 403):
        raise GitHubError(f"GitHub refused the token (HTTP {r.status_code}); check its repo access and permissions.")
    if r.status_code == 404:
        raise GitHubError("GitHub says that repo or run doesn't exist (or the token can't see it).")
    if r.status_code >= 400:
        raise GitHubError(f"GitHub said HTTP {r.status_code}")
    if r.status_code == 204 or not (r.text or "").strip():
        return None
    return r.json()


def parse_run(repo: str, r: dict) -> dict:
    return {"repo": repo, "id": r.get("id"), "name": r.get("name") or r.get("display_title") or "workflow",
            "title": r.get("display_title") or "", "branch": r.get("head_branch") or "",
            "status": r.get("status") or "", "conclusion": r.get("conclusion"),
            "url": r.get("html_url") or "", "event": r.get("event") or "",
            "updated": r.get("updated_at") or r.get("run_started_at") or ""}


def is_claude_pr(pr: dict) -> bool:
    ref = ((pr.get("head") or {}).get("ref") or "").lower()
    body = (pr.get("body") or "").lower()
    return ref.startswith("claude/") or "claude code" in body or "claude.ai/code" in body


def fetch(http=None) -> Dict[str, List[dict]]:
    runs, cloud = [], []
    for repo in repos():
        data = _call("GET", f"/repos/{repo}/actions/runs?per_page=8", http=http) or {}
        runs += [parse_run(repo, r) for r in data.get("workflow_runs") or []]
        prs = _call("GET", f"/repos/{repo}/pulls?state=open&per_page=30", http=http) or []
        for pr in prs:
            if is_claude_pr(pr):
                cloud.append({"repo": repo, "number": pr.get("number"), "title": pr.get("title") or "",
                              "url": pr.get("html_url") or "", "branch": (pr.get("head") or {}).get("ref") or "",
                              "updated": pr.get("updated_at") or ""})
    runs.sort(key=lambda r: r["updated"], reverse=True)
    return {"runs": runs[:12], "cloud": cloud[:12]}


def rerun_failed(repo: str, run_id: int, http=None) -> None:
    if repo not in repos():
        raise GitHubError("That repo isn't one of yours in Lumi.")
    _call("POST", f"/repos/{repo}/actions/runs/{int(run_id)}/rerun-failed-jobs", http=http)


def deploy_workflow(repo: str, http=None) -> Optional[dict]:
    data = _call("GET", f"/repos/{repo}/actions/workflows", http=http) or {}
    for wf in data.get("workflows") or []:
        if wf.get("state") == "active" and ("deploy" in (wf.get("name") or "").lower()
                                            or "deploy" in (wf.get("path") or "").lower()):
            return wf
    return None


def run_deploy(repo: str, branch: str, http=None) -> str:
    if repo not in repos():
        raise GitHubError("That repo isn't one of yours in Lumi.")
    wf = deploy_workflow(repo, http)
    if not wf:
        raise GitHubError("No active workflow named deploy in that repo.")
    _call("POST", f"/repos/{repo}/actions/workflows/{wf['id']}/dispatches", {"ref": branch or "main"}, http=http)
    return wf.get("name") or "Deploy"


# ── live state ───────────────────────────────────────────────────────

_lock = threading.Lock()
_state: Dict[str, Any] = {"runs": [], "cloud": [], "error": None, "checked": None}
_seen: Dict[Any, str] = {}


def refresh(http=None, notify=None) -> Dict[str, Any]:
    """Fetch, and say once when a run that was running has finished."""
    try:
        data = fetch(http)
        err = None
    except GitHubError as e:
        data, err = {"runs": _state["runs"], "cloud": _state["cloud"]}, str(e)
    first = not _seen
    for r in data["runs"]:
        key = (r["repo"], r["id"])
        before = _seen.get(key)
        _seen[key] = r["status"]
        if not first and before and before != "completed" and r["status"] == "completed":
            if notify is None:
                from modules import activity_feed
                notify = activity_feed.notify
            ok = r["conclusion"] == "success"
            notify(f"{r['name']} {'passed' if ok else (r['conclusion'] or 'finished')}",
                   f"{r['repo']} · {r['branch']}", "done" if ok else "error", f"ci-{r['id']}")
    with _lock:
        _state.update(runs=data["runs"], cloud=data["cloud"], error=err, checked=time.time())
    return dict(_state)


def snapshot_extra() -> Optional[dict]:
    if not token():
        return None
    with _lock:
        return {"runs": list(_state["runs"]), "cloud": list(_state["cloud"]), "error": _state["error"],
                "repos": repos()}


class Monitor(threading.Thread):
    def __init__(self):
        super().__init__(name="github-ci", daemon=True)
        self._wake = threading.Event()

    def run(self):
        while True:
            if token():
                try:
                    refresh()
                    from modules import activity_feed
                    activity_feed.touch()
                except Exception:
                    pass
            self._wake.wait(POLL_S)
            self._wake.clear()

    def poke(self):
        self._wake.set()


_monitor: Optional[Monitor] = None


def install() -> None:
    global _monitor
    if _monitor is None:
        _monitor = Monitor()
        _monitor.start()


def poke() -> None:
    if _monitor is not None:
        _monitor.poke()


async def run_tool(name: str, args, ctx=None) -> str:
    import asyncio
    if name != "github_ci_status":
        return f"Error: unknown tool {name}."
    try:
        data = await asyncio.get_running_loop().run_in_executor(None, fetch)
    except GitHubError as e:
        return f"Error: {e}"
    lines = [f"{r['repo']} · {r['name']} on {r['branch']}: "
             f"{r['conclusion'] or r['status']}" for r in data["runs"][:8]]
    lines += [f"Claude PR {c['repo']}#{c['number']}: {c['title']}" for c in data["cloud"]]
    return "\n".join(lines) or "No workflow runs or Claude pull requests found."
