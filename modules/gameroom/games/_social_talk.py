"""What's said on the Night Ferry. A statement is a list of marks, small facts everybody at the table can reason with, and a text.

People press buttons or write freely, the sisters write freely, computers only pick marks. `scan` finds the marks in free text,
`phrase` turns marks into a sentence. Inside the game a player is written {3}; names are put in when it's shown.

Marks: {"k": "accuse", "t": 3, "why": "vote", "y": 2, "d": 1}, {"k": "trust", "t": 3}, {"k": "vouch", "t": 3}, {"k": "unvouch"}, {"k": "ask", "t": 3},
{"k": "claim", "role": "purser"}, {"k": "found", "t": 3, "soot": True}, {"k": "tended", "t": 3}, {"k": "deny"}
"""

from __future__ import annotations

import random
import re
from typing import Any, Dict, List, Optional

ROLES = ("passenger", "purser", "lamplighter", "snuffer", "stowaway")
SIDE = {"passenger": "lantern", "purser": "lantern", "lamplighter": "lantern", "snuffer": "snuffer", "stowaway": "own"}
WHYS = ("", "vote", "spared", "word", "double", "pushed", "quiet", "me")


# ---- names ----
def name(view: Dict[str, Any], i: int) -> str:
    names = view.get("names")
    return names[i] if names and i < len(names) else f"Player {i + 1}"


def with_names(text: str, view: Dict[str, Any]) -> str:
    return re.sub(r"\{(\d)\}", lambda m: name(view, int(m.group(1))), text)


_WORDS = {"2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine"}


def with_seats(text: str, view: Dict[str, Any]) -> str:
    """"I don't trust Lux" -> "I don't trust {3}"."""
    text = re.sub(r"[{}]", "", text)
    forms = {}
    for i in reversed(range(len(view["alive"]))):
        full = name(view, i)
        forms[full.lower()] = i
        if (m := re.fullmatch(r"(.+) (\d)", full)) and m.group(2) in _WORDS:
            forms[f"{m.group(1)} {_WORDS[m.group(2)]}".lower()] = i
    if not forms:
        return text
    each = "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True))
    return re.sub(rf"(?<!\w)(?:{each})(?!\w)", lambda m: "{%d}" % forms[m.group(0).lower()], text, flags=re.I)


# ---- what everybody can see about somebody ----
def shown_side(s: Dict[str, Any], i: int) -> Optional[str]:
    g = s["gone"].get(str(i))
    return g["side"] if g else None


def claims(s: Dict[str, Any]) -> Dict[int, str]:
    """The role each player says they have (the last one they said)."""
    return {x["seat"]: m["role"] for x in s["said"] for m in x["marks"] if m["k"] == "claim"}


def reasons(s: Dict[str, Any], t: int, by: Optional[int] = None) -> List[Dict[str, Any]]:
    """Public facts that speak against player t, the strongest first: [{"why", "y", "d"}]. All of them are true."""
    out = []
    for d in s["days"]:
        last = d["votes"][-1] if d["votes"] else {}
        a = d["ashore"]
        if a is not None and str(t) in last:
            mine = last.get(str(by), -1)                              # nobody is blamed for what the speaker did too
            if shown_side(s, a) == "snuffer" and last[str(t)] != a and mine in (-1, a):
                out.append({"why": "spared", "y": a, "d": d["day"]})
            elif shown_side(s, a) == "lantern" and last[str(t)] == a and mine != a:
                out.append({"why": "vote", "y": a, "d": d["day"]})
    for x in s["said"]:
        for m in x["marks"]:
            if x["seat"] == t and m["k"] == "vouch" and shown_side(s, m["t"]) == "snuffer":
                out.append({"why": "word", "y": m["t"], "d": x["day"]})
            if x["seat"] == t and m["k"] == "accuse" and shown_side(s, m["t"]) == "lantern":
                out.append({"why": "pushed", "y": m["t"], "d": x["day"]})
    says = claims(s)
    if says.get(t) in ("purser", "lamplighter"):
        out += [{"why": "double", "y": o, "d": s["day"]} for o, r in says.items() if o != t and r == says[t]]
    if by is not None and any(x["seat"] == t and x["day"] == s["day"] and any(m["k"] in ("accuse", "found") and m.get("t") == by and m.get("soot", True) for m in x["marks"])
                              for x in s["said"]):
        out.append({"why": "me", "y": by, "d": s["day"]})
    mine = [x for x in s["said"] if x["seat"] == t]
    if len(mine) > 1 and not any(m["k"] in ("accuse", "found", "vouch") for x in mine for m in x["marks"]):
        out.append({"why": "quiet", "y": None, "d": None})
    seen, best = set(), []
    for r in sorted(out, key=lambda r: ("double", "word", "spared", "vote", "me", "pushed", "quiet").index(r["why"])):
        if r["why"] not in seen:
            seen.add(r["why"])
            best.append(r)
    return best


