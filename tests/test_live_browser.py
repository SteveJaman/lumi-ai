"""v1.3 Milestone 4: the live interactive browser view (modules/live_browser.py).

A mocked browser and page: no Chromium. The live card, the stream rate, the domain policy,
password and submit refusals, the session timeout and the user's actions from the card."""
import asyncio
import json

import pytest

from modules import chat_cards as cc
from modules import live_browser as LV
from modules import lumi_browser as LB


class FakeBrowser:
    def __init__(self):
        self.url = "https://en.wikipedia.org/wiki/Cat"
        self.title = "Cat"
        self.frame = b"\xff\xd8jpeg-1"
        self.frame_seq = 1
        self.watched = 0
        self.inputs = []
        self.notes = []

    def watch(self):
        self.watched += 1

    def user_input(self, ev):
        self.inputs.append(ev)
        return "ok"

    def _note(self, text, who="lumi"):
        self.notes.append((who, text))


@pytest.fixture
def live(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_LIVE_BROWSER", "1")
    monkeypatch.setenv("LUMI_CHAT_CARDS", "1")
    monkeypatch.delenv("LUMI_LIVE_BROWSER_FPS", raising=False)
    monkeypatch.delenv("LUMI_LIVE_BROWSER_MAX_SESSION_MIN", raising=False)
    cc.reset_for_tests(str(tmp_path / "tasks" / "chat_cards.json"))
    LV.reset_for_tests()
    LV._path_override = str(tmp_path / "tasks" / "browser_domains.json")
    fake = FakeBrowser()
    monkeypatch.setattr(LB, "browser", lambda: fake)
    events = []
    LV.session().emitter = lambda ev, payload: events.append((ev, payload))
    yield fake, events, tmp_path
    cc.reset_for_tests()
    LV.reset_for_tests()


class FakePrompter:
    def __init__(self, answer=True):
        self.answer, self.asked = answer, []

    async def _confirm(self, tool, preview, **kw):
        self.asked.append((tool, preview))
        return self.answer


def run_call(prompter, name, args, result="done"):
    ran = []

    async def call():
        ran.append(1)
        return result

    out = asyncio.run(LV.run(prompter, name, args, call))
    return out, ran


def write_domains(tmp_path, **lists):
    p = tmp_path / "tasks"
    p.mkdir(exist_ok=True)
    (p / "browser_domains.json").write_text(json.dumps(lists), encoding="utf-8")


# ---------- switches ----------
def test_off_is_the_old_behaviour(monkeypatch, live):
    fake, events, tmp_path = live
    monkeypatch.setenv("LUMI_LIVE_BROWSER", "0")
    pr = FakePrompter(answer=False)
    out, ran = run_call(pr, "browser_click", {"text": "Buy"}, "Clicked.")
    assert out == "Clicked." and ran and not pr.asked           # no policy, no approval
    assert not LV.session().active() and cc.recent() == []      # no card
    assert LV.session().pump_once(1000.0) is None and events == []   # no frames
    assert LV.host_denied("evil.example") is False


def test_fps_is_clamped(monkeypatch):
    for raw, want in (("3", 3), ("0", 1), ("99", 5), ("-2", 1), ("x", 3), ("2.9", 2)):
        monkeypatch.setenv("LUMI_LIVE_BROWSER_FPS", raw)
        assert LV.fps() == want
    monkeypatch.delenv("LUMI_LIVE_BROWSER_FPS")
    assert LV.fps() == 3


def test_defaults_off(monkeypatch):
    monkeypatch.delenv("LUMI_LIVE_BROWSER", raising=False)
    assert LV.enabled() is False
    monkeypatch.setenv("LUMI_LIVE_BROWSER", "1")
    assert LV.enabled() is True


# ---------- the card ----------
def test_a_model_call_opens_a_browser_card_and_shows_who_controls(live):
    fake, events, _ = live
    seen = []

    async def call():
        card = cc.recent()[-1]
        seen.append((card["kind"], card["state"], card["data"]["acting"], card["actions"]))
        return "x"

    asyncio.run(LV.run(FakePrompter(), "browser_scroll", {"direction": "down"}, call))
    assert seen == [("browser", "running", True, ["takeover", "close"])]       # "Lumi is controlling"
    card = cc.recent()[-1]
    assert card["data"]["acting"] is False and card["data"]["url"].endswith("/Cat")
    assert card["title"] == "Lumi's browser"
    assert "browser" in cc.KINDS and cc.KINDS[:5] == ("approval", "task", "timer", "image", "coop")


def test_card_never_holds_frames_or_storage(live):
    fake, events, tmp_path = live
    run_call(FakePrompter(), "browse_url", {"url": "https://en.wikipedia.org/wiki/Cat"})
    s = LV.session()
    s.heartbeat(100.0)
    assert s.pump_once(100.0) == "frame"
    saved = (tmp_path / "tasks" / "chat_cards.json").read_text(encoding="utf-8")
    assert "jpeg" not in saved and "cookie" not in saved.lower() and "storage" not in saved.lower()
    assert set(cc.recent()[-1]["data"]) == {"url", "title", "controller", "acting", "busy", "fps",
                                            "started_at", "ends_at"}
    assert set(events[-1][1]) == {"card_id", "url", "title", "acting", "controller", "busy", "seq", "jpeg"}


def test_takeover_handback_close(live):
    fake, events, _ = live
    run_call(FakePrompter(), "browser_read", {})
    cid = LV.session().card_id
    card = cc.get(cid)
    assert cc.act(cid, "takeover") == {"ok": True}
    card = cc.get(cid)
    assert card["data"]["controller"] == "you" and card["actions"] == ["handback", "close"]
    out, ran = run_call(FakePrompter(), "browser_click", {"text": "x"})      # model is blocked meanwhile
    assert out == LV.TAKEN_OVER and not ran
    assert cc.act(cid, "handback") == {"ok": True}
    assert cc.get(cid)["data"]["controller"] == "lumi"
    assert cc.act(cid, "close") == {"ok": True}
    assert cc.get(cid)["state"] == "ended" and cc.get(cid)["actions"] == []
    assert not LV.session().active()
    assert cc.act(cid, "close")["ok"] is False                                # gone


def test_ended_card_after_restart(live, tmp_path):
    run_call(FakePrompter(), "browser_read", {})
    cc.reset_for_tests(str(tmp_path / "tasks" / "chat_cards.json"))          # a new process reads the file
    card = cc.recent()[-1]
    assert card["kind"] == "browser" and card["state"] == "ended"


# ---------- the stream ----------
def test_frames_are_rate_limited_and_only_while_watched(live):
    fake, events, _ = live
    run_call(FakePrompter(), "browser_read", {})
    s = LV.session()
    assert s.pump_once(10.0) is None and events == []          # nobody is watching yet
    s.heartbeat(10.0)
    assert s.pump_once(10.0) == "frame" and fake.watched
    fake.frame_seq = 2
    assert s.pump_once(10.1) != "frame"                        # 3 fps: not before 1/3 s
    assert s.pump_once(10.34) == "frame"
    frames = [e for e in events if e[0] == "live_browser_frame" and "jpeg" in e[1]]
    assert len(frames) == 2
    # many pumps in one second never exceed fps frames
    events.clear()
    t = 20.0
    s.heartbeat(t)
    for i in range(100):
        fake.frame_seq += 1
        s.pump_once(t + i * 0.01)
    assert len([e for e in events if "jpeg" in e[1]]) <= LV.fps() + 1
    # a still page sends keep-alives (so the card can tell a drop), not frames
    events.clear()
    s.heartbeat(t + 5.0)
    s.last_seq = fake.frame_seq
    assert s.pump_once(t + 6.5) == "keepalive" and "jpeg" not in events[-1][1]
    # the heartbeat lapsing stops everything
    events.clear()
    assert s.pump_once(t + 100) is None and events == []


def test_fps_env_changes_the_limit(live, monkeypatch):
    fake, events, _ = live
    monkeypatch.setenv("LUMI_LIVE_BROWSER_FPS", "1")
    run_call(FakePrompter(), "browser_read", {})
    s = LV.session()
    s.heartbeat(50.0)
    assert s.pump_once(50.0) == "frame"
    fake.frame_seq += 1
    assert s.pump_once(50.6) != "frame" and s.pump_once(51.0) == "frame"


def test_session_timeout_closes_the_view(live, monkeypatch):
    fake, events, _ = live
    monkeypatch.setenv("LUMI_LIVE_BROWSER_MAX_SESSION_MIN", "1")
    run_call(FakePrompter(), "browser_read", {})
    s = LV.session()
    cid, t0 = s.card_id, s.started
    s.heartbeat(t0 + 30)
    assert s.pump_once(t0 + 30) == "frame"
    events.clear()
    s.heartbeat(t0 + 61)
    assert s.pump_once(t0 + 61) is None
    card = cc.get(cid)
    assert card["state"] == "ended" and "1 min" in card["note"] and not s.active() and events == []
    # the next model call opens a fresh view
    run_call(FakePrompter(), "browser_read", {})
    assert s.card_id and s.card_id != cid


# ---------- domain policy ----------
def test_unlisted_domain_asks_and_decline_means_not_performed(live):
    pr = FakePrompter(answer=False)
    out, ran = run_call(pr, "browse_url", {"url": "https://shop.example.com/cart"})
    assert not ran and "declined" in out
    assert pr.asked[0][0] == "browser_domain" and pr.asked[0][1]["domain"] == "shop.example.com"
    assert not LV.session().active()                      # nothing happened, no card


def test_unlisted_domain_approved_runs(live):
    pr = FakePrompter(answer=True)
    out, ran = run_call(pr, "browse_url", {"url": "https://shop.example.com/cart"}, "page")
    assert ran and out == "page" and len(pr.asked) == 1


def test_click_and_type_on_unlisted_page_ask(live):
    fake, _, _ = live
    fake.url = "https://shop.example.com/cart"
    for name, args in (("browser_click", {"text": "Pay"}), ("browser_type", {"text": "hi"})):
        pr = FakePrompter(answer=False)
        out, ran = run_call(pr, name, args)
        assert not ran and "declined" in out and pr.asked[0][0] == "browser_domain"


def test_allowlisted_domain_does_not_ask(live):
    fake, _, tmp_path = live
    write_domains(tmp_path, allow=["example.com"], deny=[])
    pr = FakePrompter(answer=False)
    out, ran = run_call(pr, "browse_url", {"url": "https://shop.example.com/x"})   # subdomain of an allowed one
    assert ran and not pr.asked
    out, ran = run_call(pr, "browse_url", {"url": "https://wikipedia.org"})        # the built-in list is replaced
    assert not ran and pr.asked


def test_deny_list_wins_over_allow_and_never_asks(live):
    fake, _, tmp_path = live
    write_domains(tmp_path, allow=["bad.example"], deny=["bad.example"])
    pr = FakePrompter(answer=True)
    out, ran = run_call(pr, "browse_url", {"url": "https://www.bad.example/"})
    assert not ran and not pr.asked and out.startswith("Error:") and "deny list" in out
    assert LV.host_denied("bad.example") and LV.host_denied("x.bad.example") and not LV.host_denied("notbad.example")


def test_search_and_read_tools_are_not_domain_gated(live):
    pr = FakePrompter(answer=False)
    for name, args in (("web_search", {"query": "cats"}), ("browser_read", {}), ("browser_scroll", {"direction": "down"}),
                       ("browser_back", {})):
        out, ran = run_call(pr, name, args)
        assert ran and not pr.asked


def test_private_hosts_stay_refused_whatever_the_lists_say(live):
    fake, _, tmp_path = live
    write_domains(tmp_path, allow=["127.0.0.1", "localhost"], deny=[])
    assert not LB.host_allowed("127.0.0.1") and not LB.host_allowed("localhost")
    with pytest.raises(LB.BrowserError):
        LB.normalize_url("http://127.0.0.1:5057/notify")


def test_bad_domains_file_falls_back_to_defaults(live):
    fake, _, tmp_path = live
    (tmp_path / "tasks").mkdir(exist_ok=True)
    (tmp_path / "tasks" / "browser_domains.json").write_text("{nope", encoding="utf-8")
    assert LV.host_policy("en.wikipedia.org") == "allow" and LV.host_policy("x.example") == "ask"


# ---------- password fields and submits (the page is mocked) ----------
class FakeLocator:
    def __init__(self, answers):
        self.answers = answers
        self.js = []

    async def evaluate(self, js):
        self.js.append(js)
        return self.answers.get(js, False)


class FakePage:
    def __init__(self, active_is_password=False):
        self.active_is_password = active_is_password

    async def evaluate(self, js, *a):
        return self.active_is_password


def _bare_browser():
    b = LB.LumiBrowser()
    return b


def test_typing_into_a_password_field_is_refused(live):
    b = _bare_browser()
    loc = FakeLocator({LV.PASSWORD_JS: True})
    with pytest.raises(LB.BrowserError, match="password"):
        asyncio.run(b._live_password_gate(loc))
    b.page = FakePage(active_is_password=True)
    with pytest.raises(LB.BrowserError, match="password"):
        asyncio.run(b._live_password_gate(None))
    asyncio.run(b._live_password_gate(FakeLocator({})))              # an ordinary box is fine
    b.page = FakePage(False)
    asyncio.run(b._live_password_gate(None))


def test_password_check_is_off_when_the_view_is_off(live, monkeypatch):
    monkeypatch.setenv("LUMI_LIVE_BROWSER", "0")
    b = _bare_browser()
    asyncio.run(b._live_password_gate(FakeLocator({LV.PASSWORD_JS: True})))


def test_form_submit_asks_and_a_decline_sends_nothing(live, monkeypatch):
    b = _bare_browser()
    asked = []

    async def deny(what):
        asked.append(what)
        return False

    monkeypatch.setattr(LV, "confirm_submit", deny)
    loc = FakeLocator({LV.SUBMIT_CLICK_JS: True})
    with pytest.raises(LB.BrowserError, match="didn't approve"):
        asyncio.run(b._live_submit_gate(loc, "click \"Pay\" (submits a form)"))
    assert asked and "Pay" in asked[0]

    async def allow(what):
        return True

    monkeypatch.setattr(LV, "confirm_submit", allow)
    asyncio.run(b._live_submit_gate(loc, "x"))
    monkeypatch.setattr(LV, "confirm_submit", deny)
    asyncio.run(b._live_submit_gate(FakeLocator({}), "plain link click"))     # not a submit: no ask


def test_submit_and_domain_approvals_are_never_always_allowed():
    from modules import hitl_server
    assert not hitl_server.can_always_allow("browser_domain") and not hitl_server.can_always_allow("browser_submit")


def test_confirm_submit_without_an_approval_server_is_a_no(monkeypatch):
    from modules import hitl_server

    class S:
        _loop = None
    monkeypatch.setattr(hitl_server, "_server", S())
    assert asyncio.run(LV.confirm_submit("x")) is False


# ---------- the user's actions from the card ----------
def test_user_actions_need_take_over_then_reach_the_same_path(live):
    fake, _, _ = live
    run_call(FakePrompter(), "browser_read", {})
    s = LV.session()
    with pytest.raises(LB.BrowserError, match="Take over"):
        s.user_input({"type": "click", "x": 5, "y": 6})
    assert fake.inputs == []
    cc.act(s.card_id, "takeover")
    for ev in ({"type": "click", "x": 5, "y": 6}, {"type": "text", "text": "hi"}, {"type": "scroll", "dy": 120},
               {"type": "navigate", "url": "https://example.com"}):
        assert s.user_input(ev) == "ok"
    assert [e["type"] for e in fake.inputs] == ["click", "text", "scroll", "navigate"]
    cc.act(s.card_id, "close")
    with pytest.raises(LB.BrowserError, match="ended"):
        s.user_input({"type": "click", "x": 1, "y": 1})


def test_the_live_input_route_is_host_only_with_csrf(live, monkeypatch):
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    fake, _, _ = live
    run_call(FakePrompter(), "browser_read", {})
    cc.act(LV.session().card_id, "takeover")

    class Srv:
        sio = None
        local, user, origin, csrf = True, True, True, True

        def _current_user(self, request): return "u" if self.user else None
        def _is_local(self, request): return self.local
        def _origin_ok(self, request): return self.origin
        def _require_csrf(self, request, body): return (True, None) if self.csrf else (False, "Missing CSRF token.")
        def _emit_room_threadsafe(self, *a): pass

    srv = Srv()
    import modules.socketIO as sio_mod
    monkeypatch.setattr(sio_mod, "_json_error", lambda status, msg: web.json_response({"error": msg}, status=status), raising=False)

    async def go():
        app = web.Application()
        LV.install_routes(app.router, srv)
        async with TestClient(TestServer(app)) as c:
            cid = LV.session().card_id
            body = {"card_id": cid, "type": "click", "x": 1, "y": 2}
            r = await c.post("/api/browser/live/input", json=body)
            assert r.status == 200 and fake.inputs[-1] == {"type": "click", "x": 1, "y": 2}
            srv.local = False
            assert (await c.post("/api/browser/live/input", json=body)).status == 403
            srv.local, srv.csrf = True, False
            assert (await c.post("/api/browser/live/input", json=body)).status == 403
            srv.csrf, srv.user = True, False
            assert (await c.post("/api/browser/live/input", json=body)).status == 401
            srv.user = True
            assert (await c.post("/api/browser/live/input", json={**body, "card_id": "stale"})).status == 409
            monkeypatch.setenv("LUMI_LIVE_BROWSER", "0")
            assert (await c.post("/api/browser/live/input", json=body)).status == 404
    asyncio.run(go())


def test_tool_exposure_is_unchanged():
    """Chat mode still has no click/type/scroll tools; only the harness path adds them (prompter)."""
    assert LB.TOOL_NAMES == {"browser_click", "browser_type", "browser_scroll", "browser_back", "browser_read"}
    import inspect
    from modules import prompter
    src = inspect.getsource(prompter)
    assert src.count("lumi_browser.TOOL_SCHEMAS") == 1
