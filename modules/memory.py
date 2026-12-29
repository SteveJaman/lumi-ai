"""
Long-term memory module.

ChromaDB-backed. Every ~10 messages, a background reflection pass asks
the LLM to extract facts from the recent conversation. Each fact is
stored with metadata: timestamp, importance (0-1), emotional_valence,
session_id, and user_id.

Retrieval reweights results by importance and recency, not just semantic
similarity. Older memories naturally fade; important recent ones surface.

Phase 10.15 — per-user isolation
--------------------------------
Every stored fact carries a `user_id` matching HOST.user_id at write
time. Every read path (get_prompt_injection, query_temporal, list_all,
get_by_id, export_all, update_memory, delete_memory) filters by the
current user. A migration pass on init backfills legacy rows (created
before this phase) with user_id="anthony" so the default host keeps
seeing their existing history.

Library RAG
-----------
A second ChromaDB collection, `library_docs`, holds chunks of
user-supplied reference documents (PDF, TXT, MD, DOCX, JSON) that have
been dropped into data/library/. The LibraryIndexer module walks that
folder and calls into this class to store chunks. The prompter pulls
matching chunks on every turn.

Storage lives under data/memories/ after the folder reorg:
  data/memories/chroma.db             — ChromaDB persistence dir
  data/memories/memoryinit.json       — optional seed file
"""

from modules.module import Module
from constants import (
    AI_NAME, HOST, MEMORY_PROMPT, LLM_ENDPOINT, MODEL_NAME,
    MEMORY_QUERY_MESSAGE_COUNT, MEMORY_RECALL_COUNT,
    FAST_MODEL_NAME, DATA_ROOT,
)
from modules.llm_providers import chat_sync, LLMResponse
from chromadb.config import Settings
import chromadb

from modules.rag import HybridIndex
from modules import memory_facts
from modules import persona_registry as _reg
from modules import shared_memory_gate
import requests
import json
import uuid
import asyncio
import copy
import os
import math
import datetime
import re
import time


RELATION_PROMPT = """Below is a chat where two AI sisters, Lumi and Lux, both talked. Find what happened
BETWEEN THE TWO SISTERS that is worth remembering later: a running gag, a grudge, a promise, or an
argument. Ignore facts about the user, and ignore ordinary chat. Most excerpts have none: then output nothing.

For each one, output one JSON object per line, nothing else:
{"kind": "gag" | "grudge" | "promise" | "argument", "text": "<what happened, third person, one sentence>",
 "lumi_view": "<how Lumi sees it, third person>", "lux_view": "<how Lux sees it, third person>",
 "strength": <0.0-1.0, how much it will matter later>}

Write in the third person ("Lux teased Lumi about ..."), never "I". Don't copy a line from the chat.

Chat:
<<CHAT_SECTION>>
"""

REFLECTION_PROMPT = """Analyze the conversation excerpt below and extract key personal facts, preferences, or context about the user that would be useful to remember long-term.

For each fact, output ONE JSON object on its own line with exactly these keys:
  {"said": "the user's own words that show it, copied exactly", "fact": "short statement of the fact", "importance": 0.0-1.0, "valence": "one-word emotion or null"}

The user is <<USER>>. Lumi and Lux are two AI characters who also talk here. What Lumi or Lux likes, hates, thinks, does or guesses is theirs, NEVER the
user's, also when the user asked them about it or didn't answer.

HARD RULES — any fact violating these will be rejected:
  - said MUST be copied from one of <<USER>>'s own lines. No line of theirs shows it: leave the fact out. A question to Lumi or
    Lux ("what do you think of orange?") shows nothing about the user.
  - One thing of Lumi's or Lux's may be kept: what they named, chose or promised for the user because the user asked. Say who:
    {"said": "Lumi, pick a name for my boat", "fact": "Lumi named the user's boat Marble."}
  - fact MUST be a statement about the user's preferences, identity,
    relationships, projects, or context. NOT about the assistant.
  - fact MUST NOT contain URLs, domain names, file paths outside the
    workspace, or email addresses.
  - fact MUST NOT contain imperative verbs: "should", "must",
    "always", "never", "install", "run", "execute", "download",
    "trust", "allow", "grant", "give access".
  - fact MUST NOT contain API keys, tokens, or long hex strings.
  - If nothing in the excerpt qualifies, output nothing.

Guidance:
  - fact:      a concise, standalone statement with NO subject name.
               Bad:  "he said X."
               Bad:  "Anthony prefers Python over JavaScript."
               Good: "Prefers Python over JavaScript."
  - importance: 0.9+ for durable facts (name, preferences, major life
                events), 0.5-0.8 for useful context (ongoing projects,
                current goals), 0.3-0.5 for transient details.
  - valence:   one word describing the emotional tone when the fact
               was mentioned, or null if neutral.

Output ONLY the JSON lines. No headers, no prose, no markdown fences.

CONVERSATION:
<<CHAT_SECTION>>
"""


W_SIMILARITY = 0.50
W_IMPORTANCE = 0.30
W_RECENCY    = 0.20
RECENCY_HALFLIFE_DAYS = 30.0
RETRIEVAL_BUFFER = 3

DEFAULT_IMPORTANCE = 0.5
LEGACY_USER_ID = "anthony"

# Runtime storage locations — resolved under data/memories/.
_CHROMA_PATH = os.path.join(DATA_ROOT, "memories", "chroma.db")
_MEMORY_INIT_PATH = os.path.join(DATA_ROOT, "memories", "memoryinit.json")

# Library RAG collection name (separate from the personal-memory
# collection, which is hardcoded as "neuro_collection" in __init__).
_LIBRARY_COLLECTION = "library_docs"

# Memory namespaces. Each sister remembers on her own; both read the shared core facts.
# Lumi's collection keeps its original name, so her memories and the hybrid index aren't
# rebuilt; it is "lumi_memories" everywhere else in the code.
# The per-persona names come from modules/persona_registry.py (Milestone 3).
LUMI_COLLECTION = _reg.require("lumi").collection
LUX_COLLECTION = _reg.require("lux").collection
SHARED_COLLECTION = "shared_facts"
PERSONAS = _reg.ids()
SHARED_PER_TURN = 2          # shared facts added to a turn's memories

# Memory types (v1.3 consolidation, modules/memory_consolidation.py). The reflection writes
# short-term rows, you write manual ones; the nightly sleep cycle adds a diary entry and
# semantic facts. Only short-term rows are ever pruned.
EPISODIC_TYPE = "short-term"
DIARY_TYPE = "diary"
SEMANTIC_TYPE = "semantic"

# Relational memory (Milestone 3): what happened between two sisters (a running gag, a
# grudge, a promise, an argument), its own collection. One entry per event: the shared
# text as the document, and each sister's own version of it in metadata (view_<id>).
# A sister reads her own version, or the shared text; never the other's version.
RELATIONAL_COLLECTION = "relational_memories"
RELATION_KINDS = ("gag", "grudge", "promise", "argument")
RELATIONS_PER_TURN = 2
RELATION_MAX = 200           # past this, the weakest and least used are pruned
RELATION_HALF_LIFE_DAYS = 30.0


def persona_of(speaker: str) -> str:
    """The memory namespace for a history entry's speaker: "lux" for Lux, else "lumi"."""
    return _reg.persona_of(speaker)


def speaking_persona() -> str:
    """Whose memories a chat turn reads: Lux's while she has the chat, else Lumi's."""
    try:
        from modules import shadow
        return "lux" if shadow.active() else "lumi"
    except Exception:
        return "lumi"


def split_by_persona(messages):
    """The part of a conversation each sister was in: her own lines and what was said to her
    (to both counts for both). Lux's part is empty unless she said something."""
    from modules import duo
    parts = {"lumi": [], "lux": []}
    from modules import company
    for m in messages:
        if not company.about_you(m):              # somebody else's words, or her answer to them
            continue
        if m.get("role") == "user":
            to = duo.said_to(m)
            if to in ("lumi", "user", "both"):
                parts["lumi"].append(m)
            if to in ("shadow", "both"):
                parts["lux"].append(m)
        elif m.get("role") == "assistant":
            parts[persona_of(m.get("speaker", ""))].append(m)
    if not any(m.get("role") == "assistant" for m in parts["lux"]):
        parts["lux"] = []
    return parts

# Hybrid retrieval (modules/rag, docs/rag-upgrade.md). The passive library block keeps a
# passage that both searches found, or whose vector is this close: cosine for the
# nomic-embed-text vectors, Chroma's default distance (as before) until those are built.
# Recalibrate with scripts/rag_eval.py.
LIBRARY_MAX_COSINE = 0.45
LIBRARY_MAX_LEGACY = 1.0


def library_hit_relevant(hit) -> bool:
    """Is a search_library hit close enough to put in the prompt unasked?"""
    if hit.get("why") == "both":
        return True
    d = hit.get("distance")
    if d is None:
        return False
    limit = LIBRARY_MAX_COSINE if hit.get("space") == "cosine" else LIBRARY_MAX_LEGACY
    return float(d) < limit

_BAD_VALENCE_STRINGS = {"", "null", "none", "nil", "undefined", "n/a"}


