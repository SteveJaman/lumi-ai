"""Instant control: spoken/typed browser commands run with no model, silently, and never as someone else."""
import asyncio
import os
import time
from types import SimpleNamespace

import pytest

from modules import duplex, firefox_control as fc, instant_control as ic, prompter


@pytest.fixture
def bridge(monkeypatch):
    b = fc.Bridge()
    b._last_poll = time.time()                     # the add-on is polling: Firefox is connected
    monkeypatch.setattr(fc, "_bridge", b)
    return b


@pytest.fixture
def firefox_front(monkeypatch):
    state = {"front": True}
    monkeypatch.setattr(fc, "firefox_in_front", lambda: state["front"])
    return state


def make_prompter(result="Paused at 0:05 of 1:00."):
    p = prompter.Prompter.__new__(prompter.Prompter)
    p.signals = SimpleNamespace(history=[], last_message_time=0)
    p.ran, p.said = [], []

    async def run(name, args):
        p.ran.append((name, args))
        return result

    p._run_everyday_tool, p._push_to_tts = run, p.said.append
    return p


def handle(p, text, **entry):
    return asyncio.run(p._handle_video_command({"role": "user", "content": text, **entry}, text))


# ---- the parser ----

@pytest.mark.parametrize("said,tool,args", [
    ("pause", "browser_firefox_video", {"action": "pause"}),
    ("play", "browser_firefox_video", {"action": "play"}),
    ("go back ten seconds", "browser_firefox_video", {"action": "back", "value": 10.0}),
    ("skip forward thirty seconds", "browser_firefox_video", {"action": "forward", "value": 30.0}),
    ("go to 7:08", "browser_firefox_video", {"action": "goto", "value": 428}),
    ("go to the beginning", "browser_firefox_video", {"action": "goto", "value": 0}),
    ("mute", "browser_firefox_video", {"action": "mute"}),
    ("set speed to 1.5", "browser_firefox_video", {"action": "rate", "value": 1.5}),
    ("captions on", "browser_firefox_video", {"action": "captions", "value": 1}),
    ("scroll down", "browser_firefox_scroll", {"direction": "down", "amount": 3}),
    ("scroll up", "browser_firefox_scroll", {"direction": "up", "amount": 3}),
    ("refresh the page", "browser_firefox_tab", {"action": "reload"}),
])
def test_bare_commands_parse(said, tool, args):
    assert fc.direct_action(said, bare=True) == (tool, args)


@pytest.mark.parametrize("said", ["pause", "scroll down", "go to 7:08", "mute", "reload"])
def test_bare_commands_need_a_video_context(said):
    """Without Firefox in front or an open control session, "pause" is just a word."""
    assert fc.direct_action(said) is None


@pytest.mark.parametrize("said", [
    "stop", "start", "like", "play some music", "pause the music", "what is he talking about",
    "go to the end", "refresh my memory", "please explain scroll bars", "",
])
def test_bare_mode_never_grabs_other_requests(said):
    """"stop" cancels her, "play some music" is Spotify, and questions go to the model."""
    assert fc.direct_action(said, bare=True) is None


def test_commands_naming_the_video_still_work_anywhere():
    assert fc.direct_action("pause the video") == ("browser_firefox_video", {"action": "pause"})


# ---- the handler ----

def test_spoken_bare_command_runs_silently_with_firefox_in_front(bridge, firefox_front):
    p = make_prompter()
    assert handle(p, "pause", from_host=True, voice=True)
    assert p.ran == [("browser_firefox_video", {"action": "pause"})]
    assert p.signals.history == [] and p.said == []          # nothing written, nothing spoken


def test_typed_bare_command_is_not_run_without_a_session(bridge, firefox_front):
    """Typed text is deliberate, but a bare word with no video named only counts for voice or a session."""
    p = make_prompter()
    assert not handle(p, "pause", from_host=True)
    assert p.ran == []


def test_bare_command_ignored_when_firefox_is_not_in_front(bridge, firefox_front):
    firefox_front["front"] = False
    p = make_prompter()
    assert not handle(p, "pause", from_host=True, voice=True)
    assert p.ran == []


