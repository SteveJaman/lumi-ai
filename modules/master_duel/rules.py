"""
Data-defined card rules: validation, legal actions, chains and Extra Deck summons.

A card does something here only if it is marked verified AND every part of its rule data is one this
module understands. Anything else is "unsupported": no action is offered for it. Where the real game
allows more than is modelled, this offers less, never more.

`cards` everywhere is a mapping card_id -> card definition (see ARCHITECTURE.md).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import chain, combinations
from typing import Optional

from .state import FIELD_ZONES, MAIN_PHASES, GameState, Link

MAX_CHOICES = 64            # per effect or summon; the solver reports a search that reached it
EXTRA_KINDS = ("link", "xyz", "synchro", "fusion")
NEEDS_PROPER = EXTRA_KINDS + ("ritual",)      # never Normal Summoned, revived only after a proper summon

FILTER_KEYS = {"id", "ids", "not_id", "kind", "subtype", "level", "level_min", "level_max",
               "attribute", "attributes", "race", "archetype", "tuner",
               "atk", "atk_min", "atk_max", "link_max"}
CARD_KEYS = {"id", "name", "kind", "subtype", "level", "rank", "link", "arrows", "tuner", "attribute",
             "race", "archetypes", "atk", "def", "text", "verified", "effects", "summon",
             "no_normal_summon", "no_special_summon",
             "confirmed_in_game", "unmodelled"}      # notes for the reader; no rule reads them
EFFECT_KEYS = {"id", "type", "spell_speed", "location", "when", "conditions", "cost", "target",
               "actions", "opt", "locks", "phases",
               "mandatory",                 # a trigger that must be chained
               "early",                     # extra cost that lets a Trap be used the turn it is Set
               "material_for"}              # link_material: what was summoned with this card
EFFECT_TYPES = {"activate", "ignition", "quick", "trigger"}
EVENTS = {"normal_summoned", "special_summoned", "summoned", "sent_to_gy", "banished",
          "pointed_summoned",               # a monster was Special Summoned to a zone this points to
          "link_material",                  # in the GY after being used for a Link Summon
          "link_summoned"}
CONDITION_KEYS = {"controls": {"filter", "min", "owner", "from_extra"}, "controls_no_monsters": set(),
                  "gy_has": {"filter", "min"}, "lp_min": {"amount"}}
COST_KEYS = {"discard": {"count", "filter"}, "send": {"count", "filter", "from"},
             "tribute": {"count", "filter"}, "detach": {"count"}, "pay_lp": {"amount"},
             "discard_self": set(), "send_self": set(), "banish_self": set(),
             "banish": {"count", "filter", "from"}}
ACTION_KEYS = {"search": {"filter"},
               "special_summon": {"from", "filter", "target", "self", "negated", "silent",
                                  "banish_on_leave", "pointed", "fill", "defense"},
               "send_to_gy": {"from", "filter", "target"}, "banish": {"from", "filter", "target", "owner"},
               "destroy": {"target"}, "add_to_hand": {"target"}, "to_deck": {"target"},
               "set": {"from", "filter", "not_in_gy"}, "draw": {"count"},
               "damage": {"amount"}, "restrict": {"restriction"},
               "negate_activation": set(), "negate_effect": set(),
               "none": set()}       # the rest of a real effect that is not modelled
ACTION_FLAGS = {"optional", "if"}   # "you may", and conditions checked as it resolves
RESTRICTION_KINDS = {"special_summon", "extra_deck", "no_normal_summon", "no_deck_add"}
SUMMON_KEYS = {"min", "max", "filter", "require", "tuners", "different_names"}


def validate_card(card: dict) -> list:
    """Why this card's rules can't be executed. Empty list: executable."""
    bad: list = []

    def keys(obj, allowed, where):
        extra = set(obj) - set(allowed)
        if extra:
            bad.append(f"{where}: unknown {', '.join(sorted(extra))}")

    def flt(obj, where):
        keys(obj or {}, FILTER_KEYS, where)

    def typed(obj, table, where):
        kind = obj.get("kind")
        if kind not in table:
            bad.append(f"{where}: unknown kind {kind!r}")
            return
        keys(obj, table[kind] | {"kind"} | (ACTION_FLAGS if table is ACTION_KEYS else set()),
             f"{where} {kind}")
        flt(obj.get("filter"), where)
        for c in obj.get("if", ()) if table is ACTION_KEYS else ():
            typed(c, CONDITION_KEYS, "condition")

    def restriction(obj):
        if obj.get("kind") not in RESTRICTION_KINDS:
            bad.append(f"restriction: unknown kind {obj.get('kind')!r}")
        keys(obj, {"kind", "allow"}, "restriction")
        flt(obj.get("allow"), "restriction")

    try:
        keys(card, CARD_KEYS, "card")
        if card.get("kind") not in ("monster", "spell", "trap"):
            bad.append("card: kind must be monster, spell or trap")
        summon = card.get("summon")
        if summon is not None:
            keys(summon, SUMMON_KEYS, "summon")
            flt(summon.get("filter"), "summon")
            for need in summon.get("require", ()):
                keys(need, {"filter", "min"}, "summon require")
                flt(need.get("filter"), "summon require")
        ids = set()
        for e in card.get("effects", ()):
            keys(e, EFFECT_KEYS, "effect")
            if not e.get("id") or e["id"] in ids:
                bad.append("effect: id missing or repeated")
            ids.add(e.get("id"))
            if e.get("type") not in EFFECT_TYPES:
                bad.append(f"effect: unknown type {e.get('type')!r}")
            if e.get("type") == "trigger" and e.get("when") not in EVENTS:
                bad.append(f"effect: unknown trigger {e.get('when')!r}")
            if e.get("spell_speed", 1) not in (1, 2, 3):
                bad.append("effect: spell speed must be 1, 2 or 3")
            for c in e.get("conditions", ()):
                typed(c, CONDITION_KEYS, "condition")
            for c in chain(e.get("cost", ()), e.get("early", ())):
                typed(c, COST_KEYS, "cost")
            flt(e.get("material_for"), "material_for")
            if "target" in e:
                keys(e["target"], {"zone", "owner", "filter", "count", "max", "self_ok"}, "target")
                flt(e["target"].get("filter"), "target")
            if not e.get("actions") and e.get("type") != "activate":
                bad.append("effect: no actions")
            for a in e.get("actions", ()):
                typed(a, ACTION_KEYS, "action")
                if a.get("kind") == "restrict":
                    restriction(a.get("restriction", {}))
                if a.get("target") and "target" not in e:
                    bad.append("action: uses a target the effect does not declare")
                if "extra" in a.get("from", ()):
                    bad.append("action: Extra Deck summons by effect are not modelled")
            for r in e.get("locks", ()):
                restriction(r)
                if r.get("kind") == "no_deck_add":
                    bad.append("locks: earlier adds from the Deck are not recorded, so this can't look back")
            opt = e.get("opt")
            if opt is not None:
                keys(opt, {"scope", "counts"}, "opt")
                if opt.get("scope") not in ("copy", "name") or opt.get("counts", "use") not in ("use", "activation"):
                    bad.append("opt: scope is copy or name, counts is use or activation")
    except (AttributeError, TypeError, KeyError) as exc:
        bad.append(f"malformed rule data: {exc}")
    return bad


class _Checked(dict):
    """The cards of one search: each card's rule data is validated once, so it must not change meanwhile."""

    def __init__(self, cards):
        super().__init__(cards)
        self.known: dict = {}       # card_id -> supported


