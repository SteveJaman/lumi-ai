# Plan: Lumi on (almost) every device

Status: step 1 started. Installers, start at sign-in on all three desktop OSes, self-updates
and Lite Mode shipped in v1.0.0 and v1.0.1; the first capability layer (`lumi_platform/`) and
install profiles (`pyproject.toml`) came after v1.1.2. Memory sync and native apps are still
plans. Details in "Where Lumi stands today" (updated 2026-12-17).

## Goal

One Lumi that installs and runs properly on the devices you use, and on other people's setups
too:
- **Surface Pro 11:** Windows 11 on ARM (Snapdragon X), no NVIDIA GPU, but an NPU
- **iPhone 13:** iOS; can't run Python, and too old for Apple Intelligence
- **This desktop:** Windows x64 with an RTX 2080 Ti
- **Others:** Macs (Apple Silicon), Linux PCs (x64 and ARM, Raspberry Pi included), Android

Each device gets as much of Lumi as its hardware allows, and they all share the same memories.
"Professional" here means installers, a settings screen instead of editing `.env`, secrets in the
OS keychain, tests on every platform, and versioned releases.

## Where Lumi stands today

As of v1.1.2 (2026-12-15). Lumi is still built and tuned on one machine (Windows x64 with an
NVIDIA GPU), but she now installs and starts on macOS and Linux too.

**Shipped** (details in [install-and-updates.md](install-and-updates.md) and
[lite-mode.md](lite-mode.md)):
- **Installers.** `LumiSetup.exe` (Inno Setup, built by `release.yml` on each `vX.Y.Z` tag;
  not code-signed yet, so SmartScreen warns), `install.ps1` for Windows and `install.sh` for
  macOS and Linux. Each ends with Lumi running and her first-run setup page (`/setup`) open.
- **Start at sign-in on every desktop OS, no admin or root.** Windows uses the account's Run
  list (HKCU), not Task Scheduler; macOS a launchd agent; Linux a systemd user unit, or an
  autostart entry without systemd (`scripts/install_lumi_service.py`).
- **Versioned releases and self-updates.** `scripts/release.py` tags, `CHANGELOG.md` and
  `RELEASE_NOTES_v*.md` describe each release, and installed copies check for a newer tag every
  6 hours, update when idle, roll back if reinstalling packages fails, and restart
  (`modules/updater.py`).
- **Lite Mode** for small devices: under 6 GB of VRAM, a Raspberry Pi (`LUMI_ENV=pi`), or an
  ARM machine with no NVIDIA GPU. One small model for everything, Piper as the voice when it's
  installed, no VTube Studio, sqlite-vec vectors when installed. This is a first version of
  "a brain that fits each device" (section 3), chosen from the hardware rather than by a
  first-run question. A Windows ARM64 machine like the Surface would land in it too, but
  that hasn't been tried.
- **Install check in CI.** `.github/workflows/platforms.yml` installs each release the way a new
  user would on Ubuntu, macOS and Windows x64 and checks that the web app answers.
- **Website.** GitHub Pages serves the landing page, the install scripts and the
  browser-only "Try Lumi" demo (`site/`).

**Since v1.1.2 (on `main`, not released yet):**
- **A first capability layer.** `lumi_platform/` (named so it doesn't hide Python's own
  `platform` module) has one adapter per OS. Desktop tools, the mute hotkey, the clipboard and
  notification watchers and the phone relay's idle time ask it first; start-up prints one
  `PLATFORM:` line naming what is off, and the Connections card lists the same.
- **Install profiles.** `pyproject.toml` has the core plus `voice`, `discord`, `avatar`,
  `desktop`, `gpu-cuda`, `dev` and `all` extras. A core-only install (`pip install -e .`) starts
  on Linux, with Discord, VTube Studio and the mic switched off in one `FEATURES:` line.
  The installers and the updater still use `requirements.txt`; `tests/test_pyproject.py` keeps
  the two in step.
- **UTF-8 requirements.** Both requirements files are UTF-8, with Windows-only packages
  marked `sys_platform == "win32"`.

**Partly there:**
- The lock file still pins `torch==2.5.1+cu121`, so it only fits a CUDA machine, and there are
  no per-platform uv locks yet.
- The capability layer knows what each OS lacks, but on macOS and Linux it mostly reports
  features as off: hotkeys, window automation, notifications, clipboard and media controls
  have no Mac or Linux adapter yet (screenshots, idle time and start at sign-in do). Audio and
  secrets aren't in it.
- The phone is still the Home Screen web app over Tailscale, which only works while the PC is on.

