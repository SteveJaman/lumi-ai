"""Play with Spotify closed: modules/spotify.py opens the app itself and plays there,
instead of handing "No Spotify device is open" to the model."""

import pytest

from modules import spotify as sp


@pytest.fixture
def closed_spotify(monkeypatch):
    state = {"launched": 0, "devices": [], "sleeps": [], "calls": []}

    def start():
        state["launched"] += 1
        state["devices"] = [{"id": "pc", "type": "Computer"}]
        return True

    def fn(dev):
        state["calls"].append(dev)
        if dev is None:
            raise sp.SpotifyError("NO_ACTIVE_DEVICE")
        return "played"

    monkeypatch.setattr(sp, "start_spotify", start)
    monkeypatch.setattr(sp, "_devices", lambda: list(state["devices"]))
    monkeypatch.setattr(sp.time, "sleep", lambda s: state["sleeps"].append(s))
    return state, fn


def test_play_opens_spotify_and_plays_there(closed_spotify):
    state, fn = closed_spotify
    assert sp._with_device(fn, launch=True) == "played"
    assert state["launched"] == 1
    assert state["sleeps"][0] == sp.LAUNCH_WAIT_S            # waits for it to boot
    assert state["calls"] == [None, "pc"]                    # retried on the new device


def test_other_commands_never_open_it(closed_spotify):
    state, fn = closed_spotify
    with pytest.raises(sp.SpotifyError, match="Open Spotify"):
        sp._with_device(fn)
    assert state["launched"] == 0


def test_error_only_when_the_app_cannot_open(closed_spotify, monkeypatch):
    state, fn = closed_spotify
    monkeypatch.setattr(sp, "start_spotify", lambda: False)
    with pytest.raises(sp.SpotifyError, match="couldn't open the Spotify app"):
        sp._with_device(fn, launch=True)


def test_error_when_it_opens_but_never_comes_online(closed_spotify, monkeypatch):
    state, fn = closed_spotify
    monkeypatch.setattr(sp, "start_spotify", lambda: True)          # opens, no device appears
    t = [0.0]
    monkeypatch.setattr(sp.time, "monotonic", lambda: t[0])
    monkeypatch.setattr(sp.time, "sleep", lambda s: t.__setitem__(0, t[0] + s))
    with pytest.raises(sp.SpotifyError, match="didn't come online"):
        sp._with_device(fn, launch=True)
    assert t[0] <= sp.LAUNCH_WAIT_S + sp.LAUNCH_TIMEOUT_S + 1


def test_play_commands_ask_to_launch(monkeypatch):
    seen = {}
    monkeypatch.setattr(sp, "_with_device", lambda fn, **kw: seen.update(kw))
    sp.play_uris(["spotify:track:x"])
    assert seen.get("launch") is True
    seen.clear()
    sp.control("play")
    assert seen.get("launch") is True
    seen.clear()
    sp.control("pause")
    assert not seen.get("launch")
