"""
Maliss rule data, from the paraphrases in docs/future-sight/MALISS_KNOWLEDGE.md. No card text.

"verified" means rules.py may execute the data. It does NOT mean the card was checked in the game:
none of them was, so every card says confirmed_in_game False. "unmodelled" names what is left out.
A card with verified False is unsupported and is never acted on.
"""

from __future__ import annotations

MAIN = ["main1", "main2"]
MALISS = {"archetype": "maliss"}
MALISS_MONSTER = {"archetype": "maliss", "kind": "monster"}
CYBERSE = {"race": "cyberse"}
CYBERSE_MONSTER = {"race": "cyberse", "kind": "monster"}
NAME_OPT = {"scope": "name"}                              # spent even when negated
ACTIVATION_OPT = {"scope": "name", "counts": "activation"}
ONLY_EXTRA_LINKS = [{"kind": "extra_deck", "allow": {"subtype": "link"}}]
ONLY_CYBERSE = {"kind": "special_summon", "allow": CYBERSE}
# Both revivals are in Defense Position, which a Link Monster (no Level) cannot be in.
HAS_LEVEL = {"level_min": 1}
SS_SELF = {"kind": "special_summon", "self": True}
FIELD = ["monster", "emz", "spell", "field"]


def _card(cid, name, kind, unmodelled="", verified=True, **more):
    out = {"id": cid, "name": name, "kind": kind, "verified": verified, "confirmed_in_game": False, **more}
    if unmodelled:
        out["unmodelled"] = unmodelled
    return out


def _monster(cid, name, level, attribute, race, atk, unmodelled="", **more):
    return _card(cid, name, "monster", unmodelled, level=level, attribute=attribute, race=race, atk=atk,
                 **more)


def _link(cid, name, link, attribute, race, atk, arrows, summon, unmodelled="", **more):
    return _card(cid, name, "monster", unmodelled, subtype="link", link=link, attribute=attribute,
                 race=race, atk=atk, arrows=arrows, summon=summon, **more)


def _unsupported(cid, name, kind="monster", **more):
    return _card(cid, name, kind, verified=False, **more)


def _trigger(eid, when, actions, **more):
    return {"id": eid, "type": "trigger", "when": when, "actions": actions, "opt": NAME_OPT, **more}


def _ignition(eid, actions, **more):
    return {"id": eid, "type": "ignition", "actions": actions, "opt": NAME_OPT, **more}


def _pay(amount):
    return [{"kind": "pay_lp", "amount": amount}]


# ── Maliss ───────────────────────────────────────────────────────────

def _pawn(cid, name, atk, effect, unmodelled):
    """Rabbit, Dormouse, Chessy Cat: pay 300 to come back when banished."""
    back = _trigger("return", "banished", [SS_SELF], cost=_pay(300), locks=ONLY_EXTRA_LINKS)
    return _monster(cid, name, 3, "dark", "cyberse", atk, unmodelled, archetypes=["maliss"],
                    effects=[effect, back])


def _boss(cid, name, atk, arrows, need, effects, unmodelled):
    return _link(cid, name, 3, "dark", "cyberse", atk, arrows,
                 {"min": need, "require": [{"filter": MALISS}]}, unmodelled, archetypes=["maliss"],
                 effects=effects)


def _revive(*then):
    return _trigger("return", "banished", [SS_SELF, *then], cost=_pay(900))


def _trap(cid, name, actions, unmodelled=""):
    """Maliss Traps: banish a face-up Maliss monster you control to use one the turn it is Set."""
    early = [{"kind": "banish", "from": ["monster", "emz"], "filter": MALISS_MONSTER}]
    return _card(cid, name, "trap", unmodelled, subtype="normal", archetypes=["maliss"],
                 effects=[{"id": "use", "type": "activate", "actions": actions, "early": early,
                           "opt": ACTIVATION_OPT}])


_SET_TRAP = {"kind": "set", "filter": {"archetype": "maliss", "kind": "trap"}}

