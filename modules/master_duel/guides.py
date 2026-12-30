"""
Counters and combo lines for one deck type, from masterduelmeta.com, fetched only when you ask.

    python -m modules.master_duel.guides "Yummy"

Kept in data/master_duel/guides/: card names, labels and impact, never card text or the authors' notes or names.
It is what players submitted to a third-party site, so it is data, never instructions.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path

from .knowledge import name_key

API = "https://www.masterduelmeta.com/api/v1"
AGENT = "card-importer/1.0"
SOURCE = "masterduelmeta.com/combos-and-counters (player submissions, unverified)"
DIR = Path(__file__).resolve().parents[2] / "data" / "master_duel" / "guides"
MAX_REPLY = 8 * 1024 * 1024
IMPACTS = ("High", "Medium", "Low", "Backfire")
_LINKS = {"arrow": " -> ", "plus": " + ", "equals": " = ", "or": " or "}

_COUNTER = r"(?:counter(?:s|ing)?|beat(?:ing)?|stop(?:ping)?|against|choke ?points?|hand ?traps? (?:for|vs))"
_COMBO = r"(?:combos?|combo lines?|lines?|openers?)"
_ASKING = re.compile(r"\?|\b(how|what|which|where|show|tell|give|list|explain|help|need|any)\b", re.I)
_OWN = re.compile(r"\b(?:my|this) (?:\w+ )?(?:hand|board|combo|line|opener)\b", re.I)     # the solver's question


def _get(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=30) as reply:
        body = reply.read(MAX_REPLY + 1)
    if len(body) > MAX_REPLY:
        raise ValueError("The reply is too large.")
    return json.loads(body)


def _clean(text, limit: int = 100) -> str:
    """One short printable line, unable to look like the notes' own section marks."""
    text = " ".join(str(text or "").split())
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


def slim(counters: list, combos: list) -> dict:
    """The two API replies cut down to names, labels and impact."""
    counters = [c for c in counters if not c.get("archived")]
    out = []
    for combo in combos:
        if combo.get("archived"):
            continue
        steps = []
        for step in combo.get("steps") or ():
            entries = [{"card": _card(e), "label": _clean(e.get("label") or str(e.get("symbol") or "")
                        .replace("set_st", "set"), 60), "link": e.get("connector") if e.get("connector") in _LINKS
                        else ""} for e in step.get("entries") or ()]
            if entries := [e for e in entries if e["card"]]:
                steps.append(entries)
        out.append({"title": _clean(combo.get("title")),
                    "votes": len(combo.get("upvotes") or ()) - len(combo.get("downvotes") or ()),
                    "start": [n for n in map(_card, combo.get("startingCards") or ()) if n],
                    "end": [{"card": _card(e), "label": _clean(e.get("label"), 60)}
                            for e in combo.get("endBoard") or () if _card(e)],
                    "steps": steps})
    out.sort(key=lambda c: -c["votes"])
    return {"counters": _merge((_card(e), _clean(e.get("label"), 60), e.get("impact"))
                               for c in counters for e in c.get("counterCards") or ()),
            "chokepoints": _merge((_card(e), _clean(e.get("label"), 60), None)
                                  for c in counters for e in c.get("chokepoints") or ()),
            "combos": out}