def test_other_people_never_run_commands(bridge, firefox_front):
    """Discord, the phone and viewer chat have no from_host: nothing runs."""
    p = make_prompter()
    assert not handle(p, "pause", voice=True)
    assert not handle(p, "pause the video")
    assert p.ran == []


def test_attachments_go_to_the_model(bridge, firefox_front):
    p = make_prompter()
    assert not handle(p, "pause", from_host=True, voice=True, attachments=[{"name": "x.png"}])
    assert p.ran == []


def test_a_successful_command_opens_a_control_session(bridge, firefox_front):
    p = make_prompter()
    firefox_front["front"] = False
    assert not handle(p, "pause", from_host=True, voice=True)          # not in front, no session
    assert handle(p, "pause the video", from_host=True)                # works anywhere, and opens one
    assert ic.session_open()
    assert handle(p, "go back ten seconds", from_host=True, voice=True)   # follow-up works with no wake word
    assert [a for _, a in p.ran] == [{"action": "pause"}, {"action": "back", "value": 10.0}]


def test_a_failed_command_is_written_and_spoken_and_opens_no_session(bridge, firefox_front):
    p = make_prompter(result="Error: The video would not start.")
    assert handle(p, "play", from_host=True, voice=True)
    assert p.said == ["The video would not start."]
    assert p.signals.history == [{"role": "assistant", "content": "The video would not start."}]
    assert not ic.session_open()


def test_acknowledge_says_done_and_silent_success_off_writes_the_result(bridge, firefox_front):
    ic.save({"acknowledge": True})
    p = make_prompter()
    assert handle(p, "pause", from_host=True, voice=True)
    assert p.said == ["Done."]
    ic.save({"acknowledge": False, "silent_success": False})
    p2 = make_prompter()
    assert handle(p2, "pause", from_host=True, voice=True)
    assert p2.signals.history == [{"role": "assistant", "content": "Paused at 0:05 of 1:00."}]


def test_the_switch_turns_the_direct_path_off(bridge, firefox_front):
    ic.save({"instant_actions": False})
    p = make_prompter()
    assert not handle(p, "pause the video", from_host=True)
    assert p.ran == []


def test_firefox_not_connected_falls_through_to_the_model(monkeypatch, firefox_front):
    monkeypatch.setattr(fc, "_bridge", fc.Bridge())        # never polled
    p = make_prompter()
    assert not handle(p, "pause", from_host=True, voice=True)


def test_an_instant_command_does_not_wait_for_her_to_stop_talking(bridge, firefox_front):
    p = make_prompter()
    p.signals.history.append({"role": "user", "content": "pause", "from_host": True, "voice": True})
    assert p._instant_waiting()
    p.signals.history[-1] = {"role": "user", "content": "tell me a story", "from_host": True, "voice": True}
    assert not p._instant_waiting()


# ---- the endpoint: a command ends your turn fast ----

def test_a_complete_command_ends_the_turn_quickly(firefox_front):
    quick = ic.command_silence_s()
    assert duplex.end_of_turn_silence("pause") == quick
    assert duplex.end_of_turn_silence("go back ten seconds") == quick
    assert quick < 0.5


def test_ordinary_speech_keeps_its_normal_endpointing(firefox_front):
    for said in ("pause and tell me why you are so slow today", "what do you think about this", "play some music"):
        assert duplex.end_of_turn_silence(said) > ic.command_silence_s()


def test_endpointing_is_normal_when_firefox_is_not_in_front_and_no_session(firefox_front):
    firefox_front["front"] = False
    assert duplex.end_of_turn_silence("pause") > ic.command_silence_s()
    ic.touch()
    assert duplex.end_of_turn_silence("pause") == ic.command_silence_s()


# ---- the settings ----

def test_defaults_and_save_round_trip(tmp_path):
    s = ic.all_settings()
    assert s["instant_actions"] is True and s["silent_success"] is True and s["acknowledge"] is False
    ok, err, new = ic.save({"control_window_s": 300, "command_silence_s": 0.5})
    assert ok and not err and new["control_window_s"] == 300 and ic.command_silence_s() == 0.5
    assert os.path.exists(ic.PATH)


