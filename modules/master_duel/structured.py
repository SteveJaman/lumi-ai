"""A saved guide as data the page can draw: cards, steps and relationships with stable ids, and the filters over
them. Nothing is added to what players submitted, and nothing here uses the network."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter

from . import guides
from .guides import name_key

_JOINS = re.compile(r" (\+|or|->) ")
_LINKS = {"+": "plus", "or": "or", "->": "arrow"}


def card(entry, link: str = "") -> dict:
    """{id, name, label, link} of a card name or a saved entry."""
    entry = entry if isinstance(entry, dict) else {"card": entry}
    name = entry.get("card", "")
    return {"id": name_key(name), "name": name, "label": entry.get("label", ""), "link": entry.get("link") or link}


def _joined(text: str) -> list:
    """"A + B or C" back into cards, for guides saved before the cards were kept one by one."""
    parts = _JOINS.split(text or "")
    return [{"card": name, "link": _LINKS.get(parts[i * 2 + 1], "") if i * 2 + 1 < len(parts) else ""}
            for i, name in enumerate(parts[::2]) if name]


def combo_ids(guide: dict) -> list:
    """An id per combo that survives a refresh as long as its title, opening and steps do."""
    out, seen = [], Counter()
    for combo in guide.get("combos", []):
        what = [combo.get("title"), combo.get("start"), [[e["card"] for e in s] for s in combo.get("steps", [])]]
        key = hashlib.sha1(json.dumps(what).encode("utf-8")).hexdigest()[:10]
        seen[key] += 1
        out.append(key if seen[key] == 1 else f"{key}-{seen[key]}")
    return out


def _combo(combo: dict, combo_id: str) -> dict:
    opening = _joined(combo.get("opening", "")) or [{"card": n, "link": ""} for n in combo.get("start", [])]
    needs = combo["needs"] if "needs" in combo else _joined(combo.get("required", ""))
    steps = [{"id": f"{combo_id}.s{i}", "number": i, "cards": [card(e) for e in step]}
             for i, step in enumerate(combo.get("steps", []), 1)]
    branches = [{"id": f"{combo_id}.a{i}", "after": b["after"], "label": b.get("label", ""),
                 "steps": [{"number": n, "cards": [card(e) for e in step]} for n, step in enumerate(b["steps"], 1)]}
                for i, b in enumerate(combo.get("alternatives", []), 1)]
    return {"id": combo_id, "title": combo["title"], "votes": combo.get("votes", 0),
            "start": [card(e) for e in opening], "required": [card(e) for e in needs],
            "end": [card(e) for e in combo.get("end", [])], "steps": steps, "step_count": len(steps),
            "alternatives": branches, "vs": list(combo.get("vs", [])), "notes": combo.get("notes", ""),
            "warning": combo.get("warning", "")}


def _counter(entry: dict, kind: str) -> dict:
    out = {"id": f"{kind}:{name_key(entry['card'])}", "card": card(entry), "label": entry.get("label", ""),
           "lists": entry.get("lists", 0)}
    if kind == "counter":
        out["impact"] = entry.get("impact") or "Unrated"
        out["backfire"] = entry.get("impact") == "Backfire"
    return out


def representative(guide: dict) -> str:
    """The card the guide's combos use most, preferring one carrying the deck's name; "" without combos."""
    seen: Counter = Counter()
    for combo in guide.get("combos", []):
        seen.update(combo.get("start", []))
        seen.update(e["card"] for e in combo.get("end", []))
        seen.update(e["card"] for step in combo.get("steps", []) for e in step)
    key = name_key(guide.get("name"))
    own = [n for n, _ in seen.most_common() if key and key in name_key(n)]
    return own[0] if own else next((n for n, _ in seen.most_common(1)), "")


def guide_data(guide: dict) -> dict:
    ids = combo_ids(guide)
    submissions = [{"id": f"sub{i}", "counters": [{**card(e), "impact": e.get("impact") or "Unrated"}
                                                  for e in s.get("counters", [])],
                    "targets": [card(e) for e in s.get("chokepoints", [])], "explanation": s.get("why", "")}
                   for i, s in enumerate(guide.get("submissions", []), 1)]
    top = representative(guide)
    return {"deck": {"id": guides._slug(guide["name"]), "name": guide["name"]},
            "card": card(top) if top else None,
            "retrieved": guide.get("retrieved", ""), "age": guides.age(guide), "age_days": guides.age_days(guide),
            "source": guide.get("source", guides.SOURCE), "link": guide.get("link", guides.LINK),
            "combos": [_combo(c, i) for c, i in zip(guide.get("combos", []), ids)],
            "counters": [_counter(e, "counter") for e in guide.get("counters", [])],
            "chokepoints": [_counter(e, "chokepoint") for e in guide.get("chokepoints", [])],
            "submissions": submissions, "explanations": list(guide.get("why", [])),
            "sheets": list(guide.get("sheets", []))}


# ---- cards in the saved guides ----
_index: tuple = (None, {})


def card_index() -> dict:
    """{card id: {name, refs}} for every card of every saved guide."""
    global _index
    held = guides.saved()
    stamp = tuple((g.get("name"), g.get("retrieved"), id(g)) for g in held)
    if _index[0] != stamp:
        out: dict = {}
        for guide in held:
            data = guide_data(guide)

            def add(entry, where, item="", title="", deck=data["deck"]["name"]):
                found = out.setdefault(entry["id"], {"name": entry["name"], "refs": []})
                ref = {"deck": deck, "where": where, "item": item, "title": title}
                if ref not in found["refs"]:
                    found["refs"].append(ref)

            for combo in data["combos"]:
                steps = [c for s in combo["steps"] for c in s["cards"]]
                branches = [c for b in combo["alternatives"] for s in b["steps"] for c in s["cards"]]
                for entry in combo["start"] + combo["required"] + combo["end"] + steps + branches:
                    add(entry, "combo", combo["id"], combo["title"])
            for where in ("counters", "chokepoints"):
                for entry in data[where]:
                    add(entry["card"], where[:-1], entry["id"])
        out.pop("", None)
        _index = (stamp, out)
    return _index[1]


# ---- filters ----
def _keys(value, what: str) -> set:
    if value is None:
        return set()
    if not isinstance(value, list) or len(value) > 20 or not all(isinstance(v, str) and len(v) <= 100 for v in value):
        raise ValueError(f"{what} must be a list of up to 20 card names or ids.")
    return {name_key(v) for v in value if name_key(v)}


def _requirements(combo: dict) -> list:
    """What the combo documents as needed: each item is one card, or several joined by "or" (any one will do)."""
    groups: list = []
    for part in (combo["start"], combo["required"]):
        either = False
        for entry in part:
            if either:
                groups[-1].append(entry)
            else:
                groups.append([entry])
            either = entry["link"] == "or"
    return groups


def filter_combos(data: dict, query: dict) -> list:
    """[{id, match, have, missing}] for the combos that pass, the closest first. match compares only the
    documented cards with yours ("exact", "partial", "none" or "" when you named no hand); it says nothing
    about whether the line is playable."""
    hand = _keys(query.get("start"), "start")
    barred = _keys(query.get("exclude_start"), "exclude_start")
    end = _keys(query.get("end"), "end")
    unused = _keys(query.get("exclude"), "exclude")
    tags = _keys(query.get("tags"), "tags")
    title = name_key(str(query.get("title") or "")[:80])
    out = []
    for combo in data["combos"]:
        groups = _requirements(combo)
        used = {c["id"] for g in groups for c in g} | {c["id"] for c in combo["end"]}
        used |= {c["id"] for s in combo["steps"] for c in s["cards"]}
        if title and title not in name_key(combo["title"]):
            continue
        if unused & used or any(all(c["id"] in barred for c in g) for g in groups):
            continue
        if not end <= {c["id"] for c in combo["end"]} or not tags <= {name_key(t) for t in combo["vs"]}:
            continue
        have = [c["name"] for g in groups for c in g if c["id"] in hand]
        missing = [" or ".join(c["name"] for c in g) for g in groups if not any(c["id"] in hand for c in g)]
        match = "" if not hand else "none" if not have else "partial" if missing else "exact"
        out.append({"id": combo["id"], "match": match, "have": have, "missing": missing if hand else []})
    order = {"exact": 0, "partial": 1, "none": 2, "": 0}
    return sorted(out, key=lambda r: (order[r["match"]], len(r["missing"])))


def filter_counters(data: dict, query: dict) -> list:
    """The ids of the counters that pass an impact and card filter."""
    impacts = query.get("impacts")
    if impacts is not None and (not isinstance(impacts, list) or not all(isinstance(i, str) for i in impacts)):
        raise ValueError("impacts must be a list.")
    wanted = _keys(query.get("cards"), "cards")
    return [c["id"] for c in data["counters"]
            if (not impacts or c["impact"] in impacts) and (not wanted or c["card"]["id"] in wanted)]
