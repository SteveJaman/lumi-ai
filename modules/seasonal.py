"""One seasonal greeting, at most, in the web chat (docs/seasonal-experiences.md).

The web app sends the id of the event it is showing ("christmas") with your message, never your settings or a birthday.
`offer` checks it against the bundled calendar, today's date and what you're doing; `note` gives the next casual reply one
optional line about it, in the turn's own notes (her prompt is untouched); `delivered` remembers that you had it, so neither
sister brings the same occurrence up again, in any tab. No model calls. LUMI_SEASONAL=0 turns it off (off in tests).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import date
from typing import Any, Dict, Optional

from constants import DATA_ROOT

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(ROOT, "web", "art", "seasonal")
PATH = os.path.join(DATA_ROOT, "tasks", "seasonal_greetings.json")
OFFER_S = 120                    # an offer belongs to the message it came with
_ID = re.compile(r"[a-z][a-z0-9-]{0,39}")

# Not the moment: something is wrong, or it's a job. When in doubt, no greeting; the next message is as good.
_NOT_NOW = re.compile(
    r"\b(?:die[ds]?|dying|death|dead|funeral|passed away|grief|griev\w+|suicid\w+|kill (?:me|myself)|self[- ]harm|hurt(?:ing)? myself"
    r"|cancer|hospital|surgery|sick|illness|diagnos\w+|miscarr\w+|abus\w+|assault\w*|rape\w*|depress\w+|anxi\w+|panic\w*|lonely|alone"
    r"|cry(?:ing)?|crie[ds]|sad|upset|heartbroken|broke up|break ?up|divorc\w+|fired|laid off|evict\w+|emergency|scared|afraid"
    r"|errors?|exceptions?|tracebacks?|crash\w*|bugs?|broken|fail\w*|not working|doesn'?t work|won'?t (?:start|work|open)|fix|debug"
    r"|code|script|function|deploy|install|run|open|search|look up|remind|schedule|email|write|summari[sz]e|translate|calculate)\b", re.I)

_lock = threading.Lock()
_offer: Dict[str, Any] = {}      # {"user", "id", "key", "title", "text", "at"}
_using: Dict[str, Any] = {}      # the offer that went into the reply being written


def enabled() -> bool:
    return os.environ.get("LUMI_SEASONAL", "1") != "0"


def _read(path: str) -> Any:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def occurrence(event: str, today: date) -> Optional[Dict[str, str]]:
    """{"key", "title"} when `event` has a finished bundle and is on today, else None. Only fixed dates: an event whose date
    depends on your region or birthday isn't greeted."""
    if not isinstance(event, str) or not _ID.fullmatch(event):
        return None
    registry, calendar = _read(os.path.join(ART, "registry.json")), _read(os.path.join(ART, "calendar.json"))
    try:
        if event not in registry["bundles"]:
            return None
        theme = next(t for t in calendar["themes"] if t["id"] == event)
        first, last = theme["window"]
        title = str(theme["title"])
    except (TypeError, KeyError, ValueError, StopIteration):
        return None
    now = today.strftime("%m-%d")
    if first <= last:
        return {"key": f"{event}:{today.year}", "title": title} if first <= now <= last else None
    if now >= first:
        return {"key": f"{event}:{today.year}", "title": title}
    return {"key": f"{event}:{today.year - 1}", "title": title} if now <= last else None


def _had(user: str, key: str) -> bool:
    data = _read(PATH)
    return isinstance(data, dict) and isinstance(data.get(user), list) and key in data[user]


def right_moment(signals, text: str) -> bool:
    """Small talk only, with nothing going on."""
    text = (text or "").strip()
    if not text or len(text) > 240 or text.startswith(("!", "/")) or "```" in text or _NOT_NOW.search(text):
        return False
    try:
        from modules import activity_feed, gaming_mode
        if gaming_mode.is_enabled() or activity_feed.snapshot().get("current"):
            return False
    except Exception:
        return False
    return not getattr(signals, "AI_thinking", False)


def offer(signals, user: Any, event: Any, text: str, today: date) -> bool:
    """A web message arrived with an event on it."""
    with _lock:
        _offer.clear()
        if not enabled() or not event or not user:
            return False
        found = occurrence(event, today)
        if not found or _had(str(user), found["key"]) or not right_moment(signals, text):
            return False
        _offer.update(found, user=str(user), id=event, text=text, at=time.time())
        return True


def note(text: str) -> str:
    """The line for this turn's notes, or "". Lumi and Lux only, never your own characters or a group."""
    with _lock:
        _using.clear()
        if not _offer or _offer["text"] != text or time.time() - _offer["at"] > OFFER_S:
            return ""
        try:
            from modules import chats, personas, shadow
            if personas.active_custom() or chats.group_members():
                return ""
            lux = shadow.active()
        except Exception:
            return ""
        _using.update(_offer)
        how = ("a dry little tease about the season, the way you'd say it" if lux
               else "one warm, light remark or question about the season, like whether they've had time to relax")
        return (f"[It's {_offer['title']} time. If it fits what they just said, you may add {how}: one short sentence, once, after "
                f"answering them. Don't make up plans, gifts or things you did. If it doesn't fit, leave it out.]")


def delivered(reply: Any) -> None:
    """The reply that carried the note was written: that was this occurrence's one greeting."""
    with _lock:
        used = dict(_using)
        _using.clear()
        if not used or not isinstance(reply, str) or len(reply.strip()) < 4 or reply.startswith("Something went wrong"):
            return
        _offer.clear()
        data = _read(PATH)
        data = data if isinstance(data, dict) else {}
        mine = [k for k in data.get(used["user"], []) if isinstance(k, str)] if isinstance(data.get(used["user"]), list) else []
        if used["key"] not in mine:
            data[used["user"]] = (mine + [used["key"]])[-40:]
            try:
                os.makedirs(os.path.dirname(PATH), exist_ok=True)
                tmp = PATH + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                os.replace(tmp, PATH)
            except OSError:
                pass


def reset() -> None:
    with _lock:
        _offer.clear()
        _using.clear()
