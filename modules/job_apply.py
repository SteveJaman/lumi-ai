"""
The application form filler: Lumi opens a job's application page in a browser window you can see,
fills in what it knows (your contact details, links, education, resume and cover letter files from
the application's kit), highlights what's left, and STOPS. You read everything, answer the rest and
press Submit yourself.

    Never submits     it never clicks, never presses Enter and never submits a form; the page's
                      Submit button is outlined for you instead.
    Never guesses     only fields whose label it recognizes get a value, and only from your
                      "Applicant info" on the Jobs page. A field that already has text is left alone.
    Leaves to you     passwords and sign-ins, CAPTCHAs, consent checkboxes, and sensitive questions
                      (EEO / demographics, disability, veteran status, date of birth, SSN, salary,
                      criminal history, citizenship, signatures).
    Job sites         LinkedIn, Handshake, Indeed, Glassdoor and ZipRecruiter pages are opened but not
                      filled (their rules forbid automation). Click through to the company's own
                      application page there, then press Fill again: Lumi fills the page the tab is on.

The browser is Chromium with its own profile in data/tasks/jobs/browser/ (gitignored), so sign-ins to
company career sites (Workday, iCIMS...) stay. One tab per application; Fill again on an open tab fills
the page it's on now, so multi-page forms work a page at a time.
"""

from __future__ import annotations

import os
import queue
import re
import threading
from concurrent.futures import Future
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from modules import job_tracker

FILL_TIMEOUT_S = 120
NO_AUTOMATION = ("linkedin.com", "joinhandshake.com", "indeed.com", "glassdoor.com", "ziprecruiter.com")

APPLICANT_FIELDS = ("first_name", "last_name", "email", "phone", "location", "linkedin", "github", "handshake", "website",
                    "school", "degree", "major", "grad_date", "work_authorized", "needs_sponsorship")


class FillError(RuntimeError):
    pass


# ── which field is which ─────────────────────────────────────────────────

SENSITIVE = re.compile(
    r"password|passcode|captcha|recaptcha|social security|\bssn\b|date of birth|birth ?date|\bdob\b|\bgender\b|"
    r"\bsex\b|\brace\b|ethnic|hispanic|latin[oax]|veteran|disabilit|sexual orientation|transgender|\bpronouns?\b|"
    r"salary|compensation|pay expectation|desired pay|signature|criminal|convicted|felony|background check|"
    r"driver'?s licen|citizen|religio|\bage\b|marital|eeo|equal (employment )?opportunity|voluntary self", re.I)

# (key, pattern) in order; the first hit wins
RULES: List[Tuple[str, re.Pattern]] = [
    ("work_authorized", re.compile(r"authori[sz]ed to work|(legally|lawfully) (authorized|eligible|able|permitted) to work|"
                                   r"eligib\w* to work|right to work|work authori[sz]ation", re.I)),
    ("needs_sponsorship", re.compile(r"sponsor", re.I)),
    ("first_name", re.compile(r"first[ _-]?name|given[ _-]?name|legal first|\bfname\b", re.I)),
    ("last_name", re.compile(r"last[ _-]?name|family[ _-]?name|surname|legal last|\blname\b", re.I)),
    ("email", re.compile(r"e-?mail", re.I)),
    ("phone", re.compile(r"phone|mobile|\bcell\b|telephone", re.I)),
    ("linkedin", re.compile(r"linked-?in", re.I)),
    ("github", re.compile(r"github", re.I)),
    ("handshake", re.compile(r"handshake", re.I)),
    ("website", re.compile(r"website|portfolio|personal (site|url|page)|other (website|url|link)", re.I)),
    ("location", re.compile(r"\blocation\b|current city|^city\b|\bcity\b.*\bstate\b|where are you (located|based)", re.I)),
    ("school", re.compile(r"\bschool\b|university|college|institution", re.I)),
    ("degree", re.compile(r"\bdegree\b", re.I)),
    ("major", re.compile(r"\bmajor\b|discipline|field of study|area of study|concentration", re.I)),
    ("grad_date", re.compile(r"graduation (date|year)|graduat\w* (date|year|term)|expected graduation|"
                             r"when (did|do|will) you graduate|^grad(uation)?\b", re.I)),
]
_FULL_NAME = re.compile(r"^\s*(full |your |legal )?name\s*[*✱]?\s*(\(.*\))?\s*$", re.I)
_SKIP = re.compile(r"company name|employer|referr|hear about|how did you|middle name|preferred name|nickname|"
                   r"emergency|reference|manager", re.I)