MALISS_CARDS = [
    _pawn("maliss_white_rabbit", "Maliss White Rabbit", 1200,
          _trigger("set", "summoned", [{**_SET_TRAP, "not_in_gy": True}]),
          "no battle damage for pointing Links"),
    _pawn("maliss_dormouse", "Maliss Dormouse", 900,
          _ignition("banish", [{"kind": "banish", "from": ["deck"], "filter": MALISS_MONSTER}]),
          "+600 ATK; protection for pointing Links"),
    _pawn("maliss_chessy_cat", "Maliss Chessy Cat", 1500,
          _ignition("draw", [{"kind": "draw", "count": 2}],
                    cost=[{"kind": "banish", "from": ["hand"], "filter": MALISS}]),
          "battle banishment by pointing Links"),
    _monster("maliss_march_hare", "Maliss March Hare", 3, "dark", "cyberse", 600,
             "protection from targeting for pointing Links", archetypes=["maliss"], effects=[
                 {"id": "hop", "type": "quick", "location": ["hand"], "phases": MAIN, "opt": NAME_OPT,
                  "cost": [{"kind": "banish", "from": ["hand", "gy"], "filter": MALISS}],
                  "actions": [SS_SELF]},
                 _trigger("return", "banished", [{"kind": "add_to_hand", "target": True}], cost=_pay(300),
                          locks=ONLY_EXTRA_LINKS,
                          target={"zone": ["banished"], "filter": MALISS_MONSTER, "self_ok": True})]),
    _boss("maliss_hearts_crypter", "Maliss Hearts Crypter", 2500, ["t", "bl", "br"], 3, [
        {"id": "shuffle", "type": "quick", "opt": NAME_OPT,
         "target": {"zone": ["banished"], "filter": MALISS},
         "actions": [{"kind": "to_deck", "target": True},
                     {"kind": "banish", "from": FIELD, "owner": "any"}]},
        _revive()],
        "doubled ATK; cannot be negated while pointing to a monster"),
    _boss("maliss_white_binder", "Maliss White Binder", 2300, ["l", "t", "r"], 2, [
        _trigger("clean", "special_summoned", [{"kind": "banish", "target": True}],
                 target={"zone": ["gy"], "owner": "any", "max": 3}),
        _ignition("set", [{**_SET_TRAP, "from": ["deck", "gy"]}]),
        _revive({"kind": "draw", "count": 1})], ""),
    _trap("maliss_gwc_06", "Maliss GWC-06",
          [{"kind": "special_summon", "from": ["banished", "gy"], "filter": MALISS_MONSTER}],
          "LP gain while you control a Maliss Link"),
    _trap("maliss_mtp_07", "Maliss MTP-07",
          [{"kind": "search", "filter": MALISS_MONSTER},
           {"kind": "banish", "from": FIELD, "owner": "any", "optional": True,
            "if": [{"kind": "controls", "filter": {"archetype": "maliss", "subtype": "link"}}]}]),
    _trap("maliss_tb_11", "Maliss TB-11",
          [{"kind": "special_summon", "from": ["deck"], "filter": MALISS_MONSTER, "silent": True}],
          "bringing a Maliss Link from the Extra Deck instead; the summoned monster's attack ban"),
    _card("maliss_underground", "Maliss in Underground", "spell", "+3000 ATK; attack restriction",
          subtype="field", archetypes=["maliss"], effects=[
              {"id": "use", "type": "activate", "opt": ACTIVATION_OPT,
               "actions": [{"kind": "banish", "from": ["hand", "deck", "gy"], "filter": MALISS,
                            "optional": True}]}]),
    _unsupported("maliss_in_the_mirror", "Maliss in the Mirror", "spell", subtype="quick-play",
                 archetypes=["maliss"]),
    _unsupported("maliss_red_ransom", "Maliss Red Ransom", subtype="link", link=3, attribute="dark",
                 race="cyberse", atk=2300, archetypes=["maliss"]),
]

