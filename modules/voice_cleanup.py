"""Tidies what speech recognition wrote of your finished sentence: filler sounds, stutters, restarts and her name
misspelt. Patterns only (no model call, nothing logged), and only what can't change the meaning: when in doubt the
words stay, and the model is told they were spoken (modules/prompter.py). LUMI_VOICE_CLEANUP=0 turns it off."""

from __future__ import annotations

import os
import re

from modules import stt_names

# Text that is to be typed or said back exactly is left alone.
_VERBATIM = re.compile(r"^\W*(?:(?:um+|uh+|erm+|hey|ok(?:ay)?|so|lumi|lux|please|can you|could you|would you)\b[\s,.]*)*"
                       r"(?:type|write|say|spell|dictate|repeat|press|enter)\b", re.I)
# "uh huh", "uh oh" and "uh uh" are answers.
_FILLER = re.compile(r"(?<![\w'-])(?<!\buh )(?:u+m+|u+h+|e+r+m+)(?![\w'-])(?!\s+(?:huh|oh|uh)\b)(?:,|\.{2,}|\u2026)?", re.I)
_LETTER = re.compile(r"(?<![\w'-])([a-z])-(?:\1-)*(?=\1[a-z'])", re.I)          # "w-w-what"
_I_I = re.compile(r"(?<![\w'-])(?:I-)+(?=I(?![a-z]))")
_GAP = r"(?:,|\.{2,}|\u2026)?\s+"
# Words nobody doubles on purpose: not "no no", "very very", "had had", "he he", "my my".
_WORD = re.compile(r"(?<![\w'-])(?<!\bwar )(?<!\bpart )(?<!\bchapter )(?<!\bact )(?<!\btype )"
                   r"(i|i'm|i'll|i've|i'd|the|an|and|but|to|of|we|they|she|it's|your|because|with|if)"
                   rf"(?:{_GAP}\1(?![\w'-]))+", re.I)
# A sentence started again. A list, because "I know, I know" and "come on come on" are meant.
_RESTART = re.compile(r"(?<![\w'-])(can you|could you|would you|will you|do you|is it|is there|how do i|how do you|what is|what's the|"
                      r"i was|i want to|i need to|i'm going to|it's a|in the|on the|of the|and the)"
                      rf"(?:{_GAP}\1(?![\w'-]))+", re.I)


def enabled() -> bool:
    return os.getenv("LUMI_VOICE_CLEANUP", "1").strip().lower() not in ("0", "false", "off", "no")


def clean(text: str) -> str:
    """The sentence without its noise. The same text when it's off, to be kept word for word, or nothing would be left."""
    raw = str(text or "")
    if not enabled() or _VERBATIM.match(raw.replace("\u2019", "'")):
        return raw
    out = _FILLER.sub(lambda m: m.group(0) if m.group(0)[:2].isupper() else "", raw)      # "UM" is a name
    out = _I_I.sub("", _LETTER.sub("", out))
    out = _RESTART.sub(r"\1", _WORD.sub(r"\1", out))
    out = stt_names.fix_names(out)
    if out == raw:
        return raw
    out = re.sub(r",(?:\s*,)+", ",", re.sub(r"[ \t]{2,}", " ", re.sub(r"\s+([,.?!])", r"\1", out)))
    out = re.sub(r",(?=\s*(?:[.?!]|$))", "", out).strip(" ,")
    if not re.search(r"\w", out):
        return raw
    return out[0].upper() + out[1:] if raw.lstrip()[:1].isupper() else out
