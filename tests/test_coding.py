"""The Code page's shared parts (modules/coding.py): changes, review, terminal, jobs."""
import subprocess
import types

import pytest

from modules import agent_tools, coding


@pytest.fixture
def repo(tmp_path, monkeypatch):
    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    (tmp_path / "a.py").write_text("one\ntwo\n", encoding="utf-8")
    (tmp_path / "gone.py").write_text("x\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "first")
    (tmp_path / "a.py").write_text("one\n2\n", encoding="utf-8")
    (tmp_path / "gone.py").unlink()
    (tmp_path / "new.py").write_text("fresh\n", encoding="utf-8")
    (tmp_path / ".env").write_text("KEY=secret\n", encoding="utf-8")
    monkeypatch.setattr(coding, "root", lambda: str(tmp_path))
    return tmp_path


def test_changes_and_a_diff_of_each_kind(repo):
    rows = {c["path"]: c for c in coding.changes()}
    assert {p: c["state"] for p, c in rows.items()} == {"a.py": "changed", "gone.py": "deleted", "new.py": "new", ".env": "new"}
    assert (rows["a.py"]["added"], rows["a.py"]["removed"]) == (1, 1)
    assert "+2" in coding.diff("a.py") and "-x" in coding.diff("gone.py") and coding.diff("new.py") == "+fresh\n"


def test_private_and_unlisted_files_are_never_shown_or_sent(repo):
    assert {c["path"]: c for c in coding.changes()}[".env"]["private"]
    with pytest.raises(coding.CodingError):
        coding.diff(".env")
    for path in ("../x", "/etc/passwd", "nope.py", "--output=x"):
        with pytest.raises(coding.CodingError):
            coding.diff(path)
    text = coding.review_text()
    assert "secret" not in text and ".env" not in text and "=== a.py" in text and "=== new.py" in text


def test_review_goes_to_the_one_you_picked(repo, monkeypatch):
    from modules import claude_chat, codex_chat
    monkeypatch.setattr(claude_chat, "send", lambda t: {"text": "claude read " + t[-40:]})
    monkeypatch.setattr(codex_chat, "send", lambda t: (_ for _ in ()).throw(codex_chat.CodexChatError("Sign in to Codex first.")))
    assert coding.review("claude", "new.py")["text"].startswith("claude read")
    with pytest.raises(coding.CodingError, match="Sign in"):
        coding.review("codex")
    with pytest.raises(coding.CodingError):
        coding.review("someone")


def test_a_command_is_refused_asked_about_or_run(monkeypatch):
    ran = []

    async def approved(name, args):
        ran.append((name, args))
        return "ok"
    agent = types.SimpleNamespace(prompter=types.SimpleNamespace(run_approved_change=approved))
    monkeypatch.setattr(coding, "_agent", lambda: agent)
    cards = []

    def say(answer):
        return lambda name, card: (cards.append((name, card)), answer)[1]
    assert coding.run_command("git status", say("decline")).startswith("Not run") and not ran
    assert coding.run_command("git status", say(None)).startswith("Not run") and not ran      # nobody answered
    assert coding.run_command("git status", say("approve")) == "ok" and ran == [("run_command", {"command": "git status"})]
    assert cards[0][0] == "run_command" and "git status" in cards[0][1]
    refused = next(c for c in ("type data\\credentials\\x", "cat data/google_token.json") if agent_tools.command_refusal(c))
    n = len(cards)
    with pytest.raises(coding.CodingError):
        coding.run_command(refused, say("approve"))
    assert len(cards) == n and len(ran) == 1                       # refused before any card


def test_routes_need_login_csrf_and_stay_on_this_pc(live_lumi, repo):
    from modules import socketIO
    assert not any(path.startswith("/api/coding") for _, path in socketIO._REMOTE_API_ALLOW)

    async def scenario(live):
        assert (await live.local.get("/api/coding")).status == 401
        csrf = await live.register()
        got = await (await live.local.get("/api/coding")).json()
        assert {c["path"] for c in got["changes"]} >= {"a.py", "gone.py", "new.py", ".env"} and got["jobs"] == []
        hdr = {"Origin": "http://127.0.0.1:5000"}
        assert (await live.local.post("/api/coding/run", json={"command": "git status"}, headers=hdr)).status == 403
        hdr["X-CSRF-Token"] = csrf
        r = await live.local.post("/api/coding/review", json={"provider": "x"}, headers=hdr)
        assert r.status == 400 and "Pick Claude" in (await r.json())["error"]
        assert (await live.local.get("/api/coding/diff?path=.env")).status == 400
    live_lumi(scenario)
