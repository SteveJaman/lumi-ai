"""
Intent router for the multi-model roster: which model answers this chat message?

    classify_intent(prompt) -> "CASUAL" | "RESEARCH" | "REASONING" | "CODE_LIGHT" | "CODE_HEAVY"
    route(prompt) -> Route(category, model, keep_alive, source)
    roster() -> {category: RosterEntry(model, keep_alive)}      LUMI.md ## Model Roster, else defaults
    warm_classifier()                                           load the classifier and keep it resident

Roles (LUMI.md ## Model Roster):
    CASUAL      Mouth        quick banter                         keep_alive 10m
    RESEARCH    Researcher   web / memory lookups (RAG)            keep_alive 5m
    REASONING   Professor    slow, careful thinking                keep_alive 5m (follow-ups skip the reload)
    CODE_LIGHT  Coder        small scripts and snippets            keep_alive 5m
    CODE_HEAVY  Claude Code  big code work, through the existing hand-off (modules/claude_handoff.py)

How a prompt is sorted, cheapest first:
    1. Obvious cases by pattern, no model call: greetings and small talk are CASUAL, "write a
       Python script" is CODE_LIGHT, "prove ..." is REASONING.
    2. Otherwise the classifier model (qwen2.5:1.5b-instruct, 1 GB, kept loaded with
       keep_alive -1) is asked for one word, with a hard CLASSIFY_TIMEOUT_S (200 ms) budget.
       It answers in ~65 ms (max ~100 ms) and got 20 of 24 unclear test messages right.
       A 14B classifier can't answer inside the budget on this 11 GB card (loading alone
       takes seconds). EZtheDuck/CHAD-hybrid was tried first: it's a chat persona built on
       a thinking model, ignores the system prompt and never answers with one word.
    3. Timeout, Ollama down, model missing, or an answer that isn't a category: CASUAL.

The router never raises and never holds a reply up past its budget.
"""

from __future__ import annotations

import os
import re
import threading
import time
from typing import Dict, NamedTuple, Optional, Tuple

import requests

CATEGORIES = ("CASUAL", "RESEARCH", "REASONING", "CODE_LIGHT", "CODE_HEAVY")
DEFAULT_CATEGORY = "CASUAL"
CLASSIFY_TIMEOUT_S = 0.2
CLASSIFIER_MODEL = "qwen2.5:1.5b-instruct"
CLAUDE = "claude"                      # CODE_HEAVY: handed to Claude Code, not an Ollama model
OLLAMA = "http://127.0.0.1:11434"
MAX_PROMPT_CHARS = 1200
CLASSIFIER_CTX = 6144               # holds the safety critic's longest prompt (4,000 characters of arguments)

SYSTEM_PROMPT = ("Classify the user's prompt into exactly one of these categories: CASUAL, RESEARCH, "
                 "REASONING, CODE_LIGHT, CODE_HEAVY. Output only the category name.")
# Small models sort far better from definitions and inline examples in one prompt than
# from a system prompt alone (qwen2.5:1.5b: 20/24 this way, 13/24 with chat-turn examples).
CLASSIFY_PROMPT = SYSTEM_PROMPT + """

CASUAL = small talk, jokes, feelings, opinions, chatting with a friend
RESEARCH = a question about facts in the world: what, who, why, how something works, history, science, news, products
REASONING = a puzzle, math problem, logic, a hard decision, or "what would happen if"
CODE_LIGHT = a coding question, a small script, snippet, command or one bug
CODE_HEAVY = build or rewrite a whole app, bot, project or many files

Examples:
"hey what's up" -> CASUAL
"you're annoying lol" -> CASUAL
"who invented the telephone" -> RESEARCH
"how do vaccines work" -> RESEARCH
"if I flip 3 coins what are the odds of 2 heads" -> REASONING
"should I take the cheaper apartment or the closer one" -> REASONING
"how do I read a csv in pandas" -> CODE_LIGHT
"fix this js error: undefined is not a function" -> CODE_LIGHT
"port my whole flask app to fastapi with tests" -> CODE_HEAVY
"make me a discord bot with a database and a dashboard" -> CODE_HEAVY

Message: "{message}"
Category:"""


class RosterEntry(NamedTuple):
    model: str
    keep_alive: str


class Route(NamedTuple):
    category: str
    model: str
    keep_alive: str
    source: str            # "pattern", "classifier" or "default"


