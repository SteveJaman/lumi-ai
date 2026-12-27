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


# ── v1.10.5: duets, a harmony, the singer's louds and softs, stems ──
def test_ways_are_read_and_a_file_is_never_one(tmp_path):
    assert singing.ways_in("duet stems C:/My songs/a b.mp3") == (["duet", "stems"], "C:/My songs/a b.mp3")
    assert singing.ways_in("C:/duet harmony.mp3") == ([], "C:/duet harmony.mp3")


def test_a_duet_needs_lux_to_have_a_voice_and_passes_it_on(env, monkeypatch):
    tmp, song = env
    monkeypatch.setitem(singing._worker, "t", types.SimpleNamespace(is_alive=lambda: True))      # nothing runs by itself
    monkeypatch.setattr(singing, "_queue", singing.queue.Queue())
    with pytest.raises(ValueError, match="Lux needs a voice sample"):
        singing.add(str(song), ways=["duet"])
    Path(singing.voice_path("lux")).write_bytes(b"v")
    singing.add(str(song), ways=["stems", "duet"])
    j = singing._jobs[-1]
    assert j["ways"] == ["duet", "stems"]
    popen, seen = fake_popen(["STAGE: done"])

    def with_stems(cmd, **k):
        d = Path(cmd[cmd.index("--stems") + 1])
        d.mkdir()
        (d / "voice 1.wav").write_bytes(b"w")
        return popen(cmd, **k)
    singing.convert(j, popen=with_stems)
    assert seen["cmd"][seen["cmd"].index("--voice2") + 1] == singing.voice_path("lux") and "--harmony" not in seen["cmd"]
    assert (tmp / "songs" / "My Song (Lumi voice) stems" / "voice 1.wav").exists()


def test_who_sings_what():
    lines = [(1, 2, "a b"), (3, 4, "c d"), (5, 6, "Here we go"), (7, 8, "e"), (9, 10, "f"), (11, 12, "here we go!")]
    one, two, both = sing_convert.parts(lines, 14)
    assert len(one) == len(two) == len(both) == 2 and both[0][0] == pytest.approx(4.95) and both[1][1] == 14
    whole = sorted(one + two + both)
    assert whole[0][0] == 0 and all(a[1] == pytest.approx(b[0]) for a, b in zip(whole, whole[1:]))      # nobody's breath is cut


def test_the_harmony_stays_in_the_key():
    assert [sing_convert.third_above(60 + d, 0, "major") for d in (0, 2, 4, 5, 7, 9, 11)] == [4, 3, 3, 4, 4, 3, 3]
    assert [sing_convert.third_above(57 + d, 9, "minor") for d in (0, 2, 3, 5, 7, 8, 10)] == [3, 3, 4, 3, 3, 4, 4]
    assert sing_convert.key_of([5, .2, 3, .2, 4, 3, .2, 5, .2, 3, .2, 2]) == (0, "major")
    np = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    f0 = np.array([261.6] * 40 + [293.7] * 40 + [329.6] * 3 + [349.2] * 40)          # C, D, a slide over E, F
    assert [t for _, t in sing_convert.third_plan(f0, f0 > 0, 0.016, 0, "major")] == [4, 3, 4]


def test_the_new_voice_gets_loud_and_soft_where_the_singer_did():
    np = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    t = np.arange(44100 * 6) / 44100
    singer = (np.sin(2 * np.pi * 300 * t) * np.where(t < 3, .25, .5)).astype("f")
    flat = (np.sin(2 * np.pi * 300 * t) * .3).astype("f")
    out = sing_convert.follow(flat, singer)
    level = lambda x, a: float(np.sqrt(np.mean(x[a * 44100:(a + 1) * 44100] ** 2)))      # noqa: E731
    assert level(out, 1) / level(out, 4) == pytest.approx(0.5, abs=0.06)
    assert np.abs(sing_convert.follow(flat, singer * 0)).max() < 1e-3                     # silence stays silent


def test_you_can_say_where_the_harmony_sings():
    assert sing_convert.stretches("28.9-48, 60-72") == [(28.9, 48.0), (60.0, 72.0)] and sing_convert.stretches("") == []
    for bad in ("48-20", "abc", "5"):
        with pytest.raises(ValueError):
            sing_convert.stretches(bad)
