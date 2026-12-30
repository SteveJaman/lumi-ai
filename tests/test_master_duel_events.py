from modules.master_duel import events
from modules.master_duel.state import GameState

CARDS = {
    "a": {"name": "A", "kind": "monster", "effects": [
        {"id": "e1", "opt": {"scope": "name"}},
        {"id": "e2", "opt": {"scope": "name"}}]},
    "l": {"name": "L", "kind": "monster", "subtype": "link", "effects": []},
}


def line(card, action, whose=0):
    return {"title": card.upper(), "card": card, "action": action, "whose": whose}


LOG = [{"turn": 1, "whose": 0}, {"phase": "main1"}, line("a", "Normal Summon"), line("a", "Activate Effect"),
       line("l", "Link Summon")]


def test_this_turns_uses_reach_the_state():
    s, notes = events.apply(CARDS, GameState(), events.parse(LOG))
    assert s.normal_summon_used and s.opt == {"a:e1", "a:e2"} and s.special_log == (("l", True),)
    assert any("which effect of A" in n for n in notes)


def test_a_new_turn_and_their_lines_use_nothing():
    log = LOG + [{"turn": 2, "whose": 1}, line("a", "Activate Effect", whose=1)]
    s, _ = events.apply(CARDS, GameState(), events.parse(log))
    assert s.turn == 2 and not s.normal_summon_used and not s.opt


def test_two_overlapping_reads_count_once():
    first, second = events.parse(LOG[:4]), events.parse(LOG[2:])
    merged, gap = events.merge(first, second)
    assert [e["kind"] for e in merged] == ["normal_summon", "activate", "special_summon"] and not gap
    assert {e["turn"] for e in merged} == {1}
    assert events.merge(merged, merged) == (merged, False)
    assert events.merge(first, events.parse([line("l", "Destroyed")]))[1]


def test_what_cant_be_applied_is_said():
    s, notes = events.apply(CARDS, GameState(), events.parse([{"turn": 1, "whose": 0}, line("zz", "Activate")]))
    assert not s.opt and any("could not be applied: ZZ" in n for n in notes)


def test_scrolling_back_adds_nothing_and_a_new_duel_starts_over():
    seen = events.parse(LOG)
    assert events.merge(seen, events.parse(LOG[:4])) == (seen, False)
    old = events.parse([{"turn": 5, "whose": 0}, line("a", "Activate Effect")])
    new = events.parse([{"turn": 1, "whose": 1}, line("l", "Link Summon", whose=1)])
    assert events.merge(old, new) == (new, False)
