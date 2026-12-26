"""What Lumi and Lux remember about themselves (v1.10.3, docs/living-personalities.md).

modules/memory.py remembers you. It drops whatever only a sister said, on purpose: that filter keeps her inventions
out of your facts. So an opinion she argued for on Monday was gone on Tuesday. This is the other half, in a file of its
own (data/tasks/inner_life.db) that nothing about you is ever read from:

    opinion   what she thinks about something, and why        interest  something she wants to know more about
    taste     what she likes or can't stand                    plan      something she said she'd bring up or do in talk
    open      a question, bet or dare left undecided           joke      a bit worth coming back to
    moment    something that really happened in a talk: who gave in, an apology

Each row keeps the line it came from and what kind of truth it is (`basis`):

    meant     she said it and meant it (an opinion is hers to have; it proves nothing about the world)
    played    said in a joke, a game or a story: only ever kept as a joke, and always told as one
    happened  it took place in the talk itself, and the lines show it
    yours     you wrote or changed it (Characters, Their own); the model never changes or drops it

`reflect` makes one background model call over a stretch of talk. The model only proposes; `accept` decides, without a
model: the lines have to be hers and say it, tales about a past are refused, nothing about your life is taken, and
nothing is kept from the lines around a hard time of yours. A view that contradicts an older one replaces it and
keeps the old one as what she used to think. Nothing here is random and nothing asks for a card: you can read, change
and delete all of it (Characters, Their own). The switch there stops both keeping and using it; LUMI_INNER_LIFE=0 does too.
"""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from constants import DATA_ROOT

PATH = os.path.join(DATA_ROOT, "tasks", "inner_life.db")
SISTERS = ("lumi", "lux")
VIEWS = ("opinion", "taste")                           # can be changed by a newer one
KINDS = (*VIEWS, "interest", "plan", "open", "joke", "moment")
BOTH = ("open", "joke", "moment")                      # these two have together
BASES = ("meant", "played", "happened", "yours")
MOST = 4                                               # kept from one stretch
KEEP_DAYS = {"plan": 21, "open": 21, "joke": 45, "moment": 180, "interest": 90, "opinion": 0, "taste": 0}   # 0: until it changes
CAP = 160                                              # per sister; past it the least held go
STRETCH = 60                                           # lines read at once
NEAR = 0.66                                            # cosine: about the same thing (unrelated lines: under about 0.6)
SAME = 0.86                                            # ...and saying the same
REST_S = {"joke": 20 * 3600, "open": 6 * 3600, "plan": 6 * 3600, "interest": 6 * 3600, "moment": 24 * 3600}   # not again so soon
STILL_HERE_S = 3600                                    # what was said within the hour is still in front of them
VIEW_REST_S = 900
DAY = 86400.0

_lock = threading.RLock()
_db: Dict[str, Any] = {"path": None, "conn": None}
_COLS = ("id", "who", "kind", "about", "text", "basis", "quote", "before", "times", "made", "changed", "used", "uses")


def enabled() -> bool:
    if os.environ.get("LUMI_INNER_LIFE", "1") == "0":
        return False
    from modules import duo_settings
    return bool(duo_settings.load().get("own_memory", True))


def _conn() -> sqlite3.Connection:
    if _db["conn"] is None or _db["path"] != PATH:
        from modules import sqlite_util
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        c = sqlite_util.connect(PATH, check_same_thread=False)
        c.execute("CREATE TABLE IF NOT EXISTS inner_life (id INTEGER PRIMARY KEY, who TEXT NOT NULL, kind TEXT NOT NULL, about TEXT NOT NULL,"
                  " text TEXT NOT NULL, basis TEXT NOT NULL, quote TEXT NOT NULL DEFAULT '', before TEXT NOT NULL DEFAULT '',"
                  " times INTEGER NOT NULL DEFAULT 1, made REAL NOT NULL, changed REAL NOT NULL, used REAL NOT NULL DEFAULT 0,"
                  " uses INTEGER NOT NULL DEFAULT 0)")
        c.commit()
        _db.update(path=PATH, conn=c)
    return _db["conn"]


def close() -> None:
    with _lock:
        if _db["conn"] is not None:
            _db["conn"].close()
        _db.update(path=None, conn=None)


