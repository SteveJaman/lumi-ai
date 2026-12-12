"""Job tracker (modules/job_tracker.py, modules/job_search.py): resume -> matches -> tracked applications
whose status follows the user's mail. No network: the job boards are faked."""
import time

import pytest

from modules import job_search, job_tracker

DAY = 86400
RESUME = """Jane Doe - Computer Science student, Kennesaw State University, expected graduation May 2027, GPA 3.6
Technical Skills: Python, Java, C, SQL, JavaScript, React, Flask, Git, Docker, Linux
Experience: built a REST API in Flask; machine learning project with pandas and scikit-learn.
"""


@pytest.fixture
def base(tmp_path, monkeypatch):
    events = []
    monkeypatch.setattr(job_tracker, "_listeners", [events.append])
    monkeypatch.setattr(job_tracker, "_feed", lambda *a, **k: None)
    d = str(tmp_path / "jobs")
    d_events = events
    return d, d_events


def mail(subject, snippet="", from_name="", from_addr="", mid="1", ts=None):
    return {"id": mid, "provider": "gmail", "subject": subject, "snippet": snippet, "from_name": from_name,
            "from_addr": from_addr, "ts": ts or time.time()}


# ── resume and scoring ──

def test_profile_from_resume_finds_skills_titles_and_level():
    p = job_search.profile_from_resume(RESUME)
    for s in ("python", "java", "sql", "react", "flask", "docker", "pandas", "scikit-learn", "c"):
        assert s in p["skills"], s
    assert "r" not in p["skills"]                               # "R" never appears as a language here
    assert p["titles"] == ["software engineer", "software developer"] and p["level"] == "entry"


def test_one_letter_languages_need_a_skills_line():
    assert "c" not in job_search.find_skills("I got a C in chemistry. I know Python.")


def test_score_prefers_fitting_titles_and_drops_senior_roles():
    prof = {"skills": ["python", "flask", "sql", "react"], "titles": ["software engineer"], "level": "entry"}
    good = job_search._job("x", 1, "Software Engineer I", "Acme", "Atlanta, GA", "https://a", "Python, Flask and SQL.")
    meh = job_search._job("x", 2, "Marketing Coordinator", "Acme", "Atlanta, GA", "https://b", "Excel.")
    senior = job_search._job("x", 3, "Senior Software Engineer", "Acme", "Atlanta, GA", "https://c", "Python Flask SQL React")
    s_good, matched = job_search.score(good, prof)
    assert s_good >= 70 and matched == ["python", "flask", "sql"]
    assert job_search.score(meh, prof)[0] < job_search.MIN_SCORE
    assert job_search.score(senior, prof)[0] == 0


def test_search_merges_sources_filters_location_and_reports_failures():
    class R:
        def __init__(self, data, code=200):
            self.data, self.status_code = data, code

        def json(self):
            return self.data

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

    def http(url, params=None, headers=None, timeout=None):
        if "remotive" in url:
            return R({"jobs": [
                {"id": 1, "title": "Junior Software Engineer", "company_name": "RemoteCo", "url": "https://r/1",
                 "candidate_required_location": "USA", "description": "<p>Python &amp; SQL</p>"},
                {"id": 2, "title": "Software Engineer", "company_name": "EuroCo", "url": "https://r/2",
                 "candidate_required_location": "Germany", "description": "Python"}]})
        if "greenhouse" in url and "acme" in url:
            return R({"jobs": [
                {"id": 9, "title": "Software Engineer, New Grad", "company_name": "Acme", "absolute_url": "https://g/9",
                 "location": {"name": "Atlanta, GA"}, "content": "&lt;p&gt;Python, React&lt;/p&gt;"},
                {"id": 10, "title": "Software Engineer", "company_name": "Acme", "absolute_url": "https://g/10",
                 "location": {"name": "Seattle, WA"}, "content": "Python"}]})
        if "SimplifyJobs" in url:
            return R([
                {"id": "s1", "title": "Software Engineer I", "company_name": "Peach", "active": True,
                 "is_visible": True, "url": "https://peach.test/1", "locations": ["Alpharetta, GA"]},
                {"id": "s2", "title": "Software Engineer", "company_name": "Gone", "active": False,
                 "is_visible": True, "url": "https://gone.test/2", "locations": ["Atlanta, GA"]},
                {"id": "s3", "title": "Software Engineer", "company_name": "Odd", "active": True,
                 "is_visible": True, "url": "javascript:alert(1)", "locations": ["Atlanta, GA"]}])
        return R({}, 404)

    prof = {"skills": ["python", "sql", "react"], "titles": ["software engineer"], "level": "entry",
            "location": "Atlanta, GA", "remote_ok": True,
            "watchlist": {"greenhouse": ["acme", "nope", "../etc"], "lever": [], "ashby": []}}
    res = job_search.search(prof, http=http, env={})
    ids = [m["id"] for m in res["matches"]]
    # Germany-only and Seattle are filtered; closed and non-https Simplify listings are dropped
    assert set(ids) == {"remotive:1", "greenhouse:9", "simplify:s1"}
    assert "greenhouse:nope" in res["errors"] and not any("etc" in k for k in res["counts"])
    assert all("text" not in m for m in res["matches"])


