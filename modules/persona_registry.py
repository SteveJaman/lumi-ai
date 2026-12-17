"""Who the sisters are, in one table (Milestone 3).

Each persona that has her own memories, avatar and voice is one entry here: Lumi
and Lux today. Memory (collections, keyword tables), Duo's name matching and the
VTube Studio avatar all read from this table instead of hard-coding "lumi"/"lux".

Speaker keys: a history entry's `speaker` is "" for Lumi and "shadow" for Lux
(Lux used to be called Shadow Lumi). Those keys stay as they are so old history
loads; `by_speaker` maps any of them, or a persona id, back to the entry.

Your own chat personas (modules/personas.py) are not entries: they speak with
Lumi's memories and avatar.

Soul container (v1.2): `persona_transform(persona_id, stage, payload)` is the one place a
sister's prompt is assembled and her reply is tidied. Two stages run a chain of small
functions, each `fn(entry, payload) -> payload`:

- `pre_prompt`: builds her base prompt from her `prompt_file` (or Lumi's own), adds a memory
  block the caller already recalled, and fetches her past (`want_lore`).
- `post_response`: drops her own "Name:" label (`labels`) and the invented emotion tags
  (`tags`), noting the canonical ones she used under `emotions`.

The hook is synchronous, makes no model calls (memory recall happens before it, in the
caller), and the whole chain stays under `BUDGET_MS` (50 ms); a slower run is logged.
`register_transform` adds a step for one persona, e.g. a new sister's own voice rules.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class PersonaEntry:
    id: str                         # "lumi", "lux": memory namespace and persona field
    display: str                    # name shown and spoken
    speaker: str                    # history entry `speaker` ("" for Lumi)
    aliases: Tuple[str, ...]        # other words that name her in a message (lowercase)
    collection: str                 # Chroma collection of her own memories
    collection_attr: str            # Memory attribute holding that collection
    index_name: str                 # HybridIndex name: keyword table and <name>_v2 vectors
    index_attr: str                 # Memory attribute holding that index
    vts: str                        # VTS_AVATARS key of her VTube Studio avatar
    prompt_file: str                # her persona file ("" = Lumi's own prompt)
    voice: str                      # where her voice comes from: "voices" (active Fish voice) or "shadow"
    enabled: bool = True
    speaker_aliases: Tuple[str, ...] = field(default=())   # other `speaker` values that are her
    label_re: str = ""              # regex (no groups) for the "Name:" label she writes before a line
    address_re: str = ""            # regex (no groups) for her name used as an opening address
    sibling: str = ""               # what her sister calls her: "big sister", "little sister"


REGISTRY: Tuple[PersonaEntry, ...] = (
    PersonaEntry(id="lumi", display="Lumi", speaker="", aliases=(),
                 collection="neuro_collection", collection_attr="collection",
                 index_name="memory", index_attr="index",
                 vts="lumi", prompt_file="", voice="voices",
                 speaker_aliases=("lumi",), label_re=r"lumi", address_re=r"lumi",
                 sibling="big sister"),
    PersonaEntry(id="lux", display="Lux", speaker="shadow",
                 aliases=("shadow lumi", "evil lumi"),
                 collection="lux_memories", collection_attr="lux_collection",
                 index_name="lux_memory", index_attr="lux_index",
                 vts="lux", prompt_file="LUX.md", voice="shadow",
                 speaker_aliases=("lux",), label_re=r"(?:lux|shadow(?:\s+lumi)?)",
                 address_re=r"(?:lux|shadow)", sibling="little sister"),
)


def all_entries() -> List[PersonaEntry]:
    return list(REGISTRY)


def enabled() -> List[PersonaEntry]:
    return [e for e in REGISTRY if e.enabled]


def ids() -> Tuple[str, ...]:
    return tuple(e.id for e in REGISTRY)


def get(pid: str) -> Optional[PersonaEntry]:
    pid = (pid or "").strip().lower()
    return next((e for e in REGISTRY if e.id == pid), None)


def require(pid: str) -> PersonaEntry:
    e = get(pid)
    if e is None:
        raise ValueError(f"persona must be one of {', '.join(ids())}.")
    return e


def by_speaker(speaker: str) -> PersonaEntry:
    """The entry for a history `speaker` (or a persona id). Unknown speakers, your own
    personas included, are Lumi's: they use her memories and avatar."""
    s = (speaker or "").strip().lower()
    for e in REGISTRY:
        if s == e.speaker or s == e.id or s in e.speaker_aliases:
            return e
    return REGISTRY[0]


def persona_of(speaker: str) -> str:
    return by_speaker(speaker).id


def speaker_of(pid: str) -> str:
    """The `speaker` key Duo and history use for a persona ("lumi" for Lumi in Duo)."""
    e = require(pid)
    return e.speaker or e.id


def display(pid_or_speaker: str) -> str:
    return by_speaker(pid_or_speaker).display


def duo_key(pid_or_speaker: str) -> str:
    """The key Duo uses for her ("lumi", "shadow"): her history speaker, or her id for Lumi."""
    e = by_speaker(pid_or_speaker)
    return e.speaker or e.id


def other(pid_or_speaker: str) -> PersonaEntry:
    """Her sister in Duo: the other enabled entry (Lumi for anyone who isn't her)."""
    me = by_speaker(pid_or_speaker)
    return next((e for e in REGISTRY if e.id != me.id and e.enabled), REGISTRY[0])


def normalize_names(text: str) -> str:
    """Multi-word aliases ("shadow lumi", "evil lumi") become the persona's name, so a
    message that says them is matched like one that says "Lux"."""
    t = text or ""
    for e in REGISTRY:
        for alias in sorted(e.aliases, key=len, reverse=True):
            t = re.sub(r"\b" + r"\s+".join(map(re.escape, alias.split())) + r"\b", e.display.lower(),
                       t, flags=re.I)
    return t


