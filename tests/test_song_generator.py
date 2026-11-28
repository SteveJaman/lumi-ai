import asyncio
import json

import pytest

from modules import agent_tools, song_generator as sg, vocaloid_tools as vt
from modules.everyday_common import ToolContext


@pytest.fixture
def ace(monkeypatch, tmp_path):
    """ACE-Step installed in tmp, songs saved in tmp, the generation process and Ollama faked."""
    root = tmp_path / "ACE-Step-1.5"
    (root / ".venv" / "Scripts").mkdir(parents=True)
    (root / ".venv" / "Scripts" / "python.exe").write_bytes(b"")
    songs = tmp_path / "songs"
    monkeypatch.setenv("ACESTEP_DIR", str(root))
    monkeypatch.setattr(vt, "song_dir", lambda: str(songs))
    jobs, played = [], []

    async def fake_run(root_, job, timeout=0):
        jobs.append(job)
        out = (songs / ".acestep")
        out.mkdir(parents=True, exist_ok=True)
        f = out / "a1b2c3.flac"
        f.write_bytes(b"fLaC")
        return {"ok": True, "path": str(f), "seed": 42, "seconds": 37.5}

    monkeypatch.setattr(sg, "run_job", fake_run)
    monkeypatch.setattr(sg, "free_vram", lambda: ["qwen3.5:9b"])
    monkeypatch.setattr(sg, "_play", lambda path: played.append(path))
    return jobs, played, songs


def _run(args):
    return asyncio.run(agent_tools.execute_everyday_tool("music_generate", args, ToolContext()))


def test_a_song_is_made_saved_under_its_title_and_played(ace):
    jobs, played, songs = ace
    out = _run({"title": "Coding at 3 AM", "prompt": "lofi city pop, female vocals", "lyrics": "[verse]\nLate nights",
                "seconds": 90, "bpm": 88, "key": "A minor", "language": "en"})
    path = songs / "Coding at 3 AM.flac"
    assert path.exists() and played == [str(path)]
    assert "song with vocals" in out and "unloaded qwen3.5:9b" in out and "37.5 s" in out
    job = jobs[0]
    assert job["prompt"] == "lofi city pop, female vocals" and job["lyrics"].startswith("[verse]")
    assert (job["seconds"], job["bpm"], job["key"], job["language"], job["instrumental"]) == (90, 88, "A minor", "en", False)


def test_no_lyrics_means_instrumental(ace):
    jobs, _, _ = ace
    out = _run({"prompt": "epic orchestral trailer", "seconds": 30})
    assert jobs[0]["lyrics"] == "[Instrumental]" and jobs[0]["instrumental"] is True and "instrumental" in out


def test_earlier_songs_are_never_overwritten(ace):
    _, _, songs = ace
    _run({"title": "Same", "prompt": "pop"})
    _run({"title": "Same", "prompt": "pop"})
    assert sorted(p.name for p in songs.iterdir() if p.is_file()) == ["Same (2).flac", "Same.flac"]


@pytest.mark.parametrize("args,word", [
    ({}, "prompt"),
    ({"prompt": "x", "seconds": 5}, "seconds"),
    ({"prompt": "x", "seconds": 900}, "seconds"),
    ({"prompt": "x", "bpm": 999}, "bpm"),
    ({"prompt": "x", "language": "klingon"}, "language"),
    ({"prompt": "x" * 600}, "500"),
])
def test_bad_requests_are_explained_and_nothing_runs(ace, args, word):
    jobs, played, _ = ace
    out = _run(args)
    assert out.startswith("Error") and word in out
    assert jobs == [] and played == []


def test_a_failed_generation_is_reported(ace, monkeypatch):
    async def failing(root, job, timeout=0):
        return {"ok": False, "error": "CUDA out of memory"}
    monkeypatch.setattr(sg, "run_job", failing)
    assert _run({"prompt": "pop"}) == "Error: CUDA out of memory"


def test_missing_install_is_explained(monkeypatch, tmp_path):
    monkeypatch.setenv("ACESTEP_DIR", str(tmp_path / "nowhere"))
    assert not sg.available(ToolContext())
    assert "ACESTEP_DIR" in _run({"prompt": "pop"})


