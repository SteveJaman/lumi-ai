"""Where a claim in one of her lines comes from (v1.10.1). No model call, no state, about 0.2 ms a line.

A small local model fills a quiet moment with a past that never was: "remember when we waited for the last
firework?". Jokes, stories, what-ifs and moods are hers to make up; a concrete past, habit or personal fact of
her sister, of you or of herself is not. `judge` reads a line clause by clause, finds the claims, and looks each
one up in what she was given:

    ev = provenance.evidence([("notes", memory_block), ("persona:lux", lore), ("event", what_is_happening),
                              ("host", "my coffee went cold"), ("lumi", "Lava again."), ...], host="Sam")
    v = provenance.judge(line, ev, speaker="lux", context={"asked": last_user_message, "to": "sister"})
    if v.kind == "unsupported": ask again with v.soften_hint

A claim counts as supported only when the same person did it: "you hid my headphones" is not backed by a memory
of her hiding yours. Numbers, weekdays and "never" have to agree too. It reads words, not meaning: a figure of
speech with a past verb ("you traded logic for volume") can look like a claim, and a vague one can slip by.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Tuple

SISTERS = ("lumi", "lux")
ENOUGH = 0.6                       # this share of what is claimed has to be in one sentence she was given

HINTS = {
    "verified": "",
    "observation": "",
    "fiction": "",
    "joke": "",
    "opinion": "",
    "unsupported": ("Nothing you were given says that happened or is true. Say it again without telling anyone's past, habits or "
                    "personal facts: give your opinion, tease what was just said, or make it openly a what-if."),
}


class Verdict(NamedTuple):
    kind: str                      # verified | observation | fiction | joke | opinion | unsupported
    reason: str = ""
    span: str = ""                 # the clause that decided it
    about: str = ""                # unsupported: "lumi", "lux", "host", "both" or "someone"

    @property
    def soften_hint(self) -> str:
        return HINTS[self.kind]

    @property
    def ok(self) -> bool:
        return self.kind != "unsupported"


# ---- words ----
_TAG = re.compile(r"\[[^\]]*\]|<[^>]*>|[*_\"\u201c\u201d]")
_IRREGULAR = {
    "ate": "eat", "eaten": "eat", "bought": "buy", "broke": "break", "broken": "break", "brought": "bring", "built": "build",
    "burnt": "burn", "came": "come", "caught": "catch", "chose": "choose", "cried": "cry", "did": "do", "dug": "dig", "drank": "drink",
    "drew": "draw", "drove": "drive", "fed": "feed", "fell": "fall", "fallen": "fall", "felt": "feel", "flew": "fly", "forgot": "forget",
    "forgotten": "forget", "fought": "fight", "found": "find", "froze": "freeze", "gave": "give", "got": "get", "gotten": "get", "grew": "grow",
    "had": "have", "heard": "hear", "held": "hold", "hid": "hide", "hidden": "hide", "kept": "keep", "knew": "know", "laid": "lay",
    "left": "leave", "lent": "lend", "lied": "lie", "lost": "lose", "made": "make", "meant": "mean", "met": "meet", "paid": "pay",
    "ran": "run", "rode": "ride", "sang": "sing", "sat": "sit", "saw": "see", "seen": "see", "sent": "send", "slept": "sleep",
    "sold": "sell", "snuck": "sneak", "spent": "spend", "spoke": "speak", "stole": "steal", "stolen": "steal", "stood": "stand",
    "stuck": "stick", "swam": "swim", "swore": "swear", "taught": "teach", "threw": "throw", "thrown": "throw", "told": "tell", "took": "take",
    "taken": "take", "thought": "think", "tore": "tear", "went": "go", "gone": "go", "woke": "wake", "won": "win", "wore": "wear",
    "wrote": "write", "written": "write", "said": "say", "died": "die", "began": "begin", "became": "become", "bit": "bite", "blew": "blow",
    "hung": "hang", "led": "lead", "rang": "ring", "shot": "shoot", "shook": "shake", "sank": "sink", "tried": "try", "understood": "understand"}
_SAME = {"stash": "hide", "bury": "hide", "love": "like", "enjoy": "like", "like": "like", "adore": "like", "hate": "dislike", "dislike": "dislike",
         "defeat": "beat", "name": "call", "sob": "cry", "purchase": "buy", "scream": "yell", "movie": "film", "twice": "2", "thrice": "3",
         "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10", "claw": "claw",
         "clock": "timer", "grey": "gray", "sis": "sister", "argument": "argue", "present": "gift", "silent": "quiet"}
_NOT_PAST = set("need feed seed speed indeed bed red breed bleed hundred sacred naked wicked shed exceed succeed proceed weed deed reed greed "
                "embed".split())
_SAME_FORM = "put let cut hit read set quit shut hurt beat spread come run".split()    # present and past look alike
_DAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "january", "february", "march", "april", "june",
         "july", "august", "september", "october", "november", "december"}
# words that carry no claim of their own
_SMALL = set("""a an the and or but so to of in on at for with is are was were be been being it its i me my mine myself you your yours
yourself we us our ours they them their he him his she her hers this that these those there here what how why who whom whose which not no nor
never don't doesn't didn't isn't aren't wasn't weren't won't can't couldn't wouldn't shouldn't haven't hasn't hadn't do does did done just like
really very too all any some can will would could should have has had having get got go going oh ok okay yeah well um uh if as than then about
from out up down off over under into onto one ones thing things stuff when where while because even still more most much many know think say
said want make made let now always maybe right big little actually only own after before again ago back around through until since way
time times last once ever every each other another something nothing anything everything someone anyone everyone nobody everybody whole
half kind sort bit lot lots away together without enough same such already almost also first finally honestly basically literally apparently
second seconds minute minutes moment day days seriously remember remembered ya née-née nee-nee sis tell told ask asked mean both either whatever anyway yet though though's i'm i've i'd
i'll you're you've you'd you'll we're we've we'd we'll it's that's there's here's they're they've what's let's she's he's who's lumi lux obviously today
""".split())
# what they talk about when they talk about the talk itself
_TALK = set("""point word words line sentence joke metaphor mood comeback question answer argument side topic subject mind idea opinion part sound
voice reason sense mistake move look job deal bait win win round weird worse better good bad easy hard fun fair wrong true sad funny loud quiet
start mess end ending effort chance credit call thought feeling plan rule fault hype vibe tone plot expect surprise admit prove attention
regret silence dream hope player look looking listening fact shade bus brag whole charm patience respect trust hell nerve nice interesting comfortable talking listening talk listen laugh agree disagree pretend try annoying dramatic serious great perfect real shiny
""".split())
_TOKEN = re.compile(r"\d+(?:[.,:]\d+)*|[a-z\u00e0-\u00ff0-9]+(?:'[a-z]+)?(?:-[a-z\u00e0-\u00ff]+)*")


def _clean(text: Any) -> str:
    return " ".join(_TAG.sub(" ", str(text or "").replace("\u2019", "'")).split())


@lru_cache(maxsize=4096)
def _stem(word: str) -> str:
    word = word[:-2] if word.endswith("'s") else word
    word = _IRREGULAR.get(word, word)
    if word in _SAME:
        return _SAME[word]
    if len(word) > 4:
        for tail, put in (("ies", "y"), ("ied", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
            if word.endswith(tail) and not word.endswith("ss") and len(word) - len(tail) > 2:
                word = word[:-len(tail)] + put
                break
        if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "sl":
            word = word[:-1]                                     # "grabbed", "stopped"
    elif len(word) == 4 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    word = word[:-1] if len(word) > 3 and word.endswith("e") else word
    return _SAME.get(word) or _SAME.get(word + "e") or word


def _stems(text: str) -> List[str]:
    return [_stem(w) for w in _TOKEN.findall(text.lower()) if w not in _SMALL and (len(w) > 2 or w.isdigit())]


_UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                     "seventeen eighteen nineteen".split())}
_UNITS.update({"first": 1, "second": 2, "third": 3, "fifth": 5, "eighth": 8, "ninth": 9, "twelfth": 12, "twentieth": 20, "thirtieth": 30})
_UNITS.update({w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())})
_NUMBER = re.compile(r"\b(?:(?:" + "|".join(sorted(_UNITS, key=len, reverse=True)) + r"|\w+teenth|hundred|thousand)(?:[\s-]+(?:and\s+)?|\b))+", re.I)


def digits(text: str) -> str:
    """Number words as digits: "nine hundred fifty" is 950, "twelfth" is 12, "$950.00" is 950."""
    def one(m):
        total = part = 0
        for w in re.findall(r"[a-z]+", m[0].lower()):
            w = w[:-2] if w.endswith("teenth") else w
            if w == "hundred":
                part = max(part, 1) * 100
            elif w == "thousand":
                total, part = total + max(part, 1) * 1000, 0
            else:
                part += _UNITS.get(w, 0)
        return f"{total + part} "
    text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", r"\1", _NUMBER.sub(one, text), flags=re.I)
    return re.sub(r"(?<=\d)\.00\b", "", re.sub(r"(?<=\d),(?=\d{3}\b)", "", text))


def _concrete(stems: Iterable[str]) -> List[str]:
    return [s for s in stems if s not in _TALK_STEMS and (s in _PLACES or not s.endswith(("ly", "ment", "tion", "ness", "ity", "ism")))]


_PLACES = set("basement apartment station vacation city document instrument university reservation".split())     # not abstract, whatever the ending
_TALK_STEMS = {_stem(w) for w in _TALK} | _TALK
_SENTENCE = re.compile(r"(?<=[.!?\u2026])(?<![ap]\.m\.)\s+", re.I)
_CLAUSE = re.compile(r"\s*[,;:\u2014]\s*|\s+-\s+|\s+(?:but|because|while|so|until|unless|though|although|except|which)\s+"
                     r"|\s+and\s+(?=\w+s (?:it|that|me|you)\b)"
                     r"|\s+and\s+(?=(?:i|you|we|she|he|they|it|nobody|everyone)\b)", re.I)

# ---- who did what ----
_ADV = r"(?:(?:once|even|still|also|both|always|never|just|finally|really|actually|literally|already|almost|totally|clearly|secretly|" \
       r"accidentally|only|then|first|ever|(?!probably|possibly)\w+ly)\s+)*"
_PAST = (r"(?:" + "|".join(sorted((w for w in _IRREGULAR if w not in ("eaten", "broken", "fallen", "forgotten", "gotten", "hidden", "seen", "stolen",
                                                                    "thrown", "taken", "gone", "written")), key=len, reverse=True))
         + r"|\w{2,}ed)")
_KIN = (r"(?:(?:my|our|your)\s+(?:old\s+|first\s+)?(?:mom|mum|mother|dad|father|parents|grandmother|grandma|grandpa|grandfather|uncle|aunt|"
        r"cousin|teacher|boss|roommate|neighbou?r|classmate|ex|friend)(?: (?:at|from|in) (?:the |my )?\w+)?|mom|mum|dad|grandma|grandpa|"
        r"(?:my|your|our) (?:parents|family|cat|dog)|i kn[eo]w (?:someone|a \w+) who)")
# softer verbs: only a claim with more to it than the talk they're in
_SOFT = set("""think know mean want feel figur wish hop assum expect lik need notic guess agre laugh miss try chang start stop win get mak have do say
ask call tell keep go see hear giv tak com lov hat decid realiz pick find deserv prov interrupt look seem turn finish manag forget learn
bor scar annoy insult confus lose beat put let bet set hit cut run read play us stay liv rememb point sound complain murder forgiv leav admit claim judg wait ruin help prefer blink surviv attach prov deserv earn""".split())
_SOFT |= {_stem(w) for w in _SOFT}
_MIND = {_stem(w) for w in "think know mean want feel figure wish hope assume expect guess realize decide".split()}
_SAY = {"say", "tell", "promis", "swear", "admit", "claim", "call", "ask", "beg", "warn", "agre"}
_SCENE = re.compile(
    r"\b(?:remember (?:when|that|the|last|how|our|your|my)|for (?:a|\w+) (?:years?|months?|summers?|weeks?)|(?:that|the) (?:one )?(?:time|night|day|summer|winter|weekend)\b(?=[^.?!]*\b(?:you|we|i)\b)|"
    r"last (?:night|week|weekend|month|year|summer|winter|spring|fall|autumn|christmas|halloween|thanksgiving|monday|tuesday|wednesday|"
    r"thursday|friday|saturday|sunday|time (?:you|we))|the other (?:day|night|week)|yesterday|back when|back in|(?:years|months|weeks|days|ages) ago|"
    r"when we (?:\w+ly )?\w+ed|when (?:we|you|i|they) (?:\w+ly )?(?:were|was|got|went|had|fell|lived|shared|first|used)|(?:in|on|at|after|before) (?:the |a |my |your |our )?"
    r"(?:\w+ grade|high school|school|college|graduation|childhood|wedding|christmas|halloween|recital)|used to|at first|did i ever tell)\b", re.I)
_REMEMBER = re.compile(r"\bremember (?:when|that|the|last|how|our|your)\b|\bthat time (?:you|we|i)\b|\blast time (?:you|we)\b|\bstill thinking about (?:that|the) \w+ (?:you|we)\b", re.I)
_NOW = re.compile(r"\b(?:just|finally|already|right now|so far)\b", re.I)
_BLOCK = re.compile(r"(?:\b(?:would|could|should|might|may|must|will|can|did|do|does|to|cannot|as if|as though|get|getting|be|being)|n't)\s*(?:\w+ly\s+)?$", re.I)

# ---- framing ----
_ASKED_PLAY = re.compile(r"\b(?:(?:tell|give|read|write|spin|make up|invent)\b[^.?!]{0,30}\b(?:story|tale|fairy ?tale|poem|legend|scene|mystery|"
                         r"adventure|joke)|make (?:something|one|it) up|bedtime story|role-?play|pretend|imagine|what if|"
                         r"let'?s (?:play|be) (?!minecraft|chess|steam|cards|music|some|a song|the|that|it\b|this|again)\w+)\b", re.I)
_PLAY = re.compile(r"\b(?:once upon a time\b|(?<!i )(?:imagine|suppose|supposing)\b|picture (?:this|it|me|you|us)\b|what if\b|pretend (?:i|you|we|that)\b|"
                   r"let'?s say\b|hypothetically\b|"
                   r"in (?:my|a|the|your|this|that) (?:\w+ )?(?:dreams?|story|movie|film|novel|version|play|sequel|timeline)\b(?! (?:theater|theatre))|"
                   r"in (?:another|a parallel|some other) (?:universe|life|world|timeline)|i dream(?:ed|t) )|^\W*say (?:you|i|we)\b", re.I)
_IF = re.compile(r"\b(?:if|unless|whether|suppose|as if|as though|until|once|as soon as|the day|whoever|anyone who)\b", re.I)
_IF_NOT = re.compile(r"\bif (i|you|we|they|she|he|{host}) (?:hadn't|didn't) (?:\w+ly |just |even )*(\w+)([^,.?!]*)", re.I)
_HABIT = re.compile(r"\b(?:every (?:time|night|morning|weekend)|at (?:\w+ )?(?:a\.m\.?|am|p\.m\.?|pm|midnight)|at \w+ (?:in the morning|at night)|"
                    r"from \w+ (?:years|months|weeks) ago)(?!\w)", re.I)
_MORE = re.compile(r"^\s*(?:\w+ ){0,3}(?:more|better|worse|less|fewer)\b|\bthan\b", re.I)
_HEDGE = re.compile(r"\b(?:maybe|probably|perhaps|i bet|bet you|betting|i guess|guessing|i think|i imagine|i suppose|must have|might|surely|"
                    r"i assume|sounds like|looks like|feels like|seems like|i swear you|apparently you)\b", re.I)
_UNHEDGE = re.compile(r"\b(?:that's why|when|because|since|that time|remember)\b", re.I)
_HYPERBOLE = re.compile(r"\b(?:(?:a|\d+|ten|two|three|hundred|several) (?:million|billion|thousand|hundred|zillion)|thousands|millions|past life|(?:were|was) born (?:with|to)|ugly tree|"
                        r"glaciers?|the dawn of time|(?:killed|murdered|buried|wounded|assassinated)\b[^.?!]{0,25}\b(?:joke|metaphor|mood|pun|people|vibe|"
                        r"sentence|conversation|language)|(?:pun|joke|sentence|line) (?:killed|murdered)|i(?:'ve)? (?:just )?(?:died|aged|exploded|"
                        r"evaporated|fossilized)|eternity|dryer goblin|attention span)\b", re.I)
_SIMILE = re.compile(r"\b(?:(?:like|as \w+ as) (?:a|an|the|some|someone|you|it|they)|as if|as though|more \w+ than|sounds? like|worse than)\b", re.I)
_TALK_IDIOM = re.compile(
    r"\b(?:lost (?:it|me|the plot|your mind|my mind|track)|made (?:that|it|this|your|my|a) (?:\w+ )?(?:point|weird|worse|better|up|clear|case|mistake|awkward|sad|sound)|"
    r"called it|broke the (?:mood|silence)|ran out of|missed (?:my|the|your) \w+|had (?:one|a) (?:job|point|chance)|got (?:me|you|it|there)|started (?:it|this|that)|"
    r"drew the line|threw (?:me|you|us) under|crossed (?:a|the|that) line|changed (?:my|your) mind|asked (?:for (?:it|this|that)|me|you)|had (?:it|that|this) coming|took (?:it|that|this|everything) \w+|kept (?:talking|going|quiet)|"
    r"went (?:quiet|silent|there)|came (?:back|here)|said (?:it|that|so|what)|did (?:it|that|this)|tried\b(?! to)|had to|got (?:tired|bored|used)|"
    r"forgot (?:how|what|to|that|the word)|turned (?:into|out)|picked (?:a|the|that|this) (?:\w+ )?(?:song|fight|side|hill|topic|subject)|used to (?:it|that|this|think|believe|hate|like|love))\b",
    re.I)
# facts about a person nobody can guess
_FACT_NOUN = (r"(?:real |middle |last |first |full |favou?rite )?(?:name|birthday|blood type|hometown|phone number|address|shoe size|password|job|"
              r"sister|brother|mom|mum|dad|mother|father|dog|cat|girlfriend|boyfriend|wife|husband|roommate|car|flight|exam|appointment|"
              r"diploma|degree|major|school|band|song|movie|colou?r|food|game|drink|book|city|allerg(?:y|ies))")
_FAVE = r"(?:favou?rite [\w' ]{2,25})"


@lru_cache(maxsize=16)
def _patterns(host: str) -> Dict[str, Any]:
    h = re.escape(host.lower()) if host else "the host"
    who = rf"(?:{h}'s (?:cat|dog|sister|brother|mom|dad|boss|roommate|friend)|i|you|we|she|{h}|lumi|lux|{_KIN})"
    return {
        "claim": re.compile(rf"\b(?P<who>{who})(?P<and>\s+and\s+(?:i|you|me|lux|lumi|{h}))?(?P<one>(?:'re|'s| are| is| were| was) the (?:one|kind of \w+|(?:first|only|last) \w+) (?:who|that)(?:'s| has| have)?)?\s+"
                            rf"(?P<adv>{_ADV})(?P<verb>used to \w+|(?:were|was)\s+(?:\w+ly |always |just |so |both |already )*\w+|{_PAST})\b(?P<rest>[^.?!]*)", re.I),
        "perfect": re.compile(rf"\b(?P<who>{who})(?:'ve| have|'s| has)\s+(?P<adv>{_ADV})(?P<verb>been \w+ing|been to|(?!been|got\b)(?:{_PAST}|"
                              rf"beaten|driven|ridden|worn|eaten|broken|fallen|forgotten|hidden|seen|stolen|thrown|taken|gone|written))\b(?P<rest>[^.?!]*)", re.I),
        "same": re.compile(rf"\b(?P<who>{who})\s+(?P<adv>{_ADV})(?P<verb>{'|'.join(_SAME_FORM)})\b(?P<rest>[^.?!]*)", re.I),
        "itwas": re.compile(rf"\bit(?:'s| is| was) (?P<who>you|me|{h}|lumi|lux) (?:who|that) (?P<adv>{_ADV})(?P<verb>{_PAST})\b(?P<rest>[^.?!]*)", re.I),
        "saw": re.compile(r"\b(?:saw|caught|heard|noticed?) (?P<who>you|me|us) (?P<adv>)(?P<verb>(?!being|trying|getting|going)\w+ing)\b(?P<rest>[^.?!]*)", re.I),
        "fact": re.compile(rf"\b(?P<who>{h}'s|your|my|{h}(?:'s| is)|you're|you are)\s+(?P<rest>(?:(?:{_FACT_NOUN}|{_FAVE})\s+(?:is|was|are|were|broke|has|starts?|lands?)|"
                           rf"(?:already |still |also )?(?:allergic to|from|terrified of|married to|studying|majoring in|on an? [\w-]+ diet|vegan|vegetarian))\b[^.?!]*)", re.I),
        "life": re.compile(rf"\b(?P<who>{h}|you)(?:'s(?= got)|'s (?:brother|sister|mom|dad|cat|dog|boss|roommate))?\s+(?P<rest>(?:(?:has|got) (?:an?|two|three|four)|works?|lives?|stud(?:y|ies)|drives?|owns?|hates?|loves?|likes?|plays|speaks|(?:always |usually |never )?(?:eats|drinks|sleeps|wakes)|collects?)\s+[^.?!]*)", re.I),
        "yours": re.compile(r"\b(?:the|that|my|a) (?P<thing>[\w' ]{3,20}?) (?P<who>you|we|i) (?P<adv>)(?P<verb>\w+ed|gave|bought|knit|made|stole|broke|lost|took|wrote)\b(?P<rest>[^.?!]*)", re.I),
        "names": re.compile(rf"\b(?:{h}|lumi|lux)\b", re.I),
        "ifnot": re.compile(_IF_NOT.pattern.replace("{host}", h), re.I),
        "vocative": re.compile(rf"^\W*(?:so,? |hey,? |okay,? )?{h},", re.I),
        "to_host": re.compile(rf"\b{h}[,?]", re.I),
    }


# ---- what she was given ----
class _Act(NamedTuple):
    who: FrozenSet[str]            # empty: could be anyone
    verb: str
    no: bool


class _Unit(NamedTuple):
    source: str
    stems: FrozenSet[str]
    acts: Tuple[_Act, ...]
    people: FrozenSet[str]


@dataclass(frozen=True)
class Evidence:
    units: Tuple[_Unit, ...]
    host: str


def _who(token: str, me: str, you: FrozenSet[str], host: str) -> FrozenSet[str]:
    t = token.lower().strip()
    t = t[:-2] if t.endswith("'s") else t
    if t == "us":
        t = "we"
    if t in ("i", "my", "me", "mine", "i'm"):
        return frozenset({me}) if me else frozenset()
    if t in ("you", "your", "you're", "you are", "yours"):
        return you
    if t in ("we", "our", "us"):
        return frozenset({me, "both"}) if me else frozenset({"both"})
    if t in SISTERS:
        return frozenset({t})
    if t == "user" or host and (t.startswith(host.lower()) or t == host.lower().split()[0]):
        return frozenset({"host"})
    if t in ("she", "her", "he", "they", "it", "someone"):
        return frozenset()
    return frozenset({"someone"})


_NO = re.compile(r"n't\b|\b(?:never|not|no longer|hardly)\b", re.I)
_EVENT_VERB = re.compile(r"\b(?P<who>i|you|we|she|he|they|\w+)(?:'(?:s|ve|d|re))?\s+(?P<mid>(?:(?:has|have|had|does|do|did|is|was|were|are|don't|doesn't|didn't|never|also|"
                         r"once|always|just|been|even|not|\w+ly)\s+)*)(?P<verb>[a-z]{3,})", re.I)
_SEEN_DOING = re.compile(r"\b(?P<who>me|you|us|her|them) (?P<verb>[a-z]{2,}ing)\b", re.I)
_AND_VERB = re.compile(r"\band (?P<verb>[a-z]{3,})\b", re.I)


@lru_cache(maxsize=1024)
def _units(source: str, text: str, host: str) -> Tuple[_Unit, ...]:
    kind, _, persona = source.partition(":")
    me = persona if kind == "persona" else source if source in SISTERS or source == "host" else ""
    you = frozenset({persona}) if kind == "persona" else frozenset({"lumi", "lux"}) if source == "host" else \
        frozenset({s for s in SISTERS if s != source} | {"host"}) if me else frozenset()
    if me and kind == "persona":                       # "You are a brat": you is her, nobody says "I"
        me = ""
    names = _patterns(host)["names"]
    out = []
    for raw in re.split(r"\n+", str(text or "")):
        for sent in _SENTENCE.split(_clean(raw)):
            stems = frozenset(_stems(sent))
            if not stems:
                continue
            acts, last = [], frozenset()
            low = sent.lower()
            known = {"i", "you", "we", "she", "he", "they"} | set(SISTERS) | {"user", *host.lower().split()[:1]}
            found = []
            for m in _EVENT_VERB.finditer(low):
                if m["who"] in known:
                    found.append((m.start(), _who(m["who"], me, you, host), _stem(m["verb"]), bool(_NO.search(m["mid"]))))
            for m in _SEEN_DOING.finditer(low):
                found.append((m.start(), _who(m["who"], me, you, host), _stem(m["verb"]), False))
            for m in _AND_VERB.finditer(low):
                found.append((m.start(), None, _stem(m["verb"]), False))
            for _, who, verb, no in sorted(found, key=lambda f: f[0]):
                last = who if who is not None else last
                acts.append(_Act(last, verb, no))
            people = {n.lower() if n.lower() in SISTERS else "host" for n in names.findall(sent)}
            for t in re.findall(r"\b(?:i|you|we|my|your|our)\b", low):
                people |= _who(t, me, you, host)
            if source == "host":
                people.add("host")
            out.append(_Unit(kind if kind == "persona" else source, stems, tuple(acts), frozenset(people)))
    return tuple(out)


def evidence(items: Iterable[Any], host: str = "") -> Evidence:
    """What this line may rest on: (source, text) pairs, or plain text for notes. source: "notes" (memories),
    "persona:lumi" / "persona:lux" (her own file: "you" is her), "event" (happening now), "host", "lumi", "lux"."""
    units: List[_Unit] = []
    for item in items or ():
        source, text = ("notes", item) if isinstance(item, str) else (item[0], item[1])
        source = {"shadow": "lux", "user": "host", "": "lumi", "persona:shadow": "persona:lux"}.get(source, source)
        units.extend(_units(source, str(text or ""), host or ""))
    return Evidence(tuple(units), host or "")


# ---- the claims in a line ----
class _Claim(NamedTuple):
    who: FrozenSet[str]
    verb: str
    stems: FrozenSet[str]
    no: bool
    span: str
    said: bool = False
    others: FrozenSet[str] = frozenset()     # who it was done to, or whose thing it was
    fact: bool = False                       # a personal fact: nearly all of it has to be there


_LIKE_A = re.compile(r"\s+(?:like|as if|as though)\s+(?:it|you|they|an?|the|someone|some)\b", re.I)
_WHY = re.compile(r"(?:(?<!that's )(?<!that is )\bwhy|\b(?:what|how|whatever|the way))\s+$", re.I)
_KIDS = re.compile(r"\b(?:when|since|back when) (we|you|i) (?:were|was) (?:kids|children|teenagers|babies|(?:in|at) \w+ ?school|\w+ years old)\b", re.I)
_OURS = re.compile(r"\bour (?:first|last|old|trip to|road trip|vacation|holiday)\b([^,.?!]*)", re.I)


def _clause_of(rest: str) -> str:
    return _LIKE_A.split(_CLAUSE.split(rest, 1)[0], 1)[0]


def _numbers(stems) -> set:
    return {s for s in stems if s.isdigit()}


def _supported(c: _Claim, ev: Evidence) -> str:
    """The source that backs this claim, or ""."""
    want = set(c.stems)
    if not want:
        return ""
    for u in ev.units:
        shared = want & u.stems
        if u.source == "event" and c.who == {"host"} and shared and not want & _DAYS:
            return "event"                                        # they can see it happen
        if len(shared) < max(1, (0.75 if c.fact else ENOUGH) * len(want)):
            continue
        if _numbers(want) - u.stems and _numbers(u.stems) or (want & _DAYS) - u.stems:
            continue
        if c.others - u.people and u.people - c.who and "both" not in u.people | c.who:
            continue                                              # done to somebody else
        same = [a for a in u.acts if a.verb == c.verb]
        flip = {"like": "dislike", "dislike": "like"}.get(c.verb)
        against = [a for a in u.acts if a.verb == flip] if flip else []
        if against and not any(a.no != c.no for a in against):
            continue
        if same:
            if not any((not a.who or not c.who or a.who & c.who) and a.no == c.no for a in same):
                continue
        elif (u.source in SISTERS or not u.people and u.source != "event") and len(shared) < 2:
            continue                                              # a word that came up isn't a thing that happened
        elif c.said:
            if u.source in ("lumi", "lux", "host") and c.who and u.source not in c.who:
                continue
        elif c.who and u.people and not (c.who & u.people or "both" in c.who | u.people):
            continue
        return u.source
    return ""


def _claims(sent: str, me: str, you: FrozenSet[str], host: str) -> List[_Claim]:
    p = _patterns(host)
    asks = sent.rstrip().endswith("?") and not re.search(r",\s*(?:remember|right|okay|huh|yeah)\?$", sent.rstrip(), re.I)
    scene = bool(_SCENE.search(sent))
    if asks and not _REMEMBER.search(sent) and not re.match(r"\W*(?:didn't|weren't|haven't|wasn't) (?:you|we|i)\b", sent, re.I):
        return []
    out: List[_Claim] = []

    def add(who, verb, rest, span, no=False, said=False, extra=(), fact=False):
        stems = frozenset([*_concrete(_stems(rest)), *extra, *([verb] if verb and verb not in _SOFT else [])])
        out.append(_Claim(_who(who, me, you, host), verb, stems, no, span.strip()[:120], said,
                          frozenset().union(*[_who(w, me, you, host) for w in re.findall(rf"\b(?:me|my|you|your|lumi|lux|{re.escape(host or 'lumi')})\b", rest, re.I)]), fact))

    for m in p["ifnot"].finditer(sent):                     # "if I hadn't dragged you there" says that I did
        verb = _stem(m[2].lower())
        if _concrete(_stems(m[3])) and verb not in ("know", "say", "ask", "mean", "tell"):
            add(m[1], verb, m[3], m[0])
    neg_q = re.match(r"\W*(?:didn't|weren't|haven't|wasn't) (you|we|i) (\w+)([^.?!]*)", sent, re.I)
    if neg_q and _concrete(_stems(neg_q[3])):
        add(neg_q[1], _stem(neg_q[2].lower()), neg_q[3], neg_q[0])

    for m in _KIDS.finditer(sent):
        add(m[1], "", "", m[0], extra=("childhood", "together"))
    for m in _OURS.finditer(sent):
        if len(_concrete(_stems(m[1]))) >= 1 and re.search(r"trip|vacation|holiday|first|old", m[0], re.I):
            add("we", "", m[0], m[0])

    hedge, unhedge = _HEDGE.search(sent), _UNHEDGE.search(sent)
    for name in ("claim", "perfect", "same", "saw", "yours", "itwas"):
        for m in _overlapping(p[name], sent):
            before, adv = sent[:m.start()], (m["adv"] or "").lower()
            clause_start = _CLAUSE.split(before)[-1]
            if _BLOCK.search(before) and name not in ("yours", "saw") or _IF.search(clause_start) or _IF.search(before[-12:]):
                continue
            if _WHY.search(before) and not _REMEMBER.search(sent):
                continue
            if re.search(r"\b(?:like|as if|as though)\s+$", before, re.I) and not scene:
                continue
            if name != "saw" and hedge and hedge.start() < m.start() and not (unhedge and unhedge.start() < m.end() + 1 and unhedge.start() > hedge.start()):
                continue
            verb_text = m["verb"].lower()
            head = verb_text.split()
            if head[-1] in _NOT_PAST or (name == "same" and not (scene or "never" in adv.split() or re.search(r"\b(?:twice|once|\w+ times)\b", m["rest"], re.I))):
                continue
            rest = _clause_of(m["rest"])
            if head[-1] in ("being", "going", "gonna") or head[-1] in ("got", "gotten") and re.search(r"'(?:s|ve)\b", sent[m.start():m.start("verb")]) \
                    or _MORE.search(rest) and not scene and not re.fullmatch(_KIN, m["who"], re.I):
                continue
            whole = " ".join(f"{verb_text} {rest}".split())
            if _TALK_IDIOM.match(whole) and not scene:
                continue
            if _stem(head[-1]) in _MIND:                      # a thought is hers to have had
                continue
            was = head[0] in ("was", "were")
            verb = _stem(head[-1])
            if was and not head[-1].endswith("ing"):          # "you were so smug": a mood, unless a place or time comes with it
                rest, verb = f"{head[-1]} {rest}", ""
                if re.search(r"\bwhen\s+$", before, re.I):
                    continue
                mood = not scene
            else:
                mood = False
            things = _concrete(_stems(rest)) + ([verb] if head[0] == "used" else [])
            if name == "yours":
                things += _concrete(_stems(m["thing"]))
                rest = f"{m['thing']} {rest}"
                if m["who"].lower() == "i" or verb in _SOFT and not scene:
                    continue
            said = verb in _SAY
            kin = bool(re.fullmatch(_KIN, m["who"], re.I))
            soft = verb in _SOFT or not verb
            now = bool(_NOW.search(adv))
            who = m["who"].lower()
            enough = 1 if scene or "once" in adv.split() or "never" in adv.split() and verb not in ("like", "dislike") or not soft else 2
            if said and re.search(r"\b(?:me|sam|us|her|them)\b|\"", rest, re.I) and who != "i":
                enough = 1
            if kin or mood:
                enough = 0 if kin else 3
            elif (now and who in ("i", "you", "we") or verb == "pick") and not scene:
                enough += 2
            if name == "perfect" and not verb_text.startswith("been") and "never" in adv:
                continue
            if len(things) < enough:
                continue
            add(m["who"], verb, rest, m["who"] + " " + adv + whole, no="never" in adv.split(), said=said)
    if _HABIT.search(sent) and not re.search(r"\bwould\b|'d\b|\bno(?:body| one)\b", sent, re.I) and not hedge and not _IF.search(sent) and re.search(r"\byou\b", sent, re.I) and not out:
        if len(set(_concrete(_stems(sent)))) >= 4:                # a whole scene, not "you say that every time"
            add("you", "", sent, sent)
    for name in ("fact", "life"):
        for m in p[name].finditer(sent):
            who = m["who"].lower()
            of_host = bool(host) and who.startswith(host.lower())
            mine = who == "my"
            if hedge and hedge.start() < m.start() or _IF.search(sent[:m.start()]) or not of_host and "host" not in you and not mine:
                continue
            if name == "life" and not of_host:                   # "you love being right" is a jab
                continue
            if mine or re.match(r"\s*(?:song|game|movie|name) (?:is|was) (?:so|really|too|just|terrible|bad|good|great|over)\b", m["rest"], re.I):
                continue
            rest = _clause_of(m["rest"])
            no = bool(_NO.search(rest))
            verb = _stem(rest.split()[0].lower()) if name == "life" else ""
            stems = _stems(rest)
            if name == "life" and rest.split()[0].lower() in ("has", "got"):
                if not _concrete(stems):
                    continue
                verb = "have"
            if len(stems) > (0 if re.match(r"from |married|has |got ", rest, re.I) else 1):
                add(who.replace("'s", "") if of_host else "you", verb, rest, m[0], no=no, extra=[s for s in stems if s in _DAYS or s.isdigit()], fact=True)
    return out


def _overlapping(pattern, text: str):
    at = 0
    while True:
        m = pattern.search(text, at)
        if not m:
            return
        yield m
        at = max(m.end("verb"), m.start() + 1)


def judge(line: str, evidence_: Any = (), *, speaker: str = "lumi", host: str = "", context: Optional[Dict[str, Any]] = None) -> Verdict:
    """What the claims in this line are. The first unsupported one decides; else the strongest support, else how it is framed.

    evidence_: an `Evidence` (build it once per line written) or the items `evidence()` takes. context: "asked", your last
    message (a story or a game you asked for frees the whole line), "to", who "you" is: "sister" (default), "host" or "any"."""
    context = context or {}
    ev = evidence_ if isinstance(evidence_, Evidence) else evidence(evidence_, host)
    host = host or ev.host
    me = {"shadow": "lux", "": "lumi"}.get(speaker, speaker)
    text = _clean(line)
    if not text:
        return Verdict("opinion", "empty")
    if _ASKED_PLAY.search(_clean(context.get("asked", ""))):
        return Verdict("fiction", "a story or a game was asked for")
    p = _patterns(host)
    to = "host" if host and p["vocative"].search(text) else context.get("to") or "sister"
    sister = frozenset(s for s in SISTERS if s != me)
    you = frozenset({"host"}) if to == "host" else sister | {"host"} if to == "any" else sister
    kind, why, span = "", "", ""
    for sent in _SENTENCE.split(text):
        play = _PLAY.search(sent)
        if play:
            kind, why, span = kind or "fiction", why or "told as play", span or sent
            text_before = sent[:play.start()]
            if not text_before.strip():
                break                                             # the frame covers what comes after it
            sent = text_before
        if _HYPERBOLE.search(sent):
            kind, why, span = kind or "joke", why or "an obvious exaggeration", span or sent
            continue
        for c in _claims(sent, me, you, host):
            source = _supported(c, ev)
            if not source:
                about = "both" if "both" in c.who else next(iter(sorted(c.who)), "someone") if len(c.who) == 1 else "someone"
                return Verdict("unsupported", "nothing she was given says so", c.span, about)
            kind, why, span = ("observation" if source == "event" else "verified"), f"in {source}", c.span
        if play:
            break
    if kind:
        return Verdict(kind, why, span)
    if _SIMILE.search(text):
        return Verdict("joke", "a comparison", text[:120])
    words = set(_stems(text))
    if any(u.source == "event" and len(words & u.stems) >= 2 for u in ev.units):
        return Verdict("observation", "what is happening now", text[:120])
    if _IF.search(text) and re.search(r"\b(?:would|'d|could)\b", text, re.I):
        return Verdict("fiction", "a what-if", text[:120])
    return Verdict("opinion", "no checkable claim")