def name_pattern(pid: str) -> str:
    """Regex (no groups) for the word that names her, after normalize_names."""
    return r"\b" + re.escape(require(pid).display.lower()) + r"\b"


def names_alternation(pids=None) -> str:
    """"lumi|lux": the names of these personas (all by default), for building regexes."""
    return "|".join(re.escape(get(p).display.lower()) for p in (pids or ids()))


def first_named(text: str, pids=None) -> Dict[str, int]:
    """{persona id: position of her first mention} for the personas named in text."""
    t = normalize_names(text)
    out = {}
    for pid in pids or ids():
        m = re.search(name_pattern(pid), t, re.I)
        if m:
            out[pid] = m.start()
    return out


# ---- soul container: persona_transform (v1.2) ----
STAGES = ("pre_prompt", "post_response")
BUDGET_MS = 50.0

Transform = Callable[[PersonaEntry, dict], Optional[dict]]
_chains: Dict[Tuple[str, str], List[Transform]] = {}
LAST_MS: Dict[Tuple[str, str], float] = {}


def _check_stage(stage: str) -> str:
    if stage not in STAGES:
        raise ValueError(f"stage must be one of {', '.join(STAGES)}.")
    return stage


def register_transform(pid: str, stage: str, fn: Transform, first: bool = False) -> None:
    """Add a step to one persona's chain (at the end, or first)."""
    key = (require(pid).id, _check_stage(stage))
    chain = _chains.setdefault(key, [])
    if fn in chain:
        return
    chain.insert(0, fn) if first else chain.append(fn)


def unregister_transform(pid: str, stage: str, fn: Transform) -> None:
    chain = _chains.get((require(pid).id, _check_stage(stage)), [])
    if fn in chain:
        chain.remove(fn)


def transforms(pid: str, stage: str) -> List[Transform]:
    return list(_chains.get((require(pid).id, _check_stage(stage)), []))


def persona_transform(persona_id: str, stage: str, payload: dict) -> dict:
    """Run her chain for this stage over a copy of payload and return it. A persona id or a
    history speaker key works ("lux", "shadow", "" for Lumi). A step that raises is skipped
    (logged); the payload it was given carries on. Never calls a model."""
    entry = by_speaker(persona_id)
    key = (entry.id, _check_stage(stage))
    out = dict(payload or {})
    start = time.perf_counter()
    for fn in _chains.get(key, ()):
        try:
            got = fn(entry, out)
            if isinstance(got, dict):
                out = got
        except Exception as e:     # one broken step never costs her the reply
            print(f"\033[90m[Persona] {entry.display} {stage} step {getattr(fn, '__name__', fn)} "
                  f"failed: {type(e).__name__}: {e}\033[0m")
    ms = (time.perf_counter() - start) * 1000
    LAST_MS[key] = ms
    if ms > BUDGET_MS:
        print(f"\033[93m[Persona] {entry.display} {stage} took {ms:.0f} ms (budget {BUDGET_MS:.0f} ms)\033[0m")
    return out


# Default steps. Each reads the module it needs at call time, so a patched shadow.lore_block or
# get_duo_base_prompt is the one used.
def base_prompt(entry: PersonaEntry, p: dict) -> dict:
    """pre_prompt: her persona prompt when the caller hasn't given one ("system" missing)."""
    if "system" not in p:
        host = p.get("host") or ""
        if entry.prompt_file:
            from modules import shadow
            p["system"] = shadow.persona_prompt(host)
        else:
            from constants import get_duo_base_prompt
            p["system"] = get_duo_base_prompt(host)
    return p


def memory_block(entry: PersonaEntry, p: dict) -> dict:
    """pre_prompt: the memory block the caller recalled for her goes after her prompt."""
    block = p.get("memory_block")
    if block:
        p["system"] = (p.get("system") or "") + "\n\n" + block
    return p


def lore(entry: PersonaEntry, p: dict) -> dict:
    """pre_prompt: with want_lore, her own past as `lore_block` (Lux's LUX_LORE.md, Lumi's backstory)."""
    if p.get("want_lore"):
        if entry.prompt_file:
            from modules import shadow
            p["lore_block"] = shadow.lore_block(p.get("host") or "")
        else:
            from constants import get_backstory_block
            p["lore_block"] = get_backstory_block()
    return p


def drop_label(entry: PersonaEntry, p: dict) -> dict:
    """post_response: with labels, her own "Lumi:" / "[Lux]:" at the start of the line goes."""
    if p.get("labels") and entry.label_re:
        p["text"] = re.sub(rf"^\s*[\[*]*{entry.label_re}[\]*]*\s*:\s*", "", p.get("text") or "", flags=re.I)
    return p


def emotion_tags(entry: PersonaEntry, p: dict) -> dict:
    """post_response: with tags, invented tags go and the canonical ones are listed in `emotions`."""
    if p.get("tags"):
        from modules.emotion_tags import canonical_in, strip_non_canonical
        p["emotions"] = canonical_in(p.get("text"))
        p["text"] = strip_non_canonical(p.get("text"))
    return p


DEFAULTS = {"pre_prompt": (base_prompt, memory_block, lore), "post_response": (drop_label, emotion_tags)}


def reset_transforms() -> None:
    """Every persona back to the default chains (tests, or after a plugin unregisters)."""
    _chains.clear()
    LAST_MS.clear()
    for e in REGISTRY:
        for stage, steps in DEFAULTS.items():
            _chains[(e.id, stage)] = list(steps)


reset_transforms()
