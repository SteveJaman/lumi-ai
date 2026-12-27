"""Holodex group switcher (groups, org_streams) and Claude desktop's Code sessions in claude_chat."""

import json
import os

import pytest

from modules import claude_chat, holodex


# ── Holodex groups ──────────────────────────────────────────────────────

def test_groups_orders_favorite_orgs_then_saved_orgs():
    favs = [{"org": "Hololive"}, {"org": "Phase Connect"}, {"org": "Hololive"},
            {"org": "Independents"}, {"org": ""}, {"org": "Glitch Star"}]
    out = holodex.groups(favs, ["Hololive", "Nijisanji"])
    assert [g["name"] for g in out] == ["Hololive", "Glitch Star", "Phase Connect", "Nijisanji"]
    assert out[0]["favorites"] == 2 and out[-1]["favorites"] == 0


def test_groups_follow_the_saved_list_exactly():
    favs = [{"org": "Hololive"}, {"org": "Hololive"}, {"org": "Nijisanji"}, {"org": "REJECT"}]
    out = holodex.groups(favs, ["Hololive"], ["Phase Connect", "Hololive", "REJECT"])
    assert [g["name"] for g in out] == ["Phase Connect", "Hololive", "REJECT"]     # your order, no Nijisanji
    assert [g["favorites"] for g in out] == [0, 2, 1]


def test_set_groups_saves_in_order_and_clears(tmp_path, monkeypatch):
    monkeypatch.setattr(holodex, "CONFIG_PATH", str(tmp_path / "holodex.json"))
    assert holodex.set_groups([" Hololive ", "Phase Connect", "Hololive", "", "REJECT"]) == \
        ["Hololive", "Phase Connect", "REJECT"]
    assert holodex.load_config()["groups"] == ["Hololive", "Phase Connect", "REJECT"]
    assert holodex.load_config()["orgs"] == holodex.DEFAULT_ORGS                    # untouched
    assert holodex.set_groups([]) == [] and holodex.load_config()["groups"] == []


def test_groups_caps_at_twelve():
    favs = [{"org": f"Org {i:02d}"} for i in range(20)]
    assert len(holodex.groups(favs, [])) == 12


def _vid(vid, status, viewers=0, start="2026-12-06T10:00:00Z", org="Phase Connect"):
    return {"id": vid, "type": "stream", "status": status, "live_viewers": viewers, "title": vid,
            "start_scheduled": start, "channel": {"id": "UC" + vid, "name": vid, "org": org}}


def test_org_streams_splits_live_and_upcoming(monkeypatch):
    monkeypatch.setenv("HOLODEX_API_KEY", "k")
    seen = {}

    def http(path, params):
        seen.update(path=path, **params)
        return [_vid("aaaaaaaaaaa", "live", 10), _vid("bbbbbbbbbbb", "live", 90),
                _vid("ccccccccccc", "upcoming", start="2026-12-06T12:00:00Z"),
                _vid("ddddddddddd", "upcoming", start="2026-12-06T11:00:00Z"),
                _vid("aaaaaaaaaaa", "live", 10), {"id": "bad"}]

    out = holodex.org_streams("Phase Connect", http=http)
    assert seen["path"] == "/live" and seen["org"] == "Phase Connect"
    assert [r["id"] for r in out["live"]] == ["bbbbbbbbbbb", "aaaaaaaaaaa"]
    assert [r["id"] for r in out["upcoming"]] == ["ddddddddddd", "ccccccccccc"]
    assert out["live"][0]["org"] == "Phase Connect"


def test_org_streams_needs_a_name(monkeypatch):
    monkeypatch.setenv("HOLODEX_API_KEY", "k")
    with pytest.raises(ValueError):
        holodex.org_streams("  ", http=lambda p, q: [])


# ── Claude desktop sessions ─────────────────────────────────────────────

SID_A = "11111111-2222-3333-4444-555555555555"
SID_B = "66666666-7777-8888-9999-000000000000"


def _write(path, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for o in lines:
            f.write(json.dumps(o, separators=(",", ":")) + "\n")


@pytest.fixture
def projects(tmp_path, monkeypatch):
    root = tmp_path / "Lumi"
    root.mkdir()
    proj = tmp_path / "projects"
    mine = proj / claude_chat._mangle(str(root))
    _write(str(mine / f"{SID_A}.jsonl"), [
        {"type": "user", "cwd": str(root), "message": {"role": "user", "content": "fix the dock"}},
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}},
        {"type": "custom-title", "customTitle": "Quick dock work"},
    ])
    _write(str(proj / "c--Other" / f"{SID_B}.jsonl"), [
        {"type": "user", "cwd": "C:\\Other", "message": {"role": "user", "content": "hello there"}},
    ])
    _write(str(proj / "c--Other" / "not-a-session.jsonl"), [{"type": "user"}])
    monkeypatch.setattr(claude_chat, "PROJECTS", str(proj))
    claude_chat._meta_cache.clear()
    return {"root": str(root), "proj": str(proj), "state": str(tmp_path / "state.json")}


