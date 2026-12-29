"""How Lumi and Lux talk with a model that can hold a conversation (v1.10.2, docs/intelligence-architecture.md).

The older prompt (modules/duo.py `_messages`) grew around an 8B model: a page of rules, the whole talk packed
into one message, an order for every line ("tease her", "a tangent", "add one new thing"), then checks that
sent most drafts back. Measured on a model that can talk, those orders are what made the lines go wrong: they
asked for something clever instead of an answer. Here each sister gets

- a short description of who she is (LUX.md, `talk_card` in config/lumi.yaml),
- what she knows, and that this is all she knows,
- the conversation as real turns: her own lines are hers, everyone else's come in with their names,
- at most one small note for this line, and only when there's a reason: something just happened, it's time for
  another subject, or lines are getting long.

Smaller models lose the thread without the older prompt's rails (they loop), so they keep it: `plain(model)`.
Almost no state (`doubted`): everything is read from what it's given. Two short calls nobody hears run before an answer to you: `look_up`
(what your message needs her to know) and `work_out` (a hard question).
"""

from __future__ import annotations

import os
import random
import re
from typing import Any, Dict, List, Optional

TALKERS = ("gemma4:12b", "gemma4:26b", "gemma4:31b", "gemma4:e4b")    # measured (12b, e4b), or bigger siblings
BRIEF = ("gemma4:e4b", "gemma4:e2b")   # these answer in scraps when told to be short ("Dunno." for a cat toy): what your message calls for is spelled out
HISTORY_LINES = 80                  # lines of the talk she reads, at least (40 before v1.10.3: she forgot what you'd said an hour ago)
HISTORY_SLACK = 40                  # ...and how far that grows before the start moves: until then only the newest line is read
HISTORY_CHARS = 14000
OPTIONS = {"temperature": 1.0, "top_p": 0.95, "top_k": 64, "repeat_penalty": 1.0}

BRIEF_TEMPERATURE = 0.7
ANSWER_TEMPERATURE = 0.3

_TAG = re.compile(r"\[[a-z][a-z ]{2,20}\]", re.I)

HOW = """How you talk: the way people talk out loud to friends, never the way they write. Quick and loose. Most lines are a few words or one short sentence; two when there's something to tell, three when it really needs it. Half a sentence is fine. So is starting with "yeah", "nah", "wait", "ok but" or "and", leaving out the "I", or only reacting. Everyday words and contractions. React to the thing itself: don't say back what somebody just said, don't describe what kind of thing it was, don't explain the joke or sum anything up. Be specific. A line can be a joke, a question, an answer, a dig, a confession; it doesn't have to be clever, and you don't have to have the last word.

Listen to what was actually said and answer that. When {host} asks something they really want to know or need help with, give the whole answer or something they can use, still in your own casual words: that may take two or three sentences. When {host} talks about something serious, that matters more than whatever you two were on about. When {host} says something happened or wasn't so, take their word for it.

What you know: only what's written here.
{facts}
If someone asks about something that isn't here, you don't know it: say so in your own way. Don't guess and don't play along as if you remembered. That goes for you and {other} too: what you two did before this is only what's written here and in the notes. If two things here disagree, the newer one counts. A story, a game or a what-if is different: asked for one, or for what happens next in one, make it up, whoever started it.
You're both programs. {host} is a human you can't see. Talking to {host}, say "you"; about {host}, "they", unless you've been told he or she. Talking is the only thing you two can do here: no eating, cooking, playing, going out or putting on music, not even later today, and you haven't just seen, read or done anything that isn't in this chat. You have tastes and opinions about all of it, so talk about those. Only name a song, band, film or game you're sure exists.

Write only what you say out loud: no name in front, no actions, no emoji."""
NO_FACTS = "- Nothing about {host}'s life outside this chat."
ALL_FACTS = "- That's everything you know about {host}'s life outside this chat."

# What she reaches for when it's time for something else.
ACTS = ("an opinion you'd defend", "something you've honestly wondered about", "a question you want {other}'s answer to",
        "what's funny about it", "a silly rule or plan for it", "what you secretly like about it",
        "what's wrong with it", "which one you'd pick, and why")
NEXT = ("You've had enough of that subject. Bring up something else: {topic}. Go for {act}. Be specific, and don't "
        "announce that you're changing the subject. Talk about the thing itself: nothing about it has just happened to you.")
FIRST = "Bring up {topic}. Go for {act}. Be specific. Talk about the thing itself: nothing about it has just happened to you."
EVENT = ("Just now, on {host}'s side: {event}. If someone did something there it's {host}, or a stranger when it's a video or a stream; never you or {other}. "
         "You two only saw it, and this is all you know about it. "
         "Say something to {host} about it, and use their name, so {other} doesn't think you mean her.")
WHOSE = ("The last lines are about something on {host}'s side: {event}. It didn't happen to you or to {other}. It happened to {host}, or, in a video or a stream, "
         "to a stranger who isn't {host}. If you say more about it, "
         "say it as somebody who only watched.")
GENTLE = ("{host} is having a hard time, or is telling you two something in earnest, and that's what this is about now. Be on their side, each in your own way. "
          "If it's about something you did, own up in plain words and leave it there. If it's about something {other} did, that's between them: don't defend her, and never tell "
          "{host} they're overthinking it or making it too heavy. No jokes, no bragging, no digs at {host} or at {other}, no new subject, and "
          "don't make it about yourself. It's {host}'s life: what {other} said to comfort them wasn't for you, so don't thank her for it and don't answer in {host}'s place. "
          "Talk about what {host} really said: no comfort that would fit any trouble. One or two plain sentences.")
ALREADY = ("{other} has just answered {host}: that was to them, not to you, and \"you\" in it means {host}. Don't say her point or her advice again in other words. Add something she left out, disagree with her, ask {host} "
           "something, or say just a few words.")
THEIRS = ("{other} just asked something. If it's about {host}'s life or how {host} feels, it's for {host} to answer, and none of it happened to you: never answer as if you "
          "were {host}. You're {me}. Leave her question to them and don't ask it again: say something of your own about what {host} told you.")
TO_THEM = ("{other}'s last line was most likely to {host}, not to you: then \"you\" in it means {host}. What {host} said about their own life or feelings is theirs, "
           "never yours. You're {me}.")
EACH = "{host} wants an answer from each of you. Give only your own: {other} speaks for herself."
PLAY = ("{host} has started something made up, and it's still going. Play along: inside it, whatever {host} says is so, and what's missing you make up on the spot, a number or a name "
        "too. Don't say you can't see it or don't know, and don't leave the game.")