def classify(field: Dict[str, Any]) -> Optional[str]:
    """A collected form field -> what to put in it: an applicant key, "resume_file", "cover_file",
    "cover_text", "sensitive" (leave to the user) or None (don't know)."""
    label = field.get("label") or ""
    hay = " ".join(str(field.get(k) or "") for k in ("label", "name", "id", "placeholder"))
    kind = field.get("kind")
    if SENSITIVE.search(hay):
        return "sensitive"
    if kind == "file":
        if re.search(r"cover", hay, re.I):
            return "cover_file"
        if re.search(r"resume|résumé|\bcv\b|curriculum", hay, re.I) or not hay.strip():
            return "resume_file"
        return None
    if kind == "textarea":
        return "cover_text" if re.search(r"cover letter", hay, re.I) else None
    if _SKIP.search(label or hay):
        return None
    for key, rx in RULES:
        if rx.search(label) or (not label.strip() and rx.search(hay)):
            if key in ("work_authorized", "needs_sponsorship") and kind not in ("select", "radio"):
                return None                                 # yes/no questions only as a choice
            return key
    if _FULL_NAME.match(label) or (not label.strip() and str(field.get("name", "")).lower() in ("name", "full_name", "fullname")):
        return "full_name"
    return None


_IDENTITY = {"first_name", "last_name", "full_name", "email", "phone"}


def is_application(keys: set) -> bool:
    """A form is an application if it takes a resume, or asks at least two of name / email / phone."""
    return "resume_file" in keys or len(keys & _IDENTITY) >= 2 and bool(keys & {"first_name", "full_name", "last_name"})


def pick_option(options: List[Dict[str, Any]], want: str) -> Optional[Dict[str, Any]]:
    """The option that says `want` ("yes"/"no" or a word like a degree), else None."""
    want = (want or "").strip().lower()
    if not want:
        return None
    if want in ("yes", "no"):
        for o in options:
            if re.match(rf"^\s*{want}\b", str(o.get("text", "")), re.I):
                return o
        return None
    for o in options:
        if want in str(o.get("text", "")).lower():
            return o
    return None


def values_for(app: dict, base: str = None) -> Tuple[Dict[str, str], Dict[str, str]]:
    """(text values, file paths) for one application, from Applicant info, the resume and its kit."""
    a = job_tracker.get_profile(base).get("applicant") or {}
    vals = {k: str(a.get(k) or "").strip() for k in APPLICANT_FIELDS}
    vals["full_name"] = " ".join(x for x in (vals["first_name"], vals["last_name"]) if x)
    files: Dict[str, str] = {}
    from modules import job_kits
    kit = job_kits.states(base).get(app["id"], {})
    if kit.get("state") == "done":
        try:
            files["resume_file"] = job_kits.read_file(app["id"], "resume.docx", base)
            files["cover_file"] = job_kits.read_file(app["id"], "cover_letter.docx", base)
            with open(job_kits.read_file(app["id"], "cover_letter.md", base), "r", encoding="utf-8") as f:
                vals["cover_text"] = re.sub(r"\*\*|^#+\s*", "", f.read(), flags=re.M).strip()
        except (job_kits.KitError, OSError):
            pass
    if "resume_file" not in files:
        orig = job_tracker.resume_file(base)
        if orig:
            files["resume_file"] = orig
    return vals, files


# ── the page side (runs in the browser) ──────────────────────────────────

