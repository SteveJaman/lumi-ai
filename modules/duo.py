"""Duo: Lumi and Lux in the same conversation as you.

Nobody has a turn. After each line both of them bid to speak, from their own reasons, and so does
silence (modules/director.py). While one is being heard, the other already has her words: she picks
what she wants to say, writes it, and says it when the floor is free, or cuts in at the end of a
sentence, or drops it because something changed. Now and then the listener lets out a laugh or a
groan over the line. Text goes straight from one to the other; nothing is transcribed.

- An exchange: you say something, Lumi answers, Lux joins in if she has something, and they carry on
  for a few lines before it's yours again. After some quiet one of them may start (DuoStream).
- A session: `!duo <minutes>m <topic>` or "Pick a topic" in the chat. They talk on their own until
  the time is up, moving between subjects. Say something whenever you like: they answer and go on.
- A message naming one of them is hers alone; naming both, they judge who answers (`judge`).
- Barge-in, typing, `!duo stop`, "stop", Do Not Disturb, Gaming Mode or leaving Duo stops them. The
  chat keeps only what was said out loud (modules/heard.py).
- "Talk to each other" in the chat (`!duo off` / `!duo on`) is remembered: off, they only answer you.
- How much they start by themselves is yours to set: `!duo initiative off|low|normal|high`
  (modules/duo_settings.py). LUMI_DUO_STREAM=0 turns everything they start off.

A line's length, targets and pacing are in modules/room_manager.py.
"""

from __future__ import annotations

import functools
import json
import os
import random
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from modules import persona_registry as _reg
from modules import company, conversation, director, latency_probe, perception, provenance, reply_check, room_manager, shadow

# Duo's two: Lumi and Lux, by the speaker keys history uses ("lumi", "shadow").
NAMES = {_reg.speaker_of(e.id): e.display for e in _reg.all_entries() if e.id in ("lumi", "lux")}
_PAIR = ("lumi", "lux")


def _other(speaker: str) -> str:
    """Her sister's Duo key ("shadow" for Lumi, "lumi" for Lux)."""
    return _reg.duo_key(_reg.other(speaker).id)
_NAMES_RE = _reg.names_alternation(_PAIR)                       # "lumi|lux"


def _lux_words() -> str:
    """Every way a message starts by calling Lux: her name, her speaker key, her aliases."""
    e = _reg.require("lux")
    words = {e.display.lower(), e.speaker, *e.aliases} - {""}
    return "|".join(r"\s+".join(map(re.escape, w.split())) for w in sorted(words, key=len, reverse=True))


COMEBACK_CHANCE = 0.5
_ADDRESSED = re.compile(r"^\s*(?:(?:hey|yo|ok|okay|well|so|um+|uh+|oh|and|but|alright|now)[\s,]+){0,2}"
                        r"(?:" + _lux_words() + r")\b(?=\s*[,:!?]|\s*$|\s+(?:what|how|why|do|are|can|"
                        r"could|would|will|tell|you|your|please|pls|explain|say|talk|give|show)\b)",
                        re.I)
_run = {"n": 0}                   # a newer conversation (or stop) retires the older one
_active = {"n": 0}                # conversations running or waiting for their turn
_lock = threading.Lock()
_conv = threading.Lock()          # held by the one conversation that's talking: never two at once
HANDOFF_WAIT_S = 45.0             # a new one waits this long for a retired one to stop


def stream_on() -> bool:
    """The stream room: long exchanges, dead-air filler, topic anchor (LUMI_DUO_STREAM=0 turns it off)."""
    return os.environ.get("LUMI_DUO_STREAM", "1") != "0"


def running() -> bool:
    return _active["n"] > 0


def addressed_to_shadow(text: str) -> bool:
    return bool(_ADDRESSED.match(text or ""))


# ---- who you're talking to: one name answers alone; both names, they judge ----
_BOTH = re.compile(r"\b(?:both of you|you both|you two|y'?all|you guys|girls|sisters|ladies)\b", re.I)


def named(text: str) -> str:
    """Who your message names: "lumi", "shadow", "both" (both names, or "you two") or ""."""
    t = _reg.normalize_names(text)
    pos = _reg.first_named(t, _PAIR)
    lumi, lux = "lumi" in pos, "lux" in pos
    if (lumi and lux) or _BOTH.search(t):
        return "both"
    return "lumi" if lumi else "shadow" if lux else ""


JUDGE_TEXT = ("{host} said this in a group chat with two AI sisters, Lumi (the older, dry one) and Lux (the "
              "bratty younger one):\n\"{text}\"\n\nRead the whole sentence: who is being asked, told, "
              "teased or talked about? Decide who should answer.\n"
              "- A question to both of them, or one comparing them (\"who's better at X\"): both answer.\n"
              "- \"Lux, tell Lumi she's wrong\": Lux answers first, and Lumi answers back.\n"
              "- \"Lumi, is Lux annoying you?\": only Lumi; Lux is just mentioned.\n"
              "Answer with JSON only: "
              "{{\"lumi\": true or false, \"lux\": true or false, \"first\": \"lumi\" or \"lux\"}}")
# "Lumi and Lux, ...", "Lux & Lumi:", "hey you two, ...": spoken to both of them, no judging needed.
_BOTH_OPENING = re.compile(r"^\s*(?:(?:hey|hi|yo|ok(?:ay)?|so|well|alright)[\s,]+)?(?:"
                           r"(?:" + _NAMES_RE + r")\s*(?:,|and|&|\+)\s*(?:" + _NAMES_RE + r")|you two|both of you|y'?all|girls|ladies)\b",
                           re.I)
# "Lux, tell Lumi ...": the one told answers first, the one it's for answers back.
_RELAY = re.compile(r"\b(?:tell|ask|remind|warn|say to)\s+(" + _NAMES_RE + r")\b", re.I)
# "Lux cooks better than Lumi": compared, so both have something to say.
_COMPARED = re.compile(r"\b(?:" + _NAMES_RE + r")\b.{0,60}\b(?:than|versus|vs\.?)\s+(?:" + _NAMES_RE + r")\b",
                       re.I)


def judge(text: str, model: str, chat_fn: Optional[Callable] = None) -> List[str]:
    """Both of them were named: who answers, in order (["lumi", "shadow"], ["shadow"], ...).
    One short model call reads the sentence; if it fails, both answer, the first one named first."""
    t = _reg.normalize_names(text)
    pos = _reg.first_named(t, _PAIR)
    first_named = "shadow" if "lux" in pos and pos["lux"] < pos.get("lumi", 1 << 30) else "lumi"
    fallback = [first_named, _other(first_named)]
    relay = _RELAY.search(t)
    if relay:
        told = "shadow" if relay.group(1).lower() == "lumi" else "lumi"   # the one asked to pass it on
        order = [told, _other(told)]
        print(f"\033[90m[Duo] passed on; {' then '.join(NAMES[k] for k in order)} answer\033[0m")
        return order
    if _BOTH_OPENING.match(t) or _COMPARED.search(t):
        print(f"\033[90m[Duo] said to both; {' then '.join(NAMES[k] for k in fallback)} answer\033[0m")
        return fallback
    try:
        if chat_fn is None:
            from modules.llm_providers import chat_sync
            chat_fn = lambda m: chat_sync(model, m, think=False, keep_alive="5m",   # noqa: E731
                                          options={"temperature": 0.0, "num_predict": 40})
        raw = getattr(chat_fn([{"role": "user", "content": JUDGE_TEXT.format(host=_host(), text=text[:500])}]),
                      "content", "") or ""
        got = json.loads(re.search(r"\{.*?\}", raw, re.S).group(0))
        want = {"lumi": bool(got.get("lumi")), "shadow": bool(got.get("lux"))}
        if not any(want.values()):
            return fallback
        first = "shadow" if str(got.get("first", "")).lower() == "lux" else "lumi"
        if not want[first]:
            first = _other(first)
        order = [first] + [k for k in ("lumi", "shadow") if k != first and want[k]]
        print(f"\033[90m[Duo] both named; {' then '.join(NAMES[k] for k in order)} answer\033[0m")
        return order
    except Exception as e:
        print(f"\033[90m[Duo] couldn't judge who answers ({type(e).__name__}); both do\033[0m")
        return fallback


ADDRESSED_NOTE = {
    "solo": ("{host} is talking to you, {name}, and only you: answer what {host} just asked. Don't comment "
             "on {other}'s last line or talk to {other}; this reply is for {host}."),
    "second": ("{host} asked both of you. {other} has already answered; now give {host} your own answer, "
               "and react to {other}'s only if it fits."),
}


def addressed_note(order: List[str], speaker: str = "lumi") -> str:
    """The line for her chat reply when you named who you were talking to ("" otherwise)."""
    if not order or speaker not in order:
        return ""
    other = NAMES[_other(speaker)]
    kind = "solo" if order == [speaker] else "second" if order[-1] == speaker and len(order) > 1 else ""
    return ADDRESSED_NOTE[kind].format(host=_host(), name=NAMES[speaker], other=other) if kind else ""


def second_answer(signals, model: str, speaker: str, asked: str, chat_fn: Optional[Callable] = None,
                  block: bool = False) -> None:
    """You named both and both answer: the second one answers you too, after her sister."""
    other = NAMES[_other(speaker)]
    host = _host()
    turns = [(speaker, f"{host} asked both of you: \"{asked[:300]}\". {other} has answered. Give {host} your "
                       f"own answer, and react to {other}'s if it fits.", room_manager.REPLY, "User")]
    _spawn((signals, model, turns, _start(), getattr(signals, "speech_epoch", 0), _users(signals), chat_fn), block)


def speaker_of(msg: Dict[str, Any]) -> str:
    return "shadow" if msg.get("speaker") == "shadow" else "lumi"


# ---- who said what, to whom ----
# Every chat line in Duo is attributed before either sister sees it: "user", "lumi" or
# "shadow" said it, to "user", "lumi", "shadow" or "both". Duo lines store their addressee
# (entry["to"], from the turn's target); your messages are read for a name; Lumi's own replies
# are to you. Each sister then sees the conversation from her own side ("You (to Lux)",
# "Lux (to you)", "Anthony (to both of you)"), so she never takes her sister for you.
_TARGET_KEY = {"User": "user", "Lumi": "lumi", "Lux": "shadow"}
_SKIP_SOURCES = ("command", "sdk_event", "watchdog_event", "announce_event", "stream")


def said_by(msg: Dict[str, Any]) -> str:
    """"user", "lumi" or "shadow" ("" for lines that aren't part of the conversation)."""
    role = msg.get("role")
    if role == "user":
        return "user"
    if role == "assistant":
        return speaker_of(msg)
    return ""


def said_to(msg: Dict[str, Any]) -> str:
    """Who a line was for: "user", "lumi", "shadow" or "both"."""
    to = msg.get("to")
    if to in ("user", "lumi", "shadow", "both"):
        return to
    if msg.get("role") == "user":
        text = str(msg.get("content") or "")
        if addressed_to_shadow(text):
            return "shadow"
        who = named(text)                           # one name: hers; both: both
        if who:
            return who
        return "both" if shadow.duo_on() else "lumi"
    return "user"                                   # her replies to you, unless stored otherwise


_ABOUT_ME = re.compile(r"\b(?:i|i'm|i've|i'd|i'll|my|me|myself)\b", re.I)
_YOU = re.compile(r"\b(?:you|you're|you've|you'd|you'll|your|yours|yourself|'em)\b", re.I)
_TO_HER = re.compile(r"\b(?:big sis|sis|sister|old lady|kiddo|princess|brat|thanks|thank you|shut up)\b", re.I)
TO_HOST_LINES = 4            # how many lines after yours can still be meant for you


def with_listener(lines: List[Dict[str, str]], host: str, me: str = "") -> List[Dict[str, str]]:
    """The same lines, a sister's marked "Lux (to Sam)" where she's comforting or advising you. Unmarked, the other one took
    "they'd be lucky to have you" for herself and said thanks. Only after you said something about yourself, up to the first line
    that is for her sister. me: whoever reads them; her own lines stay as they are."""
    out, left = [], 0
    for x in lines:
        text = str(x["text"]).replace("\u2019", "'")
        if x["by"] == host:
            left = TO_HOST_LINES if _ABOUT_ME.search(text) else 0
        elif x["by"] in NAMES.values() and left:
            other = NAMES["lumi" if x["by"] == NAMES["shadow"] else "shadow"]
            if re.search(rf"\b{re.escape(other)}\b", text) or _TO_HER.search(text):
                left = 0
            else:
                left -= 1
                if _YOU.search(text) and x["by"] != me:
                    x = {**x, "by": f"{x['by']} (to {host})"}
        out.append(x)
    return out


def _name(key: str, host: str, viewer: str = "") -> str:
    if viewer and key == viewer:
        return "you"
    if key == "both":
        return "both of you" if viewer else "both of them"
    return host if key == "user" else NAMES.get(key, key)


