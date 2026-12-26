"""Invited players. You make a link for one match; whoever opens it may give a name, take the free seat (or watch), play and
write at that table, and nothing else: no login, no chat, no memories, no other match. The link works for a day, for that
table and its rematches, and you can take it back. Only a hash of its key is kept, and the key sits behind the # of the link,
which browsers don't send to servers or write into logs.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
import unicodedata
from typing import Any, Dict, Iterable, List, Optional

from constants import DATA_ROOT
from modules.gameroom.core import Illegal, clean_text

PATH = os.path.join(DATA_ROOT, "tasks", "gameroom_guests.json")
LIFE_S = 24 * 3600
MOST = 12
_lock = threading.RLock()


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()


def _load() -> List[Dict[str, Any]]:
    for wait in (0.02, 0.1, 0.3, 0):
        try:
            with open(PATH, encoding="utf-8") as f:
                data = json.load(f)
            break
        except FileNotFoundError:
            return []
        except ValueError:
            return []                                       # not ours any more: nobody gets in with it
        except OSError:                                     # OneDrive or a scanner has it: an empty list would wipe the invitations
            if not wait:
                raise Illegal("The invitations can't be read right now. Try again in a moment.") from None
            time.sleep(wait)
    return [x for x in data if isinstance(x, dict) and x.get("until", 0) > time.time()] if isinstance(data, list) else []


def _save(items: List[Dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f)
    for wait in (0.02, 0.1, 0.3, 0):
        try:
            return os.replace(tmp, PATH)
        except PermissionError:
            if not wait:
                raise Illegal("The invitations can't be saved right now. Try again in a moment.") from None
            time.sleep(wait)


def invite(match_id: str) -> Dict[str, Any]:
    with _lock:
        items = _load()
        if len(items) >= MOST:
            raise Illegal(f"{MOST} invitations are open already. Take one back first.")
        key = secrets.token_urlsafe(24)
        x = {"id": secrets.token_hex(4), "hash": _hash(key), "match": match_id, "name": "", "until": time.time() + LIFE_S}
        _save(items + [x])
        return {"id": x["id"], "key": key, "until": x["until"]}


def listing() -> List[Dict[str, Any]]:
    with _lock:
        return [{k: x[k] for k in ("id", "match", "name", "until")} for x in _load()]


def revoke(gid: str) -> bool:
    with _lock:
        items = _load()
        left = [x for x in items if x["id"] != gid]
        _save(left)
        return len(left) < len(items)


def who(key: Any) -> Optional[Dict[str, Any]]:
    """The invitation this key belongs to, or None. The keys are 192 random bits: nobody guesses one."""
    h = _hash(key) if isinstance(key, str) and 0 < len(key) < 100 else ""
    with _lock:
        return next((x for x in _load() if secrets.compare_digest(x["hash"], h)), None)


_LOOKS = str.maketrans("0135\u0131", "olesi")


def _bare(name: str) -> str:
    """What the eye makes of a name: letters and digits only, without accents."""
    flat = unicodedata.normalize("NFKD", name.casefold().translate(_LOOKS))
    return re.sub(r"[\W_]|[\u0300-\u036f]", "", flat).replace("rn", "m")


def rename(gid: str, name: Any, taken: Iterable[str] = ()) -> str:
    """Only letters, digits and a few signs: the name is said to Lumi and Lux in many sentences."""
    if re.search(r"[\u201c\u201d\u201e\"]", str(name)):
        raise Illegal("A name goes without quotation marks.")
    name = clean_text(name, 20)
    name = unicodedata.normalize("NFKC", name)
    if len({unicodedata.name(c, "?").split()[0] for c in name if c.isalpha()}) > 1:
        raise Illegal("Use letters of one alphabet for your name.")
    if len(_bare(name)) < 2 or not re.fullmatch(r"[\w .'\-]+", name) or _bare(name) in {_bare(x) for x in ("lumi", "lux", "free seat", "everybody", "you", "system", "computer")}:
        raise Illegal("Pick another name, 2 to 20 letters.")
    if _bare(name) in {_bare(t) for t in taken}:
        raise Illegal("Somebody at the table has that name already.")
    with _lock:
        items = _load()
        for x in items:
            if x["id"] == gid:
                x["name"] = name
        _save(items)
    return name


def moved(old: str, new: str) -> None:
    """The table plays again: its guests come along."""
    with _lock:
        items = _load()
        if any(x["match"] == old for x in items):
            for x in items:
                if x["match"] == old:
                    x["match"] = new
            _save(items)