COLLECT_JS = r"""
() => {
  const txt = (n) => (n ? (n.innerText || n.textContent || '') : '').replace(/\s+/g, ' ').trim();
  const shown = (el) => {
    const s = getComputedStyle(el), r = el.getBoundingClientRect();
    return s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0' && (r.width > 0 || r.height > 0)
      && el.getAttribute('aria-hidden') !== 'true' && !el.closest('[aria-hidden="true"]');
  };
  const labelOf = (el) => {
    const parts = [];
    if (el.labels) for (const l of el.labels) parts.push(txt(l));
    if (el.getAttribute('aria-label')) parts.push(el.getAttribute('aria-label'));
    for (const id of (el.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean)) parts.push(txt(document.getElementById(id)));
    if (!parts.join('').trim()) {
      let c = el.parentElement;
      for (let i = 0; i < 4 && c; i += 1, c = c.parentElement) {
        const l = c.querySelector('label, legend, [class*="label" i], [class*="question" i]');
        if (l && l !== el && txt(l)) { parts.push(txt(l)); break; }
      }
    }
    return parts.join(' | ').slice(0, 300);
  };
  const out = [];
  const groups = {};
  let n = Number(document.documentElement.getAttribute('data-lumi-n') || 0);
  for (const el of document.querySelectorAll('input, textarea, select')) {
    const type = (el.getAttribute('type') || el.tagName).toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset', 'checkbox', 'search'].includes(type) || el.disabled || el.readOnly && type !== 'file') continue;
    if (type !== 'file' && !shown(el)) continue;
    if (!el.hasAttribute('data-lumi-idx')) el.setAttribute('data-lumi-idx', String(n++));
    const idx = el.getAttribute('data-lumi-idx');
    const base = { idx, name: el.name || '', id: el.id || '', placeholder: el.placeholder || '',
                   form: el.form ? [...document.forms].indexOf(el.form) : -1,
                   required: el.required || el.getAttribute('aria-required') === 'true' };
    if (type === 'radio') {
      const key = el.name || idx;
      if (!groups[key]) {
        const fs = el.closest('fieldset');
        let label = fs ? txt(fs.querySelector('legend')) : '';
        if (!label) { let c = el.parentElement; for (let i = 0; i < 5 && c && !label; i += 1, c = c.parentElement) { const l = c.querySelector('legend, [class*="label" i], [class*="question" i]'); if (l && !l.contains(el)) label = txt(l); } }
        groups[key] = { ...base, kind: 'radio', label: label.slice(0, 300), value: '', options: [] };
        out.push(groups[key]);
      }
      groups[key].options.push({ idx, text: el.labels && el.labels[0] ? txt(el.labels[0]) : (el.value || '') });
      if (el.checked) groups[key].value = 'checked';
      if (el.required) groups[key].required = true;
      continue;
    }
    const f = { ...base, kind: type === 'textarea' ? 'textarea' : type === 'select' ? 'select' : type === 'file' ? 'file' : 'text',
                label: labelOf(el), value: type === 'file' ? (el.files && el.files.length ? 'set' : '') : (el.value || '') };
    if (type === 'select') {
      f.options = [...el.options].map((o) => ({ value: o.value, text: txt(o) || o.value }));
      if (el.selectedIndex > 0 || (el.value && f.options[0] && el.value !== f.options[0].value)) f.value = el.value; else f.value = '';
    }
    out.push(f);
  }
  document.documentElement.setAttribute('data-lumi-n', String(n));
  return out;
}
"""

MARK_JS = r"""
([filled, todo, banner]) => {
  const mark = (idx, color) => { const el = document.querySelector(`[data-lumi-idx="${idx}"]`); if (el) { el.style.outline = `2px solid ${color}`; el.style.outlineOffset = '2px'; } };
  filled.forEach((i) => mark(i, '#3ddc84'));
  todo.forEach((i) => mark(i, '#f0a020'));
  const subs = [...document.querySelectorAll('button, input[type=submit]')].filter((b) =>
    (b.type === 'submit' && b.tagName === 'INPUT') || /\b(submit|send application|apply)\b/i.test(b.innerText || b.value || ''));
  subs.forEach((b) => { b.style.outline = '3px dashed #e5534b'; b.style.outlineOffset = '3px'; b.title = 'Lumi never presses this. Check the form, then press it yourself.'; });
  if (banner && !document.getElementById('lumi-fill-banner')) {
    const d = document.createElement('div');
    d.id = 'lumi-fill-banner';
    d.textContent = banner;
    d.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#0d1b2a;color:#fff;font:14px/1.4 system-ui,sans-serif;padding:10px 40px 10px 14px;box-shadow:0 2px 8px #0008';
    const x = document.createElement('button');
    x.textContent = '✕'; x.type = 'button';
    x.style.cssText = 'position:absolute;right:10px;top:6px;background:none;border:0;color:#fff;font-size:16px;cursor:pointer';
    x.onclick = () => d.remove();
    d.appendChild(x);
    document.body.appendChild(d);
  }
  return subs.length;
}
"""