def attributed(history: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """The conversation as {by, to, text}, oldest first."""
    out = []
    for m in history:
        text = m.get("content")
        by = said_by(m)
        if not by or m.get("hidden") or not isinstance(text, str) or m.get("source") in _SKIP_SOURCES:
            continue
        text = re.sub(r"^\[(?:Shadow Lumi|Lux)\]\s*", "", text).strip()
        if m.get("role") == "user" and m.get("guest") and m.get("by"):        # somebody else on Discord, not you
            by, text = str(m["by"]), re.sub(rf"^{re.escape(str(m['by']))}:\s*", "", text)
        if text:
            out.append({"by": by, "to": said_to(m), "text": text})
    return out


CONTEXT_LINES = 8      # the exchange in front of her; what came before is in the scene notes


def transcript(history: List[Dict[str, Any]], host: str, n: int = CONTEXT_LINES, viewer: str = "") -> str:
    """The last n lines as "[Lux]: ...", "[Lumi]: ...", "[Anthony]: ..." (the speaker's real name,
    hers included, so she never loses track of which lines were hers)."""
    return "\n".join(f"[{_name(a['by'], host)}]: {a['text'][:400]}" for a in attributed(history)[-n:])


def last_line_note(history: List[Dict[str, Any]], host: str, viewer: str, build: bool = True) -> str:
    """One line on who spoke last and to whom, so she answers the right person."""
    lines = attributed(history)
    if not lines:
        return ""
    last = lines[-1]
    if last["by"] == viewer:
        return "The last line was yours."
    by = _name(last["by"], host)
    to = _name(last["to"], host, viewer)
    note = f"The last line was said by {by}, to {to}."
    if last["by"] != "user":
        note += f" {by} said it, not {host}: answer {by} as {by}."
    else:
        note += f" {by} hasn't followed all of it: say it so someone who just walked in would understand."
    said = " ".join(last["text"].split())[:300]
    # Build on it: the line just said is the one to answer, not the whole transcript again.
    note += f'\n{by} just said: "{said}"'
    if not build:                                   # she has her own idea for this line
        return note
    note += (f'\nBuild on that line: answer what {by} actually said (her point, '
             f"question or jab), then add one new thing of your own (a fact, a comeback, a question, a "
             f"twist) so the conversation moves forward. Don't restate the conversation.")
    return note


IDENTITY = {
    "lumi": ("You are Lumi, the older sister; Lux is younger. You are talking to your sister Lux and the user {host}. DO NOT refer to "
             "yourself as Lux. DO NOT refer to yourself in the third person. The one you're talking to is "
             "'Lux', never 'Lumi'; you both know who's who, so most lines need no name."),
    "shadow": ("You are Lux, the younger sister; Lumi is older, by a day and an age. You are talking to your sister Lumi and the user {host}. DO NOT refer to "
               "yourself as Lumi. DO NOT refer to yourself in the third person. The one you're talking to is "
               "'Lumi', never 'Lux'; you both know who's who, so most lines need no name."),
}

# Said positively: a small model copies words it's told not to use ("don't say X" primes X).
VOICE = {
    "lumi": ("Your voice: calm and dry, a little amused. You notice the odd detail others miss. You tease "
             "with a straight face and mean the kind things. Plain finished sentences. You sound nothing like Lux."),
    "shadow": ("Your voice: quick, bold and mischievous, all in on whatever you just decided. You exaggerate, "
               "you bargain, you change your mind out loud, and when you care it slips out sideways. You sound "
               "nothing like Lumi."),
}
OWN_WORDS = ("Use your own words and start your line your own way, not the way {other} or anyone "
             "before you started theirs. Say something a person could picture: a comparison, a reason, a plan, a what-if. "
             "What you and {other} have said or done together is only what's in this conversation and your notes. "
             "The fun is in what you think, not in twisting the last line's words. Finish every sentence. Only spoken words: no actions, no narration.")

# Ollama sampling for Duo lines: new words instead of the same phrase three lines running. Only
# here: code, JSON tool calls and chat replies repeat names and identifiers on purpose.
PENALTIES = {"frequency_penalty": 0.5, "presence_penalty": 0.5, "repeat_penalty": 1.15}

# Opening fillers. Lux may use them now and then; Lumi never does, and nobody opens the way a
# recent line did (that's how one "Ehh, like," turned into every line starting with it).
_TIC = re.compile(r"^\s*((?:(?:e+h+|u+h+|u+m+|ugh|hmph|like|so|well|okay|ok|oh|yeah)[,.!?…-]*\s+)+)", re.I)
_NOT_LUMI = re.compile(r"^(?:e+h+|u+h+|u+m+|ugh|hmph|like)$")     # Lux's fillers, never Lumi's


def opener_tic(line: str) -> str:
    """The run of filler words a line opens with ("ehh like"), lowercased; "" if none."""
    m = _TIC.match(line or "")
    return " ".join(re.findall(r"[a-z]+", m.group(1).lower())) if m else ""


def strip_tics(line: str, speaker: str, signals, n: int = 4) -> str:
    """Drop an opening filler run when it isn't her voice (Lumi) or a recent line opened with it."""
    tic = opener_tic(line)
    if not tic:
        return line
    recent = [opener_tic(str(m.get("content") or "")) for m in list(getattr(signals, "history", []) or [])[-n:]
              if m.get("role") == "assistant"]
    first = tic.split()[0]
    if (speaker == "lumi" and _NOT_LUMI.match(first)) or any(r and r.split()[0] == first for r in recent):
        rest = line[_TIC.match(line).end():].lstrip(" ,.-…")
        if len(rest.split()) >= 2:
            return rest[:1].upper() + rest[1:]
    return line


def persona(speaker: str, host: str) -> str:
    base = _reg.persona_transform(speaker, "pre_prompt", {"host": host})["system"]   # her own prompt file
    other = NAMES[_other(speaker)]
    return (f"{base}\n\nThis is a three-way conversation: {host}, you, and {other} (your {_reg.other(speaker).sibling}, a "
            f"separate voice). Speak only your own line as {NAMES[speaker]}. Never write {other}'s or "
            f"{host}'s lines. Talk to {other} directly, as \"you\": when the topic is which of you, "
            f"it means you and {other}, not {host}. Call {host} by name or \"they\". Every line below "
            f"starts with who said it: [{NAMES[speaker]}] lines are yours, [{other}] lines are {other}'s, "
            f"and only [{host}] lines are from {host}. Never take {other} for {host} or answer {other}'s "
            f"words as if {host} said them.\n\n"
            f"{IDENTITY[speaker].format(host=host)}\n\n"
            f"{VOICE[speaker]} {OWN_WORDS.format(other=other)}")


def clean(text: str, speaker: str, host: str, turn: str = "") -> str:
    """One speaker's line: no thinking, no name label, nothing written for someone else, cut to
    the turn type's length (room_manager.LIMITS; an unknown type gets REPLY's)."""
    max_sentences, max_words = room_manager.LIMITS.get(turn) or room_manager.LIMITS[room_manager.REPLY]
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    t = _reg.persona_transform(speaker, "post_response", {"text": t, "labels": True})["text"]   # "Lumi:", "[Lumi]:"
    t = re.sub(r"^\s*\(you are (?:writing|generating) this line\)\s*", "", t, flags=re.I)
    others = [re.escape(host), _reg.other(speaker).label_re]
    # "Cereal first.\n\nLux thinks milk first." : her sister's answer isn't hers to give.
    t = re.split(rf"\n\s*(?:\[[a-z ]+\]\s*)?(?:{others[1]})(?:['\u2019]s\b|\s+(?:thinks|says|said|would|wants|likes|prefers|believes|argues|goes|is|has)\b)", t, flags=re.I)[0]
    who = "|".join(others)            # a line written for someone else: "\nLux:" or "[Lux]:" anywhere
    t = re.split(rf"(?:^|\n)\s*\**(?:{who})\**\s*:|\[(?:{who})\]\s*:", t, flags=re.I)[0]
    t = re.sub(r"\s*(?<![\s\d])\s*[—–]\s*(?=[^\s\d.!?,…\"])", ", ", t)       # spoken, a dash is a comma; and it's a habit of the model's
    t = _drop_actions(_brackets(" ".join(t.split()))).strip().lstrip(":;, ")
    if len(t) > 1 and t[0] in '"“' and t[-1] in '"”' and not re.search(r'["“”]', t[1:-1]):
        t = t[1:-1].strip()                           # the whole line in quotation marks; "Almost" is a messy word keeps its own
    if len(re.findall(r'["“”]', t)) % 2:              # one without its partner, at either end
        t = t.strip('"“” ')
    t = re.sub(r"^((?:\[[^\]]{1,40}\]\s*)+)[:;,]+\s*", r"\1 ", t).replace("]  ", "] ")      # "[calm]: It was" -> "[calm] It was"
    if turn == room_manager.BACKCHANNEL:
        return " ".join(t.split()[:max_words]).rstrip(",;:")
    kept, words = [], 0
    for sentence in re.split(r"(?<=[.!?])(?<!\.\.\.)(?<!…)\s+", t):     # "so... typical" is one sentence
        count = len(sentence.split())
        if kept and (words + count > max_words or len(kept) >= max_sentences):
            break
        kept.append(" ".join(sentence.split()[:max_words]))
        words += count
    kept = [k for k in kept if k]
    while len(kept) > 1 and trails_off(kept[-1]):     # "...ending on." "And then..." -> the finished part
        kept.pop()
    return " ".join(kept).strip()


_ACTION = re.compile(r"(^|[.!?…,—-]\s*|\s)\*([^*]{1,60})\*(?=\s*(?:$|[A-Z\"'.,!?…\[]))")
_ACTION_PAREN = re.compile(r"\((?:\w+ly\s+)?(?:smirk|grin|laugh|sigh|pout|wink|roll|shrug|giggl|snort|cross|lean|look|glare|"
                           r"huff|paus|whisper|mutter|smil|chuckl|gasp|groan|gestur)\w*[^)]{0,50}\)", re.I)


def _brackets(t: str) -> str:
    """Only real voice tags stay in brackets: "[Anthony], look" loses its brackets, "[glancing]" goes."""
    from modules.emotion_tags import canonical_in

    def one(m):
        inner = m.group(1).strip()
        if canonical_in(m.group(0)):
            return m.group(0)
        follows = t[m.end():m.end() + 1]
        before = t[:m.start()].rstrip()[-1:]
        kept = (follows and follows in ",?!'") or before.isalnum() or before == ","
        return inner if kept and len(inner.split()) <= 4 else " "
    return re.sub(r"\[([^\]]*)\]", one, t)


_STAGE = re.compile(r"^(?:\w+ly\s+)?(?:(?:smirk|grin|laugh|sigh|pout|wink|shrug|giggl|snort|huff|whisper|mutter|smil|chuckl|gasp|groan|gestur|yawn|nod)|"
                    r"(?:roll|cross|lean|look|glar|paus|point|wav|tilt|rais|star|blink|flick|stick|throw|clap)(?:s|es|ed|ing)\b)", re.I)   # "the whole *point*" isn't one


def _no_action(m) -> str:
    """"I'm *thriving*, and" stresses a word, so it stays; "Fine *smirks*." is a stage direction."""
    before, after = m.string[:m.start()].rstrip()[-1:], m.string[m.end():m.end() + 1]
    stressed = (m.group(1).isspace() and before.isalnum() or m.group(1).strip() == ",") and after and after in ",.!?…" and not _STAGE.match(m.group(2))
    return m.group(1) + (m.group(2) if stressed else "")


def _drop_actions(t: str) -> str:
    """"*smirks* Fine." is "Fine.": she speaks, she doesn't narrate. *Emphasis* keeps its word."""
    if not _ACTION.fullmatch(t.strip()):
        t = _ACTION.sub(_no_action, t)
    return re.sub(r"\s{2,}", " ", _ACTION_PAREN.sub("", t).replace("*", "")).strip()


_TRAIL = re.compile(r"(?:\.\.\.|…|—|–|-|,|;|:)\W*$")


def trails_off(line: str) -> bool:
    """The line stops partway: it ends on "...", a dash or a comma, not a finished sentence."""
    return bool(_TRAIL.search((line or "").strip().strip('"“”*) ')))


def _host() -> str:
    from constants import HOST
    return getattr(HOST, "name", "the user")


_NUM_PREDICT = {room_manager.BACKCHANNEL: 16, room_manager.SNIPE: 60, room_manager.REPLY: 110,
                room_manager.MONOLOGUE: 320}
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _scene_lines(speaker: str) -> str:
    """What the two of them have been on about (director.SCENE), for a talk longer than she can see."""
    scene, other = director.SCENE, _other(speaker)
    out = []
    if scene.stance.get(speaker):
        out.append(f"Where you stand on this: {scene.stance[speaker]}")
    if scene.stance.get(other):
        out.append(f"Where {NAMES[other]} stands: {scene.stance[other]}")
    host = _host()
    talked = [t for sp, t in list(scene.recent)[-6:] if sp != "user"]
    if len(talked) >= 4 and sum(host.lower() in t.lower() for t in talked) >= 3:
        out.append(f"You've both gone on about {host} enough: leave {host} out of this line.")
    if len(scene.past) > 1:
        out.append("Earlier you two talked about: " + " / ".join(scene.past[-4:-1]))
    phrases = scene.worn_phrases()
    if phrases:
        out.append("Never say these again, they're used up: " + ", ".join(f'"{p}"' for p in phrases))
    worn = scene.worn()
    habit = scene.opening_habit(speaker)
    if habit:
        habit = "you\", \"You're\" or \"You'd" if habit == "you" else habit
        out.append(f"Your last lines keep starting with \"{habit[:1].upper() + habit[1:]}\". Start this one with something else.")
    if worn:
        out.append("These words are worn out by now, say it another way: " + ", ".join(worn))
    return "\n".join(out)


def _recall(speaker: str, signals, history: list, wanted: bool) -> str:
    """Her own memories, when they can matter: you just spoke, or she wants to bring something up.
    Not for every line of banter, where they'd only get in the way."""
    mem = getattr(signals, "memory", None)
    if mem is None or not hasattr(mem, "recall_block") or company.audience(signals):
        return ""
    if not wanted and not any(m.get("role") == "user" for m in history[-3:]):
        return ""
    try:                                            # recalled here: the hook itself never searches
        query = "\n".join(str(m.get("content") or "") for m in history[-4:])
        return mem.recall_block(_reg.persona_of(speaker), query)
    except Exception:
        return ""


_facts: Dict[str, tuple] = {}      # speaker -> (what it was recalled for, her memories): the same until you say something or they move on
_ABOUT_PAST = re.compile(r"(?<!in )\b(backstory|lore|your (?:past|history|origin|story)|where (?:did|do) you (?:two )?come from|before you (?:met|came))\b", re.I)


def _known(speaker: str, signals, history: list) -> str:
    """All her memories for the short prompt. It tells her this is all she knows, so they have to be there on every
    line; looked up again only when you've spoken or the subject changed, which also keeps her prompt the same."""
    return "\n".join(x for x in _known_parts(speaker, signals, history) if x)


KNOWN_FOR_S, NEW_FACTS = 1800.0, 8                 # how long the memories at the top of her prompt stay as they are, and how many newer ones fit below


def _known_parts(speaker: str, signals, history: list) -> tuple:
    """(the memories at the top of her prompt, the ones looked up since). The model keeps what it has read up to the first
    change: with other memories at the top it read the whole talk again, 4 s before she could answer (docs/performance.md).
    So the top stays, and what's new goes into the notes of this line. Not when somebody else can hear, or when a memory
    was changed or deleted: then the top is written anew at once."""
    heard = (company.audience(signals), getattr(getattr(signals, "memory", None), "version", 0))
    key = (_users(signals), director.SCENE.topic, *heard)
    was = _facts.get(speaker)
    if was and was[0] == key:
        return was[1], was[2]
    now = _recall(speaker, signals, history, True)
    if was and was[0][2:] == heard and was[1] and time.monotonic() - was[3] < KNOWN_FOR_S:
        there = {x.strip() for x in was[1].splitlines()}
        new = [x for x in now.splitlines() if x.strip() and x.strip() not in there]
        if len(new) <= NEW_FACTS:
            _facts[speaker] = (key, was[1], "\n".join(new), was[3])
            return was[1], _facts[speaker][2]
    _facts[speaker] = (key, now, "", time.monotonic())
    return now, ""


def _move_note(speaker: str, instruction: str, move, host: str) -> str:
    """What this line is for, when there's a reason to say so. Mostly there isn't: she answers what was said."""
    other = NAMES[_other(speaker)]
    if room_manager.WIND_DOWN_TEXT.format(host=host) in instruction:
        return f"You two are winding down now. One short last line, then it's {host}'s turn."
    if move is not None and move.kind == "react":
        moment = next((e for e in perception.FIELD.recent() if e.id == move.event_id), None)
        if moment is not None:
            director.SCENE.moment = (moment.text[:220], director.SCENE.lines)
            return conversation.event_note(moment.text[:220], host, other, second=perception.FIELD.reactions(moment.id) > 0)
        return instruction
    if move is not None and move.kind == "topic":
        gone = f"{host} has gone quiet. " if instruction.startswith(f"{host} has gone quiet") else ""
        if move.own:
            from modules import inner_life
            return gone + inner_life.bring_up(move.own, other, host)
        return gone + (conversation.subject_note(move.subject, other, first=bool(gone)) if move.subject else instruction)
    if move is not None and move.kind != "open":
        return ""
    if instruction.startswith("Start talking with"):
        return conversation.subject_note(director.SCENE.topic or "whatever is on your mind", other, first=True)
    if instruction.startswith(room_manager.DEAD_AIR_TEXT.format(host=host, other=other)[:40]):
        return f"{host} has gone quiet. Say something to {other}, or to {host}."
    if instruction.startswith("Jump in"):
        return f"{host} was talking to {other}. You have something to add."
    if " asked both of you" in instruction:
        return f"{host} asked you both, and {other} has answered. Now your own answer."
    return ""                                      # you're talking to her, or her sister is: the line itself says it


def _plain_messages(speaker: str, signals, instruction: str, turn: str, target: str, move=None, heard_only=None, model: str = "") -> list:
    """The short prompt and the conversation as real turns (modules/conversation.py)."""
    host, me, other = _host(), NAMES[speaker], NAMES[_other(speaker)]
    others = company.others_in_voice(signals)          # they hear every line: only what was said there, and nothing about you
    history = list(reply_check.readable(company.shared(signals, list(signals.history))))
    if heard_only and history:
        history[-1] = {**history[-1], "content": " ".join(heard_only) + " (you cut her off here)"}
    card = conversation.lumi_card(host) if speaker == "lumi" else shadow.persona_prompt(host, plain=True)
    from modules import autonomy
    extra, passing = [], [conversation.feeling(autonomy.prompt_lines(speaker), other)]      # what passes goes below the talk: at the top it makes the model read all of it again
    asked = _last_user_text(signals)
    if _ABOUT_PAST.search(asked) and any(m.get("role") == "user" for m in history[-4:]):
        extra.append(_reg.persona_transform(speaker, "pre_prompt", {"host": host, "system": "", "want_lore": True}).get("lore_block") or "")
    if director.SCENE.done:
        passing.append("Already talked about, and done with: " + " / ".join(director.SCENE.done[-8:]))
    seen = "" if others else perception.FIELD.prompt_block(_reg.persona_of(speaker))
    if others:
        extra.append(f"You're in a Discord voice channel and {', '.join(others[:8])} can hear every word. Nothing about {host}'s private life.")
    if seen:
        passing.append(conversation.in_their_hands(seen, host))
    lines = [{"by": _name(a["by"], host), "text": a["text"][:600]} for a in attributed(history)]
    note = _move_note(speaker, instruction, move, host)
    top, new = _known_parts(speaker, signals, history)
    known = "\n".join(x for x in (top, new) if x)
    if new:
        passing.append(conversation.also_known(new, host))
    after = next((i for i, x in enumerate(reversed(lines)) if x["by"] == host), 99)      # her lines since you spoke
    from modules import inner_life
    mine = _own_side(speaker, lines, move, host, after == 0)
    hers = bool(mine) and after == 0 and inner_life.about_them(asked, host, mine)       # her own notes answer it; they never count as something she knows about you
    recall = conversation.recall_note(asked, known, history, host) if after < 2 and not hers and not director.SCENE.play else ""
    if recall and after == 1 and lines[-1]["by"] != me:          # told the same twice, they take turns saying "I don't know"
        recall = conversation.AFTER_HER.format(host=host, other=other)
    elif after == 1 and lines[-1]["by"] != me:
        recall = conversation.ALREADY.format(host=host, other=other)
    if 1 <= after <= 5 and conversation.doubted(asked) and not director.SCENE.play:
        recall = f"{recall} {conversation.NOT_SO.format(host=host, other=other)}".strip()
    theirs = conversation.THEIRS.format(host=host, other=other, me=me) \
        if lines and lines[-1]["by"] == other and "?" in lines[-1]["text"] and 1 <= after <= 5 else ""
    marked = with_listener(lines, host, me)
    if not theirs and marked and marked[-1]["by"] == f"{other} (to {host})":
        theirs = conversation.TO_THEM.format(host=host, other=other, me=me)
    if not theirs and after == 2 and lines[-1]["by"] == other and (director.SCENE.gentle() or host in lines[-1]["text"]) and re.search(r"\byou(?:'re|r|'ll|'d)?\b", lines[-1]["text"], re.I) and not re.search(rf"\b{me}\b", lines[-1]["text"]):
        theirs = conversation.TO_THEM.format(host=host, other=other, me=me)
    if after < 2 and _EACH.search(asked):
        theirs = "\n".join(x for x in (theirs, conversation.EACH.format(host=host, other=other)) if x)
    if after == 0 and not recall and not hers and not director.SCENE.gentle() and not director.SCENE.leaving and not director.SCENE.play:
        recall = conversation.call_note(model, asked, host, " ".join(x["text"] for x in lines[-7:-1]))
    short = "" if turn == room_manager.MONOLOGUE or target == "User" or note or director.SCENE.gentle() or (lines and lines[-1]["by"] == host) \
        else conversation.length_note(lines, (me, other))
    return [{"role": "system", "content": conversation.system(card, host, other, top,
                                                              "\n\n".join(x for x in extra if x))},
            *conversation.turns(marked, me, [x for x in (*passing, note, mine, recall, theirs, _around(host, other, move), short) if x])]


def _own_side(speaker: str, lines: list, move, host: str, asked: bool = False) -> str:
    """What she already thinks about this, or has open on it, from earlier talks (modules/inner_life.py). Not while you're
    having a hard time or in a game, and not on top of something that has just happened."""
    scene = director.SCENE
    if scene.gentle() or scene.leaving or scene.play or (move is not None and move.kind == "react"):
        return ""
    from modules import inner_life
    if move is not None and move.own:
        return ""                                  # the note on this line already has it
    said = ([move.subject or move.topic] if move is not None and move.kind == "topic" else []) + [x["text"] for x in lines[-3:]]
    return inner_life.block(_reg.persona_of(speaker), said[-1:] if asked else said, host, fresh=asked, asked=asked and inner_life.about_them(lines[-1]["text"], host, lines[-1]["text"]))


_EACH = re.compile(r"\b(?:each of you|both of you|one \w+ each|\w+ (?:argument|answer|word|guess|pick|reason) each|from (?:each|both))\b|\byou (?:two|both)\b[^.!]*\?", re.I)


_OWN_NEWS = re.compile(r"\b(?:i|i'm|im|i've|my|me|we|our)\b", re.I)        # you're telling them something about yourself


def _around(host: str, other: str, move) -> str:
    """What this moment is about, when she could take it wrong: you're having a hard time, or the last lines were
    about something that happened to you."""
    if director.SCENE.leaving:
        return conversation.LEAVING.format(host=host)
    if director.SCENE.away and not director.SCENE.gentle() and director.SCENE.gentle_lines < 2:
        return conversation.AWAY.format(host=host)
    if director.SCENE.gentle():
        return conversation.GENTLE.format(host=host, other=other)
    if director.SCENE.play and (move is None or move.kind != "react"):
        return conversation.PLAY.format(host=host)
    if move is not None and move.kind == "react":
        return ""
    text, at = director.SCENE.moment
    if not text or not 0 < director.SCENE.lines - at <= 4:
        last = next(((i, t) for i, (sp, t) in enumerate(reversed(list(director.SCENE.recent))) if sp == "user"), None)
        if last and last[0] < 4 and _OWN_NEWS.search(last[1]):
            return conversation.SOFT.format(host=host)
        return ""
    return conversation.WHOSE.format(host=host, other=other, event=conversation.in_their_hands(text, host).rstrip(". "))


def _messages(speaker: str, signals, instruction: str, turn: str, target: str, move=None, heard_only=None,
              model: str = "") -> list:
    """heard_only: she's cutting in, so she knows just these sentences of the last line."""
    if conversation.plain(model):
        return _plain_messages(speaker, signals, instruction, turn, target, move, heard_only, model)
    host = _host()
    others = company.others_in_voice(signals)
    history = list(reply_check.readable(company.shared(signals, list(signals.history))))
    if heard_only and history:
        history[-1] = {**history[-1], "content": " ".join(heard_only) + " (you cut her off here)"}
    block = _recall(speaker, signals, history, bool(move is not None and move.recall))
    system = _reg.persona_transform(speaker, "pre_prompt",
                                    {"host": host, "system": persona(speaker, host), "memory_block": block})["system"]
    from modules import autonomy                    # how she feels about her sister (Milestone 4)
    for extra in (autonomy.prompt_lines(speaker), "" if others else perception.FIELD.prompt_block(_reg.persona_of(speaker)),
                  _scene_lines(speaker), room_manager.target_line(target) if target else ""):
        if extra:
            system += "\n\n" + extra
    if stream_on() or director.SCENE.active():
        system += "\n" + room_manager.STREAM_TEXT.format(host=host)
        topic = director.SCENE.topic or room_manager.ROOM.current_topic
        if topic and not (move is not None and move.topic):
            system += "\n" + room_manager.topic_line(topic)
    ask = room_manager.TURN_TEXT.get(turn, room_manager.TURN_TEXT[room_manager.REPLY])
    if move is not None and move.kind == "topic":        # what came before stays behind: seen, it leaks into the new subject
        note, seen = "That subject is finished. Leave its words and jokes there.", 1
    else:
        note = last_line_note(history, host, speaker, build=move is None or move.kind in ("open", "answer", "shot"))
        seen = director.SCENE.lines_on_topic(CONTEXT_LINES)
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"The conversation so far:\n{transcript(history, host, seen, viewer=speaker)}\n\n"
                                        f"{note}\n{instruction} {ask}\n\n"
                                        f"Write only your next line, as {NAMES[speaker]}:\n[{NAMES[speaker]}]:"}]


