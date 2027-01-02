"""Cove parity, batch 2: GitHub CI, notification mirror, file shelf, Codex, Claude reply,
the browser extension's token, Bluetooth, "hey Claude", and the Holodex card."""

import os
import sqlite3
import time

import pytest

from modules import (claude_hooks, event_server, file_shelf, github_ci, holodex, notification_mirror,
                     system_status)


# ── GitHub CI ──
class Resp:
    def __init__(self, status=200, data=None):
        self.status_code, self._d = status, data
        self.text = "" if data is None else "x"

    def json(self):
        return self._d


def test_github_ci_fetch_parses_runs_and_claude_prs(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setattr(github_ci, "repos", lambda: ["me/app"])
    calls = []

    def http(method, url, **kw):
        calls.append((method, url, kw["headers"]["Authorization"]))
        if "/actions/runs" in url:
            return Resp(200, {"workflow_runs": [{"id": 7, "name": "CI", "head_branch": "main", "status": "completed",
                                                 "conclusion": "failure", "html_url": "https://github.com/me/app/x",
                                                 "updated_at": "2026-12-06T10:00:00Z"}]})
        return Resp(200, [{"number": 3, "title": "Fix", "head": {"ref": "claude/fix"}, "html_url": "u"},
                          {"number": 4, "title": "Mine", "head": {"ref": "feature"}, "body": ""}])
    out = github_ci.fetch(http)
    assert out["runs"][0]["conclusion"] == "failure" and out["runs"][0]["id"] == 7
    assert [c["number"] for c in out["cloud"]] == [3]
    assert all(c[2] == "Bearer t" for c in calls)


def test_github_ci_actions_only_for_listed_repos(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setattr(github_ci, "repos", lambda: ["me/app"])
    with pytest.raises(github_ci.GitHubError):
        github_ci.rerun_failed("someone/else", 1, http=lambda *a, **k: Resp(204))
    sent = []
    github_ci.rerun_failed("me/app", 9, http=lambda m, u, **k: sent.append((m, u)) or Resp(204))
    assert sent == [("POST", github_ci.API + "/repos/me/app/actions/runs/9/rerun-failed-jobs")]


def test_github_ci_snapshot_hidden_without_token(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("LUMI_GITHUB_TOKEN", raising=False)
    assert github_ci.snapshot_extra() is None


# ── Windows notification mirror ──
def _toast_db(folder, rows):
    con = sqlite3.connect(os.path.join(folder, "wpndatabase.db"))
    con.execute("CREATE TABLE NotificationHandler (RecordId INTEGER, PrimaryId TEXT)")
    con.execute("CREATE TABLE Notification (Id INTEGER, HandlerId INTEGER, Type TEXT, ArrivalTime INTEGER, Payload BLOB)")
    con.execute("INSERT INTO NotificationHandler VALUES (1, 'com.squirrel.Discord.Discord'), (2, 'Lumi.App')")
    con.executemany("INSERT INTO Notification VALUES (?,?,?,?,?)", rows)
    con.commit()
    con.close()


def test_notification_mirror_reads_new_toasts(tmp_path, monkeypatch):
    xml = b"<toast><visual><binding><text>Ana</text><text>hi there</text></binding></visual></toast>"
    _toast_db(str(tmp_path), [(1, 1, "toast", 133000000000000000, xml), (2, 2, "toast", 133000000000000001, xml)])
    rows = notification_mirror.read_new(0, str(tmp_path))
    assert [(r["app"], r["title"], r["body"]) for r in rows] == [("Discord", "Ana", "hi there")]
    assert notification_mirror.app_name("Mozilla.FirefoxToast-30804AB") == "Firefox"


def test_notification_mirror_off_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("LUMI_MIRROR_NOTIFICATIONS", raising=False)
    monkeypatch.setattr(notification_mirror, "SETTINGS", str(tmp_path / "sources.json"))
    assert notification_mirror.snapshot_extra() is None


def test_notification_mirror_discord_and_x_only(tmp_path, monkeypatch):
    monkeypatch.delenv("LUMI_MIRROR_NOTIFICATIONS", raising=False)
    monkeypatch.setattr(notification_mirror, "SETTINGS", str(tmp_path / "sources.json"))
    monkeypatch.setattr(notification_mirror, "install", lambda: None)
    notification_mirror.reset_for_tests()

    def toast(title, site=""):
        via = f"<text placement='attribution'>{site}</text>" if site else ""
        return f"<toast><visual><binding><text>{title}</text><text>hi</text>{via}</binding></visual></toast>".encode()

    ft = 133000000000000000
    notification_mirror.set_source("x", True)
    _toast_db(str(tmp_path), [(1, 1, "toast", ft, toast("old"))])
    assert notification_mirror.poll(str(tmp_path)) == 0          # the backlog is never read
    firefox = "Mozilla.FirefoxToast-30804AB"
    assert notification_mirror.source_of(firefox, "via x.com") == "x"
    assert notification_mirror.source_of(firefox, "discord.com") == "discord"
    assert notification_mirror.source_of(firefox, "via notx.com") == ""
    assert notification_mirror.source_of(firefox, "via claude.ai") == ""
    assert notification_mirror.source_of("com.squirrel.Discord.Discord", "") == "discord"
    parsed = notification_mirror.parse_payload(toast("Ana", "via x.com"))
    assert (parsed["body"], parsed["site"]) == ("hi", "via x.com")

    rows = [{"ft": n, "app": "Firefox", "src": src, "title": src, "body": "", "time": 1.0}
            for n, src in enumerate(("x", "discord", ""), start=1)]
    monkeypatch.setattr(notification_mirror, "read_new", lambda since, folder=None: rows)
    notification_mirror._cursor["mtime"] = None
    notification_mirror.poll(str(tmp_path))
    assert [i["src"] for i in notification_mirror.snapshot_extra()] == ["x"]
    notification_mirror.set_source("discord", True)
    notification_mirror.set_source("x", False)
    assert notification_mirror.snapshot_extra() == []           # switching a source off drops what it had
    notification_mirror.set_source("discord", False)
    assert notification_mirror.snapshot_extra() is None
    with pytest.raises(ValueError):
        notification_mirror.set_source("mail", True)
    notification_mirror.reset_for_tests()


# ── file shelf ──
@pytest.fixture
def shelf(tmp_path, monkeypatch):
    monkeypatch.setattr(file_shelf, "SHELF_DIR", str(tmp_path / "shelf"))
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(file_shelf, "search_roots", lambda: [str(home)])
    return home


def test_shelf_save_convert_and_delete(shelf):
    from PIL import Image
    import io
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, "PNG")
    item = file_shelf.save_stream("../evil name?.png", [buf.getvalue()])
    assert item["name"] == "evil name_.png" and item["kind"] == "image"
    made = file_shelf.convert([item["name"]], "pdf")
    assert made and made[0].endswith(".pdf") and file_shelf.path_for(made[0])
    assert file_shelf.path_for("../x") is None
    assert file_shelf.delete(item["name"]) and not file_shelf.path_for(item["name"])


def test_shelf_refuses_big_files_and_unknown_targets(shelf, monkeypatch):
    monkeypatch.setattr(file_shelf, "MAX_FILE", 10)
    with pytest.raises(file_shelf.ShelfError):
        file_shelf.save_stream("a.bin", [b"x" * 6, b"x" * 6])
    assert not any(n.endswith(".part") for n in os.listdir(file_shelf.SHELF_DIR))
    with pytest.raises(file_shelf.ShelfError):
        file_shelf.convert(["a.bin"], "exe")


def test_find_keep_and_open_rules(shelf, tmp_path):
    (shelf / "Docs").mkdir()
    (shelf / "Docs" / "Resume final.pdf").write_bytes(b"%PDF")
    (shelf / "setup.exe").write_bytes(b"MZ")
    hits = file_shelf.find("resume final")
    assert [h["name"] for h in hits] == ["Resume final.pdf"]
    assert file_shelf.keep(hits[0]["path"])["name"] == "Resume final.pdf"
    outside = tmp_path / "outside.txt"
    outside.write_text("x")
    for bad in (str(outside), str(shelf / "setup.exe")):
        with pytest.raises(file_shelf.ShelfError):
            file_shelf.open_file(bad)
    with pytest.raises(file_shelf.ShelfError):
        file_shelf.keep(str(outside))


def test_clipboard_skips_secrets():
    file_shelf.clear_clips()
    assert file_shelf.looks_secret("ghp_" + "a" * 30)
    assert file_shelf.looks_secret("Tr0ub4dor&3xyz")
    assert not file_shelf.looks_secret("meeting at 3pm in room 204")
    assert not file_shelf.add_clip("sk-" + "A1b2" * 6)
    assert file_shelf.add_clip("hello world")
    cid = file_shelf.clips()[0]["id"]
    assert file_shelf.clip_text(cid) == "hello world"
    file_shelf.clear_clips()
    assert file_shelf.clips() == []


# ── Codex and Claude reply ──
def test_codex_turn_goes_to_recap(tmp_path, monkeypatch):
    monkeypatch.setattr(claude_hooks, "RECAP_PATH", str(tmp_path / "recap.json"))
    assert claude_hooks.handle_codex({"type": "other"}) == {}
    claude_hooks.handle_codex({"type": "agent-turn-complete", "thread-id": "th1", "cwd": str(tmp_path / "proj"),
                               "input-messages": ["fix it"], "last-assistant-message": "Fixed."})
    row = claude_hooks.recap()[0]
    assert row["agent"] == "codex" and row["reply"] == "Fixed." and row["prompt"] == "fix it"
    assert claude_hooks.snapshot_extra()["recap"][0]["can_reply"] is False


def test_claude_reply_runs_in_the_session_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(claude_hooks, "RECAP_PATH", str(tmp_path / "recap.json"))
    with pytest.raises(ValueError):
        claude_hooks.reply("nope", "hi", runner=lambda: "x")
    with claude_hooks._lock:
        claude_hooks._sessions["s1"] = {"id": "s1", "project": "proj", "cwd": str(tmp_path), "started": time.time(),
                                        "tools": 0, "state": "done", "status": "Finished"}
    seen = []
    out = claude_hooks.reply("s1", "add tests", runner=lambda: seen.append(1) or "Added.")
    assert out == {"id": "s1", "project": claude_hooks._project(str(tmp_path))}
    for _ in range(50):
        if claude_hooks._sessions["s1"].get("status") == "Finished":
            break
        time.sleep(0.02)
    assert seen == [1] and claude_hooks._sessions["s1"]["reply"] == "Added."
    with pytest.raises(ValueError):
        claude_hooks.reply("s1", "x" * 8001, runner=lambda: "")
    with claude_hooks._lock:
        claude_hooks._sessions.pop("s1", None)


# ── browser extension pairing ──
def test_browser_route_needs_extension_origin_and_token(tmp_path, monkeypatch):
    monkeypatch.setattr(event_server, "TOKEN_PATH", str(tmp_path / "tok.txt"))
    tok = event_server.extension_token()
    assert len(tok) >= 20 and event_server.extension_token() == tok
    base = {"Host": "127.0.0.1:5057", "Content-Type": "application/json"}
    ext = {**base, "Origin": "chrome-extension://abc", "X-Lumi-Token": tok}
    assert event_server.check_request("POST", "/browser", ext) is None
    assert event_server.check_request("POST", "/browser", {**ext, "X-Lumi-Token": "wrong"})[0] == 403
    assert event_server.check_request("POST", "/browser", {**ext, "Origin": "https://evil.com"})[0] == 403
    assert event_server.check_request("POST", "/notify", {**base, "Origin": "chrome-extension://abc"})[0] == 403
    item = event_server.handle_browser({"site": "claude", "state": "done", "title": "x", "tab": "4"})
    assert item["title"] == "Claude finished"
    with pytest.raises(event_server.BadRequest):
        event_server.handle_browser({"site": "evil", "state": "done"})


# ── Bluetooth, hey Claude ──
def test_parse_bluetooth():
    assert system_status.parse_bluetooth('{"name":"Buds","percent":80}') == [{"name": "Buds", "percent": 80}]
    assert system_status.parse_bluetooth('[{"name":"A","percent":101},{"name":"B","percent":5}]') == \
        [{"name": "B", "percent": 5}]
    assert system_status.parse_bluetooth("") == [] and system_status.parse_bluetooth("garbage") == []


def test_hey_claude_regex():
    from modules.prompter import _TALK_TO_CLAUDE as r
    assert r.match("hey claude, what's 2+2").group(1) == "what's 2+2"
    assert r.match("Ask Claude to review this").group(1) == "to review this"
    assert not r.match("claudette is here") and not r.match("they said hey claude")


# ── Holodex ──
@pytest.fixture
def holo(tmp_path, monkeypatch):
    monkeypatch.setattr(holodex, "CONFIG_PATH", str(tmp_path / "holodex.json"))
    monkeypatch.setenv("HOLODEX_API_KEY", "k")
    holodex._fav_cache.update(at=0.0, rows=None)
    return tmp_path


def _video(vid, status, cid="UC" + "a" * 22, start="2026-12-06T12:00:00Z", viewers=0):
    return {"id": vid, "title": f"t {vid}", "type": "stream", "status": status, "start_scheduled": start,
            "live_viewers": viewers, "channel_id": cid}


def test_holodex_uses_favorites_first(holo):
    fav = "UC" + "a" * 22
    calls = []

    def http(path, params):
        calls.append((path, params))
        if path == "/favorites.ics":
            return ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:abc123def45@holodex.net\r\nLOCATION:Suisei\r\n"
                    "END:VEVENT\r\nBEGIN:VEVENT\r\nUID:5yM0sRU5Oz-@holodex.net\r\nEND:VEVENT\r\n"
                    "BEGIN:VEVENT\r\nUID:not a video@holodex.net\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        if path == "/videos":
            assert params["id"] == "abc123def45,5yM0sRU5Oz-"
            return [{"id": "abc123def45", "channel": {"id": fav, "name": "名前", "english_name": "Suisei", "photo": "p"}}]
        return [_video("abc123def45", "live", fav, viewers=900),
                _video("zzz123def45", "upcoming", fav, start="2099-01-01T00:00:00Z")]
    out = holodex.fetch(http)
    assert out["source"] == "favorites" and out["favorites"] == 1
    assert out["live"][0]["channel"] == "Suisei" and out["live"][0]["url"].endswith("abc123def45")
    assert out["upcoming"] == []                 # past the 24 h window
    assert calls[-1] == ("/users/live", {"channels": fav})
    assert calls[0][1]["key"] == "k"


def test_holodex_falls_back_to_channels_then_orgs(holo):
    def no_favs(path, params):
        if path == "/favorites.ics":
            raise holodex.HolodexError("404")
        return [_video("abc123def45", "live")]
    assert holodex.fetch(no_favs)["source"] == "orgs"
    holodex.add_channel("https://www.youtube.com/channel/UC" + "b" * 22)
    seen = []
    holodex.fetch(lambda p, q: seen.append((p, q)) or ("" if p == "/favorites.ics" else []))
    assert seen[-1] == ("/users/live", {"channels": "UC" + "b" * 22})
    orgs = []
    holodex.remove_channel("UC" + "b" * 22)
    holodex.fetch(lambda p, q: orgs.append(q.get("org")) or ("" if p == "/favorites.ics" else []))
    assert [o for o in orgs if o] == ["Hololive", "Phase Connect"]


def test_holodex_rejects_bad_input_and_hides_without_key(holo, monkeypatch):
    with pytest.raises(ValueError):
        holodex.add_channel("not a channel")
    assert holodex.parse_video({"id": "<script>", "status": "live"}) is None
    monkeypatch.delenv("HOLODEX_API_KEY")
    assert holodex.snapshot_extra() is None
    with pytest.raises(holodex.HolodexError):
        holodex._get("/live")