def plan_fill(fields: List[Dict[str, Any]], vals: Dict[str, str], files: Dict[str, str],
              with_files: bool = True) -> Dict[str, Any]:
    """What to put where, from fields COLLECT_JS found: {"actions": [...], "todo": [labels], "todo_idx": [...],
    "fields": n}. An action is {"idx", "kind", "label"} plus "value" (text / file path / option value) or
    "option_idx" (radio). Without with_files, file inputs are left to you (marked orange)."""
    keys = {f["idx"]: classify(f) for f in fields}
    groups: Dict[Any, set] = {}
    for f in fields:
        groups.setdefault(f.get("form", -1), set()).add(keys[f["idx"]])
    # only forms that look like a job application: a newsletter box asking for an email isn't one
    apply_forms = {g for g, ks in groups.items() if is_application(ks)}
    fields = [f for f in fields if f.get("form", -1) in apply_forms]
    actions, todo, todo_idx = [], [], []

    def later(f, label):
        todo.append(label)
        todo_idx.append(f["idx"])

    for f in fields:
        key = keys[f["idx"]]
        label = (f.get("label") or f.get("name") or f.get("placeholder") or "a field")[:80]
        empty = not f.get("value")
        if key in (None, "sensitive"):
            if f.get("required") and empty:
                later(f, label)
            continue
        if not empty:
            continue                                        # never overwrite what's there
        if f["kind"] == "file" and not with_files:
            later(f, f"{label} (attach the file yourself)")
            continue
        want = files.get(key) if f["kind"] == "file" else vals.get(key, "")
        if not want:
            if f.get("required"):
                later(f, label)
            continue
        act = {"idx": f["idx"], "kind": f["kind"], "label": label}
        if f["kind"] in ("select", "radio"):
            o = pick_option(f.get("options") or [], want)
            if not o:
                later(f, label)
                continue
            if f["kind"] == "select":
                act["value"] = o["value"]
            else:
                act["option_idx"] = o["idx"]
        else:
            act["value"] = want
        actions.append(act)
    return {"actions": actions, "todo": todo, "todo_idx": todo_idx, "fields": len(fields)}


def fill_frame(frame, vals: Dict[str, str], files: Dict[str, str]) -> Dict[str, Any]:
    """Fill one frame. Never clicks a button, never presses a key, never submits."""
    plan = plan_fill(frame.evaluate(COLLECT_JS), vals, files)
    filled, done_idx = [], []
    todo, todo_idx = list(plan["todo"]), list(plan["todo_idx"])
    for a in plan["actions"]:
        loc = frame.locator(f'[data-lumi-idx="{a["idx"]}"]')
        try:
            if a["kind"] == "file":
                loc.set_input_files(a["value"], timeout=5000)
            elif a["kind"] == "select":
                loc.select_option(value=a["value"], timeout=5000)
            elif a["kind"] == "radio":
                frame.locator(f'[data-lumi-idx="{a["option_idx"]}"]').check(force=True, timeout=5000)
            else:
                loc.fill(a["value"], timeout=5000)
            filled.append(a["label"])
            done_idx.append(a["idx"])
        except Exception:
            todo.append(a["label"])
            todo_idx.append(a["idx"])
    return {"filled": filled, "todo": todo, "filled_idx": done_idx, "todo_idx": todo_idx, "fields": plan["fields"]}


# ── the Claude desktop browser pane: Claude Code drives it with two page scripts ──
# 1. run pane_collect_script() in the pane -> the fields (JSON)
# 2. run pane_fill_script(fields, app_id) in the pane -> fills, marks the page, returns what it did
# Values are set the way a person's typing would set them (React-friendly events); nothing is clicked,
# no key is pressed, nothing is submitted. File inputs are left for you to attach.

APPLY_JS = r"""
([actions, todoIdx, banner]) => {
  const q = (i) => document.querySelector(`[data-lumi-idx="${i}"]`);
  const setVal = (el, v) => {
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    const d = Object.getOwnPropertyDescriptor(proto, 'value');
    if (d && d.set) d.set.call(el, v); else el.value = v;
  };
  const fire = (el) => { for (const t of ['input', 'change', 'blur']) el.dispatchEvent(new Event(t, { bubbles: true })); };
  const filled = [], failed = [], todo = [...todoIdx];
  for (const a of actions) {
    try {
      if (a.kind === 'radio') {
        const r = q(a.option_idx);
        if (!r) throw new Error('gone');
        const d = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'checked');
        d.set.call(r, true); fire(r);
      } else {
        const el = q(a.idx);
        if (!el || (el.value && a.kind !== 'select')) throw new Error('gone or not empty');
        el.focus && el.focus({ preventScroll: true });
        setVal(el, a.value); fire(el);
        if (a.kind === 'select' && el.value !== a.value) throw new Error('option not taken');
      }
      filled.push(a.idx);
    } catch (e) { failed.push(a.label); todo.push(a.idx); }
  }
  const mark = MARK_FN;
  const submits = mark([filled, todo, banner.replace('{n}', String(filled.length))]);
  return { filled: filled.length, failed, todo: todo.length, submit_buttons: submits };
}
"""


