# Job tracker

Your resume → matching openings → a tracker that follows each application through your mail, with
Island popups when a company replies.

| Piece | Where |
|---|---|
| Web page | **Jobs** in the web app's sidebar (host only) |
| Search, job-alert parsing and scoring | `modules/job_search.py` |
| Tracker, mail rules, alert import, bulk actions, watcher, tools, routes | `modules/job_tracker.py` |
| Application kits (Claude-written resume + cover letter) | `modules/job_kits.py` |
| Application form filler (stops before Submit) | `modules/job_apply.py` |
| Island popups | `job_update` and `job_kit` in `island/src/island.js` |
| Data (gitignored) | `data/tasks/jobs/`: `resume.txt`, `profile.json`, `matches.json`, `applications.json`, `alerts.json`, `kits.json`, `kits/<application id>/` |

## Using it

1. Open **Jobs** and upload your resume (.pdf, .docx or .txt). Lumi keeps only its text, on this PC,
   and fills **Skills** and **Target titles** from it. Fix anything it got wrong.
2. Set your **Location** and **Level** (internships, entry level, any) and, optionally, company
   boards to watch: the name in the company's careers URL, for example `stripe` for
   `boards.greenhouse.io/stripe`, `palantir` for `jobs.lever.co/palantir`, or `ramp` for
   `jobs.ashbyhq.com/ramp`.
3. Press **Search jobs**. Each match shows a score, the skills it mentions, and **Save**,
   **Applied** and **Hide** buttons. With **Search by itself twice a day** on, Lumi searches again
   every 12 hours and posts a notice when there are new strong matches.
4. Apply on the company's site yourself. Press **Applied** on the match, add it by hand, or do
   nothing: a "thank you for applying" email starts tracking it automatically.

You can also ask Lumi: "find me jobs", "how are my applications doing?", "I applied to Acme for the
data analyst role", "mark Acme as rejected", "make a resume and cover letter for the Acme job"
(`find_jobs`, `job_applications`, `track_job_application`, `update_job_application`,
`make_application_kit`).

## LinkedIn, Handshake, Indeed, Glassdoor, ZipRecruiter

Lumi doesn't log in to these sites or scrape them: their terms forbid bots and accounts get
restricted. Instead it reads the **job-alert emails** they send. Turn on job alerts on each site
(LinkedIn: search, then **Set alert**; Handshake: save a search with email on; Indeed: **Get new jobs
for this search by email**), sent to the Gmail or KSU mailbox Lumi reads.

On every mail pass Lumi opens each new alert email once (from `linkedin.com`, `joinhandshake.com`,
`indeed.com`, `glassdoor.com` or `ziprecruiter.com`), pulls out each listing's title, company,
location and link, and scores it against your resume. Listings appear under **Matches** with a
"linkedin alert" (etc.) tag and stay for 30 days. Alerts carry no description, so the score leans on
the title; the bar is lower (20) because you asked the site for them. Mail from those sites about an
application ("Your application was sent to Acme", a rejection) still moves the tracker as usual.

## Adding a Handshake job yourself

