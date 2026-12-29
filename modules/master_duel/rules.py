"""
Data-defined card rules: validation, legal actions, chains and Extra Deck summons.

A card does something here only if it is marked verified AND every part of its rule data is one this
module understands. Anything else is "unsupported": no action is offered for it. Where the real game
allows more than is modelled, this offers less, never more.

`cards` everywhere is a mapping card_id -> card definition (see ARCHITECTURE.md).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import combinations
from typing import Optional

from .state import FIELD_ZONES, MAIN_PHASES, GameState, Link

MAX_CHOICES = 64            # per effect or summon; more is reported as truncated
EXTRA_KINDS = ("link", "xyz", "synchro", "fusion")

FILTER_KEYS = {"id", "ids", "not_id", "kind", "subtype", "level", "level_min", "level_max",
               "attribute", "race", "archetype", "tuner"}
CARD_KEYS = {"id", "name", "kind", "subtype", "level", "rank", "link", "arrows", "tuner", "attribute",
             "race", "archetypes", "atk", "def", "text", "verified", "effects", "summon",
             "no_normal_summon", "no_special_summon"}
EFFECT_KEYS = {"id", "type", "spell_speed", "location", "when", "conditions", "cost", "target",
               "actions", "opt", "locks", "phases"}
EFFECT_TYPES = {"activate", "ignition", "quick", "trigger"}
EVENTS = {"normal_summoned", "special_summoned", "summoned", "sent_to_gy"}
CONDITION_KEYS = {"controls": {"filter", "min", "owner"}, "controls_no_monsters": set(),
                  "gy_has": {"filter", "min"}, "lp_min": {"amount"}}
COST_KEYS = {"discard": {"count", "filter"}, "send": {"count", "filter", "from"},
             "tribute": {"count", "filter"}, "detach": {"count"}, "pay_lp": {"amount"},
             "discard_self": set(), "send_self": set(), "banish_self": set()}
ACTION_KEYS = {"search": {"filter"}, "special_summon": {"from", "filter", "target", "self"},
               "send_to_gy": {"from", "filter", "target"}, "banish": {"from", "filter", "target"},
               "destroy": {"target"}, "add_to_hand": {"target"}, "draw": {"count"},
               "damage": {"amount"}, "restrict": {"restriction"},
               "negate_activation": set(), "negate_effect": set()}
RESTRICTION_KINDS = {"special_summon", "extra_deck", "no_normal_summon"}
SUMMON_KEYS = {"min", "max", "filter", "require", "tuners"}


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
        keys(obj, table[kind] | {"kind"}, f"{where} {kind}")
        flt(obj.get("filter"), where)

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
            for c in e.get("cost", ()):
                typed(c, COST_KEYS, "cost")
            if "target" in e:
                keys(e["target"], {"zone", "owner", "filter", "count"}, "target")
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
            opt = e.get("opt")
            if opt is not None:
                keys(opt, {"scope", "counts"}, "opt")
                if opt.get("scope") not in ("copy", "name") or opt.get("counts", "use") not in ("use", "activation"):
                    bad.append("opt: scope is copy or name, counts is use or activation")
    except (AttributeError, TypeError, KeyError) as exc:
        bad.append(f"malformed rule data: {exc}")
    return bad


def supported(cards, card_id) -> bool:
    d = cards.get(card_id)
    return bool(d and d.get("verified") and not validate_card(d))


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
    return True


@dataclass(frozen=True)
class Action:
    """One thing the player does. `kind` is normal_summon, extra_summon or effect."""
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

def _event(cards, s: GameState, uid: int, events: tuple) -> None:
    card = s.cards[uid]
    if not supported(cards, card.card_id):
        return
    for e in cards[card.card_id].get("effects", ()):
        if e["type"] == "trigger" and e["when"] in events and card.player == 0:
            s.queued = s.queued + ((uid, e["id"]),)


def move(cards, s: GameState, uid: int, zone: str, slot: int = -1, **changes) -> None:
    card = s.cards[uid]
    if zone in ("monster", "emz", "spell", "field") and slot < 0:
        slot = s.free_slots(zone, card.player)[0]
    changes.setdefault("position", "faceup")
    changes.setdefault("attached_to", None)
    s.cards[uid] = replace(card, zone=zone, slot=slot, used=frozenset(), **changes)
    # Materials under a monster that leaves the field go to the Graveyard.
    if zone not in ("monster", "emz"):
        for other in list(s.cards.values()):
            if other.attached_to == uid:
                move(cards, s, other.uid, "gy")
    if zone == "gy" and card.zone != "gy":
        _event(cards, s, uid, ("sent_to_gy",))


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


def _special(cards, s: GameState, uid: int, zone: str, slot: int = -1) -> None:
    card = s.cards[uid]
    from_extra = card.zone == "extra"
    move(cards, s, uid, zone, slot, proper=card.proper or from_extra)
    s.special_log = s.special_log + ((card.card_id, from_extra),)
    _event(cards, s, uid, ("special_summoned", "summoned"))


def _flush(s: GameState) -> None:
    """With no chain open, what was just raised is what may be activated now."""
    s.ready, s.queued = s.queued, ()


def _count_as(d: dict) -> tuple:
    return (1, d["link"]) if d.get("subtype") == "link" and d.get("link", 0) > 1 else (1,)


# ── Summons ──────────────────────────────────────────────────────────

def linked_slots(cards, s: GameState) -> set:
    """Main Monster Zones pointed to by the user's own Link Monsters."""
    out = set()
    for c in s.monsters():
        for arrow in cards.get(c.card_id, {}).get("arrows", ()):
            if c.zone == "emz":
                base = 1 if c.slot == 0 else 3      # column under this Extra Monster Zone
                step = {"bl": -1, "b": 0, "br": 1}.get(arrow)
            else:
                base = c.slot
                step = {"l": -1, "r": 1}.get(arrow)
            if step is not None and 0 <= base + step < 5:
                out.add(base + step)
    return out


