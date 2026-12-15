"""Two VTube Studio avatars (Milestone 2): Lumi's instance on 8001 and Lux's on
8002, each with its own plugin name, token file and connection state; each line
moves the avatar of the sister who says it. No VTube Studio is contacted."""
import os
from types import SimpleNamespace

import pytest

import constants
from modules import vtubeStudio as V


def _signals():
    return SimpleNamespace(terminate=False, AI_speaking=False, AI_thinking=False, history=[])


@pytest.fixture
def pair():
    s = _signals()
    lumi = V.VtubeStudio(s, enabled=True)
    lux = V.VtubeStudio(s, enabled=True, persona="lux")
    yield s, lumi, lux
    V._LIVE.clear()


def test_each_avatar_has_its_own_port_plugin_and_token(pair):
    _s, lumi, lux = pair
    assert (lumi.vts.port, lux.vts.port) == (8001, 8002)
    assert (lumi.vts.plugin_name, lux.vts.plugin_name) == ("Lumi VTS Plugin", "Lux VTS Plugin")
    assert lumi.vts.token_path == V._VTS_TOKEN_PATH                      # Lumi keeps her approval
    assert lux.vts.token_path == os.path.join(constants.DATA_ROOT, "vts_lux_token.txt")
    assert lux.vts.token_path != lumi.vts.token_path
    assert (lumi.label, lux.label) == ("VTube Studio", "VTube Studio (Lux)")


def test_config_comes_from_constants(monkeypatch):
    monkeypatch.setattr(constants, "VTS_AVATARS",
                        {"lux": {"port": 8010, "plugin": "Lux Test", "token": "lux_test.txt"}}, raising=False)
    cfg = V.avatar_config("lux")
    assert cfg["port"] == 8010 and cfg["plugin"] == "Lux Test" and cfg["token"] == "lux_test.txt"
    assert V.avatar_config("lumi")["port"] == 8001                       # defaults fill the rest


def test_lux_avatar_can_be_switched_off(monkeypatch):
    assert V.avatar_enabled("lux") is True
    monkeypatch.setenv("LUMI_VTS_LUX", "0")
    assert V.avatar_enabled("lux") is False and V.avatar_enabled("lumi") is True


def test_lux_connection_state_never_touches_lumis(pair):
    s, lumi, lux = pair
    sent = []
    s.broadcast_event = lambda ev, payload: sent.append((ev, payload))
    lux.signals.vts_state, lux.signals.vts_detail, lux.signals.vts_ready = "error", "VTube Studio is closed", False
    lux._announce_status()
    assert s.vts_lux_state == "error" and not hasattr(s, "vts_state")
    assert sent == [("vts_lux_status", {"state": "error", "detail": "VTube Studio is closed",
                                        "connected": False, "persona": "lux"})]
    lumi.signals.vts_state, lumi.signals.vts_detail, lumi.signals.vts_ready = "ready", "", True
    lumi._announce_status()
    assert sent[-1] == ("vts_status", {"state": "ready", "detail": "", "connected": True})  # unchanged shape
    assert s.vts_lux_state == "error"


def test_lux_skipped_says_so_under_her_own_name():
    s = _signals()
    V.VtubeStudio(s, enabled=False, persona="lux")
    assert s.vts_lux_state == "skipped" and not hasattr(s, "vts_state")
    V._LIVE.clear()


def test_each_line_goes_to_the_speakers_avatar(pair):
    _s, lumi, lux = pair
    mods = [lumi, lux]
    assert V.pick(mods, "lumi") is lumi
    assert V.pick(mods, "shadow") is lux and V.pick(mods, "lux") is lux
    assert V.pick(mods, "my-persona") is lumi                            # your personas use Lumi's
    lux.enabled = False                                                  # Lux's VTube Studio isn't running
    assert V.pick(mods, "shadow") is lumi
    assert V.pick([], "lumi") is None


def test_talking_motion_follows_who_is_speaking(pair):
    s, lumi, lux = pair
    assert not lumi._my_line_playing() and not lux._my_line_playing()   # nobody speaking: both idle
    s.AI_speaking, s.speaking_as = True, "shadow"
    assert lux._my_line_playing() and not lumi._my_line_playing()       # Lumi idles while Lux talks
    s.speaking_as = "lumi"
    assert lumi._my_line_playing() and not lux._my_line_playing()
    s.speaking_as = "shadow"
    lux.enabled = False                                                  # one avatar: Lumi's moves for Lux
    assert lumi._my_line_playing()


def test_tts_finds_the_speakers_avatar(pair):
    from modules import tts as tts_mod
    _s, lumi, lux = pair
    t = tts_mod.TTS.__new__(tts_mod.TTS)
    t.modules = [lumi, lux]
    t._speaking_as = "shadow"
    assert t._find_vts() is lux
    t._speaking_as = "lumi"
    assert t._find_vts() is lumi


def test_main_starts_both_and_lite_mode_stops_both():
    src = open(os.path.join(os.path.dirname(V.__file__), "..", "main.py"), encoding="utf-8").read()
    assert "VtubeStudio(signals, enabled=not _lite)" in src
    assert 'VtubeStudio(signals, enabled=not _lite and avatar_enabled("lux"), persona="lux")' in src


def test_module_map_keeps_lumi_under_the_old_name(pair):
    import main
    _s, lumi, lux = pair
    mapping = main._build_module_map([lumi, lux])
    assert mapping["vtube_studio"] is lumi and mapping["vtube_studio_lux"] is lux


def test_tts_tells_the_avatars_who_is_speaking(monkeypatch):
    from modules import shadow, tts as tts_mod
    monkeypatch.setattr(shadow, "active", lambda: False)
    t = tts_mod.TTS.__new__(tts_mod.TTS)
    t.signals = _signals()
    t._pet_speaker(shadow.voice_line("as if.", "ref", "shadow"))
    assert t.signals.speaking_as == "shadow"
    t._pet_speaker("Hello.")
    assert t.signals.speaking_as == "lumi"
