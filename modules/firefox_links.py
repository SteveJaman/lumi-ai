"""
Opens YouTube and Twitch pages, and their sign-ins, in your own Firefox: the window and profile you use every day,
so you're already signed in there. Lumi starts Firefox with an address and nothing more: she reads no cookies,
passwords or tabs. Without Firefox (or with LUMI_LINKS_FIREFOX=0) the page opens them in its own browser as before.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from typing import Optional

PAGES = ("www.youtube.com", "www.twitch.tv", "clips.twitch.tv", "dev.twitch.tv")     # what the web page may ask for
SIGN_IN = "accounts.google.com"                                                       # only an address Lumi made


def find() -> Optional[str]:
    if os.environ.get("LUMI_LINKS_FIREFOX", "1").strip() == "0":
        return None
    for base in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        path = os.path.join(os.environ.get(base) or "", "Mozilla Firefox", "firefox.exe")
        if os.environ.get(base) and os.path.isfile(path):
            return path
    return shutil.which("firefox")


def open_url(url: str, sign_in: bool = False) -> bool:
    """True when Firefox was asked to open it, in a new tab of the window you have open."""
    m = re.fullmatch(r"https://([a-z.]+)/[!-~]*", str(url or ""))
    if not m or m.group(1) not in ((SIGN_IN,) if sign_in else PAGES) or '"' in url:
        return False
    exe = find()
    if exe is None:
        return False
    try:
        subprocess.Popen([exe, "-new-tab", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True
