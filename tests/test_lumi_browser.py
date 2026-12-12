"""Lumi's own browser (modules/lumi_browser.py): which pages may load, the agent tools,
search through it, and the live-view routes. Playwright is faked; no Chromium starts."""

import pytest

from modules import lumi_browser as LB


def test_only_public_http_pages_load():
    assert LB.normalize_url("en.wikipedia.org/wiki/6-7") == "https://en.wikipedia.org/wiki/6-7"
    assert LB.normalize_url("http://example.com") == "http://example.com"
    for bad in ("http://127.0.0.1:5000/", "localhost:5057/notify", "http://192.168.1.4/", "http://[::1]/",
                "http://10.0.0.1", "https://printer.local/", "http://169.254.169.254/latest", "http://0.0.0.0"):
        with pytest.raises(LB.BrowserError, match="private network"):
            LB.normalize_url(bad)
    for bad in ("file:///C:/Windows/win.ini", "javascript:alert(1)", "chrome://settings"):
        with pytest.raises(LB.BrowserError):
            LB.normalize_url(bad)
    assert LB.host_allowed("www.bing.com") and not LB.host_allowed("intranet")


def test_tool_schemas_are_short_and_complete():
    for s in LB.TOOL_SCHEMAS:
        f = s["function"]
        assert f["description"].count(". ") < 2 and f["parameters"]["type"] == "object"
    assert LB.TOOL_NAMES == {"browser_click", "browser_type", "browser_scroll", "browser_back", "browser_read"}


class FakeBrowser:
    def __init__(self):
        self.calls = []

    def click(self, text):
        self.calls.append(("click", text))
        return f"Clicked \"{text}\"."

    def type(self, text, field, submit):
        self.calls.append(("type", text, field, submit))
        return "Typed."

    def scroll(self, d):
        self.calls.append(("scroll", d))
        return "Scrolled."

    def back(self):
        raise LB.BrowserError("Nothing to go back to.")

    def read(self):
        return "Page: x"


def test_run_tool_dispatches_and_turns_errors_into_tool_errors(monkeypatch):
    fake = FakeBrowser()
    monkeypatch.setattr(LB, "browser", lambda: fake)
    assert LB.run_tool("browser_click", {"text": "Skrilla"}) == 'Clicked "Skrilla".'
    LB.run_tool("browser_type", {"text": "6 7 meme", "submit": True})
    assert fake.calls[-1] == ("type", "6 7 meme", "", True)
    assert LB.run_tool("browser_back", {}) == "Error: Nothing to go back to."
    assert LB.run_tool("browser_read", {}) == "Page: x"


def test_web_search_goes_through_lumis_browser(monkeypatch):
    from modules import web_search
    fake = FakeBrowser()
    fake.search = lambda q, n: [{"title": "6-7 - Wikipedia", "href": "https://en.wikipedia.org/wiki/6-7", "body": "x"}]
    monkeypatch.setattr(LB, "browser", lambda: fake)
    monkeypatch.setattr(web_search, "_firefox_search", lambda q, n: pytest.fail("Firefox must not run"))
    assert web_search.search("6 7 meme")[0]["title"] == "6-7 - Wikipedia"

    def blocked(q, n):
        raise LB.BrowserError("Bing asked to confirm a person is searching. Open the Browser page...")
    fake.search = blocked
    with pytest.raises(web_search.SearchBlocked):
        web_search.search("x")


def test_firefox_is_only_a_fallback_when_chromium_cannot_start(monkeypatch):
    from modules import web_search
    fake = FakeBrowser()

    def cant_start(q, n):
        raise LB.BrowserError("Lumi's browser (Playwright Chromium) couldn't start. Run ...")
    fake.search = cant_start
    monkeypatch.setattr(LB, "browser", lambda: fake)
    monkeypatch.setattr(web_search, "_firefox_search", lambda q, n: [{"title": "ff"}])
    assert web_search.search("x") == [{"title": "ff"}]