def checked(cards) -> _Checked:
    return cards if isinstance(cards, _Checked) else _Checked(cards)


def supported(cards, card_id) -> bool:
    known = getattr(cards, "known", None)
    ok = None if known is None else known.get(card_id)
    if ok is None:
        d = cards.get(card_id)
        ok = bool(d and d.get("verified") and not validate_card(d))
        if known is not None:
            known[card_id] = ok
    return ok


def matches(cards, card_id, flt) -> bool:
    if not flt:
        return True
    d = cards.get(card_id)
    if d is None:
        return False
    level = d.get("level")
    for k, v in flt.items():
        if k == "id" and card_id != v:
            return False
        if k == "ids" and card_id not in v:
            return False
        if k == "not_id" and card_id == v:
            return False
        if k in ("kind", "subtype", "level", "attribute", "race") and d.get(k) != v:
            return False
        if k == "level_min" and (level is None or level < v):
            return False
        if k == "level_max" and (level is None or level > v):
            return False
        if k == "archetype" and v not in d.get("archetypes", ()):
            return False
        if k == "tuner" and bool(d.get("tuner")) != v:
            return False
        if k == "attributes" and d.get("attribute") not in v:
            return False
        if k == "atk" and d.get("atk") != v:
            return False
        if k == "atk_min" and (d.get("atk") is None or d["atk"] < v):
            return False
        if k == "atk_max" and (d.get("atk") is None or d["atk"] > v):
            return False
        if k == "link_max" and (d.get("link") is None or d["link"] > v):
            return False
    return True


@dataclass(frozen=True)
class Action:
    """One thing the player does. `kind` is normal_summon, extra_summon, set or effect."""
    kind: str
    uid: int
    card_id: str
    effect_id: str = ""
    materials: tuple = ()       # tributes or summoning materials
    paid: tuple = ()            # cards used as cost
    targets: tuple = ()
    picks: tuple = ()           # per effect action, the cards chosen when it resolves
    zone: str = ""
    slot: int = -1


def describe(cards, state: GameState, a: Action) -> str:
    def name(uid):
        c = state.cards.get(uid)
        return cards.get(c.card_id, {}).get("name", "an unknown card") if c and c.card_id else "an unknown card"

    text = cards.get(a.card_id, {}).get("name", a.card_id)
    if a.kind == "normal_summon":
        text = f"Normal Summon {text}"
    elif a.kind == "set":
        text = f"Set {text}"
    elif a.kind == "extra_summon":
        text = f"{cards[a.card_id]['subtype'].title()} Summon {text}"
    else:
        text = f"Activate {text} ({a.effect_id})"
    extra = []
    if a.materials:
        extra.append("using " + ", ".join(map(name, a.materials)))
    if a.paid:
        extra.append("cost " + ", ".join(map(name, a.paid)))
    if a.targets:
        extra.append("targeting " + ", ".join(map(name, a.targets)))
    chosen = [u for group in a.picks for u in group]
    if chosen:
        extra.append("choosing " + ", ".join(map(name, chosen)))
    return text + (f" [{'; '.join(extra)}]" if extra else "")


# ── Moving cards and restrictions ────────────────────────────────────

def _event(cards, s: GameState, uid: int, events: tuple, summoned: Optional[str] = None) -> None:
    card = s.cards[uid]
    if card.negated or card.silent or card.player != 0 or not supported(cards, card.card_id):
        return
    for e in cards[card.card_id].get("effects", ()):
        if e["type"] == "trigger" and e["when"] in events and (
                summoned is None or matches(cards, summoned, e.get("material_for"))):
            s.queued = s.queued + ((uid, e["id"]),)


def move(cards, s: GameState, uid: int, zone: str, slot: int = -1, **changes) -> None:
    card = s.cards[uid]
    if card.banish_on_leave and card.zone in FIELD_ZONES and zone not in FIELD_ZONES:
        zone = "gy" if _no_banish(s) else "banished"
    if card.token and zone not in FIELD_ZONES:
        del s.cards[uid]
        return
    if zone in ("deck", "extra", "hand"):
        changes.setdefault("proper", False)     # it would have to be properly summoned again
    if zone in ("monster", "emz", "spell", "field") and slot < 0:
        slot = s.free_slots(zone, card.player)[0]
    for name, default in (("position", "faceup"), ("attached_to", None), ("fresh", False),
                          ("negated", False), ("silent", False), ("banish_on_leave", False),
                          ("from_extra", False), ("defense", False)):
        changes.setdefault(name, default)
    s.cards[uid] = replace(card, zone=zone, slot=slot, used=frozenset(), **changes)
    # Materials under a monster that leaves the field go to the Graveyard.
    if zone not in ("monster", "emz"):
        for other in list(s.cards.values()):
            if other.attached_to == uid:
                move(cards, s, other.uid, "gy")
    if zone == "gy" and card.zone != "gy":
        _event(cards, s, uid, ("sent_to_gy",))
    if zone == "banished" and card.zone != "banished":
        _event(cards, s, uid, ("banished",))


