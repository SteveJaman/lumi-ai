"""
Deck variants and opponent guesses, from a snapshot of deck lists you import yourself.

Nothing is downloaded. A guess names the cards it rests on and is never a probability; only cards actually
seen are called confirmed.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from .knowledge import name_key

PATH = Path(__file__).resolve().parents[2] / "data" / "master_duel" / "meta.json"
# Engines are recognised by the words in card names, so a generic card never names one.
ENGINES = ("Maliss", "White Forest", "Azamina", "Elfnote", "Fiendsmith", "Snake-Eye", "Branded", "Despia",
           "Kashtira", "Labrynth", "Tearlaments", "Sky Striker", "Blue-Eyes", "Yummy", "Mitsurugi", "Ryzeal",
           "Orcust", "Centur-Ion", "Tenpai", "Voiceless Voice", "Dogmatika", "Runick", "Sharvara")
HAND_TRAPS = {name_key(n) for n in (
    "Ash Blossom & Joyous Spring", "Maxx \"C\"", "Effect Veiler", "Infinite Impermanence",
    "Nibiru, the Primal Being", "Droll & Lock Bird", "Artifact Lancea", "Ghost Belle & Haunted Mansion",
    "Ghost Ogre & Snow Rabbit", "Ghost Mourner & Moonlit Chill", "Ghost Sister & Spooky Dogwood",
    "D.D. Crow", "Mulcharmy Fuwalos", "Mulcharmy Purulia", "Mulcharmy Meowls")}
LIKELY = 0.5        # a card in at least this share of a variant's lists is expected in it


def build(data) -> dict:
    """An imported {source, as_of, decks: [{name, cards | main/extra}]} as a snapshot, or ValueError."""
    if isinstance(data, str):
        data = json.loads(data)
    if not isinstance(data, dict) or not data.get("source") or not data.get("as_of"):
        raise ValueError("A meta file needs its source, its as_of date and a list of decks.")
    as_of = date.fromisoformat(str(data["as_of"])).isoformat()
    lists: dict = {}
    for d in data.get("decks") or ():
        cards = list(d.get("cards") or ()) + list(d.get("main") or ()) + list(d.get("extra") or ())
        if not d.get("name") or not cards or not all(isinstance(c, str) for c in cards):
            raise ValueError("Every deck needs a name and its card names.")
        lists.setdefault(str(d["name"]), []).append({name_key(c): c for c in cards})
    if not lists:
        raise ValueError("There are no decks in that file.")
    variants = []
    for name, decks in lists.items():
        names = {k: n for deck in decks for k, n in deck.items()}
        rates = {k: round(sum(k in deck for deck in decks) / len(decks), 3) for k in names}
        variants.append({"name": name, "lists": len(decks), "cards": rates, "names": names})
    return {"source": str(data["source"]), "as_of": as_of, "variants": variants}


def save(snapshot: dict, path=None) -> None:
    """Keep this snapshot, and the one before it beside it."""
    path = Path(path or PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(snapshot), encoding="utf-8")
    if path.exists():
        os.replace(path, path.with_suffix(".previous.json"))
    os.replace(tmp, path)


def load(path=None):
    try:
        return json.loads(Path(path or PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def info(snapshot, today: date) -> dict:
    if not snapshot:
        return {"loaded": False, "source": "", "as_of": "", "age_days": None, "variants": []}
    return {"loaded": True, "source": snapshot["source"], "as_of": snapshot["as_of"],
            "age_days": (today - date.fromisoformat(snapshot["as_of"])).days,
            "variants": [v["name"] for v in snapshot["variants"]]}


def engines(names) -> list:
    keys = [name_key(n) for n in names]
    return [e for e in ENGINES if any(name_key(e) in k for k in keys)]


def guess(seen, snapshot, top: int = 3) -> dict:
    """What the card names seen point to: {confirmed, engines, hypotheses: [...]}."""
    confirmed = list(dict.fromkeys(n for n in seen if n))
    out = {"confirmed": confirmed, "engines": engines(confirmed), "hypotheses": []}
    variants = (snapshot or {}).get("variants") or []
    keys = {name_key(n): n for n in confirmed}
    if not keys:
        return out
    spread = {k: sum(k in v["cards"] for v in variants) for k in keys}
    for v in variants:
        shared = [k for k in keys if k in v["cards"]]
        # A card every deck runs says nothing about which deck this is.
        telling = [k for k in shared if k not in HAND_TRAPS]
        if not telling:
            continue
        score = sum(v["cards"][k] / spread[k] for k in telling) / len(keys)
        unique = [keys[k] for k in telling if spread[k] == 1]
        explains = len(shared) / len(keys)
        out["hypotheses"].append({
            "name": v["name"], "score": score, "evidence": [keys[k] for k in shared],
            "unexplained": [n for k, n in keys.items() if k not in v["cards"]],
            "strength": "strong" if unique and explains >= 0.8 else "possible" if unique else "weak",
            "possible_cards": [v["names"][k] for k, r in v["cards"].items() if r >= LIKELY and k not in keys],
            "possible_hand_traps": [v["names"][k] for k in v["cards"] if k in HAND_TRAPS and k not in keys]})
    out["hypotheses"].sort(key=lambda h: -h["score"])
    del out["hypotheses"][top:]
    for h in out["hypotheses"]:
        del h["score"]      # an ordering, not a probability
    return out
