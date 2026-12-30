"""Fill Future Sight's local card database from YGOPRODeck and yaml-yugi (third parties, not Konami).

    python scripts/future_sight_import.py [--db PATH] [--cards-file FILE --banlist-file FILE]
    python scripts/future_sight_import.py --masterduelmeta [--db PATH]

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
CARDS_URL = "https://db.ygoprodeck.com/api/v7/cardinfo.php?misc=yes"
MD_LIST_URL = "https://dawnbrandbots.github.io/yaml-yugi-limit-regulation/master-duel/current.vector.json"
CARDS_SOURCE = "third party: YGOPRODeck card database, not Konami"
MD_SOURCE = "UNVERIFIED third party: yaml-yugi-limit-regulation Master Duel list, not a Konami notice"
PAPER_SOURCE = ("UNVERIFIED third party: YGOPRODeck ban status on the day fetched (no effective date given), "
                "not a Konami notice")
STATUSES = {"Forbidden": 0, "Banned": 0, "Limited": 1, "Semi-Limited": 2}
NOT_DESCRIPTIVE = ("card_images", "card_sets", "card_prices")       # pictures, printings, shop prices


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
    return lists + _later_built_in(limits, today)


def _later_built_in(limits: dict, after: date) -> list:
    """A whole list for each built-in date after `after`: these limits, the built-in ones for built-in cards."""
    others = {cid: v for cid, v in limits.items() if cid not in maliss.CARDS}
    return [{"effective": later.effective.isoformat(), "limits": {**others, **later.limits}}
            for later in _built_in() if later.effective > after]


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


def fetch_sources(get=_get, sleep=time.sleep) -> tuple:
    """(card reply, Master Duel list): one request each."""
    cards = get(CARDS_URL)
    sleep(SECONDS_BETWEEN)
    return cards, get(MD_LIST_URL)


def _definition(card_id: str, entry: dict):
    """The rule-data shape of a YGOPRODeck entry, or None for what is not a deck card (skills, tokens)."""
    words = entry["type"].lower().split()
    kind = next((k for k in ("spell", "trap", "monster") if k in words), None)
    if kind is None or "skill" in words or "token" in words:
        return None
    return _card(card_id, {
        "name": entry["name"], "type": kind, "race": entry.get("race"), "description": entry.get("desc"),
        "attribute": entry.get("attribute"), "monsterType": words, "level": entry.get("level"),
        "linkRating": entry.get("linkval"),
        **{k: entry[k] for k in ("atk", "def") if (entry.get(k) or 0) >= 0 and entry.get(k) is not None}})


def _paper_lists(entries: dict, today: date) -> list:
    """The OCG and TCG lists, from each card's ban status."""
    lists = []
    for fmt in ("ocg", "tcg"):
        limits = {}
        for card_id, entry in entries.items():
            status = (entry.get("banlist_info") or {}).get(f"ban_{fmt}")
            if status is None:
                continue
            if status not in STATUSES:
                raise ValueError(f"unknown ban status {status!r}")
            limits[card_id] = STATUSES[status]
        if limits:                  # no status at all is no list, not a list that allows everything
            lists.append({"format": fmt, "effective": today.isoformat(), "limits": limits,
                          "source": PAPER_SOURCE})
    return lists


def _md_list(vector, entries: dict) -> tuple:
    """(Master Duel lists, how many of its cards the card data doesn't have)."""
    try:
        day, regulation = date.fromisoformat(vector["date"]), vector["regulation"]
        regulation = {int(k): v for k, v in regulation.items()}
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError(f"the Master Duel list has changed shape: {e!r}") from e
    if any(type(v) is not int or v not in (0, 1, 2) for v in regulation.values()):
        raise ValueError("a banlist limit is 0, 1 or 2")
    limits, found = {}, set()
    for card_id, entry in entries.items():
        konami = (entry.get("misc_info") or [{}])[0].get("konami_id")
        if konami in regulation:
            limits[card_id] = regulation[konami]
            found.add(konami)
    if not limits:
        raise ValueError("no card of the Master Duel list is in the card data: nothing imported")
    lists = [{"effective": day.isoformat(), "limits": limits}] + _later_built_in(limits, day)
    return [dict(b, format="md", source=MD_SOURCE) for b in lists], len(regulation) - len(found)