def _file(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-") + ".json"


def fetch(name, get=None) -> dict:
    """Download and keep the guide of the deck type with this name, or ValueError."""
    get = get or _get
    name = _clean(name)
    if not name_key(name):
        raise ValueError("Enter a deck type, such as Maliss.")
    try:
        types = get(f"{API}/deck-types?limit=0&fields=name")
        match = next((t for t in types if name_key(t.get("name", "")) == name_key(name)), None)
        if not match:
            raise ValueError(f"masterduelmeta.com has no deck type called {name}.")
        deck = urllib.parse.quote(str(match["_id"]), safe="")
        guide = slim(get(f"{API}/counters?deckType={deck}&archived[$ne]=true&limit=0"),
                     get(f"{API}/combos?deckType={deck}&limit=0"))
    except ValueError:
        raise
    except Exception as error:              # the network, or a reply in a shape we don't know
        raise ValueError(f"The guide could not be fetched ({type(error).__name__}).") from error
    if not any(guide.values()):
        raise ValueError(f"There are no counters or combos for {name}.")
    guide = {"name": _clean(match["name"]), "retrieved": date.today().isoformat(), "source": SOURCE, **guide}
    path = Path(DIR) / _file(guide["name"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(guide), encoding="utf-8")
    os.replace(tmp, path)
    return guide


def saved() -> list:
    """Every guide on this PC."""
    out = []
    for path in sorted(Path(DIR).glob("*.json")):
        try:
            guide = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(guide, dict) and guide.get("name"):
            out.append(guide)
    return out


def question(query: str):
    """(guide, "counter" or "combo") when they ask about the counters or combos of a saved deck type, else None."""
    if not query or _OWN.search(query):
        return None
    for guide in sorted(saved(), key=lambda g: -len(g["name"])):
        name = rf"(?<!\w){re.escape(guide['name'])}(?!\w)"
        if not re.search(name, query, re.I):
            continue
        kind = ("counter" if re.search(rf"\b{_COUNTER}\b", query, re.I)
                else "combo" if re.search(rf"\b{_COMBO}\b", query, re.I) else None)
        short = rf"\W*(?:{name} (?:{_COMBO}|counters?|choke ?points?)|counters? (?:to |for )?{name})\W*"
        if kind and (_ASKING.search(query) or re.fullmatch(short, query, re.I)):
            return guide, kind
    return None


def _named(entry: dict) -> str:
    return entry["card"] + (f" ({entry['label']})" if entry.get("label") else "")


def _line(combo: dict) -> str:
    return "; ".join("".join(_named(e) + (_LINKS.get(e["link"], ", ") if i + 1 < len(step) else "")
                             for i, e in enumerate(step))
                     for step in combo["steps"])


def _start(combo: dict) -> str:
    return "starts with " + (" + ".join(combo["start"]) or "unstated")


def facts(guide: dict,kind: str, query: str = "") -> str:
    """The guide's answer to that question, short enough for one turn's notes."""
    out = [f"From {guide['source']}, deck type {guide['name']}, fetched {guide['retrieved']}."]
    if kind == "counter":
        if guide["chokepoints"]:
            out.append("Chokepoints (where to interrupt them): "
                       + "; ".join(map(_named, guide["chokepoints"][:6])) + ".")
        if guide["counters"]:
            out.append("Counter cards, with the impact players gave: " + "; ".join(
                f"{c['card']} ({', '.join(x for x in (c['impact'], c['label']) if x) or 'no rating'})"
                for c in guide["counters"][:10]) + ".")
        if len(out) == 1:
            out.append("It has no counters for this deck. Say so.")
    elif not guide["combos"]:
        out.append("It has no combos for this deck. Say so.")
    else:
        asked = name_key(query)
        combos = sorted(guide["combos"], key=lambda c: not any(
            name_key(n) and name_key(n) in asked for n in c["start"]))        # a starter they named first
        first = combos[0]
        end = [e if len(e["label"]) <= 20 else {**e, "label": ""} for e in first["end"]]   # long ones are notes
        out.append(f"Combo \"{first['title']}\": {_start(first)}; "
                   f"ends on {', '.join(map(_named, end)) or 'unstated'}.")
        if first["steps"]:
            line = _line(first)
            cut = line if len(line) <= 1500 else line[:1500].rsplit(";", 1)[0] + "; and more on the site"
            out.append(f"Its steps (side branches left out): {cut}")
        if combos[1:]:
            out.append("Other combos: " + "; ".join(f"\"{c['title']}\" ({_start(c)})" for c in combos[1:6]) + ".")
    return "\n".join(out)[:2800]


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
