"""Who speaks next in Duo, and what kind of thing she wants to say.

Nobody takes turns. After every line each sister puts in her own bid to speak (`bid`): was she asked
or teased, does the subject or something on screen interest her, has she been quiet, did she just
talk, how does she feel about the other one. Quiet has a bid too (`quiet_bid`). The highest wins, so
one may carry on, the other may jump in, or nobody says anything for a moment.

The winner then picks what she's after (`KINDS`): answer, disagree, wonder about something, bring up
something new, notice what just happened, drop the fight. The director only passes on that intention
and who it's for. The words, the opinion and the joke are hers (modules/duo.py `say`).

`Scene` is what the two of them have in common for one stretch of talk: the subject, how long it has
run, jokes and loose ends worth coming back to, words that are worn out. It outlives your messages,
so you can join and leave without them starting over. No model calls here.
"""

from __future__ import annotations

import collections
import json
import os
import random
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from constants import DATA_ROOT
from modules import duo_settings, perception
from modules import persona_registry as _reg
from modules import room_manager as rm

USED_PATH = os.path.join(DATA_ROOT, "tasks", "duo_topics.json")
SISTERS = ("lumi", "shadow")
TOPIC_LINES = (7, 13)          # a subject lasts about this many lines before someone moves on
SETTLE_LINES = 4               # and at least this many before two short lines count as "it's been said"
WORN_AT = 4                    # a word said this often lately is worn out
WORN_WINDOW = 40               # ...in this many lines
MEMORY_LINES = 160             # lines a new one is checked against for repeats
KEEN = 0.62                    # she wants the line this much: she may not wait for the end of her sister's
CUT_HOT, CUT_KEEN = {"shadow": 0.45, "lumi": 0.22}, {"shadow": 0.16, "lumi": 0.07}
CALLBACK_LINES = 3             # an old joke has to touch one of the last few lines
YOURS_LINES = 4                # what you say holds the floor this long: no new subject in between


@dataclass
class Move:
    """One sister's intention for the next line."""
    speaker: str
    kind: str
    instruction: str
    target: str = ""             # "User", "Lumi", "Lux" or "" (the room decides)
    turn: str = ""               # a room_manager turn type or ""
    topic: str = ""              # the new subject, for kind "topic"
    subject: str = ""            # ...and the plain thing it's about ("elevators"), when there's one
    event_id: str = ""           # the moment on screen she reacts to
    want: float = 0.5            # her bid: how much she wants to say it
    cut_in: bool = False         # she doesn't wait for the other to finish
    recall: bool = False         # her memories may help here
    own: Dict[str, Any] = field(default_factory=dict)   # ...or it's about something of her own (modules/inner_life.py)
    made: float = field(default_factory=time.time)


# ── what each of them reaches for ──
# (weight for Lumi, weight for Lux, instruction). {other} {host} {topic} are filled in.
KINDS: Dict[str, Tuple[float, float, str]] = {
    "build": (2.0, 1.0, "Take {other}'s point somewhere she didn't expect: a consequence, an example, a stranger version of it."),
    "disagree": (1.3, 2.0, "You don't agree with {other}. Say what you think instead and the actual reason."),
    "tease": (1.4, 2.0, "Tease {other} about the exact thing she just said. Be specific to it."),
    "ask": (1.2, 0.8, "Ask {other} one thing you really want to know about what she said."),
    "tangent": (1.0, 1.4, "Something in that reminded you of something else. Say what, and why."),
    "concede": (0.7, 0.35, "{other} has a point there. Admit exactly which part, in your own way, and add to it."),
    "own": (1.1, 1.1, "Say something about yourself that fits: what you like, can't stand, would do. Commit to it."),
    "scheme": (0.4, 1.0, "Propose something the two of you could do about this: a bet, a plan, a rule, a contest."),
    "callback": (0.8, 0.8, "Bring back something from earlier in this conversation that fits now: {callback}."),
    "host": (0.5, 0.7, "Pull {host} in: ask them one specific thing about this, or guess what they'd say."),
}
ANSWER = "{other} asked you something. Answer it properly first, then react if you want to."
ANSWER_SHOT = "{other} took a shot at you. Answer it: hit back, shrug it off or own it, about what she actually said."
SOFTEN = ("This has gone on long enough. Let it go the way sisters do: a small honest thing to {other}, no speech, "
          "then something lighter.")
CONTINUE = "You're not done. Add the thing you left out, or take back part of what you just said."
REACT = ("Something just happened: {event}. It happened on {host}'s side: you two only watched. "
         "React to it, to {other}. Only what is written there is known.")
REACT_SECOND = ("You both saw this: {event}. {other} already said something about it. It happened on {host}'s side: "
                "you two only watched. Give your own take on it.")
TOPIC = "Change the subject. You've been wanting to talk about {topic}. Start with your own opinion on it, not a question."
TOPIC_NOTE = "You read something about {topic}. Tell {other} the one part that stuck with you, and what you make of it."
WRAP = "You're both winding down. Close it off with one last line that lands, no question."