# Used when LUMI.md has no ## Model Roster. One model answers everything but code: hard questions are worked out quietly
# first (conversation.work_out) instead of loading a bigger one.
DEFAULT_ROSTER: Dict[str, RosterEntry] = {
    "CASUAL": RosterEntry("gemma4:e4b-it-qat", "10m"),
    "RESEARCH": RosterEntry("gemma4:e4b-it-qat", "10m"),
    "REASONING": RosterEntry("gemma4:e4b-it-qat", "10m"),
    "CODE_LIGHT": RosterEntry("qwen2.5-coder:7b", "5m"),
    "CODE_HEAVY": RosterEntry(CLAUDE, "0"),
    # Lumi and Lux talking to each other: the same model as casual replies, so going from your answer to
    # their talk loads nothing (docs/history/intelligence-evaluation-1.10.2.md).
    "DUO": RosterEntry("gemma4:e4b-it-qat", "10m"),
}
# Until that model is downloaded (`ollama pull gemma4:e4b-it-qat`): the bigger one that talked before it, else what answered
# before v1.10.2. The first one that's installed.
_BEFORE = RosterEntry("gemma4:12b-it-qat", "10m")
STAND_IN: Dict[str, Tuple[RosterEntry, ...]] = {
    "CASUAL": (_BEFORE, RosterEntry("qwen2.5:7b-instruct", "10m")),
    "RESEARCH": (_BEFORE, RosterEntry("qwen2.5:7b-instruct", "5m")),
    "REASONING": (_BEFORE, RosterEntry("qwen3:14b", "5m")),
    "DUO": (_BEFORE, RosterEntry("qwen3:8b", "10m")),
}
_ROLE_TO_CATEGORY = {"mouth": "CASUAL", "researcher": "RESEARCH", "professor": "REASONING",
                     "coder": "CODE_LIGHT", "code_heavy": "CODE_HEAVY", "classifier": "CLASSIFIER",
                     "professor_in_a_game": "REASONING_IN_GAME", "talk_in_a_game": "TALK_IN_GAME", "duo": "DUO"}
_LUMI_MD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "LUMI.md")


# ── Roster (LUMI.md ## Model Roster) ────────────────────────────────────────

def parse_roster(text: str) -> Dict[str, RosterEntry]:
    """Lines like `- mouth: gurubot/TopicalStorm-uncensored — 10m` under `## Model Roster`.
    Returns the categories found plus "CLASSIFIER" if given; keep_alive defaults to 5m."""
    out: Dict[str, RosterEntry] = {}
    m = re.search(r"^## Model Roster\s*$(.*?)(?=^## |\Z)", text or "", re.M | re.S)
    if not m:
        return out
    for line in m.group(1).splitlines():
        lm = re.match(r"\s*[-*]\s*([A-Za-z_ ]+?)\s*:\s*`?([^\s`]+)`?\s*(?:[—–-]+\s*`?([^\s`]+)`?)?", line)
        if not lm:
            continue
        cat = _ROLE_TO_CATEGORY.get(lm.group(1).strip().lower().replace(" ", "_"))
        if cat:
            out[cat] = RosterEntry(lm.group(2), lm.group(3) or "5m")
    return out


_roster_cache = {"mtime": None, "value": None}


def roster(path: Optional[str] = None) -> Dict[str, RosterEntry]:
    from modules import lite_mode
    if lite_mode.active():                   # Lite Mode: one small model plays every local role
        m = lite_mode.profile().model
        return {**{k: RosterEntry(m, "5m") for k in DEFAULT_ROSTER if k != "CODE_HEAVY"},
                "CODE_HEAVY": DEFAULT_ROSTER["CODE_HEAVY"], "CLASSIFIER": RosterEntry(m, "30m")}
    path = path or _LUMI_MD
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return dict(DEFAULT_ROSTER)
    if _roster_cache["mtime"] != (path, mtime):
        try:
            with open(path, encoding="utf-8") as f:
                found = parse_roster(f.read())
        except OSError:
            found = {}
        _roster_cache.update(mtime=(path, mtime), value={**DEFAULT_ROSTER, **found})
    return dict(_roster_cache["value"])


def classifier_model() -> str:
    entry = roster().get("CLASSIFIER")
    return entry.model if entry else CLASSIFIER_MODEL


# ── Patterns: the obvious cases, no model call ──────────────────────────────

