"""What you keep between visits: the deck and tab you were on, favorite decks, bookmarked combos and counters,
recent searches and recently viewed guides. One small file (the older one held only the deck)."""

from __future__ import annotations

import json
import os
import threading
import time

TABS = ("overview", "combos", "counters", "spreadsheets", "saved")
KINDS = ("combo", "counter")
LIMITS = {"favorites": 100, "bookmarks": 200, "searches": 12, "viewed": 20, "combos": 100}
lock = threading.RLock()


def _strings(value, limit: int) -> list:
    rows = value if isinstance(value, list) else []
    return list(dict.fromkeys(v.strip() for v in rows if isinstance(v, str) and v.strip() and len(v) <= 80))[:limit]


def _rows(value, keys, limit: int) -> list:
    rows = value if isinstance(value, list) else []
    return [r for r in rows if isinstance(r, dict) and all(isinstance(r.get(k), str) for k in keys)][:limit]


def read(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            held = json.load(f)
    except (OSError, ValueError):
        held = {}
    held = held if isinstance(held, dict) else {}
    combos = held.get("combos") if isinstance(held.get("combos"), dict) else {}
    return {"schema": 2, "deck": str(held.get("deck") or ""),
            "tab": held.get("tab") if held.get("tab") in TABS else "overview",
            "combos": {k: v for k, v in combos.items() if isinstance(v, str)},
            "favorites": _strings(held.get("favorites"), LIMITS["favorites"]),
            "bookmarks": _rows(held.get("bookmarks"), ("kind", "deck", "id", "title"), LIMITS["bookmarks"]),
            "searches": _strings(held.get("searches"), LIMITS["searches"]),
            "viewed": _rows(held.get("viewed"), ("deck", "at"), LIMITS["viewed"])}


def update(path: str, change) -> dict:
    """Read, let `change` alter the data, write it whole. A file that can't be read is set aside, not lost."""
    with lock:
        try:
            with open(path, encoding="utf-8") as f:
                json.load(f)
        except FileNotFoundError:
            pass
        except ValueError:
            os.replace(path, f"{path}.bak")
        data = read(path)
        change(data)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = f"{path}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
        return data


def _first(rows: list, value, limit: int) -> list:
    return [value, *(r for r in rows if r != value)][:limit]


def favorite(path: str, deck: str, on: bool) -> None:
    def change(data):
        data["favorites"] = (_first(data["favorites"], deck, LIMITS["favorites"]) if on
                             else [d for d in data["favorites"] if d != deck])
    update(path, change)


def bookmark(path: str, kind: str, deck: str, item: str, title: str, on: bool) -> None:
    def change(data):
        rest = [b for b in data["bookmarks"] if (b["kind"], b["deck"], b["id"]) != (kind, deck, item)]
        new = [{"kind": kind, "deck": deck, "id": item, "title": title}] if on else []
        data["bookmarks"] = (new + rest)[:LIMITS["bookmarks"]]
    update(path, change)


def searched(path: str, text: str) -> None:
    update(path, lambda d: d.update(searches=_first(d["searches"], text, LIMITS["searches"])))


def viewed(path: str, deck: str) -> None:
    def change(data):
        rest = [v for v in data["viewed"] if v["deck"] != deck]
        data["viewed"] = [{"deck": deck, "at": time.strftime("%Y-%m-%dT%H:%M")}, *rest][:LIMITS["viewed"]]
    update(path, change)


def migrate(path: str, bookmarks, recent) -> None:
    """The bookmarks and searches one browser kept, added after what is already here. Nothing is removed, so
    sending them twice changes nothing."""
    def change(data):
        data["favorites"] = _strings(data["favorites"] + _strings(bookmarks, 100), LIMITS["favorites"])
        data["searches"] = _strings(data["searches"] + _strings(recent, 100), LIMITS["searches"])
    update(path, change)