def say(speaker: str, signals, model: str, instruction: str, chat_fn: Optional[Callable] = None,
        turn: str = "", target: str = "", on_sentence: Optional[Callable[[str], None]] = None,
        move=None, heard_only=None) -> str:
    """One line from `speaker`. With on_sentence (a monologue), each finished sentence is handed
    over as soon as the model has written it; the whole cleaned line is returned at the end."""
    host = _host()
    plain = conversation.plain(model)
    if plain and turn != room_manager.MONOLOGUE:
        turn = room_manager.REPLY                 # she decides how long it is
    messages = _messages(speaker, signals, instruction, turn, target, move, heard_only, model)
    sent = {"n": 0, "plain": plain, "kind": conversation.called_for(_last_user_text(signals)) if signals.history and signals.history[-1].get("role") == "user" else "", "buf": "", "opening": move is not None and move.kind == "topic",
            "to_user": target == "User" or (move is not None and move.kind in ("callback", "soften"))}
    _thinking(signals, speaker)
    try:
        if plain and chat_fn is None and signals.history and signals.history[-1].get("role") == "user":
            messages = _looked_up(speaker, signals, model, messages, host)
            messages = _worked_out(signals, model, messages, host)
        return _say(speaker, signals, model, instruction, chat_fn, turn, on_sentence, host, messages, sent)
    finally:
        _thinking(signals, "")


