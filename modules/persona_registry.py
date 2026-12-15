"""Who the sisters are, in one table (Milestone 3).

Each persona that has her own memories, avatar and voice is one entry here: Lumi
and Lux today. Memory (collections, keyword tables), Duo's name matching and the
VTube Studio avatar all read from this table instead of hard-coding "lumi"/"lux".

Speaker keys: a history entry's `speaker` is "" for Lumi and "shadow" for Lux
(Lux used to be called Shadow Lumi). Those keys stay as they are so old history
loads; `by_speaker` maps any of them, or a persona id, back to the entry.

Your own chat personas (modules/personas.py) are not entries: they speak with
Lumi's memories and avatar.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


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


REGISTRY: Tuple[PersonaEntry, ...] = (
    PersonaEntry(id="lumi", display="Lumi", speaker="", aliases=(),
                 collection="neuro_collection", collection_attr="collection",
                 index_name="memory", index_attr="index",
                 vts="lumi", prompt_file="", voice="voices",
                 speaker_aliases=("lumi",)),
    PersonaEntry(id="lux", display="Lux", speaker="shadow",
                 aliases=("shadow lumi", "evil lumi"),
                 collection="lux_memories", collection_attr="lux_collection",
                 index_name="lux_memory", index_attr="lux_index",
                 vts="lux", prompt_file="LUX.md", voice="shadow",
                 speaker_aliases=("lux",)),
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