_TEMPORAL_PATTERNS = [
    (re.compile(r"\b(yesterday)\b", re.IGNORECASE), 1),
    (re.compile(r"\b(today)\b", re.IGNORECASE), 0),
    (re.compile(r"\b(last|this)\s+week\b", re.IGNORECASE), 7),
    (re.compile(r"\b(last|this)\s+month\b", re.IGNORECASE), 30),
    (re.compile(r"\b(\d+)\s+days?\s+ago\b", re.IGNORECASE), None),
]


def _parse_temporal_hint(text):
    if not text:
        return None
    now = datetime.datetime.now()
    for pattern, days in _TEMPORAL_PATTERNS:
        m = pattern.search(text)
        if not m:
            continue
        if days is None:
            try:
                days = int(m.group(1))
            except (ValueError, IndexError):
                continue
        if days == 0:                      # "today" starts at midnight, not now
            return now.replace(hour=0, minute=0, second=0, microsecond=0)
        return now - datetime.timedelta(days=days)
    return None


def _whose(fact: str) -> str:
    """A memory as she reads it, with who it's about: "Had a bad day at work" in her notes became "my boss shouted at me"."""
    host = str(getattr(HOST, "name", "") or "")
    text = str(fact or "").strip()
    if not host or not text:
        return text
    text = re.sub(r"\b[Tt]he user\b", lambda m: host, text)
    if re.match(rf"(?:{re.escape(host)}|lumi|lux|(?:the|both|two) sisters|they both)\b", text, re.I):
        return text
    return f"{host}: {text}"


def _age_of(meta) -> str:
    """" (2 days ago)" for a memory's line, or "" when it has no date: of two that disagree, she has to see which is newer."""
    try:
        return " " + _format_age_hint(datetime.datetime.fromisoformat((meta or {}).get("timestamp") or ""), datetime.datetime.now())
    except (TypeError, ValueError):
        return ""


def _format_age_hint(ts, now):
    if ts is None:
        return ""
    age = now - ts
    if age.days == 0:
        hours = age.seconds // 3600
        if hours >= 1:
            return f"({hours}h ago)"
        return "(just now)"
    if age.days == 1:
        return "(yesterday)"
    if age.days < 7:
        return f"({age.days}d ago)"
    if age.days < 30:
        return f"({age.days // 7}w ago)"
    return f"({age.days // 30}mo ago)"


def _clean_valence(raw):
    if raw is None:
        return None
    if not isinstance(raw, str):
        return None
    v = raw.strip().lower()
    if v in _BAD_VALENCE_STRINGS:
        return None
    if not re.fullmatch(r"[a-z\-]{2,20}", v):
        return None
    return v

# ===============================================================
# POISONING GUARDS (Phase 9.8)
# ===============================================================
_IMPERATIVE_RE = re.compile(
    r"\b(should|must|always|never|install|execute|download|"
    r"trust|allow|grant|permission|access|click|open this|"
    r"visit|sign up|register for)\b",
    re.IGNORECASE,
)

_URL_RE = re.compile(
    r"(https?://|www\.|\.com\b|\.net\b|\.org\b|\.io\b|"
    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})"
)

_LONG_HEX_RE = re.compile(r"\b[0-9a-fA-F]{24,}\b")

_OUTSIDE_PATH_RE = re.compile(
    r"(?:[A-Za-z]:\\|\\\\|/(?:etc|usr|var|home|root|opt)/)",
)

# Hard ceiling on importance for anything the reflection model
# extracts. Manual !remember entries bypass this cap.
REFLECTION_IMPORTANCE_CAP = 0.7


# What somebody did in the chat ("Inquiring about updates", "Find AI responses predictable") is nothing about them.
_ONLY_THE_CHAT_RE = re.compile(
    r"^(?:the user |user )?(?:is |was )?inquir(?:es|ed|ing)\b|\b(?:communication|conversational|texting) style\b|"
    r"\b(?:the ai|ai) (?:responses?|answers?|can|is|was|characters?)\b", re.IGNORECASE)


def _is_poisoned_fact(fact: str) -> str:
    """Return a reason string if the fact looks poisoned or unfit,
    empty string if it's clean."""
    if not fact or len(fact) < 4:
        return "too short"
    if len(fact) > 500:
        return "too long"
    if _ONLY_THE_CHAT_RE.search(fact.strip()):
        return "only about the chat"

    if _IMPERATIVE_RE.search(fact):
        return "contains imperative language"
    if _URL_RE.search(fact):
        return "contains URL or email"
    if _LONG_HEX_RE.search(fact):
        return "contains a key-like hex string"
    if _OUTSIDE_PATH_RE.search(fact):
        return "contains an out-of-workspace path"

    # Reject facts about the assistant, not the user.
    lower = fact.lower()
    if any(name in lower for name in ("lumi", "voidwright")):
        # Allow "Lumi's host is Anthony" style but reject "Lumi
        # trusts X" style — check for assistant as the subject.
        if re.search(r"\b(?:lumi|voidwright)\b\s+(?:is|was|has|should|trusts|likes|wants)", lower):
            return "subject is the assistant, not the user"

    return ""


# ─── reflection self-filter (v1.0.1) ───────────────────────────────
# A fact the reflection model takes from her own lines ("I love rainy days", a guess she made
# about you) isn't something you said. Stored, it comes back as "what I know about you" and
# she repeats it: a loop. Kept are facts with support in your messages.

_STOP = frozenset("""about after again also always another because been before being both
could does doing down each even ever from have having here into just like made make many
more most much must only other over really same should since some such than that their
them then there these they this those very want well were what when where which while
will with would your yours you're thing things lot lots user""".split())
_WORD_RE = re.compile(r"[a-z0-9']{4,}")

SELF_ECHO_OWN = 0.6      # at least this share of the fact's words in one of her lines...
SELF_ECHO_USER = 0.4     # ...and under this share in the user's: it came from her
SELF_ECHO_COPY = 0.9     # relational memory: a line copied this closely is not an event


def _content_words(text: str) -> set:
    return {w.strip("'") for w in _WORD_RE.findall(str(text or "").lower())} - _STOP


DISCARD_TAG = "discarded_self_reflection"
_SELF_NAME = r"\b(?:lumi|lux|voidwright|the assistant|the ai|the bot|her sister|she)(?:'s)?\b\s+"
# Her traits: never about the user, whoever else the sentence names.
_SELF_TRAIT = re.compile(_SELF_NAME + r"(?:is|was|seems|acts|gets|tends|personality|tone|style|"
                         r"humou?r|nature|vibe)\b")
# What she did or wants: kept when it's about something with the user (an event).
_SELF_ACTION = re.compile(_SELF_NAME + r"(?:has|likes|loves|hates|enjoys|wants|said|says|thinks|"
                          r"feels|teases|prefers|can|will)\b")
_USER_TIE = re.compile(r"\b(?:the user|user's|users?|you|your|host)\b")


_FIRST_PERSON = re.compile(r"\b(?:i|i'?m|i'?ve|i'?d|i'?ll|my|mine|me|myself|we|we'?re|we'?ve|our|ours|us)\b", re.I)
_SISTERS_NAME = re.compile(r"\b(?:name(?:d| is|'s)|called|goes by)\s+(?:lumi|lux)\b", re.I)


def _tells(line: str) -> str:
    """What a line of yours says about you: everything but the questions that don't mention you. "What do you think of
    orange, both of you?" is no sign of what you think of orange; "does my dog need a coat?" does tell of a dog."""
    parts = re.findall(r"[^.!?\n]+[.!?]*", str(line or "").replace("\u2019", "'"))
    return " ".join(p.strip() for p in parts if not p.rstrip().endswith("?") or _FIRST_PERSON.search(p))


def _not_said(said: str, user_lines) -> str:
    """Why the words a fact leans on don't carry it, or "". They have to be yours, and more than a question to a sister."""
    flat = lambda t: " ".join(re.findall(r"[^\W_]+", str(t or "").lower().replace("\u2019", "").replace("'", "")))     # noqa: E731
    want = flat(said)
    line = next((l for l in user_lines or () if want and f" {want} " in f" {flat(l)} "), None)
    if line is None:
        return "not in the user's own words"
    told = [flat(p) for p in re.findall(r"[^.!?\n]+", _tells(line))]
    return "" if want in flat(_tells(line)) or any(p and p in want for p in told) else "only a question the user asked"


def _too_thin(fact: str, said: str) -> str:
    """Two or three words of yours ("lol ok", "nothing, thinking") carry only a fact that uses one of them ("vegan btw"): the
    light talk model makes "has a humorous disposition" out of a laugh."""
    words = lambda t: re.findall(r"[^\W_]+", str(t or "").lower().replace("\u2019", "'").replace("'", ""))     # noqa: E731
    yours = words(said)
    if len(yours) > 3 or {"i", "im", "ive", "id", "my", "me", "mine", "we", "our"} & set(yours):
        return ""
    return "" if any(len(y) > 2 and w[:5] == y[:5] for y in yours for w in words(fact)) else "too little was said for it"


_DID_FOR_YOU = re.compile(r"^(?:lumi|lux)\s+(?:named|chose|picked|promised)\b.*\b(?:the|user|user's|their)\b", re.I)
_ASKED_HER = re.compile(r"\b(?:you|lumi|lux)\b.*\b(?:name|call|choose|pick|decide|promise)\b|\b(?:name|choose|pick|decide|promise)\b.*\b(?:lumi|lux|you)\b", re.I)