# ── mail rules ──

@pytest.mark.parametrize("subject,snippet,want", [
    ("Your application to Acme", "Unfortunately, we have decided to move forward with other candidates.", "rejected"),
    ("Acme - next steps", "We'd like to schedule a phone screen with you.", "interviewing"),
    ("Offer from Acme", "We are pleased to extend an offer of employment.", "accepted"),
    ("Thank you for applying to Acme", "We have received your application.", "applied"),
    ("Acme newsletter", "Our product launch is here.", None),
])
def test_classify(subject, snippet, want):
    assert job_tracker.classify(mail(subject, snippet)) == want


def test_email_moves_tracked_application_and_pops_up(base):
    d, events = base
    a = job_tracker.add_app("Acme Inc.", "Software Engineer", base=d, now=time.time() - 5 * DAY)
    ch = job_tracker.check_mail([mail("Next steps with Acme", "Please share your availability for an interview",
                                      "Acme Recruiting", "jobs@acme.com", "m1")], base=d)
    assert ch[0]["status"] == "interviewing"
    ch = job_tracker.check_mail([mail("Update on your application", "Unfortunately we will not be moving forward",
                                      "Talent Team", "no-reply@us.greenhouse-mail.io", "m2"),
                                 mail("Re: Acme", "Unfortunately, the position has been filled at Acme.",
                                      "Greenhouse", "no-reply@greenhouse.io", "m3")], base=d)
    app = job_tracker.list_apps(d)[0]
    assert app["status"] == "rejected" and app["id"] == a["id"]
    assert [e["status"] for e in events] == ["interviewing", "rejected"]
    assert events[-1]["type"] == "job_update" and events[-1]["company"] == "Acme Inc."


def test_each_email_counts_once_and_final_status_sticks(base):
    d, events = base
    job_tracker.add_app("Globex", base=d)
    m = mail("Globex offer", "We are pleased to offer you the role at Globex", "Globex HR", "hr@globex.com", "x1")
    job_tracker.check_mail([m], base=d)
    job_tracker.check_mail([m, mail("Globex", "Unfortunately...", "Globex", "hr@globex.com", "x2")], base=d)
    assert job_tracker.list_apps(d)[0]["status"] == "accepted" and len(events) == 1


def test_confirmation_email_starts_tracking_new_application(base):
    d, events = base
    ch = job_tracker.check_mail([mail("Thank you for applying to Initech!", "We received your application for the "
                                      "Software Engineer Intern role.", "Initech Careers",
                                      "no-reply@myworkdayjobs.com", "c1")], base=d)
    assert ch and ch[0]["new"]
    app = job_tracker.list_apps(d)[0]
    assert app["company"] == "Initech" and app["status"] == "applied" and app["source"] == "email"
    assert events[0]["new"] is True
    # LinkedIn's "Your application was sent to X"
    job_tracker.check_mail([mail("Your application was sent to Hooli", "", "LinkedIn", "jobs-noreply@linkedin.com", "c2")], base=d)
    assert {a["company"] for a in job_tracker.list_apps(d)} == {"Initech", "Hooli"}


def test_marketing_mail_does_not_create_applications(base):
    d, _ = base
    job_tracker.check_mail([mail("Thank you for your interest in our webinar", "", "Promo", "news@shop.com", "p1")], base=d)
    assert job_tracker.list_apps(d) == []