# Subjects, not lines: she says what she thinks about one of them. Mixed with ANGLES, used once each
# (data/tasks/duo_topics.json remembers across days).
SUBJECTS: Dict[str, Tuple[str, ...]] = {
    "both": ("breakfast", "sleep schedules", "elevators", "board games", "rain", "group chats", "museums",
             "haunted houses", "road trips", "birthday parties", "being on time", "leftovers", "aquariums",
             "old video games", "horoscopes", "karaoke", "passwords", "ghosts", "vending machines", "maps",
             "roommates", "chain letters", "robots in films", "time travel", "dentists", "cats", "plants",
             "convenience stores", "awkward silences", "lost socks", "secret recipes", "airports",
             "first impressions", "nicknames", "superstitions", "umbrellas", "reality shows", "escape rooms",
             "handwriting", "public transport", "camping", "snow days", "collecting things",
        "toast", "moving house", "hotel rooms", "school lunches", "thunderstorms", "bad movies", "ferris wheels",
        "hiccups", "alarm clocks", "shopping lists", "daylight saving time", "the last slice of pizza",
        "small talk", "waiting rooms", "magic tricks", "fortune cookies", "snow globes", "crosswords", "doorbells",
        "picnics", "wedding speeches", "voicemail", "lighthouses", "treehouses", "train stations", "tattoos",
        "hide and seek", "the moon", "deep sea fish", "bees", "penguins", "octopuses", "dinosaurs", "crows",
        "dogs in sweaters", "cloud shapes", "tongue twisters", "jigsaw puzzles", "garage sales",
        "lost and found boxes", "flags", "street names", "statues", "theme parks", "water slides", "mini golf",
        "paper planes", "kites", "sandcastles", "pancakes", "soup", "spicy food", "pineapple on pizza", "cereal",
        "ice cream flavours", "midnight snacks", "cooking shows", "sandwiches", "lying to be nice", "saying sorry",
        "keeping secrets", "holding grudges", "giving gifts", "being early", "borrowing things",
        "changing your mind", "giving advice", "white lies", "what makes something art", "whether luck is real",
        "growing up", "being famous", "being bored", "homesickness", "nostalgia", "courage", "fairness", "silence",
        "jealousy", "trust", "living forever", "reading minds", "being invisible", "desert islands",
        "alternate universes", "dreams", "sleepwalking", "déjà vu", "aliens", "monsters under the bed", "vampires",
        "fairy tales", "detective stories", "sequels", "plot twists", "opening credits", "musicals", "cover songs",
        "one-hit wonders", "lyrics people get wrong", "ringtones", "emoji", "spelling mistakes", "long emails",
        "read receipts", "usernames", "software updates", "printers", "captchas", "tabs left open", "keyboards",
        "loading screens", "tutorial levels", "save points", "side quests", "final bosses",
        "character creation screens", "co-op games", "crafting", "pixel art", "speed limits", "traffic lights",
        "new year's resolutions", "costumes", "pumpkins", "gingerbread houses", "summer holidays", "Mondays",
        "Sunday evenings", "the smell of old books", "bookmarks", "stationery", "hoodies", "sunglasses indoors",
        "matching outfits", "hats", "mirrors", "photo booths", "posing for pictures", "lucky charms",
        "coin tosses", "dares", "rock paper scissors",),
    "lumi": ("deckbuilder games", "city pop", "tea", "night trains", "good endings", "autumn", "old maps of the sky",
             "slow films", "bug reports", "rewatching a show", "quiet people", "loops in songs", "libraries at night",
             "instant ramen upgrades", "how long a century feels",
        "stargazing", "chess openings", "handwritten letters", "slow trains", "jazz at low volume",
        "the word 'almost'", "people-watching", "unfinished novels", "rain on windows", "empty streets at night",
        "well-made tools", "puzzles without answers", "footnotes", "being underestimated", "tidy desks",),
    "shadow": ("rhythm games", "speedruns", "energy drinks", "hyperpop", "stolen snacks", "leaderboards", "villains",
               "loud shoes", "winning on a technicality", "pranks", "fireworks", "arcades", "being the youngest",
               "claw machines", "boss fights",
        "glitter", "dodgeball", "drum solos", "being told no", "cheat codes", "trophies", "scary rides",
        "prank calls", "neon signs", "arguing with referees", "races", "sour sweets", "wrestling", "dance battles",
        "breaking a record",),
}
ANGLES = ("the most overrated thing about {s}", "the one rule everyone should follow about {s}",
          "what people get wrong about {s}", "the worst possible version of {s}",
          "whether anyone would miss {s}", "how you'd run {s} if you were in charge",
          "which of you is worse at {s}", "the secret importance of {s}", "the best thing about {s}",
          "a bet about {s}", "what someone's taste in {s} tells you about them", "{s}, worth the trouble or not")

_STOP = set("""a an the and or but so to of in on at for with is are was were be been it it's its i i'm im you you're
your my me we us they them he she her his this that that's there here what how why who not no do don't does did just
like really very too all can can't will would could should have has had get got go going oh ok okay yeah well um uh if
as than then about from out up down one thing things when where because even still some any more much know think say
said want make lux lumi let let's now never always maybe right sis big actually only own into over after before being
them those these their our what's you've i've i'll you'll she's we're isn't doesn't didn't won't wouldn't someone
something nothing anything everything every""".split())