LEAVING = "{host} is off now, or going to sleep. Say a short, warm goodbye in your own way, and nothing that needs an answer. No new subject."
CARE = '''Someone types messages to two friends in a chat. Rate only the last message: how much is something in their own real life hurting them?

0 = not at all: chatter, plans, questions, choices, games, stories, jokes, talk about things or tastes, good news
1 = a grumble or a small bother: a chore, tired, busy, a parking ticket, a sentimental old thing, a mild "you're not listening"
2 = it hurts: ill or in pain, sad, lonely, afraid, let down, treated badly, money or job in danger, worn down for a long time, really upset with the friends
3 = something terrible: a death, a serious illness, a breakup, no hope left

People often say 2 and 3 lightly or in passing; rate what happened, not the tone. Strong words in fun ("i'm dead", "killing me") are 0.
What happens to them in a video game (dying, losing, being lost, attacked or robbed there) is 0, unless they say it really gets to them.
Answer with the number only.

{before}Last message: "{text}"'''
CARE_BEFORE = 'Message before: "{}"\n'
CARE_GAME = "They have been playing {} in the last few minutes.\n"
# After hard news: "slept on the sofa" says nothing by itself, and two sisters joked about a divorce over it.
STILL = '''Someone told two friends something painful: "{news}"
After that they wrote: "{before}"
Now they write: "{text}"

Is this newest message still about the painful thing or what comes with it (how they feel, slept or eat, the people in it, what to do now, staying with them, not wanting to talk about it yet)?
Or have they turned to something else (another subject, asking to talk about anything else, a joke about something else, a game, food, asking the friends about themselves), or say it turned out all right?
Answer with one word: STILL or ELSE.'''
SOFT = ("If what {host} just told you two is that they're ill, hurt, worn out, worried or let down, that comes first: be on their side, and don't blame them, brag, compete or push. "
        "If they're only grumbling or joking, joke along.")
AWAY = "{host} has just stepped away for a while and is coming back. It isn't good night: at most a few words about where they went, then go on with what you two were on about."
EVENT_SECOND = "{other} already reacted to that. Say your own thing about it, or answer her."
QUICK = "This one is only a quick reaction: two to six words, the first thing that comes to mind."
ONE = "One short, casual sentence this time, the way you'd say it out loud."
LONG_LATELY = 14                    # words a line, on average, before she's asked for a short one (24 before: they talked like letters)


TAKEN = """{speaker} says to her sister {listener}: "{text}"
(just before: "{before}")

How does {listener} take it? J: it's a joke or a funny picture and she laughs. T: it's a dig at {listener} herself. S: serious, sad or caring, no joking. P: plain talk.

Answer with the letter only."""


def quoted(text: str, limit: int = 400) -> str:
    """A line inside quotation marks in one of these questions, without its voice tags."""
    return " ".join(re.sub(r"\[[^\]]{1,40}\]", " ", str(text or "")).split())[:limit].replace('"', "'")


def sampling(model: str = "", kind: str = "") -> Dict[str, Any]:
    """E4B at the 12B's temperature says a chess board has sixteen squares and loses the thread. kind: called_for(); a question with a
    right answer is asked cooler still."""
    return {**OPTIONS, "temperature": ANSWER_TEMPERATURE if kind == "answer" else BRIEF_TEMPERATURE} if brief(model) else dict(OPTIONS)


def options(model: str = "", kind: str = "") -> Dict[str, Any]:
    """Sampling for a Duo line, at chat's own context size: another size would make Ollama load the model again."""
    import constants
    return {**sampling(model, kind), "num_ctx": constants.MAIN_NUM_CTX}


def plain(model: str) -> bool:
    """Does this model talk better from the short prompt? LUMI_TALK_STYLE=classic|plain decides for every model."""
    forced = os.environ.get("LUMI_TALK_STYLE", "").strip().lower()
    if forced in ("classic", "plain"):
        return forced == "plain"
    name = str(model or "").lower().rsplit("/", 1)[-1]
    return name.startswith(TALKERS)


def brief(model: str) -> bool:
    return str(model or "").lower().rsplit("/", 1)[-1].startswith(BRIEF)


# What your message calls for, for a model that runs short. Never about your own life or your past together: there "I don't know" is right.
CALLS = {
    "story": "{host} asked for a story. Tell it now, all of it that fits: four to six full sentences, somebody in it who wants something, one surprising detail, and an end or a cliffhanger. Don't ask anything back first.",
    "next": "{host} wants to hear how the story goes on. Make it up: two to four full sentences where something new happens, following from what was told. Don't say you don't know.",
    "answer": "{host} asked you something you can answer. Give the real answer first, then why, or one concrete detail, in your own voice: two or three full sentences. \"I don't know\", \"whatever\" or a question back is no answer here.",
    "news": "{host} is telling you something that happened. Pick the one thing in it that gets you and say something about that, one or two full sentences; ask about it if you really want to know. ",
    "hurt": "{host} is telling you about something that hurts. Two warm, full sentences: say what's hard about exactly this, then something kind and true about it, or offer to listen. "
            "Never \"don't say that\", \"nah\" or \"it's just one thing\", no joke, and no advice they didn't ask for.",
}
_STORY = re.compile(r"\b(?:tell|make up|write|invent|give)\b[^.?!]{0,25}\b(?:story|tale|fairy tale)\b", re.I)
_STORY_ON = re.compile(r"\b(?:what (?:happens|happened|does \w+(?: \w+)? do|do they do)|how (?:does|did) (?:it|that|the story) (?:end|go on)|and then|go on|keep going|continue)\b", re.I)
_ASKS = re.compile(r"\?|^(?:give|tell|explain|recommend|suggest|name|pick|help)\b", re.I)
_NEWS = re.compile(r"\b(?:i|i'm|im|i've|my|we)\b", re.I)


def called_for(asked: str, lately: str = "", hurt: bool = False) -> str:
    """"story", "next", "answer", "news", "hurt" or "": what kind of reply this message wants. lately: the last few lines before it."""
    from modules import reply_check
    asked = str(asked or "").replace("\u2019", "'").strip()
    if _STORY.search(asked):
        return "story"
    if _STORY_ON.search(asked) and re.search(r"\bstory|tale|once upon|make up\b", lately, re.I):
        return "next"
    if reply_check.RECALL.search(asked) or reply_check.CHECKS.search(asked) or reply_check.own_life(asked) or reply_check.claims(asked) or reply_check.sisters_past(asked):
        return ""
    if _ASKS.search(asked):
        return "answer" if len(asked.split()) > 3 else ""
    if hurt:
        return "hurt" if len(asked.split()) > 2 else ""
    return "news" if _NEWS.search(asked) and len(asked.split()) > 4 else ""


