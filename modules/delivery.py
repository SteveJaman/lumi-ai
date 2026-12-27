"""How a line sounds beyond the words: a little slower and softer when she's gentle, a little quicker when she's excited.

Her Fish voice answers the sound cues ([laughing], [sighing], [gasping], [groaning], [chuckling]) but hardly the moods: over
78 clips [sad], [excited], [angry] and [whispering] changed neither pace nor loudness beyond what two plain takes differ by, and
the voice refuses other speeds (docs/natural-presence-evaluation.md). So the mood is put in here, on this PC: a tempo change of
at most 7% (and as much again for her own pace) that leaves her pitch alone (WSOLA, as the sound arrives) and a few decibels. The voice stays the same voice.

A mood holds for the sentences that follow it in the same reply, at half strength. LUMI_DELIVERY=0 turns all of it off.
"""

from __future__ import annotations

import os
import re
import time
from typing import Any, Dict, Optional, Tuple

try:
    import numpy as np
except ImportError:                    # a small install: her voice just plays as it comes
    np = None

# mood -> (tempo, decibels)
_GENTLE, _LOW, _UP, _HOT, _DRY, _SHY = (0.945, -2.0), (0.94, -1.5), (1.05, 0.8), (1.03, 1.0), (0.955, 0.0), (1.05, -1.5)
MOODS: Dict[str, Tuple[float, float]] = {
    **dict.fromkeys(("soft tone", "empathetic", "sympathetic", "compassionate", "moved", "calm", "relaxed", "worried"), _GENTLE),
    **dict.fromkeys(("sad", "disappointed", "regretful", "guilty", "ashamed", "lonely", "depressed", "unhappy", "resigned", "bored",
                     "nostalgic", "sobbing", "yawning"), _LOW),
    **dict.fromkeys(("excited", "happy", "delighted", "hysterical", "surprised", "gasping", "hopeful", "in a hurry tone"), _UP),
    **dict.fromkeys(("angry", "frustrated", "upset", "shouting", "screaming", "determined"), _HOT),
    **dict.fromkeys(("sarcastic", "disdainful", "contemptuous", "indifferent", "proud", "confident"), _DRY),
    **dict.fromkeys(("embarrassed", "nervous", "anxious", "scared"), _SHY),
    "whispering": (0.94, -5.0), "sighing": (0.97, -0.8),
}
CARRY = 0.5                            # how much of it is left for the sentences after the one with the cue
SAME_REPLY_S = 12.0
_TAG = re.compile(r"\[([^\]]{1,40})\]")
_mood: Dict[str, Tuple[str, float, float]] = {}        # speaker -> (cue, when, your last message then)


def on() -> bool:
    return np is not None and os.environ.get("LUMI_DELIVERY", "1") != "0"


def own_pace(speaker: str) -> float:
    """Her everyday tempo, from `pace` in her file's `## Prosody` (Lux 1.1): half of it, at most 7%, since the voice is
    already hers and only the difference between the sisters should be heard."""
    try:
        from modules import persona_registry, prosody
        return max(0.93, min(1.07, 1.0 + (prosody.profile(persona_registry.persona_of(speaker)).pace - 1.0) * 0.5))
    except Exception:
        return 1.0


def shape_for(text: str, speaker: str = "lumi", signals: Any = None, now: Optional[float] = None) -> Tuple[float, float]:
    """(tempo, decibels) for this sentence; (1.0, 0.0) leaves the sound alone."""
    if not on():
        return 1.0, 0.0
    tempo, db = _mood_of(text, speaker, signals, now)
    return round(own_pace(speaker) * tempo, 4), db


def _mood_of(text: str, speaker: str, signals: Any, now: Optional[float]) -> Tuple[float, float]:
    now = time.time() if now is None else now
    yours = float(getattr(signals, "last_message_time", 0) or 0)
    cue = next((t.strip().lower() for t in _TAG.findall(text or "") if t.strip().lower() in MOODS), "")
    strength = 1.0
    if cue:
        _mood[speaker] = (cue, now, yours)
    elif _TAG.search(text or ""):                      # another cue (a laugh): that's a new mood too
        _mood.pop(speaker, None)
    elif speaker in _mood:
        cue, at, then = _mood[speaker]
        if now - at > SAME_REPLY_S or then != yours:
            _mood.pop(speaker, None)
            cue = ""
        strength = CARRY
    if not cue:
        return 1.0, 0.0
    tempo, db = MOODS[cue]
    return 1.0 + (tempo - 1.0) * strength, db * strength


