import asyncio
import threading
import time

import pytest

from modules import event_server, firefox_control as fc, hitl_server

TOKEN = "t" * 30
HOST = {"Host": "127.0.0.1:5057"}


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    b = fc.Bridge()
    monkeypatch.setattr(fc, "_bridge", b)
    monkeypatch.setattr(event_server, "extension_token", lambda: TOKEN)
    monkeypatch.setattr("modules.live_browser.host_policy", lambda h: "deny" if h == "bad.example" else "ask")
    return b


def fake_extension(b, reply, n=1):
    """Poll like the add-on and answer each command with reply(cmd)."""
    def run():
        for _ in range(n):
            cmd = b.next_command(5)
            if cmd:
                b.post_result({"id": cmd["id"], **reply(cmd)})
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def test_the_poll_real_firefox_sends_is_accepted_only_with_the_token():
    """Firefox puts no Origin on an add-on's GET, only Sec-Fetch-Site: same-origin."""
    def ask(method="GET", path="/browser/next", **h):
        return event_server.check_request(method, path, {**HOST, **{k.replace("_", "-"): v for k, v in h.items()}})
    assert ask(Sec_Fetch_Site="same-origin", X_Lumi_Token=TOKEN) is None
    assert ask(Sec_Fetch_Site="same-origin", X_Lumi_Token="wrong")[0] == 403
    for site in ("cross-site", "same-site", "none"):
        assert ask(Sec_Fetch_Site=site, X_Lumi_Token=TOKEN)[0] == 403
    assert ask(path="/health", Sec_Fetch_Site="same-origin", X_Lumi_Token=TOKEN)[0] == 403
    assert ask("POST", "/browser/result", Sec_Fetch_Site="same-origin", X_Lumi_Token=TOKEN)[0] == 403


def test_add_on_stays_awake_and_flags_protected_fields():
    import json
    import pathlib
    ext = pathlib.Path(__file__).parent.parent / "extension" / "firefox"
    m = json.loads((ext / "manifest.json").read_text(encoding="utf-8"))
    assert m["manifest_version"] == 2 and m["background"]["persistent"] is True
    assert "sensitive: true" in (ext / "content.js").read_text(encoding="utf-8")
    cap = int((ext / "background.js").read_text(encoding="utf-8").split("MAX_BODY = ")[1].split(";")[0])
    assert cap < event_server.MAX_BODY


def test_roundtrip(fresh):
    b = fresh
    b._last_poll = time.time()
    seen = []
    t = fake_extension(b, lambda c: seen.append(c) or {"ok": True, "title": "T", "url": "https://a.test/",
                                                      "text": "hello", "elements": [{"n": 1, "kind": "link", "label": "Go", "href": "https://a.test/x"}]})
    res = b.submit("open", {"url": "https://a.test/"})
    t.join(2)
    assert seen[0]["action"] == "open" and seen[0]["args"]["url"] == "https://a.test/"
    out = fc.format_result(res)
    assert "hello" in out and "[1] link: Go" in out and "untrusted" in out


def test_not_connected(fresh):
    with pytest.raises(fc.FirefoxError, match="isn't connected"):
        fresh.submit("read", {})
    assert "Pair the Lumi Firefox add-on" in asyncio.run(fc.run_tool("browser_firefox_read", {}))


def test_timeout_and_unknown_id(fresh):
    b = fresh
    b._last_poll = time.time()
    with pytest.raises(fc.FirefoxError, match="timed out"):
        b.submit("read", {}, timeout=0.2)
    assert not b._queue and not b._pending           # the late command can't run afterwards
    assert b.post_result({"id": "nope", "ok": True}) is False


def test_stale_command_failed(fresh):
    b = fresh
    b._last_poll = time.time()
    clock = [1000.0]
    b._clock = lambda: clock[0]
    b._last_poll = 1000.0
    rec = {"event": threading.Event(), "result": None, "created": 900.0}
    b._pending["x"] = rec
    b._queue.append({"id": "x", "action": "read", "args": {}})
    assert b.next_command(0) is None
    assert rec["event"].is_set() and "timed out" in rec["result"]["error"]