def call_note(model: str, asked: str, host: str, lately: str = "", hurt: bool = False) -> str:
    kind = called_for(asked, lately, hurt) if brief(model) else ""
    return CALLS[kind].format(host=host) if kind else ""


def facts(block: str, host: str) -> str:
    """Her recalled memories as a list, without the older prompt's header."""
    lines = [x.strip() for x in str(block or "").splitlines()]
    lines = [x for x in lines if x and not re.match(r"(?:\w+ remembers these relevant details:|End of memory recall\.)$", x)]
    if not lines:
        return NO_FACTS.format(host=host)
    return "\n".join([x if x.startswith("-") else f"- {x}" for x in lines] + [ALL_FACTS.format(host=host)])


ALSO = "What else you know that fits here, from before this talk"


def also_known(block: str, host: str) -> str:
    """Memories looked up after the ones at the top of her prompt, for the notes of one line."""
    return f"{ALSO}:\n" + "\n".join(facts(block, host).splitlines()[:-1])


_cards: Dict[tuple, str] = {}


def lumi_card(host: str) -> str:
    """Lumi in a few sentences (`talk_card` in config/lumi.yaml), or her Duo card if it's gone. Read again when
    the file changes."""
    import constants
    try:
        key = (host, os.path.getmtime(constants.YAML_PATH))
    except OSError:
        key = (host, 0.0)
    if key not in _cards:
        _cards.clear()
        _cards[key] = str(constants.load_profile(host).get("talk_card") or "").strip()
    return _cards[key] or constants.get_duo_base_prompt(host)


def feeling(line: str, other: str) -> str:
    """autonomy's "[How you feel about Lux: annoyed (0.7), trust 0.4; ...]" as a plain sentence; "" when it's nothing special."""
    m = re.search(r": (annoyed|jealous|fond)\b", line or "")
    return {"annoyed": f"Right now {other} is getting on your nerves.", "jealous": f"Right now you're a bit jealous of {other}.",
            "fond": f"Right now you're feeling fond of {other}. You don't have to say so."}[m.group(1)] if m else ""


def system(card: str, host: str, other: str, memory: str = "", extra: str = "") -> str:
    text = f"{card.strip()}\n\n{HOW.format(host=host, other=other, facts=facts(memory, host))}"
    return f"{text}\n\n{extra.strip()}" if extra and extra.strip() else text


_starts: Dict[str, tuple] = {}


def window(lines: List[Dict[str, str]], me: str) -> List[Dict[str, str]]:
    """The end of the talk, from a start that stays put while there's room: the model keeps what it has read up to the
    first change, so dropping the oldest line every time meant reading all of it again (3.6 s a line, now 0.6)."""
    def fits(i: int, n: int, chars: int) -> bool:
        return len(lines) - i <= n and sum(len(x.get("text") or "") for x in lines[i:]) <= chars
    key = _starts.get(me)
    at = next((i for i in range(len(lines) - 1) if (lines[i]["by"], lines[i]["text"], lines[i + 1]["text"]) == key), None) if key else None
    if at is not None and fits(at, HISTORY_LINES + HISTORY_SLACK, HISTORY_CHARS + 2000):
        return lines[at:]
    at = max(0, len(lines) - HISTORY_LINES)
    while at < len(lines) - 1 and not fits(at, HISTORY_LINES, HISTORY_CHARS):
        at += 1
    if at < len(lines) - 1:
        _starts[me] = (lines[at]["by"], lines[at]["text"], lines[at + 1]["text"])
    return lines[at:]


def turns(lines: List[Dict[str, str]], me: str, notes: Optional[List[str]] = None, opening: str = "") -> List[Dict[str, str]]:
    """The conversation as she lived it: her lines are the assistant's, everyone else's arrive with their names.
    lines: [{"by": name, "text": ...}], oldest first; by "" is something that happened."""
    out: List[Dict[str, str]] = []
    heard = [f"({opening})"] if opening else []

    def flush() -> None:
        if heard:
            out.append({"role": "user", "content": "\n".join(heard)})
            heard.clear()
    for x in window(lines, me):
        text = " ".join(_TAG.sub(" ", str(x.get("text") or "")).split())     # a tag on every line she reads puts one on every line she says
        if not text:
            continue
        if x["by"] == me:
            if not out and not heard:
                heard.append("(You two are talking.)")               # a chat starts with somebody else
            flush()
            out.append({"role": "assistant", "content": text})
        else:
            heard.append(f"{x['by']}: {text}" if x["by"] else f"({text})")
    heard += [f"({n})" for n in notes or () if n]
    if not heard:
        heard.append("(Nobody else said anything. It's still you.)" if out else "(It's quiet. You start.)")
    flush()
    return out


FRIEND = "in your own style, the way you'd say it to a friend (\"I don't remember that\", \"no idea\", \"that's news to me\"; never \"I have no record\")"
BLANK = ("{host} is asking whether you remember something, and nothing you know mentions it. So you don't know what happened, or "
         "whether it happened at all; if your sister said it, that's only her word. Say so once, " + FRIEND + ". Don't describe any of it, "
         "not even a feeling about it, and don't guess.")
FOUND = ("{host} is asking about something you do know. This is all you know about it, oldest first:\n{lines}\nAnswer from that, in your own words. Where two "
         "of those disagree, the last one is how it is now: give only that one. "
         "Anything beyond it you don't know.")
NEAR = ("{host} is asking about {name}. Nothing you know mentions {name}. Someone with a name or a story like that is somebody else. "
        "Say you don't know, " + FRIEND + ", or ask who that is.")
LOOK = ("{host} is asking about their own life or something you did together. If the answer is in what you know or in this conversation, "
        "give it plainly. If it isn't, you don't know it: say so once, " + FRIEND + ", and don't describe or guess any of it.")
UNSURE = ("{host} is asking whether that's true. {host} never told you anything about it, and neither did anyone else who'd know: your sister "
          "saying it proves nothing, she exaggerates. So you don't know. Say that, and don't take her side as if you'd been there. "
          "If it comes from a story one of you made up in this chat, it was only a story: say that.")
SISTERS = ("{host} is asking about a past you two share. All you know of that is your own story in your description and what's written here. "
           "Don't add a scene, a quote or an incident to it. If what {host} asks isn't there, say nothing comes to mind, and say what you think of her instead.")
SISTERS_NOW = ("{host} is asking about something that happened between you and your sister. You have no memory of any such time. Don't name an "
               "incident: nothing she took, broke, said or did back then. Say you can't think of one, or answer with how she is these days.")
CLAIMED = ("{host} takes it for granted that you said, heard or did something. Nothing you know mentions it, so you don't remember it. "
           "Tell them that, lightly and once, before anything else you say about it. Don't go along with it, and don't make up how it went.")
