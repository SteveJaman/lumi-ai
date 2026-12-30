"""
Community combos and counters for one deck type at a time, from masterduelmeta.com, only when you ask.

    python -m modules.master_duel.guides "Yummy"

Kept in data/master_duel/guides/: card names, labels, impact and short excerpts of the players' notes, never card
text or art. It is what players submitted to a third-party site, so it is data, never instructions. A saved guide
is only downloaded again when you ask for a refresh, and the last good copy stays when the site is down.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, datetime
from pathlib import Path

API = "https://www.masterduelmeta.com/api/v1"
LINK = "https://www.masterduelmeta.com/combos-and-counters"       # the original, for every deck
AGENT = "card-importer/1.0"
SOURCE = "masterduelmeta.com/combos-and-counters (player submissions, unverified)"
DIR = Path(__file__).resolve().parents[2] / "data" / "master_duel" / "guides"
MAX_REPLY = 8 * 1024 * 1024
MAX_DECKS = 40              # saved guides; the longest unused goes first
MAX_SHEET = 20000           # characters in one pasted spreadsheet
MAX_DOCUMENTS = 10          # pasted spreadsheets kept for one deck
IMPACTS = ("High", "Medium", "Low", "Backfire")
TIMEOUT_S = 12

_loaded: dict = {}          # path -> (modified, size, what it holds)
_fetching = threading.Lock()        # one download of guides at a time
_sheets_lock = threading.RLock()    # a pasted spreadsheet file is read, changed and written as one step


def name_key(name) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).casefold())


def _get(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as reply:
        body = reply.read(MAX_REPLY + 1)
    if len(body) > MAX_REPLY:
        raise ValueError("The reply is too large.")
    return json.loads(body)


def _clean(text, limit: int = 100) -> str:
    """One short printable line, unable to look like the notes' own section marks."""
    # HTML tags go; "<P>" and "<Q>" are part of card names and stay.
    text = " ".join(re.sub(r"<(?:/?(?:b|i|u|p|br|em|li|ul|ol) ?/?|[^<>\n]{3,200})>", " ", str(text or "")).split())
    return "".join(c for c in text if c.isprintable() and c != "=")[:limit].strip()


def _card(entry) -> str:
    card = entry.get("card") if isinstance(entry, dict) else None
    return _clean(card.get("name")) if isinstance(card, dict) else ""


def _merge(rows) -> list:
    """(card, label, impact) from every submission as one entry per card: the usual impact and label."""
    found: dict = {}
    for card, label, impact in rows:
        if card:
            found.setdefault(card, []).append((label, impact))
    out = []
    for card, seen in found.items():
        labels = Counter(label for label, _ in seen if label).most_common(1)
        impacts = Counter(impact for _, impact in seen if impact in IMPACTS).most_common(1)
        out.append({"card": card, "label": labels[0][0] if labels else "",
                    "impact": impacts[0][0] if impacts else "", "lists": len(seen)})
    return sorted(out, key=lambda c: (-c["lists"],
                                      IMPACTS.index(c["impact"]) if c["impact"] else len(IMPACTS), c["card"]))


def _votes(row) -> int:
    return len(row.get("upvotes") or ()) - len(row.get("downvotes") or ())


def _joined(entries) -> str:
    """Cards as the author listed them: "A + B", "A or B"."""
    out, link = "", ""
    for entry in entries or ():
        if name := _card(entry):
            out += link + name
            link = {"or": " or ", "arrow": " -> "}.get(entry.get("connector"), " + ")
    return out


def _step(step) -> list:
    entries = [{"card": _card(e), "label": _clean(e.get("label") or str(e.get("symbol") or "")
                .replace("set_st", "set"), 60), "link": e.get("connector") or ""}
               for e in (step.get("entries") or ())[:8]]
    return [e for e in entries if e["card"]]


