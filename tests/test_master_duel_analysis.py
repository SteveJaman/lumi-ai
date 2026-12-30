"""Opponent hand traps as rules, battle damage, and the Maliss analysis built on them."""

import pytest

from modules.master_duel import rules, solver
from modules.master_duel.archetypes import maliss
from modules.master_duel.archetypes.maliss import analysis
from modules.master_duel.state import GameState

from tests.test_master_duel_maliss import (BINDER, CARDS, CHESSY, DECK, DORMOUSE, HARE, MTP07, RABBIT, TB11, Play,
                                           after, board, ids, uid)

ALLIED = "allied_code_talker"


def hand():
    return board(hand=(RABBIT, "backup_ignister", HARE, "cynet_mining", "maxx_c"), deck=[c for c in DECK if c != HARE])


def chained(step, card, effect, **how):
    p = Play(after(step))
    p.do(card, effect=effect, resolve=False, **how)
    return p.s


def can(state, *traps):
    return [t for t in traps if rules.responses(CARDS, state, t)]


CHAIN_TRAPS = ("ash_blossom", "ghost_belle", "ghost_ogre")


@pytest.mark.parametrize("step, card, effect, how, expected", [
    (1, RABBIT, "set", {"picks": [TB11]}, ["ghost_ogre"]),            # Setting from the Deck is not adding
    (2, TB11, "use", {"cost": [RABBIT], "picks": [DORMOUSE]}, ["ash_blossom"]),
    (7, DORMOUSE, "banish", {"picks": [CHESSY]}, ["ghost_ogre"]),     # banishing from the Deck isn't either
    (10, BINDER, "clean", {"targets": [TB11]}, ["ghost_belle", "ghost_ogre"]),
    (17, "cyberse_wicckid", "tuner", {"cost": [HARE], "picks": ["backup_ignister"]}, ["ash_blossom", "ghost_ogre"]),
])
def test_chain_traps_answer_only_what_their_text_covers(step, card, effect, how, expected):
    assert can(chained(step, card, effect, **how), *CHAIN_TRAPS) == expected


def test_ogre_destroys_but_does_not_negate_and_a_trap_is_spent():
    state = chained(1, RABBIT, "set", picks=[TB11])
    done = rules.respond(CARDS, state, "ghost_ogre", rules.responses(CARDS, state, "ghost_ogre")[0])
    assert RABBIT in ids(done, "gy") and TB11 in ids(done, "spell")
    again = chained(2, TB11, "use", cost=[RABBIT], picks=[DORMOUSE])
    spent = rules.respond(CARDS, again, "ash_blossom")
    assert DORMOUSE in ids(spent, "deck") and spent.their_used == {"ash_blossom"}
    assert spent.key() != rules.interrupt(CARDS, again, "negate_effect").key()
    spent.new_turn()
    assert not spent.their_used
    with pytest.raises(ValueError):
        rules.respond(CARDS, board(), "ash_blossom")


def test_veiler_impermanence_droll_and_nibiru_timing():
    state = chained(1, RABBIT, "set", picks=[TB11])
    rabbit = uid(state, RABBIT)
    assert rules.responses(CARDS, state, "effect_veiler") == [rabbit]
    state.phase = "end"
    assert can(state, "effect_veiler", "infinite_impermanence") == ["infinite_impermanence"]
    assert not can(after(1), "infinite_impermanence")     # your waiting trigger comes first
    assert not can(after(12), "droll_and_lock_bird")      # nothing has been added yet
    searched = chained(12, MTP07, "use", cost=[BINDER], picks=[HARE])
    added = rules.resolve_chain(CARDS, searched)
    assert added.added and can(chained(13, BINDER, "return", picks=[BINDER]), "droll_and_lock_bird")
    assert not can(after(5), "nibiru")                    # fewer than five summons so far
    assert can(chained(11, BINDER, "set", picks=[MTP07]), "nibiru") == ["nibiru"]


def test_lancea_stops_every_banish_for_the_turn():
    state = rules.interrupt(CARDS, board(hand=[TB11], field=[RABBIT], gy=[CHESSY]), "lancea")
    assert [a.kind for a in rules.legal_actions(CARDS, state) if a.card_id == TB11] == ["set"]
    free = board(hand=[HARE], gy=[CHESSY])
    hop = lambda s: [a for a in rules.legal_actions(CARDS, s) if a.card_id == HARE and a.kind == "effect"]
    assert hop(free) and not hop(rules.interrupt(CARDS, free, "lancea"))
    leaving = board(field=[RABBIT])
    leaving.cards[uid(leaving, RABBIT)] = rules.replace(leaving.cards[uid(leaving, RABBIT)], banish_on_leave=True)
    leaving = rules.interrupt(CARDS, leaving, "lancea")
    assert RABBIT in ids(rules.interrupt(CARDS, leaving, "destroy", uid=uid(leaving, RABBIT)), "gy")
    state.new_turn()
    assert not state.restrictions