def _no_banish(s: GameState) -> bool:
    return any(r["kind"] == "no_banish" for r in s.restrictions)


def may_special(cards, s: GameState, card_id: str, from_extra: bool, restrictions=None) -> bool:
    for r in s.restrictions if restrictions is None else restrictions:
        if r["kind"] == "special_summon" and not matches(cards, card_id, r.get("allow") or {"ids": []}):
            return False
        if from_extra and r["kind"] == "extra_deck" and not matches(cards, card_id, r.get("allow") or {"ids": []}):
            return False
    return True


def _restrict(s: GameState, restriction: dict) -> None:
    if restriction not in s.restrictions:
        s.restrictions = s.restrictions + (restriction,)


def _special(cards, s: GameState, uid: int, zone: str, slot: int = -1, **changes) -> None:
    card = s.cards[uid]
    from_extra = card.zone == "extra"
    move(cards, s, uid, zone, slot, proper=card.proper or from_extra, from_extra=from_extra, **changes)
    s.special_log = s.special_log + ((card.card_id, from_extra),)
    _event(cards, s, uid, ("special_summoned", "summoned"))
    summoned = s.cards[uid]
    if summoned.zone == "monster":
        for other in s.monsters():
            if other.uid != uid and summoned.slot in _arrow_slots(cards, other):
                _event(cards, s, other.uid, ("pointed_summoned",))


def _flush(s: GameState) -> None:
    """With no chain open, what was just raised is what may be activated now."""
    s.ready, s.queued = s.queued, ()


def _count_as(d: dict) -> tuple:
    return (1, d["link"]) if d.get("subtype") == "link" and d.get("link", 0) > 1 else (1,)


# ── Summons ──────────────────────────────────────────────────────────

def _arrow_slots(cards, c) -> set:
    out = set()
    for arrow in cards.get(c.card_id, {}).get("arrows", ()):
        if c.zone == "emz":
            base = 1 if c.slot == 0 else 3          # column under this Extra Monster Zone
            step = {"bl": -1, "b": 0, "br": 1}.get(arrow)
        else:
            base = c.slot
            step = {"l": -1, "r": 1}.get(arrow)
        if step is not None and 0 <= base + step < 5:
            out.add(base + step)
    return out


def linked_slots(cards, s: GameState) -> set:
    """Main Monster Zones pointed to by the user's own Link Monsters."""
    return set().union(*(_arrow_slots(cards, c) for c in s.monsters()))


def _extra_zones(cards, s: GameState, subtype: str) -> list:
    """Where an Extra Deck monster can go, given the state after its materials left."""
    free_main = s.free_slots("monster")
    if subtype == "link":
        free_main = [i for i in free_main if i in linked_slots(cards, s)]
    out = [("monster", free_main[0])] if free_main else []
    if not s.at("emz") and s.free_slots("emz"):
        out.append(("emz", s.free_slots("emz")[0]))
    return out if subtype == "link" else out[:1]


def _summon_slot(cards, s: GameState, source, action: dict) -> Optional[int]:
    """The Main Monster Zone an effect summons into: one that a waiting Link effect watches first."""
    free = s.free_slots("monster")
    if action.get("pointed"):
        card = s.cards.get(source)
        free = [i for i in free if card and i in _arrow_slots(cards, card)]
    watched = set()
    for c in s.monsters():
        effects = cards.get(c.card_id, {}).get("effects", ())
        if any(e.get("when") == "pointed_summoned" for e in effects):
            watched |= _arrow_slots(cards, c)
    return min(free, key=lambda i: i not in watched) if free else None


def materials_ok(cards, target: dict, mats: list) -> bool:
    """Whether these card ids are a legal set of materials for this Extra Deck monster."""
    spec, subtype = target.get("summon"), target.get("subtype")
    if spec is None or subtype not in ("link", "xyz", "synchro"):
        return False
    defs = [cards[m] for m in mats]
    if len(mats) < spec.get("min", 1 if subtype == "link" else 2) or len(mats) > spec.get("max", 5):
        return False
    if not all(matches(cards, m, spec.get("filter")) for m in mats):
        return False
    if spec.get("different_names") and len(set(mats)) != len(mats):
        return False
    for need in spec.get("require", ()):
        if sum(matches(cards, m, need["filter"]) for m in mats) < need.get("min", 1):
            return False
    if subtype == "link":
        totals = {0}
        for d in defs:
            totals = {t + v for t in totals for v in _count_as(d)}
        return target.get("link") in totals
    if any(d.get("subtype") in ("link", "xyz") or d.get("level") is None for d in defs):
        return False                    # no Level, so neither a Synchro nor an Xyz material
    if subtype == "xyz":
        return len(mats) >= 2 and all(d["level"] == target.get("rank") for d in defs)
    tuners = sum(bool(d.get("tuner")) for d in defs)
    return (tuners == spec.get("tuners", 1) and len(mats) > tuners
            and sum(d["level"] for d in defs) == target.get("level"))


def _normal_summons(cards, s: GameState) -> list:
    if (s.chain or s.phase not in MAIN_PHASES or s.normal_summon_used
            or any(r["kind"] == "no_normal_summon" for r in s.restrictions)):
        return []
    out = []
    for c in s.at("hand"):
        d = cards.get(c.card_id)
        if not supported(cards, c.card_id) or d["kind"] != "monster" or d.get("no_normal_summon"):
            continue
        if d.get("subtype") in NEEDS_PROPER or d.get("level") is None:
            continue
        need = 0 if d["level"] <= 4 else 1 if d["level"] <= 6 else 2
        for tributes in combinations([m.uid for m in s.monsters()], need):
            freed = sum(s.cards[u].zone == "monster" for u in tributes)
            if len(s.free_slots("monster")) + freed > 0:
                out.append(Action("normal_summon", c.uid, c.card_id, materials=tributes))
    return out