class Shaper:
    """Tempo and loudness for 16-bit mono sound as it comes in: feed(bytes) -> bytes, flush() -> the rest."""

    def __init__(self, rate: int, tempo: float = 1.0, db: float = 0.0) -> None:
        self.tempo, self.gain = float(tempo), 10.0 ** (db / 20.0)
        self.half = int(rate * 0.020)                  # half a window; one of these is written per step
        self.seek = int(rate * 0.008)                  # how far it may look for the spot that fits
        self.step = max(1, rate // 11025)              # the search listens to a thinner copy
        self.fade = 0.5 - 0.5 * np.cos(np.pi * (np.arange(self.half) + 0.5) / self.half)
        self.buf = np.zeros(0, np.float32)             # what hasn't been used yet
        self.at = 0.0                                  # where the next window is wanted, in buf
        self.tail: Optional[Any] = None                # the falling half of the last window
        self.odd = b""

    def _out(self, x) -> bytes:
        y = x * self.gain
        if self.gain > 1.0:                            # louder never clips: the top is rounded off
            over = np.abs(y) > 26000.0
            y = np.where(over, np.sign(y) * (26000.0 + 6000.0 * np.tanh((np.abs(y) - 26000.0) / 6000.0)), y)
        return np.clip(y, -32768, 32767).astype("<i2").tobytes()

    def feed(self, data: bytes) -> bytes:
        data = self.odd + data
        keep = len(data) - len(data) % 2
        self.odd, data = data[keep:], data[:keep]
        x = np.frombuffer(data, "<i2").astype(np.float32)
        if abs(self.tempo - 1.0) < 0.004:
            return self._out(x) if x.size else b""
        self.buf = np.concatenate([self.buf, x])
        out, h = [], self.half
        while int(self.at) + self.seek + 2 * h <= self.buf.size:
            want = int(self.at)
            if self.tail is None:
                best = want
                out.append(self.buf[best:best + h])
            else:
                lo = max(0, want - self.seek)
                best = lo + self._fit(self.buf[lo:want + self.seek + h])
                out.append(self.tail * (1.0 - self.fade) + self.buf[best:best + h] * self.fade)
            self.tail = self.buf[best + h:best + 2 * h].copy()
            self.at = want + (self.at - want) + h * self.tempo
        drop = max(0, int(self.at) - self.seek)
        if drop:
            self.buf, self.at = self.buf[drop:], self.at - drop
        return self._out(np.concatenate(out)) if out else b""

    def _fit(self, region) -> int:
        """Where in `region` the sound goes on best from the last window."""
        thin, ref = region[::self.step], self.tail[::self.step]
        n = ref.size
        score = np.correlate(thin, ref, "valid")
        power = np.cumsum(np.concatenate([[0.0], thin.astype(np.float64) ** 2]))
        score = score / np.sqrt(np.maximum(power[n:n + score.size] - power[:score.size], 1.0))
        return min(int(np.argmax(score)) * self.step, region.size - self.half)

    def flush(self) -> bytes:
        if abs(self.tempo - 1.0) < 0.004 or not self.buf.size:
            return b""
        if self.tail is None:
            rest = self.buf
        else:                                          # the end is played as it is, joined where it fits
            h, want = self.half, int(self.at)
            rest = self.buf[want:]
            if rest.size < h:
                rest = self.tail
            else:
                rest = np.concatenate([self.tail * (1.0 - self.fade) + rest[:h] * self.fade, rest[h:]])
        self.buf = np.zeros(0, np.float32)
        return self._out(rest)


def shape_wav(data: bytes, tempo: float, db: float) -> bytes:
    """The same for a whole WAV clip (Discord, and voices that don't stream). Anything but 16-bit mono comes back untouched."""
    if (abs(tempo - 1.0) < 0.004 and abs(db) < 0.05) or np is None:
        return data
    import io
    import wave
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1:
                return data
            rate, pcm = w.getframerate(), w.readframes(w.getnframes())
        s = Shaper(rate, tempo, db)
        pcm = s.feed(pcm) + s.flush()
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm)
        return out.getvalue()
    except Exception:
        return data