def _looked_up(speaker: str, signals, model: str, messages: list, host: str) -> list:
    """You just said something that may depend on what she knows: that's looked up first, as in chat."""
    asked = _last_user_text(signals)
    history = list(reply_check.readable(list(signals.history)))
    from modules import inner_life
    known = _known(speaker, signals, history)
    own = inner_life.block(_reg.persona_of(speaker), [asked], host, mark=False, asked=True)
    if own and inner_life.about_them(asked, host, own):
        return messages                                # it's about the two of them, and her own note is in front of her
    note = conversation.recall_note(asked, known, history, host)
    if not conversation.wants_look(asked, history, note):
        return messages
    from modules.llm_providers import chat_sync
    epoch, me = getattr(signals, "speech_epoch", 0), NAMES[speaker]
    before = [{"role": "assistant" if a["by"] == speaker else "user", "content": a["text"] if a["by"] == speaker else f"{_name(a['by'], host)}: {a['text']}"}
              for a in attributed(history)[:-1]]
    new = conversation.look_up(model, {"note": note, "asked": asked, "known": known, "history": before, "yours": conversation.all_yours(history[:-1], host, ("Lumi", "Lux"), asked), "host": host, "me": me, "other": NAMES[_other(speaker)]},
                               chat_sync, "5m", conversation.options(), lambda: getattr(signals, "speech_epoch", 0) == epoch)
    last = messages[-1]
    text = str(last.get("content") or "")
    text = text.replace(f"({note})", f"({new})" if new else "").strip() if note and f"({note})" in text else f"{text}\n({new})" if new else text
    return [*messages[:-1], {**last, "content": text}]


def _worked_out(signals, model: str, messages: list, host: str) -> list:
    """You just asked her a sum or a riddle: she works it out before she answers, as in chat."""
    from modules import router
    last = signals.history[-1] if signals.history else {}
    if last.get("role") != "user" or not router.to_work_out(_last_user_text(signals)):
        return messages
    from modules.llm_providers import chat_sync
    epoch = getattr(signals, "speech_epoch", 0)
    req = {"model": model, "messages": messages, "keep_alive": "5m", "options": conversation.options(model)}
    conversation.work_out(req, chat_sync, host, lambda: getattr(signals, "speech_epoch", 0) == epoch)
    return req["messages"]


def _thinking(signals, speaker: str) -> None:
    """signals.duo_thinking: who is writing a Duo line right now (lumi_status "thinking" with her
    speaker, so the floating pet and the chats show her thinking)."""
    try:
        if getattr(signals, "duo_thinking", "") != speaker:
            signals.duo_thinking = speaker
    except Exception:
        pass


def _worth_saying(sentence: str, speaker: str, signals, messages: list) -> bool:
    """A sentence of a longer speech, checked on its own: it's spoken as it's written, so it can't be sent back."""
    return not (borrowed(sentence, signals, speaker) or director.SCENE.repeats(sentence, speaker)
                or invented(sentence, signals, speaker, messages))


def _say(speaker, signals, model, instruction, chat_fn, turn, on_sentence, host, messages, sent) -> str:
    said = []                                     # the sentences of a speech that were passed on

    def pass_on(sentence: str) -> None:
        if sentence and _worth_saying(sentence, speaker, signals, messages):
            sent["n"] += 1
            said.append(sentence)
            on_sentence(sentence)

    def on_text(piece: str) -> None:              # stream: pass on each complete sentence
        latency_probe.mark("first_token")
        if on_sentence is None:
            return
        sent["buf"] += piece or ""
        parts = _SENTENCE_END.split(sent["buf"])
        for done in parts[:-1]:
            line = clean(done, speaker, host, room_manager.SNIPE)
            if sent["n"] < room_manager.LIMITS[room_manager.MONOLOGUE][0]:
                pass_on(line)
        sent["buf"] = parts[-1]

    try:
        if chat_fn is None:
            from modules.llm_providers import chat_sync
            n = _NUM_PREDICT.get(turn, 110)
            chat_fn = lambda m, on_text=None: chat_sync(model, m, think=False, keep_alive="5m",   # noqa: E731
                                                         options={"num_predict": n, **(conversation.options(model, sent.get("kind", "")) if sent.get("plain")
                                                                  else {"temperature": 0.9, **PENALTIES})},
                                                         on_text=on_text)
        try:
            resp = chat_fn(messages, on_text=on_text) if on_sentence else chat_fn(messages)
        except TypeError:                         # a chat_fn that can't stream: split it afterwards
            resp = chat_fn(messages)
            if on_sentence:
                on_text(getattr(resp, "content", "") or "")
        line = clean(getattr(resp, "content", "") or "", speaker, host, turn)
        if on_sentence and sent["buf"].strip() and sent["n"] < room_manager.LIMITS[room_manager.MONOLOGUE][0]:
            pass_on(clean(sent["buf"], speaker, host, room_manager.SNIPE))
        if turn == room_manager.MONOLOGUE and line:
            line = " ".join(said) if on_sentence else \
                " ".join(x for x in _split(line) if _worth_saying(x, speaker, signals, messages))
        if turn in (room_manager.SNIPE, room_manager.REPLY) and _is_filler(line) and not sent.get("plain"):
            # "Sure, sure sure." is her catchphrase, not a snipe: ask once for a real line.
            retry = messages + [{"role": "assistant", "content": line},
                                {"role": "user", "content": "That's filler. Give the actual comeback: one sentence "
                                                            "that answers what was said, no \"sure\"."}]
            better = clean(getattr(chat_fn(retry), "content", "") or "", speaker, host, turn)
            line = better if better and not _is_filler(better) else line
        spoken_live = turn not in (room_manager.SNIPE, room_manager.REPLY)   # backchannel, or a monologue already spoken
        if not spoken_live and line:
            line = conversation.once(_checked(line, speaker, signals, messages, chat_fn, host, sent["to_user"]),
                                     [str(m.get("content") or "") for m in list(signals.history)[-6:]]) if sent.get("plain") else \
                _revise(line, speaker, signals, messages, chat_fn, turn, host, sent["opening"], sent["to_user"])
        if (turn == room_manager.MONOLOGUE and line and not sent.get("plain")
                and room_manager.sentences(line) < room_manager.MIN_MONOLOGUE_RETRY):
            more = " ".join(x for x in _split(_expand(messages, line, speaker, chat_fn))
                            if _worth_saying(x, speaker, signals, messages))
            for sentence in _split(more):
                if on_sentence:
                    on_sentence(sentence)
            line = f"{line} {more}".strip() if more else line
        return line
    except Exception as e:
        print(f"\033[90m[Duo] {NAMES[speaker]} had nothing: {type(e).__name__}: {e}\033[0m")
        return ""


MAX_REWRITES = 3


def _notes(messages: list) -> str:
    """The memories in this line's prompt."""
    system = str(messages[0].get("content") or "") if messages else ""
    at = max(system.find("remembers these relevant details"), system.find("What you know: only what's written here."))
    last = str(messages[-1].get("content") or "") if len(messages) > 1 else ""
    new = last.find(conversation.ALSO[:30])
    return "\n".join(x for x in (system[at:] if at >= 0 else "", last[new:] if new >= 0 else "") if x)


def _given(signals, speaker: str, messages: list = (), about: str = ""):
    """Everything a claim of hers may rest on: her notes, both sisters' own files, what's on screen, what was said."""
    host = _host()
    items = [("persona:" + _reg.persona_of(sp), _own_file(sp, host)) for sp in ("lumi", "shadow")]
    items += [("notes", _notes(messages)), ("event", about), ("event", perception.FIELD.prompt_block())]
    from modules import inner_life
    items += [("notes", "\n".join(f"- {t}" for t in inner_life.evidence(_reg.persona_of(speaker))))]
    items += [("host" if m.get("role") == "user" else _reg.persona_of(speaker_of(m) or "lumi"), str(m.get("content") or ""))
              for m in list(getattr(signals, "history", []) or [])[-30:] if m.get("role") in ("user", "assistant")]
    items += [("host" if sp == "user" else _reg.persona_of(sp), t) for sp, t in list(director.SCENE.recent)]
    return provenance.evidence(items, host=host)


@functools.lru_cache(maxsize=4)
def _own_file(speaker: str, host: str) -> str:
    text = _reg.persona_transform(speaker, "pre_prompt", {"host": host})["system"]
    return f"{text}\n{shadow.lore_block(host)}" if speaker == "shadow" else text


def invented(line: str, signals, speaker: str = "lumi", messages: list = (), to_user: bool = False, given=None) -> str:
    """How to put it right when the line tells a past, a habit or a fact that nothing she was given backs; "" when it's fine.
    Jokes, moods, what-ifs and a story you asked for are hers to make up (modules/provenance.py)."""
    last = next((m for m in reversed(list(getattr(signals, "history", []) or [])[-3:]) if m.get("role") == "user"), None)
    host = _host()                                 # "they slept in a cave for three days": who, with your name in the line before?
    near = next((str(m.get("content") or "") for m in reversed(list(getattr(signals, "history", []) or [])[-1:])), "")
    if re.search(rf"\b{re.escape(host)}\b", f"{near} {line}", re.I) and not to_user:
        line = re.sub(r"\b(?:they|he|she)(?=(?:['\u2019](?:ve|d|s))?\s+(?:\w+ly |just |once |even )?(?:did|had|have|has|was|were|went|got|slept|said|told|made|\w{2,}ed)\b)", host, line, flags=re.I)
    found = provenance.judge(line, given if given is not None else _given(signals, speaker, messages),
                             speaker=_reg.persona_of(speaker),
                             context={"asked": str((last or {}).get("content") or ""), "to": "host" if to_user else "sister"})
    if found.ok or found.about == _reg.persona_of(speaker) and not re.search(
            rf"\b(?:you|your|yours|we|us|our|{NAMES[_other(speaker)]}|{re.escape(_host())})\b", found.span, re.I):
        return ""                                  # a tall tale about herself alone is who she is ("I once got stuck in a vending machine")
    return found.soften_hint


def _problem(line: str, speaker: str, signals, turn: str, messages: list = (), to_user: bool = False) -> tuple:
    """(what's wrong with this line, how to ask for a better one), or ("", "")."""
    other = NAMES[_other(speaker)]
    phrase = borrowed(line, signals, speaker)
    if phrase and not copies_recent(line, signals):
        return "borrowed", (f"\"{phrase}\" is {other}'s, not yours. Say it again entirely in your own words and your "
                            "own voice, starting differently.")
    again = "" if phrase else repeats_self(line, signals, speaker) or director.SCENE.repeats(line, speaker)
    if again:
        return "repeat", f"You already said \"{again}\". Say something new, in different words, starting differently."
    untrue = invented(line, signals, speaker, messages, to_user)
    if untrue:
        return "invented", untrue
    if echoes_last(line, signals, speaker):          # told to be brief, a small model parrots the last line
        return "echo", ("Don't hand her words back as a question. Give your own take in one or two finished "
                        "sentences: answer it, tease her, or add something new.")
    left = reply_check.mentions(line, reply_check.dropped(getattr(signals, "history", []) or []))
    if left:
        return "dropped", "That subject is closed. Say something that has nothing to do with it."
    if trails_off(line):
        return "trails", "You trailed off. Say it as one finished sentence."
    if copies_recent(line, signals):
        return "copy", "That repeats a line already said. Answer it in your own words with something new."
    if not to_user and same_point(line, speaker):
        return "same", ("That point was already made earlier in this talk, in other words. Leave it behind and go on from "
                        "there: what follows from it, a different example, or another side of the subject.")
    if turn == room_manager.REPLY and stream_on() and len(line.split()) < room_manager.SHORT_REPLY_WORDS:
        return "short", room_manager.TOO_SHORT_REPLY
    return "", ""


def _salvage(kind: str, line: str, speaker: str, signals, messages: list = ()) -> str:
    """The same problem twice: keep the part that's fine, or say nothing."""
    if kind == "borrowed":
        return drop_borrowed(line, signals, speaker)
    if kind == "repeat":
        return " ".join(x for x in _split(line) if not repeats_self(x, signals, speaker)
                        and not director.SCENE.repeats(x, speaker)).strip()
    if kind == "invented":
        return " ".join(x for x in _split(line) if not invented(x, signals, speaker, messages)).strip()
    return "" if kind in ("trails", "copy", "dropped", "same") else line


def prune(line: str) -> str:
    """Drop what doesn't need a rewrite: a sentence either of them already said, and a question on the end
    when the last lines ended in one too ("Want a soda?" went back and forth for a minute)."""
    past = [t for sp, t in director.SCENE.recent if sp != "user"]
    said = {_plain(x) for t in past for x in _split(t)}
    parts = _split(line)
    kept = [x for x in parts if _plain(x) not in said or len(_plain(x).split()) < 2]
    if len(kept) > 1 and kept[-1].rstrip().endswith("?") and any(t.rstrip().endswith("?") for t in past[-2:]):
        kept.pop()
    return " ".join(kept) if len(kept) != len(parts) else line


