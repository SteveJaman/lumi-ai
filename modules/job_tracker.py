"""
Job tracker: your resume -> matching openings -> a tracker that follows each application by itself.

    Resume      upload a .pdf/.docx/.txt on the web Jobs page; Lumi pulls out your skills and target
                titles (editable), plus your location, level and the company boards to watch.
    Matches     modules/job_search.py searches public job boards and scores each opening against it.
    Tracker     every application has a status: saved, applied, interviewing, accepted, rejected,
                ghosted or withdrawn, with a dated history.
    Live status every 30 minutes Lumi reads your recent mail (Gmail / KSU, the same connection as the
                inbox tools) and moves an application when the company writes: "thank you for applying"
                -> applied (a new application is tracked automatically), "schedule an interview" ->
                interviewing, "unfortunately..." -> rejected, "pleased to offer" -> accepted. No reply
                for 21 days (setting) -> ghosted.
    Popups      a change to accepted, interviewing, rejected or ghosted (and a newly tracked
                application) pops up on the Island and lands in the activity feed.

Nothing is ever sent or submitted: Lumi doesn't apply for you, reply to recruiters or click links in
mail. Your resume and the tracker stay on this PC in data/tasks/jobs/ (gitignored). Searches send
only your target titles, your location and the company board names to the job boards.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

from modules import job_search

BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "tasks", "jobs")
STATUSES = ("saved", "applied", "interviewing", "accepted", "rejected", "ghosted", "withdrawn")
LABELS = {"saved": "Saved", "applied": "Applied", "interviewing": "Interviewing", "accepted": "Accepted / offer",
          "rejected": "Rejected", "ghosted": "Ghosted", "withdrawn": "Withdrawn"}
FINAL = ("accepted", "rejected", "withdrawn")
WAITING = ("applied", "interviewing")
NOTIFY = ("accepted", "interviewing", "rejected", "ghosted")
CHECK_EVERY_S = 30 * 60
SEARCH_EVERY_S = 12 * 3600
MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_SEEN = 3000

DEFAULT_PROFILE = {"skills": [], "titles": [], "location": "", "remote_ok": True, "level": "entry",
                   "watchlist": {"greenhouse": [], "lever": [], "ashby": []}, "ghost_days": 21,
                   "auto_search": True, "min_notify_score": 60, "applicant": {}}
APPLICANT_KEYS = ("first_name", "last_name", "email", "phone", "location", "linkedin", "github", "handshake", "website",
                  "school", "degree", "major", "grad_date", "work_authorized", "needs_sponsorship")

_lock = threading.RLock()
_listeners: List[Callable[[dict], None]] = []


class JobError(RuntimeError):
    pass


# ── storage ──────────────────────────────────────────────────────────────

def _path(name: str, base: str = None) -> str:
    return os.path.join(base or BASE, name)


def _read(name: str, default, base: str = None):
    try:
        with open(_path(name, base), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def _write(name: str, data, base: str = None) -> None:
    d = base or BASE
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, _path(name, base))


def get_profile(base: str = None) -> Dict[str, Any]:
    p = dict(DEFAULT_PROFILE)
    p.update(_read("profile.json", {}, base))
    w = dict(DEFAULT_PROFILE["watchlist"])
    w.update(p.get("watchlist") or {})
    p["watchlist"] = w
    return p


def _clean_list(v, n=40, size=60) -> List[str]:
    if isinstance(v, str):
        v = re.split(r"[,\n]", v)
    out = []
    for x in v or []:
        x = " ".join(str(x).split())[:size]
        if x and x.lower() not in (o.lower() for o in out):
            out.append(x)
    return out[:n]


def set_profile(values: Dict[str, Any], base: str = None) -> Dict[str, Any]:
    with _lock:
        p = get_profile(base)
        for k in ("skills", "titles"):
            if k in values:
                p[k] = _clean_list(values[k])
        if "location" in values:
            p["location"] = " ".join(str(values["location"] or "").split())[:80]
        if "remote_ok" in values:
            p["remote_ok"] = bool(values["remote_ok"])
        if "level" in values and values["level"] in ("intern", "entry", "any"):
            p["level"] = values["level"]
        if "auto_search" in values:
            p["auto_search"] = bool(values["auto_search"])
        if "ghost_days" in values:
            try:
                p["ghost_days"] = max(3, min(120, int(values["ghost_days"])))
            except (TypeError, ValueError):
                pass
        if isinstance(values.get("applicant"), dict):
            a = dict(p.get("applicant") or {})
            for k in APPLICANT_KEYS:
                if k in values["applicant"]:
                    v = " ".join(str(values["applicant"][k] or "").split())[:200]
                    if k in ("work_authorized", "needs_sponsorship") and v not in ("", "yes", "no"):
                        continue
                    if k in ("linkedin", "github", "handshake", "website") and v and not v.startswith(("https://", "http://")):
                        v = "https://" + v
                    a[k] = v
            p["applicant"] = a
        if isinstance(values.get("watchlist"), dict):
            for src in ("greenhouse", "lever", "ashby"):
                if src in values["watchlist"]:
                    p["watchlist"][src] = [n for n in _clean_list(values["watchlist"][src], 25, 60)
                                           if job_search._NAME_RE.match(n)]
        _write("profile.json", p, base)
        return p


def set_resume(filename: str, data: bytes, base: str = None) -> Dict[str, Any]:
    """Save the resume's text (not the file) and fill skills and titles from it."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in (".pdf", ".docx", ".txt", ".md"):
        raise JobError("Use a .pdf, .docx or .txt resume.")
    if not data or len(data) > MAX_RESUME_BYTES:
        raise JobError("The resume must be under 5 MB.")
    fd, tmp = tempfile.mkstemp(suffix=ext)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        text = job_search.extract_text(tmp)
    except JobError:
        raise
    except Exception as e:
        raise JobError(f"Couldn't read that file ({type(e).__name__}).")
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    text = (text or "").strip()
    if len(text) < 100:
        raise JobError("I couldn't find text in that file (a scanned PDF?). Try a .docx or a text PDF.")
    found = job_search.profile_from_resume(text)
    with _lock:
        os.makedirs(base or BASE, exist_ok=True)
        with open(_path("resume.txt", base), "w", encoding="utf-8") as f:
            f.write(text[:100_000])
        for old in os.listdir(base or BASE):              # the file itself, for upload fields on application forms
            if old.startswith("resume_file."):
                os.remove(_path(old, base))
        with open(_path("resume_file" + ext, base), "wb") as f:
            f.write(data)
        _write("resume.json", {"name": os.path.basename(filename)[:120], "chars": len(text), "at": time.time(),
                               "file": "resume_file" + ext}, base)
        p = get_profile(base)
        p["skills"] = found["skills"] or p["skills"]
        p["titles"] = found["titles"] or p["titles"]
        applicant = dict(p.get("applicant") or {})
        for k, v in job_search.contact_from_resume(text).items():
            if not applicant.get(k):
                applicant[k] = v
        p["applicant"] = applicant
        if not _read("profile.json", {}, base):
            p["level"] = found["level"] if found["level"] in ("intern", "entry", "any") else p["level"]
        _write("profile.json", p, base)
    return {"profile": p, "resume": _read("resume.json", {}, base)}