def build_sources(reply, vector, stored: dict, passwords: dict, retrieved: date) -> tuple:
    """(what KnowledgeDB.import_json takes, counts). `stored` is id -> card and `passwords` password -> id:
    a card keeps the id it already has."""
    entries_in = reply.get("data") if isinstance(reply, dict) else None
    if not isinstance(entries_in, list) or not entries_in:
        raise ValueError("the card reply has no cards: nothing imported")
    named = {_key(c["name"]): cid for cid, c in stored.items() if not c.get("verified")}
    own = {_key(c["name"]): cid for cid, c in stored.items() if c.get("verified")}
    own.update({_key(c["name"]): cid for cid, c in maliss.CARDS.items()})
    entries, cards, details, skipped = {}, [], [], 0
    for entry in entries_in:
        try:
            key, password = _key(entry["name"]), int(entry["id"])
            card_id = next((i for i in (own.get(key), passwords.get(password), named.get(key))
                            if i and i not in entries), None)
            if card_id is None:
                card_id = f"card_{key}"
                if card_id in entries or card_id in stored:
                    card_id += f"_{password}"
            card = _definition(card_id, entry)
            if card is None:
                skipped += 1
                continue
            misc = (entry.get("misc_info") or [{}])[0]
            where = misc.get("formats")
            details.append({
                "id": card_id, "konami_id": misc.get("konami_id"), "password": password,
                **{fmt: None if where is None else name in where
                   for fmt, name in (("md", "Master Duel"), ("ocg", "OCG"), ("tcg", "TCG"))},
                "ocg_date": misc.get("ocg_date"), "tcg_date": misc.get("tcg_date"),
                "data": {k: v for k, v in entry.items() if k not in NOT_DESCRIPTIVE}})
        except (KeyError, TypeError, AttributeError) as e:
            raise ValueError(f"a card entry has changed shape: {e!r}") from e
        entries[card_id] = entry
        cards.append(card)
    if not any(d["md"] for d in details):
        raise ValueError("no card is marked as in Master Duel: the reply has changed, nothing imported")
    md, unmapped = _md_list(vector, entries)
    data = {"source": CARDS_SOURCE, "retrieved": retrieved.isoformat(), "cards": cards, "details": details,
            "banlists": md + _paper_lists(entries, retrieved)}
    return data, {"skipped": skipped, "unmapped": unmapped}


def run_sources(db, reply, vector, today: date) -> dict:
    """Import both replies, all or nothing, and say what is in the database now."""
    passwords = dict(db.db.execute("SELECT password, id FROM details"))
    data, counts = build_sources(reply, vector, db.cards(), passwords, today)
    report = db.import_json(data)
    day = date.fromisoformat(vector["date"])
    report.update(counts, cards=len(data["cards"]), list_date=day.isoformat(), coverage=db.coverage(),
                  outranked=[b.effective.isoformat() for b in db.banlists("md")
                             if b.effective > day and "masterduelmeta" in b.source])
    return report


def _read_json(path: str):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default=knowledge.DEFAULT_PATH, help="default: data/master_duel/knowledge.db")
    parser.add_argument("--cards-file", help="a saved YGOPRODeck reply, instead of asking for it")
    parser.add_argument("--banlist-file", help="a saved yaml-yugi Master Duel list, instead of asking for it")
    parser.add_argument("--masterduelmeta", action="store_true", help="import from masterduelmeta.com instead")
    args = parser.parse_args(argv)
    if bool(args.cards_file) != bool(args.banlist_file) or (args.masterduelmeta and args.cards_file):
        parser.error("--cards-file and --banlist-file go together, and not with --masterduelmeta")
    if args.masterduelmeta:
        _main_masterduelmeta(args)
        return
    if args.cards_file:
        reply, vector = _read_json(args.cards_file), _read_json(args.banlist_file)
    else:
        reply, vector = fetch_sources()
    db = knowledge.KnowledgeDB(args.db)
    try:
        r = run_sources(db, reply, vector, date.today())
    finally:
        db.close()
    c = r["coverage"]
    print(f"{r['cards']} cards: {r['descriptive']} stored, {r['kept']} verified kept, {r['skipped']} skipped")
    print(f"described only: {c['descriptive']}; executable: {c['executable']}")
    print(f"in Master Duel: {c['md']}; OCG: {c['ocg']}; TCG: {c['tcg']}")
    print(f"Master Duel list dated {r['list_date']}; {r['unmapped']} of its cards are not in the card data")
    for day in r["outranked"]:
        print(f"note: the older masterduelmeta list effective {day} still takes precedence from that day")


def _main_masterduelmeta(args) -> None:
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