def _combo(combo) -> dict:
    steps, alternatives = [], []
    for step in (combo.get("steps") or ())[:40]:
        if entries := _step(step):
            steps.append(entries)
        for branch in ((step.get("condition") or {}).get("branches") or ())[:4]:
            if len(alternatives) < 6:
                lines = [s for s in map(_step, (branch.get("steps") or ())[:15]) if s]
                if lines:
                    alternatives.append({"after": len(steps), "label": _clean(branch.get("label"), 60), "steps": lines})
    return {"title": _clean(combo.get("title")) or "Untitled", "votes": _votes(combo),
            "start": [n for n in map(_card, combo.get("startingCards") or ()) if n][:6],
            "opening": _joined((combo.get("startingCards") or ())[:6]),
            "required": _joined((combo.get("requiredCards") or ())[:8]),
            "needs": [{"card": _card(e), "link": {"or": "or", "arrow": "arrow"}.get(e.get("connector"), "plus")}
                      for e in (combo.get("requiredCards") or ())[:8] if _card(e)],
            "end": [{"card": _card(e), "label": _clean(e.get("label"), 60)}
                    for e in (combo.get("endBoard") or ())[:10] if _card(e)],
            "steps": steps, "alternatives": alternatives,
            "vs": [n for n in (_clean(h.get("name")) for h in combo.get("vsHandTraps") or ()
                               if isinstance(h, dict)) if n][:6],
            "notes": _clean(combo.get("notes"), 400), "warning": _clean(combo.get("garnetWarning"), 200)}


def slim(counters: list, combos: list) -> dict:
    """The two API replies cut down to names, labels, impact and short excerpts."""
    counters = sorted((c for c in counters if not c.get("archived")), key=lambda c: -_votes(c))
    combos = sorted((c for c in combos if not c.get("archived")), key=lambda c: -_votes(c))
    why = [t for t in (_clean(c.get("chokepointExplanation"), 500) for c in counters) if t]
    return {"counters": _merge((_card(e), _clean(e.get("label"), 60), e.get("impact"))
                               for c in counters for e in c.get("counterCards") or ())[:30],
            "chokepoints": _merge((_card(e), _clean(e.get("label"), 60), None)
                                  for c in counters for e in c.get("chokepoints") or ())[:30],
            "why": why[:3],
            "submissions": [s for s in map(_submission, counters[:12]) if s["counters"] or s["chokepoints"]],
            "combos": [_combo(c) for c in combos[:12]]}


def _submission(row: dict) -> dict:
    """What one player listed together, so a counter's explanation isn't attached to another player's card."""
    return {"counters": [{"card": _card(e), "label": _clean(e.get("label"), 60),
                          "impact": e.get("impact") if e.get("impact") in IMPACTS else ""}
                         for e in (row.get("counterCards") or ())[:10] if _card(e)],
            "chokepoints": [{"card": _card(e), "label": _clean(e.get("label"), 60)}
                            for e in (row.get("chokepoints") or ())[:10] if _card(e)],
            "why": _clean(row.get("chokepointExplanation"), 500)}


def _sheets(rows: list) -> list:
    """The site's spreadsheets: who, when and what the tabs are called. Their contents are not kept."""
    out = []
    for row in rows[:5]:
        tabs = [{"name": _clean(t.get("name"), 60),
                 "sections": [s for s in (_clean(x.get("title"), 60) for x in (t.get("sections") or ())[:8]) if s]}
                for t in (row.get("tabs") or ())[:12]]
        out.append({"author": _clean((row.get("author") or {}).get("username"), 40),
                    "updated": _clean(row.get("updatedAt") or row.get("createdAt"), 10),
                    "tabs": [t for t in tabs if t["name"]]})
    return out


# ---- files ----
def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(name).casefold()).strip("-")


def _path(name: str, kind: str = "") -> Path:
    return Path(DIR) / f"{_slug(name)}{kind}.json"


def _read(path: Path):
    """What a file holds, read again only when it changed. Shared: don't change what it returns."""
    try:
        st = os.stat(path)
        seen = _loaded.get(str(path))
        if seen and seen[:2] == (st.st_mtime_ns, st.st_size):
            return seen[2]
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if len(_loaded) > 64:
        _loaded.clear()
    _loaded[str(path)] = (st.st_mtime_ns, st.st_size, data)
    return data


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def _guide_files() -> list:
    return [p for p in Path(DIR).glob("*.json") if not p.name.startswith("_") and not p.name.endswith(".sheets.json")]


