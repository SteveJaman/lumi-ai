"""Firefox parity: video rate, captions, jump by chapters or captions, undo the jump, tabs, and the
caption fetch limits. The add-on is replaced by a fake bridge; no browser or network is used."""

import asyncio
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from modules import firefox_control as fc
from modules import video_transcript as vt

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "extension" / "firefox"


class Ctx:
    def __init__(self, answer=True):
        self.answer = answer
        self.asked = []

    async def confirm(self, name, preview):
        self.asked.append((name, preview))
        return self.answer


@pytest.fixture
def bridge(monkeypatch):
    calls = []
    script = {}

    def submit(action, args, timeout=0):
        calls.append((action, dict(args)))
        key = (action, args.get("op") or args.get("action"))
        if key in script:
            return dict(script[key])
        return {"ok": True, "note": "done", "title": "T", "url": "https://www.youtube.com/watch?v=abc"}

    monkeypatch.setattr(fc._bridge, "submit", submit)
    monkeypatch.setattr(fc._bridge, "connected", lambda: True)
    monkeypatch.setattr(fc._bridge, "element", lambda n: None)
    fc._last_seek.clear()
    yield calls, script
    fc._last_seek.clear()


def run(name, args, ctx=None):
    return asyncio.run(fc.run_tool(name, args, ctx or Ctx()))


# ---------------------------------------------------------------- argument checks
def test_rate_is_limited_to_a_quarter_to_three():
    assert fc._clean_args("video", {"action": "rate", "value": 1.5}) == {"op": "rate", "value": 1.5}
    assert fc._clean_args("video", {"action": "rate", "value": 0.25}) == {"op": "rate", "value": 0.25}
    for bad in (0.1, 3.5, "fast", None):
        with pytest.raises(fc.FirefoxError):
            fc._clean_args("video", {"action": "rate", "value": bad})


def test_captions_take_only_on_or_off():
    assert fc._clean_args("video", {"action": "captions", "value": "on"}) == {"op": "captions", "value": 1}
    assert fc._clean_args("video", {"action": "captions", "value": 0}) == {"op": "captions", "value": 0}
    with pytest.raises(fc.FirefoxError):
        fc._clean_args("video", {"action": "captions", "value": "maybe"})


def test_jump_needs_a_query_and_undo_needs_nothing():
    assert fc._clean_args("video", {"action": "jump", "query": "  the   recipe "}) == {"op": "jump", "query": "the recipe"}
    with pytest.raises(fc.FirefoxError):
        fc._clean_args("video", {"action": "jump", "query": "   "})
    assert fc._clean_args("video", {"action": "undo_seek"}) == {"op": "undo_seek"}


def test_the_internal_transcript_op_is_not_offered_to_the_model():
    schema = next(s for s in fc.TOOL_SCHEMAS if s["function"]["name"] == "browser_firefox_video")
    enum = schema["function"]["parameters"]["properties"]["action"]["enum"]
    assert "jump" in enum and "rate" in enum and "captions" in enum and "undo_seek" in enum
    assert "transcript" not in enum
    assert fc._clean_args("video", {"action": "transcript"}) == {"op": "transcript"}   # the add-on still gets it


def test_tab_actions_check_their_numbers():
    assert fc._clean_args("tab", {"action": "list"}) == {"op": "list"}
    assert fc._clean_args("tab", {"action": "switch", "n": 2}) == {"op": "switch", "n": 2}
    for args in ({"action": "switch"}, {"action": "close", "n": 0}, {"action": "close", "n": 99},
                 {"action": "wipe"}):
        with pytest.raises(fc.FirefoxError):
            fc._clean_args("tab", args)


def test_plain_speech_for_speed_captions_and_undo():
    assert fc.direct_command("set the video speed to 1.5") == {"action": "rate", "value": 1.5}
    assert fc.direct_command("playback speed 2x on the video") == {"action": "rate", "value": 2.0}
    assert fc.direct_command("speed 5 on this video") is None           # out of range: no direct command
    assert fc.direct_command("turn on the captions on this video") == {"action": "captions", "value": 1}
    assert fc.direct_command("captions off in the youtube video") == {"action": "captions", "value": 0}
    assert fc.direct_command("undo the last jump in the video") == {"action": "undo_seek"}