def resume_file(base: str = None) -> Optional[str]:
    """The uploaded resume file (not just its text), or None if it was uploaded before files were kept."""
    name = _read("resume.json", {}, base).get("file") or ""
    path = _path(name, base) if re.fullmatch(r"resume_file\.(pdf|docx|txt|md)", name) else ""
    return path if path and os.path.isfile(path) else None


# ── applications ─────────────────────────────────────────────────────────

def _state(base: str = None) -> Dict[str, Any]:
    st = _read("applications.json", {}, base)
    st.setdefault("apps", [])
    st.setdefault("seen", [])
    return st


def list_apps(base: str = None) -> List[dict]:
    return sorted(_state(base)["apps"], key=lambda a: a.get("updated", 0), reverse=True)


def _find(apps: List[dict], key: str) -> Optional[dict]:
    key = (key or "").strip().lower()
    hit = next((a for a in apps if a["id"] == key), None)
    if hit:
        return hit
    hits = [a for a in apps if key and (key in a["company"].lower() or key in a.get("title", "").lower())]
    return hits[0] if len(hits) == 1 else None


def add_app(company: str, title: str = "", url: str = "", status: str = "applied", source: str = "you",
            note: str = "", job_id: str = "", base: str = None, now: Optional[float] = None) -> dict:
    company = " ".join((company or "").split())[:100]
    if not company:
        raise JobError("Which company?")
    status = status if status in STATUSES else "applied"
    now = now or time.time()
    with _lock:
        st = _state(base)
        if job_id:
            dup = next((a for a in st["apps"] if a.get("job_id") == job_id), None)
            if dup:
                return dup
        app = {"id": uuid.uuid4().hex[:8], "company": company, "title": " ".join((title or "").split())[:160],
               "url": url if str(url).startswith(("https://", "http://")) else "", "job_id": job_id,
               "status": status, "source": source, "created": now, "updated": now, "last_activity": now,
               "history": [{"at": now, "status": status, "by": source, "note": note[:200]}]}
        st["apps"].append(app)
        _write("applications.json", st, base)
    return app


def set_status(key: str, status: str, note: str = "", by: str = "you", base: str = None,
               now: Optional[float] = None, notify: bool = True) -> dict:
    if status not in STATUSES:
        raise JobError(f"Status must be one of: {', '.join(STATUSES)}.")
    now = now or time.time()
    with _lock:
        st = _state(base)
        app = _find(st["apps"], key)
        if not app:
            raise JobError("I couldn't find that application (use its id or a unique company name).")
        changed = app["status"] != status
        app["status"] = status
        app["updated"] = now
        if by != "timer":
            app["last_activity"] = now
        app["history"].append({"at": now, "status": status, "by": by, "note": (note or "")[:200]})
        app["history"] = app["history"][-50:]
        _write("applications.json", st, base)
    if changed and notify and by != "you" and status in NOTIFY:
        _announce(app, status, note)
    return app


def delete_app(key: str, base: str = None) -> bool:
    with _lock:
        st = _state(base)
        app = _find(st["apps"], key)
        if not app:
            return False
        st["apps"] = [a for a in st["apps"] if a["id"] != app["id"]]
        _write("applications.json", st, base)
        return True


def stats(apps: List[dict]) -> Dict[str, int]:
    out = {s: 0 for s in STATUSES}
    for a in apps:
        out[a["status"]] = out.get(a["status"], 0) + 1
    out["total"] = len(apps)
    return out


# ── reading mail ─────────────────────────────────────────────────────────

_ATS = ("greenhouse", "lever.co", "workday", "icims", "smartrecruiters", "ashbyhq", "jobvite", "taleo",
        "successfactors", "bamboohr", "workable", "recruitee", "applytojob", "paylocity", "ultipro",
        "oraclecloud", "breezy", "jazzhr", "rippling", "linkedin.com", "indeed", "handshake")
