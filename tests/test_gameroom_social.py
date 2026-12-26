import copy
import json
import random
from collections import Counter

import pytest

from modules.gameroom import core
from modules.gameroom.core import Illegal
from modules.gameroom.games import _social_mind as mind
from modules.gameroom.games import _social_talk as talk
from modules.gameroom.games.social import GAME as G
from modules.gameroom.games.social import MIX
from tests.gameroom_kit import fresh

NAMES = ["Sam", "Lumi", "Lux", "Rook", "Rook 2", "Biscuit", "Vector", "Mina", "Theo"]
SEVEN = ["purser", "lamplighter", "snuffer", "snuffer", "stowaway", "passenger", "passenger"]


def do(s, seat, now=0.0, seed=1, **action):
    return G.play(s, seat, action, random.Random(seed), now)


def table(roles=SEVEN, **opts):
    s, _ = fresh(G, len(roles), opts=opts)
    s["roles"] = list(roles)
    return s


def sleep(s, **picks):
    """Everybody picks; seats that aren't named take the first they can."""
    out = []
    for i in list(G.turn(s)):
        out += do(s, i, type="night", target=picks.get(f"p{i}", G._targets(s, i)[0]))
    return out


def talk_on(s):
    while s["phase"] in ("talk", "defence"):
        do(s, G.turn(s)[0], type="say", **{"pass": True})


def ballot(s, votes):
    out = []
    for i in list(G.turn(s)):
        out += do(s, i, type="vote", target=votes.get(i))
    return out


def match(n, seed, who=lambda role: "medium", opts=None, each=None):
    s, _ = fresh(G, n, seed=seed, opts=opts)
    rng = random.Random(seed)
    events = []
    while not s["won"]:
        i = rng.choice(G.turn(s))
        view = G.view(s, i)
        if each:
            each(s, i, view)
        events += G.play(s, i, G.bot(view, i, who(s["roles"][i]), rng), rng, 0.0)
    return s, events


def test_the_first_night_puts_out_nothing_and_everybody_acts():
    s = table()
    assert G.turn(s) == list(range(7))
    events = sleep(s, p0=2)
    assert s["alive"] == [True] * 7 and s["phase"] == "talk"
    assert all(e["to"] == [e["seat"]] for e in events if e["kind"] == "pick") and events[-1]["to"] is None
    assert G.view(s, 0)["me"]["notes"] == [{"night": 1, "act": "read", "t": 2, "soot": True}]


def test_a_tended_lantern_stays_lit_and_not_twice_in_a_row():
    s = table()
    sleep(s, p1=0)
    talk_on(s)
    ballot(s, {})
    assert s["phase"] == "night" and s["day"] == 2 and 0 not in G._targets(s, 1)
    with pytest.raises(Illegal, match="last night"):
        do(s, 1, type="night", target=0)
    before = copy.deepcopy(s)
    sleep(s, p1=5, p2=5, p3=5)
    assert s["alive"][5] and G.view(s, 1)["me"]["notes"][-1]["held"] is True
    sleep(before, p1=6, p2=5, p3=5)
    assert not before["alive"][5] and before["gone"]["5"] == {"day": 2, "how": "asleep", "role": "passenger", "side": "lantern"}


def test_snuffers_can_not_pick_each_other_and_see_each_others_wish():
    s = table()
    sleep(s)
    talk_on(s)
    ballot(s, {})
    with pytest.raises(Illegal, match="your own side"):
        do(s, 2, type="night", target=3)
    e = do(s, 2, type="night", target=6)
    assert e[0]["to"] == [2, 3] and G.view(s, 3)["me"]["picks"] == {"2": 6}
    assert "picks" not in G.view(s, None) and G.view(s, 0)["me"]["picks"] == {}