def _extra_summons(cards, s: GameState) -> list:
    if s.chain or s.phase not in MAIN_PHASES:
        return []
    field = [c for c in s.monsters() if c.position == "faceup" and supported(cards, c.card_id)]
    out, seen = [], set()
    for c in s.at("extra"):
        d = cards.get(c.card_id)
        if c.card_id in seen or not supported(cards, c.card_id):
            continue
        seen.add(c.card_id)
        if not may_special(cards, s, c.card_id, True):
            continue
        start = len(out)
        for n in range(1, len(field) + 1):
            for mats in combinations(field, n):
                if not materials_ok(cards, d, [m.card_id for m in mats]):
                    continue
                after = s.copy()
                for m in mats:
                    del after.cards[m.uid]
                for where in _extra_zones(cards, after, d["subtype"]):
                    out.append(Action("extra_summon", c.uid, c.card_id,
                                      materials=tuple(m.uid for m in mats), zone=where[0], slot=where[1]))
        del out[start + MAX_CHOICES:]
    return out


def _sets(cards, s: GameState) -> list:
    """Setting a Trap or Quick-Play from the hand. Setting other Spells gains nothing here."""
    if s.chain or s.phase not in MAIN_PHASES:
        return []
    out = []
    for c in s.at("hand"):
        d = cards.get(c.card_id)
        if (supported(cards, c.card_id) and (d["kind"] == "trap" or d.get("subtype") == "quick-play")
                and s.free_slots(_spell_zone(d))):
            out.append(Action("set", c.uid, c.card_id))
    return out


def _spell_zone(d: dict) -> str:
    return "field" if d.get("subtype") == "field" else "spell"


def _deploy(cards, s: GameState, uid: int) -> None:
    """Put an activated Spell or Trap face-up: from the hand, or flip the Set card."""
    card = s.cards[uid]
    if card.zone == "hand":
        move(cards, s, uid, _spell_zone(cards[card.card_id]))
    else:
        s.cards[uid] = replace(card, position="faceup", fresh=False)


# ── Effects ──────────────────────────────────────────────────────────

def _conditions(cards, s: GameState, effect: dict) -> bool:
    for c in effect.get("conditions", ()):
        if c["kind"] == "controls":
            own = s.at(FIELD_ZONES, 1 if c.get("owner") == "opponent" else 0)
            if c.get("from_extra"):             # only such a summon reaches an Extra Monster Zone
                own = [x for x in own if x.from_extra or x.zone == "emz"]
            if sum(x.position == "faceup" and matches(cards, x.card_id, c.get("filter")) for x in own) < c.get("min", 1):
                return False
        elif c["kind"] == "controls_no_monsters" and s.monsters():
            return False
        elif c["kind"] == "gy_has":
            if sum(matches(cards, x.card_id, c.get("filter")) for x in s.at("gy")) < c.get("min", 1):
                return False
        elif c["kind"] == "lp_min" and s.lp[0] < c["amount"]:
            return False
    return True


def _opt_key(card_id: str, effect: dict) -> str:
    return f"{card_id}:{effect['id']}"


def _timing(cards, s: GameState, card, effect: dict) -> bool:
    """Spell Speed, phase, location and once-per-turn."""
    d = cards[card.card_id]
    kind = effect["type"]
    speed = effect.get("spell_speed", 2 if kind == "quick" or d.get("subtype") == "quick-play" else 1)
    if d["kind"] == "trap" and kind == "activate":
        speed = effect.get("spell_speed", 2)
    if kind == "trigger":
        if (card.uid, effect["id"]) not in s.ready or (s.chain and not s.chain[-1].is_trigger):
            return False
    elif s.chain and speed < max(2, s.chain[-1].speed):
        return False
    phases = effect.get("phases") or (MAIN_PHASES if speed == 1 and kind != "trigger" else None)
    if phases and s.phase not in phases:
        return False
    if (card.negated or card.silent) and card.zone in ("monster", "emz"):
        return False
    if kind == "activate":
        if card.zone == "hand":                     # a Trap has to be Set first
            if d["kind"] != "spell" or not s.free_slots(_spell_zone(d)):
                return False
        elif d["kind"] == "monster" or card.zone not in ("spell", "field") or card.position != "facedown":
            return False
        elif card.fresh and d["kind"] == "trap" and not effect.get("early"):
            return False
        elif card.fresh and d.get("subtype") == "quick-play":
            return False
    else:
        default = {"monster": ("monster", "emz"), "spell": ("spell", "field"), "trap": ("spell",)}[d["kind"]]
        if kind == "trigger" and effect["when"] in ("sent_to_gy", "link_material"):
            default = ("gy",)
        if kind == "trigger" and effect["when"] == "banished":
            default = ("banished",)
        if card.zone not in tuple(effect.get("location") or default) or card.position != "faceup":
            return False
    opt = effect.get("opt")
    if opt:
        if opt["scope"] == "name" and _opt_key(card.card_id, effect) in s.opt:
            return False
        if opt["scope"] == "copy" and effect["id"] in card.used:
            return False
    return True


def _can_be_sent(card) -> bool:
    """Whether a \"send to the Graveyard\" cost can use it: it has to arrive there."""
    return not card.token and not (card.banish_on_leave and card.zone in FIELD_ZONES)


def _cost_choices(cards, s: GameState, card, costs: list, chosen: tuple = ()):
    """Yields (uids paid, life points paid) for every way of paying."""
    if not costs:
        yield chosen, 0
        return
    cost, rest = costs[0], costs[1:]
    kind = cost["kind"]
    if kind in ("banish", "banish_self") and _no_banish(s):
        return
    if kind == "pay_lp":
        for uids, lp in _cost_choices(cards, s, card, rest, chosen):
            yield uids, lp + cost["amount"]
        return
    if kind.endswith("_self"):
        pools, count = [[card] if kind != "send_self" or _can_be_sent(card) else []], 1
    else:
        if kind == "discard":
            pool = s.at("hand")
        elif kind == "send":
            pool = [x for x in s.at(cost.get("from", ("hand", "monster", "emz"))) if _can_be_sent(x)]
        elif kind == "tribute":
            pool = s.monsters()
        elif kind == "banish":
            pool = [x for x in s.at(cost.get("from", ("hand", "gy"))) if x.position == "faceup" and not x.token]
        else:
            pool = [x for x in s.cards.values() if x.attached_to == card.uid]
        pools = [[x for x in pool if x.uid != card.uid and matches(cards, x.card_id, cost.get("filter"))]]
        count = cost.get("count", 1)
    for combo in combinations([x.uid for x in pools[0] if x.uid not in chosen], count):
        yield from _cost_choices(cards, s, card, rest, chosen + combo)