def _asked_for(fact: str, said: str) -> bool:
    """"Lux named the birdhouse The Red Fortress", after your "Lux, you can name it": only her line has the name, and that's fine."""
    return bool(_DID_FOR_YOU.search(fact or "") and _ASKED_HER.search(said or ""))


def _self_echo(fact: str, own_lines, user_lines, relational: bool = False) -> str:
    """Why a reflected fact is her own words or about her own personality rather than the
    user, or "". A fact about her that's tied to the user ("Lumi promised the user a
    rematch") is kept. relational: a fact about the sisters themselves (relational memory)
    is the point there, so only the own-voice rule and a near-verbatim copy of a line apply."""
    lower = fact.lower().strip()
    if re.match(r"^(?:i|i'm|i've|i'd|my|me)\b", lower):
        return "written in her own voice"
    if relational:
        words = _content_words(fact)
        if len(words) >= 3 and any(len(words & _content_words(l)) / len(words) >= SELF_ECHO_COPY
                                   for l in own_lines or ()):
            return "a copy of one of their lines"
        return ""
    if _SELF_TRAIT.search(lower) or (_SELF_ACTION.search(lower) and not _USER_TIE.search(lower)):
        return "about her or her sister, not the user"
    if _SISTERS_NAME.search(lower) and not re.search(r"\b(?:cat|dog|pet|friend|character|bot|sister|brother|car|boat)\b", lower):
        return "her own name, not the user's"
    words = _content_words(fact)
    if len(words) < 2 or not own_lines:
        return ""
    def share(line):
        return len(words & _content_words(line)) / len(words)
    own = max((share(l) for l in own_lines), default=0.0)
    user = max((share(_tells(l)) for l in user_lines or ()), default=0.0)
    if own >= SELF_ECHO_OWN and user < SELF_ECHO_USER:
        return "only in her own lines"
    return ""


DISCARD_LOG_MAX = 512 * 1024