def test_the_vote_ties_vouches_and_a_second_vote():
    s = table()
    sleep(s)
    talk_on(s)
    ballot(s, {0: 2, 1: 2, 3: 5, 4: 5})                      # three votes for nobody: that's more
    assert s["days"][0]["ashore"] is None and s["day"] == 2
    s = table()
    sleep(s)
    talk_on(s)
    ballot(s, {0: 2, 1: 2, 5: 2, 2: 5, 3: 5, 4: 5})
    assert s["ballot"] == [2, 5] and s["phase"] == "vote"
    with pytest.raises(Illegal, match="tied"):
        do(s, 0, type="vote", target=3)
    ballot(s, {0: 2, 1: 2, 5: 2, 2: 5, 3: 5, 4: 5})
    assert s["days"][0]["ashore"] is None and len(s["days"][0]["votes"]) == 2
    s = table()
    sleep(s)
    do(s, 0, type="say", marks=[{"k": "vouch", "t": 5}])
    talk_on(s)
    events = ballot(s, {0: 2, 1: 2, 5: 2, 2: 5, 3: 5, 4: 5})
    assert s["days"][0]["ashore"] == 2 and any(e["kind"] == "spared" for e in events)


def test_a_vouch_costs_you_when_it_was_wrong_or_broken():
    s = table()
    sleep(s)
    do(s, 0, type="say", marks=[{"k": "vouch", "t": 2}])
    talk_on(s)
    ballot(s, {1: 2, 3: 2, 4: 2, 5: 2})
    assert s["mute"] == [0] and s["points"] == {"0": -1} and s["roles"][2] == "snuffer"
    sleep(s, p0=3, p1=6, p3=4)
    talk_on(s)
    assert 0 not in G.turn(s)
    assert not s["alive"][4]
    ballot(s, {1: 3, 5: 3, 6: 3})
    assert s["won"] == "lantern" and G.over(s)["winners"] == [0, 1, 5, 6]
    s = table()
    sleep(s)
    do(s, 0, type="say", marks=[{"k": "vouch", "t": 2}])
    talk_on(s)
    assert any(e["kind"] == "broken" for e in ballot(s, {0: 2, 1: 2, 5: 2, 6: 2})) and s["mute"] == []
    s = table(reveal="none")
    sleep(s)
    do(s, 0, type="say", marks=[{"k": "vouch", "t": 2}])
    talk_on(s)
    events = ballot(s, {1: 2, 3: 2, 4: 2, 5: 2})
    assert s["mute"] == [] and s["gone"]["2"]["role"] is None and "snuffer" not in json.dumps(events)


def test_three_ways_to_win_and_the_harbour():
    s = table()
    sleep(s)
    talk_on(s)
    ballot(s, {i: 4 for i in range(7) if i != 4})
    assert s["home"] == 4 and not s["won"]
    sleep(s, p1=6, p2=5, p3=5)
    talk_on(s)
    ballot(s, {i: 6 for i in (0, 1, 2, 3)})
    assert s["won"] == "snuffer" and G.over(s)["winners"] == [2, 3, 4] and G.turn(s) == []
    assert G.view(s, None)["roles"] == s["roles"] and "stowaway got home" in G.over(s)["why"]
    s = table(days=3)
    for day in range(3):
        sleep(s, p1=[0, 5, 0][day], p2=[0, 5, 0][day], p3=[0, 5, 0][day])
        talk_on(s)
        ballot(s, {})
    assert s["won"] == "snuffer" and "harbour" in s["why"] and all(s["alive"])