_ASKED = re.compile(r"\b(?:talk|chat|argue|gossip) about\s+(?:the\s+)?(.{2,80}?)(?:\s+(?:instead|now|please|then|for a (?:bit|while)))*\s*[?.!]*$", re.I)


def asked_topic(text: str) -> str:
    """"Can we talk about music instead?" is about music. "" when you didn't ask for a subject."""
    m = _ASKED.search(" ".join(str(text or "").split()))
    topic = m.group(1).strip(" ,") if m else ""
    return "" if topic.lower() in ("it", "that", "this", "me", "you", "him", "her", "them", "something else", "yourself",
                                   "yourselves", "something") else topic


def words(text: str) -> List[str]:
    text = re.sub(r"\[[^\]]*\]", " ", str(text or "")).lower().replace("’", "'")
    return re.findall(r"[a-z][a-z']+", text)


def content_words(text: str) -> List[str]:
    return [w for w in words(text) if w not in _STOP and len(w) > 2]


# Something that hurts, in your own words. For GENTLE_S after it they stay with you: GENTLE_LINES lines, then quiet.
PAINFUL = re.compile(
    r"\b(?:died|dead|passed away|funeral|cancer|hospital|diagnos\w+|miscarr\w+|suicid\w+|cr(?:y|ied|ying)|dumped|br(?:oke|eaking|oken) up|divorc\w+|"
    r"(?:got|was|been|getting) fired|laid off|lost my|yelled at me|panic(?:king)?|anxi\w+|depress\w+|hopeless|worthless|lonely|so alone|"
    r"(?:rough|awful|terrible|horrible|worst|bad|shit\w*|hard) (?:day|week|night|news|time)|hate myself|scared|can't (?:cope|do this|take (?:it|this))|overwhelmed|"
    r"stressed|feel(?:ing)? (?:\w+ )?(?:stupid|sad|empty|awful|terrible|down|like (?:crap|shit|a failure))|failed my|heartbroken|miss (?:him|her|them) so|"
    r"(?:gonna|going to|really|already|will|i'll) (?:\w+ )?miss (?:him|her|them)|"
    # ...or you mean it, and it's about them
    r"brushed off|(?:be|being) (?:straight|honest|real) with you|(?:take|taking|took) (?:it|me|this|that) seriously|(?:feel|felt) (?:ignored|unheard|dismissed|small)|"
    r"(?:it|that) (?:kind of |kinda |really |sort of )?(?:bothers|bothered|upset|upsets|stung) me|"
    # ...or they're unwell and want it calm
    r"headache|migraine|fever|throwing up|threw up|(?:feel|feeling) (?:really |so )?(?:sick|ill)|"
    r"i'm (?:being )?serious|i mean it|not (?:kidding|joking)|(?:wasn't|isn't|not|stop being) funny|that (?:really )?hurt|you embarrassed|hurt my feelings|"
    r"please (?:don't|stop))\b", re.I)
_LOOSE = re.compile(r"\b(?:dead|cry(?:ing)?|cried|scared|stressed|worst|awful|terrible|horrible|bad)\b", re.I)       # said for fun as often as not
HARD: "collections.deque" = collections.deque(maxlen=60)       # messages of yours that were hard news (modules/inner_life.py keeps nothing from around them)
GENTLE_S, GENTLE_LINES = 7200.0, 2     # until you move on (half an hour of silence isn't that); one thing each, then they listen
GENTLE_YOURS = 3               # messages of yours it still colours when they don't say so themselves
LISTEN_S = 600.0               # ...with hardly a line while you say nothing: every two minutes it was "you're doing fine" again
MOVES_ON = re.compile(r"^\W*(?:(?:ok|okay|k|right|alright|so|well|oh)\b[\s,.]*(?:enough|back to|new|different|next|moving on|i should|what|which|who|lets|let's)\b|(?:right )?enough of|moving on|new topic|by the way|btw)|\b(?:talk|chat) about (?:something|anything) (?:else|normal|different|nice|dumb|stupid)\b|\bdistract me\b", re.I)
CHEERFUL = re.compile(r"\b(?:l+o+l+|lmao|ha(?:ha)+|yay|anyway|never ?mind|nvm|change the subject|cheer me up|distract me)\b|!!", re.I)
PLAY = re.compile(r"\b(?:what if|plot twist|let'?s (?:pretend|play|say|imagine)|pretend|imagine|make[- ]believe|once upon a time|(?:you're|ur|you are) (?:the|my) \w+ (?:and|now))\b", re.I)
PLAY_YOURS = 3                 # a game lasts for this many more messages of yours that don't say so
LEAVING = re.compile(r"\b(?:good ?night|g'?night|nighty|night (?:soon|all|you two|both|girls)|bye|see (?:you|ya)|going to (?:bed|sleep)|off to bed|heading (?:out|off|to bed)|gotta go|ttyl)\b|"
                     r"^\W*(?:k|ok|okay|alright)?\W*night\W*$", re.I)