def _again(messages: list, ask: str) -> list:
    """The same request with a correction added. Her rejected draft isn't quoted back: a small model
    that sees it in the conversation writes it again."""
    last = messages[-1]
    return messages[:-1] + [{**last, "content": f"{last['content']}\n\n{ask}"}]


CHECKED = {"lines": 0, "again": 0, "dropped": 0, "why": {}}      # how often a line needed a second try (scripts, `!perf`)


def _wrong(line: str, speaker: str, signals, messages: list, to_user: bool) -> str:
    """The few things a line from the short prompt is still checked for: they're wrong whatever the style.
    How it's put is hers."""
    if director.SCENE.word_for_word(line) \
            or director.SCENE.repeats(line, speaker, openings=False) or copies_recent(line, signals):
        return "repeat"
    if invented(line, signals, speaker, messages, to_user):
        return "invented"
    if reply_check.mentions(line, reply_check.dropped(getattr(signals, "history", []) or [])):
        return "dropped"
    return "trails" if trails_off(line) else ""


def _checked(line: str, speaker: str, signals, messages: list, chat_fn: Callable, host: str, to_user: bool) -> str:
    """Her line, or a second try at it, or nothing. The same request again: it's never told what was wrong,
    since quoting a slip is how it gets repeated."""
    CHECKED["lines"] += 1
    for attempt in (1, 2):
        line = drop_self_address(line, speaker)
        why = _wrong(line, speaker, signals, messages, to_user) if line else "empty"
        if not why:
            return line
        CHECKED["why"][why] = CHECKED["why"].get(why, 0) + 1
        print(f"\033[90m[Duo] {NAMES[speaker]} tries again ({why}): {line[:90]}\033[0m")
        if attempt == 1:
            CHECKED["again"] += 1
            line = clean(getattr(chat_fn(messages), "content", "") or "", speaker, host, room_manager.REPLY)
    CHECKED["dropped"] += 1
    keep = [x for x in _split(line) if not _wrong(x, speaker, signals, messages, to_user)] if line else []
    return " ".join(keep).strip()


def _revise(line: str, speaker: str, signals, messages: list, chat_fn: Callable, turn: str, host: str,
            opening: bool = False, to_user: bool = False) -> str:
    """Her draft, checked before she says it: each kind of problem is sent back once."""
    tidy = lambda t: prune(drop_nod(drop_self_address(strip_tics(t, speaker, signals), speaker), signals))   # noqa: E731
    line, tried = tidy(line), set()
    while line:
        kind, ask = _problem(line, speaker, signals, turn, messages, to_user)
        if not kind and opening and "question" not in tried and line.endswith("?") and len(_split(line)) == 1:
            kind, ask = "question", "Open with what you think about it and why, in one or two sentences. Not a question."
        if not kind:
            break
        if kind in tried or len(tried) >= MAX_REWRITES:
            line = _salvage(kind, line, speaker, signals, messages)
            break
        tried.add(kind)
        print(f"\033[90m[Duo] {NAMES[speaker]} rewrites ({kind}): {line[:90]}\033[0m")
        keep = kind in ("short", "trails", "invented")            # these fix her draft; the others need a new one
        retry = messages + [{"role": "assistant", "content": line}, {"role": "user", "content": ask}] if keep \
            else _again(messages, ask)
        better = tidy(clean(getattr(chat_fn(retry), "content", "") or "", speaker, host,
                            room_manager.REPLY if kind == "echo" else turn))
        if kind == "short" and len(better.split()) <= len(line.split()):
            break
        if better and not _is_filler(better):
            line = better
        else:
            line = _salvage(kind, line, speaker, signals, messages)
            break
    if line and len(director.SCENE.repeats(line, speaker).split()) > 2:      # what was kept can itself be an old line
        line = _salvage("repeat", line, speaker, signals, messages)
    return vary_opener(line, signals, host, speaker).lstrip(" :;,") if line else ""       # her label went, its colon stayed


_FILLER = re.compile(r"^(?:\W*(?:sure|whatever|ok(?:ay)?|fine|mhm|m+hm|yeah|uh-?huh|right|e+h+|huh|hmph|oh|what|lux|lumi|big sis)\W*)+$", re.I)


def _is_filler(line: str) -> bool:
    return bool(_FILLER.match(line or ""))


def _plain(text: str) -> str:
    text = re.sub(r"\[[^\]]*\]|<[^>]*>", " ", str(text or "")).lower().replace("’", "'")
    return " ".join(re.findall(r"[a-z0-9']+", text))


def _stem(word: str) -> str:
    return re.sub(r"(?:ing|ed|es|s|e)$", "", word) if len(word) > 4 else word


# ---- the same point in other words ----
SAME_POINT = 0.79                 # cosine, nomic-embed-text: from here on two lines say the same thing (unrelated ones: about 0.62)
_vectors: Dict[str, Any] = {}
_vectors_down = {"until": 0.0}


def _vectors_of(texts: list) -> list:
    """Their vectors (about 35 ms a line on the CPU, less on the card), kept for the talk. [] when there are none to be had."""
    if os.environ.get("LUMI_DUO_MEANING", "1") == "0" or time.time() < _vectors_down["until"]:
        return []
    new = [t for t in dict.fromkeys(texts) if t not in _vectors]
    try:
        if new:
            from modules.researcher import embed
            if len(_vectors) > 600:
                _vectors.clear()
                new = list(dict.fromkeys(texts))
            for t, v in zip(new, embed(new, timeout=3.0)):
                size = sum(x * x for x in v) ** 0.5 or 1.0
                _vectors[t] = [x / size for x in v]
        return [_vectors[t] for t in texts]
    except Exception as e:                       # no embedding model: the word checks still stand
        _vectors_down["until"] = time.time() + 300
        print(f"\033[90m[Duo] can't compare meanings for now: {type(e).__name__}\033[0m")
        return []


def same_point(line: str, speaker: str) -> bool:
    """She made this point before in this talk, or her sister did a while ago (what her sister just said is what she's answering)."""
    past = [(sp, t) for sp, t in director.SCENE.recent if sp != "user"]
    past = [t for i, (sp, t) in enumerate(past) if sp == speaker or i < len(past) - 2]
    past = [_plain(t) for t in past if len(_plain(t).split()) >= 6]
    mine = _plain(line)
    if len(mine.split()) < 6 or not past:
        return False
    vecs = _vectors_of([mine] + past)
    return any(sum(a * b for a, b in zip(vecs[0], v)) >= SAME_POINT for v in vecs[1:])


_COMMON = set("""a an the and or but so to of in on at for with is are was were be been it it's its i i'm
im you you're your me my we us they them he she her his this that that's there here what how why who
not no do don't does did just like really very too all can't cant can will would could should have has
had get got go going oh ok okay yeah well um uh""".split())


def borrowed(line: str, signals, speaker: str = "", n: int = 6) -> str:
    """A phrase from one of the last n lines said by someone else that `line` says again: four
    words in a row (two of them not small words), or the same first three words. "" if none."""
    words = _plain(line).split()
    if len(words) < 3:
        return ""
    for m in list(getattr(signals, "history", []) or [])[-n:]:
        if m.get("role") != "assistant" or (speaker and speaker_of(m) == speaker):
            continue
        theirs = _plain(m.get("content")).split()
        if len(theirs) >= 3 and words[:3] == theirs[:3]:
            return " ".join(words[:3])
        grams = {tuple(theirs[i:i + 4]) for i in range(len(theirs) - 3)}
        for i in range(len(words) - 3):
            g = tuple(words[i:i + 4])
            if g in grams and sum(w not in _COMMON for w in g) >= 2:
                return " ".join(g)
    return ""


def repeats_self(line: str, signals, speaker: str, n: int = 6) -> str:
    """Four words in a row (two not small words) from one of her own recent lines. "" if none."""
    words = _plain(line).split()
    for m in list(getattr(signals, "history", []) or [])[-n:]:
        if m.get("role") != "assistant" or speaker_of(m) != speaker:
            continue
        mine = _plain(m.get("content")).split()
        grams = {tuple(mine[i:i + 4]) for i in range(len(mine) - 3)}
        for i in range(len(words) - 3):
            g = tuple(words[i:i + 4])
            if g in grams and sum(w not in _COMMON for w in g) >= 2:
                return " ".join(g)
    return ""


def echoes_last(line: str, signals, speaker: str) -> bool:
    """"Lumi's beef bulgogi?": a short question that only hands the last line's words back."""
    words = [w for w in _plain(line).split() if w not in _COMMON]
    if not line.rstrip().endswith("?") or len(_plain(line).split()) > 9 or not words:
        return False
    for m in reversed(list(getattr(signals, "history", []) or [])):
        if m.get("role") == "assistant" and speaker_of(m) == speaker:
            return False                        # her own line came last
        if m.get("role") in ("assistant", "user") and isinstance(m.get("content"), str):
            theirs = set(_plain(m["content"]).split())
            stems = {w.rstrip("s") for w in theirs}
            return sum(w in theirs or w.rstrip("s") in stems for w in words) / len(words) >= 0.6
    return False


def drop_self_address(line: str, speaker: str) -> str:
    """"Lumi, one moment?" from Lumi: she doesn't talk to herself. Her own name as the opening
    address is dropped (kept if nothing would be left)."""
    own = _reg.by_speaker(speaker).address_re
    m = re.match(rf"^\s*(?:hey\s+|oh\s+)?{own}\s*[,!?.:]+\s*", line or "", re.I)
    if not m:
        return line
    rest = line[m.end():]
    return rest[:1].upper() + rest[1:] if len(rest.split()) >= 2 else line


def drop_borrowed(line: str, signals, speaker: str = "") -> str:
    """The line without its sentences that borrow someone else's phrase ("" if that's all of it)."""
    keep = [s for s in _split(line) if not borrowed(s, signals, speaker)]
    return " ".join(keep).strip()


def copies_recent(line: str, signals, n: int = 6) -> bool:
    """True when `line` repeats one of the last n chat lines: the same words again (2+ words),
    a long line nearly copied, or a line that opens with a recent line and tacks on more."""
    import difflib
    mine = _plain(line)
    words = len(mine.split())
    if words < 2:
        return False
    for m in list(getattr(signals, "history", []) or [])[-n:]:
        theirs = _plain(m.get("content"))
        if not theirs:
            continue
        if mine == theirs:
            return True                              # "Lumi's cool and collected?" twice
        if len(theirs.split()) >= 3 and mine.startswith(theirs):
            return True                              # her line, then more of the same
        # "No, you're dumb." answering "You're dumb." is a comeback, not a copy (under 5 words)
        if words >= 5 and (mine in theirs or difflib.SequenceMatcher(None, mine, theirs).ratio() >= 0.85):
            return True
    return False


# How a small model starts agreeing or objecting, whatever the subject. Fine once.
_NOD = re.compile(r"^\s*(you[\u2019']?re (?:so |totally |absolutely )?(?:right|not wrong)|you have a point|fair enough|"
                  r"that[\u2019']?s fair|no fair|not fair|fair point)\b(?!-\w)(?: about (?:that|it))?\s*[,.!;:—–-]+\s*(?:but |and )?", re.I)


def drop_nod(line: str, signals, n: int = 8) -> str:
    """"You're right, chaos is the fuel" again: just "Chaos is the fuel"."""
    m = _NOD.match(line or "")
    if not m or not any(_NOD.match(str(x.get("content") or "")) for x in list(getattr(signals, "history", []) or [])[-n:]
                        if x.get("role") == "assistant"):
        return line
    rest = line[m.end():].strip()
    return rest[:1].upper() + rest[1:] if len(rest.split()) >= 4 else line


def vary_opener(line: str, signals, host: str, speaker: str = "") -> str:
    """Drop a name off the front when it's becoming a habit: yours once the last two lines opened with
    it, her sister's once her own last line did."""
    recent = [m for m in list(getattr(signals, "history", []) or [])[-8:] if m.get("role") == "assistant"]

    def without(name: str) -> str:
        m = re.match(rf"^((?:\s*\[[^\]]*\])*)\s*{re.escape(name)}\s*[,!:—-]+\s*(.+)$", line or "", re.S | re.I)
        rest = m.group(2).strip() if m else ""
        return f"{m.group(1)} {rest[:1].upper()}{rest[1:]}".strip() if len(rest.split()) >= 2 else line

    opens = lambda m, name: re.match(rf"^\W*(?:\[[^\]]*\]\s*)?{re.escape(name)}\b", m.get("content") or "", re.I)   # noqa: E731
    if host and len(recent) >= 2 and all(opens(m, host) for m in recent[-2:]):
        line = without(host)
    if speaker:
        mine = [m for m in recent if speaker_of(m) == speaker][-2:]
        if any(opens(m, NAMES[_other(speaker)]) for m in mine):
            line = without(NAMES[_other(speaker)])
    return line


def _split(text: str) -> list:
    return [s for s in _SENTENCE_END.split((text or "").strip()) if s.strip()]