def test_run_job_reads_the_runner_result_line(monkeypatch, tmp_path):
    class Proc:
        async def communicate(self, data):
            assert json.loads(data)["prompt"] == "pop"
            return b"loading...\nLUMI_RESULT {\"ok\": true, \"path\": \"x.flac\"}\n", b""

    async def fake_exec(*args, **kw):
        return Proc()
    monkeypatch.setattr(sg.asyncio, "create_subprocess_exec", fake_exec)
    assert asyncio.run(sg.run_job(str(tmp_path), {"prompt": "pop"})) == {"ok": True, "path": "x.flac"}


def test_schema_stays_compact():
    assert len(json.dumps(sg.TOOL_SCHEMAS)) < 900


# ── the runner's GPU precision switch (scripts/acestep_generate.py) ──────

def _runner(monkeypatch, capability):
    """Load the runner with a fake acestep.gpu_config and a fake GPU of the given compute capability."""
    import importlib.util, sys, types
    import torch
    fake_pkg, fake_cfg = types.ModuleType("acestep"), types.ModuleType("acestep.gpu_config")
    fake_cfg.cuda_supports_bfloat16 = lambda *a, **k: capability[0] >= 8
    fake_pkg.gpu_config = fake_cfg
    monkeypatch.setitem(sys.modules, "acestep", fake_pkg)
    monkeypatch.setitem(sys.modules, "acestep.gpu_config", fake_cfg)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(torch.cuda, "get_device_capability", lambda *a: capability)
    spec = importlib.util.spec_from_file_location("acestep_generate", sg.RUNNER)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    return runner, fake_cfg


def test_pre_ampere_cards_get_bfloat16_instead_of_overflowing_float16(monkeypatch):
    runner, cfg = _runner(monkeypatch, (7, 5))                  # RTX 2080 Ti
    assert cfg.cuda_supports_bfloat16() is False
    assert runner.use_bf16_on_old_gpu("auto") is True
    assert cfg.cuda_supports_bfloat16() is True


def test_ampere_and_newer_cards_are_left_alone(monkeypatch):
    runner, cfg = _runner(monkeypatch, (8, 6))
    assert runner.use_bf16_on_old_gpu("auto") is False


def test_native_precision_can_be_asked_for(monkeypatch):
    runner, cfg = _runner(monkeypatch, (7, 5))
    assert runner.use_bf16_on_old_gpu("native") is False and cfg.cuda_supports_bfloat16() is False


# ── Lumi performs the song on her own voice output ───────────────────────

def test_a_made_song_goes_on_lumis_voice_queue(ace, monkeypatch):
    import queue, types, wave, io
    import numpy as np, soundfile as sf
    jobs, played, songs = ace

    async def real_audio(root_, job, timeout=0):
        out = songs / ".acestep"
        out.mkdir(parents=True, exist_ok=True)
        f = out / "x.flac"
        sf.write(str(f), (np.sin(np.linspace(0, 400, 48000)) * 0.3).astype("float32"), 48000)
        return {"ok": True, "path": str(f), "seconds": 5}
    monkeypatch.setattr(sg, "run_job", real_audio)
    tts = types.SimpleNamespace(audio_queue=queue.Queue())
    ctx = ToolContext(signals=types.SimpleNamespace(tts_instance=tts, speech_epoch=7))
    out = asyncio.run(agent_tools.execute_everyday_tool("music_generate", {"title": "Sung", "prompt": "pop"}, ctx))
    assert "singing it now through Lumi's own voice output" in out and played == []     # no media player
    caption, audio, epoch = tts.audio_queue.get_nowait()
    assert caption == "♪ Sung" and epoch == 7
    with wave.open(io.BytesIO(audio)) as w:
        assert w.getframerate() == 48000 and w.getsampwidth() == 2 and w.getnframes() == 48000


def test_without_lumis_voice_the_song_opens_in_the_player(ace):
    jobs, played, songs = ace
    out = _run({"title": "Solo", "prompt": "pop"})
    assert played == [str(songs / "Solo.flac")] and "and playing it" in out


def test_lyrics_set_a_fitting_length():
    assert sg.lyrics_seconds("[verse]\na\nb\n[chorus]\nc\nd") == 12 + 4 * 4
    assert sg.lyrics_seconds("") == 20 and sg.lyrics_seconds("x\n" * 200) == 240