# "heading out to the shop, back in ten" isn't good night: they wished each other sweet dreams for ten lines over it.
SOON_BACK = re.compile(r"\b(?:brb|be right back|right back|back (?:in|soon|later|before|by|at)|(?:won'?t|not) be long|in a (?:sec|minute|bit)|one (?:sec|minute)|hold on|"
                       r"to (?:the|a) (?:shop|store|gym|kitchen|bathroom|door|post office|supermarket)|to (?:work|class|school|lunch))\b", re.I)


FOR_GOOD = re.compile(r"\b(?:good ?night|g'?night|to (?:bed|sleep)|won'?t be back)\b|\bbye\b(?!.*\bback (?:in (?:a|\w+$|\d|five|ten)|soon)\b)", re.I)


def leaving(text: str) -> bool:
    """You're off for the night, or for good; not out for a moment."""
    text = text or ""
    return bool(LEAVING.search(text)) and (not SOON_BACK.search(text) or bool(FOR_GOOD.search(text)))


class Scene:
    """What the two of them share during a stretch of talk."""

    def __init__(self, clock=time.time) -> None:
        self.clock = clock
        self.lock = threading.RLock()
        self.reset()

    def reset(self) -> None:
        with self.lock:
            self.started = 0.0
            self.deadline = 0.0             # 0: no session, just an exchange
            self.topic = ""
            self.topic_lines = 0
            self.topic_len = random.randint(*TOPIC_LINES)
            self.kinds: "collections.deque" = collections.deque(maxlen=8)       # (speaker, kind)
            self.said: Dict[str, int] = {"lumi": 0, "shadow": 0}
            self.recent: "collections.deque" = collections.deque(maxlen=MEMORY_LINES)   # (speaker, text)
            self.jokes: List[str] = []
            self.open: List[str] = []
            self.stance: Dict[str, str] = {}
            self.yours = 0                  # lines still about what you just said
            self.gentle_until = 0.0         # you told them something painful: no new subject and no game news until then
            self.gentle_lines = 0
            self.gentle_yours = 0
            self.hard = ""                  # what it was, in your words
            self.was_gentle = False         # before your last message
            self.said_at = 0.0              # when one of them last spoke
            self.play = 0                   # you've started a game or a what-if: your messages it still lasts
            self.away = False               # you've stepped away for a moment
            self.leaving = False            # you've said good night: a goodbye each, then quiet
            self.moment = ("", 0)           # the last thing on your side they reacted to, and how many lines there were then
            self.past: List[str] = []       # one line on each finished subject
            self.done: List[str] = []       # what the finished subjects were
            self.sentences: set = set()     # every whole sentence either of them said, for as long as they talk
            self.noted_at = 0               # lines when the notes were last written
            self.lines = 0
            self.pauses = 0                 # quiet moments in a row
            self.own_last = False           # the last new subject was something of her own
            self.moved = False              # a new subject was brought up at least once

    # ---- a session ("let them talk") ----
    def begin(self, minutes: float, topic: str = "") -> None:
        with self.lock:
            self.reset()
            self.started = self.clock()
            self.deadline = self.started + max(1.0, float(minutes)) * 60
            self.topic = (topic or "").strip()[:200]

    def felt(self, text: str, care: bool, still: bool | None = None, in_game: bool = False) -> None:
        """What the model made of your last message (modules/duo.py `_notice`); it reads better than the words do.
        `still`: is it still about the hard news from before? None when nobody asked. `in_game`: a game is running and the model
        rated it 0, so "I almost died" was Minecraft, whatever the word list says (they went quiet for ten minutes)."""
        with self.lock:
            if care or still:
                if care and not (self.was_gentle and self.hard):
                    self.hard = text
                self.gentle_until, self.gentle_yours = self.clock() + GENTLE_S, GENTLE_YOURS
                if care:
                    HARD.append(text)
            elif in_game or not PAINFUL.search(_LOOSE.sub(" ", text)):
                # "i'm dead, that was so funny" never was serious. After something that was, one plain message still belongs to it
                # ("eight years. the slide had a little sunset on it") unless it says you're moving on; the second one ends it.
                if still is None and self.was_gentle and self.gentle_yours >= GENTLE_YOURS - 1 and not MOVES_ON.search(text) and not CHEERFUL.search(text):
                    return
                self.gentle_until, self.gentle_yours = 0.0, 0

    def gentle(self) -> bool:
        return self.clock() < self.gentle_until

    def active(self) -> bool:
        return self.deadline > 0 and self.clock() < self.deadline

    def left_s(self) -> float:
        return max(0.0, self.deadline - self.clock()) if self.deadline else 0.0

    def end(self) -> None:
        self.deadline = 0.0

    # ---- what was said ----
    def note(self, speaker: str, text: str, kind: str = "", topic: str = "") -> None:
        with self.lock:
            topic = topic or (asked_topic(text) if speaker == "user" else "")
            if topic:
                self.change_topic(topic)
            self.recent.append((speaker, text))
            self.topic_lines += 1
            self.lines += 1
            self.pauses = 0
            if speaker == "user":
                # A short answer of yours still gets one from them before anything new.
                self.yours = 0 if topic else YOURS_LINES if len(words(text)) >= 4 else max(self.yours, 2)
                hurts = bool(PAINFUL.search(text))
                self.was_gentle = self.gentle()
                if hurts and not (self.was_gentle and self.hard):
                    self.hard = text
                self.gentle_yours = GENTLE_YOURS if hurts else self.gentle_yours - 1
                if hurts or self.gentle_yours < 0 or topic or CHEERFUL.search(text):
                    self.gentle_until = self.clock() + GENTLE_S if hurts else 0.0
                self.gentle_lines = 0                    # "he keeps texting me from the bed" is still about the hospital
                self.leaving = leaving(text)
                self.away = not self.leaving and bool(re.search(r"\bbrb\b|\bright back\b|\bheading (?:out|off)\b", text, re.I) or (LEAVING.search(text) and SOON_BACK.search(text)))
                self.play = PLAY_YOURS + 1 if PLAY.search(text) else 0 if topic or hurts or re.search(r"\b(?:anyway|for real|seriously)\b", text, re.I) else max(0, self.play - 1)
            if speaker in self.said:
                self.sentences.update(x for x in _whole(text))
                self.yours = max(0, self.yours - 1)
                self.gentle_lines += 1
                self.said_at = self.clock()
                self.said[speaker] += 1
                self.kinds.append((speaker, kind or "line"))

    def change_topic(self, topic: str) -> None:
        with self.lock:
            if self.topic and self.topic != topic:
                self.done = (self.done + [self.topic])[-12:]
            self.topic, self.topic_lines, self.moved = topic, 0, True
            self.moment = ("", 0)
            self.topic_len = random.randint(*TOPIC_LINES)
            self.stance = {}

    def notes(self, data: Dict[str, Any]) -> None:
        """What the note-taker made of the last stretch (duo_session.take_notes)."""
        def line(v, cap=160):
            return " ".join(str(v or "").split())[:cap]
        with self.lock:
            if line(data.get("about")):
                self.past = (self.past + [line(data["about"])])[-8:]
            self.jokes = _merge(self.jokes, [line(x, 120) for x in _as_list(data.get("jokes"))], 5)
            # A small model likes to answer with a line of theirs; a loose end is a note, not a quote.
            loose = [line(x, 120).strip("\"' ") for x in _as_list(data.get("open"))]
            self.open = _merge([], [x for x in loose if 3 <= len(words(x)) and not self._quotes(x)], 3)
            for key, sp in (("lumi_thinks", "lumi"), ("lux_thinks", "shadow")):
                if line(data.get(key)):
                    self.stance[sp] = line(data[key])
            self.noted_at = self.lines

    def _quotes(self, text: str) -> bool:
        mine = words(text)
        runs = {tuple(mine[i:i + 4]) for i in range(max(0, len(mine) - 3))}
        return any(tuple(w[i:i + 4]) in runs for _, t in self.recent for w in (words(t),) for i in range(max(0, len(w) - 3)))

    def callback(self) -> str:
        """Something from earlier that belongs to what they're on now, or "": a joke with no link to the last few
        lines only sounds like she lost the thread. Used once (`take_back`)."""
        with self.lock:
            now = {w for _, t in list(self.recent)[-CALLBACK_LINES:] for w in content_words(t)} | set(content_words(self.topic))
            pool = [x for x in self.jokes + self.open if now & set(content_words(x))]
            return pool[int(random.random() * len(pool)) % len(pool)] if pool else ""

    def take_back(self, what: str) -> None:
        """She has brought it up again: that was the once."""
        with self.lock:
            self.jokes = [x for x in self.jokes if x != what]
            self.open = [x for x in self.open if x != what]

    def loose_end(self) -> str:
        """Something unfinished to go back to, or "". Not the subject they've only just been on: that isn't a change."""
        with self.lock:
            lately = collections.Counter(w for _, t in list(self.recent)[-8:] for w in set(content_words(t)))
            for x in self.open:
                if not any(lately[w] >= 2 for w in content_words(x)):
                    self.open.remove(x)
                    return x
        return ""

    def worn(self, n: int = 6) -> List[str]:
        """Words the two of them have leaned on lately, most used first (never the subject itself). One
        left over from an earlier subject wears out sooner: that's how an old joke follows them around."""
        with self.lock:
            lines = list(self.recent)[-WORN_WINDOW:]
            topic = set(content_words(self.topic))
            before = lines[:-self.topic_lines or None] if self.moved else []
        seen = collections.Counter(w for _, t in lines for w in set(content_words(t)))
        old = collections.Counter(w for _, t in before for w in set(content_words(t)))
        return [w for w, c in seen.most_common(40) if (c >= WORN_AT or old[w] >= WORN_AT - 1) and w not in topic][:n]

    def opening_habit(self, speaker: str) -> str:
        """The word at least three of her last five lines start with ("" if none). "You're", "You'd" and "You"
        are the same habit."""
        with self.lock:
            mine = [words(t)[:1] for sp, t in self.recent if sp == speaker][-5:]
        first = collections.Counter(w[0].split("'")[0] for w in mine if w).most_common(1)
        return first[0][0] if first and first[0][1] >= 3 else ""

    def worn_phrases(self, n: int = 3) -> List[str]:
        """Four words in a row said three times or more in the last stretch, small words and all ("you're the one who")."""
        with self.lock:
            lines = [words(t) for sp, t in list(self.recent)[-80:] if sp != "user"]
        seen = collections.Counter(g for w in lines for g in {tuple(w[i:i + 4]) for i in range(len(w) - 3)})
        return [" ".join(g) for g, c in seen.most_common(n) if c >= 3]

    def lines_on_topic(self, most: int) -> int:
        """How many of the last lines belong to this subject. Shown more, a small model drags the old one along."""
        return max(1, min(most, self.topic_lines)) if self.moved else most

    def word_for_word(self, line: str) -> bool:
        """A whole sentence of it was said before, however long ago."""
        with self.lock:
            return any(x in self.sentences for x in _whole(line))

    def repeats(self, line: str, speaker: str, openings: bool = True) -> str:
        """A run of five words (three that matter) either of them already used in this scene, or (with
        openings) an opening of hers used twice lately. "" if it's fresh."""
        mine = words(line)
        with self.lock:
            past = [x for x in self.recent if x[0] != "user"]
        if len(mine) >= 5:
            grams = [tuple(mine[i:i + 5]) for i in range(len(mine) - 4)]
            grams = [g for g in grams if sum(w not in _STOP for w in g) >= 3]
            for _, t in reversed(past):
                theirs = words(t)
                have = {tuple(theirs[i:i + 5]) for i in range(len(theirs) - 4)}
                for g in grams:
                    if g in have:
                        return " ".join(g)
        head = tuple(mine[:2])
        if openings and len(mine) > 4 and len(head) == 2:
            same = sum(tuple(words(t)[:2]) == head for _, t in past[-10:])
            if same >= 2:
                return " ".join(head)
            starts = sum(words(t)[:1] == mine[:1] for _, t in past[-8:])
            if starts >= 3 and mine[0] not in ("i", "you", "i'm", "you're"):
                return mine[0]
        return ""


