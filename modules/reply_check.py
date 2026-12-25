"""Three things a small local model gets wrong in a long chat, checked in code (v1.10.1).

- It says an earlier answer again, word for word, to a different question.
- It keeps bringing up a subject you asked it to drop ("forget about the cake").
- Asked about your own life ("what did I have for lunch?"), it makes an answer up (`made_up`).

`stale(text, history)` reads the start of a reply before anything is shown or spoken and says why
it can't stand ("repeat" or "dropped"); the prompter then asks once more (`_SpokenStream`,
`ask_again`). `readable(history)` is the conversation as the model gets to read it: without their
own lines about a subject you dropped and without her word-for-word repeats, because a small model
writes again what it sees. For the same reason no prompt names the dropped subject: told "don't
mention the cake", it mentioned the cake more often. Everything is read from the history itself, so
there is no state to go stale and no model call. The chat you see is never changed.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

LOOK_BACK = 30                 # messages
YOURS_BACK = 15                # of your own messages: how long a closed subject is remembered
MIN_WORDS = 6                  # "Good morning!" and "Yes, it is." may come back

_TAG = re.compile(r"\[[^\]]*\]")
_REPEAT_OK = re.compile(r"\b(?:again|repeat|one more time|come again|pardon|say that|(?:what|huh)[^.?!]{0,12}(?:did you|you) (?:just )?say|"
                        r"what was that|didn'?t (?:hear|catch))\b", re.I)
# "forget about the cake", "stop talking about work", "enough about my sleep", "let's not fight over cake",
# the words after it are the subject. "Other than the cake" keeps a closed one closed but closes nothing itself.
_DROP = re.compile(
    r"(?<!n't )(?<!not )(?<!never )(?<!always )(?<!i )(?<!we )(?<!they )(?<!did you )(?<!do you )(?<!if you )(?<!when you )(?<!to )(?<!'ll )(?<!will )(?<!might )\b(?:forget(?: about)?|(?:stop|quit|no more|enough)(?: with)?(?: (?:talk(?:ing)?|go(?:ing)? on|argu(?:ing|e)|fight(?:ing)?|"
    r"jok(?:ing|es)|ask(?:ing)?|bring(?:ing)? up))?(?: (?:about|over|of))|(?:stop|quit) (?:bringing up|mentioning)|"
    r"(?:let'?s|please|can we|could we|do) ?(?:not|don'?t)(?: try to)? (?:talk|argue|fight|joke|go on) (?:about|over)|"
    r"(?:don'?t|do not) (?:talk about|bring up|mention)|drop the(?: whole)?)\s+"
    r"(?:(?:the|that|this|your|my|our|all|whole|any)\s+)*([a-z][a-z' -]{1,60})", re.I)
_BESIDES = re.compile(r"\b(?:other than|besides|apart from|except(?: for)?)\s+(?:the|that|this|your|my|our)?\s*([a-z][a-z']+)", re.I)
_CUT = re.compile(r"\b(?:and|but|or|it|so|because|now|then|please|for|instead|thing|things|stuff|business|topic|subject|anymore|"
                  r"any more|already|again|okay|ok|guys|lumi|lux|how|what|when|who|why|is|are|was|if|to|in|on|at|with)\b", re.I)
_SMALL = set("the a an that this it me you him her them us we i my your our their about everything anything nothing "
             "something all one ones lot what".split())


def words(text: Any) -> List[str]:
    return re.findall(r"[a-z0-9']+", _TAG.sub(" ", str(text or "")).lower().replace("\u2019", "'"))


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _subject(text: str) -> List[str]:
    out: List[str] = []
    for m in _DROP.finditer(str(text or "").replace("\u2019", "'")):
        phrase = _CUT.split(m.group(1), 1)[0]
        out += [_stem(w) for w in words(phrase)[:3] if w not in _SMALL and len(w) > 2]
    return out


def dropped(history: List[Dict[str, Any]]) -> List[str]:
    """The subjects you asked them to drop, until you bring one up yourself. Counted in your messages:
    the two of them can say thirty lines in five minutes."""
    out: List[str] = []
    yours = [m for m in list(history or []) if m.get("role") == "user" and isinstance(m.get("content"), str)]
    for m in yours[-YOURS_BACK:]:
        now = _subject(m["content"])
        now += [w for w in (_stem(x.lower()) for x in _BESIDES.findall(m["content"])) if w in out and w not in now]
        said = {_stem(w) for w in words(m["content"])}
        out = [w for w in out if w in now or w not in said] + [w for w in now if w not in out]
    return out[-4:]


def mentions(text: str, subjects: List[str]) -> str:
    """The dropped subject this text brings up, or ""."""
    said = {_stem(w) for w in words(text)}
    return next((s for s in subjects if s in said), "")


def readable(history: List[Dict[str, Any]], subjects: List[str] = None) -> List[Dict[str, Any]]:
    """The messages the model reads. The same list when there is nothing to leave out. subjects: what is
    closed, when the messages given are only the end of the chat."""
    msgs = list(history or [])
    seen, out = set(), []
    subjects = dropped(msgs) if subjects is None else subjects
    for m in msgs:
        if m.get("role") == "assistant" and isinstance(m.get("content"), str):
            said = words(m["content"])
            key = (m.get("speaker") or "", tuple(said))
            if (subjects and mentions(m["content"], subjects)) or (len(said) >= MIN_WORDS and key in seen):
                continue
            seen.add(key)
        out.append(m)
    return out if len(out) < len(msgs) else history


def _last_user(history) -> Tuple[str, List[str]]:
    mine = [str(m.get("content") or "") for m in list(history or [])[-LOOK_BACK:] if m.get("role") == "user"]
    return (mine[-1], mine[:-1]) if mine else ("", [])


def stale(text: str, history: List[Dict[str, Any]], speaker: str = "") -> str:
    """Why the start of this reply can't stand: "repeat" (she already said it, to something else),
    "dropped" (you asked to leave it), or ""."""
    now, before = _last_user(history)
    mine = words(text)
    if len(mine) >= MIN_WORDS and not _REPEAT_OK.search(now) and words(now) not in [words(b) for b in before]:
        for m in list(history or [])[-LOOK_BACK:]:
            if m.get("role") != "assistant" or (m.get("speaker") or "") != (speaker or ""):
                continue
            if words(m.get("content"))[:len(mine)] == mine:
                return "repeat"
    subject = mentions(text, dropped(history))
    if subject and not mentions(now, [subject]):
        return "dropped"
    return ""


_CLAIMS = re.compile(r"\b(?:you(?:'d| had| ate| got| went| were| wore| left| put| took| bought| made| parked| watched| played| drank| grabbed| "
                     r"skipped| slept| woke| met| saw| finished| ordered)|your\b[^.?!]{0,30}?\b(?:is|was|are|were))\b", re.I)
_OWNS_UP = re.compile(r"n't\b|\b(?:not|never|no idea|no clue|nobody|dunno|tell me|unless|guess|guessing|beats me|how would|ask|probably|maybe|might|wherever|whatever)\b|\?", re.I)
# only facts she can't have worked out: not "what is my function returning?", "what are my chances?", "what did I do wrong?"
_A_FACT = re.compile(r"\b(?:did i|have i|was i)\b(?! (?:just |even )?(?:do(?:ing)? (?:wrong|to deserve)|say|ask|miss|mess|forget|deserve))|"
                     r"\bmy (?:[a-z']+ ){0,2}(?:name|blood type|birthday|favou?rite|mom|dad|mother|father|sister|brother|dog|cat|address|number|"
                     r"size|password|appointment|flight|grade|rent|car|job|hometown|keys|wallet|phone|allerg(?:y|ies)|exam|meeting|shift)\b", re.I)
_NTH = re.compile(r"\b(\d+)(?:st|nd|rd|th)\b", re.I)
_PLAIN = set("with from that this your yours you're have just some then than they them were what when where which today yesterday "
             "tonight said you'd you've probably maybe like good well really still also into about there here been very same thing name time".split())


def made_up(text: str, question: str, known: str) -> bool:
    """She states something about your own life and hardly a word of it is in what she was given (known:
    everything this turn's model call holds)."""
    text, known = (_NTH.sub(r"\1", str(t or "").replace("\u2019", "'")) for t in (_TAG.sub(" ", str(text or "")), known))
    if not _CLAIMS.search(text) or _OWNS_UP.search(text) or not _A_FACT.search(question):
        return False
    asked, told = {_stem(w) for w in words(question)}, {_stem(w) for w in words(known)}
    said = [w for w in (_stem(x) for x in words(re.split(r"[,;.!]\s", text.strip())[0])) if (len(w) > 3 or w.isdigit()) and w not in _PLAIN and w not in asked]
    starts = {w[:4] for w in told if len(w) > 4}                             # "visit" for "visiting"
    return bool(said) and 3 * sum(w in told or len(w) > 4 and w[:4] in starts for w in said) < len(said)


ASK = {
    "made_up": ("{host} never told you that: it's nowhere in your memories or this conversation. Say in your own way that you "
                "don't know, and name nothing you'd only be guessing at."),
    "repeat": ("You already gave that exact answer to an earlier message. Answer what {host} said just now, "
               "in new words."),
    "dropped": "That subject is closed. Answer what {host} said just now with something else entirely.",
}


def ask_again(messages: List[Dict[str, Any]], why: str, draft: str, host: str) -> List[Dict[str, Any]]:
    """The same request with a note, and without the earlier copies of the line: a small model that
    still sees it writes it again."""
    start = words(draft)[:MIN_WORDS]
    kept = [m for m in messages if not (m.get("role") == "assistant" and len(start) >= MIN_WORDS
                                        and words(m.get("content"))[:len(start)] == start)]
    if why == "made_up":                  # said in the question itself: as a note alone she made up another answer
        at = next((i for i in range(len(kept) - 1, -1, -1) if kept[i].get("role") == "user"), None)
        if at is not None and isinstance(kept[at].get("content"), str):
            kept[at] = {**kept[at], "content": f"{kept[at]['content']} (I never told you this, so you can't know. No guesses.)"}
    return kept + [{"role": "system", "content": ASK[why].format(host=host)}]
