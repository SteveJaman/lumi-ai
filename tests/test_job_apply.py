"""The application form filler (modules/job_apply.py): fills what it knows, leaves sensitive questions,
and never submits. The browser test runs headless Chromium on a local page (skipped if it isn't installed)."""
import os

import pytest

from modules import job_apply, job_search, job_tracker


def f(label="", kind="text", name="", **kw):
    return {"label": label, "kind": kind, "name": name, "id": kw.get("id", ""), "placeholder": kw.get("placeholder", "")}


@pytest.mark.parametrize("field,want", [
    (f("First Name *"), "first_name"),
    (f("Last name"), "last_name"),
    (f("Name", name="name"), "full_name"),
    (f("", name="name"), "full_name"),
    (f("Email address"), "email"),
    (f("Phone"), "phone"),
    (f("LinkedIn Profile"), "linkedin"),
    (f("GitHub URL"), "github"),
    (f("Portfolio / website"), "website"),
    (f("Location (City)"), "location"),
    (f("School"), "school"),
    (f("Degree", kind="select"), "degree"),
    (f("Graduation date"), "grad_date"),
    (f("Resume/CV", kind="file"), "resume_file"),
    (f("Cover Letter", kind="file"), "cover_file"),
    (f("Cover letter", kind="textarea"), "cover_text"),
    (f("Are you legally authorized to work in the United States?", kind="radio"), "work_authorized"),
    (f("Will you now or in the future require sponsorship?", kind="select"), "needs_sponsorship"),
    (f("Will you require sponsorship?", kind="text"), None),               # yes/no only as a choice
    (f("Gender", kind="select"), "sensitive"),
    (f("Are you a protected veteran?", kind="radio"), "sensitive"),
    (f("Disability status", kind="select"), "sensitive"),
    (f("Desired salary"), "sensitive"),
    (f("Password", kind="text", name="password"), "sensitive"),
    (f("Date of birth"), "sensitive"),
    (f("Handshake profile URL"), "handshake"),
    (f("Full name ✱"), "full_name"),
    (f("How many years of post-graduate work experience do you have?"), None),
    (f("Expected graduation date"), "grad_date"),
    (f("Name Pronunciation | How do you pronounce your name?"), None),
    (f("Current company name"), None),
    (f("How did you hear about us?"), None),
    (f("Why do you want to work here?", kind="textarea"), None),
])
def test_classify(field, want):
    assert job_apply.classify(field) == want


def test_pick_option_and_urls():
    opts = [{"text": "Select..."}, {"text": "Yes, I am authorized"}, {"text": "No"}]
    assert job_apply.pick_option(opts, "yes")["text"].startswith("Yes")
    assert job_apply.pick_option(opts, "no")["text"] == "No"
    assert job_apply.pick_option(opts, "") is None
    assert job_apply.application_url("https://jobs.lever.co/acme/abc-123") == "https://jobs.lever.co/acme/abc-123/apply"
    assert job_apply.application_url("https://jobs.ashbyhq.com/ramp/xyz") == "https://jobs.ashbyhq.com/ramp/xyz/application"
    assert job_apply.application_url("https://boards.greenhouse.io/stripe/jobs/1") == "https://boards.greenhouse.io/stripe/jobs/1"
    assert job_apply.blocked_site("https://www.linkedin.com/jobs/view/1/") == "linkedin.com"
    assert job_apply.blocked_site("https://app.joinhandshake.com/jobs/1") == "joinhandshake.com"
    assert job_apply.blocked_site("https://boards.greenhouse.io/x") is None


def test_contact_from_resume():
    c = job_search.contact_from_resume("Jane Q Doe | Atlanta, GA\njane.doe@example.com | (404) 555-0123 | "
                                       "linkedin.com/in/janedoe | github.com/janed\nEducation ...")
    assert c == {"first_name": "Jane", "last_name": "Doe", "email": "jane.doe@example.com", "phone": "(404) 555-0123",
                 "linkedin": "https://linkedin.com/in/janedoe", "github": "https://github.com/janed"}
    assert "first_name" not in job_search.contact_from_resume("RESUME\nSoftware engineer with 3 years")
    h = job_search.contact_from_resume("Jane Doe\njane@example.com | app.joinhandshake.com/profiles/jdoe42")
    assert h["handshake"] == "https://app.joinhandshake.com/profiles/jdoe42"