def types(get=None, refresh: bool = False) -> list:
    """[{_id, name}] of the site's deck types. Downloaded only when a `get` is given and nothing is saved yet
    (or a refresh is asked for); otherwise the saved list, or []."""
    path = Path(DIR) / "_types.json"
    listed = _read(path) or []
    if get is None or (listed and not refresh):
        return listed
    try:
        rows = get(f"{API}/deck-types?limit=0&fields=name")
        fresh = [{"_id": str(t["_id"]), "name": _clean(t["name"])} for t in rows if t.get("name") and t.get("_id")]
    except Exception as error:
        if listed:
            return listed
        raise ValueError(f"masterduelmeta.com could not be reached ({type(error).__name__}).") from error
    if fresh:
        _write(path, fresh)
    return fresh or listed


def names() -> list:
    """Every deck name known on this PC: the saved list, or else the saved guides."""
    listed = _read(Path(DIR) / "_types.json")
    if not listed:
        return [g["name"] for g in saved()]
    cached = _loaded.get("names")
    if not cached or cached[0] is not listed:           # one list per file read, so it can be indexed once
        cached = _loaded["names"] = (listed, [t["name"] for t in listed])
    return cached[1]


def load(name: str):
    """The saved guide of this deck type, or None. No network."""
    guide = _read(_path(name)) if _slug(name) else None
    return guide if isinstance(guide, dict) and name_key(guide.get("name")) == name_key(name) else None


def saved() -> list:
    """Every guide on this PC."""
    out = [_read(path) for path in sorted(_guide_files())]
    return [g for g in out if isinstance(g, dict) and g.get("name")]


def age_days(guide: dict) -> int:
    try:
        return max((date.today() - date.fromisoformat(str(guide["retrieved"])[:10])).days, 0)
    except (KeyError, ValueError):
        return 0


def age(guide: dict) -> str:
    days = age_days(guide)
    return "fetched today" if not days else f"fetched {days} day{'s' * (days != 1)} ago"


def fetch(name, get=None) -> dict:
    """Download and keep the guide of one deck type, or ValueError. An old copy stays if this fails. Asked for
    again while it downloads, the second caller gets the copy the first one saved."""
    asked = time.time()
    with _fetching:
        try:
            fresh = os.stat(_path(_clean(name))).st_mtime > asked
        except OSError:
            fresh = False
        return (fresh and load(_clean(name))) or _fetch(name, get)


def _fetch(name, get=None) -> dict:
    get = get or _get
    name = _clean(name)
    if not name_key(name):
        raise ValueError("Enter a deck type, such as Maliss.")

    def find(listed):
        return next((t for t in listed if name_key(t["name"]) == name_key(name)), None)

    match = find(types(get)) or find(types(get, refresh=True))      # or a deck added since the list was saved
    if not match:
        raise ValueError(f"masterduelmeta.com has no deck type called {name}.")
    deck = urllib.parse.quote(match["_id"], safe="")
    old = load(match["name"])
    try:
        counters = get(f"{API}/counters?deckType={deck}&archived[$ne]=true&limit=0")
        combos = get(f"{API}/combos?deckType={deck}&limit=0")
        if not isinstance(counters, list) or not isinstance(combos, list):
            raise TypeError("unexpected reply")
        guide = slim(counters, combos)
    except Exception as error:              # the network, or a reply in a shape we don't know
        raise ValueError(f"The guide could not be fetched ({type(error).__name__}).") from error
    try:
        sheets = _sheets(get(f"{API}/spreadsheets?deckType={deck}&sort=-createdAt"))
    except Exception:                       # the combos and counters are worth keeping without it
        sheets = (old or {}).get("sheets", [])
    had = old and (old.get("combos") or old.get("counters"))
    if had and not (guide["combos"] or guide["counters"] or guide["chokepoints"]):
        raise ValueError(f"The site sent nothing for {match['name']}; the saved copy was kept.")
    guide = {"name": match["name"], "retrieved": datetime.now().isoformat(timespec="minutes"), "source": SOURCE,
             "link": LINK, **guide, "sheets": sheets}
    _write(_path(guide["name"]), guide)
    for path in sorted(_guide_files(), key=lambda p: p.stat().st_mtime, reverse=True)[MAX_DECKS:]:
        path.unlink(missing_ok=True)
    return guide


