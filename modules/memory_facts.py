"""Does a new fact about you repeat one she already has, or replace it? (docs/rag-upgrade.md, "Facts that change")

"Lives in Denver" stayed beside "Moved to Portland" forever, and either could come up. No model call: a few kinds of fact can only
have one answer at a time (where you live, your birthday, your favorite color), and some sentences say that something is over
("quit coffee", "no longer works at Target"). When in doubt both stay. A replaced memory is never deleted: it's marked, left out
of what she recalls, and still there when you ask about before.
"""
from __future__ import annotations

import datetime
import re
from typing import Any, Dict, List, Optional, Tuple

_STOP = frozenset("a an the and or of to in on at for with from by is are was were be been has have had his her their its my your he she they it that this "
                  "very really now currently again also just some any new old as so".split())
_SLOTS = (
    ("home", re.compile(r"\b(?:lives?|living|based|resides?|moved?|moving|relocated)\s+(?:\w+\s+)?(?:in|to)\s+(?:an? |the )?(?P<v>[^,.;]+)", re.I)),
    ("birthday", re.compile(r"\bbirthday\s+(?:is|falls)\s+(?:on\s+)?(?P<v>[^,.;]+)", re.I)),
    ("age", re.compile(r"\bis\s+(?P<v>\d{1,3})(?:\s+years?\s+old)\b", re.I)),
    ("favorite", re.compile(r"\bfavou?rite\s+(?P<k>[\w ]{2,30}?)\s+(?:is|are|was)\s+(?:now\s+)?(?P<v>[^,.;]+)", re.I)),
    ("employer", re.compile(r"\b(?:works?|working|got a (?:new )?job|started (?:a (?:new )?job|working))\s+(?:at|for)\s+(?P<v>[^,.;]+)", re.I)),
)
# "moved to Portland" is a home; "moved to the next level" and "moving to a new song" aren't.
_NOT_A_HOME = re.compile(r"\b(?:level|song|topic|chapter|stage|world|game|subject|tab|folder|schedule|shift|desk|room|couch|step|table|line)\b", re.I)
_VISITING = re.compile(r"\b(?:wants?|hopes?|plans?|thinking|dreams?|might|would|considering|if|used to|born|grew up|friend|sister|brother|mother|father|mom|dad|"
                       r"parents?|cousin|uncle|aunt|grand\w+|partner|wife|husband|girlfriend|boyfriend|roommate|boss|cat|dog)\b", re.I)
_OVER = re.compile(r"\b(?:no longer|not (?P<any>[\w ]{1,40}?) any ?more|(?:doesn't|does not|don't|isn't|is not|stopped being)(?= [\w ,]{1,60}any ?more)|quit|gave up|has given up|"
                   r"stopped(?! by\b| at\b| in\b)|switched (?:away )?from|used to)\s+(?P<what>[^,.;]+)", re.I)
_STATE = re.compile(r"^(?:is|has|works?|lives?|drinks?|eats?|plays?|uses?|studies|smokes?|takes?|goes|attends?|practices|learns?|does|runs?|owns?|drives?|watches|reads|"
                    r"likes?|loves?|enjoys?|prefers?|hates?|wants?)\b", re.I)
_TASTE = re.compile(r"^(?:likes?|loves?|enjoys?|prefers?|hates?|wants?)\b", re.I)
ASKS_BEFORE = re.compile(r"\b(?:used to|before|previous(?:ly)?|back then|old (?:job|place|apartment|home|city|address)|formerly|in the past|last (?:job|place|apartment)|did i (?:live|work|drink|play|use))\b", re.I)


def _plain(fact: str) -> str:
    """Without who it's about when that's you. Any other name stays: "Mina lives in Oslo" says nothing about where you live."""
    from constants import HOST
    text = " ".join(str(fact or "").replace("\u2019", "'").split())
    return re.sub(rf"^(?:the user|user|{re.escape(str(getattr(HOST, 'name', '') or 'user'))})(?:'s)?\s+", "", text, flags=re.I).strip(" .")


def _words(text: str) -> set:
    return {w if w.isdigit() else w[:5] for w in re.findall(r"[^\W_]+", str(text).lower().replace("'", "")) if w not in _STOP and (len(w) > 1 or w.isdigit())}


def same(a: str, b: str) -> bool:
    """The same fact in nearly the same words: a number, a name or a "not" that differs makes it another one."""
    a, b = _plain(a), _plain(b)
    x, y = _words(a), _words(b)
    if not x or not y:
        return a.lower() == b.lower()
    if {w for w in x ^ y if w.isdigit()} or bool(re.search(r"\b(?:not|no|never|\w+n't)\b", a, re.I)) != bool(re.search(r"\b(?:not|no|never|\w+n't)\b", b, re.I)):
        return False
    caps = lambda t: {w.lower() for w in re.findall(r"(?<!^)\b[A-Z][\w-]+", t)}     # noqa: E731
    return caps(a) == caps(b) and bool(_OVER.search(a)) == bool(_OVER.search(b)) and len(x & y) / len(x | y) >= 0.8


