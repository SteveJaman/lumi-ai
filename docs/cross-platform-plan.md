# Plan: Lumi on (almost) every device

Status: step 1 started. Built so far:
- `install.sh` / `install.ps1`, start at sign-in on all three OSes (Run key, launchd, systemd)
  and Lite Mode for small devices (`docs/install-and-updates.md`, `docs/lite-mode.md`).
- `requirements.txt` and `requirements.lock.txt` are UTF-8, with Windows-only packages marked.
- `pyproject.toml` with the install profiles of section 2 (no per-platform uv locks yet).
- `lumi_platform/`, the first capability layer of section 1: adapters for Windows, macOS and
  Linux; desktop tools, the mute hotkey, the clipboard and notification watchers and the
  phone relay's idle time ask it first; one `PLATFORM:` line at start-up and on the
  Connections card. It is `lumi_platform`, not `platform`, because a top-level `platform`
  package would hide Python's own `platform` module.
- A core-only install (`pip install -e .`) starts on Linux: Discord, VTube Studio and the mic
  are switched off with one `FEATURES:` line instead of an ImportError.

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

Lumi is built for exactly one machine: Windows x64 with an NVIDIA GPU.
- `requirements.lock.txt` pins `torch==2.5.1+cu121` (CUDA only), `pywin32`, `pywinauto`, `pycaw`
  and `keyboard` (Windows hooks).
- Both requirements files were UTF-16, which pip and most tools don't read (fixed).
- Windows-only modules are imported at start-up:
  - `vtubeStudio` hotkeys
  - `windows_agent`
  - `system_status` (registry)
  - `notification_mirror`
  - the clipboard watcher
  - `console_input` (msvcrt)
- Autostart is Task Scheduler only (`install_lumi_service.py`).
- The phone app is the web app over Tailscale, which only works while this PC is on.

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
