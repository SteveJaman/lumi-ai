"""v1.0.1 item 9: Lite Mode profile selection and what it switches."""

import os
import subprocess
import sys

import pytest

from modules import lite_mode as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QWEN = ["qwen2.5:1.5b-instruct", "qwen3:8b"]


@pytest.mark.parametrize("env,vram,machine,lite", [
    ({}, 11.0, "AMD64", False),
    ({}, 4.0, "AMD64", True),
    ({}, 5.9, "x86_64", True),
    ({}, 6.0, "x86_64", False),
    ({"LUMI_ENV": "pi"}, 24.0, "AMD64", True),
    ({"LUMI_LITE": "1"}, 24.0, "AMD64", True),
    ({"LUMI_LITE": "0", "LUMI_ENV": "pi"}, 2.0, "aarch64", False),     # forced off wins
    ({}, None, "aarch64", True),                                       # a Pi: no NVIDIA GPU
    ({}, None, "AMD64", False),                                        # unknown on a PC: not assumed small
])
def test_profile_selection(env, vram, machine, lite):
    assert L.select_profile(env, vram, machine=machine, installed=QWEN).lite is lite


def test_lite_model_choice():
    p = L.select_profile({}, 4.0, installed=QWEN)
    assert p.model == "qwen2.5:1.5b-instruct" and p.model_installed
    p = L.select_profile({}, 4.0, installed=["llama3.2:1b"])
    assert p.model == "llama3.2:1b"
    p = L.select_profile({}, 4.0, installed=[])
    assert p.model == "qwen2.5:1.5b-instruct" and not p.model_installed
    assert "ollama pull qwen2.5:1.5b-instruct" in p.boot_line()
    p = L.select_profile({}, 4.0, installed=["phi3:mini"], lite_models=["phi3:mini"])   # LUMI.md lite_models
    assert p.model == "phi3:mini"


def test_lite_switches_voice_avatar_vts_and_vectors():
    p = L.select_profile({}, 4.0, installed=QWEN, piper=True, piper_voice="v.onnx", sqlite_vec=True)
    assert (p.tts, p.avatar, p.vts, p.vector_store) == ("piper", False, False, "sqlite-vec")
    p = L.select_profile({}, 4.0, installed=QWEN)                     # nothing extra installed
    assert (p.tts, p.vector_store) == ("fish", "chroma") and "Piper not set up" in p.boot_line()
    full = L.select_profile({}, 11.0)
    assert full.avatar and full.vts and full.vector_store == "chroma" and full.model is None


def test_boot_line_says_which_profile():
    assert L.select_profile({}, 11.0).boot_line() == "PROFILE: full (11.0 GB VRAM)"
    line = L.select_profile({"LUMI_ENV": "pi"}, None, installed=QWEN).boot_line()
    assert line.startswith("PROFILE: LITE (LUMI_ENV=pi)") and "VTube Studio off" in line


def test_tests_run_on_the_full_profile():
    import constants
    assert not constants.LUMI_PROFILE.lite and not L.active()


def _boot(env_extra):
    env = {k: v for k, v in os.environ.items() if k not in ("LUMI_PROFILE", "LUMI_LITE", "LUMI_ENV")}
    env.update(env_extra)
    code = ("import constants as c; from modules import router, avatar_stage; "
            "from modules.harness import config; "
            "print(c.LUMI_PROFILE.lite, c.MODEL_NAME, c.AGENT_MODEL_NAME, router.roster()['REASONING'].model, "
            "router.roster()['CODE_HEAVY'].model, config.agent_model(), config.deep_models(), "
            "avatar_stage.status()['model'], avatar_stage.live2d_status()['model'])")
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True,
                          text=True, timeout=120).stdout.strip().splitlines()[-1]


def test_a_lite_boot_points_everything_at_the_small_model():
    out = _boot({"LUMI_LITE": "1"}).split()
    assert out[0] == "True"
    model = out[1]
    assert model in L.LITE_MODELS
    assert out[2] == out[3] == out[5] == model and out[4] == "claude"
    assert out[6] == "[]" and out[7] == out[8] == "False"


def test_piper_engine_writes_a_wav(monkeypatch):
    import io
    import types
    import wave
    from modules import tts as T

    class Voice:
        def synthesize_wav(self, text, w):
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(b"\x00\x00" * 100)
    host = types.SimpleNamespace(_piper=Voice())
    data = T.TTS._fetch_piper(host, "hello")
    with wave.open(io.BytesIO(data)) as w:
        assert w.getframerate() == 22050 and w.getnframes() == 100


def test_sqlite_vec_store(tmp_path):
    pytest.importorskip("sqlite_vec")
    from modules.rag.vec_store import SqliteVecCollection
    c = SqliteVecCollection(str(tmp_path / "v.sqlite3"), "memory_v2")
    c.upsert(ids=["a", "b", "c"], embeddings=[[1, 0, 0], [0, 1, 0], [0.9, 0.1, 0]],
             documents=["A", "B", "C"],
             metadatas=[{"hash": "ha", "user_id": "u1"}, {"hash": "hb", "user_id": "u1"},
                        {"hash": "hc", "user_id": "u2"}])
    assert c.count() == 3
    res = c.query(query_embeddings=[[1, 0, 0]], n_results=2, include=["distances", "metadatas"])
    assert res["ids"][0] == ["a", "c"]
    res = c.query(query_embeddings=[[1, 0, 0]], n_results=2, where={"user_id": "u1"})
    assert res["ids"][0] == ["a", "b"]
    c.upsert(ids=["a"], embeddings=[[0, 0, 1]], metadatas=[{"hash": "ha2", "user_id": "u1"}])
    assert c.get(include=["metadatas"])["metadatas"][0]["hash"] == "ha2" and c.count() == 3
    c.delete(ids=["b"])
    assert sorted(c.get(include=[])["ids"]) == ["a", "c"]