# ── Main deck extenders ──────────────────────────────────────────────

_EXTRA_CYBERSE = [{"kind": "controls", "from_extra": True,
                   "filter": {"race": "cyberse", "subtype": "link"}}]


def _bystial(cid, name, unmodelled):
    return _monster(cid, name, 6, "dark", "dragon", 2500, unmodelled, effects=[
        _ignition("arrive", [{"kind": "banish", "target": True}, SS_SELF], location=["hand"],
                  target={"zone": ["gy"], "owner": "any",
                          "filter": {"kind": "monster", "attributes": ["light", "dark"]}})])


EXTENDERS = [
    _monster("backup_ignister", "Backup @Ignister", 3, "dark", "cyberse", 1200, tuner=True,
             archetypes=["ignister"], effects=[
                 _ignition("arrive", [SS_SELF], location=["hand"], conditions=_EXTRA_CYBERSE),
                 _trigger("search", "summoned", [
                     {"kind": "search", "filter": {"attribute": "dark", "race": "cyberse",
                                                   "kind": "monster", "not_id": "backup_ignister"}},
                     {"kind": "send_to_gy", "from": ["hand"]}])]),
    _monster("wizard_ignister", "Wizard @Ignister", 4, "dark", "cyberse", 1800,
             "changing an opponent monster's battle position", archetypes=["ignister"], effects=[
                 _ignition("arrive", [{"kind": "special_summon", "target": True, "defense": True},
                                      {**SS_SELF, "defense": True},
                                      {"kind": "restrict", "restriction": ONLY_CYBERSE}],
                           location=["hand"], conditions=_EXTRA_CYBERSE,
                           target={"zone": ["gy"], "filter": {**CYBERSE_MONSTER, **HAS_LEVEL,
                                                             "attribute": "dark"}})]),
    _monster("achichi_ignister", "Achichi @Ignister", 2, "fire", "cyberse", 800,
             "the Graveyard effect in battle", archetypes=["ignister"], effects=[
                 _trigger("search", "summoned", [{"kind": "search", "filter": {
                     "archetype": "ignister", "kind": "monster", "level_max": 4,
                     "not_id": "achichi_ignister"}}])]),
    _monster("code_of_soul", "Code of Soul", 3, "fire", "cyberse", 500,
             "the reincarnation effect; the Graveyard Link Summon on the opponent's turn", effects=[
                 _ignition("arrive", [SS_SELF], location=["hand"],
                           conditions=[{"kind": "controls", "filter": {"subtype": "link"}}])]),
    _bystial("bystial_magnamhut", "Bystial Magnamhut", "Quick timing; the End Phase Dragon search"),
    _bystial("bystial_druiswurm", "Bystial Druiswurm", "Quick timing; sending an opponent's monster"),
    _bystial("bystial_baldrake", "Bystial Baldrake", "Quick timing; banishing on an opponent summon"),
    _card("cynet_mining", "Cynet Mining", "spell", subtype="normal", effects=[
        {"id": "use", "type": "activate", "opt": ACTIVATION_OPT,
         "cost": [{"kind": "send", "count": 1, "from": ["hand"]}],
         "actions": [{"kind": "search", "filter": {**CYBERSE_MONSTER, "level_max": 4}}]}]),
    _card("gold_sarcophagus", "Gold Sarcophagus", "spell", "adding the card back two turns later",
          subtype="normal", effects=[
              {"id": "use", "type": "activate", "actions": [{"kind": "banish", "from": ["deck"]}]}]),
]

# ── Extra Deck ───────────────────────────────────────────────────────

_CYBERSE_2 = {"min": 2, "max": 2, "filter": CYBERSE}
_CYBERSE_LOW = {"min": 1, "max": 1, "filter": {"race": "cyberse", "level_max": 4}}
_ALLIED_REVIVE = {"kind": "special_summon", "from": ["gy"], "filter": {**CYBERSE, "atk": 2300},
                  "pointed": True}

