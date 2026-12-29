"""Maliss rule data: the reported White Rabbit line, extenders, and replanning after interruptions."""

import time
from datetime import date

import pytest

from modules.master_duel import formats, rules, solver
from modules.master_duel.archetypes import maliss
from modules.master_duel.knowledge import KnowledgeDB
from modules.master_duel.state import GameState

CARDS, GOALS = maliss.CARDS, maliss.GOALS
RABBIT, DORMOUSE, CHESSY, HARE = ("maliss_white_rabbit", "maliss_dormouse", "maliss_chessy_cat",
                                  "maliss_march_hare")
TB11, MTP07, BINDER, CRYPTER = "maliss_tb_11", "maliss_mtp_07", "maliss_white_binder", "maliss_hearts_crypter"
DECK = [TB11, MTP07, "maliss_gwc_06", DORMOUSE, CHESSY, HARE, "backup_ignister", "wizard_ignister"]
EXTRA = ["haggard_lizardose", BINDER, "cyberse_wicckid", "link_decoder", CRYPTER, "transcode_talker",
         "allied_code_talker", "splash_mage"]


def board(hand=(RABBIT, "maxx_c"), field=(), deck=DECK, extra=EXTRA, gy=(), banished=()):
    s = GameState(deck_known=True)
    for zone, ids in (("hand", hand), ("monster", field), ("deck", deck), ("extra", extra), ("gy", gy),
                      ("banished", banished)):
        for cid in ids:
            s.add(cid, zone)
    return s


def ids(s, *zones):
    return sorted(c.card_id for c in s.at(zones) if c.card_id)


def uid(s, cid, *zones):
    return next(c.uid for c in s.at(zones or ("monster", "emz")) if c.card_id == cid)


class Play:
    """Takes exactly the named legal action; a chain resolves only when told to."""

    def __init__(self, state):
        self.s = state

    def do(self, card, kind="effect", effect="", using=(), picks=(), cost=(), targets=(), resolve=True):
        def names(uids):
            return sorted(self.s.cards[u].card_id or "?" for u in uids)

        for a in rules.legal_actions(CARDS, self.s):
            if (a.card_id, a.kind, a.effect_id) != (card, kind, effect):
                continue
            chosen = [u for group in a.picks for u in group]
            if (names(a.materials), names(chosen), names(a.paid), names(a.targets)) == (
                    sorted(using), sorted(picks), sorted(cost), sorted(targets)):
                self.s = rules.perform(CARDS, self.s, a)
                if resolve and self.s.chain:
                    self.s = rules.resolve_chain(CARDS, self.s)
                return self
        raise AssertionError(f"not offered: {card} {kind} {effect} {using} {picks} {cost} {targets}")


def rabbit_line():
    """MALISS_KNOWLEDGE.md 3.1, steps 1 to 29. Yields (step, Play) after each step."""
    p = Play(board())
    yield 1, p.do(RABBIT, "normal_summon")
    yield 2, p.do(RABBIT, effect="set", picks=[TB11])
    yield 3, p.do(TB11, effect="use", cost=[RABBIT], picks=[DORMOUSE])
    yield 4, p.do(RABBIT, effect="return", picks=[RABBIT])
    yield 5, p.do("haggard_lizardose", "extra_summon", using=[RABBIT, DORMOUSE])
    yield 6, p.do("haggard_lizardose", effect="banish", cost=[DORMOUSE])
    yield 7, p.do(DORMOUSE, effect="return", picks=[DORMOUSE])
    yield 8, p.do(DORMOUSE, effect="banish", picks=[CHESSY])
    yield 9, p.do(CHESSY, effect="return", picks=[CHESSY])
    yield 10, p.do(BINDER, "extra_summon", using=[DORMOUSE, "haggard_lizardose"])
    yield 11, p.do(BINDER, effect="clean", targets=[TB11])
    yield 12, p.do(BINDER, effect="set", picks=[MTP07])
    yield 13, p.do(MTP07, effect="use", cost=[BINDER], picks=[HARE])
    yield 14, p.do(BINDER, effect="return", picks=[BINDER])
    yield 15, p.do("cyberse_wicckid", "extra_summon", using=[BINDER, CHESSY])
    yield 16, p.do(HARE, effect="hop", cost=[MTP07], picks=[HARE])
    yield 17, p.do("link_decoder", "extra_summon", using=[HARE])
    yield 18, p.do("cyberse_wicckid", effect="tuner", cost=[HARE], picks=["backup_ignister"])
    yield 19, p.do(HARE, effect="return", targets=[HARE])
    yield 20, p.do("backup_ignister", effect="arrive", picks=["backup_ignister"])
    yield 21, p.do("backup_ignister", effect="search", picks=["wizard_ignister", HARE])
    yield 22, p.do("wizard_ignister", effect="arrive", targets=[CHESSY], picks=["wizard_ignister"])
    yield 23, p.do(CRYPTER, "extra_summon", using=[CHESSY, "wizard_ignister", "link_decoder"])
    yield 24, p.do("link_decoder", effect="return", picks=["link_decoder"])
    yield 25, p.do("transcode_talker", "extra_summon", using=["cyberse_wicckid", "backup_ignister"])
    yield 26, p.do(CRYPTER, effect="shuffle", targets=[MTP07], picks=[CRYPTER])
    yield 27, p.do(CRYPTER, effect="return", picks=[CRYPTER])
    yield 28, p.do("allied_code_talker", "extra_summon", using=[CRYPTER, "transcode_talker", "link_decoder"])
    yield 29, p.do("allied_code_talker", effect="fill", picks=["transcode_talker", BINDER])


