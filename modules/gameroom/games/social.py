"""Night Ferry: a game of hidden roles. A ferry full of festival lanterns, and somebody aboard keeps putting them out.

Every night everybody does something in secret, all at once: the snuffers agree on a lantern to put out (not on the first night),
the purser looks into a cabin, the lamplighter tends a lantern, and everybody else notes down a hunch, so that nobody can tell from
the waiting who has a job. Every day there are rounds of talk, one speaker at a time; whoever is accused most may answer; then an open
vote puts one person ashore. A lantern out means asleep until the harbour. Nobody gets hurt.

What's said is in _social_talk.py, how the computers think in _social_mind.py.
"""

from __future__ import annotations

import random
import re
from collections import Counter
from typing import Any, Dict, List, Optional

from modules.gameroom.core import Game, Illegal, Option, clean_text, event
from modules.gameroom.games import _social_mind as mind
from modules.gameroom.games import _social_talk as talk
from modules.gameroom.games._social_talk import ROLES, SIDE

# How many of each at a table; everybody else is a passenger. Measured with medium computers in every seat: the snuffers win 46 to 54 % at 5 to 9.
MIX = {4: {"snuffer": 1, "purser": 1},                # not offered: too few to be fun, but the rules work
       5: {"snuffer": 1, "purser": 1, "stowaway": 1},
       6: {"snuffer": 1, "purser": 1, "stowaway": 1},
       7: {"snuffer": 2, "purser": 1, "lamplighter": 1, "stowaway": 1},
       8: {"snuffer": 2, "purser": 1, "lamplighter": 1, "stowaway": 1},
       9: {"snuffer": 2, "purser": 1, "lamplighter": 1, "stowaway": 1}}
DAYS = {4: 3, 5: 4, 6: 4, 7: 4, 8: 4, 9: 4}
ASIDES = 2                                        # remarks out of turn, per player and day
LONGEST = 240
THE = {"passenger": "a passenger", "purser": "the purser", "lamplighter": "the lamplighter", "snuffer": "a snuffer", "stowaway": "the stowaway"}
JOB = {"passenger": "You have no job at night. Find the snuffers by listening, and vote them ashore.",
       "purser": "Every night you look into one cabin and see whether there's soot on their hands. Snuffers have soot; so does the stowaway, who hides in the coal store. Nobody else does.",
       "lamplighter": "Every night you tend one lantern: it can't be put out that night. Never the same one two nights in a row.",
       "snuffer": "From the second night on, you put out one lantern a night. By day, nobody may notice.",
       "stowaway": "You have no ticket and you want to go home. Get the others to vote you ashore, and you win, whoever else does."}