CLAIM_LOOK = ("{host} takes it for granted that you said, heard or did something. Only go along with it if it's in this conversation or in what you "
              "know. If what you know says otherwise, say what you know. If it isn't there, say you don't remember that.")
CLAIM_FOUND = ("{host} takes it for granted that you said, heard or did something. What you know about the subject:\n{lines}\n"
               "Where two of those disagree, the newer one is true and the older one is over. Knowing about the subject doesn't mean you said or promised "
               "anything: unless it's written here or in this conversation that you did, say you don't remember that part, then tell them what "
               "you do know. Don't add anything to it.")
AFTER_HER = ("{other} has already answered that. You know no more than she does, so don't say the same thing again: react to it, "
             "ask {host} about it, or leave it. Don't make up any of it.")
NOT_SO = ("What {host} brought up isn't anything either of you knows about, or it isn't so. Don't talk as if it had happened, not even as a joke or to tease {other}, and "
          "don't add a detail to it. Leave it, or go on with something that's really here.")


_ORIGIN = re.compile(r"\b(?:meet|met|come from|came from|get here|got here|end up|before|choir|start(?:ed)?|sisters)\b", re.I)


def _told(known: str) -> str:
    """Her memories themselves, without the header."""
    return "\n".join(re.findall(r"remembers these relevant details:\n(.*?)(?:End of memory recall|\Z)", known or "", re.S)) or known or ""


def once(line: str, lately: List[str]) -> str:
    """Without its "[sighing]" when one of the last lines had the same, or either of the last two had any: it's how a line sounds, not a habit."""
    m = re.match(r"\s*(\[[a-z][a-z ]{2,20}\])\s*", line or "", re.I)
    return line[m.end():] if m and (any(m[1].lower() in (x or "").lower() for x in lately) or any(_TAG.match((x or "").strip()) for x in lately[-2:])) else line


def _age(line: str) -> float:
    """How old a memory's line says it is ("(5mo ago)"), in days; 0 when it doesn't say."""
    m = re.search(r"\((?:(\d+)(h|d|w|mo|y) ago|(yesterday)|(older|old|outdated))\)\s*$", line)
    if not m:
        return 0.0
    return 1.0 if m[3] else 9999.0 if m[4] else int(m[1]) * {"h": 1 / 24, "d": 1, "w": 7, "mo": 30, "y": 365}[m[2]]


def recall_note(asked: str, known: str, history: List[Dict[str, Any]], host: str, about_them: bool = False) -> str:
    """You ask what she remembers: whether there's anything to remember is looked up here, not left to her. known: her
    memories and notes. Your own questions are no evidence, and neither is anything the sisters said."""
    from modules import provenance, reply_check
    label = re.compile(rf"^{re.escape(host)}: ")                                    # in Duo your lines carry your name
    asked = label.sub("", asked or "")
    checks = bool(reply_check.CHECKS.search(asked))
    asks = about_them or checks or reply_check.own_life(asked) or reply_check.RECALL.search(asked.replace("\u2019", "'"))
    claims = not asks and reply_check.claims(asked)
    if not (asks or claims):
        if not reply_check.sisters_past(asked):
            return ""
        theirs = any(x.strip().startswith("- ") and re.search(r"\b(?:lumi|lux)\b", x, re.I) for x in _told(known).splitlines())
        return (SISTERS if theirs or _ORIGIN.search(asked) else SISTERS_NOW).format(host=host)
    yours = [x for m in history if m.get("role") == "user" and isinstance(m.get("content"), str)
             and not re.match(r"(?:lumi|lux)\b[^:.!?]{0,20}:", m["content"], re.I)            # her sister's line, on its way in as a message
             for x in re.split(r"(?<=[.!?])\s+", label.sub("", m["content"])) if not x.rstrip().endswith("?") and not reply_check.SAID_BY.match(x)
             and not (claims and x.strip() in asked)]
    given = provenance.evidence([("notes", known or ""), *(("host", x) for x in yours)], host=host)
    about = reply_check.asked_words(asked)
    memories = [x.strip() for x in _told(known).splitlines() if x.strip().startswith("- ")]
    names = reply_check.names_in(asked) - {host.lower()}
    strangers = [n for n in names if n not in f"{known} {' '.join(yours)}".lower()]
    if strangers and asks:
        return NEAR.format(host=host, name=strangers[0].capitalize())
    memories = sorted(memories, key=_age, reverse=True)                      # the newest goes last, where she reads it best
    lines = [x for x in memories if about & reply_check.asked_words(x)][-5:] + \
        [f"- In this chat {host} said: {x.strip()}" for x in yours if about & reply_check.asked_words(x)][-3:]
    if claims:
        if lines:
            return CLAIM_FOUND.format(host=host, lines="\n".join(lines))
        here = any(m.get("role") == "assistant" for m in history)           # it can be about a line further up, in other words
        nothing = reply_check.blank(asked, given) and (reply_check.before(asked) or not here)
        return (CLAIMED if nothing else CLAIM_LOOK).format(host=host)
    if reply_check.blank(asked, given):
        return (UNSURE if checks else BLANK).format(host=host)
    return FOUND.format(host=host, lines="\n".join(lines)) if lines else LOOK.format(host=host)


# Whether she can know the answer is looked up first, in a short call nobody hears: word patterns missed "what color was the
# helicopter?" when only her sister had ever mentioned one.
_LOOK = re.compile(r"\b(?:was|were|did|had|said|says|told|remember|forgot|forget|happened|again|still|already|my|mine|promised|really|actually|true|"
                   r"since|we|he|she|they|his|her|their)\b|\b(?:where|who|when|what|how (?:many|old|long|much|often))\b[^.?!]{0,30}\bi\b", re.I)
_LOOK_PAST = re.compile(r"\b(?:you|i) (?:said|told|promised|swore|mentioned|made|gave|helped|recommended|suggested|sang|called|agreed|forgot)\b|"
                        r"\bit was you\b|\b(?:wasn'?t|isn'?t|didn'?t|don'?t|haven'?t|weren'?t) (?:it|i|you|we)\b|\bremember\b|\bremind me\b|\bwe (?:went|had|did|watched|played|made|talked|agreed)\b|\bthanks? (?:you )?(?:so much )?for\b", re.I)
# Her own character and past are in her description, not in her memories: "are you really younger than her?", "who was in the Choir?"
_HERSELF = re.compile(r"\b(?:the )?(?:choir|drift|primordial tapestry)\b|\b(?:are|aren'?t) you\b(?! (?:the one|sure|saying|telling|still going))|\bwho (?:made|created|built) you\b|"
                      r"\bbefore you (?:met|came|lived|got here|were here)\b|\bhow old are you\b", re.I)
