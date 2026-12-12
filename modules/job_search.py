"""
Job search for the job tracker (modules/job_tracker.py): read a resume, pull openings from public
job boards, and score each one against the resume.

    extract_text(path)            text of a .pdf, .docx or .txt resume
    profile_from_resume(text)     {"skills": [...], "titles": [...]} found in it
    search(profile)               {"matches": [...best first], "errors": {source: why}, "counts": {...}}

Sources (all public, no sign-in, read only; only search words and company names are sent):
    Remotive        remote jobs, searched by your target titles
    Greenhouse      the job boards of companies you list (boards-api.greenhouse.io/v1/boards/<name>)
    Lever           the same for Lever companies   (api.lever.co/v0/postings/<name>)
    Ashby           the same for Ashby companies   (api.ashbyhq.com/posting-api/job-board/<name>)
    Adzuna          any US job, when ADZUNA_APP_ID and ADZUNA_APP_KEY are set (free keys at developer.adzuna.com)
    SimplifyJobs    open new-grad roles from github.com/SimplifyJobs/New-Grad-Positions (entry level only)

Scoring is local and explainable: how close the title is to one of your target titles, how many of
your skills the posting mentions, and whether it fits your location and level.
"""

from __future__ import annotations

import html
import os
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional, Tuple

TIMEOUT_S = 20
UA = {"User-Agent": "Lumi-job-tracker/1.0 (personal job search)"}
MAX_TEXT = 4000
MIN_SCORE = 30
MAX_MATCHES = 60
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,60}$")      # a board name, never a URL or a path

SKILLS = [
    # languages
    "python", "java", "javascript", "typescript", "c", "c++", "c#", "go", "golang", "rust", "kotlin", "swift",
    "ruby", "php", "scala", "r", "matlab", "sql", "bash", "powershell", "html", "css", "dart", "lua", "perl",
    # web and app
    "react", "next.js", "vue", "angular", "svelte", "node.js", "express", "django", "flask", "fastapi",
    "spring", "spring boot", ".net", "asp.net", "rails", "graphql", "rest", "rest api", "tailwind", "redux",
    "android", "ios", "react native", "flutter", "unity", "unreal", "electron", "tauri",
    # data and ml
    "pandas", "numpy", "scikit-learn", "tensorflow", "pytorch", "keras", "machine learning", "deep learning",
    "nlp", "computer vision", "llm", "data analysis", "data science", "statistics", "spark", "hadoop", "airflow",
    "tableau", "power bi", "excel", "etl", "data engineering", "opencv", "langchain",
    # infra
    "aws", "azure", "gcp", "google cloud", "docker", "kubernetes", "terraform", "linux", "git", "github",
    "ci/cd", "jenkins", "github actions", "microservices", "postgresql", "mysql", "mongodb", "redis",
    "sqlite", "firebase", "elasticsearch", "kafka", "rabbitmq", "nginx", "networking", "tcp/ip",
    # security and other
    "cybersecurity", "security", "penetration testing", "siem", "incident response", "cryptography",
    "embedded", "arduino", "raspberry pi", "fpga", "verilog", "robotics", "ros",
    "agile", "scrum", "jira", "testing", "unit testing", "selenium", "pytest", "qa", "debugging",
    "figma", "ui/ux", "product management", "technical writing", "customer service", "project management",
    "communication", "leadership", "teamwork",
]

ROLES = [
    "software engineer", "software developer", "software engineering intern", "software developer intern",
    "full stack developer", "frontend developer", "front end developer", "backend developer", "back end developer",
    "web developer", "mobile developer", "ios developer", "android developer", "game developer",
    "data scientist", "data analyst", "data engineer", "machine learning engineer", "ai engineer",
    "devops engineer", "site reliability engineer", "cloud engineer", "systems engineer", "network engineer",
    "security analyst", "cybersecurity analyst", "security engineer", "it support", "help desk",
    "qa engineer", "test engineer", "embedded engineer", "firmware engineer", "product manager",
    "business analyst", "ui/ux designer", "technical support", "research assistant",
]

_SENIOR_RE = re.compile(r"\b(senior|sr\.?|staff|principal|lead|manager|director|head of|vp|vice president|"
                        r"architect|distinguished|fellow|iii|iv)\b", re.I)