_CASUAL = re.compile(
    r"^\s*(h(i|ey|ello|owdy)|yo|sup|gm|good (morning|night|evening|afternoon)|thanks?( you)?|ty|"
    r"lol|lmao|haha+|ok(ay)?|cool|nice|bye|goodnight|how are you|how's it going|what'?s up|"
    r"i love you|miss(ed)? you)\b[\s!.?~]*$", re.I)
_CODE = re.compile(
    r"\b(write|make|create|generate|fix|debug|refactor)\b.{0,40}\b(script|function|code|program|"
    r"class|regex|query|snippet|one-?liner)\b|\b(python|javascript|typescript|bash|powershell|sql|c\+\+|"
    r"rust|java)\b.{0,30}\b(script|function|code|snippet)\b", re.I)
_CODE_ASK = re.compile(
    r"\b(in|with|using) (python|bash|powershell|javascript|typescript|js|css|html|sql|rust|golang|java|c#|c\+\+)\b|"
    r"\b(bash|shell|git|powershell) (alias|command|script)\b|\b(regex|stack ?trace|traceback|syntax error|"
    r"compile error)\b|\bfor \w+ in range\(|\bdef \w+\(|=>|\bconsole\.log\(|\bimport \w+", re.I)
_CODE_HEAVY = re.compile(
    r"\b(refactor|rewrite|migrate|architect|implement)\b.{0,40}\b(codebase|repo(sitory)?|project|"
    r"module|modules|whole|entire|app(lication)?|service|backend)\b|\b(multi-?file|across (the )?files)\b",
    re.I)
_REASONING = re.compile(
    r"^\s*(prove|derive|disprove|solve|show that|is it true that)\b|\b(proof|theorem|lemma|"
    r"step[- ]by[- ]step|reason through|think (it )?through|riemann|hypothesis)\b", re.I)


# Questions with one right answer that has to be worked out. The 1.5B classifier calls most of them RESEARCH, where nobody
# works anything out (22 of 30 in docs/history/intelligence-evaluation-1.10.2.md), so they're recognised here.
_NUMBER = re.compile(r"\d[\d,.:/]*|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|hundred|"
                     r"thousand|million|dozen|twice|half|double[sd]?|triple[sd]?|quarter|third)\b", re.I)
_AMOUNT = re.compile(
    r"\bhow (?:many|much|long|old|far|fast|tall|big|wide|heavy)\b|\bat what (?:time|speed|age)\b|\bwhat time (?:does|do|did|will|would|is it)\b|"
    r"\bwhat(?:'s| is| was| are| would be| will be)? (?:the |my |its |their |his |her )?(?:new |final |total |average |combined |remaining )*"
    r"(?:sum|product|remainder|angle|average|mean|median|total|area|volume|perimeter|price|cost|pace|speed|percentage|percent|difference|ratio|"
    r"distance|balance|age|number|interest|discount|radius|diameter|side(?: length)?)\b|\bwhat are they\b|"
    r"\bwhat(?:'s| is) (?:-?\d[\d,.]*) (?:times|plus|minus|divided by|multiplied by|to the power)\b|\b(?:on )?(?:which|what) day (?:does|do|did|will|is|was)\b|\bwhen (?:was|is|will|did|do|does)\b|"
    r"\bwhat (?:do|did|does|will|would|should) (?:i|we|you|they|he|she) (?:pay|owe|earn|save|get back)\b|"
    r"\bwhat(?:'s| is) the (?:first|second|third|fourth|fifth|missing|other|next|last) (?:number|one)\b", re.I)
_WORK = re.compile(
    r"\b(?:probability|(?:odds|chances?) (?:of|that)|remainder|factorial|square root|divisible|prime numbers?|least common|greatest common)\b|"
    r"\b0[bxo][0-9a-f]+\b|\b(?:binary|hexadecimal|hex|octal|roman numerals?)\b.{0,60}\b(?:in|to|into|as) (?:decimal|binary|hex\w*|octal|base|a number)\b|\bconvert\b.{0,40}\bbinary\b|"
    r"\b(?:which|what) (?:weekday|day of the week)\b|\bwhat day (?:is|was|will) (?:it|that)\b.{0,60}\b\d+ (?:days|weeks|months)\b|\b\d+ (?:days|weeks) (?:from|after|before)\b.{0,60}\bwhat day\b|"
    r"\b(?:prints? what|what (?:does|will|would|do) .{0,200}\b(?:print|return|output|evaluate to)|what(?:'s| is) the output)\b|"
    r"\b(?:only|exactly|just) one of (?:them|the)\b|\b(?:tells?|telling) the truth\b|\bevery label\b|\ball but \w+\b.{0,60}\b(?:left|remain)|\bhow many ways\b|\bhow (?:many|much|long)\b.{1,60}\bif \d|\bangle between\b", re.I | re.S)