def _pay(cards, s: GameState, card, costs: list, uids: tuple, lp: int) -> None:
    s.lp[0] -= lp
    left = iter(uids)                       # in the order of the costs that took them
    for cost in costs:
        if cost["kind"] == "pay_lp":
            continue
        for _ in range(1 if cost["kind"].endswith("_self") else cost.get("count", 1)):
            move(cards, s, next(left), "banished" if cost["kind"] in ("banish", "banish_self") else "gy")


def _costs(card, effect: dict) -> list:
    """What this copy has to pay now. A card Set this turn also pays its early cost."""
    return list(effect.get("cost", ())) + list(effect.get("early", ()) if card.fresh else ())


def _pick_pool(cards, s: GameState, link_source, action: dict) -> Optional[list]:
    """Cards one effect action can choose from, or None when it chooses nothing."""
    kind = action["kind"]
    if action.get("target"):
        return None
    if action.get("self"):
        card = s.cards.get(link_source)
        return [card] if card and card.zone not in ("monster", "emz") else []
    if kind == "search":
        pool = s.at("deck")
    elif kind == "special_summon":
        pool = s.at(action.get("from", ("hand",)))
    elif kind == "set":
        buried = {x.card_id for x in s.at("gy")} if action.get("not_in_gy") else set()
        pool = [x for x in s.at(action.get("from", ("deck",)))
                if x.card_id not in buried and cards.get(x.card_id, {}).get("kind") in ("spell", "trap")]
    elif kind in ("send_to_gy", "banish"):
        zones = action.get("from", ("deck",))
        players = {"opponent": (1,), "any": (0, 1)}.get(action.get("owner"), (0,))
        pool = [x for p in players for x in s.at(zones, p)]
    else:
        return None
    # A card we can't identify can only be chosen on the field, and only when nothing asks what it is.
    # A Spell or Trap that is resolving is not a choice for its own effect.
    return [x for x in pool
            if (x.card_id or (x.zone in FIELD_ZONES and not action.get("filter")))
            and _face_known(x, action.get("filter"))
            and not (x.uid == link_source and x.zone in ("spell", "field"))
            and matches(cards, x.card_id, action.get("filter"))
            and (kind != "special_summon" or _revivable(cards, x))]


def _face_known(card, flt) -> bool:
    """Nothing that asks what a card is can pick one that lies face-down."""
    return card.position == "faceup" or not flt


def _revivable(cards, card) -> bool:
    d = cards.get(card.card_id)
    if not supported(cards, card.card_id) or d["kind"] != "monster" or d.get("no_special_summon"):
        return False
    return d.get("subtype") not in NEEDS_PROPER or card.proper


def _apply(cards, s: GameState, source, action: dict, picks: tuple, targets: tuple, origin: str = "") -> bool:
    """One effect action at resolution. False when it could not be done."""
    kind = action["kind"]
    if action.get("self") and origin and source in s.cards and s.cards[source].zone != origin:
        return False                                # it moved after the activation
    if kind in ("negate_activation", "negate_effect", "none"):
        return True                                 # resolve_chain marks a negated link below
    if kind in ("search", "draw") and any(r["kind"] == "no_deck_add" for r in s.restrictions):
        return False
    if kind == "banish" and _no_banish(s):
        return False
    if kind == "draw":
        if s.deck_known and len(s.at("deck")) - s.drawn < action.get("count", 1):
            return False
        s.drawn += action.get("count", 1)
        s.added = True
        for _ in range(action.get("count", 1)):     # which cards are drawn is not knowable
            s.add(None, "hand")
        return True
    if kind == "damage":
        s.lp[1] = max(0, s.lp[1] - action["amount"])
        return True
    if kind == "restrict":
        _restrict(s, action["restriction"])
        return True
    if action.get("target"):
        uids = [u for u, zone in targets if u in s.cards and s.cards[u].zone == zone]
    else:
        pool = {x.uid for x in _pick_pool(cards, s, source, action) or ()}
        uids = [u for u in picks if u in pool]
    done = False
    for uid in uids:
        card = s.cards[uid]
        in_deck = card.zone == "deck"
        extra_kind = cards.get(card.card_id, {}).get("subtype") in EXTRA_KINDS
        if kind == "search" or kind == "add_to_hand":
            if extra_kind and card.zone not in FIELD_ZONES:
                continue
            move(cards, s, uid, "extra" if extra_kind else "hand")
            s.added = s.added or (in_deck and not extra_kind)
        elif kind in ("destroy", "send_to_gy"):
            move(cards, s, uid, "gy")
        elif kind == "banish":
            move(cards, s, uid, "banished")
        elif kind == "to_deck":
            move(cards, s, uid, "extra" if extra_kind else "deck")
        elif kind == "set":
            zone = _spell_zone(cards[card.card_id])
            if not s.free_slots(zone):
                continue
            move(cards, s, uid, zone, position="facedown", fresh=True)
        elif kind == "special_summon":
            slot = _summon_slot(cards, s, source, action)
            if (not _revivable(cards, card) or slot is None
                    or not may_special(cards, s, card.card_id, False)):
                continue
            _special(cards, s, uid, "monster", slot, negated=bool(action.get("negated")),
                     silent=bool(action.get("silent")), banish_on_leave=bool(action.get("banish_on_leave")),
                     defense=bool(action.get("defense")))
        s.guessed = s.guessed or (in_deck and s.drawn > 0)
        done = True
    return done