def test_result_keeps_chapters_caption_address_and_position():
    out = fc._clean_result({"ok": True, "url": "https://www.youtube.com/watch?v=x",
                            "chapters": [{"title": "  Intro ", "start": 0}, {"title": "Mix", "start": 61.5},
                                         "junk", {"title": "bad", "start": "x"}],
                            "caption_url": "https://www.youtube.com/api/timedtext?v=x", "position": 12.3})
    assert out["chapters"] == [{"title": "Intro", "start": 0.0}, {"title": "Mix", "start": 61.5}]
    assert out["caption_url"].startswith("https://www.youtube.com/")
    assert out["position"] == 12.3


# ---------------------------------------------------------------- jump, undo, captions
def test_jump_by_chapter_seeks_and_says_the_section(bridge, monkeypatch):
    calls, script = bridge
    script[("video", "status")] = {"ok": True, "position": 40.0, "url": "https://www.youtube.com/watch?v=abc"}
    script[("video", "transcript")] = {"ok": True, "chapters": [{"title": "Intro", "start": 0},
                                                             {"title": "Mixing the dough", "start": 300}],
                                       "caption_url": ""}
    monkeypatch.setattr(fc, "_fetch_captions", lambda url: [])
    out = run("browser_firefox_video", {"action": "jump", "query": "mixing the dough"})
    goto = [c for c in calls if c[1].get("op") == "goto"]
    assert goto and goto[-1][1]["value"] == pytest.approx(298.0)       # chapter start minus the 2 s lead
    assert "Mixing the dough" in out or "chapter" in out.lower()
    assert fc._last_seek == {"time": 40.0, "url": "https://www.youtube.com/watch?v=abc"}


def test_jump_by_caption_when_no_chapter_matches(bridge, monkeypatch):
    calls, script = bridge
    script[("video", "status")] = {"ok": True, "position": 0.0, "url": "https://www.youtube.com/watch?v=abc"}
    script[("video", "transcript")] = {"ok": True, "chapters": [], "caption_url": "https://www.youtube.com/api/timedtext"}
    lines = [{"start": 2.0 * i, "text": f"we keep pouring the water into the mixer part {i}"} for i in range(40)]
    lines.append({"start": 150.0, "text": "and that is how the bridge was built"})
    monkeypatch.setattr(fc, "_fetch_captions", lambda url: lines)
    run("browser_firefox_video", {"action": "jump", "query": "how the bridge was built"})
    goto = [c for c in calls if c[1].get("op") == "goto"]
    assert goto and goto[-1][1]["value"] == pytest.approx(148.0)


def test_jump_with_no_match_seeks_nothing(bridge, monkeypatch):
    calls, script = bridge
    script[("video", "status")] = {"ok": True, "position": 5.0, "url": "u"}
    script[("video", "transcript")] = {"ok": True, "chapters": [{"title": "Intro", "start": 0}], "caption_url": ""}
    monkeypatch.setattr(fc, "_fetch_captions", lambda url: [])
    out = run("browser_firefox_video", {"action": "jump", "query": "quantum tax law"})
    assert not [c for c in calls if c[1].get("op") == "goto"]
    assert "couldn't find" in out


def test_undo_returns_to_the_position_before_the_jump(bridge, monkeypatch):
    calls, script = bridge
    url = "https://www.youtube.com/watch?v=abc"
    script[("video", "status")] = {"ok": True, "position": 40.0, "url": url}
    script[("video", "transcript")] = {"ok": True, "chapters": [{"title": "Mix", "start": 300}], "caption_url": ""}
    monkeypatch.setattr(fc, "_fetch_captions", lambda url: [])
    run("browser_firefox_video", {"action": "jump", "query": "mix"})
    calls.clear()
    script[("video", "status")] = {"ok": True, "position": 298.0, "url": url}
    run("browser_firefox_video", {"action": "undo_seek"})
    goto = [c for c in calls if c[1].get("op") == "goto"]
    assert goto and goto[-1][1]["value"] == pytest.approx(40.0)
    assert fc._last_seek == {}                                          # one undo only