def pane_collect_script() -> str:
    """The expression that returns the page's fields, for the browser pane's javascript tool."""
    return f"JSON.stringify(({COLLECT_JS.strip()})())"


def pane_fill_script(fields: List[Dict[str, Any]], app_id: Optional[str] = None, base: str = None,
                     page_url: str = "") -> Tuple[str, Dict[str, Any]]:
    """(page script, plan) that fills the browser pane's page with Applicant info. Refuses job sites
    whose rules forbid automation."""
    site = blocked_site(page_url)
    if site:
        raise FillError(f"{site} doesn't allow automated filling; open the company's own application page.")
    app = None
    if app_id:
        app = next((a for a in job_tracker.list_apps(base) if a["id"] == app_id), None)
        if not app:
            raise FillError("That application is gone.")
    vals, files = values_for(app or {"id": ""}, base)
    if not (vals["email"] or vals["first_name"]):
        raise FillError("Fill in Applicant info on the Jobs page first (at least your name and email).")
    plan = plan_fill(fields, vals, files, with_files=False)
    banner = ("Lumi (through Claude) filled {n} field(s) (green). Check every answer, fill the orange ones and "
              "attach your files, then press Submit yourself. Lumi never submits.")
    import json as _json
    js = APPLY_JS.strip().replace("MARK_FN", MARK_JS.strip())
    script = f"({js})({_json.dumps([plan['actions'], plan['todo_idx'], banner], ensure_ascii=False)})"
    return script, plan


def fill_page(page, vals: Dict[str, str], files: Dict[str, str]) -> Dict[str, Any]:
    """Fill every frame of the page (company sites often embed the form in an iframe) and mark it up."""
    total = {"filled": [], "todo": [], "fields": 0, "submit_buttons": 0}
    per_frame = []
    for fr in page.frames:
        try:
            r = fill_frame(fr, vals, files)
        except Exception:
            continue                                        # a frame that went away or refuses scripts
        per_frame.append((fr, r))
        total["filled"] += r["filled"]
        total["todo"] += r["todo"]
        total["fields"] += r["fields"]
    banner = (f"Lumi filled {len(total['filled'])} field(s) (green). Check every answer, fill the orange ones, "
              "then press Submit yourself. Lumi never submits.")
    for fr, r in per_frame:
        try:
            total["submit_buttons"] += fr.evaluate(MARK_JS, [r["filled_idx"], r["todo_idx"],
                                                             banner if fr == page.main_frame else ""])
        except Exception:
            pass
    total["url"] = page.url
    return total


def blocked_site(url: str) -> Optional[str]:
    host = (urlparse(url or "").hostname or "").lower()
    return next((d for d in NO_AUTOMATION if host == d or host.endswith("." + d)), None)


def application_url(url: str) -> str:
    """The page with the form: Lever and Ashby postings keep it one step further."""
    u = urlparse(url or "")
    host = (u.hostname or "").lower()
    path = u.path.rstrip("/")
    if host == "jobs.lever.co" and path.count("/") == 2:
        return f"{u.scheme}://{u.netloc}{path}/apply"
    if host == "jobs.ashbyhq.com" and path.count("/") == 2:
        return f"{u.scheme}://{u.netloc}{path}/application"
    return url


# ── the browser (one thread owns Playwright; the window stays open for you) ──

class _Browser(threading.Thread):
    def __init__(self, profile_dir: str, headless: bool = False):
        super().__init__(daemon=True, name="job-apply-browser")
        self.profile_dir = profile_dir
        self.headless = headless
        self.jobs: "queue.Queue[Tuple[Callable, Future]]" = queue.Queue()
        self.ctx = None
        self.tabs: Dict[str, Any] = {}

    def submit(self, fn: Callable) -> Future:
        fut: Future = Future()
        self.jobs.put((fn, fut))
        return fut

    def _launch(self, pw):
        os.makedirs(self.profile_dir, exist_ok=True)
        self.tabs = {}
        self.ctx = pw.chromium.launch_persistent_context(self.profile_dir, headless=self.headless, no_viewport=True,
                                                         args=["--start-maximized"])

    def run(self) -> None:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            while True:
                fn, fut = self.jobs.get()
                if fn is None:
                    break
                try:
                    try:
                        if self.ctx is None:
                            self._launch(pw)
                        res = fn(self)
                    except Exception as e:
                        if "closed" not in str(e).lower():
                            raise
                        self.ctx = None                     # you closed the window: open a new one
                        self._launch(pw)
                        res = fn(self)
                    fut.set_result(res)
                except Exception as e:
                    fut.set_exception(e)
            if self.ctx is not None:
                try:
                    self.ctx.close()
                except Exception:
                    pass

    def tab(self, key: str, url: str):
        page = self.tabs.get(key)
        if page is not None and not page.is_closed():
            page.bring_to_front()
            return page, False
        page = self.ctx.new_page()
        self.tabs[key] = page
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        try:
            page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        return page, True


