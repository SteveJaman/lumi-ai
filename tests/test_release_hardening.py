"""v1.0 hardening: tool deadlines, dropped model streams, the history cap, work kept off event loops."""
import asyncio
import threading
import types

import pytest

from modules import prompter as P


def _prompter():
    pr = P.Prompter.__new__(P.Prompter)
    pr.signals = types.SimpleNamespace(AI_tool="", sdk=None)
    pr.modules = []
    return pr


def test_a_hung_tool_times_out_with_an_error_the_model_can_read(monkeypatch):
    monkeypatch.setenv("LUMI_WEB_TOOL_TIMEOUT_S", "0.2")
    release = threading.Event()
    pr = _prompter()
    pr.web_search = lambda q: (release.wait(5), "late")[1]       # hangs
    try:
        out = asyncio.run(pr._dispatch_tool_call("web_search", {"query": "slow thing"}))
    finally:
        release.set()
    assert out.startswith("Error: web_search timed out after 0.2 s")
    assert P._result_looks_like_failure(out)                     # hooks and loops see a failure
    assert pr.signals.AI_tool == ""                              # the Island's tool bubble clears


def test_a_quick_tool_is_untouched_and_limits_come_from_the_environment(monkeypatch):
    pr = _prompter()
    pr.web_search = lambda q: f"results for {q}"
    assert asyncio.run(pr._dispatch_tool_call("web_search", {"query": "x"})) == "results for x"
    assert P.tool_timeout_s("web_search") == P.WEB_TOOL_TIMEOUT_S
    assert P.tool_timeout_s("read_file") == P.TOOL_TIMEOUT_S
    monkeypatch.setenv("LUMI_TOOL_TIMEOUT_S", "0")
    assert P.tool_timeout_s("read_file") == 0                    # 0 = no limit
    monkeypatch.setenv("LUMI_TOOL_TIMEOUT_S", "soon")
    assert P.tool_timeout_s("read_file") == P.TOOL_TIMEOUT_S     # nonsense: the default


def test_the_deadline_skips_exempt_work():
    async def go():
        slow = lambda: (threading.Event().wait(0.3), "done")[1]  # noqa: E731
        timed = P._TimedLoop(asyncio.get_running_loop(), "claude_code", 0.05, exempt=(slow,))
        return await timed.run_in_executor(None, slow)
    assert asyncio.run(go()) == "done"


# ── Ollama streams that drop mid-reply ──
class _Stream:
    def __init__(self, lines, error=None):
        self.lines, self.error = lines, error

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        pass

    def iter_lines(self):
        yield from self.lines
        if self.error:
            raise self.error


def _client(monkeypatch, stream):
    from modules import llm_providers as L
    monkeypatch.setattr(L.requests, "post", lambda *a, **k: stream)
    return L, L.OllamaClient("http://127.0.0.1:11434")


def test_a_reply_cut_off_mid_stream_keeps_its_text_and_says_so(monkeypatch):
    import json
    import requests
    chunk = json.dumps({"message": {"content": "Once upon a time"}}).encode()
    L, c = _client(monkeypatch, _Stream([chunk], requests.exceptions.ChunkedEncodingError("reset")))
    seen = []
    resp = c.chat([{"role": "user", "content": "story"}], model="m", on_text=seen.append)
    assert seen == ["Once upon a time"]
    assert resp.content.startswith("Once upon a time") and "connection to the model dropped" in resp.content
    assert resp.raw["done_reason"] == "dropped"


def test_a_stream_that_ends_without_done_is_not_taken_as_complete(monkeypatch):
    import json
    L, c = _client(monkeypatch, _Stream([json.dumps({"message": {"content": "Half a"}}).encode()]))
    resp = c.chat([{"role": "user", "content": "x"}], model="m", on_text=lambda p: None)
    assert resp.raw["done_reason"] == "dropped"


def test_a_stream_that_drops_before_any_text_raises(monkeypatch):
    import requests
    L, c = _client(monkeypatch, _Stream([], requests.ConnectionError("refused")))
    with pytest.raises(L.OllamaStreamDropped):
        c.chat([{"role": "user", "content": "x"}], model="m", on_text=lambda p: None)


def test_a_finished_stream_is_unchanged(monkeypatch):
    import json
    lines = [json.dumps({"message": {"content": "Hi."}}).encode(),
             json.dumps({"done": True, "done_reason": "stop", "message": {}}).encode()]
    L, c = _client(monkeypatch, _Stream(lines))
    resp = c.chat([{"role": "user", "content": "x"}], model="m", on_text=lambda p: None)
    assert resp.content == "Hi." and resp.raw["done_reason"] == "stop"


# ── the history cap ──
def test_history_never_grows_past_the_hard_cap_and_listeners_hear_about_it():
    import signals as S
    sig = S.Signals()
    sig.history = []
    told = []
    sig.on_history_change = lambda kind, start, msgs: told.append(kind)
    for i in range(S.HISTORY_HARD_CAP + 5):
        sig.history.append({"role": "user", "content": str(i)})
    assert len(sig.history) == S.HISTORY_HARD_CAP
    assert sig.history[0]["content"] == "5" and sig.history[-1]["content"] == str(S.HISTORY_HARD_CAP + 4)
    assert told[-1] == "reset"                         # indices moved: clients reload
    sig.history.extend([{"role": "user", "content": "x"}] * 3)
    assert len(sig.history) == S.HISTORY_HARD_CAP


def test_short_history_appends_as_before():
    import signals as S
    sig = S.Signals()
    sig.history = []                                   # Signals() loads the saved chat
    told = []
    sig.on_history_change = lambda kind, start, msgs: told.append((kind, start))
    sig.history.append({"role": "user", "content": "hi"})
    assert told[-1] == ("append", 0)


# ── phones: avatar battery, tap to speak, the drawer ──
import os as _os

_WEB = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "web")


def _web(name):
    return open(_os.path.join(_WEB, name), encoding="utf-8").read()


def test_avatars_stop_drawing_when_hidden_or_off_screen_and_go_easy_on_phones():
    for name in ("vrm-stage.js", "live2d-stage.js"):
        js = _web(name)
        assert "IntersectionObserver" in js and "visibilitychange" in js and "(pointer: coarse)" in js
        assert "1.25" in js                                  # lower pixel density on phones
        assert "io?.disconnect()" in js                      # cleaned up with the stage


def test_phones_get_tap_to_speak_and_sound_unlocked_by_a_tap():
    js = _web("app.js")
    assert "'🎤 Tap to speak'" in js and "'⏹ Tap to send'" in js
    assert "function unlockAudio()" in js and "_audioCtx.resume()" in js
    assert "NotAllowedError" in js                           # blocked sound asks for a tap


def test_phones_get_a_menu_drawer_and_44px_targets():
    html, css, js = _web("index.html"), _web("style.css"), _web("app.js")
    assert 'id="nav-toggle"' in html and 'aria-controls="nav"' in html
    assert "body.nav-open .app > .sidebar .nav { display: flex; }" in css
    assert "min-height: 44px !important" in css
    assert "setNavDrawer(false);" in js                      # picking a page closes it