def test_resume_upload_keeps_file_and_contact(tmp_path):
    d = str(tmp_path)
    text = ("Jane Doe - jane@example.com - 404-555-0123\nTechnical Skills: Python, SQL, Flask\n"
            "Experience: built a REST API in Flask; data dashboards with pandas.\n" * 2)
    job_tracker.set_resume("cv.txt", text.encode(), base=d)
    p = job_tracker.get_profile(d)
    assert p["applicant"]["email"] == "jane@example.com" and p["applicant"]["first_name"] == "Jane"
    assert job_tracker.resume_file(d).endswith("resume_file.txt")
    job_tracker.set_profile({"applicant": {"email": "me@x.com", "work_authorized": "maybe", "linkedin": "linkedin.com/in/x"}}, d)
    a = job_tracker.get_profile(d)["applicant"]
    assert a["email"] == "me@x.com" and "work_authorized" not in a and a["linkedin"] == "https://linkedin.com/in/x"
    job_tracker.set_resume("cv.txt", text.encode(), base=d)            # a new upload doesn't overwrite your edits
    assert job_tracker.get_profile(d)["applicant"]["email"] == "me@x.com"


def test_fill_needs_applicant_info_and_a_link(tmp_path, monkeypatch):
    d = str(tmp_path)
    monkeypatch.setattr(job_tracker, "_listeners", [])
    a = job_tracker.add_app("Acme", base=d)
    with pytest.raises(job_apply.FillError, match="link"):
        job_apply.fill_application(a["id"], d)
    b = job_tracker.add_app("Globex", url="https://boards.greenhouse.io/globex/jobs/1", base=d)
    with pytest.raises(job_apply.FillError, match="Applicant info"):
        job_apply.fill_application(b["id"], d)


FORM = """<!doctype html><html><body>
<form id="app" onsubmit="window.SUBMITTED = true; return false;">
  <label for="fn">First Name *</label><input id="fn" name="first_name" required>
  <label for="ln">Last Name *</label><input id="ln" name="last_name" required>
  <label for="em">Email *</label><input id="em" type="email" name="email" required>
  <label for="ph">Phone</label><input id="ph" type="tel" name="phone" value="111-222-3333">
  <div class="field"><label>LinkedIn Profile</label><input name="urls[LinkedIn]"></div>
  <label for="cv">Resume/CV *</label><input id="cv" type="file" name="resume" required style="display:none">
  <label for="cl">Cover Letter</label><textarea id="cl" name="cover"></textarea>
  <fieldset><legend>Are you legally authorized to work in the US? *</legend>
    <label><input type="radio" name="auth" value="1" required> Yes</label>
    <label><input type="radio" name="auth" value="0"> No</label></fieldset>
  <label for="g">Gender</label><select id="g" name="gender"><option value="">--</option><option>Female</option></select>
  <label for="why">Why do you want to work here? *</label><textarea id="why" required></textarea>
  <label for="pw">Password</label><input id="pw" type="password">
  <label><input type="checkbox" id="consent" required> I agree to the privacy policy</label>
  <button type="submit" id="go">Submit Application</button>
</form>
<iframe id="fr" srcdoc="<form><label for=a>Full name</label><input id=a><label for=b>Email</label><input id=b><label for=s>School</label><input id=s name=school></form>"></iframe>
<form id="news"><label for="nl">Get updates: enter your email</label><input id="nl" type="email"><button>Sign up</button></form>
</body></html>"""


def test_fill_page_fills_marks_and_never_submits(tmp_path):
    sync = pytest.importorskip("playwright.sync_api")
    resume = tmp_path / "resume.docx"
    resume.write_bytes(b"fake")
    vals = {"first_name": "Jane", "last_name": "Doe", "email": "jane@example.com", "phone": "404-555-0123",
            "linkedin": "https://linkedin.com/in/jane", "work_authorized": "yes", "school": "Kennesaw State",
            "cover_text": "Dear Hiring Manager,", "full_name": "Jane Doe"}
    try:
        pw = sync.sync_playwright().start()
        browser = pw.chromium.launch(headless=True)
    except Exception as e:
        pytest.skip(f"Chromium not available: {e}")
    try:
        page = browser.new_page()
        page.set_content(FORM)
        page.wait_for_function("document.getElementById('fr').contentDocument.getElementById('s')")
        res = job_apply.fill_page(page, vals, {"resume_file": str(resume)})
        v = lambda sel: page.eval_on_selector(sel, "e => e.value")
        assert (v("#fn"), v("#ln"), v("#em")) == ("Jane", "Doe", "jane@example.com")
        assert v("#ph") == "111-222-3333"                                  # already filled: left alone
        assert v("[name='urls[LinkedIn]']") == "https://linkedin.com/in/jane"
        assert v("#cl") == "Dear Hiring Manager,"
        assert page.eval_on_selector("#cv", "e => e.files.length") == 1
        assert page.eval_on_selector("input[name=auth][value='1']", "e => e.checked")
        assert v("#g") == "" and v("#pw") == "" and v("#why") == ""        # sensitive / unknown: yours
        assert not page.eval_on_selector("#consent", "e => e.checked")
        assert page.frames[1].eval_on_selector("#s", "e => e.value") == "Kennesaw State"
        assert page.frames[1].eval_on_selector("#a", "e => e.value") == "Jane Doe"
        assert v("#nl") == ""                                              # a newsletter box isn't an application
        assert any("Why do you want" in t for t in res["todo"])
        assert res["submit_buttons"] == 1 and page.query_selector("#lumi-fill-banner")
        assert page.evaluate("window.SUBMITTED") is None                  # never submitted
        # filling again doesn't change or duplicate anything
        again = job_apply.fill_page(page, vals, {"resume_file": str(resume)})
        assert again["filled"] == [] and page.evaluate("window.SUBMITTED") is None
    finally:
        browser.close()
        pw.stop()