_RULES: List[Tuple[str, re.Pattern]] = [
    ("accepted", re.compile(r"pleased to (extend|offer)|offer (letter|of employment)|we('d| would) like to "
                            r"(extend an |make you an )?offer|congratulations[^.]{0,80}\b(offer|selected|hired)|"
                            r"you('ve| have) been selected for the", re.I)),
    ("rejected", re.compile(r"unfortunately|not (to )?(be )?mov(e|ing) forward|decided (not )?to (move|go|proceed) "
                            r"forward with (other|another)|pursue other candidates|other candidates|"
                            r"will not be (moving|proceeding)|position has been filled|no longer (under|being) "
                            r"consider|not been selected|not selected|regret to inform|not a match at this time", re.I)),
    ("interviewing", re.compile(r"\binterview|phone screen|schedule (a |some )?(time|call|chat)|next (step|round)s?\b|"
                                r"(online|technical|coding) (assessment|challenge)|hackerrank|codesignal|"
                                r"your availability|move you forward", re.I)),
    ("applied", re.compile(r"thank(s| you) for (applying|your application|submitting)|application (has been |was )?"
                           r"(received|submitted|sent)|we('ve| have) received your application|"
                           r"your application (to|for|was)", re.I)),
]
_SUFFIX = re.compile(r"\b(inc|llc|ltd|corp|corporation|co|company|group|holdings|plc|technologies|technology|"
                     r"labs|the)\b\.?", re.I)
_SENDER_NOISE = re.compile(r"\b(recruiting|recruitment|careers?|talent( acquisition)?|acquisition|hiring( team)?|"
                           r"team|jobs?|hr|people|no-?reply|notifications?|via \w+|university|campus)\b", re.I)


def _about_an_application(msg: dict) -> bool:
    return bool(re.search(r"\bappl(y|ying|ied|ication)\b", f"{msg.get('subject', '')} {msg.get('snippet', '')}", re.I))


def classify(msg: dict) -> Optional[str]:
    if job_search.alert_source(msg.get("from_addr")) and not _about_an_application(msg):
        return None                                     # a job-alert digest, not news about an application
    text = f"{msg.get('subject', '')}\n{msg.get('snippet', '')}"
    for status, rx in _RULES:
        if rx.search(text):
            return status
    return None


def _norm(s: str) -> str:
    s = _SUFFIX.sub(" ", (s or "").lower())
    return " ".join(re.findall(r"[a-z0-9]+", s))


def _is_ats(msg: dict) -> bool:
    addr = (msg.get("from_addr") or "").lower()
    return any(a in addr for a in _ATS)


def matches_app(msg: dict, app: dict) -> bool:
    name = _norm(app["company"])
    if len(name) < 2:
        return False
    hay = " " + _norm(f"{msg.get('from_name', '')} {msg.get('subject', '')} {msg.get('snippet', '')}") + " "
    if f" {name} " in hay:
        return True
    domain = (msg.get("from_addr") or "").lower().split("@")[-1]
    return len(name.replace(" ", "")) >= 4 and name.replace(" ", "") in domain.replace("-", "")


def guess_company_title(msg: dict) -> Tuple[str, str]:
    subject = msg.get("subject") or ""
    m = re.search(r"application (?:was )?sent to (.+?)\s*$", subject, re.I) \
        or re.search(r"(?:applying|application) (?:to|at|with) (.+?)(?:[!.|,]| for |$)", subject, re.I)
    company = m.group(1).strip() if m else ""
    if not company:
        name = msg.get("from_name") or ""
        name = re.sub(r"<.*?>|\".*?\"", "", name)
        name = _SENDER_NOISE.sub(" ", name)
        company = " ".join(re.sub(r"[^A-Za-z0-9&.' -]", " ", name).split())
        if company.lower() in ("", "workday", "greenhouse", "lever", "icims", "linkedin", "indeed", "handshake"):
            company = ""
    t = re.search(r"\bfor (?:the |our )?(.+?)(?: position| role| job| opening| at |[!.|]|$)", subject, re.I)
    return company[:80], (t.group(1).strip()[:120] if t else "")


def check_mail(messages: List[dict], base: str = None, now: Optional[float] = None) -> List[dict]:
    """Apply recent mail to the tracker. Returns [{"app", "status", "new"?}] of what changed."""
    now = now or time.time()
    changes: List[dict] = []
    with _lock:
        st = _state(base)
        seen = set(st["seen"])
        oldest = min((a["created"] for a in st["apps"]), default=now) - 3 * 86400
        fresh = [m for m in sorted(messages, key=lambda m: m.get("ts") or 0)
                 if m.get("id") and f"{m.get('provider')}:{m['id']}" not in seen]
        for m in fresh:
            st["seen"].append(f"{m.get('provider')}:{m['id']}")
        st["seen"] = st["seen"][-MAX_SEEN:]
        _write("applications.json", st, base)
    for m in fresh:
        status = classify(m)
        if not status:
            continue
        ts = float(m.get("ts") or now)
        apps = list_apps(base)
        app = next((a for a in apps if matches_app(m, a) and ts >= a["created"] - 3 * 86400), None)
        note = f"Email: {(m.get('subject') or '')[:140]}"
        if app is None:
            if status == "applied" and (_is_ats(m) or "application" in (m.get("subject") or "").lower()) \
                    and ts >= oldest - 30 * 86400:
                company, title = guess_company_title(m)
                if company:
                    app = add_app(company, title, status="applied", source="email", note=note, base=base, now=ts)
                    changes.append({"app": app, "status": "applied", "new": True})
                    _announce(app, "applied", "Now tracking this application", new=True)
            continue
        cur = app["status"]
        if cur in FINAL or cur == status:
            with _lock:
                st = _state(base)
                a = _find(st["apps"], app["id"])
                if a and cur == status:
                    a["last_activity"] = max(a["last_activity"], ts)
                    _write("applications.json", st, base)
            continue
        if status == "applied" and cur == "interviewing":
            continue                                    # never step back
        app = set_status(app["id"], status, note, by="email", base=base, now=max(ts, app["updated"]))
        changes.append({"app": app, "status": status})
    return changes