def _whole(text: str) -> List[str]:
    """Its sentences of four words or more, without tags, case or punctuation."""
    parts = re.split(r"(?<=[.!?…])\s+", re.sub(r"\[[^\]]*\]", " ", text or ""))
    return [" ".join(w) for w in (re.findall(r"[a-z0-9']+", x.lower().replace("’", "'")) for x in parts) if len(w) >= 4]


def _as_list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else [v] if v else []


def _merge(old: List[str], new: List[str], cap: int) -> List[str]:
    out = [x for x in old if x]
    for x in new:
        if x and all(len(set(content_words(x)) & set(content_words(y))) < 3 for y in out):
            out.append(x)
    return out[-cap:]


SCENE = Scene()


_AGAINST = re.compile(r"\b(?:but|no|nah|nope|not|never|actually|instead|wait|wrong|unless|\w+n't)\b", re.I)


def settled(lines) -> bool:
    """Both sisters have just agreed in a few words ("It's a solid name." "Hard to beat."): there's nothing left to say about it,
    and a third line only says it again. lines: [(speaker, text)], newest last."""
    last = list(lines)[-2:]
    if len(last) < 2 or last[0][0] == last[1][0] or any(sp not in SISTERS for sp, _ in last):
        return False
    bare = [re.sub(r"\[[^\]]{1,40}\]", " ", t) for _, t in last]
    return all(len(t.split()) <= 7 and "?" not in t and not _AGAINST.search(t.replace("\u2019", "'")) for t in bare)