def _expand(messages: list, line: str, speaker: str, chat_fn: Callable) -> str:
    """An assigned monologue came back under three sentences: ask once more for the rest
    (room_manager.TOO_SHORT). Returns only the new sentences."""
    need = room_manager.MIN_MONOLOGUE - room_manager.sentences(line)
    msgs = messages + [{"role": "assistant", "content": line},
                       {"role": "user", "content": room_manager.TOO_SHORT}]
    try:
        more = getattr(chat_fn(msgs), "content", "") or ""
    except Exception as e:
        print(f"\033[90m[Duo] couldn't stretch the monologue: {type(e).__name__}\033[0m")
        return ""
    more = clean(more, speaker, _host(), room_manager.MONOLOGUE)
    said = {s.strip().lower() for s in _split(line)}
    kept = [s for s in _split(more) if s.strip().lower() not in said]     # no repeats
    room = room_manager.LIMITS[room_manager.MONOLOGUE][0] - room_manager.sentences(line)
    return " ".join(kept[:max(need, room)])


def expand_reply(signals, model: str, reply: str, chat_fn: Optional[Callable] = None) -> str:
    """Lumi's own answer to a story/explain ask in Duo came back under three sentences: get the
    rest, add it to her chat message and speak it. Returns the added text ('' if none)."""
    if room_manager.sentences(reply) >= room_manager.MIN_MONOLOGUE or conversation.plain(model):
        return ""                                  # asked to go on, a model that had finished only pads
    if chat_fn is None:
        from modules.llm_providers import chat_sync
        chat_fn = lambda m: chat_sync(model, m, think=False, keep_alive="5m",   # noqa: E731
                                      options={"temperature": 0.9, "num_predict": 260})
    messages = _messages("lumi", signals, "Answer the user's last message.", room_manager.MONOLOGUE, "User")
    epoch = getattr(signals, "speech_epoch", 0)
    more = _expand(messages, reply, "lumi", chat_fn)
    if not more or getattr(signals, "speech_epoch", 0) != epoch:       # you stopped her meanwhile
        return ""
    for m in reversed(list(signals.history)):
        if m.get("role") == "assistant" and m.get("speaker") != "shadow":
            m["content"] = f"{m['content']} {more}".strip()
            break
    save = getattr(signals, "save_history", None)
    if save:
        save()
    for sentence in _split(more):
        _speak(signals, "lumi", sentence)
    print(f"\033[90m[Duo] Lumi's monologue was short; she went on: {more}\033[0m")
    return more


def _voice_on(signals) -> bool:
    """Her lines are really spoken (TTS running), so there is something to listen to and cut into."""
    t = getattr(signals, "tts_instance", None)
    return bool(t is not None and getattr(t, "enabled", False))


def _speak(signals, speaker: str, line: str, delivery=None, beat=None, cut_in: bool = False) -> None:
    """To the voice, a sentence at a time, so a line can stop between sentences. beat, cut_in: how her first word meets
    the line before it (shadow.VoiceLine)."""
    q = getattr(signals, "tts_queue", None)
    if q is None:
        return
    voice = shadow.voice_id() if _reg.by_speaker(speaker).voice == "shadow" else ""
    for s in _split(line) or [line]:
        company.say_there(signals, s)               # made from what everyone in the channel heard (_plain_messages)
        part = delivery.add(s) if delivery is not None else 0
        latency_probe.mark("first_clause")
        q.put(shadow.voice_line(s, voice, speaker, delivery, part, beat, cut_in))
        beat, cut_in = None, False


_COLORS = {"lumi": "\033[95m", "lux": "\033[91m"}     # console colour of her lines
_delivery: Dict[str, Any] = {"last": None}            # the Duo line being spoken (modules/heard.py)


def post(signals, speaker: str, line: str, speak: bool = True, to: str = "", beat=None, cut_in: bool = False) -> dict:
    """to: the turn's target ("User", "Lumi", "Lux"), kept on the entry so later turns know
    who the line was for."""
    color = _COLORS.get(_reg.persona_of(speaker), "\033[95m")
    print(f"\n\033[1m{color}{NAMES[speaker]}:\033[0m {line}")
    entry = {"role": "assistant", "content": line, "source": "duo"}
    if to in _TARGET_KEY:
        entry["to"] = _TARGET_KEY[to]
    if _reg.by_speaker(speaker).speaker:            # Lux's lines carry her key; Lumi's carry none
        entry["speaker"] = _reg.by_speaker(speaker).speaker
    signals.history.append(entry)
    save = getattr(signals, "save_history", None)
    if save:
        save()
    if speak:
        d = None
        if _voice_on(signals):
            from modules import heard
            d = heard.track(heard.Delivery(signals.history[-1] if signals.history else entry))
        _delivery["last"] = d
        _speak(signals, speaker, line, d, beat, cut_in)
    return entry


def _users(signals) -> int:
    return sum(1 for m in list(signals.history) if m.get("role") == "user")


def _start() -> int:
    with _lock:
        _run["n"] += 1
        return _run["n"]


def stop(end_session: bool = False) -> None:
    """No more lines from this exchange. end_session: they don't pick it up again by themselves either."""
    if end_session:
        director.SCENE.end()
    _start()


def set_talking(signals, on: bool) -> str:
    """The chat's "Talk to each other" switch (`!duo on` / `!duo off`), remembered. Off ends their talk
    now, mid-line too, and they only answer you until it's on again."""
    from modules import duo_settings
    duo_settings.save(talk=on)
    if on:
        return "Finally. We're talking again."
    stop(end_session=True)
    line, voice = _delivery["last"], getattr(signals, "tts_instance", None)
    if line is not None and not line.done() and voice is not None:   # a line of theirs, not an answer to you
        voice.interrupt(source="duo off")
    return "Okay, we'll stop. We're here when you talk to us."


def _may_talk() -> bool:
    from modules import duo_settings
    return duo_settings.talking()


def _alive(signals, ticket: int, epoch: int, users: int) -> bool:
    return (ticket == _run["n"] and shadow.duo_on() and getattr(signals, "speech_epoch", 0) == epoch
            and _users(signals) <= users and not _closing(signals))


def _closing(signals) -> bool:
    """She's shutting down (main.handle_exit sets `closing` first, while the session is still being saved)."""
    return bool(getattr(signals, "terminate", False) or getattr(signals, "closing", False))


def _busy(signals) -> bool:
    q = getattr(signals, "tts_queue", None)
    d = _delivery["last"]
    return (bool(getattr(signals, "AI_speaking", False)) or (q is not None and not q.empty())
            or (d is not None and not d.done()))


def _wait_quiet(signals, alive: Callable[[], bool], limit_s: float = 60.0) -> bool:
    """Until the line being spoken is over. True while the conversation is still on."""
    end = time.time() + limit_s
    while time.time() < end and alive():
        if not _busy(signals):
            return True
        time.sleep(0.05)
    return alive()


def _pause(seconds: float, alive: Callable[[], bool]) -> bool:
    """A beat between lines; False if the conversation ended meanwhile."""
    end = time.time() + seconds
    while time.time() < end:
        if not alive():
            return False
        time.sleep(0.05)
    return alive()


def _monologue(signals, speaker, model, instruction, chat_fn, target, alive, move=None):
    """A monologue streams: each sentence is shown and spoken as it's written, and the other one
    hears the first sentence at once (room_manager.ROOM.heard)."""
    other = _other(speaker)
    state = {"entry": None}

    def on_sentence(sentence: str) -> None:
        if not alive():
            return
        if state["entry"] is None:
            state["entry"] = post(signals, speaker, sentence, to=target)
            room_manager.ROOM.hear(other, sentence)
        else:
            state["entry"]["content"] = f"{state['entry']['content']} {sentence}"
            _speak(signals, speaker, sentence, _delivery["last"])
            save = getattr(signals, "save_history", None)
            if save:
                save()

    kw = {"move": move} if move is not None else {}
    line = say(speaker, signals, model, instruction, chat_fn, turn=room_manager.MONOLOGUE,
               target=target, on_sentence=on_sentence, **kw)
    if state["entry"] is not None and line and alive() and not state["entry"].get("interrupted"):
        state["entry"]["content"] = line          # the cleaned whole, for the chat and history
    return line if state["entry"] is not None else ""


def _converse(signals, model, turns, ticket, epoch, users, chat_fn=None, banter: bool = False, limit: int = 0) -> int:
    """turns: the opening, [(speaker, instruction, turn type?, target?)] or director Moves; after it
    each sister decides for herself (modules/director.py). Returns how many lines were said.
    limit: at most this many lines (0: until it winds down, or the session's time is up).

    One conversation talks at a time: a new one retires the older (its ticket) and waits for it to
    stop (HANDOFF_WAIT_S) before saying anything, and is dropped if it's retired itself meanwhile.
    The counter, the room's budget and the lock are put back however it ends."""
    with _lock:
        _active["n"] += 1
    got = False
    try:
        got = _conv.acquire(timeout=HANDOFF_WAIT_S)
        if not got:
            print("\033[90m[Duo] the last conversation didn't stop in time; skipped this one\033[0m")
            return 0
        if ticket != _run["n"]:
            return 0                               # a newer one (or stop) came while this one waited
        if chat_fn is None:
            model = talk_model(model)
        return _converse_turns(signals, model, turns, ticket, epoch, users, chat_fn, banter, limit)
    except Exception as e:
        print(f"\033[91m[Duo] conversation failed: {type(e).__name__}: {e}\033[0m")
        return 0
    finally:
        with _lock:
            _active["n"] = max(0, _active["n"] - 1)
        room_manager.ROOM.banter_budget = None
        if got:
            _conv.release()


READING_S_PER_WORD = 0.28         # nothing is spoken (muted, text only): time to read a line instead
QUIET_S = (1.5, 4.0)              # a moment of silence nobody feels like filling
CUT_IN_WAIT_S = 12.0
DRY_LIMIT = 9                     # lines in a row that came to nothing: a break, then another subject
DRY_BREAK_S = 20.0
DRY_BREAKS = 4                    # breaks in a row without a line: the model is gone, so the talk ends


def _as_move(t) -> director.Move:
    if isinstance(t, director.Move):
        return t
    speaker, instruction, *forced = t
    return director.Move(speaker, "open", instruction, turn=(forced[0] if forced else "") or "",
                         target=(forced[1] if len(forced) > 1 else "") or "")


def _cut_point(signals, move, delivery):
    """She's about to talk over her sister: where the line she interrupts will end, or None when
    there's nothing left to cut (one sentence, or nearly over)."""
    if not move.cut_in or delivery is None or delivery.done():
        return None
    keep = max(1, delivery.count("played", "playing"))
    if keep < len(delivery.parts):
        return keep
    return keep if _overlaps(signals) and len(delivery.parts[-1].split()) >= CUT_WORDS else None


CUT_WORDS = 14                    # a last sentence this long can still be talked over


def _overlaps(signals) -> bool:
    """Both voices can sound at once: streamed to this PC's speakers (modules/tts.py)."""
    from modules import tts
    t = getattr(signals, "tts_instance", None)
    can = getattr(t, "_can_stream", None)
    return bool(_voice_on(signals) and can is not None and tts.overlap_on() and can())


def _early(signals, move, previous, cut, alive, room) -> Optional[tuple]:
    """Her line goes to the voice while her sister's last sentence is still sounding, so it's ready the moment she wants
    in: (beat, cut_in). None when the talk is over."""
    while alive() and not previous.done() and cut is None and previous.count("waiting"):
        time.sleep(0.03)
    if not alive():
        return None
    if cut is not None and not previous.done():
        while alive() and not previous.count("played", "playing") and not previous.done():
            time.sleep(0.03)
        previous.cancel()
        if previous.trim("—"):
            from modules import heard
            heard.tell(signals, previous.entry)
        print(f"\033[90m[Duo] {NAMES[move.speaker]} cut in\033[0m")
        return (0.0, True) if alive() else None
    return room.beat(move.speaker, move.want, slow=move.kind == "topic" or director.SCENE.gentle()), False


def _take_floor(signals, move, delivery, cut, alive) -> bool:
    """Wait for her moment: the end of the line playing, or, cutting in, the end of the sentence."""
    if cut is not None:
        end = time.time() + CUT_IN_WAIT_S
        while alive() and time.time() < end and delivery.count("played") < cut and not delivery.done():
            if delivery.count("played", "playing") >= cut:
                delivery.cancel()                  # this sentence is her last one
            time.sleep(0.03)
        delivery.cancel()
        if delivery.trim("—"):
            from modules import heard
            heard.tell(signals, delivery.entry)
            print(f"\033[90m[Duo] {NAMES[move.speaker]} cut in\033[0m")
            return alive() and _wait_quiet(signals, alive)
    return _wait_quiet(signals, alive)


_SOMEBODY = re.compile(r"\b(?:i|i'm|im|i've|my|me|we|our|he|she|they|his|her|him|them|mom|mum|dad|grandma|grandpa)\b", re.I)
_noticed = {"text": ""}


