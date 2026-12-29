"""The names speech recognition should expect: Lumi, Lux and the user's own.

Whisper (above all tiny.en) hears "Lumi and Lux" as "okay, let me" unless it's told the names
first, and Duo routes a message by the names in it (modules/duo.py `named`). The prompt is
short so Whisper never echoes it on silence.
"""

import re

# Spellings it writes that are no other word ("luxe", "lucks" and "Louie" are, so they stay).
_MISHEARD = ((re.compile(r"\b(?:loomi|loomie|loomy|lumy|lumie|lumee|luumi)\b", re.I), "Lumi"),
             (re.compile(r"\bluxx\b", re.I), "Lux"))


def fix_names(text: str) -> str:
    for pattern, name in _MISHEARD:
        text = pattern.sub(name, text)
    return text


def initial_prompt() -> str:
    """"Lumi, Lux, Anthony." for Whisper's initial_prompt."""
    names = ["Lumi", "Lux"]
    try:
        from constants import HOST
        host = str(getattr(HOST, "name", "") or "").strip()
        if host and host.lower() not in ("lumi", "lux", "the user", "user"):
            names.append(host)
    except Exception:
        pass
    return ", ".join(names) + "."


def hotwords() -> str:
    """The same names for faster-whisper's hotwords."""
    return initial_prompt().rstrip(".").replace(",", "")
