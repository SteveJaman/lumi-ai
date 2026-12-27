"""PC + Discord mode: no echo while you're in Lumi's voice channel."""

import queue
import types

import main
from modules import audio_route
from modules import tts as tts_mod
from modules.mic_input import MicInput
from modules.tts import TTS


def _signals(owner="42", roster_ids=(), active=True, mode="both"):
    vc = {"active": active, "roster": [{"id": str(i), "display_name": "x", "is_bot": False} for i in roster_ids]}
    return types.SimpleNamespace(discord_owner_id=owner, voice_context=vc, audio_mode=mode)


def test_route_narrows_to_discord_only_while_you_are_in_her_vc():
    assert audio_route.speech_route("both", _signals(roster_ids=[42, 7])) == "discord"
    assert audio_route.speech_route("both", _signals(roster_ids=[7])) == "both"          # friends only
    assert audio_route.speech_route("both", _signals(roster_ids=[42], active=False)) == "both"
    assert audio_route.speech_route("both", _signals(owner="", roster_ids=[42])) == "both"
    assert audio_route.speech_route("local", _signals(roster_ids=[42])) == "local"
    assert audio_route.speech_route("discord", _signals(roster_ids=[])) == "discord"
    assert audio_route.speech_route("both", types.SimpleNamespace()) == "both"


def test_pc_mic_pauses_only_in_both_mode_with_you_in_vc():
    assert audio_route.pc_mic_paused(_signals(roster_ids=[42]))
    assert not audio_route.pc_mic_paused(_signals(roster_ids=[7]))
    assert not audio_route.pc_mic_paused(_signals(roster_ids=[42], mode="local"))

    mic = MicInput.__new__(MicInput)
    mic.signals, mic.is_listening = _signals(roster_ids=[42]), True
    assert not mic._hearing()
    mic.signals.voice_context = {"active": False}
    assert mic._hearing()
    mic.is_listening = False
    assert not mic._hearing()


class _Discord:
    def __init__(self):
        self.clips = []

    def play_audio_in_voice(self, audio):
        self.clips.append(audio)


_Discord.__name__ = "DiscordClient"


def _tts(monkeypatch, signals):
    monkeypatch.setattr(tts_mod, "HAS_PYAUDIO", False)
    played = []

    def _play():
        played.append(1)
        return types.SimpleNamespace(wait_done=lambda: None, is_playing=lambda: False, stop=lambda: None)

    class _Wave:
        @staticmethod
        def from_wave_file(_f):
            return types.SimpleNamespace(play=_play)

    monkeypatch.setattr(tts_mod, "sa", types.SimpleNamespace(WaveObject=_Wave), raising=False)
    signals.__dict__.update(tts_queue=queue.Queue(), history=[], AI_speaking=False, AI_thinking=False,
                            sio_queue=queue.Queue(), terminate=False, last_message_time=0, speech_epoch=0)
    t = TTS.__new__(TTS)
    t.signals, t.enabled, t.audio_mode = signals, True, "both"
    t.is_playing, t._current_sa_obj, t._fetching = False, None, False
    t.audio_queue = queue.Queue()
    t.subtitles = types.SimpleNamespace(show=lambda *a: None, clear=lambda: None)
    t._find_vts = lambda: None
    d = _Discord()
    t.modules = [d]
    signals.tts_instance = t
    return t, d, played


def test_her_voice_goes_to_discord_only_while_you_are_there(monkeypatch):
    t, d, played = _tts(monkeypatch, _signals(roster_ids=[42]))
    t.play_audio("hi there", b"RIFF")
    assert d.clips == [b"RIFF"] and played == []          # no PC copy: no echo


def test_without_you_in_vc_she_plays_in_both_places(monkeypatch):
    from modules import company
    s = _signals(roster_ids=[7])
    t, d, played = _tts(monkeypatch, s)
    company.say_there(s, "hi there")               # said to the people in the channel
    t.play_audio("hi there", b"RIFF")
    assert d.clips == [b"RIFF"] and played == [1]
    t.play_audio("your appointment is at three", b"RIFF")      # not said to them: only on this PC
    assert d.clips == [b"RIFF"] and played == [1, 1]


def test_python_main_py_defaults_to_pc_and_discord(monkeypatch):
    monkeypatch.setattr(main.sys, "argv", ["main.py"])
    monkeypatch.delenv("LUMI_AUDIO_MODE", raising=False)
    monkeypatch.setattr("builtins.input", lambda *_: (_ for _ in ()).throw(AssertionError("asked")))
    assert main.choose_audio_mode() == "both"
    assert main.wants_audio_menu(["--audio", "ask"]) and main.wants_audio_menu(["--audio=ASK"])
    assert not main.wants_audio_menu(["--audio", "local"])
