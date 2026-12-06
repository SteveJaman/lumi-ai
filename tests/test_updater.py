"""Self-updater (modules/updater.py), the release script and the install website."""

import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from modules import updater  # noqa: E402


class FakeGit:
    """Answers git commands from a table; records every call."""

    def __init__(self, tags="", detached=True, req_changed=False, checkout_ok=True):
        self.calls = []
        self.tags, self.detached, self.req_changed, self.checkout_ok = tags, detached, req_changed, checkout_ok

    def __call__(self, args):
        self.calls.append(args)
        cmd = args[0]
        if cmd == "tag" and "--format=%(contents)" in args:
            return 0, "Bratty face"
        if cmd == "tag":
            return 0, self.tags
        if cmd == "symbolic-ref":
            return (1, "") if self.detached else (0, "refs/heads/main")
        if cmd == "rev-parse":
            return 0, "abc123"
        if cmd == "diff":
            return 0, "requirements.txt" if self.req_changed else ""
        if cmd == "checkout":
            return (0, "") if self.checkout_ok else (1, "error: local changes")
        return 0, ""


def test_newest_picks_highest_above_current():
    assert updater.newest(["v0.9.0", "v0.10.15", "v0.11.0", "v0.10.2", "junk", "v1.0"], "0.10.14") == "v0.11.0"
    assert updater.newest(["v0.10.14", "v0.9.9"], "0.10.14") is None
    assert updater.newest([], "0.1.0") is None


def test_kind_of():
    assert updater.kind_of("0.10.14", "v1.0.0") == "major"
    assert updater.kind_of("0.10.14", "v0.11.0") == "minor"
    assert updater.kind_of("0.10.14", "v0.10.15") == "patch"


def test_apply_rolls_back_when_pip_fails():
    g = FakeGit(req_changed=True)
    ok, msg = updater.apply("v0.11.0", "0.10.14", runner=g, pip=lambda: (1, "no wheel"))
    assert not ok and "stayed on 0.10.14" in msg
    checkouts = [c for c in g.calls if c[0] == "checkout"]
    assert checkouts[0][-1] == "v0.11.0" and checkouts[-1][-1] == "abc123"


def test_apply_skips_pip_when_requirements_unchanged():
    ran = []
    ok, _ = updater.apply("v0.11.0", "0.10.14", runner=FakeGit(), pip=lambda: ran.append(1) or (0, ""))
    assert ok and not ran


def test_apply_reports_checkout_conflict():
    ok, msg = updater.apply("v0.11.0", "0.10.14", runner=FakeGit(checkout_ok=False))
    assert not ok and "local changes" in msg


def _updater(tmp_path, signals=None):
    u = updater.Updater(signals, current="0.10.14")
    u.state_path = str(tmp_path / "update_state.json")
    return u


def test_dev_checkout_only_gets_a_notice(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_AUTO_UPDATE", "1")
    monkeypatch.setenv("LUMI_SERVICE", "1")
    notes = []
    u = _updater(tmp_path)
    g = FakeGit(tags="v0.11.0", detached=False)
    r = u.check_once(runner=g, notify=lambda *a: notes.append(a))
    assert "not applied" in r and len(notes) == 1
    u.check_once(runner=g, notify=lambda *a: notes.append(a))
    assert len(notes) == 1                                  # told once per version
    assert not any(c[0] == "checkout" for c in g.calls)


def test_disabled_never_applies(tmp_path, monkeypatch):
    monkeypatch.delenv("LUMI_AUTO_UPDATE", raising=False)
    monkeypatch.setenv("LUMI_SERVICE", "1")
    g = FakeGit(tags="v0.11.0")
    assert "not applied" in _updater(tmp_path).check_once(runner=g, notify=lambda *a: None)
    assert not any(c[0] == "checkout" for c in g.calls)


def test_waits_while_busy(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_AUTO_UPDATE", "1")
    monkeypatch.setenv("LUMI_SERVICE", "1")
    sig = types.SimpleNamespace(AI_thinking=True, AI_speaking=False, last_message_time=0, terminate=False)
    g = FakeGit(tags="v0.11.0")
    assert "waiting" in _updater(tmp_path, sig).check_once(runner=g, notify=lambda *a: None)
    assert not any(c[0] == "checkout" for c in g.calls)


def test_applies_when_idle_and_restarts(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_AUTO_UPDATE", "1")
    monkeypatch.setenv("LUMI_SERVICE", "1")
    monkeypatch.setattr(updater, "_arm_exit", lambda *a: None)
    monkeypatch.setattr(updater, "is_idle", lambda *a, **k: True)
    sig = types.SimpleNamespace(terminate=False)
    u = _updater(tmp_path, sig)
    r = u.check_once(runner=FakeGit(tags="v0.11.0"), notify=lambda *a: None)
    assert r == "applied v0.11.0" and sig.terminate is True
    st = updater.load_state(u.state_path)["applied"]
    assert st["to"] == "0.11.0" and st["kind"] == "minor" and st["notes"] == "Bratty face"


def test_announce_after_restart_once(tmp_path):
    path = str(tmp_path / "s.json")
    updater.save_state({"applied": {"from": "0.10.14", "to": "0.11.0", "kind": "minor", "notes": "Bratty face"}}, path)
    seen = []
    text = updater.announce_after_restart("0.11.0", notify=lambda *a: seen.append(a), path=path)
    assert "0.10.14 to 0.11.0" in text and seen[0][0] == "Updated to 0.11.0" and seen[0][1] == "Bratty face"
    assert updater.announce_after_restart("0.11.0", notify=lambda *a: seen.append(a), path=path) is None
    assert len(seen) == 1
    assert updater.announce_after_restart("0.12.0", notify=lambda *a: seen.append(a), path=path) is None


def test_is_idle():
    sig = types.SimpleNamespace(AI_thinking=False, AI_speaking=False, last_message_time=1000)
    assert not updater.is_idle(sig, now=1000 + 60, busy_run=lambda: False)
    assert updater.is_idle(sig, now=1000 + updater.IDLE_S + 1, busy_run=lambda: False)
    assert not updater.is_idle(sig, now=1000 + updater.IDLE_S + 1, busy_run=lambda: True)
    sig.AI_speaking = True
    assert not updater.is_idle(sig, now=10 ** 9, busy_run=lambda: False)


def test_release_bump_text():
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import release
    src = 'X = 1\nLUMI_VERSION = "0.10.14"\nY = 2\n'
    assert 'LUMI_VERSION = "0.11.0"' in release.bump_text(src, "0.11.0")
    assert release.parse("v1.2.3") == (1, 2, 3) and release.parse("1.2") is None
    with pytest.raises(ValueError):
        release.bump_text("nothing here", "1.0.0")


def test_site_files():
    site = os.path.join(ROOT, "site")
    html = open(os.path.join(site, "index.html"), encoding="utf-8").read()
    ps1 = open(os.path.join(site, "install.ps1"), encoding="utf-8").read()
    assert "install.ps1 | iex" in html
    assert "LUMI_AUTO_UPDATE=1" in ps1 and "install_lumi_service.py" in ps1
    wf = open(os.path.join(ROOT, ".github", "workflows", "pages.yml"), encoding="utf-8").read()
    assert "deploy-pages" in wf and "path: site" in wf
