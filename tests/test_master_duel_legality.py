"""Future Sight: plays the game would refuse are not offered. Made-up cards, then the Maliss data."""

import pytest

from modules.master_duel import rules, solver
from modules.master_duel.archetypes import maliss
from modules.master_duel.state import GameState

MALISS = maliss.CARDS
RABBIT, DORMOUSE, CHESSY, HARE = ("maliss_white_rabbit", "maliss_dormouse", "maliss_chessy_cat",
                                  "maliss_march_hare")
TB11, MTP07, BINDER, CRYPTER = "maliss_tb_11", "maliss_mtp_07", "maliss_white_binder", "maliss_hearts_crypter"


def mon(cid, *effects, **extra):
    return {"id": cid, "name": cid.title(), "kind": "monster", "level": 4, "verified": True,
            "effects": [{"id": "e", **e} for e in effects], **extra}


def spell(cid, actions, **effect):
    return {"id": cid, "name": cid.title(), "kind": "spell", "verified": True,
            "effects": [{"id": "e", "type": "activate", "actions": actions, **effect}]}


def deck(*cards):
    return {c["id"]: c for c in cards}


def put(s, cid, zone, **more):
    return s.add(cid, zone, **more)


def offered(cards, s, cid, effect=None):
    return [a for a in rules.legal_actions(cards, s)
            if a.card_id == cid and (effect is None or a.effect_id == effect)]


def act(cards, s, cid, effect=None, resolve=True, **want):
    """Take the first legal action of that card whose picks and targets include the wanted uids."""
    for a in offered(cards, s, cid, effect):
        chosen = {u for g in a.picks for u in g}
        if set(want.get("picks", ())) <= chosen and set(want.get("targets", ())) <= set(a.targets):
            s = rules.perform(cards, s, a)
            return rules.resolve_chain(cards, s) if resolve and s.chain else s
    raise AssertionError(f"not offered: {cid} {effect} {want}")


# ── Engine ───────────────────────────────────────────────────────────

def test_a_declined_trigger_is_gone_once_the_opponent_acts():
    cards = deck(mon("scout", {"type": "trigger", "when": "normal_summoned",
                               "actions": [{"kind": "damage", "amount": 100}]}))
    s = GameState()
    put(s, "scout", "hand")
    s = act(cards, s, "scout", "")
    assert offered(cards, s, "scout", "e")
    assert not offered(cards, rules.interrupt(cards, s, "droll"), "scout", "e")


def test_a_card_that_moved_does_not_summon_itself_from_somewhere_else():
    cards = deck(mon("ghost", {"type": "trigger", "when": "banished",
                               "actions": [{"kind": "special_summon", "self": True}]}),
                 spell("purge", [{"kind": "banish"}]))
    s = GameState()
    put(s, "purge", "hand")
    ghost = put(s, "ghost", "deck")
    s = act(cards, act(cards, s, "purge"), "ghost", resolve=False)
    rules.move(cards, s, ghost, "hand")                     # another link moved it first
    s = rules.resolve_chain(cards, s)
    assert s.cards[ghost].zone == "hand"


def test_a_resolving_spell_or_trap_does_not_choose_itself():
    cards = deck(spell("storm", [{"kind": "banish", "from": ["spell"], "owner": "any"}]))
    s = GameState()
    storm = put(s, "storm", "hand")
    assert not offered(cards, s, "storm")
    other = put(s, None, "spell", player=1, position="facedown")
    assert [a.picks for a in offered(cards, s, "storm")] == [((other,),)]
    assert storm not in {u for a in offered(cards, s, "storm") for g in a.picks for u in g}


def test_an_extra_deck_monster_goes_back_to_the_extra_deck_not_the_hand():
    cards = deck(mon("boss", subtype="link", link=2), mon("pawn"),
                 spell("fetch", [{"kind": "add_to_hand", "target": True}], target={"zone": ["gy"]}),
                 spell("bounce", [{"kind": "add_to_hand", "target": True}], target={"zone": ["monster"]}))
    s = GameState()
    boss, pawn = put(s, "boss", "gy", proper=True), put(s, "pawn", "gy")
    put(s, "fetch", "hand")
    assert [a.targets for a in offered(cards, s, "fetch")] == [(pawn,)]
    rules.move(cards, s, boss, "monster")
    put(s, "bounce", "hand")
    s = act(cards, s, "bounce", targets=[boss])
    assert s.cards[boss].zone == "extra" and not s.cards[boss].proper


