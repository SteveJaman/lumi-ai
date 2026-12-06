# Install website and self-updates

## The website

`site/` is published to GitHub Pages by `.github/workflows/pages.yml` on every push to `main`
that touches `site/**` (or by hand from the Actions tab):

    https://stevejaman.github.io/lumi-ai/

One-time setup: on GitHub, open the repo's **Settings > Pages** and set **Source** to
**GitHub Actions**. The first deploy then runs on the next push (or "Run workflow").

The page detects the visitor's OS and shows:

- **Windows:** `irm https://stevejaman.github.io/lumi-ai/install.ps1 | iex`
- **iPhone:** Tailscale + Add to Home Screen (the phone app is the web app of the user's own PC)
- **macOS / Linux:** "coming next", plus the run-from-source steps

It reads the latest release from the GitHub tags API.

## What `install.ps1` does

1. Installs into `%LOCALAPPDATA%\Lumi` (or `$env:LUMI_HOME`).
2. Asks before installing Git or Python 3.11 with winget.
3. Clones the repo and checks out the newest `vX.Y.Z` tag (or a detached `origin/main` before the
   first release). Detached is what marks a copy as "installed".
4. Creates `.venv` and installs `requirements.txt`.
5. Adds `LUMI_AUTO_UPDATE=1` to `.env`.
6. Offers Ollama.
7. Registers the watchdog at sign-in (`scripts/install_lumi_service.py`), starts it and opens
   `http://127.0.0.1:5000/setup`.

Running it again repairs or refreshes an install.

## Publishing a release

Run the full suite first, then:

    python scripts/release.py 0.11.0 -m "What changed, in a sentence or two" --push

It bumps `LUMI_VERSION` in `constants.py`, commits "Release v0.11.0" on `main`, makes the
annotated tag `v0.11.0` with the notes, and pushes both. Without `--push` nothing leaves the PC.

## How a copy updates itself (`modules/updater.py`)

Started from `modules/activity_wiring.py`. A few minutes after start, then every 6 hours:

1. `git fetch --tags`; the newest `vX.Y.Z` above `LUMI_VERSION` is the candidate.
2. It acts only when **all** hold: `LUMI_AUTO_UPDATE=1`, running under the watchdog
   (`LUMI_SERVICE=1`), and HEAD is detached (on a tag). A development checkout on a branch,
   like this repo on `main`, only gets a one-time "Lumi X is out" notice.
3. It waits for idle: no message for 10 minutes, not thinking or speaking, no agent run
   (re-checked every 5 minutes).
4. `git checkout <tag>`; if `requirements.txt` changed, `pip install -r`. A failed install
   checks the old version back out and posts "Update didn't install".
5. It records the update in `data/tasks/update_state.json` and sets `signals.terminate`;
   the watchdog starts the new version, which posts "Updated to X" with the release notes.

Turn it off on a copy by removing `LUMI_AUTO_UPDATE=1` from `.env`.
