"""Future Sight solver: hand -> line -> interruption -> new line. Every card here is made up."""

from modules.master_duel import rules, solver
from modules.master_duel.state import GameState


def mon(cid, effects=(), **extra):
    return {"id": cid, "name": cid.title(), "kind": "monster", "level": 4, "verified": True,
            "effects": list(effects), **extra}


CARDS = {c["id"]: c for c in [
    mon("scout", [{"id": "call", "type": "trigger", "when": "normal_summoned",
                   "actions": [{"kind": "search", "filter": {"id": "echo"}}], "opt": {"scope": "name"}}]),
    mon("echo", [{"id": "join", "type": "ignition", "location": ["hand"],
                  "conditions": [{"kind": "controls", "min": 1}],
                  "actions": [{"kind": "special_summon", "self": True}]}]),
    mon("spare", [{"id": "rise", "type": "ignition", "location": ["hand"],
                   "cost": [{"kind": "discard", "count": 1}],
                   "actions": [{"kind": "special_summon", "self": True}]}]),
    mon("filler"),
    {"id": "apex", "name": "Apex", "kind": "monster", "subtype": "xyz", "rank": 4, "verified": True,
     "summon": {"min": 2, "max": 2}},
]}
GOALS = [{"filter": {"id": "apex"}, "weight": 10}]


def hand(*ids):
    s = GameState(deck_known=True)
    for cid in ids:
        s.add(cid, "hand")
    s.add("echo", "deck")
    s.add("apex", "extra")
    return s


def on_board(s):
    return sorted(c.card_id for c in s.monsters())


def test_line_then_interruption_then_new_line():
    start = hand("scout", "spare", "filler")
    best = solver.solve(CARDS, start, GOALS)["lines"][0]
    assert "apex" in on_board(best.state)
    assert any("no opponent response" in limit for limit in best.limits)

    # Play the line until the search is on the chain, then the opponent negates it.
    state = start
    for step in best.steps:
        state = rules.perform(CARDS, state, step)
        if state.chain and state.chain[-1].effect_id == "call":
            break
        if state.chain:
            state = rules.resolve_chain(CARDS, state)
    state = rules.interrupt(CARDS, state, "negate_effect")
    assert not any(c.card_id == "echo" for c in state.at("hand"))

    again = solver.solve(CARDS, state, GOALS)
    assert again["lines"], "the spare route should still reach the goal"
    new = again["lines"][0]
    assert "apex" in on_board(new.state) and new.text != best.text
    assert any("Spare" in t for t in new.text)


def test_no_line_is_invented_from_unsupported_cards():
    result = solver.solve(CARDS, hand("mystery"), GOALS)
    assert result["lines"] == [] and result["stopped"] == "complete"


def test_deadline_returns_what_it_has():
    start = hand("scout", "spare", "filler", "filler", "echo")
    result = solver.solve(CARDS, start, GOALS, deadline_s=0.0)
    assert result["stopped"] == "deadline" and result["nodes"] == 1
    assert all("stopped early" in line.limits[-1] for line in result["lines"])
    assert solver.solve(CARDS, start, GOALS)["seconds"] < 2.5


def test_the_search_offers_the_same_actions_as_the_rules():
    todo, known = [hand("scout", "spare", "filler", "echo", "mystery")], {}
    for state in todo:
        expected = rules.legal_actions(CARDS, state)
        assert solver._actions(CARDS, state, known) == expected
        assert solver._can_respond(CARDS, state, known) == any(a.kind == "effect" for a in expected)
        if len(todo) < 200:
            todo += [rules.perform(CARDS, state, a) for a in expected]
            if state.chain and not rules.pending_mandatory(CARDS, state):
                todo.append(rules.resolve_chain(CARDS, state))


def test_rule_data_is_checked_once_per_card_in_a_search(monkeypatch):
    checked, check = [], rules.validate_card
    monkeypatch.setattr(rules, "validate_card", lambda d: checked.append(d["id"]) or check(d))
    start = hand("scout", "spare")
    for _ in range(3):
        start.add("filler", "gy")                       # never summoned or picked, only looked through
    solver.solve(CARDS, start, GOALS, top=0)           # no lines: only the search itself is counted
    assert checked.count("filler") == 1


def test_lines_are_ranked_and_inputs_are_not_changed():
    start = hand("scout", "spare", "filler")
    before = start.key()
    scores = [line.score for line in solver.solve(CARDS, start, GOALS)["lines"]]
    assert scores == sorted(scores, reverse=True) and start.key() == before
