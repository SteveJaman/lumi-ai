"""
A Maliss position played out: the best line going first or second, then again against hand traps.

Each trap is used at its first chance (or the one asked for), which is not always their best one.
Nothing here is a prediction of what the opponent holds.
"""

from __future__ import annotations

from ... import rules, solver
from ...state import GameState
from .cards import CARDS, GOALS, SECOND_GOALS

RECOVERY_S = 0.45           # search time after each interruption, so an answer is inside 0.5 s


def variant(state: GameState, drawn=(), missing=()) -> GameState:
    """The same position with an unexpected card in hand, or with copies you no longer have."""
    s = state.copy()
    for cid in missing:
        held = [c for zone in ("deck", "hand", "extra") for c in s.at(zone) if c.card_id == cid]
        if not held:
            raise ValueError(f"no copy of {cid} left to take out")
        del s.cards[held[0].uid]
    for cid in drawn:
        uid = next((c.uid for c in s.at("deck") if c.card_id == cid), None)
        if uid is None:
            s.add(cid, "hand")
        else:
            rules.move(CARDS, s, uid, "hand")
    return s


def board(state: GameState, goals) -> dict:
    """{met, missing: goal card ids; damage; lethal} for a finished position."""
    met, missing = [], []
    for goal in goals:
        cid = goal.get("filter", {}).get("id")
        if cid:
            (met if solver.score(CARDS, state, [goal]) > solver.score(CARDS, state) else missing).append(cid)
    return {"met": met, "missing": missing, "damage": rules.damage(CARDS, state),
            "lethal": rules.lethal(CARDS, state)}


def _play(state: GameState, line, traps: list, goals, recovery_s: float, cancelled) -> dict:
    """Walk the line. traps: [[id, chances to let pass]]. A used trap is answered by a new search."""
    current, steps = state, list(line.steps) if line else []
    used, stops, draws, done, best = [], [], {}, 0, 0.0
    waiting = [list(t) for t in traps]
    said = list(line.text) if line else []

    def arrived(before, after):
        for trap in draws:
            draws[trap] += rules.summons(before, after, rules.HAND_TRAPS[trap]["from"])

    def window(label):
        """The first waiting trap that takes its chance here."""
        nonlocal current, steps, said
        for entry in waiting:
            trap = entry[0]
            targets = rules.responses(CARDS, current, trap)
            if not targets:
                continue
            if entry[1] > 0:
                entry[1] -= 1
                continue
            waiting.remove(entry)
            does = rules.HAND_TRAPS[trap]["does"]
            # A monster trap takes the one whose effect is on the chain, else the newest.
            source = current.chain[-1].source if current.chain else None
            uid = source if source in targets else targets[-1]
            current = rules.respond(CARDS, current, trap, uid)
            if does == "draws":
                draws[trap] = 0
                return False
            found = solver.solve(CARDS, current, goals, deadline_s=recovery_s, top=1, cancelled=cancelled,
                                 deep=True)
            again = found["lines"][0] if found["lines"] else None
            steps, said = (list(again.steps), list(again.text)) if again else ([], [])
            used.append({"trap": trap, "after": label, "seconds": found["seconds"], "stopped": found["stopped"],
                         "line": said[:], "board": board(again.state if again else current, goals)})
            return True
        return False

    window("the start")
    while steps and not (cancelled and cancelled()):
        step, label = steps.pop(0), said.pop(0)
        before = current
        current = (rules.resolve_chain(CARDS, current) if step == solver.RESOLVE
                   else rules.perform(CARDS, current, step))
        done += 1
        arrived(before, current)
        if window(label):
            continue
        if current.chain and not any(a.kind == "effect" for a in rules.legal_actions(CARDS, current)):
            before = current
            current = rules.resolve_chain(CARDS, current)
            arrived(before, current)
            if window(label):
                continue
        value = solver.score(CARDS, current, goals)
        if draws and not current.chain and value > best:
            best = value                    # stopping here gives them fewer cards for a weaker board
            stops.append({"step": done, "draws": sum(draws.values()), "met": board(current, goals)["met"]})
    return {"used": used, "not_used": [t for t, _ in waiting], "draws": draws, "stops": stops,
            "board": board(current, goals)}


def against(state: GameState, line, trap: str, name: str = "", cancelled=None):
    """`line` answered by one hand trap: {after, line, board, ...}, or None when it can't be used on
    it. With a card `name`, the trap is held for that card's step when there is one."""
    first = None
    for chance in range(4):
        used = _play(state, line, [[trap, chance]], GOALS, RECOVERY_S, cancelled)["used"]
        if not used:
            break
        first = first or used[0]
        if not name or name.casefold() in used[0]["after"].casefold():
            return used[0]
    return first


def analyse(state: GameState, traps=(), drawn=(), missing=(), goals=None, deadline_s: float = solver.DEADLINE_S,
            recovery_s: float = RECOVERY_S, cancelled=None) -> dict:
    """{going, line, board, against, unsupported, limits, seconds, stopped}.

    state.turn 1 is going first. traps: ids in rules.HAND_TRAPS, or (id, n) to use one at its chance
    number n + 1. Others are listed in "unsupported" and ignored. "board" is the line's end with no
    response; "against" is None without traps."""
    state = variant(state, drawn, missing)
    going = "first" if state.turn == 1 else "second"
    if goals is None:
        goals = GOALS if going == "first" else GOALS + SECOND_GOALS
    asked = [(t, 0) if isinstance(t, str) else tuple(t) for t in traps]
    known = [t for t in asked if t[0] in rules.HAND_TRAPS]
    result = solver.solve(CARDS, state, goals, deadline_s=deadline_s, top=1, cancelled=cancelled)
    line = result["lines"][0] if result["lines"] else None
    against = _play(state, line, known, goals, recovery_s, cancelled) if known else None
    limits = list(line.limits) if line else ["no line found that improves this position"]
    if known:
        limits.append("each hand trap is used at the chance shown, which may not be their best one")
        limits += [f"{t}: not modelled: {rules.HAND_TRAPS[t]['unmodelled']}" for t, _ in known
                   if rules.HAND_TRAPS[t].get("unmodelled")]
    if going == "second":
        limits.append("damage counts direct attacks only, without ATK boosts or their responses")
    return {"going": going, "line": line, "board": board(line.state if line else state, goals),
            "against": against, "unsupported": [t for t, _ in asked if t not in rules.HAND_TRAPS],
            "limits": limits, "seconds": result["seconds"], "stopped": result["stopped"]}
