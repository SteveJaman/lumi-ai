"""Her mood in tempo and loudness, without touching her pitch (modules/delivery.py)."""

import io
import types
import wave

import numpy as np
import pytest

from modules import delivery as D

RATE = 44100


def _voice(seconds=2.0, f0=210.0):
    """Something like a vowel: a pitch with overtones, louder and softer in turns."""
    t = np.arange(int(RATE * seconds)) / RATE
    x = sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, 6)) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))
    return (x / np.abs(x).max() * 12000).astype("<i2").tobytes()


def _pitch(pcm):
    x = np.frombuffer(pcm, "<i2").astype(float)
    x = x[RATE // 2:RATE // 2 + 8192] * np.hanning(8192)
    return np.argmax(np.abs(np.fft.rfft(x, 65536))[:2000]) * RATE / 65536


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.delenv("LUMI_DELIVERY", raising=False)
    monkeypatch.setattr(D, "_mood", {})


@pytest.mark.parametrize("tempo", [0.94, 0.955, 1.05])
def test_the_tempo_changes_and_the_pitch_does_not(tempo):
    raw = _voice()
    s = D.Shaper(RATE, tempo)
    out = s.feed(raw) + s.flush()
    assert abs(len(out) / len(raw) - 1 / tempo) < 0.01
    assert abs(_pitch(out) - _pitch(raw)) < 2.0


def test_it_comes_out_the_same_however_the_network_cuts_it():
    raw = _voice(1.0)
    whole, bits = D.Shaper(RATE, 0.945, -2), D.Shaper(RATE, 0.945, -2)
    a = whole.feed(raw) + whole.flush()
    b = b"".join(bits.feed(raw[i:i + 1777]) for i in range(0, len(raw), 1777)) + bits.flush()
    assert a == b


def test_louder_never_clips():
    raw = (np.sin(np.arange(RATE) * 0.03) * 32000).astype("<i2").tobytes()
    out = np.frombuffer(D.Shaper(RATE, 1.0, 1.0).feed(raw), "<i2")
    assert np.abs(out.astype(int)).max() <= 32001 and (np.abs(out.astype(int)) == 32767).sum() == 0


def test_a_mood_lasts_for_the_reply_and_no_longer():
    sig = types.SimpleNamespace(last_message_time=5.0)
    full = D.shape_for("[soft tone] I'm sorry.", "lumi", sig, now=100)
    after = D.shape_for("That sounds hard.", "lumi", sig, now=103)
    assert full[0] < after[0] < 1.0 and full[1] < after[1] < 0
    assert D.shape_for("What now?", "shadow", sig, now=103) == (D.own_pace("shadow"), 0.0)      # her sister's mood is her own
    sig.last_message_time = 104.0
    assert D.shape_for("Sure.", "lumi", sig, now=105) == (1.0, 0.0)                # you said something new
    D.shape_for("[sad] Oh.", "lumi", sig, now=110)
    assert D.shape_for("[laughing] No way.", "lumi", sig, now=111) == (1.0, 0.0)


def test_every_mood_is_small_and_off_is_off(monkeypatch):
    assert all(0.93 <= t <= 1.07 and -5.0 <= db <= 1.0 for t, db in D.MOODS.values())
    from modules.emotion_tags import CANONICAL_TAGS
    assert set(D.MOODS) <= CANONICAL_TAGS
    monkeypatch.setenv("LUMI_DELIVERY", "0")
    assert D.shape_for("[sad] Oh.") == (1.0, 0.0)


def test_a_stream_is_shaped_as_it_arrives_and_a_clip_too():
    from modules import tts
    raw = _voice(1.0)
    resp = types.SimpleNamespace(iter_content=lambda n: (raw[i:i + n] for i in range(0, len(raw), n)), close=lambda: None)
    st = tts.StreamingAudio(resp, RATE)
    st.shaper = D.Shaper(RATE, 0.945, -2)
    st.pump()
    assert st.done and st.error is None and abs(len(st.buf) / len(raw) - 1 / 0.945) < 0.02 and len(st.buf) % 2 == 0
    clip = io.BytesIO()
    with wave.open(clip, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE), w.writeframes(raw)
    assert D.shape_wav(clip.getvalue(), 1.0, 0.0) == clip.getvalue()
    with wave.open(io.BytesIO(D.shape_wav(clip.getvalue(), 0.945, -2))) as w:
        assert abs(w.getnframes() * 2 - len(st.buf)) < 4
    assert D.shape_wav(b"not a wav", 0.9, 0) == b"not a wav"


def test_lux_is_a_little_quicker_as_her_file_asks(monkeypatch):
    from modules import prosody
    assert D.own_pace("lumi") == 1.0 and 1.0 < D.own_pace("shadow") <= 1.07
    monkeypatch.setattr(prosody, "profile", lambda pid: prosody.Prosody(1.4, 180, .4))
    assert D.own_pace("shadow") == 1.07
