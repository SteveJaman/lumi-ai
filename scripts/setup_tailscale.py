"""
Reach Lumi from your phone and other devices over your private Tailscale network.

    python scripts/setup_tailscale.py            show the address and what's set up
    python scripts/setup_tailscale.py --on       serve Lumi at https://<this-pc>.<tailnet>.ts.net
    python scripts/setup_tailscale.py --off      stop serving it
    python scripts/setup_tailscale.py --on --dry-run   print what would change

--on runs `tailscale serve --bg --https=443 http://127.0.0.1:5080` and adds the address to
LUMI_PUBLIC_ORIGINS in .env. Port 5080 is Lumi's remote tier: your Lumi login is required and
only the remote-safe parts of the app answer there. Tailscale Serve stays inside your tailnet
(only devices signed in to your Tailscale account can connect; nothing is public). It needs
"HTTPS Certificates" turned on once in the Tailscale admin console (DNS page).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from typing import List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(ROOT, ".env")
REMOTE_PORT = 5080
KEY = "LUMI_PUBLIC_ORIGINS"


def tailscale_exe() -> Optional[str]:
    found = shutil.which("tailscale")
    if found:
        return found
    guess = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tailscale", "tailscale.exe")
    return guess if os.path.isfile(guess) else None


def origin_from_status(status: dict) -> Optional[str]:
    """https://<name>.<tailnet>.ts.net for this machine, from `tailscale status --json`."""
    name = ((status or {}).get("Self") or {}).get("DNSName") or ""
    name = name.rstrip(".").lower()
    if not name.endswith(".ts.net") or any(c in name for c in "/:@ "):
        return None
    return f"https://{name}"


def merge_origins(env_text: str, origin: str, add: bool = True) -> str:
    """.env text with origin added to (or removed from) LUMI_PUBLIC_ORIGINS; other lines unchanged."""
    lines = env_text.splitlines()
    for i, line in enumerate(lines):
        if line.strip().startswith(KEY + "="):
            values = [v.strip() for v in line.split("=", 1)[1].strip().strip('"\'').split(",") if v.strip()]
            values = [v for v in values if v.rstrip("/") != origin]
            if add:
                values.append(origin)
            lines[i] = f"{KEY}={','.join(values)}"
            break
    else:
        if add:
            lines += ["", "# Tailscale address for the phone app (scripts/setup_tailscale.py)", f"{KEY}={origin}"]
    out = "\n".join(lines)
    return out + "\n" if env_text.endswith("\n") or not env_text else out


def serve_command(exe: str, on: bool) -> List[str]:
    if on:
        return [exe, "serve", "--bg", "--https=443", f"http://127.0.0.1:{REMOTE_PORT}"]
    return [exe, "serve", "--https=443", "off"]


def run_serve(cmd: List[str], wait: float = 20.0):
    """(exit code, output). `tailscale serve` waits forever when Serve still has to be turned on
    in the account, printing a link first, so it gets a time limit and its output is kept."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        out, _ = proc.communicate(timeout=wait)
        return proc.returncode, (out or "").strip()
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        return 124, (out or "").strip()


def status(exe: str) -> dict:
    r = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise SystemExit(f"Tailscale isn't running or signed in: {(r.stderr or r.stdout).strip()[:200]}")
    return json.loads(r.stdout)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Serve Lumi over your Tailscale network.")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--on", action="store_true")
    g.add_argument("--off", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    exe = tailscale_exe()
    if not exe:
        print("Tailscale isn't installed: https://tailscale.com/download")
        return 1
    st = status(exe)
    origin = origin_from_status(st)
    if not origin:
        print("Couldn't find this PC's ts.net name; turn on MagicDNS in the Tailscale admin console.")
        return 1
    try:
        env_text = open(ENV_PATH, encoding="utf-8").read()
    except OSError:
        env_text = ""
    if not (args.on or args.off):
        listed = origin in env_text
        print(f"Lumi's Tailscale address: {origin}\n  in {KEY}: {'yes' if listed else 'no'}")
        print(f"  other devices on your tailnet: {len(st.get('Peer') or {})}")
        r = subprocess.run([exe, "serve", "status"], capture_output=True, text=True, timeout=20)
        print("  tailscale serve:", (r.stdout or r.stderr).strip() or "nothing served")
        return 0
    cmd = serve_command(exe, args.on)
    new_env = merge_origins(env_text, origin, add=args.on)
    if args.dry_run:
        print(subprocess.list2cmdline(cmd))
        print(f".env {KEY} -> " + next((l for l in new_env.splitlines() if l.startswith(KEY + "=")), "(removed)"))
        return 0
    code, out = run_serve(cmd)
    if "not enabled" in out.lower() or "to enable" in out.lower():
        link = next((w for w in out.split() if w.startswith("https://login.tailscale.com/")), "")
        print("Tailscale Serve isn't turned on for your tailnet yet (a one-time switch in your account).\n"
              f"Open this link, approve it, then run this script again:\n  {link or out}")
        return 2
    if code != 0:
        print(out)
        if "cert" in out.lower() or "https" in out.lower():
            print("\nTurn on HTTPS Certificates: https://login.tailscale.com/admin/dns, then run this again.")
        return code
    tmp = ENV_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(new_env)
    os.replace(tmp, ENV_PATH)
    print(out)
    if args.on:
        print(f"\nLumi is at {origin} for devices signed in to your Tailscale.\n"
              "On the iPhone: install Tailscale from the App Store and sign in with the same account,\n"
              f"open {origin} in Safari, log in, then Share > Add to Home Screen.")
    else:
        print("Stopped serving Lumi on Tailscale.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