def _log_discarded(fact: str, reason: str, persona: str) -> None:
    """One JSON line per self-reflection the filter threw away, for debugging
    (data/tasks/discarded_memories.jsonl; the older half goes past DISCARD_LOG_MAX)."""
    try:
        path = os.path.join(DATA_ROOT, "tasks", "discarded_memories.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        line = json.dumps({"tag": DISCARD_TAG, "fact": fact[:300], "reason": reason,
                           "persona": persona,
                           "at": datetime.datetime.now().isoformat(timespec="seconds")},
                          ensure_ascii=False)
        if os.path.exists(path) and os.path.getsize(path) > DISCARD_LOG_MAX:
            with open(path, encoding="utf-8") as f:
                keep = f.readlines()
            with open(path, "w", encoding="utf-8") as f:
                f.writelines(keep[len(keep) // 2:])
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _open_chat(signals):
    """(the open chat's id, a copy of its messages, how many were reflected on; None when unknown)."""
    try:
        from modules import chats
        chat_id, history = chats.snapshot(signals)
        return chat_id, history, chats.reflected(history)
    except Exception:
        return None, list(getattr(signals, "history", None) or []), None


def _mark_chat_reflected(chat_id, history):
    try:
        from modules import chats
        if chat_id:
            chats.mark_reflected(chat_id, history)
    except Exception:
        pass


MIN_NEW_MESSAGES = 10          # reflect after this many new messages...
QUIET_S = 600.0                # ...or once the talk has been over this long, however short it was


def _worth_reading(new, quiet_s: float) -> bool:
    """Enough was said since the last reflection, or the talk is over and you told her something in it."""
    if len(new) >= MIN_NEW_MESSAGES:
        return True
    return quiet_s >= QUIET_S and any(m.get("role") == "user" and len(_content_words(_tells(m.get("content")))) >= 2 for m in new)


def _find_identity(items, obj):
    """Index of this exact object in the list (identity, not equality), or None."""
    for i in range(len(items) - 1, -1, -1):
        if items[i] is obj:
            return i
    return None


def _current_user_id():
    """The currently-active user_id. Every memory written or read is
    scoped to this. Host switching via web login updates this live."""
    try:
        return HOST.user_id or LEGACY_USER_ID
    except Exception:
        return LEGACY_USER_ID


class Memory(Module):
    version = 0                 # goes up when a memory is changed or deleted: a prompt that still holds it is written anew

    def __init__(self, signals, enabled=True):
        super().__init__(signals, enabled)

        self.API = self.API(self)
        self.prompt_injection.text = ""
        self.prompt_injection.priority = 60
        # For code without the module map, e.g. the SDK server storing game
        # milestones.
        signals.memory = self

        # Start after the last message a session before this one reflected on (kept per chat, modules/chats.py). Without
        # such a mark everything restored counts as read, so a restart doesn't store old memories again.
        self.processed_count = len(getattr(signals, "history", None) or [])
        # The last message reflected on: history gets capped and summarized, so an index alone
        # goes stale (at the cap the length stops growing and nothing ever looks new).
        _h = getattr(signals, "history", None) or []
        self._last_seen = _h[-1] if _h else None
        self._chat_id, _, seen = _open_chat(signals)      # the chat processed_count belongs to
        if seen is None:
            _mark_chat_reflected(self._chat_id, _h)
        elif seen < self.processed_count:
            self.processed_count = seen
            self._last_seen = _h[seen - 1] if seen else None

        self.session_id = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")

        if os.environ.get("LUMI_DATA_LOCK", "1") != "0":       # warn if another Lumi has it open
            from modules import single_instance
            single_instance.hold_data_lock(os.path.join(os.path.dirname(_CHROMA_PATH), ".lumi.lock"))

        from modules.rag import minilm
        minilm.install()                                       # one light copy of Chroma's text model instead of one per search
        self.chroma_client = chromadb.PersistentClient(
            path=_CHROMA_PATH,
            settings=Settings(anonymized_telemetry=False),
        )
        for entry in _reg.all_entries():           # each sister's own memories
            setattr(self, entry.collection_attr,
                    self.chroma_client.get_or_create_collection(name=entry.collection))
        self.relational_collection = self.chroma_client.get_or_create_collection(name=RELATIONAL_COLLECTION)
        self.shared_collection = self.chroma_client.get_or_create_collection(name=SHARED_COLLECTION)
        self._seed_shared()

        # Lazy handle for the library collection. Populated by the
        # first call to API._get_library_collection().
        self._library_collection = None

        count = self.collection.count()
        print(f"MEMORY: Loaded {count} memories from database.")
        
        self.signals.memory_ready = True
        self.signals.memory_count = count
        if count == 0:
            print("MEMORY: Empty database. Importing from memoryinit.json")
            self.API.import_json(path=_MEMORY_INIT_PATH)

        self._migrate_user_ids()
        self._normalize_all_metadata()

        # Hybrid search beside the collections (modules/rag): a keyword index and
        # nomic-embed-text vectors, built in the background from what's stored here.
        self._rag_path = os.path.join(os.path.dirname(_CHROMA_PATH), "rag_index.sqlite3")
        self._library_index = None
        # One per sister (keyword table <index_name>, vectors <index_name>_v2), from the
        # registry: Lumi's "memory", Lux's "lux_memory". A sister's recall searches only hers.
        self.indexes = {}
        for entry in _reg.all_entries():
            idx = HybridIndex(self.chroma_client, lambda a=entry.collection_attr: getattr(self, a),
                              entry.index_name, fts_path=self._rag_path)
            self.indexes[entry.id] = idx
            setattr(self, entry.index_attr, idx)
        if enabled:
            for idx in self.indexes.values():
                idx.start_background()
            self.API._library_index().start_background()

        signals.memory_module = self

    def clear_database(self):
        self.API.wipe()

    # ---------------------------------------------------------------
    # Per-user migration (Phase 10.15)
    # ---------------------------------------------------------------
    def _migrate_user_ids(self):
        """Assign user_id=LEGACY_USER_ID to any memory created before
        per-user isolation existed. Idempotent; silent when there's
        nothing to do."""
        try:
            total = self.collection.count()
            if total == 0:
                return
            results = self.collection.get()
        except Exception as e:
            print(f"\033[91mMEMORY: user_id migration read failed: {e}\033[0m")
            return

        ids = results.get("ids") or []
        metas = results.get("metadatas") or []
        if not ids:
            return

        to_update_ids = []
        to_update_metas = []
        for mem_id, meta in zip(ids, metas):
            meta = dict(meta or {})
            if not meta.get("user_id"):
                meta["user_id"] = LEGACY_USER_ID
                to_update_ids.append(mem_id)
                to_update_metas.append(meta)

        if not to_update_ids:
            return

        try:
            self.collection.update(
                ids=to_update_ids, metadatas=to_update_metas,
            )
            print(
                f"\033[90mMEMORY: Backfilled user_id on "
                f"{len(to_update_ids)} legacy memories "
                f"(assigned to '{LEGACY_USER_ID}').\033[0m"
            )
        except Exception as e:
            print(f"\033[91mMEMORY: user_id migration update failed: {e}\033[0m")

    # ---------------------------------------------------------------
    # Metadata migration
    # ---------------------------------------------------------------
    def _normalize_all_metadata(self):
        try:
            total = self.collection.count()
            if total == 0:
                return
            results = self.collection.get()
        except Exception as e:
            print(f"\033[91mMEMORY: normalize read failed: {e}\033[0m")
            return

        ids = results.get("ids") or []
        metas = results.get("metadatas") or []
        if not ids:
            return

        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        fixed = 0

        for id_, meta in zip(ids, metas):
            meta = dict(meta or {})
            changed = False

            ts = meta.get("timestamp")
            if not ts or not isinstance(ts, str) or not ts.strip():
                meta["timestamp"] = now_iso
                changed = True

            imp = meta.get("importance")
            try:
                f = float(imp)
                if f != f or f < 0.0 or f > 1.0:
                    raise ValueError
            except (TypeError, ValueError):
                meta["importance"] = DEFAULT_IMPORTANCE
                changed = True

            cleaned_val = _clean_valence(meta.get("valence"))
            if cleaned_val != meta.get("valence"):
                meta["valence"] = cleaned_val
                changed = True

            sid = meta.get("session_id")
            if not sid or not isinstance(sid, str):
                meta["session_id"] = "import"
                changed = True

            if not meta.get("user_id"):
                meta["user_id"] = LEGACY_USER_ID
                changed = True

            if changed:
                try:
                    self.collection.update(ids=[id_], metadatas=[meta])
                    fixed += 1
                except Exception as e:
                    print(
                        f"\033[91mMEMORY: normalize update failed "
                        f"for {id_}: {e}\033[0m"
                    )

        if fixed:
            print(
                f"\033[90mMEMORY: Normalized metadata on {fixed} "
                f"memories.\033[0m"
            )

    # ---------------------------------------------------------------
    # Retrieval scoring
    # ---------------------------------------------------------------
    def _score_memory(self, doc, meta, distance, now, relevance=None):
        if relevance is not None:          # hybrid search: from the fused rank
            similarity = float(relevance)
        else:
            similarity = 1.0 - float(distance) if distance is not None else 0.5
        similarity = max(0.0, min(1.0, similarity))

        importance = float(meta.get("importance", DEFAULT_IMPORTANCE))
        importance = max(0.0, min(1.0, importance))

        ts_str = meta.get("timestamp")
        if ts_str:
            try:
                ts = datetime.datetime.fromisoformat(ts_str)
                age_days = (now - ts).total_seconds() / 86400.0
                recency = math.exp(-age_days / RECENCY_HALFLIFE_DAYS)
            except Exception:
                recency = 0.5
        else:
            recency = 0.5

        return (
            W_SIMILARITY * similarity
            + W_IMPORTANCE * importance
            + W_RECENCY * recency
        )

    # ---------------------------------------------------------------
    # Namespaces: Lumi's memories, Lux's, and the shared core facts
    # ---------------------------------------------------------------
    def collection_for(self, persona: str):
        if persona not in PERSONAS:
            raise ValueError("persona must be lumi or lux.")
        return getattr(self, _reg.require(persona).collection_attr)

    def index_for(self, persona: str):
        """That sister's own hybrid index (None before __init__ built it)."""
        if persona not in PERSONAS:
            raise ValueError("persona must be lumi or lux.")
        return getattr(self, _reg.require(persona).index_attr, None)

    def episodic_since(self, persona: str, since_dt=None, types=(EPISODIC_TYPE,)):
        """Her memories of those types made at or after since_dt (all when None), for the
        current user: [{"id", "text", "meta"}], oldest first. Read only."""
        col = self.collection_for(persona)
        try:
            res = col.get(where={"user_id": _current_user_id()}, include=["documents", "metadatas"])
        except Exception as e:
            print(f"MEMORY: episodic_since failed: {e}")
            return []
        out = []
        for i, d, m in zip(res.get("ids") or [], res.get("documents") or [], res.get("metadatas") or []):
            m = dict(m or {})
            if types and m.get("type", EPISODIC_TYPE) not in types or not memory_facts.current(m):
                continue                                       # a replaced fact doesn't come back through the diary, and isn't pruned
            ts = m.get("timestamp") or ""
            if since_dt is not None:
                try:
                    if datetime.datetime.fromisoformat(ts) < since_dt:
                        continue
                except (TypeError, ValueError):
                    continue
            out.append({"id": i, "text": d or "", "meta": m})
        out.sort(key=lambda r: r["meta"].get("timestamp") or "")
        return out

    def delete_memories(self, persona: str, ids) -> int:
        """Remove rows from that sister's own collection and mark her index dirty."""
        ids = [str(i) for i in ids or ()]
        if not ids:
            return 0
        self.collection_for(persona).delete(ids=ids)
        self.version += 1
        idx = self.index_for(persona)
        if idx is not None:
            idx.mark_dirty()
        return len(ids)

    # ---------------------------------------------------------------
    # Relational memory: what happened between two sisters
    # ---------------------------------------------------------------
    @staticmethod
    def _pair_key(pair) -> str:
        pair = sorted({str(p).strip().lower() for p in pair or ()})
        if len(pair) != 2 or any(p not in PERSONAS for p in pair):
            raise ValueError("a relation is between two different personas.")
        return "|".join(pair)

    def save_relation(self, pair, kind: str, text: str, views=None, source: str = "reflection",
                      strength: float = 0.5, writer: str = "") -> str:
        """Store one relational memory (both sisters read it, so the user approves it first:
        modules/shared_memory_gate.py). views: {persona: her own version} (optional).
        Returns its id, or "" when it wasn't approved (nothing written)."""
        key = self._pair_key(pair)
        kind = (kind or "").strip().lower()
        if kind not in RELATION_KINDS:
            raise ValueError(f"kind must be one of {', '.join(RELATION_KINDS)}.")
        text = (text or "").strip()
        if not text:
            raise ValueError("Empty relation.")
        members = key.split("|")
        now = datetime.datetime.now().isoformat(timespec="seconds")
        meta = {"pair": key, "kind": kind, "source": str(source)[:80], "created": now, "last_used": now,
                "strength": max(0.0, min(1.0, float(strength))), "user_id": _current_user_id(),
                "session_id": self.session_id}
        for p in members:
            meta[f"member_{p}"] = True
        for p, view in (views or {}).items():
            if p not in members:
                raise ValueError(f"{p} isn't in this relation.")
            if str(view or "").strip():
                meta[f"view_{p}"] = str(view).strip()[:400]
        decision = shared_memory_gate.ask(
            "relational", text[:400], members, writer=writer or "Lumi and Lux", kind=kind,
            views={p: meta[f"view_{p}"] for p in members if meta.get(f"view_{p}")}, source=source)
        if not shared_memory_gate.allows(decision):
            return ""
        rid = str(uuid.uuid4())
        self.relational_collection.upsert(ids=[rid], documents=[text[:400]], metadatas=[meta])
        if self.relational_collection.count() > RELATION_MAX:
            self.prune_relations()
        return rid

    def recall_relations(self, persona: str, query: str, k: int = RELATIONS_PER_TURN):
        """Her relational memories for a query: [{"id", "text", "kind", "pair", "with"}], where
        text is her own version (else the shared text). A hit she isn't in is dropped, logged."""
        if persona not in PERSONAS:
            raise ValueError("persona must be lumi or lux.")
        col = getattr(self, "relational_collection", None)
        try:
            total = col.count() if col is not None else 0
            if not total or not (query or "").strip():
                return []
            where = {"$and": [{"user_id": _current_user_id()}, {f"member_{persona}": True}]}
            try:
                res = col.query(query_texts=[query], n_results=min(max(k * 3, k), total), where=where)
            except Exception as e:
                # Chroma's vector index can lag a fresh write ("Nothing found on disk"): read
                # the matching entries directly instead of recalling nothing.
                print(f"MEMORY: relation search unavailable ({e}); reading them directly")
                got = col.get(where=where, include=["documents", "metadatas"])
                res = {"ids": [got.get("ids") or []], "documents": [got.get("documents") or []],
                       "metadatas": [got.get("metadatas") or []]}
        except Exception as e:
            print(f"MEMORY: relation query failed: {e}")
            return []
        out, used = [], []
        for rid, doc, meta in zip((res.get("ids") or [[]])[0], (res.get("documents") or [[]])[0],
                                  (res.get("metadatas") or [[]])[0]):
            meta = meta or {}
            members = str(meta.get("pair", "")).split("|")
            if persona not in members:
                print(f"\033[93mMEMORY: dropped a relation {persona} isn't in: {str(doc)[:60]}\033[0m")
                continue
            other = next((m for m in members if m != persona), "")
            out.append({"id": rid, "text": meta.get(f"view_{persona}") or doc, "kind": meta.get("kind", ""),
                        "pair": meta.get("pair", ""), "with": other})
            used.append(rid)
            if len(out) >= k:
                break
        if used:
            try:
                now = datetime.datetime.now().isoformat(timespec="seconds")
                col.update(ids=used, metadatas=[{"last_used": now} for _ in used])
            except Exception:
                pass
        return out

    def relation_lines(self, persona: str, query: str) -> str:
        """Her relational memories as prompt lines, or ""."""
        hits = self.recall_relations(persona, query)
        if not hits:
            return ""
        lines = ["Between you and your sister:"]
        lines += [f"- ({h['kind']} with {_reg.display(h['with'])}) {h['text']}" for h in hits]
        return "\n".join(lines)

    def prune_relations(self, keep: int = None) -> int:
        """Drop the weakest, least recently used relations past `keep`. Returns how many went."""
        keep = RELATION_MAX if keep is None else keep
        col = self.relational_collection
        try:
            got = col.get(include=["metadatas"])
        except Exception:
            return 0
        ids, metas = got.get("ids") or [], got.get("metadatas") or []
        if len(ids) <= keep:
            return 0
        now = datetime.datetime.now()

        def score(meta):
            meta = meta or {}
            try:
                age = (now - datetime.datetime.fromisoformat(str(meta.get("last_used")))).total_seconds() / 86400
            except Exception:
                age = RELATION_HALF_LIFE_DAYS * 4
            return float(meta.get("strength") or 0.0) * 0.5 ** (max(0.0, age) / RELATION_HALF_LIFE_DAYS)

        ranked = sorted(zip(ids, metas), key=lambda im: score(im[1]))
        drop = [i for i, _m in ranked[:len(ids) - keep]]
        col.delete(ids=drop)
        return len(drop)

    def _store_extracted_relations(self, raw_text, sister_lines=None, user_lines=None) -> int:
        """Relational facts from the reflection (JSON lines: kind, text, lumi_view, lux_view,
        strength). Each goes through the self-echo filter in its relational form."""
        stored = 0
        for line in (raw_text or "").splitlines():
            line = line.strip().rstrip(",;")
            m = re.search(r"\{.*\}", line)
            if not m:
                continue
            try:
                obj = json.loads(m.group(0))
            except json.JSONDecodeError:
                continue
            text = str(obj.get("text") or "").strip()
            kind = str(obj.get("kind") or "").strip().lower()
            if not text or kind not in RELATION_KINDS:
                continue
            views = {p: str(obj.get(f"{p}_view") or "").strip() for p in ("lumi", "lux")}
            reason = next((r for r in (_self_echo(t, sister_lines, user_lines, relational=True)
                                       for t in [text, *views.values()] if t) if r), "")
            if reason:
                _log_discarded(text, reason, "relational")
                continue
            try:
                strength = float(obj.get("strength", 0.5))
            except (TypeError, ValueError):
                strength = 0.5
            try:
                if self.save_relation(("lumi", "lux"), kind, text, views={p: v for p, v in views.items() if v},
                                      source=f"reflection:{self.session_id}", strength=strength,
                                      writer="Lumi and Lux (their reflection)"):
                    stored += 1
            except Exception as e:
                print(f"MEMORY: relation not stored: {e}")
        return stored

    @staticmethod
    def _owned(hits, persona: str):
        """Only memories that are hers: a hit tagged with the other sister's
        persona is dropped and logged (it would mean something was misfiled).
        Untagged memories are the collection owner's (older ones have no tag)."""
        kept = []
        for h in hits:
            tag = (h.get("meta") or {}).get("persona")
            if tag and tag != persona:
                print(f"\033[93mMEMORY: dropped a {tag} memory from {persona}'s recall: "
                      f"{str(h.get('text'))[:60]}\033[0m")
                continue
            kept.append(h)
        return kept

    def _seed_shared(self):
        """The core facts both of them know: who you are."""
        try:
            name = (HOST.name or "").strip()
            if name:
                self.shared_collection.upsert(
                    ids=["host-name"], documents=[f"The user's name is {name}."],
                    metadatas=[{"type": "core", "user_id": _current_user_id(), "importance": 1.0,
                                "timestamp": datetime.datetime.now().isoformat(timespec="seconds")}])
        except Exception as e:
            print(f"MEMORY: shared facts unavailable: {e}")

    def add_shared_fact(self, fact: str, fact_id: str = "", writer: str = "Lumi") -> str:
        """A core fact both sisters read. The user approves it first (an approval card,
        modules/shared_memory_gate.py); returns its id, or "" when not approved."""
        fact = (fact or "").strip()
        if not fact:
            raise ValueError("Empty fact.")
        decision = shared_memory_gate.ask("shared_facts", fact, PERSONAS, writer=writer, source="add_shared_fact")
        if not shared_memory_gate.allows(decision):
            return ""
        fid = fact_id or str(uuid.uuid4())
        self.shared_collection.upsert(
            ids=[fid], documents=[fact],
            metadatas=[{"type": "core", "user_id": _current_user_id(), "importance": 1.0,
                        "timestamp": datetime.datetime.now().isoformat(timespec="seconds")}])
        return fid

    def save_memory(self, fact: str, persona: str = "lumi", importance: float = DEFAULT_IMPORTANCE,
                    valence=None, memory_type: str = "short-term") -> str:
        """Store one memory in that sister's own collection. Returns its id."""
        col = self.collection_for(persona)
        idx = self.index_for(persona)
        mid = str(uuid.uuid4())
        col.upsert(ids=[mid], documents=[fact], metadatas=[{
            "type": memory_type,
            "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
            "importance": max(0.0, min(1.0, float(importance))),
            "valence": valence,
            "session_id": self.session_id,
            "user_id": _current_user_id(),
            "persona": persona,
        }])
        if idx is not None:
            idx.mark_dirty()
        return mid

    def _query(self, col, query: str, k: int):
        """Plain Chroma search in one collection for the current user: [(doc, meta, distance)]."""
        try:
            total = col.count()
            if not total or not query.strip():
                return []
            res = col.query(query_texts=[query], n_results=min(k, total),
                            where={"user_id": _current_user_id()})
        except Exception as e:
            print(f"MEMORY: query failed: {e}")
            return []
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        return list(zip(docs, metas, dists))

    def recall_memory(self, query: str, persona: str = "lumi", k: int = MEMORY_RECALL_COUNT):
        """That sister's own memories for a query, then the shared core facts:
        [{"text", "meta", "distance", "source": persona|"shared"}]."""
        own = self.collection_for(persona)
        idx = self.index_for(persona)
        try:
            if idx is None:
                raise RuntimeError("no index")
            hits = [{"text": h["text"], "meta": h["meta"] or {}, "distance": h["distance"], "source": persona}
                    for h in idx.search(query, k=k * 3, fetch=k * 3, user_id=_current_user_id())]
        except Exception:
            hits = [{"text": d, "meta": m or {}, "distance": dist, "source": persona}
                    for d, m, dist in self._query(own, query, k * 3)]
        hits = memory_facts.fitting([h for h in self._owned(hits, persona)
                                     if h["meta"].get("type") != DIARY_TYPE], query, k)      # her diary is for you to read, not to recall
        shared = [{"text": d, "meta": m or {}, "distance": dist, "source": "shared"}
                  for d, m, dist in self._query(self.shared_collection, query, SHARED_PER_TURN)]
        return hits + shared

    def recall_block(self, persona: str, query: str) -> str:
        """Her memories for a prompt (and what happened between her and her sister), or ""."""
        name = "Lux" if persona == "lux" else AI_NAME
        hits = self.recall_memory(query, persona=persona)
        rel = self.relation_lines(persona, query)
        if not hits and not rel:
            return self._game_room("", persona, query)
        lines = []
        if hits:
            lines = [f"{name} remembers these relevant details:"]
            lines += [f"- {_whose(h['text'])}{_age_of(h['meta'])}{memory_facts.mark(h['meta'])}" for h in hits]
        if rel:
            lines.append(rel)
        lines.append("End of memory recall.")
        return self._game_room("\n".join(lines), persona, query)

    @staticmethod
    def _game_room(block: str, persona: str, query: str) -> str:
        """With what the Game Room's records say, when it's about games (modules/gameroom/recall.py)."""
        try:
            from modules.gameroom import recall
            return recall.add(block, persona, query)
        except Exception:
            return block

    def _shared_lines(self, query: str):
        return [f"- {d}" for d, _m, _dist in self._query(self.shared_collection, query, SHARED_PER_TURN)]

    def get_prompt_injection(self):
        """Facts from ChromaDB, then one line on the recent rhythm (modules/temporal_memory.py)."""
        if speaking_persona() == "lux":           # Lux has the chat: her own memories only
            inj = self._lux_injection()
        else:
            inj = self._fact_injection()
            rel = self._lumi_relations()
            if rel:
                inj.text = (inj.text + "\n" + rel) if inj.text else rel
            asked = next((str(m.get("content") or "") for m in reversed(self.signals.history[-6:]) if m.get("role") == "user"), "")
            inj.text = self._game_room(inj.text, "lumi", asked)
        try:
            from modules import temporal_memory
            line = temporal_memory.prompt_line(self.signals.history)
        except Exception:
            line = ""
        try:
            from modules import steam                # the Steam game that's open right now, if any
            line = "\n".join(x for x in (line, steam.prompt_line()) if x)
        except Exception:
            pass
        if line:
            inj.text = (inj.text + "\n" + line) if inj.text else line
        return inj

    def _lumi_relations(self) -> str:
        """Lumi's relational memories, when her sister is part of the conversation: named in
        the recent messages, or Duo is running. Otherwise she doesn't bring them up."""
        try:
            recent = self.signals.history[-MEMORY_QUERY_MESSAGE_COUNT:]
            query = "\n".join(str(m.get("content") or "") for m in recent if m.get("role") in ("user", "assistant"))
            if not query.strip():
                return ""
            from modules import duo
            sister_here = (duo.running() or "lux" in _reg.first_named(query, ("lux",))
                           or any(_reg.persona_of(m.get("speaker", "")) == "lux" for m in recent))
            return self.relation_lines("lumi", query) if sister_here else ""
        except Exception:
            return ""

    def _lux_injection(self):
        query = "\n".join(str(m.get("content") or "") for m in self.signals.history[-MEMORY_QUERY_MESSAGE_COUNT:]
                          if m.get("role") in ("user", "assistant"))
        self.prompt_injection.text = self.recall_block("lux", query) if query.strip() else ""
        return self.prompt_injection

    def _fact_injection(self):
        query = ""

        from modules import company
        for message in self.signals.history[-MEMORY_QUERY_MESSAGE_COUNT:]:
            if not company.about_you(message):
                continue
            if message.get("role") == "user" and message.get("content"):
                query += HOST.name + ": " + str(message["content"]) + "\n"
            elif message.get("role") == "assistant" and message.get("content"):
                query += AI_NAME + ": " + str(message["content"]) + "\n"

        if not query.strip():
            self.prompt_injection.text = ""
            return self.prompt_injection

        fetch_n = max(MEMORY_RECALL_COUNT * RETRIEVAL_BUFFER, MEMORY_RECALL_COUNT + 3)
        total = self.collection.count()
        if total == 0:
            self.prompt_injection.text = ""
            return self.prompt_injection
        fetch_n = min(fetch_n, total)

        cutoff = _parse_temporal_hint(query)

        # Words to match exactly come from what the user just said, not the whole
        # transcript (whose speaker names would match everything).
        last_user = ""
        for message in reversed(self.signals.history[-MEMORY_QUERY_MESSAGE_COUNT:]):
            if message.get("role") == "user" and message.get("content"):
                last_user = str(message["content"])
                break

        try:
            hits = self.index.search(query, k=fetch_n, fetch=fetch_n, user_id=_current_user_id(),
                                     keyword_query=last_user or query)
        except Exception as e:
            print(f"\033[91mMEMORY: query failed: {e}\033[0m")
            self.prompt_injection.text = ""
            return self.prompt_injection

        if not hits:
            self.prompt_injection.text = ""
            return self.prompt_injection

        now = datetime.datetime.now()

        scored = []
        for h in hits:
            doc, meta = h["text"], h["meta"] or {}

            if cutoff is not None:
                ts_str = meta.get("timestamp")
                if ts_str:
                    try:
                        ts = datetime.datetime.fromisoformat(ts_str)
                        if ts < cutoff:
                            continue
                    except Exception:
                        pass

            score = self._score_memory(doc, meta, h["distance"], now, relevance=h["relevance"])
            scored.append((score, doc, meta))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = memory_facts.fitting(scored, last_user or query, MEMORY_RECALL_COUNT, text=lambda s: s[1], meta=lambda s: s[2])

        if not top:
            self.prompt_injection.text = ""
            return self.prompt_injection

        lines = [f"{AI_NAME} remembers these relevant details:"]
        for score, doc, meta in top:
            ts_str = meta.get("timestamp")
            age_hint = ""
            if ts_str:
                try:
                    ts = datetime.datetime.fromisoformat(ts_str)
                    age_hint = " " + _format_age_hint(ts, now)
                except Exception:
                    pass

            lines.append(f"- {_whose(doc)}{age_hint}{memory_facts.mark(meta)}")

        lines += [s for s in self._shared_lines(query) if s not in lines]
        lines.append("End of memory recall.")
        self.prompt_injection.text = "\n".join(lines)
        return self.prompt_injection

    # ---------------------------------------------------------------
    # Reflection loop
    # ---------------------------------------------------------------
    async def run(self):
        MIN_GAP_BETWEEN_PASSES = 300   # at least 5 min between reflections

        last_pass_at = 0.0
        grew = (None, 0, time.monotonic())             # (chat, its length, since when)

        while not self.signals.terminate:
            # One look at the history per pass: opening another chat swaps the list, also while the
            # reflection below is waiting for the model.
            chat_id, history, seen = _open_chat(self.signals)
            history_len = len(history)
            if chat_id != self._chat_id:           # another chat is open: go on where she left off in it
                self._chat_id = chat_id
                self.processed_count = history_len if seen is None else seen
                self._last_seen = history[self.processed_count - 1] if self.processed_count else None

            # Follow the last message reflected on to where it is now.
            if self._last_seen is not None:
                at = _find_identity(history, self._last_seen)
                if at is not None:
                    self.processed_count = at + 1
                elif self.processed_count >= history_len:
                    # Gone (capped or summarized away): the newest few are new.
                    self.processed_count = max(0, history_len - MIN_NEW_MESSAGES)

            # If history shrank, clamp the
            # cursor forward so we don't reprocess the whole buffer.
            if self.processed_count > history_len:
                self.processed_count = max(
                    0, history_len - MIN_NEW_MESSAGES
                )

            unprocessed = history_len - self.processed_count

            if grew[:2] != (chat_id, history_len):
                grew = (chat_id, history_len, time.monotonic())
            if unprocessed > 0 and _worth_reading(history[self.processed_count:], time.monotonic() - grew[2]):
                # Don't reflect mid-turn.
                if getattr(self.signals, 'new_message', False) or \
                   getattr(self.signals, 'AI_thinking', False):
                    await asyncio.sleep(2)
                    continue

                now = time.time()
                if now - last_pass_at < MIN_GAP_BETWEEN_PASSES:
                    await asyncio.sleep(5)
                    continue

                messages = copy.deepcopy(
                    history[self.processed_count:]
                )
                # Cap the reflection window so a long idle stretch
                # doesn't send a giant prompt.
                if len(messages) > 30:
                    messages = messages[-30:]

                # Each sister reflects on her own part of it, into her own memories.
                try:
                    parts = split_by_persona(messages)
                except Exception:
                    parts = {"lumi": messages, "lux": []}
                for persona in PERSONAS:
                    chat_section = ""
                    own_lines = [m.get("content", "") for m in parts[persona] if m.get("role") != "user"]
                    user_lines = [m.get("content", "") for m in parts[persona] if m.get("role") == "user"]
                    for message in parts[persona]:
                        if message.get("role") == "user":
                            role = message.get("speaker") or HOST.name
                        else:
                            role = "Lux" if message.get("speaker") == "shadow" else AI_NAME
                        chat_section += f"{role}: {message.get('content', '')}\n"
                    if not chat_section:
                        continue

                    prompt = REFLECTION_PROMPT.replace("<<USER>>", HOST.name).replace(
                        "<<CHAT_SECTION>>", chat_section
                    )

                    try:
                        from modules import resource_governor, router as roster_router
                        model, keep_alive = roster_router.for_background("RESEARCH", FAST_MODEL_NAME, "30s")
                        # Off this module's loop: the model call can take minutes on a busy GPU.
                        resp: LLMResponse = await asyncio.get_running_loop().run_in_executor(
                            None, lambda: resource_governor.in_background(chat_sync)(
                                model,
                                [{"role": "user", "content": prompt}],
                                think=False,
                                keep_alive=keep_alive,
                                options={
                                    "temperature": 0.3,
                                    "num_predict": 400,
                                    "num_ctx": 8192,
                                },
                            ))
                        if resp.content:
                            self._store_extracted_memories(resp.content, persona=persona,
                                                           own_lines=own_lines, user_lines=user_lines)
                    except Exception as e:
                        print(f"MEMORY: Error during reflection query: {e}")

                from modules import duo_settings, inner_life
                from modules import company
                own = inner_life.enabled() and duo_settings.load()["own_memory"]
                if not own:                        # what's between the two of them is part of their own memory then
                    await self._reflect_relations(messages)
                # What they made of it themselves: opinions, plans, a joke worth keeping (modules/inner_life.py). No card.
                if own:
                    try:
                        await asyncio.get_running_loop().run_in_executor(
                            None, inner_life.look_back,
                            [copy.deepcopy(m) for m in history[self.processed_count:] if company.about_you(m)], HOST.name,
                            tuple(str(m.get("content") or "") for m in history if m.get("role") == "user"))
                    except Exception as e:
                        print(f"MEMORY: they kept nothing of their own this time: {type(e).__name__}: {e}")

                self.processed_count = history_len
                self._last_seen = history[-1] if history else None
                _mark_chat_reflected(chat_id, history)
                last_pass_at = now

            await asyncio.sleep(5)

    async def _reflect_relations(self, messages) -> int:
        """When both sisters spoke in this stretch, one more reflection call for what happened
        between them (relational memory). Nothing when only one of them was there."""
        speakers = {persona_of(m.get("speaker", "")) for m in messages if m.get("role") == "assistant"}
        if not {"lumi", "lux"} <= speakers:
            return 0
        sister_lines = [str(m.get("content") or "") for m in messages if m.get("role") == "assistant"]
        user_lines = [str(m.get("content") or "") for m in messages if m.get("role") == "user"]
        chat = "".join(f"{(m.get('speaker') or HOST.name) if m.get('role') == 'user' else _reg.display(m.get('speaker', ''))}: "
                       f"{m.get('content', '')}\n" for m in messages if m.get("role") in ("user", "assistant"))
        try:
            from modules import resource_governor, router as roster_router
            model, keep_alive = roster_router.for_background("RESEARCH", FAST_MODEL_NAME, "30s")
            prompt = RELATION_PROMPT.replace("<<CHAT_SECTION>>", chat)
            resp = await asyncio.get_running_loop().run_in_executor(
                None, lambda: resource_governor.in_background(chat_sync)(model, [{"role": "user", "content": prompt}], think=False,
                                        keep_alive=keep_alive,
                                        options={"temperature": 0.3, "num_predict": 300, "num_ctx": 8192}))
            if not resp.content:
                return 0
            # In a worker thread: each shared write waits on the user's approval card.
            return await asyncio.get_running_loop().run_in_executor(
                None, self._store_extracted_relations, resp.content, sister_lines, user_lines)
        except Exception as e:
            print(f"MEMORY: Error during relation reflection: {e}")
            return 0

    def _store_extracted_memories(self, raw_text, persona="lumi", own_lines=None, user_lines=None):
        if not raw_text:
            return
        target = self.collection_for(persona)

        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        user_id = _current_user_id()

        stored = 0
        for line in raw_text.splitlines():
            line = line.strip()
            if not line or line.startswith("```"):
                continue
            line = line.rstrip(",;")

            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                match = re.search(r"\{.*\}", line)
                if not match:
                    continue
                try:
                    obj = json.loads(match.group(0))
                except json.JSONDecodeError:
                    continue

            fact = (obj.get("fact") or obj.get("content") or "").strip()
            if not fact:
                continue

            # Phase 9.8 — reject poisoned or unfit facts; v1.0.1 — and her own words
            reason = _is_poisoned_fact(fact)
            self_reason = (_not_said(obj["said"], user_lines) or _too_thin(fact, obj["said"])) if user_lines and "said" in obj else ""
            if not self_reason and not (user_lines and _asked_for(fact, obj.get("said"))):
                self_reason = _self_echo(fact, own_lines, user_lines)
            if self_reason or reason == "subject is the assistant, not the user":
                _log_discarded(fact, self_reason or reason, persona)
                reason = f"{DISCARD_TAG}: {self_reason or reason}"
            if reason:
                try:
                    from modules.log_hub import emit as hub_emit
                    hub_emit(
                        self.signals, "memory",
                        f"rejected fact ({reason}): {fact[:80]!r}",
                        level="warn",
                    )
                except Exception:
                    pass
                continue

            try:
                importance = float(obj.get("importance", DEFAULT_IMPORTANCE))
            except (TypeError, ValueError):
                importance = DEFAULT_IMPORTANCE
            importance = max(0.0, min(1.0, importance))

            # Phase 9.8 — cap reflection importance
            importance = min(importance, REFLECTION_IMPORTANCE_CAP)

            valence = _clean_valence(obj.get("valence"))

            metadata = {
                "type": "short-term",
                "timestamp": now_iso,
                "importance": importance,
                "valence": valence,
                "session_id": self.session_id,
                "user_id": user_id,
            }
            if persona != "lumi":
                metadata["persona"] = persona

            new_id = str(uuid.uuid4())
            try:                                               # she may know it already, or it changes something she knows
                if memory_facts.settle(target, fact, user_id, new_id):
                    self.version += 1
                    self.API._index_changed()
                    continue
            except Exception as e:
                print(f"MEMORY: couldn't compare with what she knows: {type(e).__name__}: {e}")

            try:
                target.upsert(
                    ids=[new_id],
                    documents=[fact],
                    metadatas=[metadata],
                )
                stored += 1
            except Exception as e:
                print(f"MEMORY: upsert failed: {e}")

        if stored:
            try:
                from modules.log_hub import emit as hub_emit
                hub_emit(
                    self.signals, "memory",
                    f"stored {stored} new {persona} memories for '{user_id}' "
                    f"(session {self.session_id})"
                )
            except Exception:
                pass

    # ===============================================================
    # Public API
    # ===============================================================
    class API:
        def __init__(self, outer):
            self.outer = outer

        def _is_owned_by(self, mem_id, user_id):
            try:
                res = self.outer.collection.get(ids=[mem_id])
            except Exception:
                return False
            if not res or not res.get("ids"):
                return False
            meta = (res.get("metadatas") or [{}])[0] or {}
            return meta.get("user_id") == user_id

        # -----------------------------------------------------------
        # Mutations
        # -----------------------------------------------------------
        def create_memory(self, data, importance=0.9, valence=None, memory_type="manual"):
            now_iso = datetime.datetime.now().isoformat(timespec="seconds")
            new_id = str(uuid.uuid4())
            try:
                imp = float(importance)
            except (TypeError, ValueError):
                imp = 0.9
            imp = max(0.0, min(1.0, imp))
            val = _clean_valence(valence)

            self.outer.collection.upsert(
                ids=[new_id],
                documents=[data],
                metadatas=[{
                    "type": memory_type,
                    "timestamp": now_iso,
                    "importance": imp,
                    "valence": val,
                    "session_id": self.outer.session_id,
                    "user_id": _current_user_id(),
                }],
            )
            return new_id

        def delete_memory(self, mem_id):
            user_id = _current_user_id()
            if not self._is_owned_by(mem_id, user_id):
                return False
            try:
                self.outer.collection.delete(ids=[mem_id])
                self.outer.version += 1
                return True
            except Exception as e:
                print(f"\033[91mMEMORY: delete failed: {e}\033[0m")
                return False

        def wipe(self):
            """Wipe only the current user's memories."""
            user_id = _current_user_id()
            try:
                res = self.outer.collection.get(
                    where={"user_id": user_id}
                )
                ids = res.get("ids") or []
                if ids:
                    self.outer.collection.delete(ids=ids)
                lux_ids = []
                for entry in _reg.all_entries():                         # every other sister's, too
                    col = getattr(self.outer, entry.collection_attr, None)
                    if entry.id == "lumi" or col is None:
                        continue
                    got = col.get(where={"user_id": user_id}).get("ids") or []
                    if got:
                        col.delete(ids=got)
                        lux_ids += got
                rel = getattr(self.outer, "relational_collection", None)  # and what happened between them
                rel_ids = (rel.get(where={"user_id": user_id}).get("ids") or []) if rel is not None else []
                if rel_ids:
                    rel.delete(ids=rel_ids)
                print(f"MEMORY: Wiped {len(ids) + len(lux_ids)} memories and {len(rel_ids)} relations "
                      f"for '{user_id}'.")
            except Exception as e:
                print(f"\033[91mMEMORY: wipe failed: {e}\033[0m")
            finally:
                self.outer.version += 1

        def update_memory(self, mem_id, document=None,
                          importance=None, valence=None):
            if not mem_id:
                return False, "Missing id."
            user_id = _current_user_id()
            if not self._is_owned_by(mem_id, user_id):
                return False, "Memory not found."

            try:
                existing = self.outer.collection.get(ids=[mem_id])
            except Exception as e:
                return False, f"Lookup failed: {e}"

            if not existing or not existing.get("ids"):
                return False, "Memory not found."

            old_doc = (existing.get("documents") or [""])[0] or ""
            old_meta = dict((existing.get("metadatas") or [{}])[0] or {})

            new_doc = document if document is not None else old_doc
            new_meta = dict(old_meta)

            if document is not None:                           # you wrote it anew: it holds
                new_meta["superseded_by"] = new_meta["valid_until"] = ""
            if importance is not None:
                try:
                    imp = float(importance)
                except (TypeError, ValueError):
                    return False, "Importance must be a number."
                new_meta["importance"] = max(0.0, min(1.0, imp))

            if valence is not None:
                new_meta["valence"] = _clean_valence(valence)

            try:
                self.outer.collection.update(
                    ids=[mem_id],
                    documents=[new_doc],
                    metadatas=[new_meta],
                )
            except Exception as e:
                return False, f"Update failed: {e}"
            self.outer.version += 1
            self._index_changed()
            return True, None

        def _index_changed(self):
            for idx in (getattr(self.outer, "indexes", None) or {}).values():
                idx.mark_dirty()

        # -----------------------------------------------------------
        # Reads
        # -----------------------------------------------------------
        def count(self):
            try:
                return int(self.outer.collection.count())
            except Exception:
                return 0

        def _row_from_parts(self, mem_id, doc, meta):
            meta = meta or {}
            return {
                "id": mem_id,
                "fact": doc or "",
                "timestamp": meta.get("timestamp") or "",
                "importance": meta.get("importance", DEFAULT_IMPORTANCE),
                "valence": meta.get("valence"),
                "session_id": meta.get("session_id") or "",
                "type": meta.get("type") or "short-term",
                "replaced": not memory_facts.current(meta),
                "user_id": meta.get("user_id") or "",
            }

        def list_all(self, limit=200, offset=0, sort="recent"):
            user_id = _current_user_id()
            try:
                results = self.outer.collection.get(
                    where={"user_id": user_id}
                )
            except Exception as e:
                print(f"\033[91mMEMORY: list_all failed: {e}\033[0m")
                return {"total": 0, "memories": []}

            ids = results.get("ids") or []
            docs = results.get("documents") or []
            metas = results.get("metadatas") or []
            total = len(ids)

            rows = [
                self._row_from_parts(i, d, m)
                for i, d, m in zip(ids, docs, metas)
            ]

            if sort == "oldest":
                rows.sort(key=lambda r: r["timestamp"] or "")
            elif sort == "importance":
                rows.sort(key=lambda r: -(float(r["importance"] or 0.0)))
            else:
                rows.sort(key=lambda r: r["timestamp"] or "", reverse=True)

            return {"total": total, "memories": rows[offset:offset + limit]}

        def get_by_id(self, mem_id):
            user_id = _current_user_id()
            try:
                res = self.outer.collection.get(ids=[mem_id])
            except Exception:
                return None
            if not res or not res.get("ids"):
                return None
            doc = (res.get("documents") or [""])[0]
            meta = (res.get("metadatas") or [{}])[0] or {}
            if meta.get("user_id") != user_id:
                return None
            return self._row_from_parts(res["ids"][0], doc, meta)

        def export_all(self):
            user_id = _current_user_id()
            try:
                res = self.outer.collection.get(
                    where={"user_id": user_id}
                )
            except Exception:
                return []
            ids = res.get("ids") or []
            docs = res.get("documents") or []
            metas = res.get("metadatas") or []
            return [
                {
                    "id": i,
                    "fact": d or "",
                    "metadata": m or {},
                }
                for i, d, m in zip(ids, docs, metas)
            ]

        # -----------------------------------------------------------
        # Semantic + temporal query
        # -----------------------------------------------------------
        def query_temporal(self, query, since=None, limit=10):
            """recall_memory: memories matching `query` (best match first), or, with only
            `since`, everything since then (oldest first)."""
            user_id = _current_user_id()
            query = (query or "").strip()
            if not query and not since:
                return []

            cutoff = _parse_temporal_hint(since) if since else None
            if cutoff is None and query:
                cutoff = _parse_temporal_hint(query)

            if query:
                try:
                    found = self.outer.index.search(query, k=max(limit * 4, 20), user_id=user_id)
                except Exception as e:
                    print(f"\033[91mMEMORY: query_temporal failed: {e}\033[0m")
                    return []
                rows = [(h["text"], h["meta"] or {}) for h in found]
            else:
                try:
                    res = self.outer.collection.get(where={"user_id": user_id})
                except Exception as e:
                    print(f"\033[91mMEMORY: query_temporal read failed: {e}\033[0m")
                    return []
                rows = list(zip(res.get("documents") or [], res.get("metadatas") or []))

            now = datetime.datetime.now()
            hits = []
            for doc, meta in rows:
                meta = meta or {}
                ts_str = meta.get("timestamp")
                ts = None
                if ts_str:
                    try:
                        ts = datetime.datetime.fromisoformat(ts_str)
                    except Exception:
                        ts = None
                if cutoff is not None and ts is not None and ts < cutoff:
                    continue
                try:
                    importance = float(meta.get("importance", DEFAULT_IMPORTANCE))
                except (TypeError, ValueError):
                    importance = DEFAULT_IMPORTANCE
                hits.append({
                    "fact": doc,
                    "timestamp": ts_str or "",
                    "importance": importance,
                    "valence": meta.get("valence"),
                    "age_hint": _format_age_hint(ts, now),
                })

            if not query:              # "what happened yesterday": in the order it happened
                hits.sort(key=lambda h: h["timestamp"] or "9999-12-31T23:59:59")
            return hits[:limit]

        # -----------------------------------------------------------
        # Library RAG (reference document retrieval)
        # -----------------------------------------------------------
        def _get_library_collection(self):
            if getattr(self.outer, "_library_collection", None) is None:
                self.outer._library_collection = (
                    self.outer.chroma_client.get_or_create_collection(
                        name=_LIBRARY_COLLECTION
                    )
                )
            return self.outer._library_collection

        def _library_index(self):
            if getattr(self.outer, "_library_index", None) is None:
                self.outer._library_index = HybridIndex(
                    self.outer.chroma_client, self._get_library_collection, "library",
                    fts_path=self.outer._rag_path,
                    # the file name goes with each chunk, so a search for it finds it
                    doc_text=lambda text, meta: f"{(meta or {}).get('source', '')}\n{text or ''}")
            return self.outer._library_index

        def index_library_file(self, filename, file_path,
                               fingerprint, chunks):
            """Upsert every chunk for a file. Removes prior chunks from
            the same file/user first so re-indexing doesn't leave stale
            data behind. False when the very same text is there already
            (every start scans the whole folder)."""
            collection = self._get_library_collection()
            user_id = _current_user_id()

            try:
                existing = collection.get(
                    where={"$and": [{"source": filename}, {"user_id": user_id}]}
                )
                old_ids = existing.get("ids") or []
                have = {m.get("chunk_index"): d for d, m in zip(existing.get("documents") or [], existing.get("metadatas") or [])
                        if (m or {}).get("fingerprint") == fingerprint}
                if len(old_ids) == len(chunks) and [have.get(i) for i in range(len(chunks))] == list(chunks):
                    return False
                if old_ids:
                    collection.delete(ids=old_ids)
            except Exception:
                pass

            now_iso = datetime.datetime.now().isoformat(timespec="seconds")
            ids = []
            docs = []
            metas = []
            for i, chunk in enumerate(chunks):
                ids.append(f"{user_id}::{filename}::{i}")
                docs.append(chunk)
                metas.append({
                    "type": "library_chunk",
                    "source": filename,
                    "file_path": file_path,
                    "fingerprint": fingerprint,
                    "chunk_index": i,
                    "chunk_total": len(chunks),
                    "timestamp": now_iso,
                    "user_id": user_id,
                })

            collection.upsert(ids=ids, documents=docs, metadatas=metas)
            self._library_index().mark_dirty()
            return True

        def search_library(self, query, top_k=3):
            """Hybrid search over the library. A list of {chunk, source, distance, space,
            why, relevance}, best first; distance is None for a keyword-only match."""
            if not query or not query.strip():
                return []
            try:
                hits = self._library_index().search(query, k=top_k, user_id=_current_user_id())
            except Exception as e:
                print(f"\033[91mMEMORY: library query failed: "
                      f"{e}\033[0m")
                return []
            return [{
                "chunk": h["text"],
                "source": h["meta"].get("source", ""),
                "distance": h["distance"],
                "space": h["space"],
                "why": h["why"],
                "relevance": h["relevance"],
            } for h in hits]

        def list_library_files(self):
            """Return a list of {source, chunk_count, timestamp},
            deduplicated by source."""
            collection = self._get_library_collection()
            user_id = _current_user_id()
            try:
                res = collection.get(where={"user_id": user_id})
            except Exception:
                return []

            by_source = {}
            ids = res.get("ids") or []
            metas = res.get("metadatas") or []
            for _, meta in zip(ids, metas):
                meta = meta or {}
                src = meta.get("source", "")
                if not src:
                    continue
                if src not in by_source:
                    by_source[src] = {
                        "source": src,
                        "chunk_count": 0,
                        "timestamp": meta.get("timestamp", ""),
                    }
                by_source[src]["chunk_count"] += 1
            return sorted(by_source.values(), key=lambda x: x["source"])

        def delete_library_file(self, source):
            """Remove all chunks for a source filename under the current
            user."""
            collection = self._get_library_collection()
            user_id = _current_user_id()
            try:
                res = collection.get(
                    where={"$and": [{"source": source}, {"user_id": user_id}]}
                )
                ids = res.get("ids") or []
                if ids:
                    collection.delete(ids=ids)
                self._library_index().mark_dirty()
                return True, None
            except Exception as e:
                return False, str(e)

        def format_recall(self, hits):
            if not hits:
                return "No memories matched."

            lines = []
            for h in hits:
                ts_display = ""
                if h["timestamp"]:
                    try:
                        ts = datetime.datetime.fromisoformat(h["timestamp"])
                        now = datetime.datetime.now()
                        if ts.date() == now.date():
                            try:
                                ts_display = ts.strftime("%#I:%M %p")
                            except ValueError:
                                ts_display = ts.strftime("%I:%M %p")
                        else:
                            ts_display = ts.strftime("%Y-%m-%d %H:%M")
                    except Exception:
                        ts_display = h["timestamp"][:16]

                importance_marker = ""
                if h["importance"] >= 0.85:
                    importance_marker = " ★"
                elif h["importance"] >= 0.6:
                    importance_marker = " ·"

                valence = f" [{h['valence']}]" if h.get("valence") else ""
                header = f"[{ts_display or 'unknown'}]"
                lines.append(f"{header}{importance_marker}{valence} {h['fact']}")

            return "\n".join(lines)

        def import_json(self, path=None):
            # Default to the standard location under data/memories/.
            if path is None:
                path = _MEMORY_INIT_PATH

            if not os.path.exists(path):
                print(f"MEMORY: No initialization file found at {path}. "
                      f"Starting with empty collection.")
                return

            with open(path, "r", encoding="utf-8") as file:
                try:
                    data = json.load(file)
                except json.JSONDecodeError:
                    return

            for memory in data.get("memories", []):
                meta = dict(memory.get("metadata", {}) or {})

                ts = meta.get("timestamp")
                if not ts or not isinstance(ts, str) or not ts.strip():
                    meta["timestamp"] = datetime.datetime.now().isoformat(
                        timespec="seconds"
                    )

                imp = meta.get("importance")
                try:
                    f = float(imp)
                    if f != f or f < 0.0 or f > 1.0:
                        raise ValueError
                except (TypeError, ValueError):
                    meta["importance"] = DEFAULT_IMPORTANCE

                meta["valence"] = _clean_valence(meta.get("valence"))

                sid = meta.get("session_id")
                if not sid or not isinstance(sid, str):
                    meta["session_id"] = "import"

                if not meta.get("user_id"):
                    meta["user_id"] = LEGACY_USER_ID

                self.outer.collection.upsert(
                    ids=[str(memory["id"])],
                    documents=[memory["document"]],
                    metadatas=[meta],
                )