def test_a_face_down_card_is_not_picked_by_what_it_is():
    cards = deck(mon("dragon", race="dragon"),
                 spell("slay", [{"kind": "destroy", "target": True}],
                       target={"zone": ["monster"], "owner": "opponent", "filter": {"race": "dragon"}}),
                 spell("purge", [{"kind": "banish", "from": ["monster"], "owner": "opponent",
                                  "filter": {"race": "dragon"}}]))
    s = GameState()
    put(s, "slay", "hand")
    put(s, "purge", "hand")
    hidden = put(s, "dragon", "monster", player=1, position="facedown", confidence="inferred")
    assert not rules._effect_actions(cards, s, s.cards[1], cards["slay"]["effects"][0])
    assert not offered(cards, s, "purge")
    rules.move(cards, s, hidden, "monster", 0)              # face-up now
    assert offered(cards, s, "slay") and offered(cards, s, "purge")


def test_a_card_that_would_be_banished_cannot_be_sent_to_the_graveyard_as_a_cost():
    cards = deck(mon("body"), spell("trade", [{"kind": "damage", "amount": 1}],
                                    cost=[{"kind": "send", "from": ["monster"]}]))
    s = GameState()
    put(s, "body", "monster", banish_on_leave=True)
    put(s, "trade", "hand")
    assert not offered(cards, s, "trade")


def test_a_lock_on_normal_summons_looks_back_too():
    cards = deck(mon("pawn"), spell("vow", [{"kind": "damage", "amount": 1}],
                                    locks=[{"kind": "no_normal_summon"}]))
    s = GameState()
    put(s, "pawn", "hand")
    put(s, "vow", "hand")
    assert offered(cards, s, "vow")
    assert not offered(cards, act(cards, s, "pawn"), "vow")
    late = spell("late", [{"kind": "damage", "amount": 1}], locks=[{"kind": "no_deck_add"}])
    assert rules.validate_card(late)                        # adds made earlier are not recorded


def test_a_draw_needs_that_many_cards_in_a_known_deck():
    cards = deck(mon("pawn"), spell("greed", [{"kind": "draw", "count": 2}]))
    s = GameState(deck_known=True)
    put(s, "greed", "hand")
    put(s, "pawn", "deck")
    assert not offered(cards, s, "greed")
    put(s, "pawn", "deck")
    assert offered(cards, s, "greed")


def test_destroy_is_only_reported_for_a_card_on_the_field():
    cards = deck(mon("pawn"))
    s = GameState()
    with pytest.raises(ValueError):
        rules.interrupt(cards, s, "destroy", uid=put(s, "pawn", "hand"))
    with pytest.raises(ValueError):
        rules.interrupt(cards, s, "banish", uid=put(s, "pawn", "deck"))
    rules.interrupt(cards, s, "banish", uid=put(s, "pawn", "gy"))


# ── Solver ───────────────────────────────────────────────────────────

DRAWER = deck(
    mon("prize"), spell("greed", [{"kind": "draw", "count": 1}]),
    spell("finder", [{"kind": "search", "filter": {"id": "prize"}}], conditions=[{"kind": "gy_has"}]))
PRIZE = [{"filter": {"id": "prize"}, "weight": 10}]


def test_a_search_after_a_draw_says_the_card_may_have_been_drawn():
    s = GameState(deck_known=True)
    for cid, zone in (("greed", "hand"), ("finder", "hand"), ("prize", "deck"), ("greed", "deck")):
        put(s, cid, zone)
    best = solver.solve(DRAWER, s, PRIZE)["lines"][0]
    assert any("Finder" in t for t in best.text)
    assert "assumes the chosen cards are still in your deck" in best.limits
    put(s, "greed", "gy")                                   # now it can search first
    first = next(line for line in solver.solve(DRAWER, s, PRIZE, top=50)["lines"]
                 if "Finder" in line.text[0])
    assert "assumes the chosen cards are still in your deck" not in first.limits


def test_a_search_cut_at_its_depth_does_not_call_itself_complete():
    s = GameState(deck_known=True)
    for _ in range(3):
        put(s, "greed", "hand")
        put(s, "greed", "deck")
    put(s, "prize", "hand")
    cut = solver.solve(DRAWER, s, PRIZE, max_depth=1)
    assert cut["stopped"] == "depth" and "stopped early" in cut["lines"][0].limits[-1]
    assert solver.solve(DRAWER, s, PRIZE)["stopped"] == "complete"