def _extra_zone(cards, s: GameState, subtype: str) -> Optional[tuple]:
    """Where an Extra Deck monster can go, given the state after its materials left."""
    free_main = s.free_slots("monster")
    if subtype == "link":
        free_main = [i for i in free_main if i in linked_slots(cards, s)]
    if free_main:
        return "monster", free_main[0]
    if not s.at("emz") and s.free_slots("emz"):
        return "emz", s.free_slots("emz")[0]
    return None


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
        if d.get("subtype") in EXTRA_KINDS or d.get("level") is None:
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
        for n in range(1, len(field) + 1):
            for mats in combinations(field, n):
                if not materials_ok(cards, d, [m.card_id for m in mats]):
                    continue
                after = s.copy()
                for m in mats:
                    del after.cards[m.uid]
                where = _extra_zone(cards, after, d["subtype"])
                if where:
                    out.append(Action("extra_summon", c.uid, c.card_id,
                                      materials=tuple(m.uid for m in mats), zone=where[0], slot=where[1]))
    return out[:MAX_CHOICES]


# ── Effects ──────────────────────────────────────────────────────────

def _conditions(cards, s: GameState, effect: dict) -> bool:
    for c in effect.get("conditions", ()):
        if c["kind"] == "controls":
            own = s.at(FIELD_ZONES, 1 if c.get("owner") == "opponent" else 0)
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
    if kind == "trigger":
        if (card.uid, effect["id"]) not in s.ready or (s.chain and not s.chain[-1].is_trigger):
            return False
    elif s.chain and speed < max(2, s.chain[-1].speed):
        return False
    phases = effect.get("phases") or (MAIN_PHASES if speed == 1 and kind != "trigger" else None)
    if phases and s.phase not in phases:
        return False
    if kind == "activate":
        # Spells from the hand only; setting cards is not modelled, so Traps can't be activated from it.
        if d["kind"] != "spell" or card.zone != "hand":
            return False
        if not s.free_slots("field" if d.get("subtype") == "field" else "spell"):
            return False
    else:
        default = {"monster": ("monster", "emz"), "spell": ("spell", "field"), "trap": ("spell",)}[d["kind"]]
        if kind == "trigger" and effect["when"] == "sent_to_gy":
            default = ("gy",)
        if card.zone not in tuple(effect.get("location") or default) or card.position != "faceup":
            return False
    opt = effect.get("opt")
    if opt:
        if opt["scope"] == "name" and _opt_key(card.card_id, effect) in s.opt:
            return False
        if opt["scope"] == "copy" and effect["id"] in card.used:
            return False
    return True