_WHO = re.compile(r"\b(?:who|which (?:one|of them|person|box|door|jar|switch))\b", re.I)


def to_work_out(prompt: str) -> bool:
    """A sum, a date, a riddle, what a line of code prints: she works it out before she answers (conversation.work_out)."""
    p = " ".join(str(prompt or "").replace("\u2019", "'").split())
    if "?" not in p and not re.match(r"(?:convert|calculate|work out|figure out|solve)\b", p, re.I):
        return False
    if _WORK.search(p):
        return True
    if _AMOUNT.search(p) and len(_NUMBER.findall(p)) >= 2:
        return True
    names = set(re.findall(r"(?<![.!?] )(?<!^)\b[A-Z][a-z]{2,}\b", p)) | set(re.findall(r"\b([A-Z][a-z]{2,}) (?:is|was|says?|said|sits|has|finished|likes)\b", p))
    return bool(_WHO.search(p) and len(names) >= 3 and len(p.split()) >= 18)


# Your own news ("I did make some update to the project"): the small classifier calls some of it RESEARCH, which searched
# the web and held up her answer. Anything in it that asks for something leaves the classifier's answer alone.
_OWN_NEWS = re.compile(
    r"^(?:(?:so|oh|well|okay|ok|yeah|yes|hey|um+|uh+|and|but|actually|lumi)\b[\s,.!]*)*"
    r"(?:i(?:'ve| have| just| finally| also| actually)? (?:did|made|was (?:thinking|working|going|trying)|decided|finished|added|fixed|"
    r"updated|changed|tried|started|got|been)\b|i(?:'ve| have| just| finally)? (?:think|feel)\b|i'm (?:thinking|working|going|trying)\b)", re.I)
_ASKS = re.compile(
    r"\?|\b(?:what|who|whom|whose|why|how|which|where|when|wonder\w*|curious|know|question|tell me|look\w* (?:it |that |this )?up|"
    r"search\w*|google|find(?:ing)? out|check|explain|news|latest)\b", re.I)


def own_news(prompt: str) -> bool:
    """A remark about what you did or are thinking of, with nothing in it to look up."""
    p = " ".join(str(prompt or "").replace("\u2019", "'").split())
    return bool(_OWN_NEWS.match(p)) and not _ASKS.search(p)


def by_pattern(prompt: str) -> Optional[str]:
    p = " ".join(str(prompt or "").split())
    if not p or _CASUAL.search(p):
        return "CASUAL"
    try:                                    # plain arithmetic: the calculator answers it exactly
        from modules import quick_math
        if quick_math.solve(p) is not None:
            return "CASUAL"
    except Exception:
        pass
    if _CODE_HEAVY.search(p):
        return "CODE_HEAVY"
    work = to_work_out(p)
    if not work and (_CODE.search(p) or _CODE_ASK.search(p)):
        return "CODE_LIGHT"
    if _REASONING.search(p):
        return "REASONING"
    try:                                    # the live-lookup detector already knows "needs the web"
        from modules import live_knowledge
        need = live_knowledge.needs_lookup(p)
        if need and need.fresh and not _WORK.search(p):
            return "RESEARCH"
    except Exception:
        pass
    return "REASONING" if work else None


# ── The classifier model ────────────────────────────────────────────────────

def parse_category(text: str) -> Optional[str]:
    """The first category name in a model's answer (case and punctuation ignored)."""
    up = re.sub(r"[^A-Z_ ]", " ", str(text or "").upper().replace("-", "_"))
    for word in up.split():
        if word in CATEGORIES:
            return word
    squashed = up.replace(" ", "")
    for cat in CATEGORIES:
        if cat.replace("_", "") in squashed.replace("_", ""):
            return cat
    return None


def classifier_options(model: str) -> Dict[str, int]:
    """num_ctx for every call to the small model, the same each time: another number makes Ollama reload it.
    Ollama's own default (often 16K) reserves ~0.3 GB more graphics memory for nothing. Nothing is set when the
    model also answers chat (Lite Mode), which needs the longer window."""
    from modules import lite_mode
    chats = lite_mode.active() or any(e.model == model for e in roster().values())
    return {} if chats else {"num_ctx": CLASSIFIER_CTX}