# ── the store ──
def items(who: str = "", kind: str = "") -> List[Dict[str, Any]]:
    """Newest first. who: hers and what they share; "" for everything."""
    sql, args = f"SELECT {', '.join(_COLS)} FROM inner_life", []
    where = []
    if who:
        where.append("who IN (?, 'both')")
        args.append(who)
    if kind:
        where.append("kind = ?")
        args.append(kind)
    with _lock:
        rows = _conn().execute(sql + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY changed DESC, id DESC", args).fetchall()
    return [dict(zip(_COLS, r)) for r in rows]


def _clean(text: Any, cap: int) -> str:
    return " ".join(re.sub(r"[\[\]<>{}]+", " ", str(text or "")).split())[:cap].strip()


def add(who: str, kind: str, about: str, text: str, basis: str = "yours", quote: str = "", now: Optional[float] = None) -> int:
    """ValueError when it isn't something she could have."""
    if who not in (*SISTERS, "both") or kind not in KINDS or basis not in BASES:
        raise ValueError("who must be lumi, lux or both; kind one of " + ", ".join(KINDS) + ".")
    text, about = _clean(text, 240), _clean(about, 60)
    if not text:
        raise ValueError("Write something first.")
    now = time.time() if now is None else now
    with _lock:
        cur = _conn().execute("INSERT INTO inner_life (who, kind, about, text, basis, quote, made, changed) VALUES (?,?,?,?,?,?,?,?)",
                              (who, kind, about or text[:60], text, basis, _clean(quote, 400), now, now))
        _conn().commit()
        return int(cur.lastrowid)


def edit(item_id: int, text: str = "", about: str = "", kind: str = "") -> bool:
    """Your change: from then on it's what you wrote."""
    text, about = _clean(text, 240), _clean(about, 60)
    if kind and kind not in KINDS:
        raise ValueError("kind must be one of " + ", ".join(KINDS) + ".")
    if not (text or about or kind):
        raise ValueError("Write something first.")
    with _lock:
        row = _conn().execute("SELECT text, about, kind FROM inner_life WHERE id = ?", (int(item_id),)).fetchone()
        if row is None:
            return False
        _conn().execute("UPDATE inner_life SET text = ?, about = ?, kind = ?, basis = 'yours', changed = ? WHERE id = ?",
                        (text or row[0], about or row[1], kind or row[2], time.time(), int(item_id)))
        _conn().commit()
        return True


def remove(item_id: int) -> bool:
    with _lock:
        n = _conn().execute("DELETE FROM inner_life WHERE id = ?", (int(item_id),)).rowcount
        _conn().commit()
        return n > 0


def clear() -> int:
    with _lock:
        n = _conn().execute("DELETE FROM inner_life").rowcount
        _conn().commit()
        return n


def evidence(who: str) -> List[str]:
    """What she may say happened or was said between them, for the check on made-up pasts (modules/duo.py `_given`)."""
    return [f"{ago(x['changed'])}: {x['text']}" for x in items(who) if x["kind"] != "joke"] if enabled() else []


def used(ids, now: Optional[float] = None) -> None:
    """They came up: a joke or an open question rests before it can again."""
    with _lock:
        _conn().executemany("UPDATE inner_life SET used = ?, uses = uses + 1 WHERE id = ?",
                            [(time.time() if now is None else now, int(i)) for i in ids])
        _conn().commit()


def settle(item_id: int, now: Optional[float] = None) -> bool:
    """An open question that was answered, or a plan that was carried out, is over."""
    with _lock:
        n = _conn().execute("DELETE FROM inner_life WHERE id = ? AND kind IN ('open', 'plan', 'interest') AND basis != 'yours'", (int(item_id),)).rowcount
        _conn().commit()
        return n > 0


def forget(now: Optional[float] = None) -> int:
    """What nobody came back to fades: jokes and loose ends by age, and past CAP whatever was said once, longest ago."""
    now = time.time() if now is None else now
    gone = []
    for x in items():
        days = KEEP_DAYS[x["kind"]]
        if x["basis"] != "yours" and days and now - (x["changed"] if x["kind"] in ("open", "plan", "interest") else max(x["changed"], x["used"])) > days * DAY:
            gone.append(x["id"])
    for who in (*SISTERS, "both"):
        mine = [x for x in items() if x["who"] == who and x["id"] not in gone and x["basis"] != "yours"]
        mine.sort(key=lambda x: (x["times"], max(x["changed"], x["used"])))
        gone += [x["id"] for x in mine[:max(0, len(mine) - CAP)]]
    for i in gone:
        remove(i)
    return len(gone)


# ── what belongs to what's being said ──
_SMALL = set("""a an the and or but so to of in on at for with is are was were be been it its i im you your my me we us our they them he she his her this that these
those there here what how why who not no do dont does did just like really very too all can cant will would could should have has had get got go going oh ok
okay yeah well um uh about think thinks thought want wants know say says said one ones thing things more most much some any than then when if because even still
only actually always never ever lumi lux sister sisters talk talking make makes made good bad better best people someone something nothing anything everything""".split())


def _words(text: str) -> set:
    out = set()
    for w in re.findall(r"[a-z0-9']+", str(text or "").lower().replace("\u2019", "'")):
        w = w.replace("'s", "").replace("'", "")
        if w in _SMALL or len(w) < 3:
            continue
        if len(w) > 4 and w.endswith("ies"):
            w = w[:-3] + "y"
        out.add(re.sub(r"(?:ing|ed|es|s|e)$", "", w) if len(w) > 4 else w[:-1] if len(w) == 4 and w.endswith("s") and not w.endswith("ss") else w)
    return out


_vecs: Dict[str, Any] = {}                             # a note's vector, by its text
_filling = threading.Lock()
_fill_again = {"at": 0.0}


def _key(x: Dict[str, Any]) -> str:
    return f"{x['about']}: {x['text']}"


def _fill(texts: List[str]) -> None:
    """Vectors for notes that have none yet, a few at a time."""
    if os.environ.get("LUMI_DUO_MEANING", "1") == "0" or time.time() < _fill_again["at"] or not _filling.acquire(blocking=False):
        return
    try:
        from modules.researcher import embed
        new = [t for t in dict.fromkeys(texts) if t not in _vecs]
        for i in range(0, len(new), 16):
            for t, v in zip(new[i:i + 16], embed(new[i:i + 16], timeout=20.0)):
                size = sum(a * a for a in v) ** 0.5 or 1.0
                _vecs[t] = [a / size for a in v]
    except Exception as e:
        _fill_again["at"] = time.time() + 300           # no embedding model: the words still find most of it
        print(f"\033[90m[Inner life] can't compare meanings for now: {type(e).__name__}\033[0m")
    finally:
        _filling.release()


def _vector_of(text: str) -> list:
    from modules import duo
    got = duo._vectors_of([text])
    return got[0] if got else []


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


def _rested(x: Dict[str, Any], now: float) -> bool:
    return now - x["used"] >= REST_S.get(x["kind"], 0)


def recall(who: str, lines: List[str], k: int = 2, now: Optional[float] = None, fresh: bool = True, asked: bool = False) -> List[Dict[str, Any]]:
    """What she has on the subject of these lines (the last few that were said), best first; mostly nothing. A joke or a
    loose end that came up lately is left out. fresh=False: also what they said within the hour (it's still in the talk in front of
    her) and a view she was reminded of a moment ago. asked: you're asking about it, so what you name comes back, rested or not.
    Only vectors that are ready are used: an answer never waits for the store."""
    now = time.time() if now is None else now
    ready = lambda x: _rested(x, now) and (fresh or x["basis"] == "yours" or          # noqa: E731
                                           (now - x["changed"] > STILL_HERE_S and now - x["used"] > VIEW_REST_S))
    pool = [x for x in items(who) if asked or ready(x)]
    said = " ".join(lines)
    now_words = _words(said)
    if not pool or not now_words:
        return []
    if any(_key(x) not in _vecs for x in pool):
        threading.Thread(target=_fill, args=([_key(x) for x in pool],), daemon=True, name="inner-life-vectors").start()
    mine = _vector_of(" ".join(said.split())[-600:]) if any(_key(x) in _vecs for x in pool) else []
    out = []
    for x in pool:
        about, shared = _words(x["about"]), now_words & _words(f"{x['about']} {x['text']}")
        near = _dot(mine, _vecs[_key(x)]) if mine and _key(x) in _vecs else 0.0
        named = bool(about) and len(about & now_words) >= max(1, math.ceil(len(about) * 0.6))
        if not (named and asked) and not ready(x):
            continue
        if named or (near >= NEAR and shared) or near >= NEAR + 0.08:
            out.append((near + 0.15 * named + 0.02 * min(3, x["times"]), x))
    out.sort(key=lambda p: -p[0])
    return [x for _, x in out[:k]]


OPEN_FLOOR = re.compile(r"\b(?:what(?:'s| is| do you) (?:on your mind|want to talk about|wanna talk about|new with you)|what should we talk about|(?:anything|something) (?:else )?(?:you )?"
                        r"(?:wanted|want|wanna|would like|you'd like) (?:to )?(?:talk about|say|tell|ask|bring up|discuss)|pick (?:a|the) (?:topic|subject)|talk about whatever|tell me something|"
                        r"i'?m (?:so )?bored|entertain me|what have you been (?:thinking|up to))\b", re.I)


def ago(t: float, now: Optional[float] = None) -> str:
    d = ((time.time() if now is None else now) - t) / DAY
    return "earlier today" if d < 0.5 else "yesterday" if d < 1.5 else f"{round(d)} days ago" if d < 14 else f"{round(d / 7)} weeks ago" if d < 60 else "months ago"


def _line(x: Dict[str, Any], me: str, now: Optional[float] = None) -> str:
    when, text = ago(x["changed"], now), x["text"].rstrip(".")
    if x["kind"] in VIEWS or x["kind"] in ("interest", "plan"):
        head = {"interest": "You got curious about this", "plan": "You said you would"}.get(x["kind"], "Your view")
        was = f" Before that you thought: {x['before'].rstrip('.')}." if x["before"] else ""
        return f"- {head} ({when}): {text}.{was}"
    if x["kind"] == "joke":
        return f"- An old joke between you, not something that happened ({when}): {text}."
    return f"- {'Still undecided between you' if x['kind'] == 'open' else 'This happened in a talk of yours'} ({when}): {text}."


NOTE = ("From your earlier talks, and it fits what's being said now:\n{lines}\nIt's yours: hold on to it, build on it, or change your mind and say why. "
        "Don't recite it, and don't bring it up if it doesn't help. It's what you two said, not proof of anything about {host}.")


_TOGETHER = re.compile(r"\b(?:you (?:two|both|guys)|both of you|each other|settled?|agreed?|decided?|(?:who|which one of you|lumi|lux|either of you) (?:ever )?(?:won|gave in|was right)|made? up|your sister)\b", re.I)


def _between(who: str, lines: List[str], got: List[Dict[str, Any]], now: float) -> str:
    """You ask how things stand between them: her sister's side too, and that nothing beyond this is known. Asked "did you two
    settle it?" with only her own view in front of her, she made up how it ended (v1.10.3 tests)."""
    other = "lux" if who == "lumi" else "lumi"
    every = {x["id"]: x for w in SISTERS for x in recall(w, lines, 12, now, True, True)}.values()
    views = {w: [x for x in every if x["who"] == w and x["kind"] in VIEWS] for w in SISTERS}
    said = [f"- {other.capitalize()}'s view ({ago(x['changed'], now)}): {x['text'].rstrip('.')}." for x in views[other][:2]]
    ended = max((x for x in every if x["kind"] == "moment"), key=lambda x: x["changed"], default=None)
    if ended:
        if ended["id"] not in {x["id"] for x in got}:
            said.append(_line(ended, who, now))
    elif all(views.values()) or any(x["kind"] == "open" for x in every):
        said.append("- Whether it was ever settled isn't in your notes, so don't say that somebody won, gave in or agreed: as far as you know it's still open between you.")
    return "\n".join(said)


def block(who: str, lines: List[str], host: str, k: int = 2, now: Optional[float] = None, mark: bool = True, fresh: bool = True, asked: bool = False) -> str:
    """For her notes on this line, or ""."""
    if not enabled():
        return ""
    try:
        got = recall(who, lines, k, now, fresh, asked)
        between = _between(who, lines, got, time.time() if now is None else now) if asked and lines and _TOGETHER.search(lines[-1]) else ""
        if not got and not between and fresh and lines and OPEN_FLOOR.search(lines[-1].replace("\u2019", "'")):
            got = wants(who, 1, now)                   # you left it to her: here's something she has
        if not got and not between:
            return ""
        if mark and got:
            used([x["id"] for x in got if x["kind"] in REST_S or not fresh], now)
        return NOTE.format(lines="\n".join([*(_line(x, who, now) for x in got), *([between] if between else [])]), host=host)
    except Exception as e:
        print(f"\033[90m[Inner life] left out: {type(e).__name__}: {e}\033[0m")
        return ""


BRING = {"open": "You two never settled this ({when}): {text}. Go back to it now and say where you stand.",
         "plan": "You meant to do this ({when}): {text}. Now's a good time. If it can't be done by talking, just talk about it.",
         "interest": "You got curious about something ({when}): {text}. Bring it up and say what you wonder about it.",
         "view": "Something you've thought for a while ({when}): {text}. It's on your mind again. Bring it up with a new reason, an example or a doubt; don't just repeat it."}


def bring_up(x: Dict[str, Any], other: str, host: str, now: Optional[float] = None) -> str:
    """For the line where she starts on something of her own."""
    return (BRING.get(x["kind"], BRING["view"]).format(when=ago(x["changed"], now), text=x["text"].rstrip("."))
            + " Be specific, and don't announce that you're changing the subject.")


def wants(who: str, n: int = 2, now: Optional[float] = None) -> List[Dict[str, Any]]:
    """What she'd get to if it were up to her, the oldest unfinished first: a loose end, a plan, something she's curious
    about, then a view that's a few days old and hasn't come up since. No dice."""
    if not enabled():
        return []
    now = time.time() if now is None else now
    order = {"open": 0, "plan": 0, "interest": 1, "opinion": 2, "taste": 3}
    pool = [x for x in items(who) if x["kind"] in order and _rested(x, now) and (x["basis"] == "yours" or now - x["changed"] > STILL_HERE_S)
            and (order[x["kind"]] < 2 or now - max(x["changed"], x["used"]) > 2 * DAY)]
    pool.sort(key=lambda x: (order[x["kind"]], x["uses"], x["changed"]))
    return pool[:n]


# ── looking back over a stretch of talk ──
ASK = """You help two sisters, Lumi and Lux, remember themselves. They are AI characters on {host}'s computer. Below is a stretch of their talk, with numbered lines. Pick out only what each would still care about next week. Most stretches have one or two such things, many have none. Never more than {most}.

kind is one of:
- opinion: a position she took on something and gave a reason for. Not a quick dig.
- taste: something she likes or can't stand.
- interest: something she got curious about and wants to know more about.
- plan: something she said she'll bring up or do in a later talk.
- open: a question, bet or dare between the two of them that was left undecided.
- joke: a bit they both picked up, or one good enough to come back to.
- moment: something that really took place in these lines: who gave in, an apology, a promise, an argument won or lost.

Rules:
- Only what these lines say. Nothing they claim about the past, and nothing about {host} at all, not by name and not as "you" or "he": that is kept elsewhere.
- truth: "meant" if she meant it; "played" if it was a joke, a game, a role, a story, a boast or a wild exaggeration; "happened" for a moment.
- text: one plain sentence of at most 25 words, in the third person ("Lux thinks ... because ...").
- about: the subject in one to three words.
- lines: the numbers of the lines that show it, one to three of them.
- old: if it is about the same thing as one of the views she already has, that view's number, and same: true if she still thinks so, false if she has changed her mind. Otherwise old is 0.
- settled: numbers from that list that were answered, done or decided in these lines.

{have}

The talk:
{talk}

Answer with JSON only: {{"keep": [{{"who": "lumi" or "lux" or "both", "kind": "...", "truth": "...", "about": "...", "text": "...", "lines": [1], "old": 0, "same": true}}], "settled": []}}"""

_PAST_TALE = re.compile(r"\b(?:once (?!she|they|you|it|he|the)|used to|back (?:then|when|in|home)|years ago|(?:last|the other) (?:week|month|year|night|summer|winter|day)|yesterday|"
                        r"when (?:she|they) (?:was|were)|in the choir|has (?:always )?(?:eaten|been to|visited|met|played|watched|won|beaten))\b", re.I)
_LIKED_IT = re.compile(r"^\W*(?:Lumi|Lux|she) (?:really |always |once |quite )?(?:liked|loved|enjoyed|hated|preferred|missed)\b", re.I)      # "liked the food there": somewhere she never was
_SHE_DID = re.compile(r"\b(?:she|they|lumi|lux)(?:'d)? (?:once |really |just |also )?(?:had|ate|saw|went|got|met|won|found|tried|visited|watched|played|heard|stole|built|fought|was|were|made|drove|flew|lived|"
                      r"grew|learned|sang|slept|drank|bought)\b", re.I)
# The only things that can happen in a talk. Anything else "that took place" is a tale.
_IN_TALK = re.compile(r"\b(?:admit(?:s|ted)?|g(?:a|i)ves? in|apologi[sz](?:es|ed)|sa(?:ys|id) (?:she's |she was )?sorry|agree[sd]?|conced(?:es|ed)|promise[sd]?|confess(?:es|ed)|forgives?|forgave|t(?:akes?|ook) (?:it |that )?back|"
                      r"ma(?:kes?|de) up|(?:lost|loses|won|wins) the (?:\w+ ){0,3}(?:argument|bet|debate|point)|thank(?:s|ed)|call(?:s|ed) a truce|settle[sd]?)\b", re.I)
_SECRET = re.compile(r"\d{4,}|\S+@\S+|https?:|www\.|\b(?:password|passcode|pin code|wifi|api key|phone number|(?:access|login|your|my|their) (?:token|address))\b|\bcode\b[^.]{0,12}\d|\d[^.]{0,12}\bcode\b", re.I)
_NOUN_PAST = re.compile(r"\b(?:her|his|their|our|my|that) (?:own |old |last |first )?(?:trips?|summers?|winters?|visits?|vacations?|holidays?|childhood|youth|jobs?|wedding|funeral|flight|days (?:in|as|at))\b|\bever since\b|"
                        r"\bsince the \w+\b|\bowes?\b", re.I)
_ERRAND = re.compile(r"\b(?:pay|buy|visit|meet|go to|travel|cook|eat|drive|fly)\b", re.I)
_SORRY = re.compile(r"\b(?:sorry|apologi[sz]e|forgiven?|forgive|you win|you won|you're right|you were right|i give (?:in|up)|i promise|deal|truce)\b", re.I)
_YOU = re.compile(r"\b(?:i|i'm|im|i've|i'll|i'd|me|my|mine|we|our|us|mom|mum|dad|mother|father|parents|sis|brother|bro|grandma|grandpa|aunt|uncle|cousin|wife|husband|girlfriend|boyfriend|gf|bf|fiance\w?|"
                  r"son|daughter|kids?|boss|roommate|landlord|neighbou?r|coworker|colleague|therapist)\b", re.I)
# Never searched for, whoever brought it up: these are only ever about somebody's life.
_PRIVATE_SUBJECT = re.compile(r"\b(?:cancer|tumou?r|biops\w*|disease|illness|symptom|diagnos\w+|medicat\w+|pills?|surgery|hospital|doctor|therap\w+|depress\w+|anxiety|suicid\w*|self.harm|addict\w*|alcohol\w*|drug\w*|"
                              r"pregnan\w*|abortion|hiv|std|divorc\w*|custody|lawsuit|lawyer|legal|law|court|arrest\w*|visa|immigra\w+|debt\w*|loan\w*|bankrupt\w*|salary|tax\w*|mortgage|rent|gay|lesbian|trans(?:gender)?|"
                              r"sexual\w*|sex|porn\w*|abus\w+|affair|chemo\w*|herpes|chlamydia|gonorrh\w+|syphilis|ocd|deport\w*|evict\w*)\b", re.I)
_BODY = re.compile(r"\b(?:ate|cooked|drank|slept|went (?:to|out)|travell?ed|visited|bought)\b", re.I)


def accept(p: Dict[str, Any], lines: List[Dict[str, str]], host: str, play: set = frozenset(), hurt: set = frozenset(), yours: tuple = ()) -> str:
    """Why a proposal isn't kept, or "". No model: this is where an invention would become a memory.
    lines: [{"by": "Lumi"|"Lux"|host, "text"}]; play, hurt: the numbers (from 0) said in a game, and while you were having a hard time.
    yours: what else you've said, for things that may be searched for later."""
    who, kind, truth, text = p.get("who"), p.get("kind"), p.get("truth"), str(p.get("text") or "")
    if who not in (*SISTERS, "both") or kind not in KINDS or not _words(text):
        return "not a whole note"
    if who == "both" and kind not in BOTH:
        return "a view belongs to one of them"
    at = [n - 1 for n in p.get("lines") or [] if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= len(lines)][:4]
    if not at:
        return "no line shows it"
    names = {"lumi": "Lumi", "lux": "Lux"}
    by = {lines[i]["by"] for i in at}
    if who in names and names[who] not in by:
        return "she never said it"
    if who == "both" and not by & set(names.values()):
        return "neither of them said it"
    if set(at) & hurt:
        return "you were having a hard time"
    if kind != "joke" and (truth == "played" or set(at) & play):
        return "said in play"
    if truth not in ("meant", "played", "happened"):
        return "not a whole note"
    if kind not in ("joke", "moment") and (_PAST_TALE.search(text) or _BODY.search(text)):
        return "a tale about a past"
    if kind == "moment" and _PAST_TALE.search(text):
        return "a tale about a past"
    about = str(p.get("about") or "")
    if re.search(rf"\b{re.escape(host)}(?:'s)?\b|\bthe (?:user|host)\b|\byou(?:r\b|'re\b|'ve\b| (?:should|need|said|told|have|had|are|were|did|feel)\b)", f"{text} {about}", re.I):
        return "it's about you"
    named = re.search(rf"\b(?!Lumi|Lux|{re.escape(host)}|I\b)[A-Z][a-z]+", text[1:])          # Batman may be a "he"
    if not named and re.search(r"\b(?:he|him|his)\b", text, re.I):
        return "it's about you"
    them = re.search(r"\b(?:they|them|their)\b", re.sub(r"^\W*(?:Lumi|Lux)\W+\w+", "", text), re.I)
    if them and who != "both" and not re.search(r"\b(?!this|its|was|does|because|always|sometimes)\w{2,}[^s\W]s\b|\b(?:people|and)\b", re.sub(r"^\W*(?:Lumi|Lux)\W+\w+", "", text)[:them.start()], re.I):
        return "it's about you"
    said = [x["text"].replace("\u2019", "'") for x in lines if x["by"] == host]
    odd = lambda t: {w for w in re.findall(r"[\w-]{3,}", t.lower()) if re.search(r"\d", w)}          # noqa: E731  # hunter2-blue, 481
    if _SECRET.search(f"{text} {about}") or odd(" ".join(said)) & odd(" ".join([text, about, *(lines[i]["text"] for i in at)])):
        return "that's nobody's to keep"
    if kind != "joke" and (_NOUN_PAST.search(text) or any(_NOUN_PAST.search(lines[i]["text"]) for i in at if lines[i]["by"] != host)):
        return "a tale about a past"
    if kind == "plan" and _ERRAND.search(text):
        return "a tale about a past"
    if kind not in ("joke", "moment") and _LIKED_IT.search(text):
        return "a tale about a past"
    if kind != "joke" and kind != "moment" and _SHE_DID.search(text):
        return "a tale about a past"
    if kind == "moment" and not _IN_TALK.search(text):
        return "nothing that happens in a talk"
    if kind in ("interest", "plan"):               # may be looked up on the web, or raised out of nowhere: so never something you brought up
        if from_you(about, [*said, *yours]) or private_subject(f"{about} {text}"):
            return "it came from you"
    if any(_YOU.search(t) and n in t for t in said for n in re.findall(rf"\b(?!Lumi|Lux|I\b)[A-Z][a-z]+", text[1:])):
        return "it's about you"                    # somebody in your life
    claim = _words(re.sub(rf"\b(?:lumi|lux|{re.escape(host)})\b", " ", text, flags=re.I))
    near = {j for i in at for j in (i - 1, i, i + 1) if 0 <= j < len(lines)}
    mine = _words(" ".join(lines[j]["text"] for j in near if lines[j]["by"] != host))
    if len(claim & mine) < max(1, math.ceil(0.4 * len(claim))):
        return "the lines don't say that"
    if any(_YOU.search(t) and len(claim & _words(t)) >= 2 for t in said):       # also when a sister said it after you
        return "it came from you"
    if kind != "joke":                             # an opinion can be hers; a past she makes up can't
        from modules import provenance
        for i in at:
            if lines[i]["by"] != host and names.get(who, lines[i]["by"]) == lines[i]["by"]:
                part = max(reversed(re.split(r"(?<=[.!?])\s+|,? (?:and|but) (?=I\b)", lines[i]["text"])), key=lambda t: len(claim & _words(t)))      # the part the note is about
                if kind == "moment" and _SORRY.search(lines[i]["text"].replace("\u2019", "'")):
                    continue
                found = provenance.judge(part, provenance.evidence([("host" if x["by"] == host else x["by"].lower(), x["text"]) for x in lines[:i]], host=host),
                                         speaker=lines[i]["by"].lower(), host=host, context={"asked": "", "to": "sister"})
                if not found.ok:
                    return "a tale about a past"
    return ""


def from_you(about: str, said: List[str]) -> bool:
    """Did you bring this up? One word of it is enough, except in a plain question of yours ("what do you think of lighthouses?").
    (Also asked right before a web search.)"""
    words = _words(about)
    return not words or any(words <= w or (words & w and ("?" not in x or _YOU.search(x.replace("\u2019", "'")))) for x in said for w in (_words(x),))


def private_subject(about: str) -> bool:
    """Health, law, money, sex: never looked up by themselves."""
    from modules import ambient_perception         # and whatever a window title may not have in it to be looked at
    return bool(_PRIVATE_SUBJECT.search(about or "") or ambient_perception._PRIVATE.search(about or ""))


def about_them(asked: str, host: str, own: str = "") -> bool:
    """You ask about the sisters themselves, not about your own life or somebody in it: her own notes may answer that.
    own: the notes found for it; a name in your question that isn't in there makes it about somebody else."""
    asked = re.sub(rf"^\W*{re.escape(host)}\s*:\s*", "", str(asked or "").replace("\u2019", "'"))          # in Duo your lines carry your name
    if _YOU.search(asked) or re.search(rf"\b{re.escape(host)}\b", asked, re.I):
        return False
    if not ("?" in asked or re.search(r"\b(?:what|who|which|why|how|remember|remind|still|you two)\b", asked, re.I)):
        return False
    if not re.search(r"\b(?:you|your|yours|lumi|lux)\b", asked, re.I):
        return False                               # "is the cat still sick?"
    others = {n.lower() for n in re.findall(r"(?<=[a-z,] )[A-Z][a-z]+", asked)} - {"lumi", "lux"}
    return all(n in own.lower() for n in others) and not re.search(r"\b(?:doctor|nurse|boss|teacher|mom|mum|dad|mother|father|friend)\b", asked, re.I)


def _parse(raw: str) -> Dict[str, Any]:
    raw = re.sub(r"```(?:json)?", "", raw or "")
    try:
        d = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        if isinstance(d, dict):
            return d
    except ValueError:
        pass
    keep = []                                       # cut off or broken somewhere: the whole notes in it still count
    for m in re.finditer(r"\{[^{}]*\}", raw):
        try:
            keep.append(json.loads(m.group(0)))
        except ValueError:
            continue
    return {"keep": keep}


def _marks(lines: List[Dict[str, str]], host: str) -> tuple:
    """Line numbers inside a game you started, and around something painful you said."""
    from modules import director
    play, hurt = set(), set()
    p = h = 0
    for i, x in enumerate(lines):
        if x["by"] == host:
            p = 14 if director.PLAY.search(x["text"]) else max(0, p - 4)
            if director.PAINFUL.search(x["text"]) or any(" ".join(t.split()) == x["text"] for t in list(director.HARD)):
                h = 12
            elif director.CHEERFUL.search(x["text"]):
                h = 0
        if p:
            play.add(i)
            p -= 1
        if h:
            hurt.add(i)
            h -= 1
    return play, hurt


def reflect(lines: List[Dict[str, str]], host: str, chat_fn: Callable, now: Optional[float] = None, yours: tuple = ()) -> Dict[str, Any]:
    """One look back. chat_fn(messages) -> text. Returns {"kept": [...], "refused": [(text, why)], "settled": n}."""
    out: Dict[str, Any] = {"kept": [], "refused": [], "settled": 0}
    lines = [{"by": x["by"], "text": " ".join(str(x["text"]).split())} for x in lines if str(x.get("text") or "").strip()][-STRETCH:]
    if not enabled() or sum(x["by"] in ("Lumi", "Lux") for x in lines) < 4:
        return out
    now = time.time() if now is None else now
    subject = [x["text"] for x in lines]
    have: Dict[int, Dict[str, Any]] = {}
    for who in SISTERS:
        for x in _about(who, subject):
            have[x["id"]] = x
    numbered = list(have.values())[:24]
    listed = "\n".join(f"{i}. ({x['who']}, {x['kind']}) {x['text']}" for i, x in enumerate(numbered, 1))
    raw = chat_fn([{"role": "user", "content": ASK.format(
        host=host, most=MOST, have=f"What they already have on this:\n{listed}" if listed else "They have nothing on this yet.",
        talk="\n".join(f"{i}. {x['by']}: {x['text'][:400]}" for i, x in enumerate(lines, 1)))}])
    got = _parse(raw)
    play, hurt = _marks(lines, host)
    for n in got.get("settled") or []:
        if isinstance(n, int) and 1 <= n <= len(numbered) and numbered[n - 1]["kind"] in ("open", "plan", "interest"):
            out["settled"] += settle(numbered[n - 1]["id"], now)
    for p in (got.get("keep") or [])[:MOST + 2]:
        if not isinstance(p, dict):
            continue
        p = {**p, "who": str(p.get("who") or "").lower(), "kind": str(p.get("kind") or "").lower(), "truth": str(p.get("truth") or "").lower()}
        why = accept(p, lines, host, play, hurt, yours)
        if not why and len(out["kept"]) >= MOST:
            why = "enough for one stretch"
        if why:
            out["refused"].append((str(p.get("text"))[:200], why))
            continue
        yours_here = " ".join(x["text"] for x in lines if x["by"] == host)
        quote = " / ".join(f"{lines[n - 1]['by']}: {lines[n - 1]['text']}" for n in p["lines"][:3]
                           if isinstance(n, int) and 1 <= n <= len(lines) and lines[n - 1]["by"] != host)       # never your words
        if _SECRET.search(quote) or (yours_here and re.search(r"\byour\b", quote, re.I)):       # nor hers about your things
            quote = ""
        old = p.get("old")
        old = numbered[old - 1] if isinstance(old, int) and not isinstance(old, bool) and 1 <= old <= len(numbered) else None
        out["kept"].append(_keep(p, quote, old, now))
    forget(now)
    return out


def _about(who: str, subject: List[str]) -> List[Dict[str, Any]]:
    """What she has that this stretch may touch (also what's resting)."""
    said = _words(" ".join(subject))
    rows = [(len(_words(x["about"]) & said), x) for x in items(who)]
    return [x for n, x in sorted(rows, key=lambda r: -r[0]) if n][:12]


def _keep(p: Dict[str, Any], quote: str, old: Optional[Dict[str, Any]], now: float) -> Dict[str, Any]:
    """New, the same again (held more firmly), or a change of mind."""
    text, about = _clean(p["text"], 240), _clean(p.get("about"), 60)
    basis = "played" if p["kind"] == "joke" else "happened" if p["kind"] == "moment" else "meant"
    if old is None or old["who"] != p["who"] or old["kind"] not in (VIEWS if p["kind"] in VIEWS else (p["kind"],)):
        old = _twin(p["who"], p["kind"], about, text)
        same = old is not None and _against(old["text"]) == _against(text)
    else:
        same = p.get("same") is not False
    if old is not None:
        with _lock:
            if same:
                _conn().execute("UPDATE inner_life SET times = times + 1, changed = ? WHERE id = ?", (now, old["id"]))
            elif old["basis"] == "yours":
                return {**old, "how": "yours, left alone"}
            else:
                _conn().execute("UPDATE inner_life SET text = ?, before = ?, quote = ?, times = 1, changed = ? WHERE id = ?",
                                (text, old["text"], _clean(quote, 400), now, old["id"]))
            _conn().commit()
        return {**old, "text": old["text"] if same else text, "how": "again" if same else "changed her mind", "before": "" if same else old["text"]}
    new = add(p["who"], p["kind"], about, text, basis, quote, now)
    return {"id": new, "who": p["who"], "kind": p["kind"], "about": about, "text": text, "basis": basis, "how": "new"}


_AGAINST = re.compile(r"\b(?:hates?|loathes?|dislikes?|despises?|can't stand|awful|terrible|worst|worse|bad|boring|dull|ugly|silly|stupid|annoying|over(?:rated|hyped)|pointless|useless|wrong|lame|gross)\b", re.I)
_NOT = re.compile(r"\b(?:not|never|(?!can't stand)\w+n't)\b", re.I)


def _against(text: str) -> bool:
    """Is this view against the thing? "Doesn't like horror films" isn't "likes horror films" said again."""
    head = re.split(r"\b(?:because|since|as)\b", text.replace("\u2019", "'"), maxsplit=1)[0]          # not the reason: "because they never explain the monster"
    return bool(_AGAINST.search(head)) != bool(_NOT.search(head))


def _twin(who: str, kind: str, about: str, text: str) -> Optional[Dict[str, Any]]:
    """The same note already there in other words."""
    mine = _words(text)
    pool = [x for x in items(who) if x["who"] == who and x["kind"] == kind]
    for x in pool:
        w = _words(x["text"])
        if w and len(w & mine) / len(w | mine) >= 0.6:
            return x
    if pool and about:
        _fill([f"{about}: {text}", *(_key(x) for x in pool)])
        new = _vecs.get(f"{about}: {text}")
        best = max(((_dot(new, _vecs[_key(x)]), i) for i, x in enumerate(pool) if _key(x) in _vecs), default=(0.0, 0)) if new else (0.0, 0)
        if best[0] >= SAME:
            return pool[best[1]]
    return None


def lines_of(messages: List[Dict[str, Any]], host: str) -> List[Dict[str, str]]:
    """Chat history as numbered-talk lines: only you and the two of them."""
    out = []
    for m in messages:
        text = str(m.get("content") or "")
        if m.get("role") == "user" and not m.get("speaker"):
            out.append({"by": host, "text": text})
        elif m.get("role") == "assistant" and (m.get("speaker") or "") in ("", "shadow"):
            out.append({"by": "Lux" if m.get("speaker") == "shadow" else "Lumi", "text": re.sub(r"\[[a-z][^\]]{1,40}\]", " ", text)})
    return out


def look_back(messages: List[Dict[str, Any]], host: str, yours: tuple = ()) -> Dict[str, Any]:
    """The reflection's call in the app: the talking model, in the background, never while a turn waits (modules/memory.py)."""
    from modules import conversation, resource_governor
    from modules import duo
    from modules.llm_providers import chat_sync
    model = duo.talk_model()

    def chat(msgs):
        return resource_governor.in_background(chat_sync)(
            model, msgs, think=False, keep_alive="5m",
            options={**(conversation.options() if conversation.plain(model) else {"num_ctx": 8192}), "temperature": 0.2, "num_predict": 700}).content
    got = reflect(lines_of(messages, host), host, chat, yours=yours)
    if got["kept"]:
        print(f"\033[90m[Inner life] kept {len(got['kept'])}, refused {len(got['refused'])}\033[0m")
    return got


# ── the Characters page's "Their own" tab ──
def register(router, server) -> None:
    """/api/inner_life: logged in, on this PC only, origin + CSRF on every POST; not in the remote allowlist."""
    import asyncio
    from aiohttp import web
    from modules import duo, duo_settings
    from modules.socketIO import _json_error

    def state() -> Dict[str, Any]:
        s = duo_settings.load()
        return {"items": items(), "settings": {k: s[k] for k in duo_settings.SWITCHES}}

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        if not server._is_local(request):
            return _json_error(403, "This is only shown on this PC.")
        return None

    async def run(fn, *a):
        return await asyncio.get_running_loop().run_in_executor(None, lambda: fn(*a))

    async def get(request):
        return gate(request) or web.json_response(await run(state))

    def post(fn):
        async def handler(request):
            err = gate(request)
            if err:
                return err
            if not server._origin_ok(request):
                return _json_error(403, "Bad origin.")
            try:
                body = await request.json()
            except Exception:
                body = None
            if not isinstance(body, dict):
                return _json_error(400, "Invalid JSON.")
            ok, why = server._require_csrf(request, body)
            if not ok:
                return _json_error(403, why)
            try:
                await run(fn, body)
            except OverflowError:
                return _json_error(400, "That one is gone already.")
            except (ValueError, TypeError) as e:
                return _json_error(400, str(e))
            return web.json_response(await run(state))
        return handler

    def change(body) -> None:
        do = body.get("do")
        if do == "add":
            add(str(body.get("who") or ""), str(body.get("kind") or ""), str(body.get("about") or ""), str(body.get("text") or ""))
        elif do == "edit":
            if not edit(int(body.get("id") or 0), str(body.get("text") or ""), str(body.get("about") or ""), str(body.get("kind") or "")):
                raise ValueError("That one is gone already.")
        elif do == "delete":
            if not remove(int(body.get("id") or 0)):
                raise ValueError("That one is gone already.")
        elif do == "clear":
            clear()
        else:
            raise ValueError("Say add, edit, delete or clear.")

    def settings(body) -> None:
        want = {k: body[k] for k in duo_settings.SWITCHES if k in body}
        if not want:
            raise ValueError("Say which switch.")
        if any(not isinstance(v, bool) for v in want.values()):
            raise ValueError("A switch is true or false.")
        if "talk" in want:
            duo.set_talking(server.signals, want.pop("talk"))
        if want:
            duo_settings.save(**want)

    router.add_get("/api/inner_life", get)
    router.add_post("/api/inner_life", post(change))
    router.add_post("/api/inner_life/settings", post(settings))