def spent(scene) -> bool:
    """Nothing left in it: `settled`, or both have reacted to the same moment on your side and neither line asks, argues or picks on the
    other. A third line about it is "finally, some real loot" again."""
    if settled(scene.recent):                      # the old subject's last line and the new one's first are two short lines too
        return (scene.topic_lines if scene.moved else scene.lines) >= SETTLE_LINES
    kinds, last = list(scene.kinds)[-2:], (list(scene.recent) or [("", "")])[-1]
    if len(kinds) < 2 or any(k != "react" for _, k in kinds) or kinds[0][0] == kinds[1][0] or last[0] not in SISTERS:
        return False
    text = re.sub(r"\[[^\]]{1,40}\]", " ", last[1]).replace("\u2019", "'")
    calm = re.sub(r"(?i)\bactually\b", "", text)                 # "they're actually getting good stuff" argues with nobody
    return "?" not in text and not _AGAINST.search(calm) and not rm.aims_at(text, "", "lumi" if last[0] == "shadow" else "shadow")


# ── the bids ──
def _news(speaker: str) -> Optional[tuple]:
    return None if SCENE.gentle() else perception.FIELD.news_for(_reg.persona_of(speaker))


def bid(speaker: str, scene: Scene, room, roll: Optional[float] = None) -> float:
    """How much she wants the next line, 0-1. Her own reasons only: nobody hands her a turn."""
    r = random.random() if roll is None else roll
    want = 0.42 + duo_settings.level().eager + (r - 0.5) * 0.2
    last, text = room.last_speaker, room.last_text or ""
    mine = rm.NAMES[speaker]
    if last == speaker:
        want -= 0.30                                      # she just spoke
        run = 0
        for sp, _ in reversed(list(scene.kinds)):
            if sp != speaker:
                break
            run += 1
        want -= 0.15 * max(0, run - 1)
    elif last in SISTERS:
        if room.last_target == mine or rm.aims_at(text, room.last_target, speaker):
            want += 0.18
        if text.rstrip().endswith("?"):
            want += 0.18 if room.last_target != "User" else 0.0
        if rm.hostility(text) >= 0.5:
            want += 0.08
    elif last == "user":
        want += 0.15
    want += 0.05 * min(2, room.urge.mentions(speaker, text))
    news = _news(speaker)
    if news and news[1] >= 0.45:
        want += 0.45 * news[1]
    want += 0.12 * room.urge.score.get(speaker, 0.0)
    total = sum(scene.said.values())
    if total >= 6:                                        # she's hardly had a word in, or all of them
        want -= (scene.said[speaker] / total - 0.5) * 0.5
    try:                                                  # sulking: she lets it pass more often
        from modules import autonomy, persona_state
        if autonomy.on():
            pid = _reg.persona_of(speaker)
            other = "lux" if pid == "lumi" else "lumi"
            intent = persona_state.intent_for(persona_state.load(pid), other)
            want += {"provoke": 0.04, "comfort": 0.02, "ignore": -0.10}.get(intent, 0.0)
    except Exception:
        pass
    return max(0.0, min(1.0, want))


