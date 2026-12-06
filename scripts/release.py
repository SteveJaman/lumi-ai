"""
Publish a Lumi release: installed copies (from the website) pick it up and update themselves.

    python scripts/release.py 0.11.0 -m "Bratty face, Holodex card"          prepare it locally
    python scripts/release.py 0.11.0 -m "..." --push                         and publish it

It bumps LUMI_VERSION in constants.py, commits that on main ("Release v0.11.0"), and makes an
annotated tag v0.11.0 whose message is the release notes (shown in Lumi's "Updated to ..."
notice). --push sends main and the tag to origin; without it nothing leaves this PC, and
`git tag -d v0.11.0 && git reset --soft HEAD~1` undoes it.

Rules it checks: on main, the version is higher than the current one, and constants.py has no
other uncommitted edits. Run the full test suite before releasing.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "modules"))
CONSTANTS = os.path.join(ROOT, "constants.py")
_LINE = re.compile(r'^LUMI_VERSION = "([^"]+)"', re.M)


def parse(v: str):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", v.strip())
    return tuple(int(x) for x in m.groups()) if m else None


def bump_text(text: str, new: str) -> str:
    if not _LINE.search(text):
        raise ValueError("LUMI_VERSION line not found in constants.py")
    return _LINE.sub(f'LUMI_VERSION = "{new}"', text, count=1)


def git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Publish a Lumi release.")
    ap.add_argument("version", help="new version, e.g. 0.11.0")
    ap.add_argument("-m", "--notes", required=True, help="release notes (what changed)")
    ap.add_argument("--push", action="store_true", help="push main and the tag to origin")
    args = ap.parse_args(argv)
    new = args.version.lstrip("v")
    raw = open(CONSTANTS, encoding="utf-8", newline="").read()
    cur = _LINE.search(raw).group(1)
    if not parse(new) or parse(new) <= parse(cur):
        raise SystemExit(f"{new} must be a version like 1.2.3 and higher than the current {cur}.")
    if git("rev-parse", "--abbrev-ref", "HEAD") != "main":
        raise SystemExit("Release from main.")
    if git("status", "--porcelain", "--", "constants.py"):
        raise SystemExit("constants.py has uncommitted edits; commit or stash them first.")
    if f"v{new}" in git("tag", "-l", f"v{new}").split():
        raise SystemExit(f"v{new} already exists.")
    open(CONSTANTS, "w", encoding="utf-8", newline="").write(bump_text(raw, new))
    git("add", "constants.py")
    git("commit", "-q", "-m", f"Release v{new}\n\n{args.notes}")
    git("tag", "-a", f"v{new}", "-m", args.notes)
    print(f"Made v{new} ({cur} -> {new}).")
    if args.push:
        git("push", "-q", "origin", "main")
        git("push", "-q", "origin", f"v{new}")
        print("Pushed: installed copies will update when they're next idle (they check every 6 hours).")
    else:
        print(f"Not pushed. Publish with: git push origin main v{new}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