def test_ghosted_after_quiet_period_and_revived_by_mail(base):
    d, events = base
    job_tracker.set_profile({"ghost_days": 14}, base=d)
    job_tracker.add_app("Umbrella", base=d, now=time.time() - 20 * DAY)
    job_tracker.add_app("Stark", base=d, now=time.time() - 2 * DAY)
    ghosts = job_tracker.ghost_check(base=d)
    assert [g["company"] for g in ghosts] == ["Umbrella"] and events[-1]["status"] == "ghosted"
    job_tracker.check_mail([mail("Umbrella interview", "Let's schedule a call for an interview", "Umbrella",
                                 "t@umbrella.com", "u1")], base=d)
    assert next(a for a in job_tracker.list_apps(d) if a["company"] == "Umbrella")["status"] == "interviewing"


def test_manual_changes_do_not_pop_up(base):
    d, events = base
    a = job_tracker.add_app("Acme", base=d)
    job_tracker.set_status(a["id"], "rejected", by="you", base=d)
    assert events == []


def test_profile_cleaning_and_watchlist_names(base):
    d, _ = base
    p = job_tracker.set_profile({"skills": "Python, python, SQL", "titles": ["Data Analyst"], "level": "intern",
                                 "watchlist": {"greenhouse": ["stripe", "https://evil", "a/b"]}}, base=d)
    assert p["skills"] == ["Python", "SQL"] and p["level"] == "intern"
    assert p["watchlist"]["greenhouse"] == ["stripe"]


def test_resume_upload_fills_profile(base, tmp_path):
    d, _ = base
    out = job_tracker.set_resume("me.txt", RESUME.encode(), base=d)
    assert "python" in out["profile"]["skills"] and out["resume"]["name"] == "me.txt"
    with pytest.raises(job_tracker.JobError):
        job_tracker.set_resume("me.exe", b"x" * 500, base=d)
    with pytest.raises(job_tracker.JobError):
        job_tracker.set_resume("tiny.txt", b"hi", base=d)


def test_track_match_and_tools(base, monkeypatch):
    d, _ = base
    monkeypatch.setattr(job_tracker, "BASE", d)
    job_tracker._write("matches.json", {"matches": [{"id": "g:1", "title": "SWE", "company": "Acme",
                                                     "url": "https://x", "score": 80}]})
    app = job_tracker.track_match("g:1", "applied")
    assert app["status"] == "applied" and job_tracker.track_match("g:1")["id"] == app["id"]     # no duplicate
    import asyncio
    out = asyncio.run(job_tracker.run_tool("job_applications", {}))
    assert "Acme" in out and "1 application" in out
    out = asyncio.run(job_tracker.run_tool("update_job_application", {"application": "acme", "status": "withdrawn"}))
    assert "Withdrawn" in out


# ── web routes: login, host only, CSRF ──

def test_routes_gate_and_change_status(base, monkeypatch):
    import asyncio
    import types
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
    d, _ = base
    monkeypatch.setattr(job_tracker, "BASE", d)
    a = job_tracker.add_app("Acme")
    flags = {"user": True, "local": True}
    srv = types.SimpleNamespace(
        signals=types.SimpleNamespace(workspace_hub=None),
        _current_user=lambda r: "me" if flags["user"] else None,
        _is_local=lambda r: flags["local"],
        _origin_ok=lambda r: True,
        _require_csrf=lambda r, b: (r.headers.get("X-CSRF-Token") == "t", "CSRF token mismatch."),
        _require_csrf_header=lambda r: (r.headers.get("X-CSRF-Token") == "t", "CSRF token mismatch."))

    async def go():
        app = web.Application()
        job_tracker.register(app.router, srv)
        async with TestClient(TestServer(app)) as c:
            r = await c.get("/api/jobs")
            assert r.status == 200 and (await r.json())["apps"][0]["company"] == "Acme"
            r = await c.post("/api/jobs/app", json={"action": "status", "id": a["id"], "status": "rejected"})
            assert r.status == 403                                      # no CSRF token
            r = await c.post("/api/jobs/app", json={"action": "status", "id": a["id"], "status": "rejected"},
                             headers={"X-CSRF-Token": "t"})
            assert r.status == 200 and (await r.json())["apps"][0]["status"] == "rejected"
            r = await c.post("/api/jobs/check", json={}, headers={"X-CSRF-Token": "t"})
            assert "No mailbox" in (await r.json())["mail_error"]
            flags["local"] = False
            assert (await c.get("/api/jobs")).status == 403            # never over the tunnel
            flags["local"], flags["user"] = True, False
            assert (await c.get("/api/jobs")).status == 401
    asyncio.run(go())