def _cost_choices(cards, s: GameState, card, costs: list, chosen: tuple = ()):
    """Yields (uids paid, life points paid) for every way of paying."""
    if not costs:
        yield chosen, 0
        return
    cost, rest = costs[0], costs[1:]
    kind = cost["kind"]
    if kind == "pay_lp":
        for uids, lp in _cost_choices(cards, s, card, rest, chosen):
            yield uids, lp + cost["amount"]
        return
    if kind.endswith("_self"):
        pools, count = [[card]], 1
    else:
        if kind == "discard":
            pool = s.at("hand")
        elif kind == "send":
            pool = s.at(cost.get("from", ("hand", "monster", "emz")))
        elif kind == "tribute":
            pool = s.monsters()
        else:
            pool = [x for x in s.cards.values() if x.attached_to == card.uid]
        pools = [[x for x in pool if x.uid != card.uid and matches(cards, x.card_id, cost.get("filter"))]]
        count = cost.get("count", 1)
    for combo in combinations([x.uid for x in pools[0] if x.uid not in chosen], count):
        yield from _cost_choices(cards, s, card, rest, chosen + combo)


def _pay(cards, s: GameState, card, costs: list, uids: tuple, lp: int) -> None:
    s.lp[0] -= lp
    banish = card.uid if any(c["kind"] == "banish_self" for c in costs) else None
    for uid in uids:
        move(cards, s, uid, "banished" if uid == banish else "gy")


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
    elif kind in ("send_to_gy", "banish"):
        pool = s.at(action.get("from", ("deck",)))
    else:
        return None
    return [x for x in pool if x.card_id and matches(cards, x.card_id, action.get("filter"))
            and (kind != "special_summon" or _revivable(cards, x))]


def _revivable(cards, card) -> bool:
    d = cards.get(card.card_id)
    if not supported(cards, card.card_id) or d["kind"] != "monster" or d.get("no_special_summon"):
        return False
    return d.get("subtype") not in EXTRA_KINDS or card.proper


def _apply(cards, s: GameState, source, action: dict, picks: tuple, targets: tuple) -> bool:
    """One effect action at resolution. False when it could not be done."""
    kind = action["kind"]
    if kind in ("negate_activation", "negate_effect"):
        return True                                 # resolve_chain marks the link below
    if kind == "draw":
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
        if kind == "search" or kind == "add_to_hand":
            move(cards, s, uid, "hand")
        elif kind in ("destroy", "send_to_gy"):
            move(cards, s, uid, "gy")
        elif kind == "banish":
            move(cards, s, uid, "banished")
        elif kind == "special_summon":
            if (not _revivable(cards, card) or not s.free_slots("monster")
                    or not may_special(cards, s, card.card_id, False)):
                continue
            _special(cards, s, uid, "monster")
        done = True
    return done