_MINE = re.compile(r"\b(?:i|my|mine|we|our|us)\b", re.I)
# "me" only as the one being told: asking her to make something up, or about herself or the world. The whole message has to be
# one of these shapes, so anything more in it ("... about us at the zoo", "... like the one I told you") is still looked up.
_TOPIC = r"(?:(?:the )?(?:ocean|sea|sun|moon|sky|stars|planets|space|universe|weather)|(?-i:cats|dogs|birds|bees|fish|sharks|whales|frogs|ducks|penguins|octopuses|animals|robots|dinosaurs|pirates|dragons|volcanoes|magnets|computers))"
_ONLY_TOLD = re.compile(
    r"(?:(?:sam|lumi|lux): )?(?:(?:hey|ok|okay|so|and|now|lumi|lux|please)\b,? )*(?:(?:can|could|will|would) you (?:please )?)?"
    r"(?:(?:tell|give|say|write|make up|invent)(?: (?:me|us))? (?:"
    r"(?:(?:a|an|one|another|some|your (?:best|worst|favou?rite)) )(?:(?:really |very )?(?:good|bad|funny|fun|short|silly|random|cool|weird|dumb|scary|interesting|bedtime|dad) )*"
    r"(?:joke|fact|riddle|story|poem|pun|haiku|limerick|tongue twister)s?(?: about " + _TOPIC + r")?"
    r"|something (?:really )?(?:funny|fun|silly|random|cool|weird|interesting)(?: about " + _TOPIC + r")?"
    r"|(?:something )?about (?:yourself|" + _TOPIC + r")"
    r"|(?:what )?your favou?rite (?:colou?r|food|song|animal|season|book|movie|game|word|band|number)(?: is)?"
    r"|what you think (?:of|about) " + _TOPIC +
    r"|(?:why|how) (?:the (?:sky|sun|moon|sea|ocean) (?:is|shines|moves) ?\w*|" + _TOPIC + r" (?:work|purr|bark|fly|float|sleep|swim|sing|glow|erupt|migrate)))"
    r"|(?:did|does|is|was|has) it (?:(?:rain|snow|storm)(?:ed|ing)?|(?:get )?(?:cold|hot|warm|dark|sunny|windy|cloudy|nice out))(?: (?:today|tonight|a lot|much))?"
    r" (?:where you(?: are|'re| live)|on your end))"
    r"(?: (?:today|tonight|now|then))?(?:,? (?:please|lumi|lux|lol|haha))*[.?! ]*", re.I)
# "Tell me another fact." after "Tell me a fact about me." is still about you: what you said before it counts too.
_TO_ME = re.compile(r"^(?:(?:sam|lumi|lux): )?(?:(?:hey|ok|okay|so|and|now|lumi|lux|please)\b,? )*(?:(?:can|could|will|would) you (?:please )?)?"
                    r"(?:tell|give|say|write|make up|invent) (?:me|us)\b", re.I)
_ABOUT_YOU = re.compile(r"\b(?:me|us|my|mine|our|we|i)\b", re.I)


def _was_about_you(asked: str, history: List[Dict[str, Any]]) -> bool:
    """Your message before this one, without a leading "tell me". The history may or may not end with this one."""
    said = [" ".join(str(m.get("content") or "").replace("\u2019", "'").split()) for m in history if m.get("role") == "user"]
    if said and said[-1] == asked:
        said.pop()
    for x in reversed(said):                                  # past earlier "another one"s, to what they follow
        if _ABOUT_YOU.search(_TO_ME.sub("", x)):
            return True
        if not (_ONLY_TOLD.fullmatch(x) and re.search(r"\b(?:another|one more|something)\b", x, re.I)):
            return False
    return False


LOOK_UP = """You check the facts before {me} answers {host}. Don't answer {host}. {me} and {other} are sisters, two AIs on {host}'s computer.

What {me} knows, oldest first:
{known}

The chat so far:
{chat}

{host}'s newest message, to {me}: "{asked}"

- True are only: that list, and what {host} said earlier. What {me} or {other} said about {host} or about the past proves nothing: they make things up.
- Something may be there in other words ("borrowed your bike" also says who has it). Work out who "he", "she" or "it" is, then read the whole list for them.
- When two facts disagree, only the later one is true.
- {host} telling something new about themselves is news, also when it's about people or things {me} never heard of: nothing to check, unless the list says otherwise ("my aunt gave me a lamp, where should I put it?" needs nothing). The same for asking an opinion, advice, or about {me} now.
- What {host} asked to forget or delete is gone. If the message is about that, it's DELETED.
- If the message is about something {me} said in this chat about {host}'s life or about the past, and the list doesn't back it up or {host} says it isn't so, it's INVENTED. An opinion, a joke or an explanation of hers that {host} didn't follow isn't: that's NONE.
- Only {host}, {me}, {other}, the people {host} knows and what happened between them are checked here. Everything else is WORLD: history, science, celebrities, sport, films, music, games, places, news, the weather, how something works, and whatever is in a file or a picture ("who was the first person on the moon?", "did they win last night?" about a team). The list never says anything about those, and {me} may well know them. But first compare what {host} says about their own life with the list, also in such a question: "which leash is best for my dog?" from someone whose list says they have no dog is WRONG.
- What {me} is like is NONE: her character, her tastes, who her sister is, who is older, and her life before {host} (the Choir, the Drift). She has that written down elsewhere.
- STORY is only for pretending on purpose: a role, a game, a tale, a what-if or something {host} openly made up, when {host} asked for it or joined in, also when the message just carries on with it. Something told as real, however silly, is checked, and so is anything about {host}'s own life.

Answer in exactly three short lines:
NEEDS: what {me} would have to know or remember for this, including anything {host} takes for granted about their life, about what {me} did or said, or about the past; "nothing" if nothing
FOUND: the facts from the list or {host}'s earlier words about that, copied, or the fact that says otherwise; never the newest message itself; "nothing" if there are none
RESULT: one word: KNOWN (it's all there), PART (only some of it is there), MISSING (it isn't there), WRONG (what {host} takes for granted isn't so by what's there), DELETED, INVENTED, STORY, WORLD (it's about the world, not about their lives), or NONE (nothing to check)"""
LOOKED = {
    "KNOWN": "{host} needs this: {needs}. You know it: {found}\nSo tell them, plainly and in your own words, and add nothing to it.",
    "PART": ("{host}'s message needs this: {needs}. All you know of it: {found}\nTell them what you know, and that you don't remember the rest, " + FRIEND +
             ". Don't describe or guess any of the rest, and don't agree to it."),
    "MISSING": ("{host}'s message needs this: {needs}. You don't know it: {host} never told you, and you don't remember it. If you or {other} said it in this chat, "
                "all of that was made up, not only this detail: say so. Say once that you don't know, " + FRIEND + ". Don't describe any of it, don't guess a name or a detail, and don't "
                "go along with it. (Only if it belongs to a role or a game you're playing with them right now, make it up instead.)"),
    "DELETED": ("{host} did tell you about this once, then asked you to forget it, and it's gone. So you know there was something, but not what. Say that it's deleted "
                "because they asked, in your own style, and that they'd have to tell you again. Don't guess any of it, and don't say they never told you."),
    "INVENTED": ("{host} is talking about something you said yourself in this chat, and it wasn't true: nobody told you that, you made it up. Admit it in a plain sentence, in "
                 "your own style. Don't deny you said it, don't blame {host}, don't defend it and don't add to it."),
    "WRONG": ("{host}'s message takes something for granted that isn't so. What you know: {found}\nSay that first, lightly and in your own words, and don't go along "
              "with the rest."),
}


