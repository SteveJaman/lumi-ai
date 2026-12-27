"""Which sound the subtitles listen to (modules/app_audio.py). No sound device is opened."""
import pytest

from modules import app_audio as A


class Fake:
    def __init__(self, *a, **k):
        self.a, self.k = a, k


def test_lumis_own_voice_is_left_out_unless_you_want_it(monkeypatch):
    monkeypatch.setattr(A, "ProcessLoopback", Fake)
    monkeypatch.setattr(A, "SpeakerLoopback", lambda: "speakers")
    got = A.open_source()
    assert got.a == (A.os.getpid(),) and got.k == {"exclude": True}
    assert A.open_source(own_voice=True) == "speakers"


def test_an_older_windows_falls_back_to_the_speakers(monkeypatch):
    def broken(*a, **k):
        raise OSError("not here")
    monkeypatch.setattr(A, "ProcessLoopback", broken)
    monkeypatch.setattr(A, "SpeakerLoopback", lambda: "speakers")
    assert A.open_source() == "speakers"


def test_one_program_only_and_never_another_by_mistake(monkeypatch):
    monkeypatch.setattr(A, "ProcessLoopback", Fake)
    monkeypatch.setattr(A, "_sessions", lambda: [("firefox.exe", 7, False), ("firefox.exe", 9, True), ("Discord.exe", 5, True)])
    got = A.open_source("Firefox.exe")
    assert got.a == (9,) and got.k == {"exclude": False}          # the one that is playing
    with pytest.raises(A.NoLoopback):
        A.open_source("vlc.exe")
    assert A.programs() == ["Discord.exe", "firefox.exe"]