# ── job-alert emails (LinkedIn, Handshake, ...) ──

LINKEDIN_ALERT = """Your job alert for software engineer intern in Atlanta, Georgia
30+ new jobs match your preferences.

Software Engineer Intern
Acme Corp
Atlanta, GA (Hybrid)
View job: https://www.linkedin.com/comm/jobs/view/3912345678/?trackingId=abc&refId=xyz

Senior Staff Engineer
Globex
Atlanta, GA
View job: https://www.linkedin.com/comm/jobs/view/3912345679/
"""
HANDSHAKE_HTML = ('<table><tr><td><a href="https://app.joinhandshake.com/stu/jobs/1112223?ref=mail">Data Analyst Intern</a>'
                  '<br>Umbrella Corp - Remote</td></tr></table>')


def test_parse_alert_reads_linkedin_text_and_handshake_html():
    li = job_search.parse_alert(LINKEDIN_ALERT)
    first = next(j for j in li if j["id"] == "linkedin:3912345678")
    assert first["title"] == "Software Engineer Intern" and first["company"] == "Acme Corp"
    assert first["location"].startswith("Atlanta, GA") and first["url"] == "https://www.linkedin.com/jobs/view/3912345678/"
    hs = job_search.parse_alert(markup=HANDSHAKE_HTML)
    assert hs == [{"id": "handshake:1112223", "source": "handshake", "title": "Data Analyst Intern",
                   "company": "Umbrella Corp", "location": "Remote", "url": "https://app.joinhandshake.com/jobs/1112223"}]


def test_alert_digest_is_not_an_application_update():
    digest = mail("30+ new jobs match your preferences", "Interview-ready? Software Engineer Intern at Acme",
                  "LinkedIn Job Alerts", "jobalerts-noreply@linkedin.com")
    sent = mail("Your application was sent to Acme Corp", "", "LinkedIn", "jobs-noreply@linkedin.com")
    assert job_tracker.classify(digest) is None
    assert job_tracker.classify(sent) == "applied"


def test_alert_emails_become_scored_matches(base):
    d, _ = base
    job_tracker.set_profile({"skills": ["python", "sql"], "titles": ["software engineer", "data analyst"],
                             "level": "intern", "location": "Atlanta, GA"}, base=d)
    msgs = [mail("Software engineer intern: 30+ new jobs", "", "LinkedIn", "jobalerts-noreply@linkedin.com", "a1"),
            mail("New jobs for you", "", "Handshake", "jobs@mail.joinhandshake.com", "a2"),
            mail("Lunch?", "", "Bob", "bob@example.com", "a3")]
    bodies = {"a1": (LINKEDIN_ALERT, ""), "a2": ("", HANDSHAKE_HTML)}
    asked = []

    def body_of(m):
        asked.append(m["id"])
        return bodies[m["id"]]

    new = job_tracker.import_alerts(msgs, body_of, base=d)
    assert asked == ["a1", "a2"] and {j["id"] for j in new} == {"linkedin:3912345678", "linkedin:3912345679",
                                                                "handshake:1112223"}
    assert job_tracker.import_alerts(msgs, body_of, base=d) == [] and asked == ["a1", "a2"]   # each email once
    items = job_tracker._store_matches(None, d)
    ids = [m["id"] for m in items]
    assert "linkedin:3912345678" in ids and "handshake:1112223" in ids
    assert "linkedin:3912345679" not in ids                       # senior role, intern profile
    assert all(m["via"] == "alert" for m in items)
    ov = job_tracker.overview(d)
    assert ov["alerts"] == {"linkedin": 2, "handshake": 1} and all("text" not in m for m in ov["matches"])