def test_accused_people_answer_and_others_put_in_a_word():
    s = table(rounds=1)
    sleep(s)
    first = s["order"][0]
    do(s, first, type="say", marks=[{"k": "accuse", "t": 5, "why": ""}])
    other = next(i for i in G.free(s) if i not in (5, first))
    at = s["at"]
    do(s, other, type="say", text="I don't trust {5} either.")
    assert s["at"] == at and s["said"][-1]["aside"] and s["said"][-1]["marks"][0]["k"] == "accuse"
    do(s, other, type="say", text="Really not.")
    with pytest.raises(Illegal, match="had your say"):
        do(s, other, type="say", text="And again.")
    with pytest.raises(Illegal):
        do(s, other, type="say", **{"pass": True})
    while s["phase"] == "talk":
        do(s, G.turn(s)[0], type="say", **{"pass": True})
    assert s["phase"] == "defence" and G.turn(s) == [5]
    do(s, 5, type="say", text="It wasn't me!")
    assert s["phase"] == "vote" and s["said"][-1]["marks"] == [{"k": "deny"}]


def test_reasons_have_to_be_true_and_the_out_are_out():
    s = table()
    sleep(s)
    who = G.turn(s)[0]
    t = 5 if who != 5 else 6
    with pytest.raises(Illegal, match="isn't what happened"):
        do(s, who, type="say", marks=[{"k": "accuse", "t": t, "why": "vote"}])
    for bad in ([{"k": "claim", "role": "king"}], [{"k": "accuse", "t": who}], [{"k": "accuse", "t": 99}], [], "x", [{"k": "accuse", "t": True}]):
        with pytest.raises(Illegal):
            do(s, who, type="say", marks=bad)
    talk_on(s)
    ballot(s, {i: 5 for i in (0, 1, 2, 3)})
    with pytest.raises(Illegal, match="out of this one"):
        do(s, 5, type="night", target=0)
    with pytest.raises(Illegal, match="already out"):
        do(s, 0, type="night", target=5)
    assert talk.reasons(s, 0)[0] == {"why": "vote", "y": 5, "d": 1} and all(r["why"] != "vote" for r in talk.reasons(s, 6))


def test_clocks_move_on():
    s = table(clock=45)
    assert G.deadline(s) == 45 + 28
    G.expire(s, random.Random(1), 73.0)
    assert s["phase"] == "talk" and G.deadline(s) == 118.0
    n = len(s["order"])
    for i in range(n):
        G.expire(s, random.Random(1), 118.0 + i)
    assert s["phase"] == "vote"
    G.expire(s, random.Random(1), 900.0)
    assert s["phase"] == "night" and s["day"] == 2


def swapped(s, seat):
    """The same match with hidden things changed that this seat can't know: other people's roles, and what they did at night."""
    t = copy.deepcopy(s)
    role = s["roles"][seat] if seat is not None else None
    know = {a["t"] for a in s["acts"] if a["seat"] == seat and a["act"] == "read"} if seat is not None and s["alive"][seat] else set()
    free = [i for i in range(s["n"]) if i != seat and i not in know and not (s["gone"].get(str(i)) or {}).get("side")]
    if role == "snuffer" and s["alive"][seat]:
        free = [i for i in free if s["roles"][i] != "snuffer"]
    roles = [t["roles"][i] for i in free]
    for i, r in zip(free, roles[1:] + roles[:1]):
        t["roles"][i] = r
    pals = {i for i, r in enumerate(s["roles"]) if r == "snuffer"} if role == "snuffer" else set()
    for a in t["acts"]:
        if a["seat"] != seat and a["seat"] not in pals:
            a["t"] = (a["t"] + 1) % s["n"]
            a.pop("held", None)
    for k in t["picks"]:
        if int(k) != seat and int(k) not in pals:
            t["picks"][k] = (t["picks"][k] + 1) % s["n"]
    for k in t["votes"]:
        if int(k) != seat:
            t["votes"][k] = 0
    t["points"], t["home"] = {}, None
    return t, free