def ask_classifier(prompt: str, *, timeout_s: float = CLASSIFY_TIMEOUT_S,
                   model: Optional[str] = None) -> Optional[str]:
    """One word from the classifier model, or None on timeout / error / nonsense."""
    message = " ".join(str(prompt or "").split())[:MAX_PROMPT_CHARS].replace('"', "'")
    from modules import gaming_mode, resource_governor
    body_model = model or classifier_model()
    if model is None and classifier_options(body_model) and resource_governor.crowded():
        return None                                      # it would push her talk model off the card, and be too late anyway
    body = {
        "model": body_model,
        "prompt": CLASSIFY_PROMPT.replace("{message}", message),
        "stream": False,
        "think": False,
        "keep_alive": gaming_mode.keep_alive(-1),   # 1 GB, stays resident so it can answer in time (not in a game)
        "options": {"num_predict": 6, "temperature": 0, **classifier_options(body_model)},
    }
    try:
        r = requests.post(f"{OLLAMA}/api/generate", json=body, timeout=(0.1, timeout_s))
        if r.status_code != 200:
            return None
        return parse_category(r.json().get("response", ""))
    except (requests.RequestException, ValueError):
        return None


RETRY_S = 60.0                       # it didn't answer and can't be loaded now: this long without asking it
_late = {"until": 0.0}


def _ask_in_time(prompt: str, timeout_s: float) -> Optional[str]:
    """ask_classifier for a message you're waiting on. Not loaded, it can't answer in 200 ms, and giving up stops the
    loading too, so every message would wait for nothing: it's loaded in the background instead, and not asked until then."""
    now = time.monotonic()
    if now < _late["until"]:
        return None
    found = ask_classifier(prompt, timeout_s=timeout_s)
    if found is None and time.monotonic() - now >= timeout_s * 0.9:
        _late["until"] = time.monotonic() + RETRY_S
        threading.Thread(target=_load_again, name="lumi-router-load", daemon=True).start()
    return found


def _load_again() -> None:
    try:
        from modules import resource_governor as gov
        end = time.monotonic() + RETRY_S - 5
        while gov._current is not None and gov._current.busy() and time.monotonic() < end:
            time.sleep(0.5)                          # her answer to this message first
        loaded = gov.is_loaded(classifier_model())
        if not loaded and (gov._current is None or gov._current.may_load_classifier()):
            loaded = ask_classifier("hello there", timeout_s=120) is not None
        if loaded:
            _late["until"] = 0.0
    except Exception as e:                           # noqa: BLE001 - messages go on without it
        print(f"[Router] couldn't load the sorting model: {type(e).__name__}: {e}")


def classify_intent(prompt: str, *, timeout_s: Optional[float] = None) -> str:
    """One of CATEGORIES; CASUAL whenever the answer isn't clear within the budget."""
    found = by_pattern(prompt)
    if found:
        return found
    t = CLASSIFY_TIMEOUT_S if timeout_s is None else timeout_s
    found = _ask_in_time(prompt, t)
    if found == "RESEARCH" and own_news(prompt):
        return "CASUAL"
    return found or DEFAULT_CATEGORY


def route(prompt: str, *, timeout_s: Optional[float] = None) -> Route:
    found = by_pattern(prompt)
    source = "pattern"
    if not found:
        t = CLASSIFY_TIMEOUT_S if timeout_s is None else timeout_s
        found = _ask_in_time(prompt, t)
        source = "classifier" if found else "default"
        if found == "RESEARCH" and own_news(prompt):
            found = "CASUAL"
    category = found or DEFAULT_CATEGORY
    entry = roster().get(category) or DEFAULT_ROSTER[category]
    return Route(category, entry.model, entry.keep_alive, source)


# ── Prompter helpers ────────────────────────────────────────────────────────

# The model_router tier each category stands for, so the Pipeline card, cloud
# escalation (hybrid_mode) and the Claude Code hand-off keep working.
TIER_FOR = {"CASUAL": "haiku", "RESEARCH": "sonnet", "CODE_LIGHT": "sonnet",
            "REASONING": "opus", "CODE_HEAVY": "opus"}
INSTALLED_TTL_S = 60.0
_installed = {"at": 0.0, "names": frozenset()}