Handshake has no public job feed and Lumi never signs in to it, so besides its alert emails you can
copy a posting over: the Jobs page's **Add a Handshake job** card takes the job's Handshake link
(`app.joinhandshake.com/jobs/…`, `…/stu/jobs/…` or your school's `….joinhandshake.com` address),
the title and company, and optionally the location, the description and the **Apply externally**
link. It lands in **Matches** tagged "handshake · added by you", always kept whatever its score or
location, and adding it again after **Hide** brings it back. The pasted description is scored
against your resume and handed to **✳ Make kits**. Once saved or marked applied, **Fill application**
opens the external apply link and fills the company's page; a job you apply to inside Handshake
you send there yourself (Lumi doesn't fill or click on Handshake).

## Picking jobs in bulk

Both lists have a checkbox per row and a **select all** box that selects what the filters show. To
act on a group, filter first (Matches: source, minimum score, text, **New only**; Applications: the
status chips), select all, then:

- Matches: **Save**, **Applied**, **✳ Make kits** (saves them and queues a kit each), **Hide**.
- Applications: **Mark …** + **Set**, **✳ Make kits**, **Stop tracking**.

## Application kits

**✳ Make kits** has Claude write a resume and a cover letter tailored to each posting. It runs the
Claude Code CLI you're signed in to (`claude -p`, no tools, no saved session, no API key), with the
model `/model` pinned in Quick Claude, else Sonnet. Claude is told to use only facts in your resume:
it may reorder and reword, never invent employers, dates, degrees or numbers, and writes
`[placeholders]` for anything missing. A kit takes about 20 seconds; kits are built one at a time.

Each kit lands in `data/tasks/jobs/kits/<application id>/` (`resume.md`, `cover_letter.md`,
`notes.md` and `.docx` copies) and on the application's row: download links, previews, and **What to
check** (what Claude emphasized and which placeholders to fill). A finished kit pops up on the Island.
Board-search matches send Claude the posting's description; alert listings only have the title and
company, so those kits stay more general.

Lumi doesn't submit applications. Review the kit, fix the placeholders, and apply on the company's
site yourself, by hand or with the form filler below.

## Filling in application forms (you press Submit)

**📝 Fill application** on an application opens its form in a Chromium window and fills in what Lumi
knows, then stops (`modules/job_apply.py`). Fill in **Applicant info** on the Jobs page first; it
starts from your resume's name, email, phone and LinkedIn/GitHub links.

What gets filled: name, email, phone, city, LinkedIn, GitHub, portfolio, school, degree, major,
graduation date, the resume file (the kit's `.docx` if there is one, else the file you uploaded),
the cover letter (file or text box, from the kit), and "authorized to work" / "need sponsorship"
yes-no questions if you answered them in Applicant info. Fields are recognized by their labels, so
it works on Greenhouse, Lever, Ashby and most hand-made forms. A field that already has text is
left alone.

What's always left to you:

- **Submit.** Lumi never clicks a button, never presses Enter and never submits a form. The Submit
  button gets a red dashed outline and a banner at the top says what was done.
- Passwords and sign-ins, CAPTCHAs, consent checkboxes.
- Sensitive questions: gender, race/ethnicity, veteran and disability status, pronouns, date of
  birth, SSN, salary, criminal history, citizenship, signatures.
- Questions it doesn't recognize ("Why do you want to work here?"). Required ones it couldn't answer
  get an orange outline, filled ones green.

It only fills a form that looks like an application (one that takes a resume, or a name plus an
email or phone), so a newsletter box on a careers page stays empty. LinkedIn, Handshake, Indeed,
Glassdoor and ZipRecruiter pages are opened but never filled; click through to the company's own
form there. Multi-page forms (Workday, iCIMS) work a page at a time: sign in or press Next yourself,
then press **Fill this page again**, which fills the page that tab is showing.

The window uses its own browser profile (`data/tasks/jobs/browser/`), so sign-ins to career sites
stay between uses. Greenhouse matches open Greenhouse's own form page, because the posting link often
goes to a careers page with no form. Asking Lumi ("fill out the Acme application") uses the tool
`fill_job_application`, which asks for your approval every time.

### In the Claude desktop app's browser pane

Claude Code can do the same fill in the desktop app's browser pane, so you watch it there (skill
`.claude/skills/fill-job-in-pane`, local to this machine). It uses the same field rules through two page
scripts: `python -m modules.job_apply pane-collect` (reads the form's fields) and
`python -m modules.job_apply pane-fill <fields.json> [app_id] [page_url] [out.js]` (plans the fill in
Python, then sets values the way typing does). Same limits: nothing is clicked or submitted, job sites
are refused, sensitive questions stay empty, and file inputs are left for you to attach. Autocomplete
fields (Greenhouse's location, React dropdowns) may still need you to pick from their list.

## Sign up on job sites

The Jobs page's **Sign up on job sites** card links to the sign-up or home page of the common real job
sites: Handshake (school sign-in, plus a link to your Handshake home page once you're signed up), LinkedIn, Indeed, Glassdoor, ZipRecruiter, Simplify, Wellfound, Dice,
Built In, EmployGeorgia (Georgia's state job bank) and USAJOBS. You make the accounts yourself; Lumi
never signs in. Turn on job alerts on the ones you use so their listings reach your mail.

## Dashboard on Claude

The matches and tracked applications can be published as a private Claude artifact (a Data dashboard:
matches by company, Georgia vs elsewhere, every match best first). `python -m modules.job_tracker
export-artifact <dir>` writes its two files (no contact details); `set-artifact <claude.ai url>` saves
the link, which the Matches tab then shows. The dashboard is a snapshot: ask Claude to refresh it.

## Live status

Every 30 minutes (and on **Check mail now**) Lumi reads your recent mail through the Gmail / KSU
connection the inbox tools use, and matches each new message to an application by company name or
sender domain:

| The email says | Status |
|---|---|
| "pleased to offer", "offer letter", "you have been selected" | Accepted / offer |
| "unfortunately", "move forward with other candidates", "position has been filled" | Rejected |
| "interview", "phone screen", "next steps", "coding assessment", "your availability" | Interviewing |
| "thank you for applying", "we received your application" | Applied (and tracked if new) |

An application that is applied or interviewing and gets no reply for 21 days (the **Ghosted
after** setting) becomes **Ghosted**; a later reply brings it back. Accepted, rejected and
withdrawn are final: only you change them.

A change to accepted, interviewing, rejected or ghosted, and a newly tracked application, pops up on
the Island and appears in the activity feed. Changes you make yourself don't pop up.

Each email is read once. The rules are keyword rules, so check the history (each change records the
email's subject) if something looks wrong, and fix the status by hand.

## Sources

| Source | Needs | Finds |
|---|---|---|
| Remotive | nothing | remote jobs open to the US, searched by your target titles |
| Greenhouse / Lever / Ashby | the board names you list | every opening at those companies |
| Adzuna | free `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` in `.env` (developer.adzuna.com) | any US job near your location |

| LinkedIn / Handshake / Indeed / Glassdoor / ZipRecruiter | job alerts on those sites, sent to your mailbox | the listings in those alert emails |

Without Adzuna or job alerts, local (non-remote) jobs come only from the company boards you watch.

## Privacy and limits

- Nothing is sent or submitted: Lumi never applies, replies to recruiters, or opens links in mail
  (alert links are only shown to you). The form filler types into a form you then check and submit.
- The resume text, the tracker, the matches and the kits stay in `data/tasks/jobs/` (gitignored).
  Searches send only your target titles, your location and the board names. A kit sends your resume
  text and that one posting to Claude, through your Claude Code sign-in.
- Kit downloads (`/api/jobs/kit/<id>/<file>`) are host only, need a login, and serve only the five
  kit file names.
- The web routes (`/api/jobs*`) are host only, need a login, and check CSRF on every change.
