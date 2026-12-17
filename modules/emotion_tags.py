"""Emotion tags: the bracketed Fish Audio cues ("[sighing]", "[happy]") a reply may keep.

The canonical set is the only one shown, spoken or stored: an invented tag ("[glancing]")
left in history gets copied on the next turns. Shared by the prompter and the persona
transform hook (persona_registry, post_response stage), so neither imports the other.
"""
from __future__ import annotations

import re
from typing import List

CANONICAL_TAGS = frozenset({
    "happy", "sad", "angry", "excited", "calm", "nervous", "confident",
    "surprised", "satisfied", "delighted", "scared", "worried", "upset",
    "frustrated", "depressed", "empathetic", "embarrassed", "disgusted",
    "moved", "proud", "relaxed", "grateful", "curious", "sarcastic",
    "disdainful", "unhappy", "anxious", "hysterical", "indifferent",
    "uncertain", "doubtful", "confused", "disappointed", "regretful",
    "guilty", "ashamed", "jealous", "envious", "hopeful", "optimistic",
    "pessimistic", "nostalgic", "lonely", "bored", "contemptuous",
    "sympathetic", "compassionate", "determined", "resigned",
    "in a hurry tone", "shouting", "screaming", "whispering",
    "soft tone", "emphasis",
    "laughing", "chuckling", "sobbing", "crying loudly", "sighing",
    "groaning", "panting", "gasping", "yawning", "snoring", "clear throat",
    "break", "long-break", "audience laughing", "background laughter",
    "crowd laughing",
})


BRACKET_ANY = re.compile(r"\[([^\]]{1,40})\]")
# What an invented tag looks like: words only, not glued to a word before it (arr[0], x[i])
# and not a markdown link's text ([docs](url)). Code indices and links are left alone.
TAG_SHAPED = re.compile(r"(?<![\w\]\)])\[([A-Za-z][A-Za-z' -]{0,39})\](?!\()")


def strip_non_canonical(text):
    """Drop every bracketed tag that isn't canonical; the canonical ones stay where they are."""
    if not text:
        return text

    def _repl(match):
        inner = match.group(1).strip().lower()
        return match.group(0) if inner in CANONICAL_TAGS else ""

    return TAG_SHAPED.sub(_repl, text)


def canonical_in(text) -> List[str]:
    """The canonical tags in text, lowercased, in order."""
    return [t.strip().lower() for t in BRACKET_ANY.findall(text or "") if t.strip().lower() in CANONICAL_TAGS]
