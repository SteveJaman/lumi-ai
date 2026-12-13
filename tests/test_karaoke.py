"""Karaoke (modules/karaoke.py): lyrics parsing, song lookup, playback via TTS, Island overlay."""

import json
import queue
import threading
import time
import types
from pathlib import Path

import pytest

from modules import karaoke

ROOT = Path(__file__).resolve().parent.parent


def test_parse_lrc_lines_words_offset_and_repeats():
    lrc = """[ti:Build Is Green]
[offset:+500]
[00:01.00]Hello there
[00:05.50]<00:05.50>Build <00:06.00>is <00:06.75>green
[00:10.00][00:20.00]Chorus line
"""
    lines = karaoke.parse_lrc(lrc)
    assert [l["t"] for l in lines] == [0.5, 5.0, 9.5, 19.5]
    assert lines[0] == {"t": 0.5, "text": "Hello there", "words": []}
    assert lines[1]["text"] == "Build is green"
    assert [w["t"] for w in lines[1]["words"]] == [5.0, 5.5, 6.25]
    assert lines[2]["text"] == lines[3]["text"] == "Chorus line"


def test_parse_json_and_load_beside_audio(tmp_path):
    (tmp_path / "Song.flac").write_bytes(b"x")
    (tmp_path / "Song.json").write_text(json.dumps({"lines": [
        {"t": 2, "words": [{"t": 2, "w": "la"}, {"t": 2.5, "w": "la"}]}, {"t": 1, "text": "first"}, {"oops": 1}]}))
    lines = karaoke.load_lyrics(str(tmp_path / "Song.flac"))
    assert [l["text"] for l in lines] == ["first", "la la"]


def test_list_and_find_songs(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_SONGS_DIR", str(tmp_path))
    for n in ("Lumi - Build Is Green.flac", "Lumi - Build Is Green.lrc", "ACE smoke test.flac",
              "Nova.mid", "notes.svp"):
        (tmp_path / n).write_bytes(b"x")
    songs = karaoke.list_songs()
    assert [s["title"] for s in songs] == ["ACE smoke test", "Lumi - Build Is Green"]
    assert songs[1]["lyrics"] and not songs[0]["lyrics"]
    assert karaoke.find("build is green", songs)["title"] == "Lumi - Build Is Green"
    assert karaoke.find("ace smoke tset", songs)["title"] == "ACE smoke test"     # close enough
    assert karaoke.find("nova", songs) is None                                    # a .mid isn't a song
    assert "Build Is Green" in karaoke.command("", None, [])


class FakeTTS:
    def __init__(self, signals):
        self.audio_queue = queue.Queue()
        self.signals = signals
        self.interrupted = False

    def interrupt(self, source="voice"):
        self.interrupted = True
        self.signals.speech_epoch += 1
        self.signals.AI_speaking = False


FakeTTS.__name__ = "TTS"


def test_play_queues_on_her_voice_and_tells_the_island(tmp_path, monkeypatch):
    (tmp_path / "Song.flac").write_bytes(b"x")
    (tmp_path / "Song.lrc").write_text("[00:00.50]la la\n")
    pushed = []
    monkeypatch.setitem(karaoke._hooks, "push", pushed.append)
    signals = types.SimpleNamespace(speech_epoch=3, AI_speaking=False)
    tts = FakeTTS(signals)
    song = {"title": "Song", "path": str(tmp_path / "Song.flac"), "lyrics": True}
    t = threading.Thread(target=karaoke.play, args=(signals, [tts], song),
                         kwargs={"decode": lambda p: (b"WAV", 12.5)})
    t.start()
    msg, wav, epoch = tts.audio_queue.get(timeout=2)
    assert msg == "♪ Song" and wav == b"WAV" and epoch == 3
    signals.AI_speaking = True                         # playback started
    deadline = time.time() + 2
    while not pushed and time.time() < deadline:
        time.sleep(0.02)
    assert pushed[0]["type"] == "karaoke_start" and pushed[0]["lines"][0]["text"] == "la la"
    assert pushed[0]["duration"] == 12.5
    assert karaoke.stop(signals, [tts]) and tts.interrupted
    t.join(2)
    assert pushed[-1] == {"type": "karaoke_stop"} and karaoke._now["song"] is None


def test_command_guards(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_SONGS_DIR", str(tmp_path))
    assert "No songs yet" in karaoke.command("", None, [])
    (tmp_path / "Song.wav").write_bytes(b"x")
    assert "don't have a song" in karaoke.command("missing tune", None, [])
    assert "voice isn't running" in karaoke.command("song", None, [])
    assert "not singing" in karaoke.command("stop", None, [])


def test_island_overlay_is_wired():
    src = ROOT / "island" / "src"
    html = (src / "index.html").read_text(encoding="utf-8")
    js = (src / "island.js").read_text(encoding="utf-8")
    css = (src / "island.css").read_text(encoding="utf-8")
    assert 'id="karaoke"' in html and 'id="kara-now"' in html
    assert "case 'karaoke_start'" in js and "karaoke: [440, 104]" in js and "restState()" in js
    assert ".island.karaoke" in css and ".kara-now span.sung" in css