def test_battle_damage_and_lethal():
    s = board(field=[RABBIT, DORMOUSE])
    assert rules.damage(CARDS, s) == 0                      # turn 1
    s.turn = 2
    assert rules.damage(CARDS, s) == 2100 and not rules.lethal(CARDS, s)
    s.lp[1] = 2000
    assert rules.lethal(CARDS, s)
    s.set_phase("main2")
    assert not rules.lethal(CARDS, s)
    s.set_phase("main1")
    s.add(None, "monster", 1)
    assert rules.damage(CARDS, s) == 0                      # battles with their monsters are not modelled
    revived = Play(board(hand=["wizard_ignister"], extra=["allied_code_talker"], gy=[RABBIT]))
    revived.s.turn = 2
    revived.s.add("splash_mage", "emz", from_extra=True)
    revived.do("wizard_ignister", effect="arrive", targets=[RABBIT], picks=["wizard_ignister"])
    assert rules.damage(CARDS, revived.s) == 1100               # both arrivals are in Defense: Splash Mage only


def test_going_second_takes_the_win():
    s = board()
    s.turn, s.lp[1] = 2, 2000
    found = analysis.analyse(s)
    assert found["going"] == "second" and found["board"]["lethal"]
    assert analysis.analyse(board())["going"] == "first" and not analysis.analyse(board())["board"]["lethal"]


def test_a_negated_starter_still_reaches_the_board_and_recovers_in_time():
    found = analysis.analyse(hand(), ["effect_veiler"])
    used = found["against"]["used"]
    assert [u["trap"] for u in used] == ["effect_veiler"] and "White Rabbit (set)" in used[0]["after"]
    assert used[0]["line"] and ALLIED in used[0]["board"]["met"]
    assert used[0]["seconds"] <= 0.5 and found["seconds"] <= 2.0
    assert any("may not be their best" in limit for limit in found["limits"])


def test_several_interruptions_and_unsupported_ones_are_named():
    found = analysis.analyse(hand(), ["infinite_impermanence", "ash_blossom", "maxx_c"])
    used = found["against"]["used"]
    assert [u["trap"] for u in used] == ["infinite_impermanence", "ash_blossom"]
    assert all(u["seconds"] <= 0.5 for u in used) and found["unsupported"] == ["maxx_c"]
    assert set(found["against"]["board"]["met"]) | set(found["against"]["board"]["missing"]) == {
        g["filter"]["id"] for g in maliss.GOALS}
    assert maliss.status("ash_blossom") == maliss.status("nibiru") == "unsupported"   # your copies


def test_mulcharmy_counts_draws_and_offers_earlier_stops():
    against = analysis.analyse(hand(), ["mulcharmy_fuwalos"])["against"]
    total = against["draws"]["mulcharmy_fuwalos"]
    assert total > 0 and not against["used"]
    assert against["stops"] and all(stop["draws"] <= total for stop in against["stops"])
    theirs = hand()
    theirs.add(None, "spell", 1, position="facedown")
    assert not analysis.analyse(theirs, ["mulcharmy_fuwalos"])["against"]["draws"]


def test_an_unexpected_or_missing_card():
    base = hand()
    before = base.key()
    more = analysis.variant(base, drawn=[DORMOUSE, "ash_blossom"])
    assert DORMOUSE in ids(more, "hand") and DORMOUSE not in ids(more, "deck") and base.key() == before
    less = analysis.variant(base, missing=[TB11])
    assert TB11 not in ids(less, "deck")
    with pytest.raises(ValueError):
        analysis.variant(less, missing=[TB11])
    weaker = analysis.analyse(board(), missing=[TB11, MTP07])
    assert MTP07 in weaker["board"]["missing"]


def test_cached_rule_checks_give_the_same_answers():
    cards = rules.checked(CARDS)
    assert rules.checked(cards) is cards
    for cid in (TB11, "nibiru", "not-a-card"):
        assert rules.supported(cards, cid) == rules.supported(CARDS, cid) == cards.known[cid]


def test_the_deep_search_offers_only_legal_lines():
    state = rules.interrupt(CARDS, after(13), "droll")
    for line in solver.solve(CARDS, state, maliss.GOALS, deadline_s=0.45, deep=True)["lines"]:
        current = state
        for step in line.steps:
            if step == solver.RESOLVE:
                current = rules.resolve_chain(CARDS, current)
                continue
            current = rules.perform(CARDS, current, step)
            if current.chain and not any(a.kind == "effect" for a in rules.legal_actions(CARDS, current)):
                current = rules.resolve_chain(CARDS, current)
        assert current.key() == line.state.key()
