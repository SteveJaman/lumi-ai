"""The shared secret for bot.js's control API (sdk/examples/minecraft/control_auth.js).

bot.js can run JavaScript in the Minecraft bot, so its control API (127.0.0.1:BOT_PORT) answers
only requests that carry `X-Lumi-Token: <MC_API_TOKEN>`. The token lives in Lumi's `.env`: made
on first use with `secrets.token_urlsafe` and kept from then on. It's passed to bot.js in its
environment and sent by every Lumi caller (`headers()`); it's never printed or logged.
"""

from __future__ import annotations

import os
import re
import secrets
import threading
from typing import Dict, Optional

BOT_PORT = int(os.environ.get("BOT_CONTROL_PORT", "5058") or 5058)   # Lumi's Event API has 5057
BOT_API = os.environ.get("BOT_API", f"http://127.0.0.1:{BOT_PORT}")
HEADER = "X-Lumi-Token"
_lock = threading.Lock()


def _env_path() -> str:
    from constants import WORKSPACE_ROOT
    return os.path.join(WORKSPACE_ROOT, ".env")


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^\s*MC_API_TOKEN\s*=\s*(.*?)\s*$", line)
                if m:
                    return m.group(1).strip('"').strip("'")
    except OSError:
        pass
    return ""


def token(env_path: Optional[str] = None) -> str:
    """MC_API_TOKEN: the environment's, else .env's, else a new one saved to .env."""
    have = (os.environ.get("MC_API_TOKEN") or "").strip()
    if have:
        return have
    path = env_path or _env_path()
    with _lock:
        have = _read(path)
        if not have:
            have = secrets.token_urlsafe(32)
            try:
                text = ""
                if os.path.exists(path):
                    with open(path, encoding="utf-8", newline="") as f:
                        text = f.read()
                eol = "\r\n" if "\r\n" in text else "\n"
                if text and not text.endswith(("\n", "\r")):
                    text += eol
                text += f"# bot.js control API secret (modules/mc_token.py); made by Lumi{eol}MC_API_TOKEN={have}{eol}"
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8", newline="") as f:
                    f.write(text)
                os.replace(tmp, path)
            except OSError:
                pass                          # still usable for this run, passed to bot.js below
        os.environ["MC_API_TOKEN"] = have
    return have


def headers(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Headers for a call to bot.js's control API."""
    out = {HEADER: token()}
    if extra:
        out.update(extra)
    return out