def after(step) -> GameState:
    return next(p.s for n, p in rabbit_line() if n == step)


def replan(state):
    began = time.monotonic()
    result = solver.solve(CARDS, state, GOALS)
    took = time.monotonic() - began
    print(f"replan {took:.3f} s, {result['nodes']} nodes, stopped {result['stopped']}")
    assert took < 2.0
    return result


def test_the_data_loads_and_says_what_it_does_not_cover(tmp_path):
    db = KnowledgeDB(tmp_path / "k.db")
    report = db.import_json(maliss.import_data())
    assert report["problems"] == {} and report["banlists"] == 2
    db.close()
    assert not any(c["confirmed_in_game"] for c in CARDS.values())
    assert maliss.status(TB11) == "partial" and maliss.status(BINDER) == "supported"
    assert maliss.status("maliss_in_the_mirror") == maliss.status("nibiru") == "unsupported"
    limits = solver.solve(CARDS, board(hand=["maliss_in_the_mirror"]), GOALS, deadline_s=0)
    assert rules.legal_actions(CARDS, board(hand=["maliss_in_the_mirror"], extra=[])) == []
    assert limits["nodes"] <= 1
    ban = maliss.banlist_data()
    assert ban["status"] == "UNVERIFIED" and set(ban["banlists"][0]["limits"]) <= set(CARDS)
    lists = [formats.Banlist.make(b["effective"], b["limits"]) for b in ban["banlists"]]
    deck = formats.validate_deck([RABBIT, RABBIT], ["maliss_red_ransom"], CARDS, lists, date(2026, 12, 29))
    assert f"{RABBIT}: 2 copies, limit 1" in deck["errors"]
    assert "maliss_red_ransom: 1 copies, limit 0" in deck["errors"]


def test_white_rabbit_line_replays_to_the_reported_board():
    for step, p in rabbit_line():
        pass
    assert step == 29
    assert ids(p.s, "monster", "emz") == sorted(["allied_code_talker", "transcode_talker", BINDER])
    assert "link_decoder" in ids(p.s, "banished")           # banished when it left the field
    assert p.s.lp[0] == 8000 - 300 * 4 - 900 * 2


def test_traps_wait_a_turn_unless_the_early_cost_is_paid():
    p = Play(board(hand=[TB11]))
    p.do(TB11, "set")
    assert not rules.legal_actions(CARDS, p.s)              # no Maliss monster to banish
    p.s.new_turn()
    p.s.phase = "main1"
    p.do(TB11, effect="use", picks=[DORMOUSE])
    assert DORMOUSE in ids(p.s, "monster") and TB11 in ids(p.s, "gy")
    in_hand = board(hand=[TB11], field=[RABBIT])
    assert [a.kind for a in rules.legal_actions(CARDS, in_hand) if a.card_id == TB11] == ["set"]


