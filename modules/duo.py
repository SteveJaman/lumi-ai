"""Duo: Lumi and Lux in the same conversation.

In Duo mode (the chat's Lumi / Duo / Lux switch) Lux answers after every chat reply,
and Lumi sometimes comes back at her; a message that starts with her name goes to her alone.
`!duo <topic>` lets the two of them talk it out. Every line is one short call on the model
already in use, shown in chat under its speaker and spoken in that speaker's voice, one after
the other. Each line has a turn type (a 1-3 word backchannel, a one-sentence snipe, a 3-6
sentence monologue that streams sentence by sentence, or a normal reply) and a target, and the
room's pace decides who waits for whom (modules/room_manager.py). A new message from you, barge-in, `!duo stop` or leaving Duo ends it.

The stream room (LUMI_DUO_STREAM, on by default): they act like two streamers with one viewer.
After your message they keep going for up to room_manager.WIND_DOWN_AFTER lines, aimed at you
half the time, on the current topic, the last one a closing punchline; ten seconds of dead air
(thirty once they've wound down) starts a new exchange (DuoStream, room_manager.dead_air_monitor).
Typing or starting to talk stops them before their next line.
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from modules import persona_registry as _reg
from modules import room_manager, shadow

# Duo's two: Lumi and Lux, by the speaker keys history uses ("lumi", "shadow").
NAMES = {_reg.speaker_of(e.id): e.display for e in _reg.all_entries() if e.id in ("lumi", "lux")}
_PAIR = ("lumi", "lux")
_NAMES_RE = _reg.names_alternation(_PAIR)                       # "lumi|lux"


def _lux_words() -> str:
    """Every way a message starts by calling Lux: her name, her speaker key, her aliases."""
    e = _reg.require("lux")
    words = {e.display.lower(), e.speaker, *e.aliases} - {""}
    return "|".join(r"\s+".join(map(re.escape, w.split())) for w in sorted(words, key=len, reverse=True))


COMEBACK_CHANCE = 0.5
BANTER_LINES = 6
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
    fallback = [first_named, "shadow" if first_named == "lumi" else "lumi"]
    relay = _RELAY.search(t)
    if relay:
        told = "shadow" if relay.group(1).lower() == "lumi" else "lumi"   # the one asked to pass it on
        order = [told, "lumi" if told == "shadow" else "shadow"]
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
            first = "lumi" if first == "shadow" else "shadow"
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
    other = NAMES["lumi" if speaker == "shadow" else "shadow"]
    kind = "solo" if order == [speaker] else "second" if order[-1] == speaker and len(order) > 1 else ""
    return ADDRESSED_NOTE[kind].format(host=_host(), name=NAMES[speaker], other=other) if kind else ""


def second_answer(signals, model: str, speaker: str, asked: str, chat_fn: Optional[Callable] = None,
                  block: bool = False) -> None:
    """You named both and both answer: the second one answers you too, after her sister."""
    other = NAMES["lumi" if speaker == "shadow" else "shadow"]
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
        if text:
            out.append({"by": by, "to": said_to(m), "text": text})
    return out


CONTEXT_LINES = 4      # a 7B model stays on the exchange in front of it, not a long, muddled history


def transcript(history: List[Dict[str, Any]], host: str, n: int = CONTEXT_LINES, viewer: str = "") -> str:
    """The last n lines as "[Lux]: ...", "[Lumi]: ...", "[Anthony]: ..." (the speaker's real name,
    hers included, so she never loses track of which lines were hers)."""
    return "\n".join(f"[{_name(a['by'], host)}]: {a['text'][:400]}" for a in attributed(history)[-n:])


def last_line_note(history: List[Dict[str, Any]], host: str, viewer: str) -> str:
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
    said = " ".join(last["text"].split())[:300]
    # Build on it: the line just said is the one to answer, not the whole transcript again.
    note += (f'\n{by} just said: "{said}"\nBuild on that line: answer what {by} actually said (her point, '
             f"question or jab), then add one new thing of your own (a fact, a comeback, a question, a "
             f"twist) so the conversation moves forward. Don't restate the conversation.")
    return note


IDENTITY = {
    "lumi": ("You are Lumi. You are talking to your sister Lux and the user {host}. DO NOT refer to "
             "yourself as Lux. DO NOT refer to yourself in the third person. If you address Lux, start "
             "your sentence with 'Lux,' not 'Lumi,'."),
    "shadow": ("You are Lux. You are talking to your sister Lumi and the user {host}. DO NOT refer to "
               "yourself as Lumi. DO NOT refer to yourself in the third person. If you address Lumi, start "
               "your sentence with 'Lumi,' not 'Lux,'."),
}

# Said positively: a small model copies words it's told not to use ("don't say X" primes X).
VOICE = {
    "lumi": ("Your voice: dry, flat and unbothered. Plain statements, straight to the point, every "
             "sentence finished. You sound nothing like Lux."),
    "shadow": ("Your voice: a bratty little sister, loud, teasing, keeping score. You sound nothing "
               "like Lumi."),
}
OWN_WORDS = ("Use your own words and start your line your own way, not the way {other} or anyone "
             "before you started theirs. Finish every sentence.")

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
    if speaker == "shadow":
        base = shadow.persona_prompt(host)
    else:
        from constants import build_chat_system_prompt
        base = build_chat_system_prompt(host, examples=False)
    other = NAMES["lumi" if speaker == "shadow" else "shadow"]
    return (f"{base}\n\nThis is a three-way conversation: {host}, you, and {other} ({'your big sister' if speaker == 'shadow' else 'your little sister'}, a "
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
    own = r"(?:lux|shadow(?:\s+lumi)?)" if speaker == "shadow" else r"lumi"
    t = re.sub(rf"^\s*[\[*]*{own}[\]*]*\s*:\s*", "", t, flags=re.I)        # "Lumi:", "[Lumi]:"
    t = re.sub(r"^\s*\(you are (?:writing|generating) this line\)\s*", "", t, flags=re.I)
    others = [re.escape(host), r"(?:lux|shadow(?:\s+lumi)?)" if speaker == "lumi" else r"lumi"]
    who = "|".join(others)            # a line written for someone else: "\nLux:" or "[Lux]:" anywhere
    t = re.split(rf"(?:^|\n)\s*\**(?:{who})\**\s*:|\[(?:{who})\]\s*:", t, flags=re.I)[0]
    t = " ".join(t.split()).strip('"“” ')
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


def _messages(speaker: str, signals, instruction: str, turn: str, target: str) -> list:
    host = _host()
    history = list(signals.history)
    system = persona(speaker, host)
    mem = getattr(signals, "memory", None)          # her own memories (and the shared facts)
    if mem is not None and hasattr(mem, "recall_block"):
        try:
            query = "\n".join(str(m.get("content") or "") for m in history[-4:])
            block = mem.recall_block("lux" if speaker == "shadow" else "lumi", query)
            if block:
                system += "\n\n" + block
        except Exception:
            pass
    from modules import autonomy                    # how she feels about her sister (Milestone 4)
    feel = autonomy.prompt_lines(speaker)
    if feel:
        system += "\n\n" + feel
    if target:
        system += "\n\n" + room_manager.target_line(target)
    if stream_on():
        system += "\n" + room_manager.STREAM_TEXT.format(host=host)
        if room_manager.ROOM.current_topic:
            system += "\n" + room_manager.topic_line(room_manager.ROOM.current_topic)
    ask = room_manager.TURN_TEXT.get(turn, room_manager.TURN_TEXT[room_manager.REPLY])
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"The conversation so far:\n{transcript(history, host, viewer=speaker)}\n\n"
                                        f"{last_line_note(history, host, speaker)}\n{instruction} {ask}\n\n"
                                        f"Write only your next line, as {NAMES[speaker]}:\n[{NAMES[speaker]}]:"}]


def say(speaker: str, signals, model: str, instruction: str, chat_fn: Optional[Callable] = None,
        turn: str = "", target: str = "", on_sentence: Optional[Callable[[str], None]] = None) -> str:
    """One line from `speaker`. With on_sentence (a monologue), each finished sentence is handed
    over as soon as the model has written it; the whole cleaned line is returned at the end."""
    host = _host()
    messages = _messages(speaker, signals, instruction, turn, target)
    sent = {"n": 0, "buf": ""}
    _thinking(signals, speaker)
    try:
        return _say(speaker, signals, model, instruction, chat_fn, turn, on_sentence, host, messages, sent)
    finally:
        _thinking(signals, "")


def _thinking(signals, speaker: str) -> None:
    """signals.duo_thinking: who is writing a Duo line right now (lumi_status "thinking" with her
    speaker, so the floating pet and the chats show her thinking)."""
    try:
        if getattr(signals, "duo_thinking", "") != speaker:
            signals.duo_thinking = speaker
    except Exception:
        pass


def _say(speaker, signals, model, instruction, chat_fn, turn, on_sentence, host, messages, sent) -> str:

    def on_text(piece: str) -> None:              # stream: pass on each complete sentence
        if on_sentence is None:
            return
        sent["buf"] += piece or ""
        parts = _SENTENCE_END.split(sent["buf"])
        for done in parts[:-1]:
            line = clean(done, speaker, host, room_manager.SNIPE)
            if line and sent["n"] < room_manager.LIMITS[room_manager.MONOLOGUE][0]:
                sent["n"] += 1
                on_sentence(line)
        sent["buf"] = parts[-1]

    try:
        if chat_fn is None:
            from modules.llm_providers import chat_sync
            n = _NUM_PREDICT.get(turn, 110)
            chat_fn = lambda m, on_text=None: chat_sync(model, m, think=False, keep_alive="5m",   # noqa: E731
                                                         options={"temperature": 0.9, "num_predict": n, **PENALTIES},
                                                         on_text=on_text)
        try:
            resp = chat_fn(messages, on_text=on_text) if on_sentence else chat_fn(messages)
        except TypeError:                         # a chat_fn that can't stream: split it afterwards
            resp = chat_fn(messages)
            if on_sentence:
                on_text(getattr(resp, "content", "") or "")
        line = clean(getattr(resp, "content", "") or "", speaker, host, turn)
        if on_sentence and sent["buf"].strip() and sent["n"] < room_manager.LIMITS[room_manager.MONOLOGUE][0]:
            tail = clean(sent["buf"], speaker, host, room_manager.SNIPE)
            if tail:
                on_sentence(tail)
        if turn in (room_manager.SNIPE, room_manager.REPLY) and _is_filler(line):
            # "Sure, sure sure." is her catchphrase, not a snipe: ask once for a real line.
            retry = messages + [{"role": "assistant", "content": line},
                                {"role": "user", "content": "That's filler. Give the actual comeback: one sentence "
                                                            "that answers what was said, no \"sure\"."}]
            better = clean(getattr(chat_fn(retry), "content", "") or "", speaker, host, turn)
            line = better if better and not _is_filler(better) else line
        spoken_live = turn not in (room_manager.SNIPE, room_manager.REPLY)   # backchannel, or a monologue already spoken
        if not spoken_live and line:
            line = strip_tics(line, speaker, signals)
            line = drop_self_address(line, speaker)
        if not spoken_live and line and not borrowed(line, signals, speaker) and repeats_self(line, signals, speaker):
            # Her own phrase again ("you had one moment" three lines running): once more, new words.
            phrase = repeats_self(line, signals, speaker)
            retry = messages + [{"role": "assistant", "content": line},
                                {"role": "user", "content": f"You already said \"{phrase}\". Say something new, "
                                                            "in different words, starting differently."}]
            again = clean(getattr(chat_fn(retry), "content", "") or "", speaker, host, turn)
            line = (again if again and not repeats_self(again, signals, speaker) and not _is_filler(again)
                    else " ".join(s for s in _split(line) if not repeats_self(s, signals, speaker)).strip())
        if not spoken_live and line and not copies_recent(line, signals) and borrowed(line, signals, speaker):
            # Her sister's phrase (or her opener) again: ask once for her own words, else cut those sentences.
            phrase = borrowed(line, signals, speaker)
            retry = messages + [{"role": "assistant", "content": line},
                                {"role": "user", "content": f"\"{phrase}\" is {NAMES['shadow' if speaker == 'lumi' else 'lumi']}'s, "
                                                            "not yours. Say it again entirely in your own words and your "
                                                            "own voice, starting differently."}]
            again = clean(getattr(chat_fn(retry), "content", "") or "", speaker, host, turn)
            line = (again if again and not borrowed(again, signals, speaker) and not _is_filler(again)
                    else drop_borrowed(line, signals, speaker))
        if not spoken_live and line and echoes_last(line, signals, speaker):
            # The small model, told to be brief, parrots the last line back as a question.
            retry = messages + [{"role": "assistant", "content": line},
                                {"role": "user", "content": "Don't hand her words back as a question. Give your own "
                                                            "take in one or two finished sentences: answer it, tease "
                                                            "her, or add something new."}]
            again = clean(getattr(chat_fn(retry), "content", "") or "", speaker, host, room_manager.REPLY)   # one or two sentences
            line = again if again and not echoes_last(again, signals, speaker) and not _is_filler(again) else line
        if not spoken_live and line and trails_off(line):
            retry = messages + [{"role": "assistant", "content": line},
                                {"role": "user", "content": "You trailed off. Say it as one finished sentence."}]
            done = clean(getattr(chat_fn(retry), "content", "") or "", speaker, host, turn)
            line = done if done and not trails_off(done) and not borrowed(done, signals, speaker) else ""
        if turn in (room_manager.SNIPE, room_manager.REPLY) and line and copies_recent(line, signals):
            # The small model parrots her sister's line back; ask once for her own, else say nothing.
            retry = messages + [{"role": "assistant", "content": line},
                                {"role": "user", "content": "That repeats a line already said. Answer it in your "
                                                            "own words with something new."}]
            again = clean(getattr(chat_fn(retry), "content", "") or "", speaker, host, turn)
            line = again if again and not copies_recent(again, signals) and not _is_filler(again) else ""
        if turn in (room_manager.SNIPE, room_manager.REPLY) and line:
            line = vary_opener(line, signals, host)
        if (turn == room_manager.REPLY and line and stream_on() and not _is_filler(line)
                and len(line.split()) < room_manager.SHORT_REPLY_WORDS):
            retry = messages + [{"role": "assistant", "content": line},
                                {"role": "user", "content": room_manager.TOO_SHORT_REPLY}]
            more = clean(getattr(chat_fn(retry), "content", "") or "", speaker, host, turn)
            line = more if more and len(more.split()) > len(line.split()) and not _is_filler(more) else line
        if (turn == room_manager.MONOLOGUE and line
                and room_manager.sentences(line) < room_manager.MIN_MONOLOGUE_RETRY):
            more = _expand(messages, line, speaker, chat_fn)
            for sentence in _split(more):
                if on_sentence:
                    on_sentence(sentence)
            line = f"{line} {more}".strip() if more else line
        return line
    except Exception as e:
        print(f"\033[90m[Duo] {NAMES[speaker]} had nothing: {type(e).__name__}: {e}\033[0m")
        return ""


_FILLER = re.compile(r"^(?:\W*(?:sure|whatever|ok(?:ay)?|fine|mhm|m+hm|yeah|uh-?huh|right|e+h+|huh|hmph|oh|what|lux|lumi|big sis)\W*)+$", re.I)


def _is_filler(line: str) -> bool:
    return bool(_FILLER.match(line or ""))


def _plain(text: str) -> str:
    text = re.sub(r"\[[^\]]*\]|<[^>]*>", " ", str(text or "")).lower()
    return " ".join(re.findall(r"[a-z0-9']+", text))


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
    own = r"(?:lux|shadow)" if speaker == "shadow" else r"lumi"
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


def vary_opener(line: str, signals, host: str) -> str:
    """Drop a leading "Anthony, " when the last two lines already opened with it, so a run of
    lines doesn't all start with your name."""
    m = re.match(rf"^\s*{re.escape(host)}\s*[,!:—-]+\s*(.+)$", line or "", re.S)
    if not m or not host:
        return line
    recent = [x.get("content") or "" for x in list(getattr(signals, "history", []) or [])[-2:]]
    if len(recent) == 2 and all(re.match(rf"^\W*{re.escape(host)}\b", r, re.I) for r in recent):
        rest = m.group(1).strip()
        return rest[:1].upper() + rest[1:] if rest else line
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
    if room_manager.sentences(reply) >= room_manager.MIN_MONOLOGUE:
        return ""
    if chat_fn is None:
        from modules.llm_providers import chat_sync
        chat_fn = lambda m: chat_sync(model, m, think=False, keep_alive="5m",   # noqa: E731
                                      options={"temperature": 0.9, "num_predict": 260})
    messages = _messages("lumi", signals, "Answer the user's last message.", room_manager.MONOLOGUE, "User")
    more = _expand(messages, reply, "lumi", chat_fn)
    if not more:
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


