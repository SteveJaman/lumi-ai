"""Fixes from the v1.3.0 audit: emotion-tag stripping keeps code and links, live-browser input
is validated, her echo can't hang up a call, and the Island learns your persona's face."""
from types import SimpleNamespace

import pytest

from modules import emotion_tags


@pytest.mark.parametrize("text, want", [
    ("use arr[0] here", "use arr[0] here"),
    ("see [docs](http://x) now", "see [docs](http://x) now"),
    ("x[i] and list[str]", "x[i] and list[str]"),
    ("[sighing] fine", "[sighing] fine"),
    ("[Happy] yes", "[Happy] yes"),
    ("ok [glancing] sure", "ok  sure"),
    ("a list [a, b] stays", "a list [a, b] stays"),
])
def test_only_invented_tags_are_stripped(text, want):
    assert emotion_tags.strip_non_canonical(text) == want


def test_live_browser_input_rejects_bad_numbers():
    from modules import lumi_browser as L
    assert L._int_arg({"x": "12.7"}, "x") == 12
    assert L._int_arg({}, "x") == 0
    for bad in ("abc", float("nan"), float("inf"), [1]):
        with pytest.raises(L.BrowserError):
            L._int_arg({"x": bad}, "x")


def test_her_echo_is_checked_before_the_hang_up_phrase(monkeypatch):
    from modules import call_mode, duplex
    from modules.mic_input import MicInput
    mic = MicInput.__new__(MicInput)
    tts = SimpleNamespace(recent_spoken=["okay, I'll hang up"], playback_level=None)
    mic.signals = SimpleNamespace(tts_instance=tts, AI_speaking=True, AI_thinking=False)
    mic.barge = None
    hung = []
    monkeypatch.setattr(call_mode, "hang_up_phrase", lambda text, signals: hung.append(text) or True)
    monkeypatch.setattr(duplex, "is_echo", lambda text, recent: True)
    assert mic._screen_transcript("hang up") is True
    assert hung == []                                     # dropped as echo; the call goes on


def test_island_gets_your_personas_name_and_colour(monkeypatch):
    from modules import island_bridge, personas
    monkeypatch.setattr(personas, "get", lambda pid: {"id": pid, "name": "Mira", "color": "#a1b2c3"}
                        if pid == "p_mira" else None)
    out = island_bridge.shape(3, {"role": "assistant", "content": "hi", "speaker": "p_mira"})
    assert out["speaker"] == "p_mira" and out["speaker_name"] == "Mira" and out["speaker_color"] == "#a1b2c3"
    gone = island_bridge.shape(4, {"role": "assistant", "content": "hi", "speaker": "p_deleted"})
    assert "speaker" not in gone                          # drawn as Lumi, as before
    lux = island_bridge.shape(5, {"role": "assistant", "content": "hi", "speaker": "shadow"})
    assert lux["speaker"] == "shadow" and "speaker_name" not in lux
