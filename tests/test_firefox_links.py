"""YouTube and Twitch pages open in your own Firefox (modules/firefox_links.py); no real Firefox is started here."""
import pytest

from modules import firefox_links as fl


@pytest.fixture
def started(monkeypatch):
    calls = []
    monkeypatch.setattr(fl, "find", lambda: "firefox.exe")
    monkeypatch.setattr(fl.subprocess, "Popen", lambda cmd, **k: calls.append(cmd))
    return calls


def test_opens_a_tab_in_the_firefox_you_use(started):
    assert fl.open_url("https://www.youtube.com/watch?v=M7lc1UVf-VE") and fl.open_url("https://www.twitch.tv/activate?device-code=AB")
    assert started[0] == ["firefox.exe", "-new-tab", "https://www.youtube.com/watch?v=M7lc1UVf-VE"]      # no profile of its own


def test_only_youtube_twitch_and_a_sign_in_lumi_made(started):
    google = "https://accounts.google.com/o/oauth2/auth?x=1"
    for url in (google, "http://www.youtube.com/", "https://www.youtube.com.evil.example/", "https://evil.example/", "file:///C:/x",
                "https://www.youtube.com@evil.example/", "-profile", "https://www.twitch.tv/a b", 'https://www.twitch.tv/"x', None):
        assert not fl.open_url(url)
    assert not started and fl.open_url(google, sign_in=True)
    assert not fl.open_url("https://www.youtube.com/", sign_in=True)


def test_without_firefox_the_page_opens_it(monkeypatch):
    monkeypatch.setenv("LUMI_LINKS_FIREFOX", "0")
    assert fl.find() is None and not fl.open_url("https://www.youtube.com/")