def test_search_keeps_alert_matches_and_alerts_expire(base):
    d, _ = base
    job_tracker.set_profile({"skills": ["python"], "titles": ["data analyst"], "level": "intern"}, base=d)
    old = time.time() - 40 * DAY
    job_tracker.import_alerts([mail("jobs", "", "Handshake", "x@joinhandshake.com", "h1", ts=old)],
                              lambda m: ("", HANDSHAKE_HTML), base=d, now=old)
    assert job_tracker._store_matches([], d)[0]["id"] == "handshake:1112223"
    job_tracker.import_alerts([], lambda m: ("", ""), base=d)    # a later pass drops listings over 30 days old
    assert job_tracker._store_matches([], d) == []


# ── bulk actions and kits ──

def test_bulk_actions_on_matches_and_apps(base):
    d, _ = base
    job_tracker._write("matches.json", {"matches": [
        {"id": f"g:{i}", "title": f"SWE {i}", "company": f"Co{i}", "url": f"https://x/{i}", "score": 70 + i}
        for i in range(4)]}, d)
    r = job_tracker.bulk("matches", ["g:0", "g:1"], "applied", base=d)
    assert r["done"] == 2 and {a["status"] for a in job_tracker.list_apps(d)} == {"applied"}
    job_tracker.bulk("matches", ["g:2", "g:3"], "hide", base=d)
    assert [m["id"] for m in job_tracker._read("matches.json", {}, d)["matches"]] == ["g:0", "g:1"]
    ids = [a["id"] for a in job_tracker.list_apps(d)]
    r = job_tracker.bulk("apps", ids + ["nope0000"], "status", "rejected", base=d)
    assert r["done"] == 2 and len(r["errors"]) == 1
    assert {a["status"] for a in job_tracker.list_apps(d)} == {"rejected"}
    with pytest.raises(job_tracker.JobError):
        job_tracker.bulk("apps", ids, "status", "bogus", base=d)
    with pytest.raises(job_tracker.JobError):
        job_tracker.bulk("apps", ids, "explode", base=d)
    with pytest.raises(job_tracker.JobError):
        job_tracker.bulk("matches", [], "save", base=d)
    with pytest.raises(job_tracker.JobError):
        job_tracker.bulk("apps", [], "kit", base=d)
    assert job_tracker.bulk("apps", ids, "delete", base=d)["done"] == 2 and job_tracker.list_apps(d) == []


def test_kit_needs_a_resume(base):
    from modules import job_kits
    d, _ = base
    a = job_tracker.add_app("Acme", base=d)
    r = job_tracker.bulk("apps", [a["id"]], "kit", base=d)
    assert r["kits_queued"] == 0 and "resume" in r["errors"][0].lower()
    with pytest.raises(job_kits.KitError):
        job_kits.make_kit(a["id"], d, runner=lambda p, m: "")


def test_make_kit_writes_markdown_and_docx_from_claude(base):
    from modules import job_kits
    d, _ = base
    job_tracker.set_resume("me.txt", RESUME.encode(), base=d)
    job_tracker._write("matches.json", {"matches": [{"id": "g:9", "title": "Backend Intern", "company": "Acme",
                                                     "url": "https://x", "score": 90,
                                                     "text": "We use Python and Flask daily."}]}, d)
    app = job_tracker.track_match("g:9", "saved", base=d)
    seen = {}

    def runner(prompt, model):
        seen["prompt"], seen["model"] = prompt, model
        return ("<<<RESUME>>>\n# Jane Doe\njane@example.com\n## Skills\n- **Python**, Flask\n"
                "<<<COVER LETTER>>>\nDear Hiring Manager,\nI built a REST API in Flask.\n"
                "<<<NOTES>>>\n- Fill [phone number]\n")

    st = job_kits.make_kit(app["id"], d, runner=runner)
    assert st["state"] == "done" and "Fill [phone number]" in st["notes"]
    assert "We use Python and Flask daily." in seen["prompt"] and "REST API in Flask" in seen["prompt"]
    for name in job_kits.FILES:
        assert job_kits.read_file(app["id"], name, d)
    import docx
    text = "\n".join(p.text for p in docx.Document(job_kits.read_file(app["id"], "resume.docx", d)).paragraphs)
    assert "Jane Doe" in text and "Python, Flask" in text and "**" not in text
    with pytest.raises(job_kits.KitError):
        job_kits.read_file(app["id"], "../resume.txt", d)
    with pytest.raises(job_kits.KitError):
        job_kits.kit_dir("../../etc", d)
    with pytest.raises(job_kits.KitError):
        job_kits.split_sections("Sure! Here is a resume without markers.")
    assert "jane" not in str(job_tracker.overview(d)["matches"]).lower()      # posting text never leaves the PC