def test_paying_with_an_inferred_card_is_said():
    cards = deck(mon("pawn"), mon("prize", {"type": "ignition", "location": ["hand"],
                                            "cost": [{"kind": "discard"}],
                                            "actions": [{"kind": "special_summon", "self": True}]},
                                  no_normal_summon=True))
    s = GameState(normal_summon_used=True)
    put(s, "prize", "hand")
    put(s, "pawn", "hand", confidence="inferred")
    line = solver.solve(cards, s, PRIZE)["lines"][0]
    assert "relies on cards that were inferred, not seen" in line.limits


def test_a_line_does_not_end_on_a_waiting_mandatory_trigger():
    cards = deck(mon("must", {"type": "trigger", "when": "normal_summoned", "mandatory": True,
                              "actions": [{"kind": "damage", "amount": 1}]}))
    s = GameState()
    put(s, "must", "hand")
    lines = solver.solve(cards, s)["lines"]
    assert lines and all(not rules.pending_mandatory(cards, line.state) for line in lines)


def test_writing_the_lines_out_stays_inside_two_seconds(monkeypatch):
    """A clock that only moves when the rules are asked: 40 ms each, as on a full board."""
    clock = [0.0]
    asked = solver._actions

    def slow(cards, s, known):
        clock[0] += 0.04
        return asked(cards, s, known)

    monkeypatch.setattr(solver, "_actions", slow)
    monkeypatch.setattr(solver.time, "monotonic", lambda: clock[0])
    s = GameState(deck_known=True)
    for zone, ids in (("hand", (RABBIT, HARE, "cynet_mining")), ("deck", (TB11, MTP07, DORMOUSE, CHESSY)),
                      ("extra", ("haggard_lizardose", BINDER, "cyberse_wicckid", "splash_mage"))):
        for cid in ids:
            put(s, cid, zone)
    result = solver.solve(MALISS, s, maliss.GOALS)
    assert result["stopped"] == "deadline" and result["lines"]
    assert result["seconds"] < 1.85


# ── Maliss data against MALISS_KNOWLEDGE.md ──────────────────────────

def tb11(pick):
    s = GameState(deck_known=True)
    put(s, TB11, "spell", position="facedown")
    for cid in (RABBIT, DORMOUSE, CHESSY, MTP07):
        put(s, cid, "deck")
    return act(MALISS, s, TB11, picks=[c.uid for c in s.at("deck") if c.card_id == pick])


def test_tb11_monster_cannot_activate_its_effects_that_turn():
    s = tb11(DORMOUSE)
    assert not offered(MALISS, s, DORMOUSE)
    s.new_turn()
    s.phase = "main1"
    assert offered(MALISS, s, DORMOUSE, "banish")
    assert not offered(MALISS, tb11(RABBIT), RABBIT)        # its summon trigger neither
    s = tb11(DORMOUSE)                                      # it is a new monster after leaving
    s = rules.interrupt(MALISS, s, "banish", uid=s.monsters()[0].uid)
    s = act(MALISS, s, DORMOUSE, "return")
    assert offered(MALISS, s, DORMOUSE, "banish")


@pytest.mark.parametrize("card, zone", [("splash_mage", "emz"), ("wizard_ignister", "hand")])
def test_a_link_monster_is_not_revived_in_defense(card, zone):
    s = GameState()
    put(s, "cyberse_wicckid", "emz")
    put(s, card, zone)
    link, pawn = put(s, "link_decoder", "gy", proper=True), put(s, CHESSY, "gy")
    assert {a.targets for a in offered(MALISS, s, card) if a.kind == "effect"} == {(pawn,)}
    assert link


@pytest.mark.parametrize("card", ["backup_ignister", "wizard_ignister"])
def test_ignister_needs_a_cyberse_that_came_from_the_extra_deck(card):
    s = GameState()
    put(s, "link_decoder", "monster", proper=True)          # it may have come back from the Graveyard
    put(s, card, "hand")
    put(s, CHESSY, "gy")
    assert not offered(MALISS, s, card, "arrive")
    put(s, "cyberse_wicckid", "emz")                        # only an Extra Deck summon goes there
    assert offered(MALISS, s, card, "arrive")


