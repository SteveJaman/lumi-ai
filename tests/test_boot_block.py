"""The wake-up screen ends by itself: every part says ready, skipped or failed, also when it isn't coming."""

from types import SimpleNamespace as NS

from modules import mic_input, tts
from modules.socketIO import _boot_block


def _up(**kw):
    return NS(**{**dict(memory_ready=True, mic_ready=True, tts_ready=True, self_model_ready=True, vts_state="ready"), **kw})


def test_everything_ready_is_complete_and_something_still_starting_is_not():
    assert _boot_block(_up())["complete"]
    assert not _boot_block(_up(mic_ready=None))["complete"]


def test_a_mic_that_is_off_is_skipped_with_the_reason():
    boot = _boot_block(_up(mic_ready=None, mic_off="she listens in Discord"))
    assert boot["mic"] == {"state": "skipped", "detail": "she listens in Discord"} and boot["complete"]


def test_a_missing_voice_key_is_reported_not_waited_for(monkeypatch):
    monkeypatch.setattr(tts, "FISH_API_KEY", "")
    monkeypatch.setattr(tts, "VOICE_ENGINE", "fish")
    voice = tts.TTS.__new__(tts.TTS)
    voice.signals = _up(tts_ready=None)
    voice.init_engine()
    boot = _boot_block(voice.signals)
    assert boot["tts"] == {"state": "error", "detail": "no Fish Audio key yet"} and boot["complete"]


def test_the_lite_voice_needs_no_key(monkeypatch):
    monkeypatch.setattr(tts, "FISH_API_KEY", "")
    monkeypatch.setattr(tts, "VOICE_ENGINE", "piper")
    voice = tts.TTS.__new__(tts.TTS)
    voice.signals = _up(tts_ready=None)
    voice.init_engine()
    assert voice.signals.tts_ready is True


def test_the_mic_is_the_systems_default_unless_you_name_one(monkeypatch):
    found = [{"index": 0, "name": "Speakers", "maxInputChannels": 0}, {"index": 4, "name": "USB Audio Mic", "maxInputChannels": 2}]
    monkeypatch.delenv("LUMI_MIC_DEVICE", raising=False)
    assert mic_input.mic_device(found) is None
    for wanted, number in (("usb audio", 4), ("2", 2), ("speakers", None)):
        monkeypatch.setenv("LUMI_MIC_DEVICE", wanted)
        assert mic_input.mic_device(found) == number