def test_kits_interrupted_by_restart_are_marked(base):
    from modules import job_kits
    d, _ = base
    job_kits._set_state("abcdef12", d, state="running")
    job_kits.recover(d)
    assert job_kits.states(d)["abcdef12"]["state"] == "error"


def test_bulk_and_kit_routes(base, monkeypatch):
    import asyncio
    import types
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
    from modules import job_kits
    d, _ = base
    monkeypatch.setattr(job_tracker, "BASE", d)
    a = job_tracker.add_app("Acme")
    job_tracker.set_resume("me.txt", RESUME.encode())
    job_kits._set_state(a["id"], d, state="done")
    os_dir = job_kits.kit_dir(a["id"])
    import os
    os.makedirs(os_dir, exist_ok=True)
    with open(os.path.join(os_dir, "resume.md"), "w", encoding="utf-8") as f:
        f.write("# Jane Doe\n")
    srv = types.SimpleNamespace(
        signals=types.SimpleNamespace(workspace_hub=None), _current_user=lambda r: "me", _is_local=lambda r: True,
        _origin_ok=lambda r: True, _require_csrf=lambda r, b: (r.headers.get("X-CSRF-Token") == "t", "CSRF"),
        _require_csrf_header=lambda r: (True, ""))

    async def go():
        app = web.Application()
        job_tracker.register(app.router, srv)
        async with TestClient(TestServer(app)) as c:
            body = {"action": "bulk", "target": "apps", "op": "status", "status": "interviewing", "ids": [a["id"]]}
            assert (await c.post("/api/jobs/app", json=body)).status == 403
            r = await c.post("/api/jobs/app", json=body, headers={"X-CSRF-Token": "t"})
            j = await r.json()
            assert r.status == 200 and j["bulk"]["done"] == 1 and j["apps"][0]["status"] == "interviewing"
            r = await c.get(f"/api/jobs/kit/{a['id']}/resume.md?view=1")
            assert r.status == 200 and (await r.json())["text"] == "# Jane Doe\n"
            r = await c.get(f"/api/jobs/kit/{a['id']}/resume.md")
            assert r.status == 200 and "attachment" in r.headers["Content-Disposition"]
            assert (await c.get(f"/api/jobs/kit/{a['id']}/resume.txt")).status == 404
            assert (await c.get(f"/api/jobs/kit/{a['id']}/cover_letter.docx")).status == 404     # not made
    asyncio.run(go())


# ── the Claude artifact dashboard ──

def test_artifact_export_has_no_contact_details_and_link_must_be_claude(base, tmp_path):
    import json
    d, _ = base
    job_tracker.set_profile({"applicant": {"email": "jane@example.com", "phone": "404-555-0123"}}, d)
    job_tracker._store_matches([
        {"id": "gh:1", "source": "greenhouse", "title": "Software Engineer", "company": "OneTrust",
         "location": "Atlanta, Georgia", "url": "https://x.test/1", "score": 72},
        {"id": "gh:2", "source": "greenhouse", "title": "Backend Engineer", "company": "Stripe",
         "location": "US Remote", "url": "https://x.test/2", "score": 40, "remote": True}], d)
    job_tracker.add_app("OneTrust", title="Software Engineer", url="https://x.test/1", base=d)
    res = job_tracker.export_artifact(str(tmp_path / "out"), d)
    assert res["counts"] == {"matches": 2, "applications": 1}
    rows = json.load(open(res["paths"]["matches"], encoding="utf-8"))
    assert [r["in_georgia"] for r in rows] == ["yes", "no"] and rows[1]["remote"] == "yes"
    text = open(res["paths"]["matches"], encoding="utf-8").read() + open(res["paths"]["applications"], encoding="utf-8").read()
    assert "jane@example.com" not in text and "404-555" not in text
    with pytest.raises(job_tracker.JobError):
        job_tracker.set_artifact("https://evil.test/claude.ai/", d)
    job_tracker.set_artifact("https://claude.ai/artifact/abc", d)
    assert job_tracker.overview(d)["artifact"]["url"] == "https://claude.ai/artifact/abc"