def ghost_check(base: str = None, now: Optional[float] = None) -> List[dict]:
    now = now or time.time()
    days = get_profile(base).get("ghost_days", 21)
    out = []
    for a in list_apps(base):
        if a["status"] in WAITING and now - a["last_activity"] > days * 86400:
            out.append(set_status(a["id"], "ghosted", f"No reply in {days} days", by="timer", base=base, now=now))
    return out


# ── matches ──────────────────────────────────────────────────────────────

ALERT_KEEP_DAYS = 30
MAX_ALERT_JOBS = 400


def _store_matches(search_items: Optional[List[dict]], base: str = None, meta: Optional[dict] = None) -> List[dict]:
    """Write matches.json: board-search results (new ones, or the stored ones when None) plus the job-alert
    listings, scored against the profile. Marks new / first_seen / tracked and drops hidden ones."""
    profile = get_profile(base)
    with _lock:
        data = _read("matches.json", {}, base)
        old = {m["id"]: m for m in data.get("matches", [])}
        if search_items is None:
            search_items = [m for m in data.get("matches", []) if m.get("via") != "alert"]
        alerts = job_search.alert_matches(list(_read("alerts.json", {}, base).get("jobs", {}).values()), profile)
        ids = {m["id"] for m in search_items}
        items = list(search_items) + [a for a in alerts if a["id"] not in ids]
        tracked = {a.get("job_id") for a in list_apps(base)}
        hidden = set(data.get("hidden", []))
        now = time.time()
        for m in items:
            prev = old.get(m["id"]) or {}
            m["new"] = m["id"] not in old or bool(prev.get("new") and now - prev.get("first_seen", now) < 86400)
            m["first_seen"] = prev.get("first_seen") or now
            m["tracked"] = m["id"] in tracked
        items = [m for m in items if m["id"] not in hidden]
        items.sort(key=lambda m: (-m["score"], m["company"].lower()))
        data.update(meta or {})
        data.update(matches=items, hidden=sorted(hidden)[-500:])
        _write("matches.json", data, base)
    fresh = [m for m in items if m["id"] not in old and m["score"] >= profile.get("min_notify_score", 60)]
    if fresh and old:                                   # not on the very first search
        _feed(f"{len(fresh)} new job match{'es' if len(fresh) != 1 else ''}",
              f"Best: {fresh[0]['title']} at {fresh[0]['company']} ({fresh[0]['score']}%)", "info", "jobs-matches")
    return items


def run_search(base: str = None, http=None) -> Dict[str, Any]:
    profile = get_profile(base)
    if not profile["skills"] and not profile["titles"]:
        raise JobError("Add your resume (or some skills and target titles) on the Jobs page first.")
    res = job_search.search(profile, http=http, keep_text=True)
    res["matches"] = _store_matches(res["matches"], base, {"errors": res["errors"], "counts": res["counts"],
                                                           "scanned": res["scanned"], "at": time.time()})
    return res


# ── job-alert emails (LinkedIn, Handshake, Indeed, Glassdoor, ZipRecruiter) ──

def _alert_body(hub, msg: dict) -> Tuple[str, str]:
    """(plain text, html) of a job-alert email. Gmail gives the raw HTML (with the job links); other
    mailboxes give the text the inbox tools use."""
    pid, mid = msg.get("provider"), msg.get("id")
    prov = hub._provider(pid) if hasattr(hub, "_provider") else None
    acct = getattr(prov, "account", None)
    if acct is not None and hasattr(acct, "service"):
        from modules import workspace_hub as wh
        svc = acct.service("gmail", "v1")
        thread = acct.run(lambda: svc.users().threads().get(userId="me", id=mid, format="full").execute())
        plain, markup = [], []
        for m in thread.get("messages") or []:
            payload = m.get("payload") or {}
            plain.append(wh.gmail_body_text(payload))
            for part in wh._walk_parts(payload):
                data = (part.get("body") or {}).get("data")
                if data and part.get("mimeType") == "text/html" and not (part.get("filename") or "").strip():
                    markup.append(wh._b64url_decode(data))
        return "\n".join(plain), "\n".join(markup)
    thread = hub.get_message(pid, mid)
    return "\n".join(m.get("body", "") for m in thread.get("messages") or []), ""


def import_alerts(messages: List[dict], body_of: Callable[[dict], Tuple[str, str]], base: str = None,
                  now: Optional[float] = None) -> List[dict]:
    """Read job-alert emails not seen yet and keep their listings (30 days). Returns the new listings."""
    now = now or time.time()
    with _lock:
        st = _read("alerts.json", {}, base)
        seen = set(st.get("seen", []))
    todo = [m for m in messages if m.get("id") and job_search.alert_source(m.get("from_addr"))
            and f"{m.get('provider')}:{m['id']}" not in seen and not classify(m)]
    found: List[dict] = []
    done: List[str] = []
    for m in todo:
        try:
            text, markup = body_of(m)
        except Exception as e:
            print(f"[jobs] couldn't read alert {m.get('subject', '')[:60]!r} ({type(e).__name__})")
            continue
        done.append(f"{m.get('provider')}:{m['id']}")
        for j in job_search.parse_alert(text, markup, job_search.alert_source(m.get("from_addr"))):
            j.update(subject=(m.get("subject") or "")[:140], seen_at=float(m.get("ts") or now))
            found.append(j)
    with _lock:
        st = _read("alerts.json", {}, base)
        jobs = st.get("jobs", {})
        new = [j for j in found if j["id"] not in jobs]
        for j in found:
            jobs.setdefault(j["id"], j)
        keep = sorted((j for j in jobs.values() if now - j.get("seen_at", now) < ALERT_KEEP_DAYS * 86400),
                      key=lambda j: j.get("seen_at", 0))[-MAX_ALERT_JOBS:]
        st["jobs"] = {j["id"]: j for j in keep}
        st["seen"] = (st.get("seen", []) + done)[-MAX_SEEN:]
        st["checked_at"] = now
        _write("alerts.json", st, base)
    return new


