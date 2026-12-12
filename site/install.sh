#!/usr/bin/env bash
# Lumi installer for macOS and Linux.
#   curl -fsSL https://stevejaman.github.io/lumi-ai/install.sh | bash
# Installs Lumi into ~/.local/share/lumi (or $LUMI_HOME) on the newest release, with its own
# Python environment; starts her at login and turns on self-updates. Asks before installing
# packages (Homebrew on macOS; apt, dnf or pacman on Linux). Run it again to repair an install.
#
# Same switches as install.ps1:  LUMI_YES=1  LUMI_OLLAMA=1|0  LUMI_STARTUP=0  LUMI_AUTO_UPDATE=0  LUMI_OPEN=0
# (and LUMI_REF=<commit> to install that commit instead of the newest release; CI uses it)
set -euo pipefail

REPO="https://github.com/SteveJaman/lumi-ai.git"
DIR="${LUMI_HOME:-$HOME/.local/share/lumi}"
OS="$(uname -s)"

say()  { printf '  \033[36m%s\033[0m\n' "$*"; }
die()  { printf '  \033[31m%s\033[0m\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }
off()  { [ "${!1:-}" = "0" ]; }
ask() {
  if [ "${LUMI_YES:-}" = "1" ]; then say "$1 yes"; return 0; fi
  local a; read -r -p "  $1 [Y/n] " a </dev/tty || a=""
  case "$a" in n|N|no|No) return 1 ;; *) return 0 ;; esac
}
sudo_() { if [ "$(id -u)" = "0" ]; then "$@"; else sudo "$@"; fi; }

pkg_install() {   # pkg_install "<what>" brew-names apt-names dnf-names pacman-names
  local what="$1" brew="$2" apt="$3" dnf="$4" pac="$5"
  ask "Install $what?" || die "$what is needed. Install it, then run this again."
  if [ "$OS" = "Darwin" ]; then
    have brew || die "Homebrew is needed to install $what: see https://brew.sh, then run this again."
    brew install $brew
  elif have apt-get; then sudo_ apt-get update -qq && sudo_ apt-get install -y $apt
  elif have dnf; then sudo_ dnf install -y $dnf
  elif have pacman; then sudo_ pacman -S --needed --noconfirm $pac
  else die "Install $what with your package manager, then run this again."
  fi
}

printf '\n  \033[35mLumi installer\033[0m\n'
say "Folder: $DIR"

have git || pkg_install "Git" git git git git

PY=""
for c in python3.11 python3.12 python3; do
  if have "$c" && "$c" -c 'import sys; sys.exit(0 if sys.version_info[:2] in ((3,11),(3,12)) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  pkg_install "Python 3.11" python@3.11 "python3.11 python3.11-venv" python3.11 python
  for c in python3.11 python3; do have "$c" && PY="$c" && break; done
fi
[ -n "$PY" ] || die "Python 3.11 wasn't found after installing it."

# PortAudio (microphone and speaker) and FFmpeg (Discord voice): native libraries pip can't install.
if [ "$OS" = "Darwin" ]; then
  { brew list portaudio >/dev/null 2>&1 && have ffmpeg; } || pkg_install "PortAudio and FFmpeg" "portaudio ffmpeg" "" "" ""
elif ! { have ffmpeg && { [ -e /usr/include/portaudio.h ] || ldconfig -p 2>/dev/null | grep -q libportaudio; }; }; then
  pkg_install "PortAudio and FFmpeg" "" "portaudio19-dev ffmpeg python3-dev build-essential" "portaudio-devel ffmpeg-free python3-devel gcc" "portaudio ffmpeg base-devel"
fi

if [ -d "$DIR/.git" ]; then
  say "Updating the existing install"
  git -C "$DIR" fetch --tags --force --quiet origin
else
  say "Downloading Lumi"
  mkdir -p "$(dirname "$DIR")"
  git clone --quiet "$REPO" "$DIR"
fi

TAG="$(git -C "$DIR" tag -l 'v*' --sort=-v:refname | head -n 1)"
if [ -n "${LUMI_REF:-}" ]; then say "Using $LUMI_REF (LUMI_REF)"; git -C "$DIR" checkout --quiet --detach "$LUMI_REF"
elif [ -n "$TAG" ]; then say "Using release $TAG"; git -C "$DIR" checkout --quiet "$TAG"
else say "No release yet: using the latest main"; git -C "$DIR" checkout --quiet --detach origin/main
fi

VPY="$DIR/.venv/bin/python"
if [ ! -x "$VPY" ]; then
  say "Making Lumi's Python environment"
  "$PY" -m venv "$DIR/.venv"
fi
say "Installing Lumi's packages (this takes a while the first time)"
"$VPY" -m pip install --upgrade pip -q
"$VPY" -m pip install -r "$DIR/requirements.txt" -q || die "Installing packages failed; see the messages above."

touch "$DIR/.env"
if off LUMI_AUTO_UPDATE; then
  # Chosen off (also on a re-run): drop the line an earlier install added.
  grep -v -e '^LUMI_AUTO_UPDATE=' -e '^# Installed from the website: take releases' "$DIR/.env" > "$DIR/.env.tmp" || true
  mv "$DIR/.env.tmp" "$DIR/.env"
elif ! grep -q '^LUMI_AUTO_UPDATE=' "$DIR/.env"; then
  printf '\n# Installed from the website: take releases automatically when idle\nLUMI_AUTO_UPDATE=1\n' >> "$DIR/.env"
fi

if ! have ollama; then
  if off LUMI_OLLAMA; then
    say "Skipped Ollama: pick a cloud model in Lumi's setup, or install Ollama later."
  elif [ "${LUMI_OLLAMA:-}" = "1" ] || ask "Lumi thinks with local models through Ollama. Install Ollama now?"; then
    if [ "$OS" = "Darwin" ]; then brew install ollama && (brew services start ollama || true)
    else curl -fsSL https://ollama.com/install.sh | sh
    fi
  else
    say "Skipped Ollama: pick a cloud model in Lumi's setup instead."
  fi
fi

if off LUMI_STARTUP; then
  "$VPY" "$DIR/scripts/install_lumi_service.py" --remove >/dev/null || true
  say "Not starting at login (start her with: $VPY $DIR/scripts/lumi_open.py)"
else
  say "Starting Lumi at login"
  "$VPY" "$DIR/scripts/install_lumi_service.py"
fi

# An app-menu entry on Linux desktops
if [ "$OS" != "Darwin" ] && [ -d "$HOME/.local/share" ]; then
  mkdir -p "$HOME/.local/share/applications"
  cat > "$HOME/.local/share/applications/lumi.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Lumi
Comment=Your AI companion
Exec="$VPY" "$DIR/scripts/lumi_open.py"
Icon=$DIR/web/icons/icon-512.png
Terminal=false
Categories=Utility;
EOF
fi

say "Starting Lumi now (the first start takes a minute or two)"
"$VPY" "$DIR/scripts/lumi_open.py" --no-browser

printf '\n  \033[32mLumi is installed. Open http://127.0.0.1:5000 to finish setup.\033[0m\n'
printf '  She updates herself when a new release comes out. Log: %s/data/tasks/service.log\n\n' "$DIR"
if ! off LUMI_OPEN; then
  if [ "$OS" = "Darwin" ]; then open "http://127.0.0.1:5000/setup" || true
  elif have xdg-open; then xdg-open "http://127.0.0.1:5000/setup" >/dev/null 2>&1 || true
  fi
fi
