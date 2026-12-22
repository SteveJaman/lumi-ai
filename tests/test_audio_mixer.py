"""The mic switch and the sound mixer (modules/audio_mixer.py)."""
import json
import struct
from types import SimpleNamespace

import pytest

from modules import audio_mixer as M


@pytest.fixture
def mixer(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_AUDIO_MIXER", "1")
    monkeypatch.setattr(M, "PATH", str(tmp_path / "audio_mixer.json"))
    monkeypatch.setattr(M, "_levels", None)
    monkeypatch.setattr(M, "_listeners", [])
    monkeypatch.setattr(M, "_sessions", lambda: [])
    return tmp_path / "audio_mixer.json"


def pcm(*v):
    return struct.pack(f"<{len(v)}h", *v)


def test_levels_scale_the_right_voice_and_are_kept(mixer, monkeypatch):
    chunk = pcm(1000, -1000, 32767)
    assert M.scale(chunk, "lumi") is chunk
    M.set_channel("lux", volume=50)
    assert struct.unpack("<3h", M.scale(chunk, "lux")) == (500, -500, 16383)
    assert M.scale(chunk, "lumi") is chunk
    M.set_channel("songs", muted=True)
    assert M.scale(chunk, "songs") == bytes(6)
    monkeypatch.setattr(M, "_levels", None)                       # a restart
    assert M.gain("lux") == 0.5 and M.gain("songs") == 0.0
    assert json.loads(mixer.read_text())["lux"] == {"volume": 50, "muted": False}
    assert (M.channel_of("♪ A song", "shadow"), M.channel_of("hi", "shadow"), M.channel_of("hi", "nova")) \
        == ("songs", "lux", "lumi")
    monkeypatch.setenv("LUMI_AUDIO_MIXER", "0")
    assert M.gain("songs") == 1.0


def test_bad_values_and_a_broken_file(mixer, monkeypatch):
    for bad in ("loud", True, float("nan"), [1]):
        with pytest.raises(ValueError):
            M.set_channel("lumi", volume=bad)
    with pytest.raises(ValueError):
        M.set_channel("nobody", volume=10)
    M.set_channel("lumi", volume=900)
    assert M.gain("lumi") == 1.0
    mixer.write_text('{"lumi": {"volume": "x"}, "lux": 3}')
    monkeypatch.setattr(M, "_levels", None)
    assert M.gain("lumi") == 1.0 and M.gain("lux") == 1.0


def _mic():
    from modules.mic_input import MicInput
    mic = MicInput.__new__(MicInput)
    mic.enabled, mic.is_listening = True, True
    sig = SimpleNamespace(mic_input=mic, mic_ready=True, call_active=False, call_muted=False, mic_muted=False)
    mic.signals = sig
    return mic, sig


def test_the_button_is_the_hotkeys_switch(mixer, monkeypatch):
    import threading
    from modules import mic_input
    monkeypatch.setattr(mic_input, "hub_emit", lambda *a, **k: None)
    mic, sig = _mic()
    mic._toggle_lock, mic._last_toggle_time, mic._toggle_cooldown = threading.Lock(), 0.0, 0.4
    seen = []
    M.on_change(lambda s: seen.append(s["muted"]))
    M.act(sig, {"target": "mic", "muted": True})
    assert not mic.is_listening and sig.mic_muted and not mic._hearing()
    assert mic._deliver("cut off by the mute") is False
    mic.toggle_mic()                                              # the hotkey turns it back on
    assert mic.is_listening and not sig.mic_muted and seen == [True, False]


def test_in_a_call_it_is_the_calls_mute(mixer, monkeypatch):
    from modules import call_mode
    mic, sig = _mic()
    sig.call_active = True
    muted = []
    monkeypatch.setattr(call_mode, "SESSION", SimpleNamespace(set_muted=muted.append))
    M.act(sig, {"target": "mic", "muted": True})
    assert muted == [True] and mic.is_listening                   # hang-up still restores the mic itself


def _session(name, vol=1.0):
    s = SimpleNamespace(vol=vol, mute=0)
    s.Process = SimpleNamespace(name=lambda: name, pid=1)
    s.SimpleAudioVolume = SimpleNamespace(
        GetMasterVolume=lambda: s.vol, GetMute=lambda: s.mute,
        SetMasterVolume=lambda v, _: setattr(s, "vol", v), SetMute=lambda v, _: setattr(s, "mute", v))
    return s


def test_other_apps_only_move_when_you_say_so(mixer, monkeypatch):
    fox, fox2, steam = _session("firefox.exe", 0.4), _session("firefox.exe", 0.6), _session("steam.exe")
    monkeypatch.setattr(M, "_sessions", lambda: [steam, fox, fox2])
    assert M.apps() == [{"id": "firefox.exe", "name": "Firefox", "volume": 60, "muted": False},
                        {"id": "steam.exe", "name": "Steam", "volume": 100, "muted": False}]
    M.act(SimpleNamespace(), {"target": "app", "id": "firefox.exe", "volume": 25})
    assert fox.vol == fox2.vol == 0.25 and steam.vol == 1.0 and not fox.mute
    M.act(SimpleNamespace(), {"target": "app", "id": "steam.exe", "muted": True})
    assert steam.mute == 1 and steam.vol == 1.0
    with pytest.raises(ValueError, match="any more"):
        M.set_app("gone.exe", volume=5)


def test_routes_are_for_this_pc(mixer, live_lumi):
    from modules import socketIO
    assert not any(path.startswith("/api/audio") for _, path in socketIO._REMOTE_API_ALLOW)

    async def scenario(live):
        assert (await live.local.get("/api/audio")).status == 401
        csrf = await live.register()
        got = await (await live.local.get("/api/audio")).json()
        assert [c["name"] for c in got["channels"]] == ["Lumi", "Lux", "Songs"] and got["apps"] == []
        hdr = {"Origin": "http://127.0.0.1:5000"}
        body = {"target": "channel", "id": "lux", "volume": 30}
        assert (await live.local.post("/api/audio", json=body, headers=hdr)).status == 403    # no CSRF token
        hdr["X-CSRF-Token"] = csrf
        assert (await live.local.post("/api/audio", json=body, headers=hdr)).status == 200
        assert M.gain("lux") == 0.3
        for bad in ({"target": "x"}, {"target": "mic"}, {"target": "channel", "id": "lux", "muted": "no"}):
            assert (await live.local.post("/api/audio", json=bad, headers=hdr)).status == 400
    live_lumi(scenario)


def test_the_island_button(mixer, monkeypatch):
    import asyncio
    from modules import shadow
    mic, sig = _mic()
    handlers, sent, pushed = {}, [], []

    async def send(ws, payload):
        sent.append(payload)
    M.install_island(sig, handlers.__setitem__, send, pushed.append)
    call = lambda name, **d: asyncio.run(handlers[name]("ws", {"id": 1, **d}))
    call("mic_get")
    assert sent[-1]["available"] and sent[-1]["muted"] is False
    call("mic_set", muted=True)
    assert not mic.is_listening and sent[-1]["muted"] is True and "error" not in sent[-1]
    assert pushed == [{"type": "mic_state", **M.mic_state(sig)}]
    call("mic_set", muted="yes")
    assert sent[-1]["error"]
    monkeypatch.setattr(shadow, "_is_remote", lambda ws: True)       # another device's island
    call("mic_get")
    assert sent[-1]["available"] is False
    call("mic_set", muted=False)
    assert "this PC" in sent[-1]["error"] and not mic.is_listening
