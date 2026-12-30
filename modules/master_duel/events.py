"""
Duel log lines -> structured events -> what they mean for the position the solver starts from.

Pure: nothing is read or clicked here. A log line says which card and what happened, not which effect, so a
card with several once-per-turn effects counts them all as used: a line is never offered on a guess.
"""

from __future__ import annotations

from . import rules
from .perception.recognize import normalise
from .state import GameState

# First match wins, so negation and the kinds of summon come before the words they contain.
KINDS = (("negate", "negat"), ("normal_summon", "normalsummon"), ("flip_summon", "flipsummon"),
         ("set", "normalset"), ("special_summon", "summon"), ("activate", "activat"), ("activate", "effect"),
         ("discard", "discard"), ("destroy", "destro"), ("tribute", "tribut"), ("banish", "banish"),
         ("return", "return"), ("to_gy", "graveyard"), ("to_gy", "tothegy"), ("damage", "damage"),
         ("set", "set"), ("draw", "draw"))
FROM_EXTRA = ("link", "xyz", "synchro", "fusion")


def kind_of(title: str, action: str) -> str:
    words = normalise(action) or normalise(title)
    return next((kind for kind, part in KINDS if part in words), "unknown")


def parse(entries: list) -> list:
    """Log entries (duel_log.read) as events carrying their turn, its owner and the phase."""
    events, turn, turn_of, phase = [], None, None, ""
    for entry in entries or []:
        if "turn" in entry:
            turn, turn_of, phase = entry["turn"], entry.get("whose"), ""
        elif "phase" in entry:
            phase = entry["phase"]
        else:
            events.append({"turn": turn, "turn_of": turn_of, "phase": phase, "card": entry.get("card", ""),
                           "title": entry.get("title", ""), "whose": entry.get("whose"),
                           "kind": kind_of(entry.get("title", ""), entry.get("action", ""))})
    return events


def _same(a: dict, b: dict) -> bool:
    return all(a[k] == b[k] for k in ("card", "title", "kind", "whose")) and (
        a["turn"] == b["turn"] or a["turn"] is None or b["turn"] is None)


def merge(old: list, new: list) -> tuple:
    """(events, gap). Two reads of a scrolled log overlap; the shared lines are counted once.
    gap: the reads share nothing, so lines may be missing between them."""
    if not old or not new:
        return list(old or new), False
    # ponytail: overlap alignment only; a log scrolled back up over older lines reads as a gap.
    for start in range(len(old)):
        size = min(len(old) - start, len(new))
        if all(_same(old[start + i], new[i]) for i in range(size)):
            if size == len(new):
                return old, False       # scrolled back up: nothing new
            kept = old[:start + size]
            turn, turn_of = kept[-1]["turn"], kept[-1]["turn_of"]
            rest = [{**e, "turn": turn, "turn_of": turn_of} if e["turn"] is None else e for e in new[size:]]
            return kept + rest, False
    if old[-1]["turn"] is not None and new[0]["turn"] is not None \
            and max(e["turn"] or 0 for e in new) < old[-1]["turn"]:
        return new, False               # the turn count went back: another duel
    return old + new, True


def apply(cards: dict, state: GameState, events: list, gap: bool = False) -> tuple:
    """(state, notes): a copy of the state with this turn's used summons, effects and locks."""
    s, notes = state.copy(), []
    if not events:
        return s, notes
    turns = [e["turn"] for e in events if e["turn"] is not None]
    turn = max(turns, default=None)
    if turn is not None:
        s.turn = turn
    if turn is None or gap:
        notes.append("the duel log read is incomplete, so earlier summons or effects this turn may be missing")
    elif not any(e["turn"] is not None and e["turn"] < turn for e in events) and turn > 1:
        notes.append("the duel log may not show the start of this turn")
    unknown = []
    for event in (e for e in events if e["turn"] == turn):
        cid, kind = event["card"], event["kind"]
        if event["whose"] != 0:
            if event["whose"] is None:
                unknown.append(event["title"])
            continue        # theirs never uses up anything of the user's
        if kind == "normal_summon":
            s.normal_summon_used = True
        elif kind in ("unknown", "negate"):
            unknown.append(event["title"])
        if cid not in cards:
            if kind in ("activate", "special_summon"):
                unknown.append(event["title"])
            continue
        d = cards[cid]
        if kind == "special_summon":
            s.special_log += ((cid, d.get("subtype") in FROM_EXTRA),)
        elif kind == "activate":
            limited = [e for e in d.get("effects", ()) if (e.get("opt") or {}).get("scope") == "name"]
            s.opt |= {rules._opt_key(cid, e) for e in limited}
            for effect in d.get("effects", ()):
                for lock in effect.get("locks", ()):
                    if lock not in s.restrictions:
                        rules._restrict(s, lock)
            if len(limited) > 1:
                notes.append(f"the log doesn't say which effect of {d.get('name', cid)} was used; "
                             "all are treated as used")
    if unknown:
        notes.append("log lines that could not be applied: " + ", ".join(dict.fromkeys(unknown)))
    return s, list(dict.fromkeys(notes))