def _speak(signals, speaker: str, line: str) -> None:
    q = getattr(signals, "tts_queue", None)
    if q is not None:
        q.put(shadow.voice_line(line, shadow.voice_id()) if speaker == "shadow" else line)


def post(signals, speaker: str, line: str, speak: bool = True, to: str = "") -> dict:
    """to: the turn's target ("User", "Lumi", "Lux"), kept on the entry so later turns know
    who the line was for."""
    color = "\033[91m" if speaker == "shadow" else "\033[95m"
    print(f"\n\033[1m{color}{NAMES[speaker]}:\033[0m {line}")
    entry = {"role": "assistant", "content": line, "source": "duo"}
    if to in _TARGET_KEY:
        entry["to"] = _TARGET_KEY[to]
    if speaker == "shadow":
        entry["speaker"] = "shadow"
    signals.history.append(entry)
    save = getattr(signals, "save_history", None)
    if save:
        save()
    if speak:
        _speak(signals, speaker, line)
    return entry


def _users(signals) -> int:
    return sum(1 for m in list(signals.history) if m.get("role") == "user")


def _start() -> int:
    with _lock:
        _run["n"] += 1
        return _run["n"]


def stop() -> None:
    _start()


def _alive(signals, ticket: int, epoch: int, users: int) -> bool:
    return (ticket == _run["n"] and shadow.duo_on() and getattr(signals, "speech_epoch", 0) == epoch
            and _users(signals) <= users and not getattr(signals, "terminate", False))   # shutting down: stop


