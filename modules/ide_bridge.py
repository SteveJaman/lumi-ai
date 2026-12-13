"""VS Code bridge: the Lumi extension (extension/vscode-lumi/) sends one diagnostic with
the lines around it; Lumi asks her coder model for a minimal fix and hands it back.

- `POST /ide/diagnostic` (Event API, 127.0.0.1:5057, same loopback/Host/no-Origin
  checks): {file, language, message, severity?, source?, code?, line, start_line,
  snippet}. Returns {"id", "status": "pending"}. Only what the extension sends is used:
  Lumi never opens the file, and only its base name reaches the model.
- `GET /ide/fix/<id>`: {status: pending | ready | failed, explanation, replacement,
  start_line, end_line, error?}. The extension shows the diff and applies it only when
  you click Apply, and only if those lines are still what was sent.
- One fix at a time on the roster's Coder (else LUMI.md `agent_model`), keep_alive short;
  refused in Gaming Mode; at most `MAX_PENDING` waiting; jobs expire after `TTL_S`.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from typing import Any, Callable, Dict, Optional

MAX_SNIPPET = 8000
MAX_PENDING = 3
TTL_S = 1800
_jobs: Dict[str, Dict[str, Any]] = {}
_lock = threading.Lock()
_run_lock = threading.Lock()          # one model call at a time

SYSTEM = (
    "You fix one compiler/linter diagnostic with the smallest possible change. You get the "
    "diagnostic and a numbered window of the file. Reply with ONLY a JSON object: "
    '{"explanation": "<one or two sentences, plain>", "replacement": "<the whole window, fixed>"}. '
    "Keep every line you don't need to change exactly as it is, including indentation. Don't add "
    "comments about the fix. If you can't fix it safely, reply "
    '{"explanation": "<why>", "replacement": null}.'
)


class BadDiagnostic(ValueError):
    pass


def _model():
    try:
        from modules.harness import config as hconfig
        fallback = hconfig.agent_model()
    except Exception:
        fallback = "qwen2.5-coder:14b"
    try:
        from modules import router
        return router.for_background("CODE_LIGHT", fallback, "2m")
    except Exception:
        return fallback, "2m"


def _clean(body: Dict[str, Any]) -> Dict[str, Any]:
    snippet = body.get("snippet")
    if not isinstance(snippet, str) or not snippet.strip():
        raise BadDiagnostic("snippet (the lines around the problem) is required")
    if len(snippet) > MAX_SNIPPET:
        raise BadDiagnostic(f"snippet is over {MAX_SNIPPET} characters")
    message = " ".join(str(body.get("message") or "").split())[:600]
    if not message:
        raise BadDiagnostic("message is required")
    try:
        start = int(body.get("start_line"))
        line = int(body.get("line"))
    except (TypeError, ValueError):
        raise BadDiagnostic("line and start_line must be numbers")
    n_lines = snippet.count("\n") + 1
    if start < 0 or not start <= line < start + n_lines:
        raise BadDiagnostic("line must fall inside the snippet")
    return {
        "file": os.path.basename(str(body.get("file") or "file"))[:120],
        "language": re.sub(r"[^\w#+.-]", "", str(body.get("language") or ""))[:30],
        "message": message,
        "severity": str(body.get("severity") or "error")[:12],
        "source": " ".join(str(body.get("source") or "").split())[:40],
        "code": str(body.get("code") or "")[:40],
        "line": line, "start_line": start, "end_line": start + n_lines - 1,
        "snippet": snippet,
    }


def build_messages(d: Dict[str, Any]):
    numbered = "\n".join(f"{d['start_line'] + i + 1:>5} | {ln}" for i, ln in enumerate(d["snippet"].split("\n")))
    where = f"{d['source']} {d['code']}".strip()
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": (
            f"File: {d['file']} ({d['language'] or 'unknown language'})\n"
            f"Diagnostic ({d['severity']}{', ' + where if where else ''}) at line {d['line'] + 1}: {d['message']}\n\n"
            f"Window (lines {d['start_line'] + 1}-{d['end_line'] + 1}, numbers are not part of the code):\n"
            f"{numbered}")},
    ]


def parse_reply(text: str, original: str) -> Dict[str, Any]:
    """{explanation, replacement} from the model's reply; replacement None if unusable."""
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    m = re.search(r"\{.*\}", t, flags=re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except ValueError:
        data = {}
    expl = " ".join(str(data.get("explanation") or "").split())[:400]
    rep = data.get("replacement")
    if not isinstance(rep, str) or not rep.strip():
        return {"explanation": expl or "I couldn't find a safe fix.", "replacement": None}
    rep = re.sub(r"(?m)^\s{0,4}\d+ \| ", "", rep) if re.match(r"^\s{0,4}\d+ \| ", rep) else rep
    if original.endswith("\n") != rep.endswith("\n"):
        rep = rep + "\n" if original.endswith("\n") else rep.rstrip("\n")
    if rep == original:
        return {"explanation": expl or "That code already looks right to me.", "replacement": None}
    return {"explanation": expl or "Here's a fix.", "replacement": rep}


def _gaming() -> bool:
    try:
        from modules import gaming_mode
        return bool(gaming_mode.is_enabled())
    except Exception:
        return False


def _expire(now: float) -> None:
    for k in [k for k, j in _jobs.items() if now - j["created"] > TTL_S]:
        _jobs.pop(k, None)


def submit(body: Dict[str, Any], chat_fn: Optional[Callable] = None, start: bool = True,
           clock: Callable[[], float] = time.time) -> Dict[str, Any]:
    d = _clean(body)
    if _gaming():
        raise BadDiagnostic("Gaming Mode is on, so Lumi isn't loading her coder model right now")
    now = clock()
    with _lock:
        _expire(now)
        if sum(1 for j in _jobs.values() if j["status"] == "pending") >= MAX_PENDING:
            raise BadDiagnostic("Lumi is already looking at a few problems; try again in a moment")
        jid = secrets.token_hex(8)
        _jobs[jid] = {"status": "pending", "created": now, "diag": d}
    if start:
        threading.Thread(target=run_job, args=(jid, chat_fn), name=f"ide-fix-{jid}", daemon=True).start()
    return {"id": jid, "status": "pending"}


def run_job(jid: str, chat_fn: Optional[Callable] = None) -> None:
    job = _jobs.get(jid)
    if not job:
        return
    d = job["diag"]
    try:
        with _run_lock:
            if chat_fn is None:
                from modules.llm_providers import chat_sync
                model, keep_alive = _model()
                chat_fn = lambda m: chat_sync(model, m, think=False, keep_alive=keep_alive,   # noqa: E731
                                               options={"temperature": 0.1, "num_predict": 2048})
            resp = chat_fn(build_messages(d))
        out = parse_reply(getattr(resp, "content", "") or "", d["snippet"])
        job.update(status="ready", **out)
    except Exception as e:
        job.update(status="failed", error=f"{type(e).__name__}: {str(e)[:160]}")
    try:
        from modules import activity_feed
        title = "Lumi has a fix" if job.get("replacement") else "Lumi looked at your error"
        activity_feed.notify(title, f"{d['file']}:{d['line'] + 1} — {job.get('explanation') or job.get('error', '')}"[:200],
                             "done" if job["status"] == "ready" else "attention", f"ide-{jid}")
    except Exception:
        pass


def result(jid: str) -> Optional[Dict[str, Any]]:
    job = _jobs.get(re.sub(r"[^0-9a-f]", "", jid or "")[:16])
    if job is None:
        return None
    d = job["diag"]
    out = {"id": jid, "status": job["status"], "start_line": d["start_line"], "end_line": d["end_line"]}
    for k in ("explanation", "replacement", "error"):
        if k in job:
            out[k] = job[k]
    return out