def _list(items: List[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _p(i: int) -> str:
    return "{%d}" % i


class NightFerry(Game):
    id = "social"
    name = "Night Ferry"
    blurb = "A ferry full of festival lanterns, and somebody aboard keeps putting them out."
    category = "Party"
    rules = ("Everybody has a secret role. The snuffers know each other and want the ferry dark; the others don't know who they are. "
             "At night everybody chooses in secret: the snuffers put out one lantern (not on the first night), and its owner sleeps until the harbour and is out. "
             "The purser looks into a cabin and sees whether that person has soot on their hands: the snuffers do, and so does the stowaway, who hides in the coal store. The lamplighter tends a lantern, which can't be put out that night. "
             "Somebody goes only with more votes than \"nobody\" got. By day everybody speaks in turn, whoever is accused most may answer, and an open vote puts one person ashore, out of the match. "
             "In a tie, somebody with a vouch is let off; otherwise there's one more vote between the tied, and a second tie means nobody goes. "
             "You may vouch for one person. If they go ashore and turn out to be a snuffer, your vote doesn't count the next day. "
             "The passengers' side wins when every snuffer is ashore. The snuffers win when they are as many as the others aboard, or when the ferry reaches the harbour with one of them on it. "
             "The stowaway wins alone, by being voted ashore; the trip then goes on. You may lie about your role as much as you like.")
    seats = (5, 9)
    hidden = True
    reply_tokens = 200
    spoken = "I vote for Lux"
    options = (Option("days", "Days until the harbour", ((0, "To fit the table"), (3, "3"), (5, "5"), (7, "7")), 0),
               Option("rounds", "Talk", ((1, "One round a day"), (2, "Two rounds a day"), (3, "Three rounds a day")), 2),
               Option("reveal", "When somebody is out", (("role", "Show their role"), ("side", "Show only their side"), ("none", "Show nothing")), "role"),
               Option("clock", "Time to think", ((0, "No limit"), (45, "45 seconds"), (90, "90 seconds"), (180, "3 minutes")), 0))

    # ---- rules ----
    def setup(self, seats, opts, teams, rng):
        mix = dict(MIX[seats])
        roles = [r for r, k in mix.items() for _ in range(k)]
        roles += ["passenger"] * (seats - len(roles))
        mix["passenger"] = roles.count("passenger")
        rng.shuffle(roles)
        s = {"n": seats, "roles": roles, "mix": {r: mix[r] for r in ROLES if mix.get(r)}, "alive": [True] * seats, "gone": {}, "day": 1, "limit": opts["days"] or DAYS[seats],
             "rounds": opts["rounds"], "reveal": opts["reveal"], "clock": opts["clock"], "phase": "night", "until": None,
             "picks": {}, "acts": [], "order": [], "at": 0, "asides": {}, "said": [], "used": {}, "vouch": {}, "mute": [], "ballot": None, "votes": {}, "defended": [],
             "days": [], "home": None, "won": None, "why": "", "points": {}}
        self._clock(s, 0.0, True)
        return s

    @staticmethod
    def _clock(s, now, everybody):
        """Everybody at once gets a little longer: they are asked one after the other when a model or a computer plays."""
        s["until"] = now + s["clock"] + (4 * sum(s["alive"]) if everybody else 0) if s["clock"] else None

    @staticmethod
    def _living(s) -> List[int]:
        return [i for i, a in enumerate(s["alive"]) if a]

    def turn(self, s):
        if s["won"]:
            return []
        if s["phase"] == "night":
            return [i for i in self._living(s) if str(i) not in s["picks"]]
        if s["phase"] == "vote":
            return [i for i in self._living(s) if str(i) not in s["votes"] and i not in s["mute"]]
        return [s["order"][s["at"]]]

    def free(self, s) -> List[int]:
        """Who may put in a remark although somebody else is speaking."""
        if s["won"] or s["phase"] not in ("talk", "defence"):
            return []
        return [i for i in self._living(s) if s["asides"].get(str(i), 0) < ASIDES and i != s["order"][s["at"]]]

    def deadline(self, s):
        return None if s["won"] else s["until"]

    def _targets(self, s, seat) -> List[int]:
        """Whom this seat may pick tonight or vote for."""
        if s["phase"] == "vote":
            return [i for i in (s["ballot"] or self._living(s)) if i != seat]
        role = s["roles"][seat]
        if role == "snuffer":
            return [i for i in self._living(s) if s["roles"][i] != "snuffer"]
        if role == "lamplighter":
            last = next((a["t"] for a in reversed(s["acts"]) if a["seat"] == seat and a["night"] == s["day"] - 1), None)
            return [i for i in self._living(s) if i != last]
        return [i for i in self._living(s) if i != seat]

    def legal(self, s, seat):
        if seat not in self.turn(s):
            return []
        if s["phase"] == "night":
            return [{"type": "night", "target": i} for i in self._targets(s, seat)]
        if s["phase"] == "vote":
            return [{"type": "vote", "target": i} for i in self._targets(s, seat)] + [{"type": "vote", "target": None}]
        return None

    def play(self, s, seat, action, rng, now):
        kind = action.get("type")
        if s["won"] or not s["alive"][seat]:
            raise Illegal("You're out of this one. Watch how it ends.")
        if kind == "say" and s["phase"] in ("talk", "defence"):
            return self._say(s, seat, action, rng, now)
        if kind not in ("night", "vote") or kind != s["phase"]:
            raise Illegal({"night": "It's night: pick somebody.", "vote": "It's time to vote: pick somebody, or nobody."}.get(s["phase"], "It's time to talk: say something."))
        if seat not in self.turn(s):
            raise Illegal("You've already chosen.")
        t = action.get("target")
        if t is None and kind == "vote":
            pass
        elif isinstance(t, bool) or not isinstance(t, int) or t not in self._targets(s, seat):
            raise Illegal(self._why_not(s, seat, t))
        if kind == "vote":
            s["votes"][str(seat)] = t
            return [] if self.turn(s) else self._count(s, rng, now)
        return self._pick(s, seat, t) + ([] if self.turn(s) else self._dawn(s, rng, now))

    def _why_not(self, s, seat, t) -> str:
        if isinstance(t, bool) or not isinstance(t, int) or not 0 <= t < s["n"]:
            return "Pick somebody who is still aboard."
        if not s["alive"][t]:
            return "They're already out."
        if s["phase"] == "vote":
            return "You can't vote for yourself." if t == seat else "This vote is only between the people who were tied."
        if t == seat:
            return "Pick somebody else, not yourself."
        return "You tended that lantern last night. Pick another one." if s["roles"][seat] == "lamplighter" else "That's one of your own side."

    # ---- night ----
    def _pick(self, s, seat, t):
        s["picks"][str(seat)] = t
        role, night = s["roles"][seat], s["day"]
        act = {"night": night, "seat": seat, "t": t, "act": "hunch"}
        to = [seat]
        if role == "purser":
            act.update(act="read", soot=s["roles"][t] in ("snuffer", "stowaway"))
            text = f"You look into {_p(t)}'s cabin and find {'soot: a snuffer, or the stowaway' if act['soot'] else 'clean hands: not a snuffer'}."
        elif role == "lamplighter":
            act["act"] = "tend"
            text = f"You sit up beside {_p(t)}'s lantern."
        elif role == "snuffer" and night > 1:
            act["act"] = "snuff"
            to = [i for i, r in enumerate(s["roles"]) if r == "snuffer" and s["alive"][i]]
            text = f"{_p(seat)} wants to put out {_p(t)}'s lantern."
        elif role == "snuffer":
            text = f"You note down that {_p(t)} could be the purser."
        else:
            text = f"You note down a hunch about {_p(t)}."
        s["acts"].append(act)
        return [event("pick", text, seat, to=to, target=t)]

    def _dawn(self, s, rng, now):
        want = Counter(a["t"] for a in s["acts"] if a["night"] == s["day"] and a["act"] == "snuff")
        tended = [a for a in s["acts"] if a["night"] == s["day"] and a["act"] == "tend"]
        out = rng.choice(sorted(t for t, k in want.items() if k == max(want.values()))) if want else None
        for a in tended:
            a["held"] = a["t"] == out
        if any(a["held"] for a in tended):
            out = None
        s["days"].append({"day": s["day"], "asleep": out, "votes": [], "ashore": None})
        s["picks"], s["asides"], s["defended"], s["ballot"], s["votes"] = {}, {}, [], None, {}
        if out is not None:
            shown = self._leave(s, out, "asleep")
            events = [event("asleep", f"Morning of day {s['day']}. {_p(out)}'s lantern is out, and {_p(out)} sleeps until the harbour.{shown}", out, 2, day=s["day"])]
        else:
            events = [event("dawn", f"Morning of day {s['day']}. Every lantern is still burning.", None, 1 if s["day"] > 1 else 0, day=s["day"])]
        if self._ended(s):
            return events + self._finish(s)
        alive = self._living(s)
        k = (s["day"] * 2 - 2) % len(alive)
        s["order"], s["at"], s["phase"] = (alive[k:] + alive[:k]) * s["rounds"], 0, "talk"
        self._clock(s, now, False)
        return events

    def _leave(self, s, i, how) -> str:
        """Somebody is out. Returns what the others learn, as a sentence."""
        role = s["roles"][i]
        show = s["reveal"]
        s["alive"][i] = False
        s["gone"][str(i)] = {"day": s["day"], "how": how, "role": role if show == "role" else None, "side": SIDE[role] if show != "none" else None}
        s["vouch"] = {k: t for k, t in s["vouch"].items() if k != str(i) and (t != i or how == "ashore")}
        if show == "none":
            return ""
        return f" They were {THE[role]}." if show == "role" else {"lantern": " They were on the passengers' side.", "snuffer": " They were a snuffer.", "own": " They were on nobody's side."}[SIDE[role]]

    # ---- day ----
    def _marks(self, s, seat, given) -> List[Dict[str, Any]]:
        """Marks from a button or a computer, checked: reasons have to be true, claims don't."""
        if not isinstance(given, list) or not 1 <= len(given) <= 4 or not all(isinstance(m, dict) for m in given):
            raise Illegal("Say something, or pass.")
        out = []
        for m in given:
            k, t = m.get("k"), m.get("t")
            if k in ("unvouch", "deny"):
                out.append({"k": k})
                continue
            if k == "claim":
                if m.get("role") not in ROLES:
                    raise Illegal("There's no such role on this ferry.")
                out.append({"k": k, "role": m["role"]})
                continue
            if k not in ("accuse", "trust", "vouch", "ask", "found", "tended"):
                raise Illegal("I don't know that kind of statement.")
            if isinstance(t, bool) or not isinstance(t, int) or not 0 <= t < s["n"] or (t == seat and k != "tended"):
                raise Illegal("Say whom you mean.")
            if not s["alive"][t] and k in ("accuse", "vouch", "ask"):
                raise Illegal("They're already out.")
            x = {"k": k, "t": t}
            if k == "found":
                x["soot"] = bool(m.get("soot"))
            if k == "accuse":
                why = m.get("why") or ""
                fact = {"why": "", "y": None, "d": None} if not why else next((r for r in talk.reasons(s, t, seat) if r["why"] == why), None)
                if fact is None:
                    raise Illegal("That isn't what happened.")
                x.update(fact)
            out.append(x)
        return out

    def _say(self, s, seat, action, rng, now):
        speaker = seat == s["order"][s["at"]]
        if not speaker and seat not in self.free(s):
            raise Illegal("You've had your say for now. Wait for your turn.")
        events = []
        if action.get("pass") is True:
            if not speaker:
                raise Illegal("It isn't your turn to speak.")
            marks, text = [], ""
        elif action.get("text") is not None:
            text = clean_text(action["text"], LONGEST)
            text = re.sub(r"\{(?!\d\})|(?<!\{\d)\}", "", text)
            text = re.sub(r"\{(\d)\}", lambda m: m.group(0) if int(m.group(1)) < s["n"] else "", text).strip()
            if len(re.sub(r"\W", "", text)) < 2:
                raise Illegal("Say something, or pass.")
            marks = [m for m in talk.scan(text, seat, s["n"]) if "t" not in m or s["alive"][m["t"]] or m["k"] in ("trust", "found", "tended")]
        else:
            marks = self._marks(s, seat, action.get("marks"))
            text = talk.phrase(marks, s, rng)
        first_claim = {m["role"] for m in marks if m["k"] == "claim"} and seat not in talk.claims(s)
        s["said"].append({"day": s["day"], "seat": seat, "marks": marks, "text": text, "aside": not speaker, "phase": s["phase"], "own": action.get("text") is not None})
        soot = any(m["k"] == "found" and m["soot"] for m in marks)
        events.append(event("say", f"{_p(seat)}: \u201c{text}\u201d" if text else f"{_p(seat)} says nothing.", seat, 1 if soot or (first_claim and marks[0].get("role") != "passenger") else 0,
                            marks=marks, aside=not speaker))
        for m in marks:
            if m["k"] == "vouch" and s["vouch"].get(str(seat)) != m["t"]:
                s["vouch"][str(seat)] = m["t"]
                pact = s["vouch"].get(str(m["t"])) == seat
                events.append(event("vouch", f"{_p(seat)} and {_p(m['t'])} now stand by each other." if pact else f"{_p(seat)} now vouches for {_p(m['t'])}.", seat, 1 if pact else 0, target=m["t"]))
            elif m["k"] == "unvouch" and str(seat) in s["vouch"]:
                t = s["vouch"].pop(str(seat))
                events.append(event("unvouch", f"{_p(seat)} no longer vouches for {_p(t)}.", seat, 0, target=t))
        if speaker:
            s["at"] += 1
            events += self._next(s, rng, now)
        else:
            s["asides"][str(seat)] = s["asides"].get(str(seat), 0) + 1
        return events

    def _next(self, s, rng, now):
        """After a speaker: the next one, somebody's answer, or the vote."""
        if s["at"] < len(s["order"]):
            self._clock(s, now, False)
            return []
        if s["phase"] == "talk":
            against = {i: len({x["seat"] for x in s["said"] if x["day"] == s["day"] for m in x["marks"]
                               if m.get("t") == i and (m["k"] == "accuse" or m["k"] == "found" and m["soot"])}) for i in self._living(s)}
            most = max(against.values())
            who = [i for i, k in against.items() if k == most]
            if most >= (1 if sum(s["alive"]) < 5 else 2) and len(who) < 3:
                s["order"], s["at"], s["phase"], s["defended"] = who, 0, "defence", who
                self._clock(s, now, False)
                return [event("defence", f"{_list([_p(i) for i in who])} {'was' if len(who) == 1 else 'were'} accused most and may answer.", None, 0, seats=who)]
        return self._ballot(s, None, rng, now)

    def _ballot(self, s, only, rng, now):
        s["phase"], s["ballot"], s["votes"] = "vote", only, {}
        self._clock(s, now, True)
        events = [event("vote", "Time to vote: who goes ashore?" if only is None else f"It's a tie. One more vote, between {_list([_p(i) for i in only])}.", None, 0 if only is None else 1)]
        return events if self.turn(s) else events + self._count(s, rng, now)

    def _count(self, s, rng, now):
        votes = {str(i): s["votes"].get(str(i)) for i in self._living(s) if i not in s["mute"]}
        today = s["days"][-1]
        today["votes"].append(votes)
        tally = Counter(t for t in votes.values() if t is not None)
        by = {t: [int(i) for i, x in votes.items() if x == t] for t in [*sorted(tally, key=lambda t: (-tally[t], t)), None]}
        bits = [f"{_list([_p(i) for i in who])} voted for {_p(t) if t is not None else 'nobody'}" for t, who in by.items() if who]
        events = [event("votes", ("; ".join(bits) or "Nobody has a vote that counts") + ".", None, 0, votes=votes)]
        for i, t in list(s["vouch"].items()):
            if t is not None and votes.get(i) == t:                   # you can't give your word and vote against it
                del s["vouch"][i]
                s["points"][i] = s["points"].get(i, 0) - 1
                events.append(event("broken", f"{_p(int(i))} vouched for {_p(t)} and voted against them. So much for that promise.", int(i), 1, target=t))
        most = max(tally.values(), default=0)
        top = sorted(t for t, k in tally.items() if k == most) if most > sum(t is None for t in votes.values()) else []
        if len(top) > 1:
            free = [t for t in top if t not in s["vouch"].values()]
            if free and len(free) < len(top):
                events.append(event("spared", f"It's a tie, and {_list([_p(t) for t in top if t not in free])} {'is' if len(top) - len(free) == 1 else 'are'} let off because somebody vouches for them.", None, 1))
                top = free
        if len(top) > 1 and s["ballot"] is None:
            return events + self._ballot(s, top, rng, now)
        s["mute"] = []
        if len(top) != 1:
            events.append(event("nobody", "Nobody goes ashore today.", None, 1))
        else:
            events += self._ashore(s, top[0])
        if self._ended(s):
            return events + self._finish(s)
        s["day"] += 1
        s["phase"], s["picks"], s["votes"], s["ballot"], s["order"], s["at"] = "night", {}, {}, None, [], 0
        self._clock(s, now, True)
        return events + [event("night", "Night falls. Everybody goes to their cabin and makes a choice.", None, 0)]

    def _ashore(self, s, i):
        s["days"][-1]["ashore"] = i
        backers = [int(k) for k, t in s["vouch"].items() if t == i]
        shown = self._leave(s, i, "ashore")
        role = s["roles"][i]
        if role == "stowaway":
            s["home"] = i
            if s["reveal"] != "none":
                shown = " They never had a ticket: the stowaway is going home, and has won!"
        events = [event("ashore", f"{_p(i)} is put ashore at the next pier.{shown}", i, 2)]
        if role == "snuffer" and backers:
            for b in backers:
                s["points"][str(b)] = s["points"].get(str(b), 0) - 1
            if s["reveal"] != "none":
                s["mute"] = [b for b in backers if s["alive"][b]]
                if s["mute"]:
                    events.append(event("muted", f"{_list([_p(b) for b in s['mute']])} vouched for a snuffer, so their vote won't count tomorrow.", None, 1))
        s["vouch"] = {k: t for k, t in s["vouch"].items() if t != i}
        return events

    # ---- the end ----
    def _ended(self, s) -> bool:
        bad = sum(s["roles"][i] == "snuffer" for i in self._living(s))
        rest = sum(s["alive"]) - bad
        if not bad:
            s["won"], s["why"] = "lantern", "every snuffer is ashore"
        elif bad >= rest:
            s["won"], s["why"] = "snuffer", "nobody is left to stop the snuffers"
        elif s["day"] >= s["limit"] and s["phase"] == "vote":
            s["won"], s["why"] = "snuffer", "the ferry reached the harbour with a snuffer still aboard"
        return bool(s["won"])

    def _finish(self, s):
        s["phase"], s["until"] = "over", None
        if s["won"] == "lantern":
            return [event("end", "Every snuffer is ashore. The lanterns reach the festival!", None, 2)]
        who = _list([_p(i) for i, r in enumerate(s["roles"]) if r == "snuffer"])
        return [event("end", (f"The ferry is in the harbour, and {who} slip away in the crowd." if "harbour" in s["why"] else f"The deck goes dark. {who} got away with it."), None, 2)]

    def _winners(self, s) -> List[int]:
        return [i for i, r in enumerate(s["roles"]) if SIDE[r] == s["won"] or i == s["home"]]

    def over(self, s):
        if not s["won"]:
            return None
        win = self._winners(s)
        why = s["why"] + (", and the stowaway got home" if s["home"] is not None else "")
        return {"winners": win, "why": why, "scores": {str(i): x["total"] for i, x in enumerate(self._scores(s))}}

    def _scores(self, s) -> List[Dict[str, int]]:
        """Winning counts 5; the rest is for how you got there."""
        out = []
        for i, role in enumerate(s["roles"]):
            x = {"won": 5 if i in self._winners(s) else 0, "votes": 0, "word": s["points"].get(str(i), 0), "hunch": 0}
            if SIDE[role] == "lantern":
                x["votes"] = sum(t is not None and s["roles"][t] == "snuffer" for d in s["days"] if d["votes"] for k, t in d["votes"][-1].items() if k == str(i))
            t = s["vouch"].get(str(i))
            if t is not None and role != "snuffer":
                x["word"] += 1 if s["roles"][t] != "snuffer" else -1
            if role == "snuffer":
                x["word"] += sum(v == i and s["roles"][int(k)] != "snuffer" for k, v in s["vouch"].items())
            last = next((a for a in reversed(s["acts"]) if a["seat"] == i and a["act"] == "hunch"), None)
            if last:
                x["hunch"] = int(s["roles"][last["t"]] == ("purser" if role == "snuffer" else "snuffer"))
            x["total"] = sum(x.values())
            out.append(x)
        return out

    def expire(self, s, rng, now):
        if s["phase"] == "night":
            return self._dawn(s, rng, now)
        if s["phase"] == "vote":
            return self._count(s, rng, now)
        i = s["order"][s["at"]]
        s["said"].append({"day": s["day"], "seat": i, "marks": [], "text": "", "aside": False, "phase": s["phase"], "own": False})
        s["at"] += 1
        return [event("say", f"{_p(i)} runs out of time and says nothing.", i, 0, marks=[], aside=False)] + self._next(s, rng, now)

    # ---- what a seat knows ----
    def view(self, s, seat):
        v = {k: s[k] for k in ("n", "mix", "alive", "gone", "day", "limit", "rounds", "reveal", "phase", "said", "vouch", "mute", "ballot", "days", "order", "at", "won", "why")}
        v["waiting"] = self.turn(s)
        v["asides"] = {str(i): ASIDES - s["asides"].get(str(i), 0) for i in self._living(s)}
        v["me"], v["reasons"] = None, {}
        if seat is not None:
            alive, role = s["alive"][seat], s["roles"][seat]
            me = {"seat": seat, "role": role, "alive": alive, "partners": [], "picks": {}, "notes": [], "picked": s["picks"].get(str(seat)), "voted": str(seat) in s["votes"],
                  "vote": s["votes"].get(str(seat)), "targets": self._targets(s, seat) if seat in self.turn(s) and s["phase"] in ("night", "vote") else [], "free": seat in self.free(s)}
            if alive or s["won"]:                                     # once you're out you only watch, so there's nothing to let slip
                me["notes"] = [{k: a[k] for k in ("night", "act", "t", "soot", "held") if k in a} for a in s["acts"] if a["seat"] == seat]
                if role == "snuffer":
                    me["partners"] = [i for i, r in enumerate(s["roles"]) if r == "snuffer" and i != seat]
                    me["picks"] = {str(i): s["picks"][str(i)] for i in me["partners"] if str(i) in s["picks"]} if s["day"] > 1 else {}
            v["me"] = me
            if alive and s["phase"] in ("talk", "defence"):
                v["reasons"] = {str(i): r for i in self._living(s) if i != seat and (r := talk.reasons(s, i, seat))}
        if s["won"]:
            v.update(roles=s["roles"], acts=s["acts"], home=s["home"], scores=self._scores(s))
        return v

    def chance(self, view, seat, rng):
        return {"type": "say", "pass": True}

    def secrets(self, s, seat):
        """What would give her away as table talk. In a statement she may claim what she likes."""
        if s["won"]:
            return []
        role = s["roles"][seat]
        out = [f"{a} {b} {role}" for a in ("i'm", "i am", "as", "i was") for b in ("the", "a")] + [f"my role is {b}{role}" for b in ("", "the ", "a ")]
        if role == "snuffer":
            out += ["my partner", "our partner", "fellow snuffer", "we snuffers", "us snuffers", "the other snuffer", "our next target", "we put out", "i put out", "i'll put out", "we'll put out"]
        if role == "purser":
            out += ["i checked", "i looked into", "i saw soot"]
        if not s["alive"][seat]:
            out += ["snuffer is", "is a snuffer", "has soot", "is clean", "real purser", "real lamplighter", "is the purser", "is the lamplighter", "is the stowaway"]
        return out

    # ---- a sister's turn ----
    def brief(self, view, seat):
        return talk.with_names(self._brief(view, seat), view)

    def _brief(self, v, seat):
        me, out = v["me"], []
        alive = [i for i, a in enumerate(v["alive"]) if a]
        others = [i for i in alive if i != seat]
        role = me["role"]
        out.append(f"Your secret role: {THE[role]}. {JOB[role]}")
        if role == "snuffer" and me["partners"]:
            out.append(f"Your fellow snuffer{'s' if len(me['partners']) > 1 else ''}: {_list([_p(i) + ('' if v['alive'][i] else ' (out)') for i in me['partners']])}. Only you know that.")
        elif role == "snuffer" and me["alive"]:
            out.append("You're the only snuffer.")
        if not me["alive"]:
            out.append("You're out and can only watch. You can't speak or vote.")
        mix = ", ".join(f"{k} {r}{'s' if k > 1 else ''}" for r, k in v["mix"].items())
        out.append(f"Aboard at the start: {mix}. Day {v['day']} of {v['limit']}.")
        out.append(f"Still in: {', '.join(_p(i) + (' (you)' if i == seat else '') for i in alive)}.")
        for i, g in v["gone"].items():
            was = THE[g["role"]] if g["role"] else {"lantern": "on the passengers' side", "snuffer": "a snuffer", "own": "on nobody's side", None: "role not shown"}[g["side"]]
            out.append(f"{_p(int(i))} is out ({'put ashore' if g['how'] == 'ashore' else 'lantern put out at night'}, day {g['day']}): {was}.")
        for d in v["days"]:
            if d["votes"]:
                by: Dict[Any, List[str]] = {}
                for i, t in d["votes"][-1].items():
                    by.setdefault(t, []).append(_p(int(i)))
                out.append(f"Votes on day {d['day']}: " + "; ".join(f"{', '.join(w)} for {_p(t) if t is not None else 'nobody'}" for t, w in by.items()) + ".")
        says = talk.claims(v)
        if says:
            out.append("Said about themselves (may be lies): " + ", ".join(f"{_p(i)} {r}" for i, r in says.items()) + ".")
        found = [(x["seat"], m) for x in v["said"] for m in x["marks"] if m["k"] == "found"]
        if found:
            out.append("Said to have seen in cabins (may be lies): " + "; ".join(f"{_p(i)} says {_p(m['t'])} {'has soot' if m['soot'] else 'is clean'}" for i, m in found[-6:]) + ".")
        if v["vouch"]:
            out.append("Vouches: " + ", ".join(f"{_p(int(i))} for {_p(t)}" for i, t in v["vouch"].items()) + ".")
        if v["mute"]:
            out.append(f"Vote doesn't count today: {_list([_p(i) for i in v['mute']])}.")
        notes = []
        for a in me["notes"]:
            if a["act"] == "read":
                notes.append(f"night {a['night']}: {_p(a['t'])} {'HAS SOOT, so a snuffer or the stowaway' if a['soot'] else 'is clean, not a snuffer'}")
            elif a["act"] == "tend":
                notes.append(f"night {a['night']}: you tended {_p(a['t'])}" + (", and it saved them" if a.get("held") else ""))
        if notes:
            out.append("What only you know: " + "; ".join(notes) + ".")
        today = [x for x in v["said"] if x["day"] == v["day"]]
        if today and v["phase"] != "night":
            out.append("Said today:")
            for x in today[-14:]:
                bits = ", ".join(talk.short(m) for m in x["marks"])
                out.append(f"- {_p(x['seat'])}{' (you)' if x['seat'] == seat else ''} " + (f"says \u201c{x['text'][:120]}\u201d" if x["own"] else bits or "says nothing"))
        if v["phase"] in ("talk", "defence", "vote"):
            against = Counter({i: k for i in alive if (k := len(mind.accusers(v, i)))})
            if against:
                out.append("Accused today: " + "; ".join(f"{_p(t)} by {k} of them" for t, k in against.most_common()) + ".")
        if not me["alive"]:
            return "\n".join(out)
        if v["phase"] == "night":
            for i, t in me["picks"].items():
                out.append(f"{_p(int(i))} wants to put out {_p(t)}'s lantern tonight. You only succeed for sure if you agree.")
            can = ", ".join(_p(i) for i in me["targets"]) or "nobody"
            out.append({"purser": f"It's night. Pick the cabin to look into: {can}.", "lamplighter": f"It's night. Pick the lantern to tend: {can}.",
                        "snuffer": f"It's night. Pick the lantern to put out: {can}." if v["day"] > 1 else f"It's the first night: no lantern can be put out yet. Note down who you think the purser is: {can}."}
                       .get(role, f"It's night. Note down who you think is a snuffer (only for yourself): {can}."))
        elif v["phase"] == "vote":
            out.append(f"Vote now, openly: who goes ashore? You can vote for {', '.join(_p(i) for i in me['targets'])}, or nobody." + (" This is the second vote, after a tie." if v["ballot"] else ""))
        elif v["phase"] == "defence":
            out.append("You were accused most today. Say something for yourself before the vote.")
        else:
            left = len(v["order"]) - v["at"] - 1
            out.append(f"It's your turn to speak to everybody. {left} more to speak before the vote. You can accuse, defend, ask, claim a role (true or not), or vouch for somebody ({_list([_p(i) for i in others])}).")
        return "\n".join(out)

    def how(self, view, seat):
        if view["phase"] == "night":
            return {"purser": "check NAME", "lamplighter": "tend NAME", "snuffer": "put out NAME" if view["day"] > 1 else "NAME"}.get(view["me"]["role"], "NAME") + ", with one name from the list"
        if view["phase"] == "vote":
            return "one name from the list, or nobody"
        return "what you say out loud to everybody, one or two sentences, with the names of the people you mean"

    def read(self, text, view, seat):
        said = " ".join((text or "").split()).strip("\"\u201c\u201d ")
        t = talk.with_seats(said, view)
        if view["phase"] in ("talk", "defence"):
            t = re.sub(r"^(?:\{%d\}|say|statement|i say)\s*:\s*" % seat, "", t, flags=re.I).strip("\"\u201c\u201d ")
            if re.fullmatch(r"(?:pass|nothing|silence|say nothing|-+)\W*", t, re.I):
                return {"type": "say", "pass": True}
            if len(re.sub(r"\W", "", t)) < 2:
                raise Illegal("Write what you say to the others, one or two sentences.")
            if len(t) > LONGEST:
                t = "".join(re.split(r"(?<=[.!?])", t[:LONGEST])[:-1]).strip() or t[:LONGEST].rsplit(" ", 1)[0]
            if self.false_claim(talk.with_names(t, view).lower(), view, seat):
                raise Illegal("Everybody can see that isn't so: check who voted for whom and who is out.")
            if view["me"]["role"] == "snuffer" and (re.search(r"\b(?:my|our) (?:partner|fellow)|\bfellow snuffer|\bwe snuffers", t, re.I)
                                                    or any(m["k"] == "claim" and m["role"] == "snuffer" for m in talk.scan(t, seat, view["n"]))):
                raise Illegal("Everybody hears this, and it gives your side away.")
            return {"type": "say", "text": t}
        names = [int(x) for x in re.findall(r"\{(\d)\}", t)]
        can = view["me"]["targets"]
        if view["phase"] == "vote" and (not names and re.search(r"\b(?:nobody|no one|none|abstain|pass|skip)\b", t, re.I)):
            return {"type": "vote", "target": None}
        if not names:
            raise Illegal(talk.with_names("Write one name: " + ", ".join(_p(i) for i in can) + (", or nobody" if view["phase"] == "vote" else "") + ".", view))
        return {"type": "vote" if view["phase"] == "vote" else "night", "target": next((i for i in names if i in can), names[0])}

    def heard(self, text, view, seat):
        me = view["me"]
        if not me or not me["alive"] or view["won"]:
            return None
        t = talk.with_seats(" ".join(text.lower().split()), view).strip(" .!")
        t = re.sub(r"^(?:ok(?:ay)?|well|so|then|right),? ", "", t)
        if view["phase"] == "vote" and not me["voted"]:
            if re.fullmatch(r"(?:i(?:'ll)? |my )?votes?(?: is)?(?: for)? (?:nobody|no one)|i (?:don't vote|abstain)", t):
                return {"type": "vote", "target": None}
            m = re.fullmatch(r"(?:i(?:'ll| will)? |my )?votes?(?: goes| is)?(?: for| to| out)? \{(\d)\}", t)
            return {"type": "vote", "target": int(m.group(1))} if m and int(m.group(1)) in me["targets"] else None
        if view["phase"] == "night" and me["picked"] is None:
            verb = {"purser": r"check|look into|look in on|read", "lamplighter": r"tend|protect|guard|look after", "snuffer": r"put out|snuff(?: out)?" if view["day"] > 1 else r"note(?: down)?"}.get(me["role"], r"suspect|note(?: down)?")
            m = re.fullmatch(rf"(?:i(?:'ll| will)? |let me )?(?:{verb}) \{{(\d)\}}(?:'s (?:cabin|lantern))?", t)
            return {"type": "night", "target": int(m.group(1))} if m and int(m.group(1)) in me["targets"] else None
        if view["phase"] in ("talk", "defence") and (seat in view["waiting"] or me["free"]):
            m = re.fullmatch(r"i(?:'ll)? (accuse|vouch for|trust) \{(\d)\}", t)
            if m and int(m.group(2)) != seat and view["alive"][int(m.group(2))]:
                return {"type": "say", "marks": [{"k": {"vouch for": "vouch"}.get(m.group(1), m.group(1)), "t": int(m.group(2))}]}
        return None

    def bot(self, view, seat, level, rng):
        return mind.move(view, seat, level, rng)

    # ---- the rest ----
    def feats(self, s, seat):
        out, role, won = [], s["roles"][seat], seat in self._winners(s)
        if role == "snuffer" and won and not any(t == seat for d in s["days"] for v in d["votes"] for t in v.values()):
            out.append("Never suspected")
        if s["home"] == seat:
            out.append("Home at last")
        if role == "purser" and won and any(a["seat"] == seat and a.get("soot") for a in s["acts"]):
            out.append("Caught red-handed")
        if any(a["seat"] == seat and a.get("held") for a in s["acts"]):
            out.append("Kept it burning")
        if role == "passenger" and won and s["alive"][seat] and self._scores(s)[seat]["votes"] >= 2:
            out.append("Good nose")
        return out

    def false_claim(self, line, view, seat):
        """Only what everybody can check: who voted for whom, and who is out. Lies about roles are part of the game."""
        t = talk.with_seats(line.lower().replace("\u2019", "'"), view)
        votes = [(int(i), x, d["day"]) for d in view["days"] for v in d["votes"] for i, x in v.items()]
        for c in re.split(r"[.!;]|, (?:and|but)|\band\b", t):
            if re.search(r"\b(?:if|would|should|could|might|may|maybe|wish|will|must|not|never|when|until|unless|think|bet|guess)\b|n't|'ll|\?", c):
                continue
            for m in re.finditer(r"(\{\d\}|\bi|\bnobody|\beverybody|\beveryone) (?:just |also |all )?voted (?:for |against |out )\{(\d)\}(?:[^{]*?\bday (\d))?", c):
                who, target, day = m.group(1), int(m.group(2)), int(m.group(3)) if m.group(3) else None
                for_them = {i for i, x, d in votes if x == target and (day is None or d == day)}
                i = seat if who == "i" else int(who[1]) if who[0] == "{" else None
                if who == "nobody":
                    if for_them:
                        return True
                elif who.startswith("every"):
                    if len(for_them) < 2:
                        return True
                elif i is not None and i not in for_them:
                    return True
            for m in re.finditer(r"\{(\d)\}(?:'s| is| was| has been| went| got)(?: \w+)? (out|asleep|ashore|gone(?! (?:quiet|silent|very|a bit|all))|put ashore|sent ashore|still in|still here|still aboard|still awake)\b(?! of)", c):
                i = int(m.group(1))
                if i < view["n"] and m.group(2).startswith("still") != view["alive"][i]:
                    return True
            m = re.search(r"\b(?:we|you) (?:just )?(?:put|sent|voted) \{(\d)\} (?:ashore|off|out)\b", c)
            if m and int(m.group(1)) < view["n"] and view["alive"][int(m.group(1))]:
                return True
        return False


GAME = NightFerry()