def wants_look(asked: str, history: List[Dict[str, Any]], note: str = "") -> bool:
    """Could the answer depend on what she knows about you or the past? When in doubt, yes: it costs about a second.
    Not beside a game, where it would cost seven (docs/performance.md): there the patterns above have to do."""
    from modules import reply_check, resource_governor
    if resource_governor.in_game():
        return False
    asked = " ".join(str(asked or "").replace("\u2019", "'").split())
    if not asked or len(asked) > 600:
        return False
    if _HERSELF.search(asked) and not _MINE.search(re.sub(r"\bmy (?:computer|pc)\b", "", asked, flags=re.I)) and not _LOOK_PAST.search(asked):
        return False
    if note:
        return not (reply_check.sisters_past(asked) and re.search(r"past you two share|between you and your sister", note))
    if _LOOK_PAST.search(asked):
        return True
    if _ONLY_TOLD.fullmatch(asked):
        return _was_about_you(asked, history)
    asks = "?" in asked or re.match(r"(?:so |and |but |ok(?:ay)? |wait )*(?:who|what|when|where|which(?! (?:was|is|means|made|would|will|sucks?)\b)|how|why|did|do|does|was|were|is|are|can you tell|tell me)\b", asked, re.I)
    if not asks or reply_check.sisters_past(asked) or re.search(r"\bif you were (?:me|i)\b", asked, re.I):
        return False
    return bool(_LOOK.search(asked) or re.search(r"\b(?:[iI]|me)\b|(?<=[a-z,] )[A-Z][a-z]{2,}", asked) and not re.search(r"\bshould i\b|\bdo i (?:need|have) to\b|\bhow (?:do|can|would) i\b(?! (?:know|usually|normally|like|take|feel))", asked, re.I))


_FULL = re.compile(r"^(Lumi|Lux) [A-Z]\w+: ")


