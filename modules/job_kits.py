"""
Application kits: Claude (through the Claude Code CLI, no API key) writes a tailored resume and cover
letter for one tracked application, from your real resume and the job posting.

    Rules given to Claude: use only facts in your resume (no invented employers, dates, degrees or
    numbers), reorder and reword to fit the posting, and leave [brackets] where something is missing.
    Output: data/tasks/jobs/kits/<application id>/ with resume.md, cover_letter.md, notes.md and .docx
    copies of the resume and the cover letter, for you to review, edit and upload yourself.

Kits are queued and built one at a time in the background; the Jobs page shows each one's state and
the activity feed / Island say when it's ready. Nothing is sent anywhere but to Claude.
"""

from __future__ import annotations

import collections
import json
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from modules import job_tracker

FILES = ("resume.md", "cover_letter.md", "notes.md", "resume.docx", "cover_letter.docx")
MAX_QUEUE = 30
MAX_JOB_TEXT = 6000
DEFAULT_MODEL = "sonnet"

SYSTEM_NOTE = (
    "You are tailoring a job application for the user. Use ONLY facts found in their resume: never invent "
    "employers, titles, dates, degrees, certifications, metrics or skills. You may reorder, regroup, trim and "
    "reword to match the posting's language, and lead with the most relevant experience. Where a fact the "
    "posting wants is missing, write a short [bracketed placeholder] instead of making it up. Plain, "
    "ATS-friendly markdown: no tables, columns, images or emoji. Answer with exactly the three marked sections."
)

_SECTION = re.compile(r"^<<<\s*(RESUME|COVER LETTER|NOTES)\s*>>>\s*$", re.M | re.I)
_lock = threading.RLock()
_queue: "collections.deque[str]" = collections.deque()
_wake = threading.Event()
_worker: Optional[threading.Thread] = None


class KitError(RuntimeError):
    pass


def _dir(base: Optional[str]) -> str:
    return base or job_tracker.BASE


def kit_dir(app_id: str, base: str = None) -> str:
    if not re.fullmatch(r"[0-9a-f]{8}", app_id or ""):
        raise KitError("Bad application id.")
    return os.path.join(_dir(base), "kits", app_id)


def states(base: str = None) -> Dict[str, dict]:
    return job_tracker._read("kits.json", {}, base)


def _set_state(app_id: str, base: str = None, **kw) -> dict:
    with _lock:
        st = states(base)
        cur = st.get(app_id, {})
        cur.update(kw, at=time.time())
        st[app_id] = cur
        job_tracker._write("kits.json", st, base)
        return cur


def _job_text(app: dict, base: str = None) -> str:
    """The posting's description, when the match it came from had one (board searches do; alerts don't)."""
    if not app.get("job_id"):
        return ""
    data = job_tracker._read("matches.json", {}, base)
    m = next((x for x in data.get("matches", []) if x["id"] == app["job_id"]), None)
    return ((m or {}).get("text") or "")[:MAX_JOB_TEXT]


def build_prompt(resume: str, app: dict, job_text: str) -> str:
    posting = job_text.strip() or ("(No description available: only the title and company are known, so tailor "
                                   "to what that role usually asks for and keep the claims general.)")
    return "\n".join([
        f"Job: {app.get('title') or '(title unknown)'} at {app['company']}",
        f"Posting link: {app.get('url') or 'n/a'}",
        "", "=== JOB POSTING ===", posting,
        "", "=== MY RESUME (the only source of facts) ===", resume.strip(),
        "", "Write three sections, each starting with its marker line exactly as shown:",
        "<<<RESUME>>>",
        "The tailored resume in markdown: '# Name', a contact line, then '## ' sections with '- ' bullets.",
        "<<<COVER LETTER>>>",
        "A cover letter under 300 words, 'Dear Hiring Manager,' unless the posting names someone.",
        "<<<NOTES>>>",
        "3 to 6 '- ' bullets: what you emphasized, what you left out, and every [placeholder] I must fill.",
    ])


def split_sections(text: str) -> Dict[str, str]:
    parts = _SECTION.split(text or "")
    out: Dict[str, str] = {}
    for i in range(1, len(parts) - 1, 2):
        out[parts[i].upper()] = parts[i + 1].strip()
    if not out.get("RESUME") or not out.get("COVER LETTER"):
        raise KitError("Claude's answer didn't have the resume and cover letter sections; try again.")
    return out


def _runs(par, text: str) -> None:
    for i, chunk in enumerate(re.split(r"\*\*", text)):
        if chunk:
            par.add_run(chunk).bold = bool(i % 2)


def markdown_to_docx(md: str, path: str) -> None:
    """The small markdown subset the kit uses: # / ## / ### headings, - bullets, **bold**, paragraphs."""
    import docx
    from docx.shared import Pt
    doc = docx.Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    for raw in (md or "").splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        m = re.match(r"^(#{1,3})\s+(.*)$", line)
        if m:
            doc.add_heading(m.group(2).replace("**", ""), level=min(len(m.group(1)) - 1, 2) or 0)
            continue
        m = re.match(r"^\s*[-*•]\s+(.*)$", line)
        if m:
            _runs(doc.add_paragraph(style="List Bullet"), m.group(1))
            continue
        _runs(doc.add_paragraph(), line.strip())
    doc.save(path)