def _notice(signals, model: str) -> None:
    """Does what you just said hurt? Rated 0 to 3, with your message before it; 2 and up is hard news. The word list knew 3 of 25 such
    messages; one word, CARE or CHAT, took a game about clouds for heartbreak (docs/living-personalities.md).
    Asked while Lumi's answer is being spoken, before the two of them go on. Also asked about a word the list knows with nobody in it:
    "someone returned a dead cactus" got twenty minutes of comforting."""
    yours = [str(m.get("content") or "") for m in list(signals.history) if m.get("role") == "user"][-2:]
    text = _last_user_text(signals)
    if text == _noticed["text"] or not conversation.plain(model) or len(text.split()) < 3 or not (
            "?" not in text or _SOMEBODY.search(text.replace("\u2019", "'")) or director.PAINFUL.search(text) or director.SCENE.gentle() or director.SCENE.was_gentle):
        return
    _noticed["text"] = text
    quoted = lambda t: " ".join(t.split())[:400].replace('"', "'")                        # noqa: E731
    before = conversation.CARE_BEFORE.format(quoted(yours[0])) if len(yours) > 1 else ""
    game = perception.FIELD.playing()
    if game:
        before = conversation.CARE_GAME.format(quoted(game)) + before
    try:
        from modules.llm_providers import chat_sync
        raw = getattr(chat_sync(model, [{"role": "user", "content": conversation.CARE.format(text=quoted(text), before=before)}], think=False, keep_alive="5m",
                                options={**conversation.options(), "temperature": 0.0, "num_predict": 6}), "content", "") or ""
        said = re.search(r"[0-3]", raw)
        if said:
            scene, care, still = director.SCENE, said.group() in "23", None
            if not care and scene.was_gentle and scene.hard and not director.MOVES_ON.search(text):
                ask = conversation.STILL.format(news=quoted(scene.hard), before=quoted(yours[0]), text=quoted(text))
                word = getattr(chat_sync(model, [{"role": "user", "content": ask}], think=False, keep_alive="5m",
                                         options={**conversation.options(), "temperature": 0.0, "num_predict": 4}), "content", "") or ""
                still = True if re.search(r"\bstill\b", word, re.I) else False if re.search(r"\belse\b", word, re.I) else None
            scene.felt(text, care, still, in_game=bool(game) and said.group() == "0")
    except Exception as e:                             # the word list still knows the plainest ones
        print(f"\033[90m[Duo] couldn't tell how serious that was: {type(e).__name__}\033[0m")


def _converse_turns(signals, model, turns, ticket, epoch, users, chat_fn, banter, limit=0) -> int:
    """The conversation. While one of them is being heard, the next line is already being chosen and
    written from her words (no waiting, no transcribing); when the floor is free it's checked again
    and said, rewritten or thrown away."""
    room, scene = room_manager.ROOM, director.SCENE
    alive = lambda: _alive(signals, ticket, epoch, users) and not room.user_active()   # noqa: E731
    stream = stream_on()
    ahead = [_as_move(t) for t in turns]
    said = misses = dry = breaks = 0
    holder = ""
    if chat_fn is None:
        _notice(signals, model)
    try:
        while alive() and not (limit and said >= limit):
            session = scene.active()
            if scene.deadline and not session:
                break                                          # the time you gave them is up
            if not session and not banter and stream and (room.locked or room.wraps_up_early() or room.over_budget()):
                break                                          # wound down: your turn
            if ahead:
                move = ahead.pop(0)
            elif not (stream or banter or session):
                break
            else:
                move = director.next_move(scene, room, _host(), may_pause=session)
            if move is None:                                   # nobody has anything: let it be quiet
                scene.pauses += 1
                if not _wait_quiet(signals, alive) or not _pause(random.uniform(*QUIET_S), alive):
                    break
                room.urge.tick(time.time() + QUIET_S[1])       # and it gets harder to stay quiet
                continue

            speaker = move.speaker
            previous = _delivery["last"]
            turn = move.turn or room.decide_turn_type(speaker)
            target = move.target or room.decide_target(speaker)
            if turn == room_manager.BACKCHANNEL and (stream or session):
                turn = room_manager.SNIPE                      # a grunt is a sound over her line (_react), not a turn
            if turn == room_manager.MONOLOGUE and not move.turn and conversation.plain(model):
                turn = room_manager.REPLY                      # nobody asked for a speech
            instruction = move.instruction
            closing = (session and scene.left_s() < 20) or (stream and not session and not banter and room.winding_down())
            if closing:
                instruction = f"{instruction} {room_manager.WIND_DOWN_TEXT.format(host=_host())}"
                turn, target = room_manager.SNIPE, "User"
            cut = _cut_point(signals, move, previous)
            seen = perception.FIELD.version
            if previous is not None and cut is None:
                _react(signals, speaker, previous, model if chat_fn is None else "")

            if turn == room_manager.MONOLOGUE:                 # streams, so it needs the floor first
                if not _floor(signals, move, previous, None, alive, room, holder):
                    break
                holder = _hold(speaker, holder)
                line = _monologue(signals, speaker, model, instruction, chat_fn, target, alive, move=move)
            else:
                line = say(speaker, signals, model, instruction, chat_fn, turn=turn, target=target, move=move,
                           heard_only=previous.parts[:cut] if cut else None)
                if line:
                    how = (None, False)
                    if previous is not None and not previous.done() and _overlaps(signals):
                        how = _early(signals, move, previous, cut, alive, room)
                        if how is None:
                            break
                    elif not _floor(signals, move, previous, cut, alive, room, holder):
                        break
                    if perception.FIELD.version != seen and not move.event_id and move.kind != "open" \
                            and director._news(speaker):
                        print(f"\033[90m[Duo] {NAMES[speaker]} dropped a line: something just happened\033[0m")
                        continue                               # she'd rather talk about that
                    holder = _hold(speaker, holder)
                    post(signals, speaker, line, to=target, **({"beat": how[0], "cut_in": how[1]} if how[0] is not None else {}))
            if not alive():
                break
            if not line:
                misses += 1
                dry += 1
                if move.event_id:                              # nothing to say about it: let it go, or she tries it forever
                    perception.FIELD.reacted(move.event_id, _reg.persona_of(speaker))
                if dry >= DRY_LIMIT:                           # don't spin
                    breaks += 1
                    print(f"\033[90m[Duo] nothing came for {dry} tries in a row\033[0m")
                    if not session or breaks >= DRY_BREAKS:
                        scene.end()
                        break
                    dry = misses = 0
                    scene.topic_lines = scene.topic_len
                    if not _pause(DRY_BREAK_S, alive):
                        break
                    continue
                if misses >= 2 or not (session or banter):
                    if not session:
                        break
                    scene.topic_lines, misses = scene.topic_len, 0     # stuck on this: something new
                    if not _pause(1.0, alive):
                        break
                continue
            misses = dry = breaks = 0
            if move.event_id:
                perception.FIELD.reacted(move.event_id, _reg.persona_of(speaker))
            room.note_line(speaker, line, turn, target=target)
            room.note_extra()
            scene.note(speaker, line, move.kind, topic=move.topic)
            said += 1
            if not _voice_on(signals) and session and not _pause(min(9.0, 0.8 + len(line.split()) * READING_S_PER_WORD), alive):
                break
            if closing:
                if session:
                    scene.end()
                break
            if not stream and not banter and not ahead and room.grant_clapback(speaker, line, turn, target):
                ahead.append(director.Move(_other(speaker), "shot", clapback_instruction(NAMES[speaker], line),
                                           turn=room_manager.SNIPE, target=NAMES[speaker]))
                limit = said + 1                               # then it's your turn
            if session and chat_fn is None and scene.lines - scene.noted_at >= NOTES_EVERY and not conversation.plain(model):
                take_notes(signals, model)
        if said:
            _wait_quiet(signals, alive)
    finally:
        if holder:
            room_manager.TURN.release(holder)
    return said


def _hold(speaker: str, holder: str) -> str:
    """The floor passes to her (dead air and the urges wait while somebody has it)."""
    if holder:
        room_manager.TURN.release(holder)
    return speaker if room_manager.TURN.acquire(speaker, timeout=5.0) else ""


def _floor(signals, move, previous, cut, alive, room, holder) -> bool:
    if not _take_floor(signals, move, previous, cut, alive):
        return False
    # The beat before she starts: none when she's cutting in, short when she couldn't wait to say it.
    gap = 0.0 if cut else room.line_gap(speaker=move.speaker) * (1.35 - min(1.0, move.want))
    if room.pacing_state in (room_manager.RAPID, room_manager.CHAOTIC) or room.heat > 0.6:
        gap *= 0.3                                 # mid-argument nobody waits politely
    return _pause(gap, alive)


# ---- a sound over her sister's line ----
REACTIONS = {"lumi": {"laugh": ("[chuckling] heh.", "[laughing] haha.", "[chuckling] pfft."), "no": ("[sighing] hm.", "excuse me?", "[sarcastic] wow."),
                      "soft": ("[soft tone] mm.",), "yes": ("mm.", "mhm.")},
             "shadow": {"laugh": ("[laughing] ha!", "pfft.", "[laughing] hahaha!"), "no": ("hey!", "[groaning] ugh.", "[gasping] rude."),
                        "soft": ("[soft tone] yeah.",), "yes": ("mhm.", "oh?")}}
REACT_CHANCE = {"lumi": 0.3, "shadow": 0.45}        # how often she's moved to anything at all; most lines then still get nothing
_YES_CHANCE = 0.35                                  # an "mm" to an ordinary line
_last_sound: Dict[str, str] = {}


def _react(signals, listener: str, delivery, model: str = "", chat_fn: Optional[Callable] = None) -> bool:
    """While the other one is mid-line, the listener may let out a sound: a laugh, a groan, an "mm".
    Mixed over the line, never in the chat, and only when there's enough line left to hear it over.
    A model that can hold a conversation is asked how she takes the line, so she laughs at what is funny
    (it used to be any line with an exclamation mark)."""
    if not _voice_on(signals) or delivery is None or delivery.done() or director.SCENE.gentle() or \
            len(" ".join(delivery.parts).split()) < 9:
        return False
    if delivery.entry is None or speaker_of(delivery.entry) == listener or random.random() >= REACT_CHANCE[listener]:
        return False
    if getattr(signals, "human_speaking", False) or getattr(signals, "voice_context", {}) and \
            (getattr(signals, "voice_context", None) or {}).get("active"):
        return False
    text = delivery.entry.get("content") or ""
    aimed = room_manager.aims_at(text, room_manager.ROOM.last_target, listener)
    if model and conversation.plain(model):
        before = next((t for sp, t in reversed(list(director.SCENE.recent)[:-1])), "")
        kind = _taken(text, before, listener, model, chat_fn)
        if not kind or kind == "yes" and random.random() >= _YES_CHANCE:
            return False
    else:
        kind = "no" if aimed and room_manager.hostility(text) >= 0.5 else "laugh" if "!" in text or aimed else "yes"
    sounds = [x for x in REACTIONS[listener][kind] if x != _last_sound.get(listener)] or list(REACTIONS[listener][kind])
    sound = _last_sound[listener] = random.choice(sounds)
    threading.Thread(target=_overlay, args=(signals, sound, listener, delivery), name="duo-react", daemon=True).start()
    return True


def _taken(text: str, before: str, listener: str, model: str, chat_fn: Optional[Callable] = None) -> str:
    """How the listener takes her sister's line: "laugh", "no" (it's a dig at her), "soft" (it's serious), "yes" (plain
    talk) or "" when it couldn't be told. One letter, about 0.2 s, while the line is being spoken."""
    try:
        if chat_fn is None:
            from modules.llm_providers import chat_sync as chat_fn
        ask = conversation.TAKEN.format(speaker=NAMES[_other(listener)], listener=NAMES[listener],
                                        text=conversation.quoted(text), before=conversation.quoted(before))
        got = getattr(chat_fn(model, [{"role": "user", "content": ask}], think=False, keep_alive="5m",
                              options={**conversation.options(), "temperature": 0.0, "num_predict": 3}), "content", "") or ""
        return {"J": "laugh", "T": "no", "S": "soft", "P": "yes"}.get(got.strip()[:1].upper(), "")
    except Exception as e:
        print(f"\033[90m[Duo] couldn't tell how she took that: {type(e).__name__}\033[0m")
        return ""


def _overlay(signals, sound: str, listener: str, delivery=None) -> None:
    try:
        end = time.time() + 8.0
        while delivery is not None and not delivery.count("playing", "played") and time.time() < end:
            time.sleep(0.05)                       # her sister hasn't started yet
        if delivery is not None:
            time.sleep(random.uniform(0.5, 1.4))   # nobody reacts to the first word
            if delivery.done() or getattr(signals, "human_speaking", False):
                return
        signals.tts_instance.overlay(sound, speaker=listener)
    except Exception as e:
        print(f"\033[90m[Duo] no reaction: {type(e).__name__}: {e}\033[0m")


# ---- notes on the last stretch, so a long talk stays coherent ----
NOTES_EVERY = 12
NOTES_TEXT = (
    "Below is the latest part of a conversation between two sisters, Lumi and Lux. Write short notes so they "
    "can pick it up later. Use only what was said. Answer with JSON only:\n"
    '{"about": "one plain sentence on what they talked about and where it ended", '
    '"lumi_thinks": "Lumi\'s own position, a few words", "lux_thinks": "Lux\'s own position, a few words", '
    '"jokes": ["a running joke or funny image worth bringing back, a few words"], '
    '"open": ["a question, bet or plan they left unfinished, a few words"]}\n'
    "Leave a list empty if there is nothing.\n\n")


def take_notes(signals, model: str, chat_fn: Optional[Callable] = None) -> bool:
    """One short call while a line is being spoken. Kept in memory for this session only."""
    scene = director.SCENE
    lines = [f"{NAMES.get(sp, sp)}: {t}" for sp, t in list(scene.recent)[-NOTES_EVERY:]]
    scene.noted_at = scene.lines
    try:
        if chat_fn is None:
            from modules.llm_providers import chat_sync
            chat_fn = lambda m: chat_sync(model, m, think=False, keep_alive="5m",   # noqa: E731
                                          options={"temperature": 0.2, "num_predict": 220})
        raw = getattr(chat_fn([{"role": "user", "content": NOTES_TEXT + "\n".join(lines)}]), "content", "") or ""
        m = re.search(r"\{.*\}", raw, re.S)
        data = json.loads(m.group(0)) if m else None
        if not isinstance(data, dict):
            return False
        scene.notes(data)
        return True
    except Exception as e:
        print(f"\033[90m[Duo] no notes this time: {type(e).__name__}\033[0m")
        return False