**Not built yet:** macOS and Linux versions of the desktop features (section 1), the
first-run hardware question and borrowed brains (section 3), memory sync between devices
(section 4), a native iPhone app (section 5), signed macOS/Windows builds, Windows ARM64 builds
and OS-keychain secrets (they're still in `.env`) (section 6), and running the test suite in CI on
every platform (section 7: CI checks the install, not the tests). The one Windows-only test
failure is still open.

## 1. Split the core from the platform

Lumi's core is already plain Python:
- chat (`prompter.py`)
- the agent harness
- memory
- most tools
- the web app

Everything that touches the OS moves behind a **capability layer**: a `platform/` package with one
adapter per OS (windows, macos, linux) for:

| Capability | Windows | macOS | Linux |
|---|---|---|---|
| Mic / speaker | WASAPI (today) | CoreAudio | PulseAudio / PipeWire |
| Global hotkeys | `keyboard` | Quartz event tap | evdev / X11 |
| Screen capture | `mss` | `mss` | `mss` |
| Window automation | UI Automation (pywinauto) | Accessibility API | AT-SPI (limited) |
| Notifications, clipboard | WinRT / ctypes | NSUserNotification / pbpaste | notify-send / wl-clipboard |
| Camera/mic in use, battery | registry / WMI | IOKit | /sys, PipeWire |
| Start at login | Task Scheduler | launchd agent | systemd user unit |
| Secrets | Credential Manager | Keychain | Secret Service |

Every feature declares what it needs. When a device doesn't have it, the feature switches off
cleanly with one line on the Connections card ("Desktop tools: not available on macOS yet")
instead of crashing at start-up. The agent only sees the tools that work on that device.

## 2. Install profiles instead of one requirements file

Move to a `pyproject.toml` (UTF-8) with optional extras and platform markers, and one lock file
per platform (uv):
- `lumi[core]`: chat, memory, web app, harness. Runs anywhere Python 3.11+ runs.
- `lumi[voice]`: speech-to-text (faster-whisper) and text-to-speech.
- `lumi[avatar]`: VTube Studio.
- `lumi[desktop]`: window automation and hotkeys, per OS.
- `lumi[gpu-cuda]`, `lumi[gpu-directml]`, `lumi[npu-qnn]`: the right accelerator per device.
- `lumi[discord]`, `lumi[games]`: the extras.

## 3. A brain that fits each device

At first run Lumi checks the hardware and suggests a model setup, saved in `LUMI.md ## Model`
for that device:

| Device | Suggested brain |
|---|---|
| Desktop, RTX 2080 Ti | Ollama 14B on the GPU (today) |
| Surface Pro 11 (Snapdragon X, 16 GB) | Ollama for Windows ARM64 with a 3B–8B model on the CPU; later the NPU through ONNX Runtime (QNN) |
| Mac, Apple Silicon | Ollama / MLX with 8B–14B |
| Small Linux box / Pi | a 1.5B–3B local model, or borrow a brain |
| iPhone 13 | none on the phone: borrow a brain |

**Borrowing a brain:** a device can use another of your Lumi devices' models over Tailscale
("the desktop is on, use its GPU"), or a cloud model (already supported: Claude, OpenAI, Gemini,
OpenRouter). The model chain tries them in order and skips any that are offline in seconds.

## 4. One memory across devices, with no server

With no always-on server, the devices sync with each other. Each device writes what it learns
to an **append-only, encrypted log of its own** (memories, profile changes, mood, tasks) in a
folder you already sync, like OneDrive or iCloud Drive.
- Each device reads the others' logs and rebuilds its own local memory index (ChromaDB).
- Logs only ever add entries and each device writes only its own, so there are no sync conflicts.
- Learning (summaries, merging duplicate memories, your profile) runs on whichever device has a
  good model and writes its results to the log like anything else.

Devices that are online at the same time can also sync directly over Tailscale, so it's faster
than waiting for OneDrive.

## 5. The iPhone

- **Now:** the Home Screen web app (`docs/always-on-and-phone.md`). It talks to whichever of your
  Lumi devices is online over Tailscale.
- **Next:** a native SwiftUI app for your own iPhone (installed from Xcode or TestFlight; not an
  App Store release). Compared with the web app it adds:
  - real push notifications for approvals and "she finished"
  - Siri Shortcuts ("Hey Siri, ask Lumi …")
  - voice in the background
  - reading the memory log from iCloud/OneDrive, and a cloud brain, so it works when no PC
    is on
  An iPhone 13 can run a ~1B model on the device, but answers would be weak, so a borrowed or
  cloud brain stays the default.
- **Android:** the same web app first, and a native app only if you need one.

## 6. Installers and updates

| Platform | Package |
|---|---|
| Windows x64 + ARM64 | an installer (Briefcase or PyInstaller, then MSIX/winget), with x64 and ARM64 builds |
| macOS | a signed, notarized `.app` in a `.dmg` |
| Linux | AppImage or `.deb`, plus a Docker image for servers and Pis |
| iPhone | Xcode / TestFlight build of the native app |

A first-run setup screen covers:
- your account
- which model to use
- where memories sync
- which features to turn on

Secrets (API keys, tokens) go to the OS keychain, not `.env`. Updates check GitHub Releases
and install with one click.

## 7. Quality bar

- **CI:** GitHub Actions runs the test suite on Windows x64, Windows ARM64, macOS (Apple
  Silicon), Ubuntu x64 and Ubuntu ARM64 on every push. Tests that need one OS are marked and
  skipped elsewhere. The one known Windows failure gets fixed.
- **Releases:** version numbers, a changelog, and signed builds.
- **Docs:** an install guide per platform, and a page of what works where.

## Order of work

1. **Capability layer and install profiles.** The biggest step, and everything else needs it.
   Its own branch, with the full suite green on Windows before it merges.
2. **Surface Pro 11.** Native ARM64 Python, Ollama ARM64, voice, and a model profile; the first
   new device.
3. **Memory sync.** The per-device logs over OneDrive, and Tailscale sync.
4. **CI matrix**, then macOS and Linux adapters.
5. **First-run setup screen, keychain secrets, installers, updates.**
6. **Native iPhone app.**

## Questions to settle first

1. **Memory sync:** OneDrive (you already use it, works on Windows, Mac and iPhone) or iCloud?
2. **iPhone:** stay with the Home Screen web app for now, or start the native app early?
3. **After the Surface,** which platform matters most: macOS, Linux, or Android?