def _resolution_choices(cards, s: GameState, source, actions: list, targets: tuple):
    """Yields the picks for every way the whole effect can resolve, on a scratch copy."""
    if not actions:
        yield ()
        return
    action, rest = actions[0], actions[1:]
    if not _conditions(cards, s, {"conditions": action.get("if", ())}):
        for tail in _resolution_choices(cards, s, source, rest, targets):
            yield ((),) + tail
        return
    pool = _pick_pool(cards, s, source, action)
    if pool is None:
        options = [()]
    else:
        seen, options = set(), []
        for x in pool:                          # identical copies are one choice
            same = (x.card_id, x.zone, x.player, x.proper, x.position, x.slot if x.card_id is None else 0)
            if same not in seen:
                seen.add(same)
                options.append((x.uid,))
        if action.get("optional"):
            options.append(())                  # "you may": not doing it is a choice too
    filled = False
    for picks in options + ([()] if action.get("fill") else []):
        if action.get("fill") and not picks and filled:
            continue                            # "as many as possible": stop only when none is left
        after = s.copy()
        done = _apply(cards, after, source, action, picks, targets)
        filled = filled or done
        if action.get("fill") and not picks:
            pass
        elif not done and action["kind"] != "restrict" and not action.get("optional"):
            continue
        for tail in _resolution_choices(cards, after, source, rest, targets):
            yield (picks,) + tail


def _effect_actions(cards, s: GameState, card, effect: dict) -> list:
    if not _timing(cards, s, card, effect) or not _conditions(cards, s, effect):
        return []
    locks = effect.get("locks", ())
    # A lock also forbids activating after a Special Summon it would have stopped.
    if any(not may_special(cards, s, cid, extra, locks) for cid, extra in s.special_log):
        return []
    if s.normal_summon_used and any(r["kind"] == "no_normal_summon" for r in locks):
        return []
    kinds = [a["kind"] for a in effect["actions"]]
    if ("negate_activation" in kinds or "negate_effect" in kinds) and not s.chain:
        return []
    costs = _costs(card, effect)
    out: list = []
    for paid, lp in _cost_choices(cards, s, card, costs):
        if lp >= s.lp[0] and lp:
            continue
        after = s.copy()
        if effect["type"] == "activate":
            _deploy(cards, after, card.uid)
        _pay(cards, after, card, costs, paid, lp)
        for r in locks:
            _restrict(after, r)
        target = effect.get("target")
        if target:
            owners = {"opponent": (1,), "any": (0, 1)}.get(target.get("owner"), (0,))
            to_hand = "add_to_hand" in kinds    # Extra Deck monsters never go to the hand
            pool = [x.uid for p in owners for x in after.at(target.get("zone", ("monster", "emz")), p)
                    if (x.uid != card.uid or target.get("self_ok"))
                    and _face_known(x, target.get("filter"))
                    and not (to_hand and x.zone not in FIELD_ZONES
                             and cards.get(x.card_id, {}).get("subtype") in EXTRA_KINDS)
                    and matches(cards, x.card_id, target.get("filter"))]
            count = target.get("count", 1)          # exactly this many, or up to "max"
            sizes = range(1, target["max"] + 1) if "max" in target else (count,)
            groups = chain.from_iterable(combinations(pool, n) for n in sizes)
        else:
            groups = [()]
        for group in groups:
            held = tuple((u, after.cards[u].zone) for u in group)
            for picks in _resolution_choices(cards, after, card.uid, list(effect["actions"]), held):
                out.append(Action("effect", card.uid, card.card_id, effect["id"],
                                  paid=paid, targets=group, picks=picks))
                if len(out) >= MAX_CHOICES:
                    return out
    return out


def legal_actions(cards, s: GameState) -> list:
    """Everything the user can do now. An open chain also allows resolve_chain.

    While a mandatory trigger is waiting, only mandatory triggers are offered."""
    due = pending_mandatory(cards, s)
    if due:
        return due
    out = _normal_summons(cards, s) + _extra_summons(cards, s) + _sets(cards, s)
    for c in s.cards.values():
        if c.player != 0 or c.zone in ("extra", "overlay") or not supported(cards, c.card_id):
            continue
        for e in cards[c.card_id].get("effects", ()):
            out += _effect_actions(cards, s, c, e)
    return out


def pending_mandatory(cards, s: GameState) -> list:
    """Mandatory triggers that must be chained before anything else, in the order the player likes."""
    out: list = []
    for uid, effect_id in s.ready:
        card = s.cards.get(uid)
        if card and supported(cards, card.card_id):
            for e in cards[card.card_id].get("effects", ()):
                if e["id"] == effect_id and e.get("mandatory"):
                    out += _effect_actions(cards, s, card, e)
    return out


def perform(cards, state: GameState, action: Action) -> GameState:
    """Take one of the legal actions. An effect becomes a chain link and is NOT resolved yet."""
    if action not in legal_actions(cards, state):
        raise ValueError(f"not a legal action: {action}")
    return _perform(cards, state, action)