def test_ignister_after_a_link_summon_and_after_that_link_came_back():
    s = GameState()
    for cid in (RABBIT, CHESSY):
        put(s, cid, "monster")
    put(s, None, "emz", player=1)
    put(s, None, "emz", player=1)
    put(s, "transcode_talker", "monster", proper=True)      # its arrows point into the main zones
    put(s, BINDER, "extra")
    put(s, "splash_mage", "extra")
    put(s, "backup_ignister", "hand")
    s = act(MALISS, s, "splash_mage", "")
    splash = next(c for c in s.monsters() if c.card_id == "splash_mage")
    assert offered(MALISS, s, "backup_ignister", "arrive")
    rules.move(MALISS, s, splash.uid, "gy")
    rules._special(MALISS, s, splash.uid, "monster")
    assert not offered(MALISS, s, "backup_ignister", "arrive")


def test_splash_mage_negation_lasts_while_impermanence_ends():
    s = GameState()
    put(s, "splash_mage", "emz")
    dormouse = put(s, DORMOUSE, "gy")
    put(s, CHESSY, "deck")
    s = act(MALISS, s, "splash_mage", targets=[dormouse])
    s.new_turn()
    s.phase = "main1"
    assert not offered(MALISS, s, DORMOUSE)
    t = GameState()
    uid = put(t, DORMOUSE, "monster")
    put(t, CHESSY, "deck")
    t = rules.interrupt(MALISS, t, "negate_monster", uid=uid)
    assert not offered(MALISS, t, DORMOUSE)
    t.new_turn()
    t.phase = "main1"
    assert offered(MALISS, t, DORMOUSE)


def test_mtp07_does_not_banish_itself():
    s = GameState()
    trap = put(s, MTP07, "spell", position="facedown")
    put(s, BINDER, "monster", proper=True)
    put(s, HARE, "deck")
    uses = offered(MALISS, s, MTP07)
    assert uses and trap not in {u for a in uses for g in a.picks for u in g}


def test_allied_fills_every_zone_it_can_and_needs_something_to_revive():
    def summoned(*gy):
        s = GameState()
        for cid in (CRYPTER, "transcode_talker", "link_decoder"):
            put(s, cid, "monster", proper=True)
        put(s, "allied_code_talker", "extra")
        for cid in gy:
            put(s, cid, "gy", proper=True)
        return next(rules.perform(MALISS, s, a) for a in offered(MALISS, s, "allied_code_talker")
                    if a.zone == "emz" and len(a.materials) == 3)

    # Transcode was a material, so with Binder there are two monsters for three zones.
    fills = offered(MALISS, summoned(BINDER), "allied_code_talker", "fill")
    assert fills and all(sum(map(len, a.picks)) == 2 for a in fills)
    s = summoned()
    for c in s.at("gy"):
        if c.card_id == "transcode_talker":
            s.cards.pop(c.uid)
    assert not offered(MALISS, s, "allied_code_talker", "fill")


def test_a_token_is_gone_when_it_leaves_and_pays_for_nothing_but_a_tribute():
    cards = deck(spell("trade", [{"kind": "damage", "amount": 1}], cost=[{"kind": "send", "from": ["monster"]}]))
    s = GameState(special_log=(("x", False),) * 5)
    put(s, "trade", "hand")
    s = rules.interrupt(cards, s, "nibiru")
    token = s.monsters()[0].uid
    assert not offered(cards, s, "trade")
    s = rules.interrupt(cards, s, "destroy", uid=token)
    assert token not in s.cards and not s.at("gy")


def test_a_ritual_monster_is_neither_normal_summoned_nor_revived():
    cards = deck(mon("rite", subtype="ritual"),
                 spell("raise", [{"kind": "special_summon", "from": ["gy", "hand"]}]))
    s = GameState()
    for zone in ("hand", "gy"):
        put(s, "rite", zone)
    put(s, "raise", "hand")
    assert not rules.legal_actions(cards, s)


def test_more_choices_than_are_listed_is_not_a_complete_search():
    cards = deck(*[mon(f"m{i}") for i in range(rules.MAX_CHOICES + 6)],
                 spell("finder", [{"kind": "search"}]))
    s = GameState(deck_known=True, normal_summon_used=True)
    put(s, "finder", "hand")
    for i in range(rules.MAX_CHOICES + 6):
        put(s, f"m{i}", "deck")
    assert solver.solve(cards, s, [{"filter": {"id": "m1"}, "zone": ["hand"]}])["stopped"] == "choices"
