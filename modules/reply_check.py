"""Three things a small local model gets wrong in a long chat, checked in code (v1.10.1).

- It says an earlier answer again, word for word, to a different question.
- It keeps bringing up a subject you asked it to drop ("forget about the cake").
- Asked about your own life ("what did I have for lunch?"), it makes an answer up (`made_up`, with the
  word and number matching of modules/provenance.py).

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
_REPEAT_OK = re.compile(r"\b(?:again|repeat|one more time|come again|pardon|(?<!why did you )(?<!why would you )say that|(?:what|huh)[^.?!]{0,12}(?:did you|you) (?:just )?say|"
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


def _from_each_sentence(text: Any) -> List[List[str]]:
    """The words of an earlier answer from the start of each of its sentences on: a line she said second is said too."""
    parts = re.split(r"(?<=[.!?\u2026])\s+", str(text or ""))
    return [words(" ".join(parts[i:])) for i in range(len(parts))]


def stale(text: str, history: List[Dict[str, Any]], speaker: str = "") -> str:
    """Why the start of this reply can't stand: "repeat" (she already said it, to something else),
    "dropped" (you asked to leave it), or ""."""
    now, before = _last_user(history)
    mine = words(text)
    if len(mine) >= MIN_WORDS and not _REPEAT_OK.search(now) and words(now) not in [words(b) for b in before]:
        for m in list(history or [])[-LOOK_BACK:]:
            if m.get("role") != "assistant" or (m.get("speaker") or "") != (speaker or ""):
                continue
            if any(said[:len(mine)] == mine for said in _from_each_sentence(m.get("content"))):
                return "repeat"
    subject = mentions(text, dropped(history))
    if subject and not mentions(now, [subject]):
        return "dropped"
    return ""


def maybe_repeat(text: str, history: List[Dict[str, Any]], speaker: str = "") -> bool:
    """A short opening ("Yeah, that's your thing.") that an earlier answer of hers also began with, and went on from:
    too short to call a repeat, so the next sentence decides."""
    now, before = _last_user(history)
    mine = words(text)
    if not 2 < len(mine) < MIN_WORDS or _REPEAT_OK.search(now) or words(now) in [words(b) for b in before]:
        return False
    return any(len(said) > len(mine) and said[:len(mine)] == mine
               for m in list(history or [])[-LOOK_BACK:]
               if m.get("role") == "assistant" and (m.get("speaker") or "") == (speaker or "")
               for said in _from_each_sentence(m.get("content")))


_CLAIMS = re.compile(r"\b(?:you(?:'d| had| ate| got| went| were| wore| left| put| took| bought| made| parked| watched| played| drank| grabbed| "
                     r"named| called| drove| cooked| skipped| slept| woke| met| saw| finished| ordered)|your\b[^.?!]{0,30}?\b(?:is|was|are|were))\b", re.I)
_OWNS_UP = re.compile(r"n't\b|\b(?:not|never|no idea|no clue|nobody|dunno|tell me|unless|guess|guessing|beats me|how would|ask|probably|maybe|might|wherever|whatever)\b|\?", re.I)
# only facts she can't have worked out: not "what is my function returning?", "what are my chances?", "what did I do wrong?"
_A_FACT = re.compile(r"\b(?:did i|have i|was i)\b(?! (?:just |even )?(?:do(?:ing)? (?:wrong|to deserve)|say|ask|miss|mess|forget|deserve))|"
                     r"\bmy (?:[a-z']+ ){0,2}(?:name|blood type|birthday|favou?rite|mom|dad|mother|father|sister|brother|dog|cat|address|number|"
                     r"size|password|appointment|flight|grade|rent|car|job|hometown|keys|wallet|phone|allerg(?:y|ies)|exam|meeting|shift)\b", re.I)
_NTH = re.compile(r"\b(\d+)(?:st|nd|rd|th)\b", re.I)
_PLAIN = set("with from that this your yours you're have just some then than they them were what when where which today yesterday "
             "tonight said you'd you've probably maybe like good well really still also into about there here been very same thing name time".split())


_HEDGED = re.compile(r"\b(?:probably|maybe|might|guess|guessing)\b", re.I)
_TAGGED = re.compile(r",?\s*(?:isn't it|right|remember|didn't you|wasn't it|aren't you)\s*[?.!]*\s*$", re.I)
_ASKS_NAME = re.compile(r"\bmy (?:[a-z']+ ){0,2}(?:name|birthday|size|address|number|blood type|hometown|favou?rite|dog|cat|sister|brother|mom|dad)\b", re.I)
_ASKS_WHAT = re.compile(r"\bwhat (?:did i (?:have|eat|drink|watch|buy|wear|play|cook|order|read)|(?:is|was|'s) my|'s my)\b|\bwhat's my\b", re.I)
_LEAD_IN = re.compile(r"^\W*(?:(?:oh|easy|well|hm+|ha|obviously|please|come on|sure|yes|yeah)\b\W*)+", re.I)


def _told(text: str) -> set:
    from modules import provenance
    text = provenance.digits(text)
    out = set(provenance._stems(text)) | set(re.findall(r"\d+", text))
    return out | {w[:3] for w in out if w in provenance._DAYS}       # "Jan 5" for "January 5"


def made_up(text: str, question: str, known: str) -> bool:
    """She states something about your own life and hardly a word of it is in what she was given (known:
    everything this turn's model call holds)."""
    text, known, question = (_NTH.sub(r"\1", str(t or "").replace("\u2019", "'")) for t in (_TAG.sub(" ", str(text or "")), known, question))
    if not _A_FACT.search(question):
        return False
    from modules import provenance
    text = _TAGGED.sub(".", _LEAD_IN.sub("", text))
    claim = _CLAIMS.search(text)
    if not claim:                                   # "Ramen, with a soft egg." and "It's Alexander." answer it just as flatly
        if not (_ASKS_WHAT.search(question) and re.match(r"(?:it's|it was|that's|that was) [\w' ]+[.!,]|[A-Z][\w' -]{2,30}(?:, [^.!?]{2,30})?[.!]", text)):
            return False
        if re.match(r"(?:it's|it was|that's|that was) (?:a |an |the |so |too |very |really |not |up |in |on |at )", text, re.I) or len(words(text)) > 12:
            return False
    start = claim.start() if claim else 0
    hedge = _HEDGED.search(text)
    if re.search(r"\byour guess\b|\bnothing you\b", text, re.I) or _OWNS_UP.search(_HEDGED.sub(" ", text)) or hedge and (hedge.start() < start or re.search(r"i guess", text, re.I)):
        return False
    said = next((x for x in re.split(r"(?<!\d)[,;.!]\s|[;!]\s", text[start:].strip()) if len(words(x)) > (1 if claim else 0)), "")
    asked, told = _told(question), _told(known)
    names = {"call", "name"} if _ASKS_NAME.search(question) else set()
    said = [w for w in provenance._stems(provenance.digits(said)) if w not in _PLAIN and w not in asked and w not in names and not w.endswith("ly")]
    starts = {w[:4] for w in told if len(w) > 4}                             # "visit" for "visiting"
    return bool(said) and 3 * sum(w in told or len(w) > 4 and w[:4] in starts for w in said) < len(said)


_DENIES = re.compile(r"\byou (?:didn't|did not|never|haven't|hadn't)\s+([^,.;:!?]{6,80})", re.I)


def told(messages: List[Dict[str, Any]], host: str, speaker: str = ""):
    """What an answer may rest on: everything this turn's model call holds (for `untrue`)."""
    from modules import provenance
    who = {"user": "host", "assistant": speaker or "lumi"}
    return provenance.evidence([(who.get(m.get("role"), "notes"), m["content"]) for m in messages
                                if isinstance(m.get("content"), str)], host=host)


def untrue(text: str, given, asked: str = "", speaker: str = "") -> bool:
    """She tells you something you did, or a past you two share, that nothing she was given says ("last time you
    sneaked in a candy bar"). Jokes, guesses, what-ifs and stories you asked for pass (modules/provenance.py)."""
    from modules import provenance
    for m in _DENIES.finditer(str(text or "").replace("\u2019", "'")):          # "You didn't study for two weeks": you just said you did
        denied = {w for w in provenance._stems(m.group(1)) if w not in _PLAIN}
        if len(denied) >= 2 and any(u.source == "host" and denied <= u.stems and any("host" in x.who and x.verb in denied and not x.no for x in u.acts) for u in given.units):
            return True
    v = provenance.judge(_TAG.sub(" ", str(text or "")), given, speaker=speaker or "lumi", context={"asked": asked, "to": "host"})
    return not v.ok and v.about in ("host", "both")


RECALL = re.compile(r"\b(?:what|when|where|which|who)\b[^.?!]{0,30}?\b(?:did|have) i (?:ever )?(?:tell|told|say|said|mention|mentioned)\b"
                    r"|\b(?:do|can|don't) you (?:\w+ )?(?:still )?remember (?:(?:what|when|where|who|how|the \w+|the \w+ \w+) (?:we|i|my|our)|our|my)\b"
                    r"|\bremember (?:when|that time|the time|that \w+(?: \w+)?) (?:when )?(?:we|i|you)\b|\bdidn't i (?:already )?(?:tell|say|mention)\b", re.I)
# "I told you I hate tea", "thanks for helping me pick it": you say she heard, said or did something.
CLAIM = re.compile(r"\bi (?:already )?told (?:you|both of you)\b|\byou (?:both |two |guys |even |once |just |really |always )?(?:said|told|promised|swore|helped|gave|made|picked|"
                   r"suggested|recommended|agreed|admitted|called|warned|taught|showed|sent|wrote|sang|lied|forgot)\b"
                   r"|\bthanks?(?: you)?(?: so much| again| both)* for (?:\w+ ){0,2}(?:help|tell|remind|suggest|recommend|warn|teach|show|send|watch|play|stay|sing|pick|cheer|listen)\w*"
                   r"|\b(?:when|after|since|like) (?:we|you and i|the three of us)\b|\bour (?:last|first|trip|bet|deal|plan|movie|game|date|fight|talk)\b"
                   r"|\bwe (?:watched|went|played|agreed|talked about|made|had|did|visited|promised|decided)\b", re.I)
CLAIM_ONE = re.compile(r"\byou(?:'re| are| were)(?: both| two)? the ones? (?:who|that)\b", re.I)
# "What's the meanest thing Lumi ever did to you?", "what did you two do yesterday?": a past the two of them share.
SISTERS = re.compile(r"\b(?:you (?:and|&) (?:lumi|lux)|(?:lumi|lux) and you|you (?:two|both|guys)|(?:lumi|lux|your sister|she) (?:ever|once)|each other|(?:did|has|have) (?:lumi|lux|your sister))\b", re.I)
_PAST = re.compile(r"\b(?:ever|did|yesterday|last (?:night|week|month|year|time)|first (?:time|met|meet)|used to|when you were|have you (?:two|both)|(?:has|have) (?:lumi|lux))\b", re.I)
CHECKS = re.compile(r"\b(?:did|was|am|do|have) i (?:really|actually)\b|\bis (?:that|it) (?:true|right)\b", re.I)
OWN_LIFE = re.compile(r"\b(?:what|where|when|which|who|whose|how (?:many|old|long|much|often))\b[^.?!]{0,40}?\b(?:my|do i|did i|have i|am i|was i|i've)\b"
                      r"|\bhow(?:'s| is| are| was)\s+(?:my\s+\w+|[A-Z]\w+)\s+(?:\w+\s+)?(?:doing|feeling|getting|liking|holding|today|now|these|at|with)\b")
_ADVICE = re.compile(r"\b(?:should i|can i|could i|do i (?:need|have to|get|make|start|stop|fix|tell|deal|do|even)|am i supposed|would i|should my|my (?:best |next )+(?:move|step|line|turn|play|question))\b", re.I)
SAID_BY = re.compile(r"^\W*(?:(?:but|and|so|hey|lux|lumi)\W+)*(?:lumi|lux|she|your sister) (?:just )?(?:says?|said|told|claims?|thinks)\b", re.I)
_BEFORE = re.compile(r"\b(?:yesterday|last \w+|the other (?:day|night|week)|ago|back then|this morning|earlier today|before|that time|once|on \w+day)\b", re.I)
_YES = re.compile(r"(?:oh|yes|yeah|yep|of course|sure|obviously|how could i forget|i (?:do|remember)|\W)+$", re.I)
_RECITES = re.compile(r"\b(?:you (?:said|told|mentioned|called|once|always|were|had|wanted|made|picked)|we|it was|(?:that|the) one|that was|she|he|they)\b"
                      r"|\b(?:you|she|he|they|we)'(?:d|re|s)\b", re.I)
_KIN = {"grandma": "grandmother", "granny": "grandmother", "nana": "grandmother", "grandpa": "grandfather", "mom": "mother", "mum": "mother",
        "dad": "father", "sis": "sister", "bro": "brother", "film": "movie", "kitty": "cat", "puppy": "dog",
        # moving somewhere answers "where do I live?", a new job "where do I work?"
        "mov": "liv", "job": "work", "born": "birthday"}

_YOU_SAID = re.compile(r"\byou(?:'ve| have| once| just| already)? (?:said|told|mentioned|called)\b", re.I)


_ASKING = ("want", "thank", "help", "everyone", "love", "remember", "tell", "told", "mention", "first", "last", "ever", "we", "our", "did", "say", "watch", "forget", "recall", "call", "2", "go")


def asked_words(text: str) -> set:
    """The words that say what a question about her memory is about: "Do you remember our movie night?" -> movie, night."""
    from modules import provenance
    return {_KIN.get(w, w) for w in provenance._stems(str(text or "").replace("\u2019", "'")) if w not in _PLAIN and w not in _ASKING}


def claims(asked: str) -> bool:
    """You take it for granted that she said, heard or did something."""
    asked = str(asked or "").replace("\u2019", "'")
    return bool(CLAIM.search(asked) or CLAIM_ONE.search(asked))


def sisters_past(asked: str) -> bool:
    """You ask what the two of them did, said or went through together."""
    asked = str(asked or "").replace("\u2019", "'")
    return "?" in asked and bool(SISTERS.search(asked) and _PAST.search(asked))


def own_life(asked: str) -> bool:
    """You ask about your own life, or somebody in it: "Where do I live?", "How's Dana doing?"."""
    asked = str(asked or "").replace("\u2019", "'").strip()
    asked = re.sub(r"\bI\b", "i", asked[:1].lower() + asked[1:])         # a capital letter means a name here
    return "?" in asked and bool(OWN_LIFE.search(asked)) and not _ADVICE.search(asked)


def names_in(text: str) -> set:
    """Names of other people in it: capitalised words that don't start a sentence."""
    return {m.group(1).lower() for m in re.finditer(r"(?<=[a-z,;:'\u2019] )([A-Z][a-z]{2,})\b(?!['\u2019](?:ll|ve|d|m)\b)", str(text or ""))} - \
        {"lumi", "lux", *"monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september "
                        "october november december christmas english french spanish german japanese".split()}


def before(asked: str) -> bool:
    """And you mean some other time, not this chat."""
    return bool(_BEFORE.search(str(asked or "")))


def blank(asked: str, given) -> bool:
    """Known before she answers: nothing she was given has even one word of what you're asking about.
    What the sisters said is no evidence, and neither is the question."""
    from modules import provenance
    about = asked_words(asked)
    question = frozenset(provenance._stems(asked.replace("\u2019", "'"))) | {given.host.lower(), "lumi", "lux"} | frozenset(provenance._stems(_NEVER_TOLD))
    return bool(about) and not any(about & {_KIN.get(w, w) for w in u.stems} for u in given.units
                                   if u.source not in ("lumi", "lux") and not u.stems <= question)


def nothing_told(text: str, given, asked: str) -> bool:
    """You ask what you told her, or whether she remembers something of yours, nothing she was given is about it, and
    she answers as if she knew ("You said she'd rather die than admit she's lonely"). Owning up, asking and guessing pass."""
    from modules import provenance
    asked = str(asked or "").replace("\u2019", "'")
    if not RECALL.search(asked):
        return False
    def stems(found):
        return {_KIN.get(w, w) for w in found}
    mine = frozenset(provenance._stems(asked))
    about = stems(w for w in mine if w not in _PLAIN and w not in ("remember", "tell", "told", "mention", "first", "last", "ever", "we", "our", "did", "say", "watch"))
    question = mine | {given.host.lower(), "lumi", "lux"} | frozenset(provenance._stems(_NEVER_TOLD))          # it's in the messages too: "(Sam, to you:) Lumi, what did I ..."
    if not about or any(about <= stems(u.stems) for u in given.units if u.source not in ("lumi", "lux") and not u.stems <= question):
        return False
    text = _TAG.sub(" ", str(text or "")).replace("\u2019", "'").strip()
    new = {w for w in stems(provenance._stems(text)) if w not in _PLAIN} - stems(question)
    if new and any(new <= stems(u.stems) for u in given.units if u.source not in ("lumi", "lux") and not u.stems <= question):
        return False                                # what she adds is what you told her: "the cello"
    said = _YOU_SAID.search(text)                   # "You told me not to mention her": that "not" owns up to nothing
    if said and re.match(r"\W*(?:me )?nothing\b", text[said.end():], re.I):
        return False
    if said and not _OWNS_UP.search(text[:said.end()]) and "?" not in text:
        return True
    return bool(text) and not _OWNS_UP.search(text) and bool(_YES.match(text) or _RECITES.search(text))


_NEVER_TOLD = "(I never told you this, so you can't know. No guesses.)"
DONT_KNOW = {"lumi": "I don't remember that. I don't think you ever told me.", "lux": "No idea, you never told me that. So tell me now!"}

ASK = {
    "made_up": ("{host} never told you that: it's nowhere in your memories or this conversation. Say in your own way that you "
                "don't know, and name nothing you'd only be guessing at."),
    "untrue": ("{host} never told you that, and nothing you were given says it happened. Answer what {host} said just now. Take "
               "{host}'s word for what they did, and don't bring up a past the two of you didn't have."),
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
            kept[at] = {**kept[at], "content": f"{kept[at]['content']} {_NEVER_TOLD}"}
    return kept + [{"role": "system", "content": ASK[why].format(host=host)}]