def _perform(cards, state: GameState, action: Action) -> GameState:
    s = state.copy()
    text = describe(cards, state, action)
    card = s.cards[action.uid]
    if action.kind == "set":
        s.ready = s.queued = ()
        move(cards, s, action.uid, _spell_zone(cards[action.card_id]), position="facedown", fresh=True)
    elif action.kind == "normal_summon":
        s.ready = s.queued = ()
        for uid in action.materials:
            move(cards, s, uid, "gy")
        move(cards, s, action.uid, "monster")
        s.normal_summon_used = True
        _event(cards, s, action.uid, ("normal_summoned", "summoned"))
        _flush(s)
    elif action.kind == "extra_summon":
        s.ready = s.queued = ()
        xyz = cards[action.card_id]["subtype"] == "xyz"
        for uid in action.materials:
            if xyz:
                for under in list(s.cards.values()):
                    if under.attached_to == uid:
                        s.cards[under.uid] = replace(under, attached_to=action.uid)
                s.cards[uid] = replace(s.cards[uid], zone="overlay", slot=-1,
                                       used=frozenset(), attached_to=action.uid)
            else:
                move(cards, s, uid, "gy")
        _special(cards, s, action.uid, action.zone, action.slot)
        if cards[action.card_id].get("subtype") == "link":
            for uid in action.materials:
                if s.cards[uid].zone == "gy":
                    _event(cards, s, uid, ("link_material",), action.card_id)
        _event(cards, s, action.uid, (f"{cards[action.card_id]['subtype']}_summoned",))
        _flush(s)
    else:
        d = cards[action.card_id]
        effect = next(e for e in d["effects"] if e["id"] == action.effect_id)
        if not s.chain and effect["type"] != "trigger":
            s.ready = s.queued = ()
        s.ready = tuple(t for t in s.ready if t != (action.uid, effect["id"]))
        is_card = effect["type"] == "activate"
        costs = _costs(card, effect)
        if is_card:
            _deploy(cards, s, action.uid)
        refund = ""
        opt = effect.get("opt")
        if opt:
            if opt["scope"] == "name":
                key = _opt_key(action.card_id, effect)
                s.opt = s.opt | {key}
                refund = key if opt.get("counts") == "activation" else ""
            else:
                s.cards[action.uid] = replace(s.cards[action.uid], used=s.cards[action.uid].used | {effect["id"]})
        lp = sum(c["amount"] for c in costs if c["kind"] == "pay_lp")
        _pay(cards, s, card, costs, action.paid, lp)
        for r in effect.get("locks", ()):
            _restrict(s, r)
        speed = effect.get("spell_speed", 2 if effect["type"] == "quick" or d.get("subtype") == "quick-play"
                           or (is_card and d["kind"] == "trap") else 1)
        s.chain = s.chain + (Link(
            0, action.uid, effect["id"], speed, tuple(zip(effect["actions"], action.picks)),
            tuple((u, s.cards[u].zone) for u in action.targets),
            effect["type"] == "trigger", is_card, s.cards[action.uid].zone, refund),)
    s.note(text)
    return s


def resolve_chain(cards, state: GameState) -> GameState:
    """Resolve every link, last first."""
    if pending_mandatory(cards, state):
        raise ValueError("a mandatory trigger has to be chained first")
    s = state.copy()
    while s.chain:
        link, s.chain = s.chain[-1], s.chain[:-1]
        source = s.cards.get(link.source)
        d = cards.get(source.card_id, {}) if source else {}
        stays = d.get("subtype") in ("continuous", "field", "equip")
        if link.activation_negated:
            if link.opt_refund:
                s.opt = s.opt - {link.opt_refund}
            if link.is_card and source.zone in ("spell", "field"):
                move(cards, s, link.source, "gy")
            s.note(f"{link.effect_id}: activation negated")
            continue
        if link.effect_negated or (source and (source.negated or source.silent)
                                       and source.zone in ("monster", "emz")):
            s.note(f"{link.effect_id}: effect negated")
        elif link.is_card and stays and source.zone not in ("spell", "field"):
            s.note(f"{link.effect_id}: the card left the field")
        else:
            failed = False
            for action, picks in link.actions:
                kind = action["kind"]
                if failed and kind != "restrict":   # what the effect forbids holds either way
                    continue
                if kind in ("negate_activation", "negate_effect"):
                    if s.chain:
                        flag = "activation_negated" if kind == "negate_activation" else "effect_negated"
                        s.chain = s.chain[:-1] + (replace(s.chain[-1], **{flag: True}),)
                elif kind in _REPORTED:
                    _REPORTED[kind](cards, s, link.targets)
                elif not _conditions(cards, s, {"conditions": action.get("if", ())}):
                    continue
                elif (not _apply(cards, s, link.source, action, picks, link.targets, link.origin)
                      and not action.get("optional") and not action.get("fill")):
                    s.note(f"{link.effect_id}: {kind} could not be done")
                    failed = True
        if link.is_card and not stays and s.cards[link.source].zone in ("spell", "field"):
            move(cards, s, link.source, "gy")
    _flush(s)
    return s


def _negate_monster(cards, s: GameState, targets: tuple) -> None:
    for uid, zone in targets:
        if uid in s.cards and s.cards[uid].zone == zone:
            s.cards[uid] = replace(s.cards[uid], silent=True)


def _droll(cards, s: GameState, targets: tuple) -> None:
    _restrict(s, {"kind": "no_deck_add"})


def _nibiru(cards, s: GameState, targets: tuple) -> None:
    for card in s.monsters(0) + s.monsters(1):
        if card.position == "faceup":
            move(cards, s, card.uid, "gy")
    s.add(None, "monster", 1)           # Nibiru, on the opponent's side
    if s.free_slots("monster"):
        s.add(None, "monster", 0, token=True)   # the Token it leaves you


def _lancea(cards, s: GameState, targets: tuple) -> None:
    _restrict(s, {"kind": "no_banish"})


_REPORTED = {"negate_monster": _negate_monster, "droll": _droll, "nibiru": _nibiru, "lancea": _lancea}
INTERRUPTIONS = ("negate_activation", "negate_effect", "destroy", "banish") + tuple(_REPORTED)


def interrupt(cards, state: GameState, kind: str, uid: Optional[int] = None, speed: int = 2) -> GameState:
    """An opponent's response that the user reports: it joins the chain and the chain resolves."""
    if kind not in INTERRUPTIONS:
        raise ValueError(f"unsupported interruption {kind!r}")
    if state.chain and speed < max(2, state.chain[-1].speed):
        raise ValueError("that Spell Speed cannot respond to this chain")
    s = state.copy()
    action = {"kind": kind}
    targets: tuple = ()
    if kind in ("destroy", "banish"):
        zones = FIELD_ZONES if kind == "destroy" else FIELD_ZONES + ("gy",)
        if uid not in s.cards or s.cards[uid].zone not in zones:
            raise ValueError("destroy needs a card on the field, banish one there or in the Graveyard")
        action["target"] = True
        targets = ((uid, s.cards[uid].zone),)
    elif kind == "negate_monster":                  # Effect Veiler, Infinite Impermanence
        card = s.cards.get(uid)
        if not card or card.zone not in ("monster", "emz") or card.position != "faceup":
            raise ValueError("negate_monster needs a face-up monster on the field")
        targets = ((uid, card.zone),)
    elif kind == "nibiru":
        if s.phase not in MAIN_PHASES or len(s.special_log) + s.normal_summon_used < 5:
            raise ValueError("Nibiru needs a Main Phase after 5 summons")
    elif kind not in ("droll", "lancea") and not s.chain:
        raise ValueError("there is nothing to negate")
    s.chain = s.chain + (Link(1, None, f"opponent {kind}", speed, ((action, ()),), targets),)
    s.note(f"opponent: {kind}")
    # Your waiting triggers come before the opponent's response, so one not chained by now was declined.
    return resolve_chain(cards, s)