_browser: Optional[_Browser] = None
_lock = threading.Lock()


def _get_browser(base: str = None, headless: bool = False) -> _Browser:
    global _browser
    with _lock:
        if _browser is None or not _browser.is_alive():
            _browser = _Browser(os.path.join(base or job_tracker.BASE, "browser"), headless)
            _browser.start()
        return _browser


def fill_application(app_id: str, base: str = None, headless: bool = False) -> Dict[str, Any]:
    """Open (or reuse) the application's tab, fill what Lumi knows, and stop before Submit."""
    app = next((a for a in job_tracker.list_apps(base) if a["id"] == app_id), None)
    if not app:
        raise FillError("That application is gone.")
    if not app.get("url"):
        raise FillError("This application has no link. Add the posting's link first (track it again with the link).")
    vals, files = values_for(app, base)
    if not (vals["email"] or vals["first_name"]):
        raise FillError("Fill in Applicant info on the Jobs page first (at least your name and email).")

    def work(b: _Browser) -> Dict[str, Any]:
        page, opened = b.tab(app_id, application_url(app.get("apply_url") or app["url"]))
        site = blocked_site(page.url)
        if site:
            return {"filled": [], "todo": [], "fields": 0, "submit_buttons": 0, "url": page.url, "blocked": site}
        return fill_page(page, vals, files)

    fut = _get_browser(base, headless).submit(work)
    try:
        res = fut.result(timeout=FILL_TIMEOUT_S)
    except TimeoutError:
        raise FillError("The page took too long to load.")
    except FillError:
        raise
    except Exception as e:
        raise FillError(f"The browser couldn't fill that page ({type(e).__name__}: {str(e)[:160]}).")
    res["company"] = app["company"]
    res["files"] = sorted(files)
    return res


def summary(res: Dict[str, Any]) -> str:
    if res.get("blocked"):
        return (f"I opened it, but {res['blocked']} doesn't allow automated filling. In that window, click through "
                "to the company's own application page, then press Fill again and I'll fill that page.")
    if not res.get("fields"):
        return ("I opened the page but found no form on it. If there's an Apply button, press it (or sign in), "
                "then press Fill again.")
    parts = [f"Filled {len(res['filled'])} field(s) for {res.get('company', 'the job')}"]
    if res["todo"]:
        parts.append(f"{len(res['todo'])} need you: " + ", ".join(res["todo"][:8]) + ("…" if len(res["todo"]) > 8 else ""))
    parts.append("Check everything in the browser window and press Submit yourself; I don't submit.")
    return ". ".join(parts)


if __name__ == "__main__":       # Claude Code's side of the browser-pane fill (.claude/skills/fill-job-in-pane)
    import json
    import sys
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "pane-collect":
        print(pane_collect_script())
    elif cmd == "pane-fill" and len(sys.argv) >= 3:
        with open(sys.argv[2], "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        flds = json.loads(raw) if isinstance(raw, str) else raw
        app_arg = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "-" else None
        url_arg = sys.argv[4] if len(sys.argv) > 4 else ""
        try:
            js_text, plan = pane_fill_script(flds, app_arg, page_url=url_arg)
        except FillError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(2)
        out = sys.argv[5] if len(sys.argv) > 5 else ""
        if out:
            with open(out, "w", encoding="utf-8") as fh:
                fh.write(js_text)
        else:
            print(js_text)
        print(json.dumps({"fill": [a["label"] for a in plan["actions"]], "todo": plan["todo"],
                          "fields": plan["fields"]}, ensure_ascii=False), file=sys.stderr)
    elif cmd == "app-url" and len(sys.argv) >= 3:
        a = next((x for x in job_tracker.list_apps() if x["id"] == sys.argv[2]), None)
        print(application_url(a.get("apply_url") or a["url"]) if a else "")
    else:
        print("usage: python -m modules.job_apply pane-collect | pane-fill <fields.json> [app_id|-] [page_url] [out.js]"
              " | app-url <app_id>")