def _cli_runner(prompt: str, model: str) -> str:
    from modules import claude_chat, claude_code
    exe = claude_code.find_cli()
    if not exe:
        raise KitError("Claude Code isn't installed (the `claude` command wasn't found).")
    cmd = [exe, "-p", "--output-format", "json", "--tools", "", "--max-turns", "1", "--no-session-persistence",
           "--append-system-prompt", SYSTEM_NOTE, "--model", model]
    try:
        return claude_chat._run_cli(cmd, prompt)["text"]
    except claude_chat.ClaudeChatError as e:
        raise KitError(str(e))


def _model() -> str:
    try:
        from modules import claude_chat
        return claude_chat.pinned_model() or DEFAULT_MODEL
    except Exception:
        return DEFAULT_MODEL


def make_kit(app_id: str, base: str = None, runner: Callable[[str, str], str] = _cli_runner) -> dict:
    """Blocking: build one kit now. Returns its state."""
    app = next((a for a in job_tracker.list_apps(base) if a["id"] == app_id), None)
    if not app:
        raise KitError("That application is gone.")
    try:
        with open(job_tracker._path("resume.txt", base), "r", encoding="utf-8") as f:
            resume = f.read()
    except OSError:
        raise KitError("Upload your resume on the Jobs page first.")
    model = _model()
    _set_state(app_id, base, state="running", error="", model=model)
    text = runner(build_prompt(resume, app, _job_text(app, base)), model)
    sec = split_sections(text)
    d = kit_dir(app_id, base)
    os.makedirs(d, exist_ok=True)
    for name, key in (("resume.md", "RESUME"), ("cover_letter.md", "COVER LETTER"), ("notes.md", "NOTES")):
        with open(os.path.join(d, name), "w", encoding="utf-8") as f:
            f.write(sec.get(key, "") + "\n")
    markdown_to_docx(sec["RESUME"], os.path.join(d, "resume.docx"))
    markdown_to_docx(sec["COVER LETTER"], os.path.join(d, "cover_letter.docx"))
    return _set_state(app_id, base, state="done", error="", files=list(FILES),
                      notes=sec.get("NOTES", "")[:1500], company=app["company"], title=app.get("title", ""))


def read_file(app_id: str, name: str, base: str = None) -> str:
    if name not in FILES:
        raise KitError("Unknown kit file.")
    path = os.path.join(kit_dir(app_id, base), name)
    if not os.path.isfile(path):
        raise KitError("That kit isn't ready.")
    return path


# ── the background queue ─────────────────────────────────────────────────

def enqueue(app_ids: List[str], base: str = None) -> int:
    """Queue kits for these applications (skips ones queued or running). Returns how many were added."""
    if not os.path.isfile(job_tracker._path("resume.txt", base)):
        raise KitError("Upload your resume on the Jobs page first.")
    known = {a["id"] for a in job_tracker.list_apps(base)}
    added = 0
    with _lock:
        st = states(base)
        for aid in app_ids:
            if aid not in known or aid in _queue or st.get(aid, {}).get("state") in ("queued", "running"):
                continue
            if len(_queue) >= MAX_QUEUE:
                break
            _queue.append(aid)
            _set_state(aid, base, state="queued", error="")
            added += 1
    if added:
        _start(base)
        _wake.set()
    return added


def _tell(app_id: str, st: dict, base: str = None) -> None:
    app = next((a for a in job_tracker.list_apps(base) if a["id"] == app_id), {}) or {}
    company = app.get("company", "a job")
    if st.get("state") == "done":
        job_tracker._feed(f"Application kit ready: {company}", "Resume and cover letter are on the Jobs page.",
                          "done", f"kit-{app_id}")
    else:
        job_tracker._feed(f"Couldn't make the kit for {company}", st.get("error", ""), "error", f"kit-{app_id}")
    event = {"type": "job_kit", "id": app_id, "company": company, "title": app.get("title", ""),
             "state": st.get("state"), "error": st.get("error", "")}
    for fn in list(job_tracker._listeners):
        try:
            fn(event)
        except Exception:
            pass


def _loop(base: str = None, runner: Callable[[str, str], str] = _cli_runner) -> None:
    while True:
        with _lock:
            aid = _queue.popleft() if _queue else None
            if aid is None:
                _wake.clear()                       # under the lock, so an enqueue can't slip in between
        if aid is None:
            _wake.wait(600)
            continue
        try:
            st = make_kit(aid, base, runner)
        except Exception as e:
            st = _set_state(aid, base, state="error", error=str(e)[:300] if isinstance(e, KitError)
                            else f"{type(e).__name__}: {str(e)[:200]}")
        _tell(aid, st, base)


def _start(base: str = None) -> None:
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_loop, args=(base,), daemon=True, name="job-kits")
            _worker.start()


def recover(base: str = None) -> None:
    """Boot: kits left queued or running by a restart are marked as interrupted."""
    with _lock:
        st = states(base)
        changed = False
        for aid, s in st.items():
            if s.get("state") in ("queued", "running"):
                s.update(state="error", error="Interrupted by a restart; make it again.")
                changed = True
        if changed:
            job_tracker._write("kits.json", st, base)