MAX_PASTED_TEXT = 12000


def add_handshake_job(url: str, title: str, company: str, location: str = "", text: str = "",
                      apply_url: str = "", base: str = None) -> dict:
    """A Handshake posting you copied over yourself (Lumi never opens Handshake): it joins Matches,
    scored on the posting text when you paste it, which the application kit also uses. With the
    company's own apply link, Fill can fill that page; a Handshake-only application is yours to send."""
    jid = job_search.handshake_job_id(url)
    if not jid:
        raise JobError("Paste the job's Handshake link (app.joinhandshake.com/jobs/12345 or .../stu/jobs/12345).")
    title, company = " ".join(str(title or "").split())[:160], " ".join(str(company or "").split())[:100]
    if not title or not company:
        raise JobError("Add the job title and the company.")
    apply_url = str(apply_url or "").strip()[:400]
    if apply_url and not re.match(r"^https?://[^\s]+$", apply_url, re.I):
        raise JobError("The apply link must start with https://.")
    job = {"id": f"handshake:{jid}", "source": "handshake", "via": "pasted", "title": title, "company": company,
           "location": " ".join(str(location or "").split())[:120], "url": f"https://app.joinhandshake.com/jobs/{jid}",
           "text": str(text or "").strip()[:MAX_PASTED_TEXT], "apply_url": apply_url, "seen_at": time.time(),
           "subject": "added by you"}
    with _lock:
        st = _read("alerts.json", {}, base)
        st.setdefault("jobs", {})[job["id"]] = job
        _write("alerts.json", st, base)
        data = _read("matches.json", {}, base)
        if job["id"] in data.get("hidden", []):           # you hid it before; adding it again brings it back
            data["hidden"] = [h for h in data["hidden"] if h != job["id"]]
            _write("matches.json", data, base)
    items = _store_matches(None, base)
    return next((m for m in items if m["id"] == job["id"]), job)


def alert_counts(base: str = None) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for j in _read("alerts.json", {}, base).get("jobs", {}).values():
        if j.get("via") != "pasted":                    # jobs you added yourself aren't alert emails
            out[j["source"]] = out.get(j["source"], 0) + 1
    return out


def hide_match(job_id: str, base: str = None) -> None:
    with _lock:
        data = _read("matches.json", {}, base)
        data["hidden"] = sorted(set(data.get("hidden", [])) | {job_id})[-500:]
        data["matches"] = [m for m in data.get("matches", []) if m["id"] != job_id]
        _write("matches.json", data, base)


def track_match(job_id: str, status: str = "saved", base: str = None) -> dict:
    data = _read("matches.json", {}, base)
    m = next((x for x in data.get("matches", []) if x["id"] == job_id), None)
    if not m:
        raise JobError("That match is gone; search again.")
    app = add_app(m["company"], m["title"], m["url"], status, source="match", job_id=job_id, base=base)
    if m.get("apply_url") and not app.get("apply_url"):
        with _lock:
            st = _state(base)
            a = _find(st["apps"], app["id"])
            if a:
                a["apply_url"] = str(m["apply_url"])[:400]
                _write("applications.json", st, base)
                app = a
    if app["status"] != status and status in STATUSES:
        app = set_status(app["id"], status, by="you", base=base)
    return app


MAX_BULK = 200
BULK_OPS = {"matches": ("save", "applied", "hide", "kit"), "apps": ("status", "delete", "kit")}


def bulk(target: str, ids: List[str], op: str, status: str = "", base: str = None) -> Dict[str, Any]:
    """One action on many matches or applications. A kit for a match tracks it as saved first."""
    if op not in BULK_OPS.get(target, ()):
        raise JobError("Unknown bulk action.")
    ids = [str(i) for i in (ids or []) if isinstance(i, str) and i][:MAX_BULK]
    if not ids:
        raise JobError("Select something first.")
    if op == "status" and status not in STATUSES:
        raise JobError(f"Status must be one of: {', '.join(STATUSES)}.")
    done, errors, kit_for = 0, [], []
    for i in ids:
        try:
            if target == "matches":
                if op == "hide":
                    hide_match(i, base)
                else:
                    app = track_match(i, "applied" if op == "applied" else "saved", base)
                    if op == "kit":
                        kit_for.append(app["id"])
            elif op == "delete":
                if not delete_app(i, base):
                    raise JobError("not found")
            elif op == "status":
                set_status(i, status, by="you", base=base)
            else:
                kit_for.append(i)
            done += 1
        except JobError as e:
            errors.append(f"{i}: {e}")
    queued = 0
    if kit_for:
        from modules import job_kits
        try:
            queued = job_kits.enqueue(kit_for, base)
        except job_kits.KitError as e:
            errors.append(str(e))
    return {"done": done, "kits_queued": queued, "errors": errors[:20]}


def overview(base: str = None) -> Dict[str, Any]:
    apps = list_apps(base)
    matches = _read("matches.json", {}, base)
    tracked = {a.get("job_id") for a in apps}
    items = []
    for m in matches.get("matches", []):
        m = {k: v for k, v in m.items() if k != "text"}
        m["tracked"] = m["id"] in tracked
        m["has_text"] = bool(m.get("via") != "alert")
        items.append(m)
    return {"profile": get_profile(base), "resume": _read("resume.json", {}, base), "apps": apps,
            "stats": stats(apps), "matches": items, "search_errors": matches.get("errors", {}),
            "alerts": alert_counts(base), "alerts_checked_at": _read("alerts.json", {}, base).get("checked_at"),
            "kits": _read("kits.json", {}, base),
            "searched_at": matches.get("at"), "scanned": matches.get("scanned", 0),
            "mail_checked_at": _state(base).get("mail_checked_at"), "statuses": list(STATUSES), "labels": LABELS,
            "adzuna": bool(os.environ.get("ADZUNA_APP_ID") and os.environ.get("ADZUNA_APP_KEY")),
            "artifact": _read("artifact.json", {}, base)}