# ── Opponent hand traps ──────────────────────────────────────────────
# What each may answer and what it then does, from the paraphrases in MALISS_KNOWLEDGE.md (Artifact
# Lancea is not in it). None was checked in the game. The user's own copies stay unsupported.

HAND_TRAPS = {
    "ash_blossom": {"does": "negate_effect", "once": True},
    "ghost_belle": {"does": "negate_activation", "once": True},
    "ghost_ogre": {"does": "destroy", "once": True},
    "effect_veiler": {"does": "negate_monster"},
    "infinite_impermanence": {"does": "negate_monster", "unmodelled": "the column a Set copy negates"},
    "droll_and_lock_bird": {"does": "droll", "once": True},
    "nibiru": {"does": "nibiru", "once": True, "unmodelled": "the Token's stats"},
    "artifact_lancea": {"does": "lancea", "once": True, "unmodelled": "Lancea as a card on their field"},
    # These stop nothing: they draw for each Summon from these zones.
    "mulcharmy_fuwalos": {"does": "draws", "once": True, "from": ("deck", "extra"),
                          "unmodelled": "what they draw and their End Phase"},
    "mulcharmy_purulia": {"does": "draws", "once": True, "from": ("hand",),
                          "unmodelled": "what they draw and their End Phase"},
}


def _adds_from_deck(action: dict) -> bool:
    """What Ash Blossom answers. Banishing from the Deck and Setting from it are neither."""
    kind = action["kind"]
    if kind in ("search", "draw"):
        return True
    return kind in ("special_summon", "send_to_gy") and not action.get("self") and "deck" in action.get(
        "from", ("deck",) if kind == "send_to_gy" else ("hand",))


def _uses_gy(action: dict, targets: tuple) -> bool:
    """What Ghost Belle answers: adding, summoning or banishing out of a Graveyard."""
    if action["kind"] not in ("search", "special_summon", "add_to_hand", "to_deck", "banish"):
        return False
    if action.get("target"):
        return any(zone == "gy" for _, zone in targets)
    return "gy" in action.get("from", ())


def responses(cards, s: GameState, trap: str) -> list:
    """The ways this hand trap can be used on this position: target uids, or None where it has no
    target. Empty: it can't be used now. Waiting triggers of yours must have been chained first."""
    spec = HAND_TRAPS.get(trap)
    if spec is None or (spec.get("once") and trap in s.their_used) or (s.ready and not s.chain):
        return []
    does, top = spec["does"], s.chain[-1] if s.chain else None
    if top and top.player != 0:
        top = None
    if does in ("negate_effect", "negate_activation"):
        if not top or top.activation_negated or top.effect_negated:
            return []
        hit = any(_adds_from_deck(a) if does == "negate_effect" else _uses_gy(a, top.targets)
                  for a, _ in top.actions)
        return [None] if hit else []
    if does == "destroy":                           # not the activation of a Spell or Trap card itself
        if not top or top.source not in s.cards or (top.is_card and top.origin != "monster"):
            return []
        return [top.source] if (top.origin in FIELD_ZONES and s.cards[top.source].zone in FIELD_ZONES) else []
    if does == "negate_monster":
        if trap == "effect_veiler" and s.phase not in MAIN_PHASES:
            return []
        return [c.uid for c in s.monsters() if c.position == "faceup" and not (c.negated or c.silent)
                and cards.get(c.card_id, {}).get("effects")]
    if does == "droll":
        return [None] if s.added and not any(r["kind"] == "no_deck_add" for r in s.restrictions) else []
    if does == "nibiru":
        ripe = s.phase in MAIN_PHASES and len(s.special_log) + s.normal_summon_used >= 5
        return [None] if ripe and any(c.position == "faceup" for c in s.monsters()) else []
    if does == "draws":                             # only with no cards on their side
        return [] if s.at(FIELD_ZONES, 1) else [None]
    return [None]


def respond(cards, state: GameState, trap: str, uid: Optional[int] = None) -> GameState:
    """The opponent uses a hand trap: what it does joins the chain and the chain resolves."""
    if uid not in responses(cards, state, trap):
        raise ValueError(f"{trap} can't be used like that now")
    s = state.copy()
    s.their_used = s.their_used | {trap}
    if HAND_TRAPS[trap]["does"] == "draws":
        s.note(f"opponent: {trap}")
        return s
    return interrupt(cards, s, HAND_TRAPS[trap]["does"], uid=uid)


def summons(before: GameState, after: GameState, zones: tuple) -> int:
    """How many of your monsters arrived on the field from these zones between two positions."""
    return sum(c.zone in ("monster", "emz") and c.player == 0 and uid in before.cards
               and before.cards[uid].zone in zones for uid, c in after.cards.items())


# ── Battle damage ────────────────────────────────────────────────────

def damage(cards, s: GameState) -> int:
    """Direct attack damage open this turn. None on turn 1, after Main Phase 1, or past their monsters:
    battles are not modelled. ATK boosts aren't either, so the real figure can be higher."""
    if s.turn == 1 or s.phase not in ("main1", "battle") or s.monsters(1):
        return 0
    return sum(cards.get(c.card_id, {}).get("atk") or 0 for c in s.monsters()
               if c.position == "faceup" and not c.silent and not c.defense)


def lethal(cards, s: GameState) -> bool:
    return s.lp[1] <= 0 or damage(cards, s) >= s.lp[1]