def test_applicant_handshake_link_is_kept_as_a_url(base):
    d, _ = base
    job_tracker.set_profile({"applicant": {"handshake": "app.joinhandshake.com/profiles/jdoe42"}}, d)
    assert job_tracker.get_profile(d)["applicant"]["handshake"] == "https://app.joinhandshake.com/profiles/jdoe42"


# ── Handshake jobs you add yourself ──

def test_handshake_job_id_reads_every_link_shape():
    from modules import job_search
    assert job_search.handshake_job_id("https://app.joinhandshake.com/jobs/9876543") == "9876543"
    assert job_search.handshake_job_id("https://app.joinhandshake.com/stu/jobs/9876543?ref=x") == "9876543"
    assert job_search.handshake_job_id("https://kennesaw.joinhandshake.com/stu/jobs/12345") == "12345"
    assert job_search.handshake_job_id("https://app.joinhandshake.com/job-search/55555?page=1") == "55555"
    assert job_search.handshake_job_id("https://www.linkedin.com/jobs/view/1234567/") is None
    assert job_search.handshake_job_id("") is None


def test_add_handshake_job_joins_matches_and_feeds_kits_and_fill(base):
    from modules import job_kits
    d, _ = base
    job_tracker.set_profile({"skills": ["python", "ros"], "titles": ["software engineer"], "location": "Atlanta, GA",
                             "remote_ok": False}, d)
    text = "We build robots. You will write Python and ROS 2 code for our perception stack."
    m = job_tracker.add_handshake_job("https://kennesaw.joinhandshake.com/stu/jobs/424242?ref=x",
                                      "Software Engineer Intern", "Acme Robotics", "Seattle, WA", text,
                                      "https://boards.greenhouse.io/acme/jobs/1", d)
    assert m["id"] == "handshake:424242" and m["via"] == "pasted" and m["source"] == "handshake"
    assert m["url"] == "https://app.joinhandshake.com/jobs/424242"
    assert set(m["matched"]) == {"python", "ros"}                  # scored on the pasted description
    assert job_tracker.alert_counts(d) == {}                       # not counted as an alert email
    # kept although Seattle is outside your area: you picked it
    app = job_tracker.track_match("handshake:424242", "saved", d)
    assert app["apply_url"] == "https://boards.greenhouse.io/acme/jobs/1"      # Fill opens the company page
    assert job_kits._job_text(app, d).startswith("We build robots.")         # the kit gets the posting


def test_add_handshake_job_keeps_a_low_score_and_comes_back_after_hiding(base):
    d, _ = base
    job_tracker.set_profile({"skills": ["python"], "titles": ["software engineer"]}, d)
    m = job_tracker.add_handshake_job("https://app.joinhandshake.com/jobs/777777", "Barista", "Cafe", base=d)
    assert m["score"] < 20 and any(x["id"] == m["id"] for x in job_tracker._read("matches.json", {}, d)["matches"])
    job_tracker.hide_match(m["id"], d)
    job_tracker.add_handshake_job("https://app.joinhandshake.com/jobs/777777", "Barista", "Cafe", base=d)
    assert any(x["id"] == m["id"] for x in job_tracker._read("matches.json", {}, d)["matches"])


@pytest.mark.parametrize("url,title,company,apply_url", [
    ("https://www.linkedin.com/jobs/view/1234567/", "SWE", "Acme", ""),
    ("https://app.joinhandshake.com/jobs/123456", "", "Acme", ""),
    ("https://app.joinhandshake.com/jobs/123456", "SWE", "", ""),
    ("https://app.joinhandshake.com/jobs/123456", "SWE", "Acme", "javascript:alert(1)"),
])
def test_add_handshake_job_refuses_bad_input(base, url, title, company, apply_url):
    d, _ = base
    with pytest.raises(job_tracker.JobError):
        job_tracker.add_handshake_job(url, title, company, apply_url=apply_url, base=d)