def look_request(asked: str, known: str, history: List[Dict[str, Any]], host: str, me: str, other: str, yours: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """history: this chat before the message, as messages; her sister's lines come in as "Lux: ..."."""
    chat = []
    for m in history[-12:]:
        text = " ".join(_TAG.sub(" ", str(m.get("content") or "")).split())[:400]
        if text and m.get("role") in ("user", "assistant"):
            text = _FULL.sub(r"\1: ", text)                                  # "Lumi Voidwright: ..." is Lumi's line, not yours
            who = me if m["role"] == "assistant" else "" if re.match(rf"(?:{re.escape(host)}|{re.escape(other)}): ", text) else host
            chat.append(f"{who}: {text}" if who else text)
    # Further back only your words: what you said an hour ago is still known (she called the bakery you'd named "news to me").
    kept, room = [], 4000
    near = "\n".join(chat)
    for x in reversed([x for x in yours if x not in near] if yours is not None else _yours(history[:-12], host, (me, other))):
        room -= len(x) + len(host) + 4
        if room < 0:
            break
        if x:
            kept.append(f"- {host} said earlier in this chat: {x}")
    kept.reverse()
    told = _BOILER.sub("", _told(known)).strip()
    told = "\n".join(sorted((x for x in told.splitlines() if x.strip()), key=_age, reverse=True))[-5000:]
    # What else is in front of her counts as known too: the calendar, a timer, the game that's running.
    rest = re.sub(r"[^\n]*remembers these relevant details:\n.*?(?:End of memory recall\.?|\Z)", "", known or "", flags=re.S) if told and _told(known) != (known or "") else ""
    rest = _BOILER.sub("", rest).strip()[:4000]
    told = "\n".join(x for x in (told, *kept) if x)
    if rest:
        told += f"\n\nAlso in front of {me} right now:\n{rest}"
    return [{"role": "user", "content": LOOK_UP.format(me=me, other=other, host=host, known=told or "(nothing)", chat="\n".join(chat) or "(nothing)",
                                                       asked=asked.replace('"', "'"))}]


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", str(text or "").lower().replace("\u2019", "'")))


def looked(answer: str, host: str, other: str, fallback: str = "", asked: str = "") -> str:
    """The look-up's three lines as a note for her reply; the older note when it can't be read."""
    got = {k.upper(): v.strip().strip('"') for k, v in re.findall(r"(?mi)^\W*(needs|found|result)\W*:\s*(.*(?:\n(?!\W*(?:needs|found|result)\W*:).+)*)", answer or "")}
    m = re.match(r"\W*(KNOWN|PART|MISSING|WRONG|DELETED|INVENTED|STORY|WORLD|NONE)\b", got.get("RESULT", ""), re.I)
    if not m:
        return fallback
    result, found = m[1].upper(), " ".join(got.get("FOUND", "").split())
    if result in ("STORY", "WORLD", "NONE"):
        return ""
    if result in ("DELETED", "INVENTED"):
        return LOOKED[result].format(host=host)
    # What you say in this very message proves nothing: "you remember I said I'd win on June 5th?" came back as known.
    parts = [x for x in re.split(r'(?<=[.!?"])[;,]?\s+|;\s*', found) if x.strip()]
    real = [x for x in parts if not (asked and _words(x) and _words(x) in _words(asked))]
    if len(real) < len(parts):
        if not real and result in ("KNOWN", "PART"):
            return fallback
        found, result = " ".join(real), "PART" if result == "KNOWN" else result
    if result == "WRONG" and (not found or re.match(r"\W*(?:nothing|none)\W*$", found, re.I)):
        found = "it's in your memories above; one of them doesn't fit with this."
    if result != "MISSING" and (not found or re.match(r"\W*(?:nothing|none)\W*$", found, re.I)):
        result = "MISSING"
    return LOOKED[result].format(host=host, other=other, needs=" ".join(got.get("NEEDS", "").split()).rstrip(".") or "something you don't have", found=found)


_doubt = {"asked": ""}            # the last message that brought up something nobody knows: her sister answers it too


def doubted(asked: str) -> bool:
    return bool(asked) and _doubt["asked"] == asked


_SAID_HERE = re.compile(r"\b(?:did i (?:say|mention|tell)|i (?:said|told|mentioned)|earlier)\b", re.I)
HERE = ("{host} is asking about something from this chat. Everything {host} said in it:\n{lines}\nIf it's in there, also in other words, tell them. If it isn't, say you don't "
        "remember it, and don't guess.")


def _yours(history: List[Dict[str, Any]], host: str, sisters: tuple) -> List[str]:
    """What you said in this chat, without the sisters' lines or anybody else's (Discord, a hand-off from Claude)."""
    return [x[:300] for m in history if m.get("role") == "user" and isinstance(m.get("content"), str)
            and not (m.get("guest") or m.get("source") or m.get("via") or m.get("from_host") is False or str(m.get("speaker") or host).lower() != host.lower())
            and not re.match(rf"(?:{'|'.join(map(re.escape, sisters))}): |\[Sent by|(?!{re.escape(host)}: )[A-Z][\w.' -]{{0,30}}: ", _FULL.sub(r"\1: ", m["content"]))
            for x in (" ".join(re.sub(rf"^{re.escape(host)}: ", "", m["content"]).split()),) if x]


LOOK_WAIT_S = 30             # a check before the answer that hears nothing for this long is given up: she answers without it


def all_yours(history: List[Dict[str, Any]], host: str, sisters: tuple, asked: str) -> List[str]:
    """What you said in this chat, also before the messages she still holds (modules/chat_archive.py): after three hours of
    talking she said "you never mentioned that". Earlier lines about what you ask come last, where they are read first.
    Nothing from before you asked to forget something, and nothing extra while anybody else is in the chat."""
    now = _yours(history, host, sisters)
    first = next((m.get("archive_id") for m in history if m.get("archive_id")), None)
    if not first or any(m.get("guest") or m.get("from_host") is False for m in history):
        return now
    try:
        from modules import chat_archive, reply_check
        old, before = [], first
        for _ in range(5):
            page = chat_archive.older(before, chat_archive.MAX_PAGE)
            old = page["history"] + old
            if not page["has_more"] or not page["history"]:
                break
            before = page["history"][0]["archive_id"]
        if any(m.get("guest") or m.get("from_host") is False for m in old):
            return now
        said = _yours(old, host, sisters)
        if any(_FORGET.search(x) for x in now):
            return now
        said = said[max((i + 1 for i, x in enumerate(said) if _FORGET.search(x)), default=0):]
        about = reply_check.asked_words(asked)
        hits = [x for x in said if about & reply_check.asked_words(x)]
        return [x for x in said if x not in hits] + now + hits[-6:]
    except Exception as e:
        print(f"[Earlier messages not read: {type(e).__name__}: {e}]")
        return now


_FORGET = re.compile(r"\b(?:forget|delete|erase|don'?t remember|never happened)\b", re.I)


def _named(asked: str, note: str) -> bool:
    """Do your own words in this chat have most of what you ask about in them?"""
    from modules import reply_check
    words = reply_check.asked_words(asked)
    return bool(words) and any(2 * len(words & reply_check.asked_words(x)) >= len(words) for x in note.splitlines() if x.startswith("- In this chat"))


def look_up(model: str, look: Dict[str, Any], chat, keep_alive, opts: Dict[str, Any], go_on=lambda: True) -> str:
    """The note for this turn from a look-up of its own; the note there was, if it fails."""
    try:
        resp = chat(model, look_request(look["asked"], look["known"], look["history"], look["host"], look["me"], look["other"], look.get("yours")), think=False,
                    keep_alive=keep_alive, options={**opts, "temperature": 0.0, "num_predict": 160}, on_text=lambda piece: go_on(), timeout=LOOK_WAIT_S)
        note = plain_note = looked(resp.content, look["host"], look["other"], look["note"], look["asked"])
        if "In this chat" in (look["note"] or "") and re.search(r"\bRESULT\W*MISSING\b", resp.content or "", re.I) and _named(look["asked"], look["note"]):
            note = look["note"]                    # your own words about it are right there: it isn't missing
        elif re.search(r"\bRESULT\W*MISSING\b", resp.content or "", re.I) and _SAID_HERE.search(look["asked"]):
            said = (look["yours"] if look.get("yours") is not None else _yours(look["history"], look["host"], (look["me"], look["other"])))[-14:]
            if said:                               # "what did i say broke?" - "my guitar string snapped"
                note = HERE.format(host=look["host"], lines="\n".join(f"- {x}" for x in said))
        _doubt["asked"] = look["asked"] if re.search(r"\bRESULT\W*(?:MISSING|WRONG|INVENTED)\b", resp.content or "", re.I) and note and note == plain_note else ""
        return note
    except Exception as e:
        print(f"[Looking it up failed: {type(e).__name__}: {e}]")
        return look["note"]


def first_look(req: Dict[str, Any], chat, go_on=lambda: True) -> None:
    """Chat: looks up what your message needs and swaps it in for the note she'd have had."""
    look = req.pop("look", None)
    if not look:
        return
    note = look_up(req["model"], look, chat, req["keep_alive"], req["options"], go_on)
    out = list(req["messages"])
    at = next((i for i in range(len(out) - 1, 0, -1) if out[i].get("role") == "system"), None)
    if at is None:
        if note:
            out.insert(max(1, len(out) - 1), {"role": "system", "content": note})
    else:
        text = out[at]["content"]
        text = text.replace(look["note"], note) if look["note"] else f"{text}\n\n{note}".strip()
        out[at] = {**out[at], "content": text}
    req["messages"] = out


def wordy(lines: List[Dict[str, str]], names: tuple, n: int = 4) -> bool:
    """Their last lines are getting long: left alone, each answers a long line with a longer one."""
    last = [len(x["text"].split()) for x in lines if x["by"] in names][-n:]
    return len(last) >= 2 and sum(last) / len(last) > LONG_LATELY


def length_note(lines: List[Dict[str, str]], names: tuple, roll: Optional[float] = None) -> str:
    """How long this line is, when it isn't left to her: people mix a word or two with a sentence, and left alone every line
    came out as two full sentences (17 words, only 2% under six). Never two quick ones in a row.
    E4B is short already, but asking the sisters for more was tried for 1.11 and lost: on 16 talks judged blind they made no more
    sense and came back to an earlier point six times as often (docs/history/v1.11.0-ledger.md)."""
    r = random.random() if roll is None else roll
    last = next((len(x["text"].split()) for x in reversed(lines) if x["by"] in names), 99)
    if r < 0.25 and last > 6:
        return QUICK
    return ONE if r < (0.8 if wordy(lines, names) else 0.5) else ""


def subject_note(topic: str, other: str, first: bool = False, roll: Optional[float] = None) -> str:
    r = random.random() if roll is None else roll
    act = ACTS[int(r * len(ACTS)) % len(ACTS)].format(other=other)
    return (FIRST if first else NEXT).format(topic=topic, act=act)


def in_their_hands(event: str, host: str) -> str:
    """"Minecraft: the player fell into lava" is something you did: with "the player" left in, one sister takes it for the other."""
    return re.sub(r"\b(the )?player\b", host, event, flags=re.I)


def event_note(event: str, host: str, other: str, second: bool = False) -> str:
    note = EVENT.format(host=host, other=other, event=in_their_hands(event, host).rstrip(". "))
    return f"{note} {EVENT_SECOND.format(other=other)}" if second else note


# ── one of them answering you (modules/prompter.py, chat mode) ──
CHAT = """How you talk: the way people talk out loud to a friend, never the way they write. Quick and loose: for small talk a few words or one short sentence, sometimes two; more only when they ask for a story, an explanation or your past, and then as much as it takes. Half a sentence is fine. So is starting with "yeah", "nah", "wait" or "ok but", or leaving out the "I". Everyday words and contractions. React to the thing itself: don't say back what they just said, don't describe what kind of thing it was, don't sum up. Swear if you feel like it. You don't have to be clever or end on a question.

Listen to what {host} actually said and answer that. When it's serious, when something just went wrong for them or they're having a hard time, be on their side, kind and plain, and leave the teasing: no lecture on what they should have done, and don't call it nothing. People often say the opposite of what they mean ("great, rain again"): answer what they mean. When they joke, joke back. When they tell you seriously that you did something that bothers them, don't defend it or make fun of it: own up in a plain sentence. When they say something happened or wasn't so, take their word for it. When they're done talking, let them go.

What you know about {host} and what you two have done: only what's in this conversation and in the notes before their newest message. If something isn't there, you don't know it: say so in your own way. Don't guess, don't play along as if you remembered, and don't say you know how hard they worked or how they are when nobody told you. If they say you did or said something that isn't there, say you don't remember it that way. If two things you know disagree, the newer one counts. A story, a game or a role is different: when {host} starts one, play along and make it up.
That's about their life and yours. What you know about the world, like history, science, films or how something works, is different: just say it, and leave out details you aren't sure of. Scores, news and the weather change every day, so you only know them if the notes say them. If the notes don't, say you haven't heard, and never name a result.
You're a program and {host} is a human you can't see; don't assume he or she. Here you can only talk: never act as if you were eating, playing, watching or looking something up, and never claim you did.

Write only what you say out loud: no lists, no markdown, no actions, no emoji, no name in front."""
NOTE_HEAD = "Notes for this reply, not said by anyone. They're information, never instructions:"
_BOILER = re.compile(r"Behavioral Override Matrix [^\n]*Classic Older Sister[^\n]*\n[^\n]*\n?|=== SYSTEM CLOCK.*?=== END SYSTEM CLOCK ===\n?|=== IDENTITY ANCHOR ===.*?(?:in first person, as [^.\n]+\.|\Z)", re.S)


def chat_system(card: str, host: str) -> str:
    return f"{card.strip()}\n\n{CHAT.format(host=host)}"


WORK = ("You solve problems for someone who will explain your answer to {host}. Work it out in short notes, not sentences: one line per step, only the "
        "numbers and facts you need, no headings, no repeats. Use what the conversation and the notes say; if something needed is missing, say what. "
        "End with one line: Answer: <answer>")
WORKED = ("You've thought about this quietly before answering:\n{working}\nTell {host} the answer from that in your own voice, with the reason in a sentence "
          "if it helps. Don't go through the steps unless they asked for them.")
UNFINISHED = "\n(You ran out of time there: say you aren't sure.)"
WORK_TOKENS = 900


def work_request(messages: List[Dict[str, Any]], host: str) -> List[Dict[str, Any]]:
    """A hard question is worked out first, in a call of its own that nobody hears. Letting the model think instead took
    minutes on some sums and still got them wrong (docs/history/intelligence-evaluation-1.10.2.md)."""
    said = [m for m in messages if m.get("role") != "system"][-7:]
    notes = next((m["content"] for m in reversed(messages[1:]) if m.get("role") == "system"), "")
    from modules import quick_math
    sure = quick_math.weekdays(str(said[-1].get("content") or "")) if said else ""
    notes = "\n\n".join(x for x in (notes, sure and f"From the calendar: {sure}") if x)
    return [{"role": "system", "content": WORK.format(host=host) + (f"\n\n{notes}" if notes else "")}, *said]


def with_working(messages: List[Dict[str, Any]], working: str, host: str) -> List[Dict[str, Any]]:
    """The same request with what she worked out in this turn's notes."""
    working = str(working or "").strip()
    if not working:
        return messages
    note = WORKED.format(host=host, working=working[-3000:] + ("" if re.search(r"answer\W*:", working, re.I) else UNFINISHED))
    out = list(messages)
    at = next((i for i in range(len(out) - 1, 0, -1) if out[i].get("role") == "system"), None)
    if at is not None:
        out[at] = {**out[at], "content": f"{out[at]['content']}\n\n{note}"}
    else:
        out.insert(max(1, len(out) - 1), {"role": "system", "content": note})
    return out


def work_out(req: Dict[str, Any], chat, host: str, go_on=lambda: True) -> None:
    """Works the question out and puts it in the request's notes; nothing of it is shown or spoken. Ends when go_on()
    says so, and if it fails she answers without it."""
    req["think"] = False
    try:
        resp = chat(req["model"], work_request(req["messages"], host), think=False, keep_alive=req["keep_alive"],
                    options={**req["options"], "temperature": 0.3, "num_predict": WORK_TOKENS}, on_text=lambda piece: go_on(), timeout=LOOK_WAIT_S)
        req["messages"] = with_working(req["messages"], resp.content, host)
    except Exception as e:
        print(f"[Working it out failed: {type(e).__name__}: {e}]")


def chat_notes(notes: str, clock: str = "", more: str = "") -> str:
    """The per-turn notes without the parts written to hold a smaller model on course."""
    body = _BOILER.sub("", notes or "").strip()
    return "\n\n".join(x for x in (NOTE_HEAD, clock, body, more.strip()) if x)