def quiet_bid(scene: Scene, room, roll: Optional[float] = None) -> float:
    """How right a moment of quiet would be: after a long run or a line that closed something."""
    r = random.random() if roll is None else roll
    if (scene.gentle() or scene.leaving) and scene.gentle_lines >= GENTLE_LINES and scene.clock() - scene.said_at < LISTEN_S:
        return 1.1                                        # said enough: wait for you
    q = 0.30 + (r - 0.5) * 0.16
    text = (room.last_text or "").strip()
    if text.endswith("?"):
        q -= 0.15
    elif len(words(text)) <= 5:
        q += 0.05
    if scene.topic_lines >= scene.topic_len:
        q += 0.10
    if not scene.pauses and spent(scene):
        q += 0.25
    return max(0.0, q - 0.2 * scene.pauses)               # one pause, not a fade-out


# ── the choice ──
def next_move(scene: Scene, room, host: str, may_pause: bool = True) -> Optional[Move]:
    """The next line's speaker and intention, or None for a moment of quiet."""
    bids = {s: bid(s, scene, room) for s in SISTERS}
    who = max(SISTERS, key=lambda s: bids[s])
    if may_pause and quiet_bid(scene, room) > bids[who]:
        return None
    if not scene.pauses and scene.yours and spent(scene):
        return None                                       # it's still your subject, and it's been said: leave you room
    m = choose(who, scene, room, host)
    m.want = bids[who]
    # An interruption needs a reason: she's hot about it and was the one aimed at.
    heated = room.last_speaker not in (who, "user", "") and (
        rm.hostility(room.last_text) >= 0.5 or room.heat > 0.6)
    # Now and then she simply can't wait. Never when something hurts.
    keen = room.last_speaker not in (who, "user", "") and m.want >= KEEN
    chance = (CUT_HOT if heated else CUT_KEEN if keen else {}).get(who, 0.0)
    m.cut_in = bool(m.kind in ("shot", "disagree", "tease", "react") and not scene.gentle() and random.random() < chance)
    return m


def choose(speaker: str, scene: Scene, room, host: str) -> Move:
    """What she wants to do with the line."""
    other_key = "shadow" if speaker == "lumi" else "lumi"
    other = rm.NAMES[other_key]
    fill = {"other": other, "host": host, "topic": scene.topic, "callback": "", "event": ""}
    last, text = room.last_speaker, room.last_text or ""

    news = _news(speaker)
    if news and news[1] >= 0.45:
        e = news[0]
        fill["event"] = e.text[:220]
        second = perception.FIELD.reactions(e.id) > 0
        return Move(speaker, "react", (REACT_SECOND if second else REACT).format(**fill), target=other, event_id=e.id)
    asked = [k for _, k in list(scene.kinds)[-3:]].count("answer")          # an interview isn't a conversation
    if last == other_key and text.rstrip().endswith("?") and room.last_target != "User" and asked < 2:
        return Move(speaker, "answer", ANSWER.format(**fill), target=other, turn=rm.REPLY)
    if not scene.yours and not scene.gentle() and not scene.leaving and (scene.topic_lines >= scene.topic_len or spent(scene) or (scene.active() and not scene.topic and scene.lines > 1)):
        return new_topic(speaker, scene, host, other)
    if last == speaker:
        return Move(speaker, "continue", CONTINUE, target=other)
    if last == other_key and rm.aims_at(text, room.last_target, speaker) and rm.hostility(text) >= 0.5:
        if room.heat > 0.7 and random.random() < (0.45 if speaker == "lumi" else 0.25):
            return Move(speaker, "soften", SOFTEN.format(**fill), target=other, turn=rm.REPLY)
        return Move(speaker, "shot", ANSWER_SHOT.format(**fill), target=other)

    recent = {k for s, k in list(scene.kinds)[-5:]} | {k for s, k in list(scene.kinds)[-8:] if s == speaker}
    col = 0 if speaker == "lumi" else 1
    pool = []
    for kind, row in KINDS.items():
        if scene.yours and kind in ("tangent", "scheme"):      # your story is still going: no "anyway, we need a rule"
            continue
        w = row[col] * (0.15 if kind in recent else 1.0)
        if kind == "callback":
            fill["callback"] = scene.callback()
            if not fill["callback"] or scene.lines < 10:
                continue
        if kind in ("tease", "disagree") and room.heat > 0.6:
            w *= 0.4
        pool.append((kind, w))
    pick = random.random() * sum(w for _, w in pool)
    for kind, w in pool:
        pick -= w
        if pick <= 0:
            break
    if kind == "callback":
        scene.take_back(fill["callback"])
    turn = rm.MONOLOGUE if kind in ("own", "tangent") and random.random() < 0.12 else ""
    return Move(speaker, kind, KINDS[kind][2].format(**fill), target="User" if kind == "host" else other if scene.active() else "",
                turn=turn, recall=kind in ("own", "callback"))