def test_token_and_origin_rules():
    ok = {**HOST, "X-Lumi-Token": TOKEN}
    ext = {**ok, "Origin": "moz-extension://abc"}
    for method, path in (("GET", "/browser/next"), ("POST", "/browser/result")):
        h = {**HOST, "Content-Type": "application/json"}
        assert event_server.check_request(method, path, {**h, "X-Lumi-Token": "wrong"})[0] == 403
        assert event_server.check_request(method, path, h)[0] == 403
        assert event_server.check_request(method, path, {**h, "X-Lumi-Token": TOKEN, "Origin": "moz-extension://abc"}) is None
        assert event_server.check_request(method, path, {**h, "X-Lumi-Token": TOKEN, "Origin": "https://evil.test"})[0] == 403
        assert event_server.check_request(method, path, {**h, "X-Lumi-Token": TOKEN, "Sec-Fetch-Site": "cross-site"})[0] == 403
    # other routes still refuse extension origins
    assert event_server.check_request("POST", "/notify", {**ext, "Content-Type": "application/json"})[0] == 403
    assert event_server.check_request("GET", "/health", ext)[0] == 403


def test_url_validation():
    assert fc.check_url("example.com/x") == "https://example.com/x"
    for bad in ("javascript:alert(1)", "file:///etc/passwd", "ftp://a.test", "https://user:pw@a.test/",
                "https://user@a.test/", "https://bad.example/", ""):
        with pytest.raises(fc.FirefoxError):
            fc.check_url(bad)


def test_type_guards(fresh):
    b = fresh
    b._last_poll = time.time()
    b._elements = {2: {"n": 2, "kind": "input", "label": "pw", "sensitive": True}}
    with pytest.raises(fc.FirefoxError, match="sensitive"):
        b.submit("type", {"n": 2, "text": "hello"})
    with pytest.raises(fc.FirefoxError, match="card number"):
        b.submit("type", {"n": 3, "text": "4111 1111 1111 1111"})
    assert not fc.looks_like_card("1234 5678 9012 3456") and not fc.looks_like_card("call 555-1234")


def test_click_type_confirm_gated(fresh):
    b = fresh
    b._last_poll = time.time()
    asked = []

    class Ctx:
        async def confirm(self, name, preview):
            asked.append(name)
            return False

    for tool, args in (("browser_firefox_click", {"n": 1}), ("browser_firefox_type", {"n": 1, "text": "hi"})):
        assert "declined" in asyncio.run(fc.run_tool(tool, args, Ctx()))
    assert asked == ["browser_firefox_click", "browser_firefox_type"]
    assert "declined" in asyncio.run(fc.run_tool("browser_firefox_click", {"n": 1}, None))
    for t in fc.CONFIRM_TOOLS:
        assert not hitl_server.can_always_allow(t)


def test_registered_and_schemas():
    from modules import agent_tools
    assert fc.CONFIRM_TOOLS <= agent_tools.CONFIRM_REQUIRED_TOOLS
    names = {s["function"]["name"] for s in fc.TOOL_SCHEMAS}
    assert names == set(fc._ACTION) and names <= agent_tools.EVERYDAY_TOOL_NAMES
    for s in fc.TOOL_SCHEMAS:
        f = s["function"]
        assert f["parameters"]["type"] == "object"
        assert f["description"].count(".") <= 2 and len(f["description"].split(". ")) <= 2


def test_video_controls_need_no_approval_and_check_their_values(fresh):
    b = fresh
    b._last_poll = time.time()
    seen = []
    t = fake_extension(b, lambda c: seen.append(c["args"]) or {"ok": True, "note": "Paused at 0:05 of 1:00, volume 50%."})
    assert asyncio.run(fc.run_tool("browser_firefox_video", {"action": "back"})).startswith("Paused at 0:05")
    t.join(2)
    assert seen == [{"op": "back", "value": 10.0}]
    for bad in ({"action": "explode"}, {}, {"action": "goto"}, {"action": "volume", "value": 101},
                {"action": "forward", "value": -5}, {"action": "forward", "value": "nan"}):
        assert asyncio.run(fc.run_tool("browser_firefox_video", bad)).startswith("Error: ")
    assert not b._queue


def test_video_failure_is_reported(fresh):
    fresh._last_poll = time.time()
    fake_extension(fresh, lambda c: {"ok": False, "error": "the video is NOT playing"})
    assert asyncio.run(fc.run_tool("browser_firefox_video", {"action": "play"})) == "Error: the video is NOT playing"