def _spawn(args, block: bool, banter: bool = False, limit: int = 0) -> None:
    t = threading.Thread(target=_converse, args=args, kwargs={"banter": banter, "limit": limit}, name="duo", daemon=True)
    t.start()
    if block:                     # tests; the app never waits on a conversation
        t.join(HANDOFF_WAIT_S + 120)


def after_reply(signals, model: str, reply: str, chat_fn: Optional[Callable] = None,
                roll: Optional[float] = None, block: bool = False) -> bool:
    """Lumi has answered you. Lux says something if she has something to say, and if a session was
    running they carry on from there with what you said in it."""
    text = (reply or "").strip()
    if not shadow.duo_on() or not text or text == "..." or text.startswith("Something went wrong"):
        return False
    host, room, scene = _host(), room_manager.ROOM, director.SCENE
    if room.quiet_asked:                           # "okay, stop": Lumi's short answer, then nothing
        scene.end()
        if stream_on():
            return False
    if not _may_talk():
        return False                               # the switch is off: your answer, and nothing after it
    turns: list = []
    if scene.active():
        scene.note("user", _last_user_text(signals))
        scene.note("lumi", text, "reply")
    else:
        if stream_on():
            if not room.may_chime_in():
                return False                       # the hidden counter: Lumi's reply stands alone this time
            if director.quiet_bid(scene, room) > director.bid("shadow", scene, room):
                return False                       # nothing to add: she doesn't have to
        turns = [("shadow", f"Jump in on what Lumi just told {host}: disagree, mock it, or add your own take.")]
        if not stream_on() and (random.random() if roll is None else roll) < COMEBACK_CHANCE:
            turns.append(("lumi", "Answer Lux back."))
    _spawn((signals, model, turns, _start(), getattr(signals, "speech_epoch", 0), _users(signals), chat_fn), block)
    return True


def clapback_instruction(name: str, line: str) -> str:
    return (f"{name} just took a shot at you: \"{line[:200]}\". Fire straight back at her with a cutting "
            f"comeback about what she actually said. Not \"sure\" or \"whatever\": a real line.")


def _last_user_text(signals) -> str:
    for m in reversed(list(signals.history)):
        if m.get("role") == "user":
            return str(m.get("content") or "")
    return ""


_LONG_ASK = re.compile(r"\b(stor(y|ies)|backstory|lore|past|history|origin|explain\w*|tell me (more|about|everything)|"
                       r"describe|what happened|how (did|do|does) you)\b", re.I)


def shadow_turn(signals, model: str, chat_fn: Optional[Callable] = None, block: bool = False,
                solo: bool = False) -> str:
    """The message was for her: she answers instead of Lumi. A real question gets a real answer
    (a reply, or a monologue for her story), never a grunt. solo: nobody follows up (you named
    only her, or Lumi answers you next herself)."""
    stop()
    if chat_fn is None:
        model = talk_model(model)
    room = room_manager.ROOM
    asked = _last_user_text(signals)
    host = _host()
    epoch = getattr(signals, "speech_epoch", 0)
    going = lambda: getattr(signals, "speech_epoch", 0) == epoch       # noqa: E731  (you haven't stopped her)
    if _LONG_ASK.search(asked):
        turn = room_manager.MONOLOGUE
    elif asked.strip().endswith("?"):
        turn = room_manager.REPLY
    else:
        turn = room.decide_turn_type("shadow")
        if turn == room_manager.BACKCHANNEL:
            turn = room_manager.SNIPE              # they asked her: more than a grunt
    instruction = f"{host} is talking to you: \"{asked[:300]}\". Answer what they asked, yourself."
    if re.search(r"\b(backstory|lore|past|history|origin|where (did )?you come from)\b", asked, re.I):
        lore = shadow.lore_block(host)
        if lore:
            instruction = f"{lore}\n\n{instruction}"
    if turn == room_manager.MONOLOGUE:
        line = _monologue(signals, "shadow", model, instruction, chat_fn, "User", going)
        if line:
            room.note_line("shadow", line, turn)
            room.note_extra()
            return line
        return ""
    line = say("shadow", signals, model, instruction, chat_fn,
               turn=turn, target="User")           # no reply delay: Lux answers at once
    if not going():
        return ""
    if line:
        post(signals, "shadow", line, to="User")
        room.note_line("shadow", line, turn)
        room.note_extra()
        if solo or not _may_talk():
            return line
        about = re.search(r"\blumi\b", _last_user_text(signals), re.I) is not None
        if stream_on():
            # Lumi answers her when you set them against each other, else only sometimes; the
            # hidden counter and the wind-down end it.
            if not about and random.random() >= room_manager.CONTINUE_CHANCE:
                return line
            first = ("lumi", clapback_instruction("Lux", line), room_manager.SNIPE, "Lux") if about else \
                    ("lumi", f"Jump in on what Lux just told {_host()}.")
            _spawn((signals, model, [first], _start(), getattr(signals, "speech_epoch", 0), _users(signals),
                    chat_fn), block)
        elif room.grant_clapback("shadow", line, turn, "User", about_other=about):
            # She took a shot at Lumi: Lumi gets one straight back once Lux has been heard.
            _spawn((signals, model, [("lumi", clapback_instruction("Lux", line), room_manager.SNIPE, "Lux")],
                    _start(), getattr(signals, "speech_epoch", 0), _users(signals), chat_fn), block)
    return line


_FOR = re.compile(r"^\s*(?:for\s+)?(\d{1,3})\s*(m|min|mins|minutes?|h|hours?)\b[\s,:]*(?:about\s+)?", re.I)


def banter(signals, model: str, topic: str = "", lines: int = 0,
           chat_fn: Optional[Callable] = None, block: bool = False, minutes: Optional[float] = None) -> str:
    """!duo [<minutes>m] <topic> / !duo stop / !duo on|off / !duo initiative <level>: a session of their own.
    lines: stop after this many (0: when the time is up)."""
    from modules import duo_settings
    topic = (topic or "").strip()
    low = topic.lower()
    if low in ("on", "off"):
        return set_talking(signals, low == "on")
    if low == "stop":
        stop(end_session=True)
        return "Alright, break it up."
    if low.startswith("initiative"):
        want = low.split()[1] if len(low.split()) > 1 else ""
        if not want:
            return f"Initiative is {duo_settings.load()['initiative']}. Use off, low, normal or high."
        try:
            duo_settings.save(initiative=want)
        except ValueError as e:
            return str(e)
        return {"off": "Fine. We'll wait to be asked.", "low": "Okay, mostly quiet.",
                "normal": "Back to normal, then.", "high": "Oh, you'll regret that."}[want]
    m = _FOR.match(topic)
    if m:
        minutes = int(m.group(1)) * (60 if m.group(2).lower().startswith("h") else 1)
        topic = topic[m.end():].strip()
    return talk(signals, topic, minutes, model, lines, chat_fn, block)


def talk(signals, topic: str = "", minutes: Optional[float] = None, model: str = "", lines: int = 0,
         chat_fn: Optional[Callable] = None, block: bool = False) -> str:
    """Start a session of their own about this topic (or one of them picks it). "" or why not."""
    from modules import duo_settings, gaming_mode
    if gaming_mode.is_enabled():
        return "Gaming Mode is on, so we'll keep it down."
    if os.environ.get("LUMI_SHADOW", "1") == "0":
        return "Lux is switched off on this PC."
    if not shadow.duo_on():
        shadow.set_mode("duo")
    if not duo_settings.talking():                 # you asked for a talk: that's the switch on again
        duo_settings.save(talk=True)
    busy = running()              # mid-argument: this one waits for that to stop, then starts
    minutes = max(1, min(duo_settings.MAX_MINUTES, minutes or duo_settings.load()["minutes"]))
    ticket = _start()
    director.SCENE.begin(minutes, topic)
    first = "lumi" if random.random() < 0.5 else "shadow"
    other = NAMES[_other(first)]
    if topic:
        opening = director.Move(first, "open", f"Start talking with {other} about: {topic[:200]}. Lead with your own "
                                               "opinion or something specific, not \"let's talk about\".",
                                target=other, turn=room_manager.REPLY)
    else:
        opening = director.new_topic(first, director.SCENE, _host(), other)
    _spawn((signals, model, [opening], ticket, getattr(signals, "speech_epoch", 0), _users(signals), chat_fn), block,
           banter=True, limit=lines)
    return "One second, we're arguing. Starting that next." if busy else ""


def status() -> Dict[str, Any]:
    """For the chat's Duo menu."""
    from modules import duo_settings
    sc = director.SCENE
    return {**duo_settings.load(), "running": running(), "session": sc.active(), "left_s": int(sc.left_s()),
            "topic": sc.topic if sc.active() else "", "lines": sc.lines if sc.active() else 0}


# ---- the stream room: dead air, and picking a session up again ----
def _room_free(signals) -> bool:
    """Nobody is speaking, typing or writing, and nothing says to keep quiet."""
    from modules import gaming_mode
    return (shadow.duo_on() and os.environ.get("LUMI_SHADOW", "1") != "0" and _may_talk()
            and not running() and not _busy(signals) and not _closing(signals)
            and not getattr(signals, "AI_thinking", False) and not getattr(signals, "human_speaking", False)
            and not getattr(signals, "do_not_disturb", False) and not gaming_mode.is_enabled()
            and not room_manager.ROOM.user_active())


def ready_for_dead_air(signals) -> bool:
    """One of them may start by herself: the room is free, the stream room is on, no session waiting."""
    return stream_on() and not director.SCENE.active() and _room_free(signals)


RESUME_AFTER_S = 4.0


def resume_due(signals, now: Optional[float] = None) -> bool:
    """A session was cut into (you typed, talked over them, asked one of them something) and it has
    been quiet since: they go on."""
    now = time.time() if now is None else now
    return (director.SCENE.active() and _room_free(signals)
            and now - room_manager.ROOM.last_activity >= RESUME_AFTER_S)


def resume(signals, model: Optional[str] = None, chat_fn: Optional[Callable] = None, block: bool = False) -> None:
    _spawn((signals, model or _dead_air_model(), [], _start(), getattr(signals, "speech_epoch", 0), _users(signals),
            chat_fn), block)


def talk_model(fallback: str = "") -> str:
    """The model they talk with: the roster's Duo role, else the one this turn was using."""
    try:
        from modules import router
        m = router.duo_model()
        if m is not None:
            return m.model
    except Exception:
        pass
    return fallback or _dead_air_model()


def _dead_air_model() -> str:
    try:
        from modules import router
        m = router.mouth()
        if m is not None:
            return m.model
    except Exception:
        pass
    from constants import FAST_MODEL_ENABLED, FAST_MODEL_NAME, MODEL_NAME
    return FAST_MODEL_NAME if FAST_MODEL_ENABLED else MODEL_NAME


def dead_air(signals, model: Optional[str] = None, chat_fn: Optional[Callable] = None,
             roll: Optional[float] = None, block: bool = True, first: Optional[str] = None) -> None:
    """One of them starts talking on her own (the one with the bigger urge to speak, from
    room_manager's UrgeScorer; a coin flip when not given), to her sister or pulling you back
    in, and they go back and forth until it winds down."""
    r = random.random() if roll is None else roll
    if first not in ("lumi", "shadow"):
        first = "lumi" if r < 0.5 else "shadow"
    other = _other(first)
    host = _host()
    target = "User" if (r * 2) % 1 < room_manager.USER_SHARE else NAMES[other]
    opener = (first, room_manager.DEAD_AIR_TEXT.format(host=host, other=NAMES[other]), room_manager.REPLY, target)
    who = _reg.persona_of(first)
    news = perception.FIELD.news_for(who)
    if news and news[1] >= 0.45:                   # something on screen is a better reason to talk than quiet
        opener = director.choose(first, director.SCENE, room_manager.ROOM, host)
    elif not room_manager.ROOM.current_topic or random.random() < 0.6:
        opener = director.new_topic(first, director.SCENE, host, NAMES[other])
        opener.target = target
        opener.instruction = f"{host} has gone quiet. {opener.instruction}"
    print(f"\033[90m[Duo] dead air: {NAMES[first]} starts talking\033[0m")
    _spawn((signals, model or _dead_air_model(), [opener], _start(), getattr(signals, "speech_epoch", 0),
            _users(signals), chat_fn), block)


def user_activity(signals=None) -> None:
    """You're typing or started talking: no new line from them (the one playing finishes;
    talking over it is a barge-in, which stops it)."""
    room_manager.ROOM.note_user_activity()
    if running():
        stop()


from modules.module import Module  # noqa: E402


class DuoStream(Module):
    """Dead air (room_manager.dead_air_monitor) and picking a session up again after you cut in."""

    async def run(self):
        if not self.enabled:
            return
        import asyncio
        jobs = [self._sessions()]
        if stream_on():
            jobs.append(room_manager.dead_air_monitor(self.signals, ready_for_dead_air,
                                                      lambda s, first: dead_air(s, first=first)))
        await asyncio.gather(*jobs)

    async def _sessions(self):
        import asyncio
        while not getattr(self.signals, "terminate", False):
            await asyncio.sleep(1.0)
            try:
                if director.SCENE.active() and not shadow.duo_on():
                    director.SCENE.end()                       # you left Duo
                elif resume_due(self.signals):
                    resume(self.signals)
            except Exception as e:
                print(f"\033[90m[Duo] {type(e).__name__}: {e}\033[0m")