def test_desktop_sessions_lists_titles_and_marks_this_folder(projects):
    rows = claude_chat.desktop_sessions(projects=projects["proj"], root=projects["root"])
    by = {r["sid"]: r for r in rows}
    assert set(by) == {SID_A, SID_B}
    assert by[SID_A]["title"] == "Quick dock work" and by[SID_A]["here"] and by[SID_A]["messages"] == 2
    assert by[SID_B]["title"] == "hello there" and not by[SID_B]["here"]
    assert by[SID_B]["folder_name"] == "Other"


def test_desktop_history_reads_and_validates(projects):
    rows = claude_chat.desktop_sessions(projects=projects["proj"], root=projects["root"])
    a = next(r for r in rows if r["sid"] == SID_A)
    hist = claude_chat.desktop_history(a["project"], SID_A, projects=projects["proj"])
    assert [h["text"] for h in hist] == ["fix the dock", "Done."]
    for project, sid in (("../x", SID_A), (a["project"], "nope"), (a["project"], SID_B)):
        with pytest.raises(claude_chat.ClaudeChatError):
            claude_chat.desktop_history(project, sid, projects=projects["proj"])


def test_continue_desktop_only_for_this_folder(projects):
    res = claude_chat.continue_desktop(SID_A, "Quick dock work", path=projects["state"], root=projects["root"])
    assert "Quick dock work" in res["text"] and res["history"]
    st = json.load(open(projects["state"], encoding="utf-8"))
    active = next(s for s in st["sessions"] if s["id"] == st["active"])
    assert active["sid"] == SID_A
    with pytest.raises(claude_chat.ClaudeChatError):
        claude_chat.continue_desktop(SID_B, path=projects["state"], root=projects["root"])


ORGS = [{"name": "Hololive"}, {"name": "VSpo"}, {"name": "Phase Connect"}]


def _card(monkeypatch, tmp_path):
    monkeypatch.setattr(holodex, "CONFIG_PATH", str(tmp_path / "holodex.json"))
    monkeypatch.setattr(holodex, "_state", {"live": [], "upcoming": [], "checked": None, "groups": []})
    monkeypatch.setattr(holodex.activity_feed, "touch", lambda: None)
    return lambda path, params: ORGS


def test_adding_and_removing_a_group_changes_the_chips(monkeypatch, tmp_path):
    http = _card(monkeypatch, tmp_path)
    holodex.set_groups(["Hololive"])                       # a saved list used to hide any change
    assert holodex.add_group("vspo", http) == ["Hololive", "VSpo"]            # Holodex's own spelling
    assert holodex.shown_groups() == ["Hololive", "VSpo"]
    assert [g["name"] for g in holodex._state["groups"]] == ["Hololive", "VSpo"]
    assert holodex.remove_group("Hololive") == ["VSpo"]
    with pytest.raises(ValueError):
        holodex.remove_group("VSpo")                       # the last one stays


def test_an_unknown_group_is_refused_not_shown_empty(monkeypatch, tmp_path):
    http = _card(monkeypatch, tmp_path)
    with pytest.raises(ValueError, match="no group"):
        holodex.add_group("Not A Group", http)
    assert holodex.canonical_org("Anything", lambda p, q: []) == "Anything"   # list unreachable


def test_refresh_skips_the_group_cache(monkeypatch):
    calls = []
    monkeypatch.setattr(holodex, "_get", lambda *a, **k: calls.append(1) or [])
    monkeypatch.setattr(holodex, "_org_cache", {"Hololive": {"at": holodex.time.time() - 30, "data": {"old": 1}}})
    assert holodex.org_streams("Hololive") == {"old": 1} and not calls
    assert "old" not in holodex.org_streams("Hololive", fresh=True) and calls


def test_talents_and_clips_are_checked_before_they_reach_the_page(monkeypatch):
    uc, asked = "UC" + "a" * 22, []
    answers = {"/channels": [{"id": uc, "english_name": "Ada", "org": "Hololive", "subscriber_count": "1200"}, {"id": "../../etc", "name": "bad"}, "junk"],
               "/videos": [{"id": "a" * 11, "title": "Clip", "duration": 90, "channel": {"id": uc, "name": "Ada"}}, {"id": "javascript:x"}]}
    monkeypatch.setattr(holodex, "_get", lambda path, params, http=None: asked.append((path, params)) or answers[path])
    got = holodex.browse("talents", "Hololive", http=object())
    assert [t["name"] for t in got["talents"]] == ["Ada"] and got["talents"][0]["fans"] == 1200 and got["next"] == 0
    got = holodex.browse("clips", "Hololive", lang="en&x=1", http=object())
    assert [c["id"] for c in got["clips"]] == ["a" * 11] and asked[-1][1]["lang"] == "en"
    for bad in (("talents", ""), ("talent", "", "../me"), ("other", "Hololive")):
        with pytest.raises(ValueError):
            holodex.browse(*bad, http=object())