def test_main_extenders():
    hop = Play(board(hand=[HARE], gy=[CHESSY]))
    hop.do(HARE, effect="hop", cost=[CHESSY], picks=[HARE], resolve=False)
    hop.s = rules.resolve_chain(CARDS, hop.s)
    hop.do(CHESSY, effect="return", picks=[CHESSY])         # the cost's own banish effect
    assert ids(hop.s, "monster") == sorted([HARE, CHESSY])

    wolf = Play(board(hand=["bystial_magnamhut"], gy=[RABBIT]))
    wolf.do("bystial_magnamhut", effect="arrive", targets=[RABBIT], picks=["bystial_magnamhut"])
    wolf.do(RABBIT, effect="return", picks=[RABBIT])
    assert ids(wolf.s, "monster") == sorted(["bystial_magnamhut", RABBIT])

    sarc = Play(board(hand=["gold_sarcophagus"]))
    sarc.do("gold_sarcophagus", effect="use", picks=[DORMOUSE])
    sarc.do(DORMOUSE, effect="return", picks=[DORMOUSE])
    assert ids(sarc.s, "monster") == [DORMOUSE]

    field = Play(board(hand=["maliss_underground"]))
    field.do("maliss_underground", effect="use", picks=[DORMOUSE])
    field.do(DORMOUSE, effect="return", picks=[DORMOUSE])
    assert ids(field.s, "field") == ["maliss_underground"]


@pytest.mark.parametrize("step, card", [(1, RABBIT), (7, DORMOUSE)])
@pytest.mark.parametrize("source", ["Effect Veiler", "Infinite Impermanence"])
def test_veiler_or_impermanence(step, card, source):
    state = after(step)
    state = rules.interrupt(CARDS, state, "negate_monster", uid=uid(state, card))
    assert not [a for a in rules.legal_actions(CARDS, state) if a.card_id == card and a.effect_id
                and state.cards[a.uid].zone == "monster"], source
    assert replan(state)["lines"]
    state.new_turn()
    assert not any(c.negated for c in state.cards.values())


def test_impermanence_on_the_chain_negates_the_effect():
    p = Play(after(1))
    p.do(RABBIT, effect="set", picks=[TB11], resolve=False)
    state = rules.interrupt(CARDS, p.s, "negate_monster", uid=uid(p.s, RABBIT))
    assert TB11 in ids(state, "deck")
    assert replan(state)["lines"]


@pytest.mark.parametrize("step, card, effect, kept", [
    (2, TB11, "use", DORMOUSE), (17, "cyberse_wicckid", "tuner", "backup_ignister")])
def test_ash_blossom(step, card, effect, kept):
    p = Play(after(step))
    cost = [RABBIT] if card == TB11 else [HARE]
    p.do(card, effect=effect, cost=cost, picks=[kept], resolve=False)
    state = rules.interrupt(CARDS, p.s, "negate_effect")
    assert kept in ids(state, "deck")
    assert cost[0] in ids(state, "banished")                # the cost stays paid
    assert replan(state)["lines"]


def test_droll_stops_adding_from_the_deck_but_not_setting():
    state = rules.interrupt(CARDS, after(13), "droll")
    result = replan(state)
    assert result["lines"]
    for line in result["lines"]:
        assert ids(line.state, "deck").count("backup_ignister") == 1    # Wicckid's search is dead
    fresh = rules.interrupt(CARDS, board(hand=["cynet_mining", "maxx_c"]), "droll")
    assert not [a for a in rules.legal_actions(CARDS, fresh) if a.card_id == "cynet_mining" and a.effect_id]
    p = Play(after(1))
    p.do(RABBIT, effect="set", picks=[TB11], resolve=False)
    assert TB11 in ids(rules.interrupt(CARDS, p.s, "droll"), "spell")


def test_nibiru_after_five_summons():
    with pytest.raises(ValueError):
        rules.interrupt(CARDS, after(5), "nibiru")
    state = rules.interrupt(CARDS, after(12), "nibiru")
    assert ids(state, "monster", "emz") == [] and len(state.monsters()) == 1     # the Token
    assert MTP07 in ids(state, "spell")
    replan(state)                                           # nothing left to banish this turn
    state.new_turn()
    state.phase = "main1"
    assert any(a.card_id == MTP07 for a in rules.legal_actions(CARDS, state))


def test_opening_hand_search_is_inside_two_seconds():
    result = replan(board())
    best = result["lines"][0]
    assert any(c.card_id in (BINDER, CRYPTER, "cyberse_wicckid", "allied_code_talker")
               for c in best.state.monsters())
    assert "assumes no opponent response; replan if one happens" in best.limits
    assert "card rules are unconfirmed in the game" in best.limits