# ── the Claude artifact dashboard (a private claude.ai page Claude Code publishes) ──

_IN_GEORGIA = re.compile(r"\b(GA|Georgia|Atlanta|Alpharetta|Marietta|Kennesaw|Duluth|Norcross|Sandy Springs|"
                         r"Stone Mountain|Decatur|Savannah|Augusta|Athens|Columbus|Macon)\b", re.I)
ARTIFACT_HOST = "https://claude.ai/"


def artifact_rows(base: str = None) -> Dict[str, List[dict]]:
    """The rows the dashboard shows: matches and tracked applications, without your contact details."""
    o = overview(base)
    labels = o["labels"]
    matches = [{"title": m["title"], "company": m["company"], "location": m.get("location") or "",
                "score": m["score"], "in_georgia": "yes" if _IN_GEORGIA.search(m.get("location") or "") else "no",
                "remote": "yes" if m.get("remote") else "no", "source": m["source"],
                "url": m.get("apply_url") or m["url"]} for m in o["matches"]]
    matches.sort(key=lambda r: -r["score"])
    apps = [{"id": a["id"], "company": a["company"], "title": a["title"],
             "status": labels.get(a["status"], a["status"]),
             "saved_on": time.strftime("%Y-%m-%d", time.gmtime(a["created"])) if a.get("created") else None,
             "url": a.get("url") or ""} for a in o["apps"]]
    return {"matches": matches, "applications": apps}


def export_artifact(out_dir: str, base: str = None) -> Dict[str, Any]:
    """Write matches.json and applications.json for the dashboard into out_dir."""
    os.makedirs(out_dir, exist_ok=True)
    rows = artifact_rows(base)
    paths = {}
    for name, data in rows.items():
        paths[name] = os.path.join(out_dir, f"{name}.json")
        with open(paths[name], "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    return {"paths": paths, "counts": {k: len(v) for k, v in rows.items()},
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def set_artifact(url: str, base: str = None) -> Dict[str, Any]:
    """Remember the dashboard's link so the Jobs page can show it. Only claude.ai links."""
    url = (url or "").strip()
    if not url.startswith(ARTIFACT_HOST):
        raise JobError("The dashboard link must be a claude.ai link.")
    rec = {"url": url[:300], "published_at": time.time()}
    _write("artifact.json", rec, base)
    return rec


if __name__ == "__main__":                              # used by Claude Code to refresh the dashboard
    import sys
    if len(sys.argv) >= 3 and sys.argv[1] == "export-artifact":
        print(json.dumps(export_artifact(sys.argv[2])))
    elif len(sys.argv) >= 3 and sys.argv[1] == "set-artifact":
        print(json.dumps(set_artifact(sys.argv[2])))
    else:
        print("usage: python -m modules.job_tracker export-artifact <dir> | set-artifact <claude.ai url>")


# ── notifications (Island popup + activity feed) ─────────────────────────

def add_listener(fn: Callable[[dict], None]) -> None:
    _listeners.append(fn)


def _feed(title: str, body: str, kind: str, nid: str) -> None:
    try:
        from modules import activity_feed
        activity_feed.notify(title, body, kind, nid)
    except Exception:
        pass


def _announce(app: dict, status: str, note: str = "", new: bool = False) -> None:
    label = "Now tracking" if new else LABELS.get(status, status)
    kind = {"accepted": "done", "rejected": "error", "interviewing": "info", "ghosted": "info"}.get(status, "info")
    title = f"{app['company']}: {label}"
    body = app.get("title") or note
    _feed(title, body, kind, f"job-{app['id']}")
    event = {"type": "job_update", "id": app["id"], "company": app["company"], "title": app.get("title", ""),
             "status": status, "label": label, "new": new}
    for fn in list(_listeners):
        try:
            fn(event)
        except Exception:
            pass


# ── the background watcher ───────────────────────────────────────────────

def check_now(hub=None, base: str = None) -> Dict[str, Any]:
    """One pass: mail (if a mailbox is connected) for replies and job alerts, then the ghosting timer."""
    changes: List[dict] = []
    alerts: List[dict] = []
    mail_error = ""
    if hub is not None:
        try:
            res = hub.get_mail("all", True, 100)
            msgs = res.get("messages") or []
            changes = check_mail(msgs, base)
            alerts = import_alerts(msgs, lambda m: _alert_body(hub, m), base)
            if alerts:
                _store_matches(None, base)
            with _lock:
                st = _state(base)
                st["mail_checked_at"] = time.time()
                _write("applications.json", st, base)
        except Exception as e:
            mail_error = f"{type(e).__name__}: {str(e)[:160]}"
    else:
        mail_error = "No mailbox connected (Integrations -> Gmail or KSU)."
    ghosts = ghost_check(base)
    return {"changes": len(changes), "ghosted": len(ghosts), "alert_jobs": len(alerts), "mail_error": mail_error}


class Watcher(threading.Thread):
    def __init__(self, hub_getter: Callable[[], Any]):
        super().__init__(daemon=True, name="job-tracker")
        self._hub = hub_getter
        self._stop = threading.Event()
        self._last_search = 0.0

    def run(self) -> None:
        self._stop.wait(90)                          # let Lumi finish booting
        while not self._stop.is_set():
            try:
                hub = self._hub()
                if hub is not None or list_apps():
                    check_now(hub)
                p = get_profile()
                if p.get("auto_search") and (p["skills"] or p["titles"]) \
                        and time.time() - self._last_search > SEARCH_EVERY_S:
                    self._last_search = time.time()
                    run_search()
            except Exception as e:
                print(f"[jobs] watcher pass failed ({type(e).__name__}: {e})")
            self._stop.wait(CHECK_EVERY_S)

    def stop(self) -> None:
        self._stop.set()


_watcher: Optional[Watcher] = None


def install(signals=None) -> None:
    """Boot: start the watcher and send status changes to the Island."""
    global _watcher
    from modules import hitl_server
    add_listener(hitl_server.broadcast_threadsafe)
    try:
        from modules import job_kits
        job_kits.recover()
    except Exception as e:
        print(f"[jobs] kit recovery skipped ({type(e).__name__})")
    if _watcher is None:
        _watcher = Watcher(lambda: getattr(signals, "workspace_hub", None))
        _watcher.start()


# ── Lumi's tools (the everyday-tool interface, see modules/everyday_common.py) ──

AGENT = "operate"
CONFIRM_TOOLS = frozenset({"fill_job_application"})       # puts your details into a website: you approve each
TASKS = {"find_jobs": "Finding jobs that match your resume", "job_applications": "Checking your applications",
         "track_job_application": "Tracking an application", "update_job_application": "Updating an application",
         "make_application_kit": "Having Claude tailor a resume and cover letter",
         "fill_job_application": "Filling in an application form (you submit it)"}
TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "find_jobs",
        "description": "Search job boards for openings that match the user's resume and list the best ones with a match score.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {
        "name": "job_applications",
        "description": "List the user's tracked job applications and their status (applied, interviewing, rejected, ghosted, accepted).",
        "parameters": {"type": "object", "properties": {
            "status": {"type": "string", "enum": list(STATUSES), "description": "Only this status. Optional."}},
            "required": []}}},
    {"type": "function", "function": {
        "name": "track_job_application",
        "description": "Start tracking a job application the user made (or wants to save) so Lumi follows its status.",
        "parameters": {"type": "object", "properties": {
            "company": {"type": "string"}, "title": {"type": "string", "description": "The job title. Optional."},
            "url": {"type": "string", "description": "The posting link. Optional."},
            "status": {"type": "string", "enum": ["saved", "applied"], "description": "Default applied."}},
            "required": ["company"]}}},
    {"type": "function", "function": {
        "name": "update_job_application",
        "description": "Change a tracked application's status, found by its id or company name.",
        "parameters": {"type": "object", "properties": {
            "application": {"type": "string", "description": "The id or the company name."},
            "status": {"type": "string", "enum": list(STATUSES)},
            "note": {"type": "string", "description": "Why, in a few words. Optional."}},
            "required": ["application", "status"]}}},
    {"type": "function", "function": {
        "name": "make_application_kit",
        "description": "Have Claude write a tailored resume and cover letter for a tracked application, from the user's real resume, for them to review.",
        "parameters": {"type": "object", "properties": {
            "application": {"type": "string", "description": "The id or the company name."}},
            "required": ["application"]}}},
    {"type": "function", "function": {
        "name": "fill_job_application",
        "description": "Open a tracked application's form in a browser and fill in the user's details, stopping before Submit so they review and submit it themselves.",
        "parameters": {"type": "object", "properties": {
            "application": {"type": "string", "description": "The id or the company name."}},
            "required": ["application"]}}},
]