@pytest.mark.parametrize("reveal", ("role", "side", "none"))
def test_no_view_changes_with_what_it_must_not_know(reveal):
    changed = Counter()

    def each(s, i, view):
        for seat in [*range(s["n"]), None]:
            t, free = swapped(s, seat)
            changed[t["roles"] != s["roles"]] += 1
            assert json.dumps(G.view(s, seat)) == json.dumps(G.view(t, seat)), (seat, s["phase"])
            if seat is not None and not s["alive"][seat]:
                me = G.view(s, seat)["me"]
                assert me["partners"] == [] and me["notes"] == [] and me["picks"] == {}
    for n in (5, 7, 9):
        s, events = match(n, n, lambda role: "easy", {"reveal": reveal, "rounds": 1}, each)
        for e in events:
            if e["kind"] == "pick":
                a = e["seat"]
                assert e["to"] == [a] or all(s["roles"][i] == "snuffer" for i in e["to"]) and s["roles"][a] == "snuffer"
            else:
                assert e["to"] is None
                if reveal == "none" and e["kind"] in ("asleep", "ashore", "muted"):
                    assert not any(r in e["text"] for r in talk.ROLES)
    assert changed[True] > 200


def test_beliefs_follow_the_evidence():
    s = table()
    sleep(s, p0=2)
    b = mind.beliefs(G.view(s, 0), 0, "hard", random.Random(1))
    assert b["snuffer"][2] > 0.6 and b["snuffer"][0] < 1e-9 and abs(sum(b["snuffer"]) - 2) < 1e-6 and abs(sum(b["purser"]) - 1) < 1e-6
    assert abs(b["snuffer"][2] + b["stowaway"][2] - 1) < 1e-6                       # soot is one or the other
    before = mind.beliefs(G.view(s, 5), 5, "hard", random.Random(1))["snuffer"][3]
    s["said"].append({"day": 1, "seat": 0, "marks": [{"k": "claim", "role": "purser"}, {"k": "found", "t": 3, "soot": True}], "text": "", "aside": False, "phase": "talk", "own": False})
    assert mind.beliefs(G.view(s, 5), 5, "hard", random.Random(1))["snuffer"][3] > before + 0.1
    assert G.bot(G.view(s, 3), 3, "hard", random.Random(2)) is not None


def test_levels_and_balance():
    """Small numbers for every day; the long run is in the notes above MIX. A better side wins more, and no side is hopeless."""
    def share(n, k, town, bad):
        return sum(match(n, x, lambda r: bad if r == "snuffer" else town)[0]["won"] == "snuffer" for x in range(k)) / k
    assert share(7, 40, "hard", "easy") + 0.2 < share(7, 40, "easy", "hard")
    for n in (5, 7):
        assert 0.2 < share(n, 60, "medium", "medium") < 0.75
    assert all(sum(m.values()) < n for n, m in MIX.items())


def view_of(s, seat):
    return {**G.view(s, seat), "names": NAMES[:s["n"]]}


@pytest.mark.parametrize("text, marks", [
    ("I don't trust {2}.", [("accuse", 2)]), ("{2} is lying!", [("accuse", 2)]), ("I think {2} is innocent", [("trust", 2)]), ("{2} isn't a snuffer", [("trust", 2)]),
    ("I vouch for {3}, but {2} looks shady", [("vouch", 3), ("accuse", 2)]), ("I'm the purser. I checked {2} and there was soot.", [("claim", "purser"), ("found", 2, True)]),
    ("I looked into {2}'s cabin: clean hands", [("found", 2, False)]), ("{3}, why did you vote for {2}?", [("ask", 3)]), ("I'm just a passenger", [("claim", "passenger")]),
    ("I'm not a snuffer", [("deny",)]), ("Let's vote for {2}", [("accuse", 2)]), ("I voted for {2} yesterday", []), ("What a lovely night", []), ("If {2} is a snuffer, we lose", []),
    ("I don't think it's {4}", [("trust", 4)]), ("I trust {4} and {5} seems off", [("trust", 4)])])
def test_reading_free_talk(text, marks):
    got = [tuple(x for x in (m["k"], m.get("role", m.get("t")), m.get("soot")) if x is not None) for m in talk.scan(text, 0, 7)]
    assert got == marks