# ---- marks to words ----
SAY = {
    "accuse": ["I think it's <t>. I can't prove it, but I'd put money on it.", "Something about <t> doesn't sit right with me.", "My vote is leaning toward <t>.",
               "I keep coming back to <t>.", "If I had to pick somebody now, I'd pick <t>.", "<t> has been a bit too smooth for my taste.",
               "I don't like how <t> has been talking.", "I'm watching <t>. Call it a hunch."],
    "accuse:vote": ["<t> voted to put <y> ashore on day <d>, and <y> was one of ours.", "Who sent <y> ashore on day <d>? <t> did, for one. That was a mistake or a plan.",
                    "Look at day <d>: <t> voted for <y>, who had done nothing. I want to hear why."],
    "accuse:spared": ["When we put <y> ashore, <t> voted another way. That's a strange way to treat a snuffer.", "<y> was a snuffer, and <t> didn't vote for <y> on day <d>. I noticed.",
                      "<t> stayed off the vote that got <y>. Friends, maybe?"],
    "accuse:word": ["<t> gave their word for <y>, and we all know how that ended.", "<t> vouched for a snuffer. Either that's bad luck or they knew.", "Remember who stood up for <y>? <t> did."],
    "accuse:double": ["<t> and <y> can't both be the <r>. I believe <y>.", "Two people say they're the <r>. My money is on <t> being the fake.", "There's only one <r> on this ferry, and I don't think it's <t>."],
    "accuse:pushed": ["<t> pointed at <y>, and <y> turned out to be fine.", "It was <t> who was after <y>. That cost us.", "<t> was so sure about <y>, and so wrong."],
    "accuse:quiet": ["<t> has said a lot without saying anything. Who do you suspect, <t>?", "<t> still hasn't pointed at anybody. Why not?", "I'd like <t> to take a side for once."],
    "accuse:me": ["<t> is pointing at me, and I know that's wrong. So why is <t> doing it?", "Funny that <t> is after me of all people. I say look at <t>.", "<t>, you've got the wrong one, and I think you know it."],
    "trust": ["I'm fairly comfortable with <t>.", "<t> sounds honest to me.", "I'd leave <t> alone today.", "I don't think it's <t>.", "So far <t> makes sense to me."],
    "vouch": ["I vouch for <t>. If I'm wrong, hold me to it.", "You have my word on <t>.", "I'm putting my own lantern next to <t>'s. I vouch for them.", "<t> is all right, and I vouch for them."],
    "unvouch": ["I take my word back.", "I'm not vouching for anybody any more.", "Forget what I promised. I take it back."],
    "ask": ["<t>, who do you think it is?", "What do you make of all this, <t>?", "<t>, I'd like to hear more from you.", "Where do you stand, <t>?", "<t>, what would you do with your vote right now?"],
    "claim:passenger": ["I'm only a passenger. I came for the festival.", "I'm an ordinary passenger, nothing more.", "There's nothing special about me: I'm a passenger."],
    "claim:purser": ["I'm the purser.", "All right, I'll say it: I'm the purser.", "You should know that I'm the purser."],
    "claim:lamplighter": ["I'm the lamplighter.", "I look after the lanterns at night. I'm the lamplighter.", "Before you do something silly: I'm the lamplighter."],
    "claim:snuffer": ["Fine. I'm a snuffer.", "You got me: I'm a snuffer."],
    "claim:stowaway": ["I'm the stowaway. No ticket, sorry.", "I never bought a ticket. I'm the stowaway."],
    "found:soot": ["I looked into <t>'s cabin and there was soot everywhere.", "<t> had soot on both sleeves.", "There's soot all over <t>. I saw it myself."],
    "found:clean": ["I looked in on <t>: clean hands.", "<t> is clean, I checked.", "No soot on <t>."],
    "tended": ["I looked after <t>'s lantern.", "I spent a night beside <t>'s lantern."],
    "deny": ["It isn't me.", "You're looking at the wrong person.", "I haven't touched a single lantern.", "I've got no soot on me. Pick somebody else.", "Put me ashore and you'll have one friend less."],
    "none": ["I've got nothing yet.", "Nothing from me for now.", "I'll listen first.", "I'm still thinking it over."],
}