def test_save_is_all_or_nothing_and_rejects_unknown_or_out_of_range():
    before = ic.all_settings()
    for bad in ({"control_window_s": 5}, {"control_window_s": 99999}, {"command_silence_s": 0.01},
                {"nope": 1}, {"acknowledge": "maybe"}):
        ok, err, _ = ic.save(bad)
        assert not ok and err
    ok, _, _ = ic.save({"acknowledge": True, "control_window_s": 5})      # one bad value rejects the lot
    assert not ok and ic.all_settings() == before


def test_environment_overrides_a_saved_value(monkeypatch):
    ic.save({"silent_success": True})
    monkeypatch.setenv("LUMI_SILENT_SUCCESS", "0")
    assert ic.silent_success() is False


def test_the_control_window_expires():
    ic.touch(now=1000.0)
    assert ic.session_open(now=1000.0 + ic.control_window_s() - 1)
    assert not ic.session_open(now=1000.0 + ic.control_window_s() + 1)
    ic.end_session()
    assert not ic.session_open(now=1000.0)


# ---- the settings routes (host only, CSRF) ----

def _srv(is_local=True, user=True, csrf=True):
    from modules import socketIO
    srv = SimpleNamespace(_is_local=lambda r: is_local, _origin_ok=lambda r: True, _current_user=lambda r: user,
                          _require_csrf=lambda r, b: (True, "") if csrf else (False, "Bad CSRF token."))
    srv._hotkeys_guard = lambda r: socketIO.SocketIOServer._hotkeys_guard(srv, r)
    return srv


class _Req:
    def __init__(self, body): self._b = body
    async def json(self): return self._b


def _call(name, srv, body=None):
    from modules import socketIO
    return asyncio.run(getattr(socketIO.SocketIOServer, name)(srv, _Req(body)))


def test_routes_refuse_remote_and_signed_out_callers():
    assert _call("_handle_instant_get", _srv(is_local=False)).status == 403
    assert _call("_handle_instant_get", _srv(user=None)).status == 401
    assert _call("_handle_instant_set", _srv(is_local=False), {"settings": {}}).status == 403


def test_set_needs_csrf_and_validates():
    import json
    assert _call("_handle_instant_set", _srv(csrf=False), {"settings": {"acknowledge": True}}).status == 403
    assert not ic.acknowledge()
    bad = _call("_handle_instant_set", _srv(), {"settings": {"control_window_s": 1}})
    assert bad.status == 400 and not json.loads(bad.body)["ok"]
    ok = _call("_handle_instant_set", _srv(), {"settings": {"acknowledge": True}})
    assert ok.status == 200 and ic.acknowledge()
    assert _call("_handle_instant_set", _srv(), {"settings": "x"}).status == 400


def test_get_and_reset_round_trip():
    import json
    ic.save({"control_window_s": 600})
    got = json.loads(_call("_handle_instant_get", _srv()).body)
    assert got["settings"]["control_window_s"] == 600 and got["defaults"]["control_window_s"] == 120
    assert "local_only" not in got["settings"]                       # no setting nothing reads
    assert _call("_handle_instant_reset", _srv(csrf=False), {}).status == 403
    assert _call("_handle_instant_reset", _srv(), {}).status == 200
    assert ic.control_window_s() == 120


# ---- a command never waits behind her reply ----

def _mic(signals):
    from modules.mic_input import MicInput
    m = MicInput.__new__(MicInput)
    m.signals = signals
    m.speculative = SimpleNamespace(on_final=lambda t: None)
    return m


class _Sig(SimpleNamespace):
    def add_message(self, role, content, **kw):
        self.history.append({"role": role, "content": content, **kw})


