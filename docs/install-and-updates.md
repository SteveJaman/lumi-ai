# Website, installers and self-updates

## The website

`site/` is published to GitHub Pages by `.github/workflows/pages.yml` on every push to `main`
that touches `site/**` (or by hand from the Actions tab):

    https://stevejaman.github.io/lumi-ai/

One-time setup: on GitHub, open the repo's **Settings > Pages** and set **Source** to
**GitHub Actions**. The first deploy then runs on the next push (or "Run workflow").

| Page | What it is |
|---|---|
| `site/index.html` + `site.css` | Project Lumi: what she does, screens from the app, privacy, install cards for Windows, iPhone, macOS and Linux. Reads the latest release from the GitHub API and shows the **Download LumiSetup.exe** button once a release carries it. |
| `site/patch-notes/` | Patch notes for every version, built from `docs/releases/` by `python scripts/build_patch_notes.py`. Write the release note there, give it its date, then build; never edit the page. `site/devlog/` only forwards old links. |
| `site/try/` | **Try Lumi**: a browser-only demo (it replaced the old Vercel `playground/`). The visitor picks her brain: a WebGPU model from `@mlc-ai/web-llm` that runs on their GPU, their own Ollama, or their own OpenAI-compatible API key (kept in their browser, sent only to that service). Her persona, mood tags (colour, halo, mood chip), browser speech out and, where the browser has it, speech in. No memory, tools or avatar rig. |

To test locally: serve `site/` (`python -m http.server -d site 5104`). Ollama only answers a
page whose origin it allows: `OLLAMA_ORIGINS="https://stevejaman.github.io"` for the live site
(localhost pages are allowed by default).

## Installing

| | How | Where Lumi goes |
|---|---|---|
| Windows | **LumiSetup.exe** from the latest release, or `irm https://stevejaman.github.io/lumi-ai/install.ps1 \| iex` | `%LOCALAPPDATA%\Lumi` |
| macOS, Linux | `curl -fsSL https://stevejaman.github.io/lumi-ai/install.sh \| bash` | `~/.local/share/lumi` |

All three end the same way: the newest release tag checked out (detached, which is what marks a
copy as "installed"), a `.venv` with `requirements.txt`, `LUMI_AUTO_UPDATE=1` in `.env`, Lumi
started at sign-in, Lumi started now, and her first-time setup page (`/setup`) opened. Running
any of them again repairs or refreshes an install.

### LumiSetup.exe (`installer/windows/`)

Inno Setup 6 script `LumiSetup.iss`, built by `.github/workflows/release.yml`:

1. Welcome ("Meet Lumi"), folder (default `%LOCALAPPDATA%\Lumi`), then choices: install Ollama
   (only offered when it's missing), start at sign-in, update automatically, desktop shortcut.
2. It runs `install.ps1` in a visible console with those choices as `LUMI_*` variables, so every
   step (and any winget prompt) shows. A failure says so and Setup can simply be run again.
3. Finish: "Open Lumi and finish setting her up" runs `scripts/lumi_open.py`.
4. A Start menu entry "Lumi" runs `lumi_open.py` too: it starts the watchdog if it isn't
   running (never a second one), waits for the web app and opens it.
5. Uninstall stops Lumi, removes start-at-sign-in, and asks before deleting her folder
   (memories, chats, settings); the default is to keep it.

Per-user, no admin rights. The installer's own files live in `%LOCALAPPDATA%\Lumi Setup`, so
the Lumi folder stays a clean git checkout. The exe isn't code-signed yet, so Windows
SmartScreen shows "Windows protected your PC" the first time (More info > Run anyway).

`installer/windows/make_art.py` regenerates the wizard pictures and `lumi.ico` from Lumi's art.

### Switches (both scripts)

| Variable | Effect |
|---|---|
| `LUMI_HOME` | install folder |
| `LUMI_YES=1` | install missing Git / Python (and on macOS/Linux, PortAudio and FFmpeg) without asking |
| `LUMI_OLLAMA=1` / `0` | install Ollama / skip it, without asking |
| `LUMI_STARTUP=0` | don't start at sign-in |
| `LUMI_AUTO_UPDATE=0` | don't take releases automatically |
| `LUMI_OPEN=0` | don't open the setup page at the end |
| `LUMI_REF=<commit>` | install that commit instead of the newest release (CI) |

### macOS and Linux

`install.sh` uses Homebrew (macOS) or apt / dnf / pacman for Git, Python 3.11, PortAudio
(PyAudio) and FFmpeg, asking first. Start at login (`scripts/install_lumi_service.py`):

- macOS: a launchd agent, `~/Library/LaunchAgents/ai.lumi.service.plist`
- Linux: a systemd user unit, `~/.config/systemd/user/lumi.service`, or without systemd,
  `~/.config/autostart/lumi.desktop`; plus a "Lumi" app-menu entry

`requirements.txt` (UTF-8 now) marks the Windows-only packages with `sys_platform == "win32"`,
and Windows-only code (desktop automation, media sessions, clipboard and notification mirrors,
window tracking) is imported inside the functions that use it, so Lumi's core starts on every
OS. Those features aren't available on macOS or Linux yet; see `docs/cross-platform-plan.md`.
`lumi_platform/` decides: one adapter per OS says what the device can do, start-up prints one
`PLATFORM:` line naming what is off, and the Connections card lists the same lines.
`pyproject.toml` has the same packages as install profiles (core, `voice`, `discord`, `avatar`,
`desktop`, `gpu-cuda`, `dev`, `all`); the installers and the updater still use
`requirements.txt`, and `tests/test_pyproject.py` keeps the two in step.

`.github/workflows/platforms.yml` installs each commit that changes the installers or the
requirements on Ubuntu, macOS and Windows the way a new user would, starts Lumi, and checks
her web app answers.

## Publishing a release

Run the full suite first, then:

    python scripts/release.py 0.11.0 -m "What changed, in a sentence or two" --push

It bumps `LUMI_VERSION` in `constants.py`, commits "Release v0.11.0" on `main`, makes the
annotated tag `v0.11.0` with the notes, and pushes both. Without `--push` nothing leaves the PC.

The tag starts `release.yml`: it builds `LumiSetup.exe` and publishes a GitHub release (notes
from the tag) with `LumiSetup.exe`, `install.ps1` and `install.sh`. The website's download
button points at `releases/latest/download/LumiSetup.exe`.

Plain pushes to `main` don't reach installed copies: a release is the "this is a real update"
signal. Cut one whenever main has changes worth shipping.

## How a copy updates itself (`modules/updater.py`)

Started from `modules/activity_wiring.py`, on every OS. A few minutes after start, then every
6 hours:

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