_SOMEBODY = re.compile(r"^(?!(?:Lives?|Living|Based|Resid\w*|Mov\w*|Relocat\w*|Birthday|Is|Favou?rite|Works?|Working|Got|Started|Now|Has|Recently|Just|Currently)\b)[A-Z][\w-]+(?:'s)?\s+[a-z]")


def _slot(fact: str) -> Optional[Tuple[str, set]]:
    if _VISITING.search(fact) or _SOMEBODY.match(fact):
        return None
    for name, pattern in _SLOTS:
        m = pattern.search(fact)
        if not m or (name == "home" and _NOT_A_HOME.search(m["v"])):
            continue
        value = _words(re.split(r"\b(?:from|with|since|because|for|and|last|this|in \d{4})\b", m["v"])[0])
        if value:
            return (f"favorite {' '.join(sorted(_words(m['k'])))}" if name == "favorite" else name), value
    return None


def replaces(new: str, old: str) -> bool:
    """`new` makes `old` out of date."""
    new, old = _plain(new), _plain(old)
    if not new or not old or _OVER.search(old):
        return False
    a, b = _slot(new), _slot(old)
    if a and b and a[0] == b[0]:
        return not (a[1] <= b[1] or b[1] <= a[1])          # "Portland" and "Portland, Oregon" agree
    m = _OVER.search(new)
    if not m or not _STATE.match(old):
        return False
    what = _words(re.split(r"\b(?:and|but|because|since|to|for|after|last|in favou?r of|any ?more)\b", m["what"])[0])
    verb = {w[:5] for w in ("likes like loves love enjoys enjoy prefers prefer hates hate wants want drinks drink drinking eats eat eating works work working lives live living plays "
                            "play playing uses use using studies study studying smokes smoke smoking goes going takes taking learns learning being job").split()}
    thing = what - verb
    if _TASTE.match(old) and not _TASTE.match(m["what"]):
        return False                                       # you can quit coffee and still like it
    if not thing:                                          # "quit smoking": the verb is all there is
        return bool({w[:4] for w in what} & {w[:4] for w in _words(old.split()[0])})
    return thing <= _words(old)


def current(meta: Optional[Dict[str, Any]]) -> bool:
    return not (meta or {}).get("superseded_by")


def settle(collection, fact: str, user_id: str, new_id: str, now: Optional[datetime.datetime] = None, look: int = 12) -> str:
    """Before `fact` is stored: the id of a memory that already says it (its date is renewed, nothing new to store), or "" after
    marking the ones it replaces. What you wrote yourself in the Memory page is never marked."""
    now_iso = (now or datetime.datetime.now()).isoformat(timespec="seconds")
    total = collection.count()
    if not total:
        return ""
    res = collection.query(query_texts=[fact], n_results=min(look, total), where={"user_id": user_id})
    rows = list(zip((res.get("ids") or [[]])[0], (res.get("documents") or [[]])[0], (res.get("metadatas") or [[]])[0]))
    rows = [(i, d or "", dict(m or {})) for i, d, m in rows if (m or {}).get("type") != "diary" and current(m)]
    twin = next(((i, d, m) for i, d, m in rows if same(fact, d)), None)
    old = [(i, {**m, "superseded_by": twin[0] if twin else new_id, "valid_until": now_iso}) for i, d, m in rows
           if (twin is None or i != twin[0]) and m.get("type") != "manual" and replaces(fact, d)]
    if old:
        collection.update(ids=[i for i, _ in old], metadatas=[m for _, m in old])
    if twin:
        i, _, m = twin
        collection.update(ids=[i], metadatas=[{**m, "timestamp": now_iso, "first_told": m.get("first_told") or m.get("timestamp") or now_iso,
                                               "told": int(m.get("told") or 1) + 1}])
        return i
    return ""


def fitting(hits: List[Any], query: str, k: int, text=lambda h: h["text"], meta=lambda h: h["meta"]) -> List[Any]:
    """The first k hits that still hold, each fact once. Asked about before, the replaced ones count too."""
    before, out = bool(ASKS_BEFORE.search(query or "")), []
    for h in hits:
        if (before or current(meta(h))) and not any(same(text(h), text(o)) for o in out):
            out.append(h)
            if len(out) >= k:
                break
    return out


def mark(meta: Optional[Dict[str, Any]]) -> str:
    """What her notes say after a replaced memory."""
    return "" if current(meta) else " (not true any more)"
