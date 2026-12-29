"""[Turn] timing lines for voice turns: when you start and stop talking, when a
barge-in is armed, confirmed or fired, each final transcript and what became of
it, and when her reply and her speech start. One grey console line each, also
sent to the diagnostics hub ("turn"), which is saved to a file: there a sentence is only its
number of words, never what was said. LUMI_TURN_LOG=0 turns it off (off in tests).

Used to see how a sentence with a pause in it is split and why it interrupted her."""
import os
import time

_T0 = time.monotonic()


def enabled() -> bool:
    return os.environ.get("LUMI_TURN_LOG", "1") != "0"


def log(event: str, signals=None, **fields) -> str:
    """Print "[Turn] +12.345 event k=v ..." and return the line ("" when off)."""
    if not enabled():
        return ""
    parts, saved = [], []
    for k, v in fields.items():
        if k == "text":
            saved.append(f"words={len(str(v).split())}")
        if isinstance(v, str):
            v = v.replace("\n", " ")
            v = repr(v[:80] + ("…" if len(v) > 80 else ""))
        elif isinstance(v, float):
            v = f"{v:.0f}" if abs(v) >= 100 else f"{v:.2f}"
        parts.append(f"{k}={v}")
        if k != "text":
            saved.append(parts[-1])
    head = f"[Turn] +{time.monotonic() - _T0:.3f} {event}"
    line = " ".join([head, *parts])
    print(f"\033[90m{line}\033[0m")
    if signals is not None:
        try:
            from modules.log_hub import emit as hub_emit
            hub_emit(signals, "turn", " ".join([head, *saved]))
        except Exception:
            pass
    return line
