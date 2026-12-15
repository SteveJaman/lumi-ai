import os
import random

import pytest

from modules import prosody as pr


def _write(path, text, bump=0):
    path.write_text(text, encoding="utf-8")
    if bump:
        st = os.stat(path)
        os.utime(path, (st.st_atime, st.st_mtime + bump))


def test_defaults_per_persona_when_missing(tmp_path):
    assert pr.profile("lumi", str(tmp_path / "none.md")) == pr.Prosody(1.0, 250, 0.25)
    assert pr.profile("lux", str(tmp_path / "none.md")) == pr.Prosody(1.1, 180, 0.4)


def test_parse_section():
    txt = "# X\n## Prosody\n- pace: 1.2\n- pause_ms: 300\n- backchannel_rate: 0.5\n## Other\n- pace: 0.9\n"
    assert pr.parse(txt, "lumi") == pr.Prosody(1.2, 300, 0.5)


def test_clamping_and_invalid():
    p = pr.parse("## Prosody\n- pace: 9\n- pause_ms: -5\n- backchannel_rate: 3\n", "lumi")
    assert p == pr.Prosody(1.4, 0, 1.0)
    p = pr.parse("## Prosody\n- pace: 0.1\n- pause_ms: 99999\n", "lux")
    assert p.pace == 0.7 and p.pause_ms == 1500 and p.backchannel_rate == 0.4
    p = pr.parse("## Prosody\n- pace: fast\n- pause_ms: x\n- backchannel_rate: nan\n", "lux")
    assert p == pr.DEFAULTS["lux"]


def test_partial_and_no_section():
    assert pr.parse("## Prosody\n- pace: 1.3\n", "lux") == pr.Prosody(1.3, 180, 0.4)
    assert pr.parse("nothing here", "lux") == pr.DEFAULTS["lux"]


def test_profile_cached_by_mtime(tmp_path):
    f = tmp_path / "LUX.md"
    _write(f, "## Prosody\n- pace: 1.3\n")
    assert pr.profile("lux", str(f)).pace == 1.3
    _write(f, "## Prosody\n- pace: 0.8\n")
    os.utime(f, (os.stat(f).st_atime, os.path.getmtime(f)))
    first = pr.profile("lux", str(f))
    assert first.pace == 0.8
    # same mtime -> cached object returned
    assert pr.profile("lux", str(f)) is first
    _write(f, "## Prosody\n- pace: 1.0\n", bump=10)
    assert pr.profile("lux", str(f)).pace == 1.0


def test_path_from_registry(monkeypatch, tmp_path):
    monkeypatch.setattr(pr, "ROOT", str(tmp_path))
    (tmp_path / "LUMI.md").write_text("## Prosody\n- pause_ms: 400\n", encoding="utf-8")
    (tmp_path / "LUX.md").write_text("## Prosody\n- pause_ms: 100\n", encoding="utf-8")
    assert pr.clause_pause_s("lumi") == pytest.approx(0.4)
    assert pr.clause_pause_s("lux") == pytest.approx(0.1)
    assert pr.persona_path("lumi").endswith("LUMI.md") and pr.persona_path("lux").endswith("LUX.md")


def test_unknown_persona():
    with pytest.raises(ValueError):
        pr.profile("nobody")


def test_should_backchannel(tmp_path):
    f = tmp_path / "L.md"
    _write(f, "## Prosody\n- backchannel_rate: 0\n")
    assert not any(pr.should_backchannel("lumi", random.Random(1), str(f)) for _ in range(50))
    _write(f, "## Prosody\n- backchannel_rate: 1\n", bump=5)
    assert all(pr.should_backchannel("lumi", random.Random(1), str(f)) for _ in range(50))
    _write(f, "## Prosody\n- backchannel_rate: 0.5\n", bump=10)

    class R:
        def __init__(self, v): self.v = v
        def random(self): return self.v
    assert pr.should_backchannel("lumi", R(0.49), str(f)) and not pr.should_backchannel("lumi", R(0.5), str(f))