def _key(m: Dict[str, Any]) -> str:
    k = m["k"]
    if k == "accuse" and m.get("why"):
        return f"accuse:{m['why']}"
    return f"claim:{m['role']}" if k == "claim" else f"found:{'soot' if m['soot'] else 'clean'}" if k == "found" else k


def phrase(marks: List[Dict[str, Any]], s: Dict[str, Any], rng: random.Random) -> str:
    """The marks as one to three natural sentences. s["used"] remembers what was said, so the same words don't come back soon."""
    out = []
    for m in marks or [{"k": "none"}]:
        key = _key(m)
        used = s["used"].setdefault(key, [])
        n = rng.choice([i for i in range(len(SAY[key])) if i not in used])
        used.append(n)
        if len(used) >= len(SAY[key]) - (len(SAY[key]) > 3):
            del used[:-1]
        text = SAY[key][n]
        for mark, value in (("<t>", m.get("t")), ("<y>", m.get("y"))):
            text = text.replace(mark, "{%s}" % value)
        out.append(text.replace("<d>", str(m.get("d"))).replace("<r>", claims(s).get(m.get("t"), "purser")))
    return " ".join(out)


def short(m: Dict[str, Any]) -> str:
    """A mark in as few words as will do, for a sister's overview."""
    t = "{%s}" % m.get("t")
    y = "{%s}" % m.get("y")
    why = {"vote": f" (voted for {y}, day {m.get('d')})", "spared": f" (didn't vote for the snuffer {y})", "word": f" (vouched for the snuffer {y})", "double": f" (claims the same role as {y})",
           "pushed": f" (accused the innocent {y})", "quiet": " (takes no side)", "me": " (for accusing them)"}.get(m.get("why") or "", "")
    return {"accuse": f"accuses {t}{why}", "trust": f"trusts {t}", "vouch": f"vouches for {t}", "unvouch": "takes a vouch back", "ask": f"questions {t}", "deny": "denies it",
            "claim": f"claims to be {'the ' if m.get('role') in ('purser', 'lamplighter', 'stowaway') else 'a '}{m.get('role')}", "tended": f"says they tended {t}",
            "found": f"says {t} {'has soot' if m.get('soot') else 'is clean'}"}[m["k"]]


# ---- words to marks ----
_ROLE = r"(passenger|purser|lamplighter|lamp lighter|snuffer|stowaway)"
_BAD = r"(?:suspicious|sus|shady|fishy|lying|lies|lied|liar|guilty|snuffer|hiding something|sooty|soot|dangerous|wrong about|up to something|dodgy|the fake|a fake|faking)"
_GOOD = r"(?:innocent|clean|clear|honest|fine|safe|okay|ok|trustworthy|all right|alright|telling the truth|one of us|on our side|good)"
_NOT = r"(?:not|n't|never|no way|hardly|neither|cannot)"
_P = r"\{(\d)\}"


