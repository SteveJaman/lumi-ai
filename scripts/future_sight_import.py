"""Fill Future Sight's local card database from masterduelmeta.com (a third party, not Konami).

    python scripts/future_sight_import.py [--db PATH]

You run it by hand; nothing in Lumi does. It sends no personal data, asks at most once a second, and writes
only to data/master_duel/ (gitignored). Every card is stored as descriptive: no rule acts on it.
See docs/future-sight/CARD_KNOWLEDGE_SCHEMA.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.master_duel import formats, knowledge, rules           # noqa: E402
from modules.master_duel.archetypes import maliss                   # noqa: E402
from modules.master_duel.perception.recognize import normalise      # noqa: E402

API = "https://www.masterduelmeta.com/api/v1/cards"
AGENT = "card-importer/1.0"
PAGE = 3000
MAX_PAGES = 100
SECONDS_BETWEEN = 1.0
LIMITS = {None: 3, "Forbidden": 0, "Limited 1": 1, "Limited 2": 2}
# The app tells the user a list is unverified when its source says so.
SOURCE = "UNVERIFIED third party: masterduelmeta.com card statuses, not a Konami notice"


def _get(url: str) -> list:
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=60) as reply:
        return json.load(reply)


def fetch(get=_get, sleep=time.sleep) -> list:
    """Every card record, or an exception: a partial list would call forbidden cards legal."""
    records, seen = [], set()
    for page in range(1, MAX_PAGES + 1):
        if page > 1:
            sleep(SECONDS_BETWEEN)
        batch = get(f"{API}?limit={PAGE}&page={page}")
        if not isinstance(batch, list):
            raise ValueError(f"page {page} is not a list")
        if not batch:
            return records
        new = {r["_id"] for r in batch} - seen
        if not new:
            raise ValueError(f"page {page} repeats earlier cards")
        seen |= new
        records += batch
    raise ValueError(f"more than {MAX_PAGES} pages")


def _key(name: str) -> str:
    """The site writes "Maliss P ..." where the game has <P> and the built-in names have nothing."""
    return normalise(re.sub(r"^(Maliss) (?:<[PQC]>|[PQC]) ", r"\1 ", name))


def _card(card_id: str, r: dict) -> dict:
    kind, race = r["type"].lower(), str(r.get("race") or "").lower()
    card = {"id": card_id, "name": r["name"], "kind": kind, "text": r.get("description") or ""}
    if kind != "monster":
        if race:
            card["subtype"] = race
        return card
    types = {t.lower() for t in r.get("monsterType") or ()}
    for subtype in rules.NEEDS_PROPER:
        if subtype in types:
            card["subtype"] = subtype
            break
    if "tuner" in types:
        card["tuner"] = True
    attribute = str(r.get("attribute") or "").lower()
    if attribute not in ("", "none"):
        card["attribute"] = attribute
    if race:
        card["race"] = race
    for key in ("atk", "def"):
        if r.get(key) is not None:
            card[key] = r[key]
    if card.get("subtype") == "link":
        card["link"] = r.get("linkRating")
    elif r.get("level") is not None:
        card["rank" if card.get("subtype") == "xyz" else "level"] = r["level"]
    return card


def build(records: list, known: dict, retrieved: str) -> dict:
    """The dict KnowledgeDB.import_json takes. `known` is id -> card: their ids are reused by name."""
    ids = {_key(c["name"]): cid for cid, c in known.items()}
    cards, limits = {}, {}
    for r in records:
        status = r.get("banStatus")
        if status not in LIMITS:
            raise ValueError(f"unknown ban status {status!r}")
        key = _key(r["name"])
        card_id = ids.get(key, f"mdm_{key}")
        cards.setdefault(card_id, _card(card_id, r))          # alternate arts are one card
        if LIMITS[status] < limits.get(card_id, 3):           # and may not all carry the status
            limits[card_id] = LIMITS[status]
    if not limits:
        raise ValueError("no card has a ban status: the reply has changed, nothing imported")
    return {"source": SOURCE, "retrieved": retrieved, "cards": list(cards.values()),
            "banlists": [{"effective": retrieved, "limits": limits}]}


def _built_in() -> list:
    return [formats.Banlist.make(b["effective"], b["limits"]) for b in maliss.banlist_data()["banlists"]]


def with_built_in(limits: dict, today: date) -> list:
    """The lists to store. The site shows announced changes early and the app's built-in lists cover only
    their own cards, so today takes the stricter limit for those, and each later built-in date gets a whole
    list: the site's, with the built-in limits for the built-in cards."""
    built_in = _built_in()
    current = formats.banlist_for(built_in, today)
    now = dict(limits)
    for cid, limit in (current.limits if current else {}).items():
        now[cid] = min(limit, now.get(cid, 3))
    lists = [{"effective": today.isoformat(), "limits": now}]
    for later in built_in:
        if later.effective > today:
            others = {cid: v for cid, v in limits.items() if cid not in maliss.CARDS}
            lists.append({"effective": later.effective.isoformat(), "limits": {**others, **later.limits}})
    return lists


def differences(limits: dict, on: date) -> list:
    """(card name, built-in limit, site limit) for the built-in cards, against the list in effect."""
    current = formats.banlist_for(_built_in(), on)
    if current is None:
        return []
    return [(c["name"], current.limits.get(cid, 3), limits.get(cid, 3)) for cid, c in maliss.CARDS.items()
            if current.limits.get(cid, 3) != limits.get(cid, 3)]


def run(db, records: list, today: date) -> dict:
    """Import the records and say what matched."""
    known = {cid: c for cid, c in db.cards().items() if not cid.startswith("mdm_")}
    known.update(maliss.CARDS)
    data = build(records, known, today.isoformat())
    site = data["banlists"][0]["limits"]
    data["banlists"] = with_built_in(site, today)
    report = db.import_json(data)
    found = {c["id"] for c in data["cards"]}
    stored = data["banlists"][0]["limits"]
    report.update(records=len(records), cards=len(data["cards"]),
                  matched=sum(1 for cid in maliss.CARDS if cid in found),
                  unmatched=[c["name"] for cid, c in maliss.CARDS.items() if cid not in found],
                  limits={n: sum(1 for v in stored.values() if v == n) for n in (0, 1, 2)},
                  dates=[b["effective"] for b in data["banlists"]],
                  differences=differences(site, today))
    return report


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default=knowledge.DEFAULT_PATH, help="default: data/master_duel/knowledge.db")
    args = parser.parse_args(argv)
    records = fetch()
    db = knowledge.KnowledgeDB(args.db)
    try:
        r = run(db, records, date.today())
    finally:
        db.close()
    print(f"{r['records']} records, {r['cards']} cards: {r['descriptive']} stored, {r['kept']} verified kept")
    print(f"built-in Maliss cards matched: {r['matched']} of {len(maliss.CARDS)}")
    if r["unmatched"]:
        print("not matched: " + "; ".join(r["unmatched"]))
    print("banlist: {} forbidden, {} limited, {} semi-limited".format(*(r["limits"][n] for n in (0, 1, 2))))
    print("banlist dates stored: " + ", ".join(r["dates"]))
    for name, ours, theirs in r["differences"]:
        print(f"differs from the built-in list: {name}: built-in {ours}, site {theirs}")


if __name__ == "__main__":
    main()