EXTRA_DECK = [
    _link("cyberse_wicckid", "Cyberse Wicckid", 2, "dark", "cyberse", 800, ["b", "br"], _CYBERSE_2,
          "protection from destruction", effects=[
              _trigger("tuner", "pointed_summoned",
                       [{"kind": "search", "filter": {**CYBERSE_MONSTER, "tuner": True}}],
                       cost=[{"kind": "banish", "from": ["gy"], "filter": CYBERSE_MONSTER}])]),
    _link("splash_mage", "Splash Mage", 2, "water", "cyberse", 1100, ["tr", "br"], _CYBERSE_2, effects=[
        _ignition("revive", [{"kind": "special_summon", "target": True, "negated": True, "defense": True},
                             {"kind": "restrict", "restriction": ONLY_CYBERSE}],
                  target={"zone": ["gy"], "filter": {**CYBERSE_MONSTER, **HAS_LEVEL}})]),
    _link("linguriboh", "Linguriboh", 1, "dark", "cyberse", 300, ["bl"], _CYBERSE_LOW,
          "negating a Trap; reviving itself"),
    _link("link_decoder", "Link Decoder", 1, "dark", "cyberse", 300, ["b"], _CYBERSE_LOW, effects=[
        _trigger("return", "link_material", [{**SS_SELF, "banish_on_leave": True}],
                 material_for={"race": "cyberse", "subtype": "link", "atk_min": 2300})]),
    _link("haggard_lizardose", "Haggard Lizardose", 2, "water", "reptile", 800, ["b", "r"],
          {"min": 2, "max": 2, "different_names": True},
          "changing a monster's ATK; the draw for a Reptile", effects=[
              _ignition("banish", [{"kind": "none"}], cost=[
                  {"kind": "banish", "from": ["gy", "monster", "emz"],
                   "filter": {"kind": "monster", "atk_max": 2000}}])]),
    _link("transcode_talker", "Transcode Talker", 3, "earth", "cyberse", 2300, ["t", "r", "b"],
          {"min": 2, "filter": {"kind": "monster"}}, "the co-linked bonus", effects=[
              _ignition("revive", [{"kind": "special_summon", "target": True, "pointed": True}],
                        locks=[ONLY_CYBERSE],
                        target={"zone": ["gy"],
                                "filter": {"race": "cyberse", "subtype": "link", "link_max": 3}})]),
    _link("allied_code_talker", "Allied Code Talker @Ignister", 5, "dark", "cyberse", 2300,
          ["l", "r", "b", "bl", "br"], {"min": 3, "filter": {"kind": "monster"}},
          "the +500 ATK; the Quick negate", archetypes=["ignister"], effects=[
              _trigger("fill", "link_summoned",
                       [_ALLIED_REVIVE, {**_ALLIED_REVIVE, "fill": True}, {**_ALLIED_REVIVE, "fill": True},
                        {"kind": "restrict",
                         "restriction": {"kind": "special_summon", "allow": {"ids": []}}}])]),
    _link("sp_little_knight", "S:P Little Knight", 2, "dark", "warrior", 1600, ["l", "r"],
          {"min": 2, "max": 2, "filter": {"kind": "monster"}}, "both effects"),
    _link("accesscode_talker", "Accesscode Talker", 4, "dark", "cyberse", 2300, ["t", "l", "b", "r"],
          {"min": 2, "filter": {"kind": "monster"}}, "all effects"),
    _link("firewall_dragon", "Firewall Dragon", 4, "light", "cyberse", 2500, ["l", "t", "r", "b"],
          {"min": 2, "filter": {"kind": "monster"}}, "both effects"),
]

# ── Known, never acted on ────────────────────────────────────────────