def test_searchbrowser_opens_bing_in_lumis_browser_not_a_window(monkeypatch):
    from modules import web_search
    opened = []
    fake = FakeBrowser()
    fake.open = lambda url, who="lumi": opened.append((url, who))
    monkeypatch.setattr(LB, "browser", lambda: fake)
    msg = web_search.open_for_user()
    import time
    for _ in range(50):
        if opened:
            break
        time.sleep(0.02)
    assert opened == [("https://www.bing.com/", "you")]
    assert "Browser page" in msg


def test_live_view_routes(monkeypatch, live_lumi):
    b = LB.LumiBrowser()
    b.frame, b.frame_seq, b.url, b.title = b"\xff\xd8jpeg", 7, "https://en.wikipedia.org/wiki/6-7", "6-7"
    inputs = []
    b.user_input = lambda ev: inputs.append(ev) or "ok"
    monkeypatch.setattr(LB, "browser", lambda: b)

    async def scenario(live):
        r = await live.local.get("/api/browser/state")
        assert r.status == 401
        csrf = await live.register()
        st = await (await live.local.get("/api/browser/state")).json()
        assert st["seq"] == 7 and st["url"].endswith("6-7")
        r = await live.local.get("/api/browser/frame")
        assert r.status == 200 and r.headers["Content-Type"] == "image/jpeg" and await r.read() == b"\xff\xd8jpeg"
        r = await live.local.post("/api/browser/input", json={"type": "click", "x": 5, "y": 6},
                                  headers={"Origin": "http://127.0.0.1:5000"})
        assert r.status == 403 and not inputs                       # no CSRF token
        r = await live.local.post("/api/browser/input", json={"type": "click", "x": 5, "y": 6},
                                  headers={"Origin": "http://127.0.0.1:5000", "X-CSRF-Token": csrf})
        assert r.status == 200 and inputs == [{"type": "click", "x": 5, "y": 6}]
        r = await live.remote.get("/api/browser/frame")
        assert r.status in (401, 403)                               # never over the tunnel
    live_lumi(scenario)


# ----- read-only guard and watcher-driven streaming (Lumi Duet) ---------------------------------
def test_guard_lets_only_reads_out():
    for m in ("GET", "get", "HEAD", "OPTIONS", None):
        assert LB.request_allowed_when_guarded(m)
    for m in ("POST", "PUT", "DELETE", "PATCH"):
        assert not LB.request_allowed_when_guarded(m)


class _Req:
    def __init__(self, method, url="https://shop.example/checkout", nav=True):
        self.method, self.url, self._nav = method, url, nav
        self.resource_type = "document"

    def is_navigation_request(self):
        return self._nav


class _Route:
    def __init__(self, req):
        self.request, self.done = req, None

    async def abort(self, why):
        self.done = ("abort", why)

    async def continue_(self):
        self.done = ("continue",)


def test_guard_blocks_form_posts_while_lumi_works_alone():
    import asyncio
    b = LB.LumiBrowser()
    post = _Route(_Req("POST"))
    asyncio.run(b._filter_request(post))
    assert post.done == ("continue",)                     # no guard: the page works as usual
    b.set_guard("a background task is using the browser")
    post, get = _Route(_Req("POST")), _Route(_Req("GET"))
    asyncio.run(b._filter_request(post))
    asyncio.run(b._filter_request(get))
    assert post.done[0] == "abort" and get.done == ("continue",)
    assert b.guard_blocks == 1 and "blocked a POST" in b.log[-1]["text"]
    assert b.state()["guard"]
    b.set_guard("")
    assert not b.state()["guard"] and "guard off" in b.log[-1]["text"]


def test_live_view_streams_only_while_watched(monkeypatch):
    import asyncio
    b = LB.LumiBrowser()
    assert not b.watching()
    b.watch()
    assert b.watching()
    monkeypatch.setattr(LB.time, "time", lambda: b.last_watch + LB.WATCH_GRACE_S + 1)
    assert not b.watching()
    b.page = type("P", (), {"screenshot": None})()
    asyncio.run(b._snapshot())                             # nobody watching: no screenshot taken
    assert b.frame is None and b.frame_seq == 0
    assert 2 <= LB.CAST_FPS <= 4