def test_said_and_written_moves():
    s = table()
    v = view_of(s, 0)
    assert G.heard("I'll check Lux", v, 0) == {"type": "night", "target": 2} == G.read("check Lux", v, 0)
    assert G.heard("Lux is nice", v, 0) is None and G.heard("check the weather", v, 0) is None
    assert G.read("Rook 2, because Rook is quiet", v, 0)["target"] == 4
    with pytest.raises(Illegal, match="Lumi, Lux"):
        G.read("somebody", v, 0)
    sleep(s)
    who = s["order"][0]
    v = view_of(s, who)
    got = G.read(f"{NAMES[who]}: \u201cI think Rook two is lying, and Lux too.\u201d", v, who)
    assert got == {"type": "say", "text": "I think {4} is lying, and {2} too."}
    assert G.heard("I vouch for Lux", v, who) == {"type": "say", "marks": [{"k": "vouch", "t": 2}]}
    talk_on(s)
    v = view_of(s, 0)
    assert G.heard("I vote for rook two", v, 0) == {"type": "vote", "target": 4} and G.heard("vote for nobody", v, 0) == {"type": "vote", "target": None} == G.read("nobody", v, 0)
    ballot(s, {i: 5 for i in (0, 1, 2, 3)})
    text = G.brief(view_of(s, 2), 2)
    assert "Your fellow snuffer: Rook." in text and "Votes on day 1: Sam, Lumi, Lux, Rook for Biscuit" in text and "{" not in text
    assert "HAS SOOT" not in text and len(text) < 2500


def test_only_what_everybody_can_see_is_a_false_claim():
    s = table()
    sleep(s)
    talk_on(s)
    ballot(s, {0: 5, 1: 5, 2: 5, 3: 5, 6: 3})
    v = view_of(s, 0)
    for line in ("lux voted for sam", "rook 2 is asleep", "biscuit is still in", "nobody voted for biscuit", "i voted for rook"):
        assert G.false_claim(line, v, 0), line
    for line in ("i'm the lamplighter", "lux is a snuffer", "lux voted for biscuit", "i voted for biscuit", "biscuit is ashore", "if lux voted for sam, we'd know", "lumi is out of her mind"):
        assert not G.false_claim(line, v, 0), line


def test_a_sister_does_not_give_herself_away():
    s = table()
    assert "i'm a snuffer" in G.secrets(s, 2) and "my partner" in G.secrets(s, 2) and "i checked" in G.secrets(s, 0)
    sleep(s)
    v = view_of(s, 2)
    v["phase"] = "talk"
    for line in ("Rook and I are fellow snuffers", "I'm a snuffer, sorry"):
        with pytest.raises(Illegal, match="gives your side away"):
            G.read(line, v, 2)
    assert G.read("I'm the purser", v, 2) == {"type": "say", "text": "I'm the purser"}


def test_saved_in_the_middle_and_carried_on():
    s, _ = match(7, 3)
    t, _ = fresh(G, 7, seed=3)
    rng = random.Random(3)
    while not t["won"]:
        t = json.loads(json.dumps(t))
        i = rng.choice(G.turn(t))
        G.play(t, i, G.bot(G.view(t, i), i, "medium", rng), rng, 0.0)
    assert t == s


def test_statements_do_not_repeat_themselves():
    s, _ = match(8, 5)
    said = [x["text"] for x in s["said"] if x["text"] and x["day"] == 1]
    assert len(set(said)) == len(said) and "<" not in "".join(said)


def test_junk_in_free_text():
    s = table()
    sleep(s)
    who = s["order"][0]
    do(s, who, type="say", text="{9} {foo} {2} hello } {")
    assert s["said"][-1]["text"] == "foo {2} hello"
    with pytest.raises(Illegal):
        do(s, s["order"][1], type="say", text="x" * 500)
    assert core.game("social") is G