def test_pane_scripts_fill_like_a_person_and_never_submit(tmp_path, monkeypatch):
    """The Claude browser-pane path: collect script -> plan in Python -> fill script, no Playwright calls."""
    sync = pytest.importorskip("playwright.sync_api")
    d = str(tmp_path)
    monkeypatch.setattr(job_tracker, "_listeners", [])
    job_tracker.set_profile({"applicant": {"first_name": "Jane", "last_name": "Doe", "email": "jane@example.com",
                                           "linkedin": "linkedin.com/in/jane", "work_authorized": "yes"}}, d)
    with pytest.raises(job_apply.FillError, match="linkedin.com"):
        job_apply.pane_fill_script([], base=d, page_url="https://www.linkedin.com/jobs/view/1")
    try:
        pw = sync.sync_playwright().start()
        browser = pw.chromium.launch(headless=True)
    except Exception as e:
        pytest.skip(f"Chromium not available: {e}")
    try:
        page = browser.new_page()
        page.set_content(FORM)
        import json
        fields = json.loads(page.evaluate(job_apply.pane_collect_script()))
        script, plan = job_apply.pane_fill_script(fields, base=d, page_url="https://boards.greenhouse.io/x/jobs/1")
        assert all(a["kind"] != "file" for a in plan["actions"])
        assert any("attach the file yourself" in t for t in plan["todo"])
        page.evaluate("window.EVENTS = 0; document.getElementById('fn').addEventListener('input', () => window.EVENTS++)")
        res = page.evaluate(script)
        v = lambda sel: page.eval_on_selector(sel, "e => e.value")
        assert (v("#fn"), v("#ln"), v("#em")) == ("Jane", "Doe", "jane@example.com")
        assert v("[name='urls[LinkedIn]']") == "https://linkedin.com/in/jane"
        assert page.eval_on_selector("input[name=auth][value='1']", "e => e.checked")
        assert page.evaluate("window.EVENTS") == 1                         # frameworks see the input
        assert v("#ph") == "111-222-3333" and v("#g") == "" and v("#pw") == ""
        assert page.eval_on_selector("#cv", "e => e.files.length") == 0
        assert v("#nl") == ""
        assert res["filled"] == len(plan["actions"]) and res["submit_buttons"] == 1
        assert page.query_selector("#lumi-fill-banner")
        assert page.evaluate("window.SUBMITTED") is None
    finally:
        browser.close()
        pw.stop()


def test_fill_application_end_to_end_reuses_the_tab(tmp_path, monkeypatch):
    pytest.importorskip("playwright.sync_api")
    import http.server
    import threading
    site = tmp_path / "site"
    site.mkdir()
    (site / "apply.html").write_text(FORM, encoding="utf-8")
    handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=str(site), **k)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    d = str(tmp_path / "jobs")
    monkeypatch.setattr(job_tracker, "_listeners", [])
    monkeypatch.setattr(job_apply, "_browser", None)
    job_tracker.set_profile({"applicant": {"first_name": "Jane", "last_name": "Doe", "email": "jane@example.com"}}, d)
    a = job_tracker.add_app("Acme", url=f"http://127.0.0.1:{srv.server_address[1]}/apply.html", base=d)
    try:
        try:
            res = job_apply.fill_application(a["id"], d, headless=True)
        except job_apply.FillError as e:
            if "Executable" in str(e) or "browserType" in str(e):
                pytest.skip(f"Chromium not available: {e}")
            raise
        assert res["fields"] > 5 and "First Name *" in res["filled"] and res["company"] == "Acme"
        assert "Filled" in job_apply.summary(res) and "Submit yourself" in job_apply.summary(res)
        again = job_apply.fill_application(a["id"], d, headless=True)      # same tab, nothing left to fill
        assert again["filled"] == []
        assert os.path.isdir(os.path.join(d, "browser"))                   # its own profile
    finally:
        b = job_apply._browser
        if b is not None:
            b.jobs.put((None, None))
            b.join(10)
        monkeypatch.setattr(job_apply, "_browser", None)
        srv.shutdown()