def test_undo_refuses_when_the_video_changed(bridge, monkeypatch):
    calls, script = bridge
    script[("video", "status")] = {"ok": True, "position": 40.0, "url": "https://www.youtube.com/watch?v=one"}
    script[("video", "transcript")] = {"ok": True, "chapters": [{"title": "Mix", "start": 300}], "caption_url": ""}
    monkeypatch.setattr(fc, "_fetch_captions", lambda url: [])
    run("browser_firefox_video", {"action": "jump", "query": "mix"})
    script[("video", "status")] = {"ok": True, "position": 3.0, "url": "https://www.youtube.com/watch?v=two"}
    calls.clear()
    out = run("browser_firefox_video", {"action": "undo_seek"})
    assert not [c for c in calls if c[1].get("op") == "goto"]
    assert "changed" in out


def test_undo_with_no_jump_says_so(bridge):
    calls, _ = bridge
    out = run("browser_firefox_video", {"action": "undo_seek"})
    assert "no jump to undo" in out and not calls


def test_caption_fetch_refuses_other_hosts_and_never_opens_them(monkeypatch):
    opened = []
    monkeypatch.setattr(fc._OPENER, "open", lambda *a, **k: opened.append(a) or (_ for _ in ()).throw(AssertionError))
    assert fc._fetch_captions("http://www.youtube.com/api/timedtext") == []      # not https
    assert fc._fetch_captions("https://evil.example/timedtext") == []
    assert fc._fetch_captions("") == []
    assert opened == []


def test_caption_redirect_off_youtube_is_refused():
    handler = fc._YouTubeOnly()
    with pytest.raises(Exception):
        handler.redirect_request(None, None, 302, "Found", {}, "https://evil.example/x")


def test_parse_json3_keeps_timed_lines_only():
    body = {"events": [
        {"tStartMs": 1500, "segs": [{"utf8": "hello"}, {"utf8": " there\n"}]},
        {"tStartMs": 2000, "segs": [{"utf8": "  "}]},
        {"segs": [{"utf8": "no time"}]},
        "junk",
        {"tStartMs": 4000, "segs": [{"utf8": "next"}]},
    ]}
    assert vt.parse_json3(body) == [{"start": 1.5, "text": "hello there"}, {"start": 4.0, "text": "next"}]
    assert vt.parse_json3({"events": "nope"}) == []


# ---------------------------------------------------------------- tabs
def test_tab_list_and_switch_need_no_approval(bridge):
    calls, script = bridge
    ctx = Ctx(answer=False)
    run("browser_firefox_tab", {"action": "list"}, ctx)
    run("browser_firefox_tab", {"action": "switch", "n": 1}, ctx)
    assert ctx.asked == []
    assert [c[1]["action"] for c in calls] == ["list", "switch"]


def test_closing_a_tab_asks_and_declined_closes_nothing(bridge):
    calls, _ = bridge
    ctx = Ctx(answer=False)
    out = run("browser_firefox_tab", {"action": "close", "n": 2}, ctx)
    assert ctx.asked and ctx.asked[0][0] == "browser_firefox_tab"
    assert "declined" in out
    assert not calls


def test_closing_a_tab_sends_the_close_when_approved(bridge):
    calls, _ = bridge
    run("browser_firefox_tab", {"action": "close", "n": 3}, Ctx(answer=True))
    assert calls and calls[-1][1] == {"action": "close", "n": 3}


def test_closing_a_tab_is_never_always_allowed():
    from modules import hitl_server
    fc._ensure_never_always_allow()
    assert "browser_firefox_tab" in fc.NEVER_ALWAYS_TOOLS
    assert "browser_firefox_tab" in hitl_server.NEVER_ALWAYS_ALLOW


# ---------------------------------------------------------------- extension files
@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_extension_helpers_pass_their_node_tests():
    test = EXT / "test" / "video_parse_test.js"
    assert test.exists()
    r = subprocess.run(["node", str(test)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
@pytest.mark.parametrize("name", ["background.js", "content.js", "video_parse.js"])
def test_extension_scripts_parse(name):
    r = subprocess.run(["node", "--check", str(EXT / name)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_manifest_loads_the_helpers_before_the_content_script():
    m = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))
    js = m["content_scripts"][0]["js"]
    assert js.index("video_parse.js") < js.index("content.js")
