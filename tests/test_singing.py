"""Singing (modules/singing.py): a voice sample plus a song becomes a karaoke track in that voice."""

import io
import os
import sys
import types
import wave
from pathlib import Path

import pytest

from modules import gaming_mode, karaoke, singing

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import sing_convert  # noqa: E402


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_SINGING_DIR", str(tmp_path / "sing"))
    monkeypatch.setenv("LUMI_SONGS_DIR", str(tmp_path / "songs"))
    monkeypatch.setattr(singing, "installed", lambda: True)
    monkeypatch.setattr(singing, "free_gpu", lambda: None)
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    singing._jobs.clear()
    os.makedirs(tmp_path / "sing" / "voice")
    Path(singing.voice_path()).write_bytes(b"v")
    song = tmp_path / "My Song.mp3"
    song.write_bytes(b"x")
    yield tmp_path, song
    singing._jobs.clear()


def job(song, title="My Song"):
    return {"title": title, "source": str(song), "stage": "queued", "message": "", "remove": False}


def fake_popen(lines, code=0, write=True, lyrics=True):
    seen = {}

    def popen(cmd, **kw):
        seen["cmd"] = cmd
        if write:
            Path(cmd[cmd.index("--out-audio") + 1]).write_bytes(b"flac")
            if lyrics and "--out-lrc" in cmd:
                Path(cmd[cmd.index("--out-lrc") + 1]).write_text("[00:01.00]<00:01.00>la\n")
        return types.SimpleNamespace(stdout=io.StringIO("".join(l + "\n" for l in lines)),
                                     wait=lambda: code, kill=lambda: None)
    return popen, seen


def test_convert_saves_the_track_and_lyrics_in_the_karaoke_folder(env):
    tmp, song = env
    popen, seen = fake_popen(["STAGE: separating", "STAGE: converting", "STAGE: done"])
    j = job(song)
    singing.convert(j, popen=popen)
    assert j["stage"] == "done"
    songs = karaoke.list_songs()
    assert [(s["title"], s["lyrics"]) for s in songs] == [("My Song (Lumi voice)", True)]
    assert karaoke.load_lyrics(songs[0]["path"])[0]["words"] == [{"t": 1.0, "w": "la"}]
    assert "--out-lrc" in seen["cmd"]


def test_given_lyrics_beat_transcribed_ones(env):
    tmp, song = env
    (tmp / "My Song.lrc").write_text("[00:02.00]real words\n")
    popen, seen = fake_popen(["STAGE: done"])
    singing.convert(job(song), popen=popen)
    assert "--out-lrc" not in seen["cmd"]
    assert karaoke.load_lyrics(karaoke.list_songs()[0]["path"])[0]["text"] == "real words"


def test_failures_are_explained_and_leave_no_song(env):
    tmp, song = env
    popen, _ = fake_popen(["STAGE: converting", "torch.OutOfMemoryError: CUDA out of memory."], code=1, write=False)
    j = job(song)
    singing.convert(j, popen=popen)
    assert j["stage"] == "failed" and "graphics card" in j["message"]
    assert karaoke.list_songs() == []


def test_gaming_mode_refuses(env, monkeypatch):
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: True)
    j = job(env[1])
    singing.convert(j, popen=lambda *a, **k: pytest.fail("should not run"))
    assert j["stage"] == "failed" and "Gaming Mode" in j["message"]


def test_add_needs_audio_a_voice_and_the_tools(env, monkeypatch):
    tmp, song = env
    (tmp / "notes.txt").write_text("hi")
    for bad in (str(tmp / "notes.txt"), str(tmp / "missing.mp3"), ""):
        with pytest.raises(ValueError):
            singing.add(bad)
    os.remove(singing.voice_path())
    with pytest.raises(ValueError, match="voice sample"):
        singing.add(str(song))
    assert "voice sample" in karaoke.command(f"add {song}", None, [])
    monkeypatch.setattr(singing, "installed", lambda: False)
    with pytest.raises(ValueError, match="aren't installed"):
        singing.add(str(song))


def test_voice_sample_is_trimmed_and_short_ones_refused(env):
    tmp, _ = env
    if not __import__("shutil").which("ffmpeg"):
        pytest.skip("no ffmpeg")

    def tone(name, seconds):
        p = tmp / name
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
            w.writeframes(b"\x01\x00" * int(16000 * seconds))
        return str(p)

    assert "25 seconds" in singing.set_voice(tone("long.wav", 40))
    with pytest.raises(ValueError, match="too short"):
        singing.set_voice(tone("short.wav", 1))


def test_titles_and_octaves():
    assert singing.clean_title('a/b:"c"  (Lumi voice)') == "a b c"
    assert sing_convert.octave_shift(110, 440) == 12          # capped at one octave
    assert sing_convert.octave_shift(220, 250) == 0            # same range: keep the key
    assert sing_convert.octave_shift(440, 220) == -12
    assert sing_convert.stamp(75.5) == "01:15.50"


def test_web_upload_routes(env, live_lumi, monkeypatch):
    import aiohttp
    added = []
    monkeypatch.setattr(singing, "add", lambda p, title="", remove_source=False: added.append((title, p)) or "Learning.")

    async def scenario(live):
        csrf = await live.register()

        def form(name):
            f = aiohttp.FormData()
            f.add_field("file", b"abc", filename=name)
            return f
        hdr = {"Origin": "http://127.0.0.1:5000"}
        r = await live.local.post("/api/stage/song", data=form("a.mp3"), headers=hdr)
        assert r.status == 403
        hdr["X-CSRF-Token"] = csrf
        r = await live.local.post("/api/stage/song", data=form("a.exe"), headers=hdr)
        assert r.status == 400 and not added
        r = await live.local.post("/api/stage/song", data=form("..\\..\\My Tune.mp3"), headers=hdr)
        assert r.status == 200 and added[0][0] == "My Tune"
        assert os.path.dirname(added[0][1]) == singing.inbox()
    live_lumi(scenario)