_INTERN_RE = re.compile(r"\b(intern|internship|co-?op|apprentice)\b", re.I)
_ENTRY_RE = re.compile(r"\b(junior|jr\.?|entry|new grad|graduate|associate|early career|university|i)\b", re.I)
_REMOTE_RE = re.compile(r"\b(remote|anywhere|work from home|distributed)\b", re.I)
_STOP = {"and", "or", "the", "a", "an", "of", "for", "to", "in", "with", "&", "-", "/", "i", "ii"}
_US_OK = ("worldwide", "anywhere", "usa", "united states", "us", "u.s.", "americas", "north america", "")


# ── resume ───────────────────────────────────────────────────────────────

def extract_text(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(path).pages[:10])
    if ext == ".docx":
        import docx
        d = docx.Document(path)
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                parts.append(" ".join(c.text for c in row.cells))
        return "\n".join(parts)
    if ext in (".txt", ".md"):
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read(200_000)
    raise ValueError("Use a .pdf, .docx or .txt resume.")


def _has(term: str, low: str) -> bool:
    return re.search(r"(?<![a-z0-9+#.])" + re.escape(term) + r"(?![a-z0-9+#])", low) is not None


def find_skills(text: str) -> List[str]:
    low = " " + (text or "").lower() + " "
    found = [s for s in SKILLS if _has(s, low)]
    if "golang" in found and "go" not in found:
        found.append("go")
    # one-letter languages are too easy to hit by accident ("Grade: C"): keep them only when they
    # appear on a skills or languages line of the resume
    skill_lines = [l for l in low.splitlines() if re.search(r"language|skill|technolog|proficien", l)]
    for short in ("c", "r"):
        if short in found and not any(_has(short, " " + l + " ") for l in skill_lines):
            found.remove(short)
    return found


def profile_from_resume(text: str) -> Dict[str, List[str]]:
    low = (text or "").lower()
    titles = [r for r in ROLES if r in low]
    student = re.search(r"\b(b\.?s\.?|bachelor|student|university|college|expected (graduation|\w+ 20\d\d)|gpa)\b", low)
    if not titles:
        if re.search(r"\b(computer science|software|programming|developer)\b", low):
            titles = ["software engineer", "software developer"]
        elif re.search(r"\b(information technology|cybersecurity|network)\b", low):
            titles = ["it support", "security analyst"]
        elif re.search(r"\b(data|analytics|statistics)\b", low):
            titles = ["data analyst"]
    return {"skills": find_skills(text), "titles": titles[:6], "level": "entry" if student else "any"}


# ── fetching ─────────────────────────────────────────────────────────────

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
_LINK_RE = {"linkedin": re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w%-]+/?", re.I),
            "github": re.compile(r"(?:https?://)?(?:www\.)?github\.com/[\w-]+/?", re.I),
            "handshake": re.compile(r"(?:https?://)?(?:[a-z]+\.)?joinhandshake\.com/(?:profiles|stu/users|users)/[\w-]+/?", re.I)}


def contact_from_resume(text: str) -> Dict[str, str]:
    """Name, email, phone and profile links from the top of a resume (for the application form filler)."""
    out: Dict[str, str] = {}
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    if lines:
        head = re.split(r"\s[-|•·,]\s|\s{2,}|\t", lines[0])[0].strip()
        words = head.split()
        if 2 <= len(words) <= 4 and all(re.match(r"^[A-Z][A-Za-z.'-]*$", w) for w in words):
            out["first_name"], out["last_name"] = words[0], words[-1]
    top = "\n".join(lines[:12])
    m = _EMAIL_RE.search(top)
    if m:
        out["email"] = m.group(0)
    m = _PHONE_RE.search(top)
    if m:
        out["phone"] = m.group(0).strip()
    for key, rx in _LINK_RE.items():
        m = rx.search(text or "")
        if m:
            url = m.group(0)
            out[key] = url if url.lower().startswith("http") else "https://" + url
    return out


def _plain(markup: str) -> str:
    text = html.unescape(markup or "")
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()[:MAX_TEXT]


def _job(source: str, native: Any, title: str, company: str, location: str, url: str,
         text: str, posted: str = "", remote: Optional[bool] = None) -> Dict[str, Any]:
    location = (location or "").strip()
    return {"id": f"{source}:{native}", "source": source, "title": (title or "").strip()[:160],
            "company": (company or "").strip()[:100], "location": location[:120], "url": url or "",
            "posted": str(posted or "")[:25], "text": text or "",
            "remote": bool(remote) if remote is not None else bool(_REMOTE_RE.search(location))}