def available(ctx=None) -> bool:
    return True


def _days(ts: float) -> str:
    d = int((time.time() - ts) // 86400)
    return "today" if d <= 0 else f"{d}d ago"


async def run_tool(name: str, args: Dict[str, Any], ctx=None) -> str:
    import asyncio
    args = args if isinstance(args, dict) else {}
    try:
        if name == "find_jobs":
            res = await asyncio.to_thread(run_search)
            top = res["matches"][:8]
            if not top:
                return "No good matches right now. " + ("Some sources failed: " + "; ".join(res["errors"]) if res["errors"] else "")
            lines = [f"{len(res['matches'])} match(es) from {res['scanned']} openings. Best:"]
            lines += [f"- {m['score']}% {m['title']} at {m['company']} ({m['location'] or 'n/a'}) {m['url']}" for m in top]
            return "\n".join(lines + ["The full list and Track buttons are on the web Jobs page."])
        if name == "job_applications":
            apps = list_apps()
            if args.get("status") in STATUSES:
                apps = [a for a in apps if a["status"] == args["status"]]
            if not apps:
                return "No tracked applications" + (f" with status {args['status']}." if args.get("status") else " yet.")
            s = stats(list_apps())
            head = ", ".join(f"{s[k]} {LABELS[k].lower()}" for k in STATUSES if s[k])
            return "\n".join([f"{s['total']} application(s): {head}."] +
                             [f"- [{a['id']}] {a['company']} {('- ' + a['title']) if a['title'] else ''}: "
                              f"{LABELS[a['status']]} (last activity {_days(a['last_activity'])})" for a in apps[:25]])
        if name == "track_job_application":
            st = args.get("status") if args.get("status") in ("saved", "applied") else "applied"
            a = add_app(args.get("company", ""), args.get("title", ""), args.get("url", ""), st, source="lumi")
            return f"Tracking {a['company']} ({LABELS[a['status']]}). I'll watch your mail for replies. Id: {a['id']}."
        if name == "update_job_application":
            a = set_status(args.get("application", ""), args.get("status", ""), args.get("note", ""), by="you")
            return f"{a['company']} is now {LABELS[a['status']]}."
        if name == "fill_job_application":
            from modules import job_apply
            a = _find(list_apps(), str(args.get("application", "")))
            if not a:
                return "I couldn't find that application (use its id or a unique company name)."
            try:
                res = await asyncio.to_thread(job_apply.fill_application, a["id"])
            except job_apply.FillError as e:
                return str(e)
            return job_apply.summary(res)
        if name == "make_application_kit":
            from modules import job_kits
            a = _find(list_apps(), str(args.get("application", "")))
            if not a:
                return "I couldn't find that application (use its id or a unique company name)."
            try:
                n = job_kits.enqueue([a["id"]])
            except job_kits.KitError as e:
                return str(e)
            return (f"Claude is writing a resume and cover letter for {a['company']}. I'll tell you when it's ready; "
                    "it'll be on the Jobs page to review." if n else f"A kit for {a['company']} is already being made.")
    except JobError as e:
        return str(e)
    return f"Unknown tool {name}."


# ── web routes (host only) ───────────────────────────────────────────────

def register(router, server) -> None:
    """/api/jobs*: the web Jobs page. Host only, logged in, CSRF on every change."""
    import asyncio
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        if not server._is_local(request):
            return _json_error(403, "The job tracker is only available on this PC.")
        return None

    async def body_of(request):
        err = gate(request)
        if err:
            return None, err
        if not server._origin_ok(request):
            return None, _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return None, _json_error(403, why)
        return body, None

    async def run(fn, *a):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *a)

    async def get_all(request):
        err = gate(request)
        return err or web.json_response(await run(overview))

    async def post_resume(request):
        err = gate(request)
        if err:
            return err
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        ok, why = server._require_csrf_header(request)
        if not ok:
            return _json_error(403, why)
        try:
            reader = await request.multipart()
            part = await reader.next()
            if part is None or part.name != "file":
                return _json_error(400, "Expected a file.")
            name = part.filename or "resume"
            buf = bytearray()
            while True:
                chunk = await part.read_chunk(65536)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > MAX_RESUME_BYTES:
                    return _json_error(413, "The resume must be under 5 MB.")
            out = await run(set_resume, name, bytes(buf))
        except JobError as e:
            return _json_error(400, str(e))
        return web.json_response({"ok": True, **out})

    async def post_profile(request):
        body, err = await body_of(request)
        if err:
            return err
        p = await run(set_profile, body.get("profile") if isinstance(body.get("profile"), dict) else {})
        return web.json_response({"ok": True, "profile": p})

    async def post_search(request):
        body, err = await body_of(request)
        if err:
            return err
        try:
            res = await run(run_search)
        except JobError as e:
            return _json_error(400, str(e))
        return web.json_response({"ok": True, "found": len(res["matches"]), **await run(overview)})

    async def post_check(request):
        body, err = await body_of(request)
        if err:
            return err
        res = await run(check_now, getattr(server.signals, "workspace_hub", None))
        return web.json_response({"ok": True, **res, **await run(overview)})

    async def post_app(request):
        body, err = await body_of(request)
        if err:
            return err
        action = body.get("action")
        try:
            if action == "add":
                await run(lambda: add_app(body.get("company", ""), body.get("title", ""), body.get("url", ""),
                                          body.get("status", "applied")))
            elif action == "status":
                await run(lambda: set_status(str(body.get("id", "")), str(body.get("status", "")),
                                             str(body.get("note", ""))[:200], by="you"))
            elif action == "delete":
                await run(delete_app, str(body.get("id", "")))
            elif action == "track":
                await run(lambda: track_match(str(body.get("job_id", "")), str(body.get("status", "saved"))))
            elif action == "hide":
                await run(hide_match, str(body.get("job_id", "")))
            elif action == "handshake":
                await run(lambda: add_handshake_job(*(str(body.get(k) or "") for k in
                                                      ("url", "title", "company", "location", "text", "apply_url"))))
            elif action == "bulk":
                ids = body.get("ids") if isinstance(body.get("ids"), list) else []
                res = await run(lambda: bulk(str(body.get("target", "")), ids, str(body.get("op", "")),
                                             str(body.get("status", ""))))
                return web.json_response({"ok": True, "bulk": res, **await run(overview)})
            else:
                return _json_error(400, "Unknown action.")
        except JobError as e:
            return _json_error(400, str(e))
        return web.json_response({"ok": True, **await run(overview)})

    async def post_fill(request):
        body, err = await body_of(request)
        if err:
            return err
        from modules import job_apply
        try:
            res = await run(job_apply.fill_application, str(body.get("id", "")))
        except job_apply.FillError as e:
            return _json_error(400, str(e))
        return web.json_response({"ok": True, "fill": {k: res.get(k) for k in
                                                       ("filled", "todo", "fields", "blocked", "submit_buttons")},
                                  "message": job_apply.summary(res)})

    async def get_kit(request):
        err = gate(request)
        if err:
            return err
        from modules import job_kits
        try:
            path = job_kits.read_file(request.match_info["app"], request.match_info["name"])
        except job_kits.KitError as e:
            return _json_error(404, str(e))
        name = request.match_info["name"]
        app = next((a for a in list_apps() if a["id"] == request.match_info["app"]), {})
        nice = re.sub(r"[^A-Za-z0-9]+", "_", f"{app.get('company', 'job')}_{name}").strip("_")
        if name.endswith(".md") and request.query.get("view") == "1":
            with open(path, "r", encoding="utf-8") as f:
                return web.json_response({"text": f.read()})
        return web.FileResponse(path, headers={"Content-Disposition": f'attachment; filename="{nice}"',
                                               "Cache-Control": "no-store"})

    router.add_get("/api/jobs", get_all)
    router.add_post("/api/jobs/resume", post_resume)
    router.add_post("/api/jobs/profile", post_profile)
    router.add_post("/api/jobs/search", post_search)
    router.add_post("/api/jobs/check", post_check)
    router.add_post("/api/jobs/app", post_app)
    router.add_get("/api/jobs/kit/{app}/{name}", get_kit)
    router.add_post("/api/jobs/fill", post_fill)