def scan(text: str, seat: int, seats: int) -> List[Dict[str, Any]]:
    """The marks in somebody's own words. Simple on purpose: what isn't clear isn't a mark."""
    out: List[Dict[str, Any]] = []

    def add(k: str, t: Any = None, **more):
        if t is not None:
            t = int(t)
            if t == seat or t >= seats or any(m.get("t") == t for m in out):
                return
            more["t"] = t
        elif any(m["k"] == k for m in out):
            return
        out.append({"k": k, **({"why": "", "y": None, "d": None} if k == "accuse" else {}), **more})

    low = text.lower().replace("\u2019", "'").replace("lamp lighter", "lamplighter")
    checked = None
    for part in re.findall(r"[^.!?;\n]+[.!?;]*", low):
        asks = "?" in part
        for c in re.split(r",? but |,? though |,? because |, and |, so ", part):
            iffy = re.search(r"\b(?:if|unless|would have|suppose)\b", c)
            if not asks and not iffy:
                if m := re.search(rf"\b(?:i'm|i am|i was|as)(?: (?:actually|really|just|only|also|simply))*(?: the| a| an| your)?(?: (?:real|ordinary|simple|humble|normal|plain|true))* {_ROLE}\b", c):
                    add("claim", role=m.group(1))
                elif re.search(rf"\bi(?:'m| am| was)? (?:{_NOT}|didn't|haven't|have no|had no)\b.*\b(?:snuffer|soot|lantern|me|guilty)\b|\bi'm innocent\b|\b(?:it )?(?:wasn't|isn't|not) me\b", c):
                    add("deny")
                if re.search(r"\b(?:take (?:it|my word|my vouch) back|don't vouch|no longer vouch|not vouching)\b", c):
                    add("unvouch")
                    continue
                if m := re.search(rf"\b(?:i vouch for|i'll vouch for|i can vouch for|my word (?:for|on)|i give my word for|vouching for) {_P}", c):
                    add("vouch", m.group(1))
                    continue
                if m := re.search(rf"\bi (?:checked|looked in(?:to)?(?: on)?|searched|read|visited|inspected)(?: \w+)? {_P}", c):
                    checked = m.group(1)
                if checked is not None or re.search(rf"{_P}(?:'s)? (?:has|had|came up|was|is|hands|cabin|sleeves)[^{{]*\b(?:soot|sooty)\b", c):
                    who = re.search(_P, c)
                    who = who.group(1) if who else checked
                    r = re.search(r"\b(soot|sooty|snuffer|dirty|clean|clear|innocent|spotless)\b", c)
                    if who is not None and r:
                        soot = (r.group(1) in ("soot", "sooty", "snuffer", "dirty")) != bool(re.search(rf"\b(?:no|{_NOT}) |n't\b", c))
                        add("found", who, soot=soot)
                        checked = None
                        continue
                if m := re.search(rf"\bi (?:tended|guarded|protected|looked after|watched over|kept)(?: \w+)? {_P}", c):
                    add("tended", m.group(1))
                    continue
                if m := re.search(rf"(?:n't|not|never|hardly) (?:really |quite |fully )?(?:trust|believe|buy|like)(?: \w+){{0,3}} {_P}|\bdistrust {_P}", c):
                    add("accuse", m.group(1) or m.group(2))
                    continue
                if m := re.search(rf"(?:n't|not) (?:really )?(?:think|believe|suspect|accuse|say)(?: (?:it's|it is|that|it was))* {_P}", c):
                    add("trust", m.group(1))
                    continue
                if m := re.search(rf"{_P}(?:'s| is| was| seems| looks| sounds| feels| has been| could be| must be| might be|'s been)?((?: \w+(?:'t)?){{0,5}}?) ({_BAD}|{_GOOD})\b", c):
                    bad = bool(re.fullmatch(_BAD, m.group(3))) != bool(re.search(rf"\b{_NOT}\b|n't", m.group(2)))
                    add("accuse" if bad else "trust", m.group(1))
                    continue
                if m := re.search(rf"\b(?:suspect|accuse|accusing|blame|suspicious of|vote (?:for|out)|voting (?:for|out)|vote off|put|send|sending|it's|it is|it was|after|against|pick|watching|say)(?: (?:that|probably|definitely|still|maybe|it's|out))* {_P}", c):
                    if not re.search(rf"\bi voted\b|{_P} (?:voted|accused)", c):
                        add("accuse", m.group(1))
                        continue
                if m := re.search(rf"\b(?:trust|believe|agree with|side with|stand by|with|like) {_P}", c):
                    add("trust", m.group(1))
                    continue
            elif asks and (m := re.search(_P, c)):
                bad = re.search(rf"\bwhy (?:did|are|is|were|do|would)\b.*{_P}|{_P},? why\b", c)
                add("ask", next((x for x in bad.groups() if x), m.group(1)) if bad else m.group(1))
    return out[:4]