def enabled() -> bool:
    """LUMI_MODEL_ROSTER=0 turns per-message model routing off."""
    return os.getenv("LUMI_MODEL_ROSTER", "1").strip().lower() not in ("0", "false", "off", "no")


def installed(model: str) -> bool:
    """Is this model pulled in Ollama? (Asked at most once a minute; False if Ollama is down.)"""
    import time
    now = time.time()
    if now - _installed["at"] > INSTALLED_TTL_S:
        try:
            r = requests.get(f"{OLLAMA}/api/tags", timeout=2)
            names = {m.get("name", "") for m in r.json().get("models", [])}
            names |= {n.split(":")[0] for n in names if n.endswith(":latest")}
            _installed.update(at=now, names=frozenset(n.lower() for n in names))
        except (requests.RequestException, ValueError):
            _installed.update(at=now, names=frozenset())
    return model.lower() in _installed["names"] or f"{model.lower()}:latest" in _installed["names"]


def _right_now(category: str, entry: Optional[RosterEntry]) -> Optional[RosterEntry]:
    """For a big model in LUMI.md's roster, two optional roles (neither is set for the usual one, which fits beside most
    games): "Professor in a game" answers hard questions while a full-screen app is in front, and "Talk in a game" talks
    when the game leaves no room for all of the talk model (docs/performance.md)."""
    from modules import resource_governor
    light = roster().get("REASONING_IN_GAME") if category == "REASONING" and resource_governor.mode() == "game" else None
    if light and installed(light.model):
        return light
    talk = roster().get("TALK_IN_GAME") if category in ("CASUAL", "RESEARCH", "DUO") and entry and resource_governor.running() else None
    if talk and installed(talk.model) and resource_governor.needs_lighter(entry.model, talk.model):
        return talk
    others = STAND_IN.get(category, ())
    if entry and others and entry.model == DEFAULT_ROSTER[category].model and not installed(entry.model):
        return next((o for o in others if installed(o.model)), entry)
    return entry


def local_model_for(route_: Route) -> Optional[RosterEntry]:
    """The local model and keep_alive for this route, or None to use Lumi's usual chat model
    (not installed). CODE_HEAVY's local answer, when Claude Code isn't used, is the Coder."""
    entry = _right_now(route_.category, RosterEntry(route_.model, route_.keep_alive))
    if route_.category == "CODE_HEAVY":
        entry = roster().get("CODE_LIGHT") or DEFAULT_ROSTER["CODE_LIGHT"]
    return entry if entry.model != CLAUDE and installed(entry.model) else None


def mouth() -> Optional[RosterEntry]:
    """The Mouth (CASUAL model) for background lines in her casual voice, such as the
    heartbeat's unprompted remarks, or None when the roster is off or it isn't installed."""
    return roster_model("CASUAL")


def duo_model() -> Optional[RosterEntry]:
    """The model both sisters talk with, or None (roster off, not installed): the caller's own is used."""
    return roster_model("DUO")


def roster_model(category: str, *, usual: bool = False) -> Optional[RosterEntry]:
    """A roster role's model, or None when the roster is off or that model isn't installed. `usual`: never the talk model's
    stand-in in a game."""
    if not enabled():
        return None
    entry = roster().get(category)
    if not (usual and entry and installed(entry.model)):
        entry = _right_now(category, entry)
    return entry if entry and entry.model != CLAUDE and installed(entry.model) else None


def for_background(category: str, fallback_model: str, fallback_keep_alive=None):
    """(model, keep_alive) for a background job, so it runs on a roster model that's
    loaded anyway instead of pulling the old chat model into VRAM: RESEARCH for
    summaries and memory notes, CASUAL for lines in her own voice. Gaming Mode
    unloads it right after. Roster off or model missing: the fallback, as before.
    What she keeps (memories, summaries) is never left to the light model that talks in a full game."""
    entry = roster_model(category, usual=category == "RESEARCH")
    if entry is None:
        return fallback_model, fallback_keep_alive
    from modules import gaming_mode
    return entry.model, gaming_mode.keep_alive(entry.keep_alive)


def warm_classifier() -> None:
    """Load the classifier in the background (keep_alive -1) and run one real sort, so
    Ollama has the long sorting prompt cached and the first message fits the 200 ms budget
    (an uncached first sort takes ~250 ms, later ones ~55 ms)."""
    def run():
        ask_classifier("hello there", timeout_s=120)
    threading.Thread(target=run, name="lumi-router-warm", daemon=True).start()