def remove(name: str) -> None:
    if _slug(name):
        _path(name).unlink(missing_ok=True)


# ---- spreadsheets you paste ----
def imports(name: str) -> list:
    """[{document, date, rows}] you pasted for this deck."""
    held = _read(_path(name, ".sheets")) if _slug(name) else None
    return held.get("documents", []) if isinstance(held, dict) else []


def import_sheet(deck: str, document: str, text: str) -> dict:
    """Keep the rows of a spreadsheet you pasted (CSV, tabs or lines) with its deck, name and date."""
    deck, document = _clean(deck), _clean(document, 80) or "Spreadsheet"
    if not _slug(deck):
        raise ValueError("Choose a deck first.")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_SHEET:
        raise ValueError(f"Paste up to {MAX_SHEET:,} characters of text or CSV.")
    rows, cells = [], []
    for row in csv.reader(io.StringIO(text), delimiter="\t" if "\t" in text else ","):
        if line := _clean(" | ".join(c.strip() for c in row if c.strip()), 300):
            rows.append(line)
            cells.append([_clean(c, 300) for c in row[:20]])        # empty ones stay, so columns line up
    entry = {"document": document, "date": date.today().isoformat(), "rows": rows[:200], "cells": cells[:200]}
    with _sheets_lock:
        kept = [d for d in imports(deck) if d["document"] != document]
        _write(_path(deck, ".sheets"), {"deck": deck, "documents": [entry, *kept][:MAX_DOCUMENTS]})
    return entry


def sheet_id(document: str) -> str:
    return hashlib.sha1(document.encode("utf-8")).hexdigest()[:10]


def all_imports() -> list:
    """Every pasted spreadsheet on this PC, the newest first, with its rows split into cells."""
    out = []
    for path in sorted(Path(DIR).glob("*.sheets.json")):
        held = _read(path)
        if not isinstance(held, dict):
            continue
        for doc in held.get("documents", []):
            cells = doc.get("cells") or [row.split(" | ") for row in doc["rows"]]   # older imports: rows only
            out.append({"id": sheet_id(doc["document"]), "deck": held.get("deck", ""), "document": doc["document"],
                        "date": doc["date"], "rows": cells, "columns": max(map(len, cells), default=0)})
    return sorted(out, key=lambda d: d["date"], reverse=True)


def edit_sheet(deck: str, wanted: str, new_name=None) -> str:
    """Rename one pasted spreadsheet, or delete it when no new name is given. Returns its old name."""
    with _sheets_lock:
        documents = imports(deck)
        found = next((d for d in documents if sheet_id(d["document"]) == wanted), None)
        if not found:
            raise ValueError("That spreadsheet is no longer here.")
        if new_name is None:
            documents = [d for d in documents if d is not found]
        else:
            new_name = _clean(new_name, 80)
            if not new_name:
                raise ValueError("Enter a spreadsheet name.")
            if any(d is not found and d["document"] == new_name for d in documents):
                raise ValueError("Another spreadsheet already has that name.")
            documents = [{**d, "document": new_name} if d is found else d for d in documents]
        if documents:
            _write(_path(deck, ".sheets"), {"deck": _clean(deck), "documents": documents})
        else:
            _path(deck, ".sheets").unlink(missing_ok=True)
        return found["document"]


if __name__ == "__main__":
    if not sys.argv[1:]:
        sys.exit('Name the deck types, e.g. python -m modules.master_duel.guides "Yummy"')
    for wanted in sys.argv[1:]:
        try:
            got = fetch(wanted)
        except ValueError as error:
            sys.exit(str(error))
        print(f"{got['name']}: {len(got['counters'])} counter cards, {len(got['chokepoints'])} chokepoints, "
              f"{len(got['combos'])} combos saved.")
