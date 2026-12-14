"""The names speech recognition should expect: Lumi, Lux and the user's own.

Whisper (above all tiny.en) hears "Lumi and Lux" as "okay, let me" unless it's told the names
first, and Duo routes a message by the names in it (modules/duo.py `named`). The prompt is
short so Whisper never echoes it on silence.
"""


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
