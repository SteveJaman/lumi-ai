"""Future Sight rules, knowledge and formats. Every card here is made up."""

from datetime import date

import pytest

from modules.master_duel import formats, rules
from modules.master_duel.knowledge import KnowledgeDB
from modules.master_duel.state import GameState


def mon(cid, level=4, **extra):
    return {"id": cid, "name": cid.title(), "kind": "monster", "level": level, "verified": True, **extra}


def spell(cid, actions, **effect):
    return {"id": cid, "name": cid.title(), "kind": "spell", "verified": True,
            "effects": [{"id": "e", "type": "activate", "actions": actions, **effect}]}


def extra(cid, subtype, summon, **more):
    return {"id": cid, "name": cid.title(), "kind": "monster", "subtype": subtype, "summon": summon,
            "verified": True, **more}


CARDS = {c["id"]: c for c in [
    mon("pebble"), mon("twin"), mon("chime", 2, tuner=True), mon("giant", 7), mon("mid", 5),
    spell("finder", [{"kind": "search", "filter": {"id": "pebble"}}],
          opt={"scope": "name", "counts": "activation"}),
    spell("strict", [{"kind": "search", "filter": {"id": "pebble"}}], opt={"scope": "name"}),
    spell("locker", [{"kind": "search", "filter": {"id": "pebble"}}],
          locks=[{"kind": "extra_deck", "allow": {"subtype": "xyz"}}]),
    extra("knot", "link", {"min": 2}, link=2, arrows=["bl", "br"]),
    extra("crown", "link", {"min": 2}, link=4),
    extra("orbit", "xyz", {"min": 2, "max": 2}, rank=4),
    extra("song", "synchro", {}, level=6),
    {"id": "mystery", "name": "Mystery", "kind": "monster", "level": 4},
    {"id": "odd", "name": "Odd", "kind": "monster", "level": 4, "verified": True,
     "effects": [{"id": "e", "type": "ignition", "actions": [{"kind": "flip_the_table"}]}]},
]}


def board(hand=(), field=(), deck=(), extra_deck=()):
    s = GameState()
    for zone, ids in (("hand", hand), ("monster", field), ("deck", deck), ("extra", extra_deck)):
        for cid in ids:
            s.add(cid, zone)
    return s


def acts(s, card_id, kind=None):
    return [a for a in rules.legal_actions(CARDS, s)
            if a.card_id == card_id and (kind is None or a.kind == kind)]


def test_unsupported_cards_offer_nothing():
    s = board(hand=["mystery", "odd", "not-in-db"])
    assert rules.legal_actions(CARDS, s) == []
    assert rules.validate_card(CARDS["odd"])


def test_normal_summon_once_with_tributes_and_phase():
    s = board(hand=["pebble", "mid", "giant"], field=["twin"])
    assert acts(s, "pebble") and not acts(s, "giant")
    assert len(acts(s, "mid")[0].materials) == 1
    after = rules.perform(CARDS, s, acts(s, "pebble")[0])
    assert not acts(after, "mid")
    s.set_phase("battle")
    assert rules.legal_actions(CARDS, s) == []


def test_link_xyz_and_synchro_materials():
    assert rules.materials_ok(CARDS, CARDS["knot"], ["pebble", "twin"])
    assert not rules.materials_ok(CARDS, CARDS["knot"], ["pebble"])
    assert rules.materials_ok(CARDS, CARDS["crown"], ["knot", "pebble", "twin"])
    assert not rules.materials_ok(CARDS, CARDS["crown"], ["knot", "pebble"])
    assert rules.materials_ok(CARDS, CARDS["orbit"], ["pebble", "twin"])
    assert not rules.materials_ok(CARDS, CARDS["orbit"], ["pebble", "chime"])
    assert not rules.materials_ok(CARDS, CARDS["orbit"], ["pebble", "knot"])
    assert rules.materials_ok(CARDS, CARDS["song"], ["pebble", "chime"])
    assert not rules.materials_ok(CARDS, CARDS["song"], ["pebble", "twin"])


def test_xyz_keeps_materials_until_it_leaves():
    s = board(field=["pebble", "twin"], extra_deck=["orbit"])
    after = rules.perform(CARDS, s, acts(s, "orbit")[0])
    assert len(after.at("overlay")) == 2 and not after.at("gy")
    boss = after.monsters()[0]
    gone = rules.interrupt(CARDS, after, "destroy", uid=boss.uid)
    assert len(gone.at("gy")) == 3 and not gone.at("overlay")


def test_link_needs_the_extra_monster_zone_or_an_arrow():
    s = board(field=["pebble", "twin"], extra_deck=["knot"])
    boss = s.add("knot", "emz")
    kept = [a.zone for a in acts(s, "knot", "extra_summon") if boss not in a.materials]
    assert kept == ["monster"]                                  # an arrow points there
    s = board(field=["pebble", "twin"], extra_deck=["knot"])
    other = s.add("crown", "emz")                               # no arrows
    assert not [a for a in acts(s, "knot", "extra_summon") if other not in a.materials]