def test_a_command_posted_while_she_is_thinking_runs_at_once_and_queues_no_turn(bridge, firefox_front):
    """Before: _post_turn waited for AI_thinking to clear (3.9-9.2 s measured). Now the hook runs it."""
    import threading
    p = make_prompter()
    p.signals = _Sig(history=[], last_message_time=0, AI_thinking=True, new_message=False, terminate=False)
    loop = asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, daemon=True)
    t.start()
    try:
        p._loop = loop
        p.signals.instant_hook = p._instant_from_thread
        m = _mic(p.signals)
        start = time.time()
        m._post_turn("pause")                                    # returns at once even though AI_thinking is True
        assert time.time() - start < 1.0
        deadline = time.time() + 3
        while not p.ran and time.time() < deadline:
            time.sleep(0.02)
        assert p.ran == [("browser_firefox_video", {"action": "pause"})]
        assert p.signals.new_message is False                    # no second turn queued
        assert p.signals.history[-1]["content"] == "pause" and p.signals.history[-1]["voice"] is True
    finally:
        loop.call_soon_threadsafe(loop.stop)


def test_the_hook_leaves_ordinary_speech_to_the_queue(bridge, firefox_front):
    p = make_prompter()
    p._loop = SimpleNamespace(is_running=lambda: True)
    assert p._instant_from_thread("tell me about Firefox") is False


def test_no_hook_means_the_normal_post(bridge, firefox_front):
    sig = _Sig(history=[], last_message_time=0, AI_thinking=False, new_message=False, terminate=False)
    m = _mic(sig)
    m._post_turn("pause")
    assert sig.new_message is True and sig.history[-1]["content"] == "pause"


def test_a_concurrent_command_leaves_the_running_turns_feed_alone(bridge, firefox_front):
    from modules import runtime_state
    runtime_state.begin("typed")
    runtime_state.stage("inference", "", model="qwen", route="chat")
    p = make_prompter()
    assert asyncio.run(p._handle_video_command({"role": "user", "content": "pause", "from_host": True, "voice": True},
                                               "pause", concurrent=True))
    snap = runtime_state.snapshot()
    assert snap["route"] == "chat" and snap["active"] and snap["outcome"] is None   # her reply's feed is untouched


# ---- spoken lead-ins and ordinal seeks ----

@pytest.mark.parametrize("said,args", [
    ("I'll mute the video.", {"action": "mute"}),
    ("I mute the video.", {"action": "mute"}),
    ("No, play the video.", {"action": "play"}),
    ("I'll pause", {"action": "pause"}),
])
def test_lead_ins_are_read(said, args):
    assert fc.direct_action(said, bare=True) == ("browser_firefox_video", args)


@pytest.mark.parametrize("said,args", [
    ("Rewind 22nd.", {"action": "back", "value": 22.0}),
    ("skip forward 30th", {"action": "forward", "value": 30.0}),
    ("go back 20th", {"action": "back", "value": 20.0}),
])
def test_ordinal_seeks_mean_seconds(said, args):
    assert fc.direct_action(said, bare=True) == ("browser_firefox_video", args)


@pytest.mark.parametrize("said", ["No.", "I", "I'm going to mute the video.", "Somewhere in the video.",
                                  "3, 1, 10, 2, 1."])
def test_lead_ins_and_ordinals_do_not_invent_commands(said):
    assert fc.direct_action(said, bare=True) is None


def test_an_ordinal_with_a_unit_is_left_alone():
    assert fc.direct_action("rewind 22 seconds", bare=True) == ("browser_firefox_video", {"action": "back", "value": 22.0})
    assert fc.direct_action("go to 38 minutes", bare=True) == ("browser_firefox_video", {"action": "goto", "value": 2280.0})


def test_every_phrase_the_settings_page_offers_really_runs():
    import re
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "web" / "instant_control_page.js").read_text(encoding="utf-8")
    block = src.split("export const PHRASES = [", 1)[1].split("\n];", 1)[0]
    phrases = [p for row in re.findall(r"\[((?:'[^']+',?\s*)+)\]", block) for p in re.findall(r"'([^']+)'", row)]
    assert len(phrases) == 16
    assert [p for p in phrases if fc.direct_action(p, bare=True) is None] == []
    assert fc.direct_action("pause the video")            # "works any time"