_EXTRA_UNSUPPORTED = [
    ("link_spider", "Link Spider", 1), ("salamangreat_almiraj", "Salamangreat Almiraj", 1),
    ("ip_masquerena", "I:P Masquerena", 2), ("cherubini", "Cherubini, Ebon Angel of the Burning Abyss", 2),
    ("cyberse_contract_witch", "Cyberse Contract Witch", 2), ("heatsoul", "Decode Talker Heatsoul", 3),
    ("charmer_quartet", "Charmer Quartet in Bloom", 4), ("zealantis", "Worldsea Dragon Zealantis", 4),
    ("darkfluid_terahertz", "Firewall Dragon Darkfluid - Neo Tempest Terahertz", 5),
    ("perfectron", "Perfectron Hydradrive Dragon", 5), ("zenna_doll_maidens", "Zenna's Deceiving Doll Maidens", 5),
]

UNSUPPORTED = [_unsupported(i, n, subtype="link", link=rating) for i, n, rating in _EXTRA_UNSUPPORTED] + [
    _unsupported("cyberse_code_magician", "Cyberse Code Magician", level=7, attribute="dark", race="cyberse"),
    _unsupported("dotscaper", "Dotscaper", level=1, attribute="earth", race="cyberse"),
    _unsupported("doomed_soleret", "The Phantom Knights of Doomed Soleret", level=3, attribute="dark",
                 race="warrior"),
    _unsupported("umbrage_veil", "The Phantom Knights of Umbrage Veil", "trap"),
    _unsupported("reinforcement_of_the_army", "Reinforcement of the Army", "spell"),
    _unsupported("eldam", "Radiant Typhoon Eldam"), _unsupported("swen", "Radiant Typhoon Swen"),
    _unsupported("radiant_chant", "Radiant Typhoon Chant", "spell"),
    _unsupported("radiant_vision", "Radiant Typhoon Vision", "spell"),
    _unsupported("radiant_ascendance", "Radiant Typhoon Ascendance", "spell"),
    _unsupported("mystical_space_typhoon", "Mystical Space Typhoon", "spell"),
    _unsupported("allure_of_darkness", "Allure of Darkness", "spell"),
    _unsupported("triple_tactics_talent", "Triple Tactics Talent", "spell"),
    _unsupported("ash_blossom", "Ash Blossom & Joyous Spring"), _unsupported("maxx_c", 'Maxx "C"'),
    _unsupported("mulcharmy_fuwalos", "Mulcharmy Fuwalos"),
    _unsupported("mulcharmy_purulia", "Mulcharmy Purulia"),
    _unsupported("droll_and_lock_bird", "Droll & Lock Bird"),
    _unsupported("ghost_ogre", "Ghost Ogre & Snow Rabbit"),
    _unsupported("ghost_belle", "Ghost Belle & Haunted Mansion"),
    _unsupported("effect_veiler", "Effect Veiler"),
    _unsupported("infinite_impermanence", "Infinite Impermanence", "trap"),
    _unsupported("dominus_impulse", "Dominus Impulse", "trap"),
    _unsupported("dominus_spark", "Dominus Spark", "trap"),
    _unsupported("gravekeepers_watcher", "Gravekeeper's Watcher"),
    _unsupported("crossout_designator", "Crossout Designator", "spell"),
    _unsupported("nibiru", "Nibiru, the Primal Being"),
]

CARDS = {c["id"]: c for c in MALISS_CARDS + EXTENDERS + EXTRA_DECK + UNSUPPORTED}

# What a line is ranked by: the end board the reported lines aim for. A preference, not a win rate.
GOALS = [
    {"filter": {"id": "allied_code_talker"}, "weight": 20},
    {"filter": {"id": "maliss_hearts_crypter"}, "weight": 12},
    {"filter": {"id": "maliss_white_binder"}, "weight": 8},
    {"filter": {"id": "maliss_mtp_07"}, "zone": ["spell"], "weight": 8},
    {"filter": {"id": "cyberse_wicckid"}, "weight": 4},
]

# Added when going second: win now if it can, else leave less on their side.
SECOND_GOALS = [{"lethal": True, "weight": 100}, {"their_field": True, "weight": 6}]