def _busy(signals) -> bool:
    q = getattr(signals, "tts_queue", None)
    return bool(getattr(signals, "AI_speaking", False)) or (q is not None and not q.empty())


def _wait_quiet(signals, alive: Callable[[], bool], limit_s: float = 60.0) -> bool:
    """Let the current line finish before the next one is thought up, so they take turns."""
    end = time.time() + limit_s
    while time.time() < end and alive():
        if not _busy(signals):
            return True
        time.sleep(0.1)
    return alive()


def _pause(seconds: float, alive: Callable[[], bool]) -> bool:
    """A beat between lines; False if the conversation ended meanwhile."""
    end = time.time() + seconds
    while time.time() < end:
        if not alive():
            return False
        time.sleep(0.05)
    return alive()


def _monologue(signals, speaker, model, instruction, chat_fn, target, alive):
    """A monologue streams: each sentence is shown and spoken as it's written, and the other one
    hears the first sentence at once (room_manager.ROOM.heard)."""
    other = "lumi" if speaker == "shadow" else "shadow"
    state = {"entry": None}

    def on_sentence(sentence: str) -> None:
        if not alive():
            return
        if state["entry"] is None:
            state["entry"] = post(signals, speaker, sentence, to=target)
            room_manager.ROOM.hear(other, sentence)
        else:
            state["entry"]["content"] = f"{state['entry']['content']} {sentence}"
            _speak(signals, speaker, sentence)
            save = getattr(signals, "save_history", None)
            if save:
                save()

    line = say(speaker, signals, model, instruction, chat_fn, turn=room_manager.MONOLOGUE,
               target=target, on_sentence=on_sentence)
    if state["entry"] is not None and line:
        state["entry"]["content"] = line          # the cleaned whole, for the chat and history
    return line if state["entry"] is not None else ""