@pytest.mark.parametrize("yes", [True, False])
@pytest.mark.parametrize("tool,extra", [("browser_firefox_like", {}), ("browser_firefox_video", {"action": "like"})])
def test_like_asks_with_the_video_named_and_sends_only_that_video(fresh, yes, tool, extra):
    fresh._last_poll = time.time()
    seen, asked = [], []
    fake_extension(fresh, lambda c: seen.append(c) or {"ok": True, "title": "Cats", "url": "https://www.youtube.com/watch?v=abc"}, 2)

    class Ctx:
        async def confirm(self, name, preview):
            asked.append((name, preview["video"]))
            assert [c["action"] for c in seen] == ["video"]      # nothing was liked before the answer
            return yes

    out = asyncio.run(fc.run_tool(tool, {**extra, "url": "https://www.youtube.com/watch?v=other"}, Ctx()))
    assert asked == [("browser_firefox_like", "Cats")]
    assert ("declined" in out) is (not yes)
    likes = [c["args"] for c in seen if c["action"] == "like"]
    assert likes == ([{"url": "https://www.youtube.com/watch?v=abc"}] if yes else [])


@pytest.mark.parametrize("said,args", [
    ("Pause the video in my Firefox", {"action": "pause"}),
    ("Hey Lumi, can you pause the YouTube video please?", {"action": "pause"}),
    ("play the video", {"action": "play"}),
    ("resume my youtube video", {"action": "play"}),
    ("skip ahead 30 seconds on youtube", {"action": "forward", "value": 30}),
    ("Skip the video forward 1 minute and 30 seconds", {"action": "forward", "value": 90}),
    ("go back ten seconds in the video", {"action": "back", "value": 10}),
    ("rewind the video 2 minutes", {"action": "back", "value": 120}),
    ("rewind the video", {"action": "back"}),
    ("go to 1:02:03 in the video", {"action": "goto", "value": 3723}),
    ("jump to 2 minutes in this video", {"action": "goto", "value": 120}),
    ("turn the video volume down to 20", {"action": "volume", "value": 20}),
    ("set the volume of the video to 50%", {"action": "volume", "value": 50}),
    ("mute the youtube video", {"action": "mute"}),
    ("unmute the video", {"action": "unmute"}),
    ("make the video full screen", {"action": "fullscreen"}),
    ("exit full screen on youtube", {"action": "exit_fullscreen"}),
    ("like this video", {"action": "like"}),
])
def test_clear_video_commands_skip_the_model(said, args):
    assert fc.direct_command(said) == args


@pytest.mark.parametrize("said", [
    "pause", "pause the music", "pause my spotify", "play video games with me", "play lofi on youtube",
    "I like this video", "do you like this video?", "pause the video and open my email", "don't pause the video",
    "what is this video about", "should I stop the video?", "play a video about cats", "turn the video volume to 900", "",
])
def test_anything_else_goes_to_the_model(said):
    assert fc.direct_command(said) is None


def test_video_command_runs_without_a_model_and_stays_quiet(fresh):
    from types import SimpleNamespace
    from modules import prompter
    p = prompter.Prompter.__new__(prompter.Prompter)
    p.signals = SimpleNamespace(history=[], last_message_time=0)
    ran, said = [], []
    result = ["Paused at 0:05 of 1:00, volume 50%.\nTitle: x\nURL: y"]

    async def run(name, args):
        ran.append((name, args))
        return result[0]

    p._run_everyday_tool, p._push_to_tts = run, said.append
    handle = lambda text, **e: asyncio.run(p._handle_video_command({"role": "user", "content": text, **e}, text))
    assert not handle("pause the video", from_host=True)             # Firefox isn't connected
    fresh._last_poll = time.time()
    assert not handle("pause the video")                             # not from this PC (Discord, phone)
    assert not handle("what's the video about", from_host=True)
    assert not ran and not p.signals.history
    assert handle("Pause the video in my Firefox", from_host=True)
    assert ran == [("browser_firefox_video", {"action": "pause"})]
    assert p.signals.history == []                                   # a command that worked is silent
    assert said == []                                                # she doesn't talk over the video
    result[0] = "Error: The video would not start."
    assert handle("play the video", from_host=True) and said == ["The video would not start."]
    assert p.signals.history == [{"role": "assistant", "content": "The video would not start."}]   # a failure is written


def test_spoken_result():
    assert fc.spoken("Error: X. The user can allow it.") == "X. You can allow it."
    assert fc.spoken("The user declined to allow this action.") == "Okay, I won't."