def _get(http, url: str, params: Optional[dict] = None):
    r = http(url, params=params, headers=UA, timeout=TIMEOUT_S)
    if getattr(r, "status_code", 200) == 404:
        raise LookupError("not found (check the board name)")
    r.raise_for_status()
    return r.json()


def fetch_remotive(http, query: str) -> List[dict]:
    data = _get(http, "https://remotive.com/api/remote-jobs", {"search": query, "limit": 100})
    out = []
    for j in data.get("jobs") or []:
        where = str(j.get("candidate_required_location") or "")
        if not any(w == where.strip().lower() or (w and w in where.lower()) for w in _US_OK):
            continue                                        # remote, but only for other countries
        out.append(_job("remotive", j.get("id"), j.get("title"), j.get("company_name"), where or "Remote",
                        j.get("url"), _plain(j.get("description")), j.get("publication_date"), True))
    return out


def fetch_greenhouse(http, board: str) -> List[dict]:
    data = _get(http, f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", {"content": "true"})
    out = []
    for j in data.get("jobs") or []:
        job = _job("greenhouse", j.get("id"), j.get("title"), j.get("company_name") or board,
                   (j.get("location") or {}).get("name", ""), j.get("absolute_url"),
                   _plain(j.get("content")), j.get("first_published") or j.get("updated_at"))
        # the posting link often goes to the company's careers page; this one is always the form itself
        job["apply_url"] = f"https://job-boards.greenhouse.io/embed/job_app?for={board}&token={j.get('id')}"
        out.append(job)
    return out


def fetch_lever(http, company: str) -> List[dict]:
    data = _get(http, f"https://api.lever.co/v0/postings/{company}", {"mode": "json"})
    out = []
    for j in data if isinstance(data, list) else []:
        cat = j.get("categories") or {}
        out.append(_job("lever", j.get("id"), j.get("text"), company, cat.get("location", ""), j.get("hostedUrl"),
                        (j.get("descriptionPlain") or "")[:MAX_TEXT], j.get("createdAt"),
                        str(j.get("workplaceType") or "").lower() == "remote" or None))
    return out


def fetch_ashby(http, org: str) -> List[dict]:
    data = _get(http, f"https://api.ashbyhq.com/posting-api/job-board/{org}")
    return [_job("ashby", j.get("id"), j.get("title"), org, j.get("location", ""), j.get("jobUrl"),
                 (j.get("descriptionPlain") or "")[:MAX_TEXT], j.get("publishedAt"),
                 # isRemote is also true for hybrid jobs; workplaceType says what it really is
                 (str(j.get("workplaceType") or "").lower() == "remote") if j.get("workplaceType") else None)
            for j in data.get("jobs") or [] if j.get("isListed", True)]


SIMPLIFY_NEW_GRAD = "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json"


def fetch_simplify(http) -> List[dict]:
    """Open new-grad roles from the SimplifyJobs list on GitHub (community-curated, links to company pages)."""
    r = http(SIMPLIFY_NEW_GRAD, headers=UA, timeout=60)        # one ~12 MB file
    r.raise_for_status()
    out = []
    for j in r.json() or []:
        if not (j.get("active") and j.get("is_visible", True)):
            continue
        url = str(j.get("url") or "")
        if not url.startswith("https://"):
            continue
        where = "; ".join(str(x) for x in j.get("locations") or [])
        out.append(_job("simplify", j.get("id"), j.get("title"), j.get("company_name"), where, url, "",
                        j.get("date_posted"), bool(re.search(r"\bremote\b", where, re.I)) or None))
    return out


def fetch_adzuna(http, query: str, where: str, app_id: str, app_key: str) -> List[dict]:
    params = {"app_id": app_id, "app_key": app_key, "what": query, "results_per_page": 50,
              "content-type": "application/json"}
    if where:
        params["where"] = where
    data = _get(http, "https://api.adzuna.com/v1/api/jobs/us/search/1", params)
    return [_job("adzuna", j.get("id"), _plain(j.get("title")), (j.get("company") or {}).get("display_name", ""),
                 (j.get("location") or {}).get("display_name", ""), j.get("redirect_url"),
                 _plain(j.get("description")), j.get("created"))
            for j in data.get("results") or []]


# ── job-alert emails (LinkedIn, Handshake, Indeed, Glassdoor, ZipRecruiter) ──
# These sites have no public search API and forbid logging in with a bot, so their listings come
# from the job alerts you set up there, which arrive in your mailbox.

ALERT_SENDERS = {"linkedin.com": "linkedin", "joinhandshake.com": "handshake", "indeed.com": "indeed",
                 "glassdoor.com": "glassdoor", "ziprecruiter.com": "ziprecruiter"}
_JOB_LINKS = [
    ("linkedin", re.compile(r"https?://(?:[a-z]+\.)?linkedin\.com/(?:comm/)?jobs/view/(\d{6,})", re.I),
     "https://www.linkedin.com/jobs/view/{}/"),
    ("handshake", re.compile(r"https?://(?:[a-z0-9-]+\.)?joinhandshake\.com/(?:stu/|e/\d+/)?(?:jobs|job-search)/(\d{4,})", re.I),
     "https://app.joinhandshake.com/jobs/{}"),
    ("indeed", re.compile(r"https?://(?:[a-z]+\.)?indeed\.com/[^\s\"'<>]*?[?&]jk=([0-9a-f]{8,})", re.I),
     "https://www.indeed.com/viewjob?jk={}"),
    ("glassdoor", re.compile(r"https?://(?:www\.)?glassdoor\.com/[^\s\"'<>]*?jobListingId=(\d{6,})", re.I),
     "https://www.glassdoor.com/job-listing/index.htm?jl={}"),
    ("ziprecruiter", re.compile(r"https?://(?:www\.)?ziprecruiter\.com/(?:c/[^\s\"'<>]*?/)?(?:k|job|jobs)/([A-Za-z0-9_-]{8,})", re.I),
     "https://www.ziprecruiter.com/k/{}"),
]
_CTA = re.compile(r"^(view( job| details)?|apply( now)?|easy apply|see (all|more)( jobs)?|save|learn more|"
                  r"view all jobs|search( for)? jobs|unsubscribe|manage (alerts|settings)|\d+ (applicants|connections?).*|"
                  r"promoted|actively recruiting|be an early applicant|new|.{0,3})$", re.I)
_LOCATION_HINT = re.compile(r"\b((?i:remote|hybrid|on-?site|united states|usa)|[A-Z][a-z]+,\s?[A-Z]{2}\b)")
_HEADER = re.compile(r"\b(job alerts?|new jobs?|match(es)? your|jobs? for you|recommended for you|jobs? you may|"
                     r"based on your|your preferences|top job picks)\b", re.I)


def alert_source(from_addr: str) -> Optional[str]:
    domain = (from_addr or "").lower().rsplit("@", 1)[-1]
    return next((src for d, src in ALERT_SENDERS.items() if domain == d or domain.endswith("." + d)), None)


def _anchors_to_lines(markup: str) -> str:
    """HTML -> text, keeping each link as `anchor text` then the URL on its own line."""
    def link(m):
        inner = re.sub(r"<[^>]+>", " ", m.group(2))
        return f"\n{html.unescape(inner).strip()}\n{html.unescape(m.group(1))}\n"
    markup = re.sub(r"<a\b[^>]*?href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", link, markup or "", flags=re.S | re.I)
    markup = re.sub(r"<(br|/p|/div|/tr|/li|/h\d|/td)\b[^>]*>", "\n", markup, flags=re.I)
    markup = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", markup, flags=re.S | re.I)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def parse_alert(text: str = "", markup: str = "", source_hint: str = "") -> List[dict]:
    """Job listings in a job-alert email: [{"id", "source", "title", "company", "location", "url"}]."""
    body = _anchors_to_lines(markup) if markup else (text or "")
    lines = [" ".join(l.split()) for l in body.splitlines()]
    lines = [l for l in lines if l]
    found: Dict[str, dict] = {}
    for i, line in enumerate(lines):
        for source, rx, canon in _JOB_LINKS:
            m = rx.search(line)
            if not m:
                continue
            jid = f"{source}:{m.group(1)}"
            # words around the link: the anchor text and the lines just before and after it
            near = []
            for j in list(range(i - 1, max(-1, i - 4), -1)):
                l = lines[j]
                if any(r.search(l) for _, r, _ in _JOB_LINKS) or re.match(r"^https?://", l) or set(l) <= set("-_=*· "):
                    break
                near.insert(0, l)
            after = []
            for l in lines[i + 1:i + 4]:
                if any(r.search(l) for _, r, _ in _JOB_LINKS) or re.match(r"^https?://", l) or set(l) <= set("-_=*· "):
                    break
                after.append(l)
            words = [w for w in near + after if not _CTA.match(w) and not _HEADER.search(w) and len(w) <= 140]
            job = found.setdefault(jid, {"id": jid, "source": source, "title": "", "company": "", "location": "",
                                         "url": canon.format(m.group(1))})
            for w in words:
                parts = [p.strip() for p in re.split(r"\s[·•|]\s|\s-\s(?=[A-Z])", w) if p.strip()]
                for p in parts:
                    if not job["title"]:
                        job["title"] = p[:160]
                    elif not job["company"] and p != job["title"] and not _LOCATION_HINT.fullmatch(p):
                        job["company"] = p[:100]
                    elif not job["location"] and p not in (job["title"], job["company"]) and _LOCATION_HINT.search(p):
                        job["location"] = p[:120]
    return [j for j in found.values() if j["title"]]


# ── scoring ──────────────────────────────────────────────────────────────

def _tokens(s: str) -> set:
    return {t for t in re.findall(r"[a-z0-9+#.]+", (s or "").lower()) if t not in _STOP}


def _title_fit(job_title: str, titles: List[str]) -> float:
    jt = _tokens(job_title)
    best = 0.0
    for t in titles:
        want = _tokens(t) - {"intern", "internship"}
        if want:
            best = max(best, len(want & jt) / len(want))
    return best


_ABROAD_RE = re.compile(r"\b(canada|toronto|vancouver|montreal|uk|united kingdom|england|london|ireland|dublin|"
                        r"germany|berlin|munich|france|paris|netherlands|amsterdam|spain|madrid|barcelona|portugal|"
                        r"lisbon|poland|warsaw|italy|sweden|stockholm|switzerland|zurich|europe|emea|apac|india|"
                        r"bangalore|bengaluru|hyderabad|singapore|japan|tokyo|australia|sydney|melbourne|mexico|"
                        r"brazil|sao paulo|argentina|colombia|israel|tel aviv|china|korea|seoul|philippines|"
                        r"latam|south africa|nigeria|kenya|uae|dubai)\b", re.I)
_US_RE = re.compile(r"\b(us|usa|u\.s\.|united states|americas|north america|anywhere|worldwide)\b", re.I)


def _location_ok(job: dict, location: str, remote_ok: bool) -> bool:
    where = job["location"]
    if _ABROAD_RE.search(where) and not _US_RE.search(where):
        return False                                    # another country only (remote or not)
    if job["remote"]:
        return remote_ok
    if not location.strip():
        return True
    where = job["location"].lower()
    if not where:
        return True
    parts = [p.strip().lower() for p in re.split(r"[,/]", location) if p.strip()]
    return any(re.search(r"\b" + re.escape(p) + r"\b", where) for p in parts)


def score(job: dict, profile: dict) -> Tuple[int, List[str]]:
    skills = [s.lower() for s in profile.get("skills") or []]
    titles = [t.lower() for t in profile.get("titles") or []]
    level = (profile.get("level") or "entry").lower()
    title = job["title"]
    if level in ("intern", "entry") and _SENIOR_RE.search(title):
        return 0, []
    hay = " " + (title + " " + job["text"]).lower() + " "
    matched = [s for s in skills if _has(s, hay)]
    cover = min(1.0, len(matched) / max(1, min(len(skills), 10))) if skills else 0.0
    fit = _title_fit(title, titles) if titles else 0.5
    bonus = 0.0
    if level == "intern":
        bonus = 1.0 if _INTERN_RE.search(title) else 0.0
    elif level == "entry":
        bonus = 1.0 if (_ENTRY_RE.search(title) or _INTERN_RE.search(title)) else 0.4
    else:
        bonus = 0.5
    if not job.get("text"):                 # an alert listing: only the title is known, so it carries the score
        return round(80 * fit + 10 * min(1.0, cover * 3) + 10 * bonus), matched[:12]
    return round(45 * fit + 45 * cover + 10 * bonus), matched[:12]


def _clean_names(names) -> List[str]:
    return [n.strip() for n in (names or []) if isinstance(n, str) and _NAME_RE.match(n.strip())][:25]


ALERT_MIN_SCORE = 20                       # you asked the site for these, so the bar is lower


def handshake_job_id(url: str) -> Optional[str]:
    """The job number in a Handshake posting link (app., school subdomains, /stu/jobs/, /job-search/), or None."""
    m = _JOB_LINKS[1][1].search(str(url or "").strip())
    return m.group(1) if m else None


def alert_matches(jobs: List[dict], profile: dict) -> List[dict]:
    """Score listings from job-alert emails like search results (they have a title, no description).
    Jobs you added yourself (via "pasted") are always kept, and their pasted posting text is scored and
    kept for the application kit."""
    remote_ok = profile.get("remote_ok", True) is not False
    location = profile.get("location") or ""
    out = []
    for a in jobs:
        pasted = a.get("via") == "pasted"
        native = str(a.get("id", "")).split(":", 1)[-1]
        j = _job(a.get("source") or "alert", native, a.get("title"), a.get("company"), a.get("location"),
                 a.get("url"), str(a.get("text") or "") if pasted else "", a.get("posted", ""))
        if not j["url"] or (not pasted and not _location_ok(j, location, remote_ok)):
            continue
        s, matched = score(j, profile)
        if pasted or s >= ALERT_MIN_SCORE:
            if not j.get("text"):
                j.pop("text", None)
            j.update(score=s, matched=matched, via="pasted" if pasted else "alert",
                     alert_subject=str(a.get("subject", ""))[:140])
            if a.get("apply_url"):
                j["apply_url"] = str(a["apply_url"])[:400]
            out.append(j)
    return out


def search(profile: dict, http: Optional[Callable] = None, env: Optional[dict] = None,
           keep_text: bool = False) -> Dict[str, Any]:
    """Every source in parallel; a source that fails is reported, never fatal."""
    if http is None:
        import requests
        http = requests.get
    env = os.environ if env is None else env
    titles = [t for t in profile.get("titles") or [] if t][:4] or ["software engineer"]
    watch = profile.get("watchlist") or {}
    jobs_q: List[Tuple[str, Callable[[], List[dict]]]] = []
    for t in titles:
        jobs_q.append((f"remotive:{t}", lambda t=t: fetch_remotive(http, t)))
    if (profile.get("level") or "entry").lower() in ("entry", "intern") and profile.get("simplify", True) is not False:
        jobs_q.append(("simplify:new-grad", lambda: fetch_simplify(http)))
    for b in _clean_names(watch.get("greenhouse")):
        jobs_q.append((f"greenhouse:{b}", lambda b=b: fetch_greenhouse(http, b)))
    for b in _clean_names(watch.get("lever")):
        jobs_q.append((f"lever:{b}", lambda b=b: fetch_lever(http, b)))
    for b in _clean_names(watch.get("ashby")):
        jobs_q.append((f"ashby:{b}", lambda b=b: fetch_ashby(http, b)))
    app_id, app_key = env.get("ADZUNA_APP_ID", ""), env.get("ADZUNA_APP_KEY", "")
    if app_id and app_key:
        where = profile.get("location") or ""
        for t in titles:
            jobs_q.append((f"adzuna:{t}", lambda t=t: fetch_adzuna(http, t, where, app_id, app_key)))

    errors: Dict[str, str] = {}
    counts: Dict[str, int] = {}
    found: Dict[str, dict] = {}

    def run(item):
        name, fn = item
        try:
            return name, fn(), None
        except Exception as e:
            return name, [], f"{type(e).__name__}: {str(e)[:120]}"

    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, jobs, err in pool.map(run, jobs_q):
            if err:
                errors[name] = err
            counts[name] = len(jobs)
            for j in jobs:
                found.setdefault(j["id"], j)

    remote_ok = profile.get("remote_ok", True) is not False
    location = profile.get("location") or ""
    out = []
    for j in found.values():
        if not j["url"] or not _location_ok(j, location, remote_ok):
            continue
        s, matched = score(j, profile)
        if s >= MIN_SCORE:
            item = dict(j) if keep_text else {k: v for k, v in j.items() if k != "text"}
            item.update(score=s, matched=matched)
            out.append(item)
    out.sort(key=lambda m: (-m["score"], m["company"].lower()))
    return {"matches": out[:MAX_MATCHES], "errors": errors, "counts": counts, "scanned": len(found)}