def test_negated_activation_and_negated_effect_treat_once_per_turn_differently():
    for card, negate, again in (("finder", "negate_activation", True), ("finder", "negate_effect", False),
                                ("strict", "negate_activation", False)):
        s = board(hand=[card, card], deck=["pebble"])
        chained = rules.perform(CARDS, s, acts(s, card)[0])
        after = rules.interrupt(CARDS, chained, negate)
        assert not [c for c in after.at("hand") if c.card_id == "pebble"]
        assert len(after.at("gy")) == 1
        assert bool(acts(after, card)) is again


def test_spell_speed_limits_responses():
    s = board(hand=["finder", "strict"], deck=["pebble", "pebble"])
    chained = rules.perform(CARDS, s, acts(s, "finder")[0])
    assert rules.legal_actions(CARDS, chained) == []        # speed 1 cannot respond
    with pytest.raises(ValueError):
        rules.interrupt(CARDS, chained, "negate_effect", speed=1)
    with pytest.raises(ValueError):
        rules.interrupt(CARDS, s, "negate_effect")


def test_locks_bind_both_ways():
    s = board(hand=["locker"], field=["pebble", "twin"], deck=["pebble"], extra_deck=["knot", "orbit"])
    after = rules.resolve_chain(CARDS, rules.perform(CARDS, s, acts(s, "locker")[0]))
    assert acts(after, "orbit") and not acts(after, "knot")
    linked = rules.perform(CARDS, s, acts(s, "knot")[0])
    assert not acts(linked, "locker")


def test_knowledge_keeps_provenance_and_refuses_unknown_rules(tmp_path):
    db = KnowledgeDB(tmp_path / "k.db")
    data = {"source": "made up", "retrieved": "2026-12-29", "cards": list(CARDS.values()),
            "banlists": [{"effective": "2026-12-01", "limits": {"pebble": 1}}]}
    report = db.import_json(data)
    assert "odd" in report["problems"] and db.provenance("odd")["status"] == "descriptive"
    assert not rules.supported(db.cards(), "odd") and rules.supported(db.cards(), "pebble")
    assert db.provenance("pebble")["source"] == "made up"
    db.import_json({"source": "text only", "retrieved": "2026-12-30",
                    "cards": [{"id": "pebble", "name": "Pebble", "text": "..."}]})
    assert db.provenance("pebble")["status"] == "verified"
    assert db.banlists()[0].limits == {"pebble": 1}
    with pytest.raises(ValueError):
        db.import_json({"cards": []})
    db.close()


def test_deck_validation_uses_the_list_in_effect():
    lists = [formats.Banlist.make("2026-01-01", {}), formats.Banlist.make("2026-12-01", {"pebble": 1})]
    cards = {f"c{i}": mon(f"c{i}") for i in range(13)}
    cards["pebble"] = mon("pebble")
    main = [f"c{i}" for i in range(13) for _ in range(3)] + ["pebble", "pebble"]
    assert formats.validate_deck(main, [], cards, lists, date(2026, 6, 1))["ok"]
    late = formats.validate_deck(main, [], cards, lists, date(2026, 12, 29))
    assert late["errors"] == ["pebble: 2 copies, limit 1"]
    assert not formats.validate_deck(main, [], cards, lists, date(2025, 1, 1))["ok"]
    assert not formats.validate_deck(main[:39], ["c0"], cards, lists, date(2026, 6, 1))["ok"]


def banished_trigger(cid, **extra_keys):
    return mon(cid, effects=[{"id": "back", "type": "trigger", "when": "banished",
                              "actions": [{"kind": "damage", "amount": 100}], **extra_keys}])


def test_mandatory_triggers_are_chained_first_and_cannot_be_skipped():
    cards = {c["id"]: c for c in [
        banished_trigger("must", mandatory=True), banished_trigger("may"),
        spell("purge", [{"kind": "banish"}, {"kind": "banish"}])]}
    s = GameState()
    s.add("purge", "hand")
    s.add("may", "deck")
    s.add("must", "deck")
    purge = next(a for a in rules.legal_actions(cards, s) if len({u for g in a.picks for u in g}) == 2)
    after = rules.resolve_chain(cards, rules.perform(cards, s, purge))
    assert [a.card_id for a in rules.legal_actions(cards, after)] == ["must"]
    first = rules.perform(cards, after, rules.legal_actions(cards, after)[0])
    assert [a.card_id for a in rules.legal_actions(cards, first)] == ["may"]      # optional joins after
    assert rules.resolve_chain(cards, first).lp[1] == 7900
    waiting = rules.perform(cards, s, purge)                                      # before it resolves
    assert rules.resolve_chain(cards, waiting).ready
    with pytest.raises(ValueError):
        rules.resolve_chain(cards, after)


def test_a_response_on_an_empty_chain_means_waiting_triggers_were_declined():
    """Your triggers are chained before the opponent may start a chain of their own."""
    cards = {c["id"]: c for c in [banished_trigger("may"), spell("purge", [{"kind": "banish"}])]}
    s = GameState()
    s.add("purge", "hand")
    s.add("may", "deck")
    after = rules.resolve_chain(cards, rules.perform(cards, s, rules.legal_actions(cards, s)[0]))
    assert after.ready and rules.interrupt(cards, after, "droll").ready == ()
    chained = rules.perform(cards, after, rules.legal_actions(cards, after)[0])
    assert rules.interrupt(cards, chained, "droll").lp[1] == rules.resolve_chain(cards, chained).lp[1]