def _resolution_choices(cards, s: GameState, source, actions: list, targets: tuple):
    """Yields the picks for every way the whole effect can resolve, on a scratch copy."""
    if not actions:
        yield ()
        return
    action, rest = actions[0], actions[1:]
    pool = _pick_pool(cards, s, source, action)
    if pool is None:
        options = [()]
    else:
        seen, options = set(), []
        for x in pool:                          # identical copies are one choice
            same = (x.card_id, x.zone, x.proper)
            if same not in seen:
                seen.add(same)
                options.append((x.uid,))
    for picks in options:
        after = s.copy()
        if not _apply(cards, after, source, action, picks, targets) and action["kind"] != "restrict":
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
    kinds = [a["kind"] for a in effect["actions"]]
    if ("negate_activation" in kinds or "negate_effect" in kinds) and not s.chain:
        return []
    costs = list(effect.get("cost", ()))
    out: list = []
    for paid, lp in _cost_choices(cards, s, card, costs):
        if lp >= s.lp[0] and lp:
            continue
        after = s.copy()
        if effect["type"] == "activate":
            move(cards, after, card.uid, "field" if cards[card.card_id].get("subtype") == "field" else "spell")
        _pay(cards, after, card, costs, paid, lp)
        for r in locks:
            _restrict(after, r)
        target = effect.get("target")
        if target:
            owner = 1 if target.get("owner") == "opponent" else 0
            pool = [x.uid for x in after.at(target.get("zone", ("monster", "emz")), owner)
                    if x.uid != card.uid and matches(cards, x.card_id, target.get("filter"))]
            groups = combinations(pool, target.get("count", 1))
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
    """Everything the user can do now. An open chain also allows resolve_chain."""
    out = _normal_summons(cards, s) + _extra_summons(cards, s)
    for c in s.cards.values():
        if c.player != 0 or not supported(cards, c.card_id):
            continue
        for e in cards[c.card_id].get("effects", ()):
            out += _effect_actions(cards, s, c, e)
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
    if action.kind == "normal_summon":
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
        _flush(s)
    else:
        d = cards[action.card_id]
        effect = next(e for e in d["effects"] if e["id"] == action.effect_id)
        if not s.chain and effect["type"] != "trigger":
            s.ready = s.queued = ()
        s.ready = tuple(t for t in s.ready if t != (action.uid, effect["id"]))
        is_card = effect["type"] == "activate"
        if is_card:
            move(cards, s, action.uid, "field" if d.get("subtype") == "field" else "spell")
        refund = ""
        opt = effect.get("opt")
        if opt:
            if opt["scope"] == "name":
                key = _opt_key(action.card_id, effect)
                s.opt = s.opt | {key}
                refund = key if opt.get("counts") == "activation" else ""
            else:
                s.cards[action.uid] = replace(s.cards[action.uid], used=s.cards[action.uid].used | {effect["id"]})
        costs = list(effect.get("cost", ()))
        lp = sum(c["amount"] for c in costs if c["kind"] == "pay_lp")
        _pay(cards, s, card, costs, action.paid, lp)
        for r in effect.get("locks", ()):
            _restrict(s, r)
        speed = effect.get("spell_speed",
                           2 if effect["type"] == "quick" or d.get("subtype") == "quick-play" else 1)
        s.chain = s.chain + (Link(
            0, action.uid, effect["id"], speed, tuple(zip(effect["actions"], action.picks)),
            tuple((u, s.cards[u].zone) for u in action.targets),
            effect["type"] == "trigger", is_card, refund),)
    s.note(text)
    return s


def resolve_chain(cards, state: GameState) -> GameState:
    """Resolve every link, last first."""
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
        if link.effect_negated:
            s.note(f"{link.effect_id}: effect negated")
        elif link.is_card and stays and source.zone not in ("spell", "field"):
            s.note(f"{link.effect_id}: the card left the field")
        else:
            for action, picks in link.actions:
                kind = action["kind"]
                if kind in ("negate_activation", "negate_effect"):
                    if s.chain:
                        flag = "activation_negated" if kind == "negate_activation" else "effect_negated"
                        s.chain = s.chain[:-1] + (replace(s.chain[-1], **{flag: True}),)
                elif not _apply(cards, s, link.source, action, picks, link.targets):
                    s.note(f"{link.effect_id}: {kind} could not be done")
                    break
        if link.is_card and not stays and s.cards[link.source].zone in ("spell", "field"):
            move(cards, s, link.source, "gy")
    _flush(s)
    return s


INTERRUPTIONS = ("negate_activation", "negate_effect", "destroy", "banish")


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
        if uid not in s.cards:
            raise ValueError("destroy and banish need a card on the board")
        action["target"] = True
        targets = ((uid, s.cards[uid].zone),)
    elif not s.chain:
        raise ValueError("there is nothing to negate")
    s.chain = s.chain + (Link(1, None, f"opponent {kind}", speed, ((action, ()),), targets),)
    s.note(f"opponent: {kind}")
    return resolve_chain(cards, s)