def _converse(signals, model, turns, ticket, epoch, users, chat_fn=None, banter: bool = False) -> int:
    """turns: [(speaker, instruction)]. Each turn gets a type (room_manager.decide_turn_type) and a
    target; REFLECTIVE pacing waits for the last line to be spoken to the end, RAPID writes the next
    snipe while the last one is still playing. Returns how many lines were said.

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
        return _converse_turns(signals, model, turns, ticket, epoch, users, chat_fn, banter)
    except Exception as e:
        print(f"\033[91m[Duo] conversation failed: {type(e).__name__}: {e}\033[0m")
        return 0
    finally:
        with _lock:
            _active["n"] = max(0, _active["n"] - 1)
        room_manager.ROOM.banter_budget = None
        if got:
            _conv.release()


def _converse_turns(signals, model, turns, ticket, epoch, users, chat_fn, banter) -> int:
    said = 0
    room = room_manager.ROOM
    alive = lambda: _alive(signals, ticket, epoch, users) and not room.user_active()   # noqa: E731
    stream = stream_on() and not banter
    turns = list(turns)
    i = 0
    while i < len(turns):
        speaker, instruction, *forced = turns[i]
        if stream and (room.locked or room.wraps_up_early() or room.over_budget()):
            break                                  # wound down (or the counter is full): your turn
        room.banter_budget = (len(turns) - i) if banter else None
        overlapped = False
        if stream or room.waits_for_full_line():
            # On stream nobody talks over the other: the last line is heard to the end, then a beat.
            if not _wait_quiet(signals, alive):
                break
            if stream and not _pause(room.line_gap(speaker=speaker), alive):
                break
        else:
            overlapped = _busy(signals)
        turn = forced[0] if forced and forced[0] else room.decide_turn_type(speaker)
        target = forced[1] if len(forced) > 1 and forced[1] else room.decide_target(speaker)
        if stream and turn == room_manager.BACKCHANNEL:
            turn = room_manager.SNIPE              # on stream a grunt kills the momentum: a real line
        if stream and room.winding_down():
            instruction = f"{instruction} {room_manager.WIND_DOWN_TEXT.format(host=_host())}"
            turn, target = room_manager.SNIPE, "User"
        if not room_manager.TURN.acquire(speaker):
            break
        try:
            if turn == room_manager.MONOLOGUE:
                line = _monologue(signals, speaker, model, instruction, chat_fn, target, alive)
            else:
                line = say(speaker, signals, model, instruction, chat_fn, turn=turn, target=target)
                if line and alive():
                    post(signals, speaker, line, to=target)
            if line and alive():
                _wait_quiet(signals, alive)        # held until her line has been spoken
        finally:
            room_manager.TURN.release(speaker)
        if not line or not alive():
            break
        room.note_line(speaker, line, turn, overlapped=overlapped, target=target)
        room.note_extra()
        said += 1
        if not banter and not stream and room.grant_clapback(speaker, line, turn, target):
            other = "lumi" if speaker == "shadow" else "shadow"
            back = (other, clapback_instruction(NAMES[speaker], line), room_manager.SNIPE, NAMES[speaker])
            if i + 1 < len(turns) and turns[i + 1][0] == other:
                turns[i + 1] = back                # her turn was coming anyway: make it the clap-back
            else:
                turns.insert(i + 1, back)
            del turns[i + 2:]                      # then it's your turn
        i += 1
    return said


def _spawn(args, block: bool, banter: bool = False) -> None:
    t = threading.Thread(target=_converse, args=args, kwargs={"banter": banter}, name="duo", daemon=True)
    t.start()
    if block:                     # tests; the app never waits on a conversation
        t.join(HANDOFF_WAIT_S + 120)


def after_reply(signals, model: str, reply: str, chat_fn: Optional[Callable] = None,
                roll: Optional[float] = None, block: bool = False) -> bool:
    """Lumi has answered: Lux gets her say, and Lumi may come back at her."""
    text = (reply or "").strip()
    if not shadow.duo_on() or not text or text == "..." or text.startswith("Something went wrong"):
        return False
    host = _host()
    if stream_on() and not room_manager.ROOM.may_chime_in():
        return False                               # the hidden counter: Lumi's reply stands alone this time
    turns = [("shadow", f"Jump in on what Lumi just told {host}: disagree, mock it, or add your own take.")]
    if stream_on():
        turns += _back_and_forth("lumi", room_manager.WIND_DOWN_AFTER)   # stops itself once wound down
    elif (random.random() if roll is None else roll) < COMEBACK_CHANCE:
        turns.append(("lumi", "Answer Lux back."))
    _spawn((signals, model, turns, _start(), getattr(signals, "speech_epoch", 0), _users(signals), chat_fn), block)
    return True


def _back_and_forth(first: str, n: int) -> list:
    """n more turns, alternating from `first`, each answering the last line."""
    out, who = [], first
    for _ in range(n):
        other = NAMES["lumi" if who == "shadow" else "shadow"]
        out.append((who, f"Answer {other}: argue, one-up, or turn it on {_host()}."))
        who = "lumi" if who == "shadow" else "shadow"
    return out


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
    room = room_manager.ROOM
    asked = _last_user_text(signals)
    host = _host()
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
        line = _monologue(signals, "shadow", model, instruction, chat_fn, "User", lambda: True)
        if line:
            room.note_line("shadow", line, turn)
            room.note_extra()
            return line
        return ""
    line = say("shadow", signals, model, instruction, chat_fn,
               turn=turn, target="User")           # no reply delay: Lux answers at once
    if line:
        post(signals, "shadow", line, to="User")
        room.note_line("shadow", line, turn)
        room.note_extra()
        if solo:
            return line
        about = re.search(r"\blumi\b", _last_user_text(signals), re.I) is not None
        if stream_on():
            # Lumi answers her when you set them against each other, else only sometimes; the
            # hidden counter and the wind-down end it.
            if not about and random.random() >= room_manager.CONTINUE_CHANCE:
                return line
            first = ("lumi", clapback_instruction("Lux", line), room_manager.SNIPE, "Lux") if about else \
                    ("lumi", f"Jump in on what Lux just told {_host()}.")
            _spawn((signals, model, [first] + _back_and_forth("shadow", room_manager.WIND_DOWN_AFTER),
                    _start(), getattr(signals, "speech_epoch", 0), _users(signals), chat_fn), block)
        elif room.grant_clapback("shadow", line, turn, "User", about_other=about):
            # She took a shot at Lumi: Lumi gets one straight back once Lux has been heard.
            _spawn((signals, model, [("lumi", clapback_instruction("Lux", line), room_manager.SNIPE, "Lux")],
                    _start(), getattr(signals, "speech_epoch", 0), _users(signals), chat_fn), block)
    return line


def banter(signals, model: str, topic: str = "", lines: int = BANTER_LINES,
           chat_fn: Optional[Callable] = None, block: bool = False) -> str:
    """!duo <topic> / !duo stop: the two of them talk on their own for a few lines."""
    topic = (topic or "").strip()
    if topic.lower() in ("stop", "off"):
        stop()
        return "Alright, break it up."
    from modules import gaming_mode
    if gaming_mode.is_enabled():
        return "Gaming Mode is on, so we'll keep it down."
    if os.environ.get("LUMI_SHADOW", "1") == "0":
        return "Lux is switched off on this PC."
    if not shadow.duo_on():
        shadow.set_mode("duo")
    busy = running()              # mid-argument: this one waits for that to stop, then starts
    about = f"about: {topic[:200]}" if topic else "about whatever was just being discussed, or pick something"
    turns = [("lumi", f"Start a conversation with Lux {about}.")]
    for i in range(1, max(2, lines)):
        who = "shadow" if i % 2 else "lumi"
        other = NAMES["lumi" if who == "shadow" else "shadow"]
        ending = " Wrap it up with a last jab." if i == lines - 1 else ""
        turns.append((who, f"Reply to what {other} just said and push the conversation {about} further.{ending}"))
    _spawn((signals, model, turns, _start(), getattr(signals, "speech_epoch", 0), _users(signals), chat_fn), block,
           banter=True)
    return "One second, we're arguing. Starting that next." if busy else ""


# ---- the stream room: dead air ----
def ready_for_dead_air(signals) -> bool:
    """Nothing else is going on: Duo on, the stream room on, nobody speaking, typing or writing,
    no exchange running, not Gaming Mode or Do Not Disturb, Lux not switched off."""
    from modules import gaming_mode
    return (stream_on() and shadow.duo_on() and os.environ.get("LUMI_SHADOW", "1") != "0"
            and not running() and not _busy(signals)
            and not getattr(signals, "AI_thinking", False) and not getattr(signals, "human_speaking", False)
            and not getattr(signals, "do_not_disturb", False) and not gaming_mode.is_enabled()
            and not room_manager.ROOM.user_active())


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
    other = "shadow" if first == "lumi" else "lumi"
    host = _host()
    target = "User" if (r * 2) % 1 < room_manager.USER_SHARE else NAMES[other]
    opener = (first, room_manager.DEAD_AIR_TEXT.format(host=host, other=NAMES[other]), room_manager.REPLY, target)
    turns = [opener] + _back_and_forth(other, room_manager.WIND_DOWN_AFTER)
    print(f"\033[90m[Duo] dead air: {NAMES[first]} starts talking\033[0m")
    _spawn((signals, model or _dead_air_model(), turns, _start(), getattr(signals, "speech_epoch", 0),
            _users(signals), chat_fn), block)


def user_activity(signals=None) -> None:
    """You're typing or started talking: no new line from them (the one playing finishes;
    talking over it is a barge-in, which stops it)."""
    room_manager.ROOM.note_user_activity()
    if running():
        stop()


from modules.module import Module  # noqa: E402


class DuoStream(Module):
    """Runs room_manager.dead_air_monitor: the stream room's dead-air filler."""

    async def run(self):
        if not self.enabled or not stream_on():
            return
        await room_manager.dead_air_monitor(self.signals, ready_for_dead_air, lambda s, first: dead_air(s, first=first))