# ── something new to talk about ──
def _used() -> List[str]:
    try:
        with open(USED_PATH, encoding="utf-8") as f:
            raw = json.load(f)
        return [str(x) for x in raw][-400:] if isinstance(raw, list) else []
    except (OSError, ValueError):
        return []


def _remember_used(key: str) -> None:
    rows = (_used() + [key])[-400:]
    try:
        os.makedirs(os.path.dirname(USED_PATH), exist_ok=True)
        with open(USED_PATH + ".tmp", "w", encoding="utf-8") as f:
            json.dump(rows, f)
        os.replace(USED_PATH + ".tmp", USED_PATH)
    except OSError:
        pass


def _from_notes(pid: str) -> str:
    """Something she read up on by herself (modules/curiosity.py), used once."""
    try:
        from modules import curiosity
        store = curiosity.shared_store()
        rows = store.unsurfaced(1, persona=pid)
        if rows:
            store.mark_surfaced([rows[0]["id"]])
            return f"{rows[0]['topic']}: {rows[0]['note'][:220]}"
    except Exception:
        pass
    return ""


def _headline(used: List[str]) -> str:
    try:
        from modules import live_knowledge
        items = list(live_knowledge._news["items"])
    except Exception:
        return ""
    fresh = [h for h in items if h[:80] not in used and not _GRIM.search(h)]
    return fresh[int(random.random() * len(fresh)) % len(fresh)] if fresh else ""


_GRIM = re.compile(r"\b(kill\w*|dead|death\w*|die[sd]?|shoot\w*|shot|war|attack\w*|murder\w*|rape\w*|abuse\w*|suicid\w*|"
                   r"bomb\w*|crash\w*|victim\w*|hostage\w*|massacre|genocide|terror\w*|election|president|senat\w*)\b", re.I)


def new_topic(speaker: str, scene: Scene, host: str, other: str) -> Move:
    """Where she takes it next: something of her own first (a loose end, a plan, what she's curious about, a view that hasn't
    come up in days), else something she read, a headline, or a subject from the list she hasn't used."""
    used, r = _used(), random.random()
    if not scene.own_last:                          # every other time: a talk made only of old business has nothing new in it
        from modules import inner_life
        mine = inner_life.wants(_reg.persona_of(speaker), 1)
        if mine:
            scene.own_last = True
            inner_life.used([mine[0]["id"]])
            return Move(speaker, "topic", inner_life.bring_up(mine[0], other, host), target=other, turn=rm.REPLY,
                        topic=mine[0]["about"], own=mine[0])
    scene.own_last = False
    if r < 0.25:
        note = _from_notes(_reg.persona_of(speaker))
        if note:
            return Move(speaker, "topic", TOPIC_NOTE.format(topic=note, other=other), target=other,
                        turn=rm.REPLY, topic=note.split(":")[0])
    if r < 0.35:
        h = _headline(used)
        if h:
            _remember_used(h[:80])
            return Move(speaker, "topic", f"You saw a headline today: \"{h[:200]}\". You only know the headline. "
                                          f"Say what you make of it, to {other}.", target=other, turn=rm.REPLY, topic=h[:100])
    loose = scene.loose_end() if r < 0.45 else ""
    if loose:
        return Move(speaker, "topic", f"Go back to something you two never finished: {loose}. Say where you stand on it now.",
                    target=other, turn=rm.REPLY, topic=loose)
    pool = list(SUBJECTS["both"]) + list(SUBJECTS[speaker]) * 2
    pool += [w for w in room_interests(speaker) if w not in ("lumi", "lux")]
    lately = set(used[-250:])
    fresh = [s for s in pool if s not in lately] or [s for s in pool if s not in used[-60:]] or pool
    subject = fresh[int(random.random() * len(fresh)) % len(fresh)]
    angle = ANGLES[int(random.random() * len(ANGLES)) % len(ANGLES)].format(s=subject, host=host)
    _remember_used(subject)
    return Move(speaker, "topic", TOPIC.format(topic=angle), target=other, turn=rm.REPLY, topic=angle,
                subject=subject)


def room_interests(speaker: str) -> Tuple[str, ...]:
    return rm.load_interests(speaker)
