"""Lumi's own browser: one headless Chromium that she drives, streamed live to the web app.

No window ever opens on your desktop. Everything Lumi does on the web (the `web_search`
and `browse_url` tools, `browser_click` / `browser_type` / `browser_scroll` /
`browser_back`, chat-mode lookups that fall back to a real browser, the finance and
everyday helpers that read pages) runs in this one tab, and its screen is sent to the
web app's Browser page as it changes (Chrome's screencast), with a log of her actions.
On that page you can also click and type in it yourself, e.g. to pass a "verify you're
human" check, which used to need a visible Firefox ("!searchbrowser").

Profile: data/lumi_browser/ (her own; none of your sign-ins, not committed). Downloads
are off, and only http(s) pages on public hosts load: localhost, LAN and other private
addresses are refused, for navigation and for every request a page makes.

Playwright objects belong to the event loop that made them, so the browser lives on one
loop on its own thread; the sync functions below hand work to it and wait. It starts on
first use and closes after IDLE_CLOSE_S without anything to do.
"""

from __future__ import annotations

import asyncio
import base64
import collections
import ipaddress
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode, urlparse

from constants import DATA_ROOT

PROFILE_DIR = os.path.join(DATA_ROOT, "lumi_browser")
VIEWPORT = {"width": 1280, "height": 800}
NAV_TIMEOUT_MS = 30000
CALL_TIMEOUT_S = 90
IDLE_CLOSE_S = 15 * 60
WATCH_GRACE_S = 5             # the live view keeps streaming this long after the last poll
CAST_FPS = 4                  # at most this many frames a second (Chromium paints at 60)
MAX_TEXT = 6000
BING = "https://www.bing.com/search"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/141.0.0.0 Safari/537.36")
BLOCKED_RE = re.compile(r"captcha|verify you are (a )?human|unusual traffic|are you a robot", re.I)


def _int_arg(ev, key):
    """A whole number from the live view's input, or BrowserError (never a 500)."""
    try:
        v = float(ev.get(key, 0) or 0)
        if v != v or v in (float("inf"), float("-inf")):
            raise ValueError
        return int(v)
    except (TypeError, ValueError):
        raise BrowserError(f"Bad {key} value.") from None


class BrowserError(Exception):
    """A message safe to show the user or the model."""


# ===============================================================
# Which pages may load
# ===============================================================
_BLOCKED_HOSTS = {"localhost", "localhost.localdomain", "ip6-localhost", "0.0.0.0", "metadata.google.internal"}


def host_allowed(host: str) -> bool:
    host = (host or "").strip("[]").lower().rstrip(".")
    if not host or host in _BLOCKED_HOSTS or host.endswith((".local", ".internal", ".localhost", ".lan", ".home")):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." in host                        # a public-looking name
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified)


def normalize_url(url: str) -> str:
    """A loadable http(s) URL, or BrowserError. Bare domains get https://."""
    u = str(url or "").strip()
    if not u:
        raise BrowserError("No URL given.")
    u = re.sub(r"^file:/+", "", u, flags=re.I)
    if not re.match(r"^[a-z][a-z0-9+.-]*://", u, re.I):
        rel = re.split(r"[?#]", u)[0].strip("/\\")
        if ".." not in rel and ":" not in rel and re.search(r"[/\\]", rel) and os.path.exists(
                os.path.join(os.path.dirname(DATA_ROOT), rel)):
            raise BrowserError(f"{rel} is a file or folder on this PC, not a web page. Open it with read_file or list_dir.")
        u = "https://" + u.lstrip("/")
    p = urlparse(u)
    if p.scheme not in ("http", "https"):
        raise BrowserError("Only http and https pages can be opened.")
    if not host_allowed(p.hostname or ""):
        raise BrowserError("That address is on this computer or a private network, so Lumi's browser won't open it.")
    return u


def search_url(query: str) -> str:
    return BING + "?" + urlencode({"q": " ".join(str(query or "").split())[:300], "setlang": "en"})


# ===============================================================
# Page reading
# ===============================================================
# The page's main text: an <article>/<main> (or Wikipedia's content) if there is one, else
# the body, without navigation, scripts and footers.
_READ_JS = r"""
() => {
  const pick = document.querySelector('#mw-content-text, article, main, [role=main]') || document.body;
  if (!pick) return '';
  const clone = pick.cloneNode(true);
  clone.querySelectorAll('script, style, noscript, nav, footer, header, aside, form, svg, iframe, ' +
    '.mw-editsection, .navbox, .reflist, .references, [role=navigation], [aria-hidden=true]')
    .forEach(n => n.remove());
  const text = (clone.innerText || clone.textContent || '');
  return text.replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
}
"""

# Master Duel Meta's tier list: the deck names are what matter, not the article.
_TIER_JS = r"""
() => Array.from(document.querySelectorAll('h2, h3, [class*="tier"], [class*="deck"], [class*="power"]'))
  .map(el => el.innerText.trim()).filter(t => t.length > 0 && t.length < 80).join('\n')
"""

_SERP_JS = r"""
() => [...document.querySelectorAll('#b_results > li.b_algo')].map(li => {
  const a = li.querySelector('h2 a');
  const body = li.querySelector('.b_caption p, p.b_lineclamp2, p.b_lineclamp3, p.b_lineclamp4, .b_algoSlug, p');
  return { title: a ? a.innerText.trim() : '', href: a ? a.href : '', body: body ? body.innerText.trim() : '' };
})
"""

# Clickable things with their visible text, for browser_click by text.
_CLICKABLE = "a, button, [role=button], [role=link], input[type=submit], input[type=button], summary, [onclick]"


def clip(text: str, limit: int = MAX_TEXT) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit] + "\n... [page text truncated]"


# ===============================================================
# The browser
# ===============================================================
class LumiBrowser:
    def __init__(self):
        self._loop = None
        self._thread = None
        self._lock = threading.Lock()
        self._pw = None
        self.context = None
        self.page = None
        self._cdp = None
        # Live view state (read by the web routes from other threads).
        self.frame: Optional[bytes] = None
        self.frame_seq = 0
        self.url = ""
        self.title = ""
        self.busy = ""                     # what Lumi is doing right now, "" when idle
        self.log = collections.deque(maxlen=40)
        self.last_used = 0.0
        self.blocked = False               # the page is a bot check
        # Read-only guard (Lumi Duet): while a background task drives the browser alone, any
        # request that isn't GET/HEAD/OPTIONS is blocked, so no form is ever submitted.
        self.guard = ""                    # why the guard is on ("" = off)
        self.guard_blocks = 0
        # The live view streams only while someone watches (web Browser/Tasks page, Island).
        self.last_watch = 0.0

    # ---- loop on its own thread ----
    def _ensure_loop(self):
        with self._lock:
            if self._loop is not None and self._thread is not None and self._thread.is_alive():
                return self._loop
            loop = asyncio.new_event_loop()
            ready = threading.Event()

            def run():
                asyncio.set_event_loop(loop)
                ready.set()
                loop.run_forever()

            self._thread = threading.Thread(target=run, name="lumi-browser", daemon=True)
            self._thread.start()
            ready.wait(5)
            self._loop = loop
            loop.call_soon_threadsafe(lambda: loop.create_task(self._idle_watch()))
            loop.call_soon_threadsafe(lambda: loop.create_task(self._cast_watch()))
            return loop

    def _call(self, coro_fn, *args, timeout=CALL_TIMEOUT_S):
        loop = self._ensure_loop()
        fut = asyncio.run_coroutine_threadsafe(self._guarded(coro_fn, *args), loop)
        try:
            return fut.result(timeout)
        except TimeoutError:
            fut.cancel()
            raise BrowserError("The browser took too long.")

    async def _guarded(self, coro_fn, *args):
        """Run one action; if the browser died, relaunch once and retry."""
        self.last_used = time.time()
        try:
            await self._open()
            return await coro_fn(*args)
        except BrowserError:
            raise
        except Exception as e:
            if not _dead(e):
                raise BrowserError(f"{type(e).__name__}: {str(e).splitlines()[0][:200]}")
            self._note(f"browser restarted ({type(e).__name__})")
            await self._close()
            await self._open()
            return await coro_fn(*args)
        finally:
            self.busy = ""
            self.last_used = time.time()

    async def _idle_watch(self):
        while True:
            await asyncio.sleep(30)
            if self.context is not None and not self.busy and time.time() - self.last_used > IDLE_CLOSE_S:
                self._note("closed after being idle")
                await self._close()

    def watching(self) -> bool:
        return time.time() - self.last_watch < WATCH_GRACE_S

    def watch(self):
        """Someone is looking at the live view (called by each poll). Starts the stream if the
        browser is open; it stops WATCH_GRACE_S after the last poll."""
        self.last_watch = time.time()
        loop = self._loop
        if loop is not None and self.context is not None and self._cdp is None:
            try:
                asyncio.run_coroutine_threadsafe(self._start_screencast(), loop)
            except RuntimeError:
                pass

    async def _cast_watch(self):
        while True:
            await asyncio.sleep(1)
            try:
                if self._cdp is not None and not self.watching():
                    await self._stop_screencast()
            except Exception:
                pass

    def set_guard(self, why: str):
        """Turn the read-only guard on (why) or off ("")."""
        if why and not self.guard:
            self._note(f"read-only: {why}")
        elif not why and self.guard:
            self._note("read-only guard off")
        self.guard = why or ""

    # ---- launch / close ----
    async def _open(self):
        if self.context is not None and self.page is not None and not self.page.is_closed():
            return
        if self._pw is None:
            from playwright.async_api import async_playwright
            self._pw = await async_playwright().start()
        if self.context is None:
            os.makedirs(PROFILE_DIR, exist_ok=True)
            try:
                self.context = await self._pw.chromium.launch_persistent_context(
                    PROFILE_DIR, headless=True, viewport=VIEWPORT, user_agent=UA, locale="en-US",
                    accept_downloads=False, args=["--disable-blink-features=AutomationControlled"])
            except Exception as e:
                raise BrowserError("Lumi's browser (Playwright Chromium) couldn't start. Run "
                                   "`python -m playwright install chromium` in the lumi environment. "
                                   f"({type(e).__name__})")
            await self.context.route("**/*", self._filter_request)
            self.context.on("page", self._on_popup)
            self._note("browser started")
        pages = [p for p in self.context.pages if not p.is_closed()]
        self.page = pages[0] if pages else await self.context.new_page()
        for extra in pages[1:]:
            await extra.close()
        await self._start_screencast()

    async def _close(self):
        for closer in (lambda: self.context.close() if self.context else None,
                       lambda: self._pw.stop() if self._pw else None):
            try:
                r = closer()
                if asyncio.iscoroutine(r):
                    await asyncio.wait_for(r, 10)
            except Exception:
                pass
        self.context = self.page = self._pw = self._cdp = None

    async def _filter_request(self, route):
        try:
            req = route.request
            host = urlparse(req.url).hostname or ""
            scheme = urlparse(req.url).scheme
            if scheme in ("http", "https", "ws", "wss") and not host_allowed(host):
                await route.abort("blockedbyclient")
                return
            if req.is_navigation_request():
                from modules import live_browser
                if live_browser.host_denied(host):      # v1.3 M4: the deny list also covers redirects
                    self._note(f"blocked {host} (on your browser deny list)")
                    await route.abort("blockedbyclient")
                    return
            if self.guard and not request_allowed_when_guarded(req.method):
                self.guard_blocks += 1
                if req.is_navigation_request() or req.resource_type in ("document", "form"):
                    self._note(f"blocked a {req.method} to {host} (read-only while Lumi works alone)")
                await route.abort("blockedbyclient")
                return
        except Exception:
            pass
        await route.continue_()

    async def _on_popup(self, popup):
        """Links that open a new tab load in her one tab instead."""
        if self.page is None or popup == self.page:
            return
        try:
            await popup.wait_for_load_state("domcontentloaded", timeout=5000)
            url = popup.url
            await popup.close()
            if url and url != "about:blank":
                self._note(f"opened in the same tab: {url}")
                await self._goto(url)
        except Exception:
            pass

    # ---- live view ----
    async def _start_screencast(self):
        """Stream frames, at most about CAST_FPS a second, only while someone watches."""
        if self._cdp is not None or self.context is None or self.page is None or not self.watching():
            return
        try:
            self._cdp = await self.context.new_cdp_session(self.page)
            self._cdp.on("Page.screencastFrame", self._on_frame)
            await self._cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 60,
                                                          "maxWidth": VIEWPORT["width"],
                                                          "maxHeight": VIEWPORT["height"],
                                                          "everyNthFrame": max(1, 60 // CAST_FPS)})
            await self._snapshot()
        except Exception as e:
            self._cdp = None
            self._note(f"live view unavailable ({type(e).__name__})")

    async def _stop_screencast(self):
        cdp, self._cdp = self._cdp, None
        if cdp is None:
            return
        try:
            await cdp.send("Page.stopScreencast")
            await cdp.detach()
        except Exception:
            pass

    def _on_frame(self, params):
        try:
            self.frame = base64.b64decode(params.get("data") or "")
            self.frame_seq += 1
        except Exception:
            pass
        sid = params.get("sessionId")
        if self._cdp is not None and sid is not None:
            asyncio.ensure_future(self._ack(sid))

    async def _ack(self, sid):
        try:
            await self._cdp.send("Page.screencastFrameAck", {"sessionId": sid})
        except Exception:
            pass

    async def _snapshot(self):
        """A frame even when nothing moved (the screencast only sends changes). None while
        nobody watches."""
        if not self.watching():
            return
        try:
            self.frame = await self.page.screenshot(type="jpeg", quality=60)
            self.frame_seq += 1
        except Exception:
            pass

    def _note(self, text: str, who: str = "lumi"):
        self.log.append({"t": time.time(), "who": who, "text": str(text)[:300]})

    async def _refresh_meta(self):
        try:
            self.url = self.page.url
            self.title = (await self.page.title())[:200]
        except Exception:
            pass

    # ---- actions ----
    async def _goto(self, url):
        await self.page.goto(url, timeout=NAV_TIMEOUT_MS, wait_until="domcontentloaded")
        try:
            await self.page.wait_for_load_state("networkidle", timeout=6000)
        except Exception:
            pass
        await self._refresh_meta()
        await self._snapshot()
        body = ""
        try:
            body = (await self.page.inner_text("body", timeout=3000))[:3000]
        except Exception:
            pass
        self.blocked = bool(BLOCKED_RE.search(body)) or "/challenge" in self.page.url

    async def _read(self):
        host = (urlparse(self.page.url).hostname or "").lower()
        js = _TIER_JS if host.endswith("masterduelmeta.com") else _READ_JS
        text = await self.page.evaluate(js)
        if not text and js is _TIER_JS:
            text = await self.page.evaluate(_READ_JS)
        return text or ""

    async def _a_open(self, url, who):
        url = normalize_url(url)
        self.busy = f"Opening {url}"
        self._note(f"open {url}", who)
        await self._goto(url)
        text = await self._read()
        return f"Page: {self.title or url}\nURL: {self.page.url}\n\n{clip(text)}"

    async def _a_search(self, query, max_results):
        self.busy = f"Searching: {query}"
        self._note(f"search \"{query}\"")
        await self._goto(search_url(query))
        try:
            await self.page.wait_for_selector("#b_results", timeout=8000)
        except Exception:
            pass
        items = await self.page.evaluate(_SERP_JS)
        from modules.web_search import parse_results
        results = parse_results(items, max_results)
        if not results and self.blocked:
            raise BrowserError("Bing asked to confirm a person is searching. Open the Browser page in "
                               "Lumi's web app, complete the check there, and ask again.")
        return results

    async def _a_read(self):
        if not self.page.url or self.page.url == "about:blank":
            return "Nothing is open in the browser."
        await self._refresh_meta()
        return f"Page: {self.title}\nURL: {self.page.url}\n\n{clip(await self._read())}"

    async def _a_click(self, target, who):
        target = " ".join(str(target or "").split())
        if not target:
            raise BrowserError("Say what to click (its visible text).")
        self.busy = f"Clicking \"{target}\""
        self._note(f"click \"{target}\"", who)
        loc = self.page.locator(_CLICKABLE).filter(has_text=re.compile(re.escape(target), re.I))
        if await loc.count() == 0:
            loc = self.page.get_by_text(target, exact=False)
        if await loc.count() == 0:
            raise BrowserError(f"Nothing on the page says \"{target}\".")
        before = self.page.url
        await loc.first.scroll_into_view_if_needed(timeout=5000)
        await self._live_submit_gate(loc.first, f"click \"{target}\" (submits a form)")
        await loc.first.click(timeout=8000)
        try:
            await self.page.wait_for_load_state("domcontentloaded", timeout=8000)
        except Exception:
            pass
        await asyncio.sleep(0.8)
        await self._refresh_meta()
        await self._snapshot()
        moved = f" Now on {self.page.url}." if self.page.url != before else ""
        return f"Clicked \"{target}\".{moved} Use browse_url or browser_read to read the page."

    # v1.3 M4 (LUMI_LIVE_BROWSER=1): model typing never goes into password fields, and a click
    # or Enter that submits a non-GET form asks first. Off: both are no-ops.
    async def _live_password_gate(self, locator):
        from modules import live_browser
        if not live_browser.enabled():
            return
        if locator is not None:
            is_pw = await locator.evaluate(live_browser.PASSWORD_JS)
        else:
            is_pw = await self.page.evaluate(f"() => ({live_browser.PASSWORD_JS})(document.activeElement)")
        if is_pw:
            self._note("refused to type into a password field")
            raise BrowserError(live_browser.PASSWORD_REFUSAL)

    async def _live_submit_gate(self, locator, what):
        from modules import live_browser
        if not live_browser.enabled():
            return
        if locator is not None:
            submits = await locator.evaluate(live_browser.SUBMIT_CLICK_JS)
        else:
            submits = await self.page.evaluate(f"() => ({live_browser.SUBMIT_JS})(document.activeElement)")
        if submits and not await live_browser.confirm_submit(what):
            self._note(f"submit not approved: {what}")
            raise BrowserError("The user didn't approve submitting this form, so nothing was sent.")

    async def _a_type(self, text, field, submit, who):
        self.busy = "Typing"
        self._note(f"type \"{str(text)[:60]}\"" + (" + Enter" if submit else ""), who)
        if field:
            box = self.page.get_by_placeholder(field, exact=False)
            if await box.count() == 0:
                box = self.page.get_by_label(field, exact=False)
            if await box.count() == 0:
                raise BrowserError(f"No text box called \"{field}\".")
            await self._live_password_gate(box.first)
            await box.first.fill(str(text), timeout=8000)
        else:
            focused = await self.page.evaluate(
                "() => { const e = document.activeElement; return !!e && /^(input|textarea)$/i.test(e.tagName) "
                "|| (e && e.isContentEditable); }")
            if not focused:
                box = self.page.locator("input[type=search], input[type=text], input:not([type]), textarea").first
                if await box.count() == 0:
                    raise BrowserError("There's no text box on this page.")
                await box.click(timeout=5000)
            await self._live_password_gate(None)
            await self.page.keyboard.type(str(text), delay=15)
        if submit:
            await self._live_submit_gate(None, "press Enter (submits a form)")
            await self.page.keyboard.press("Enter")
            try:
                await self.page.wait_for_load_state("domcontentloaded", timeout=8000)
            except Exception:
                pass
            await asyncio.sleep(0.8)
        await self._refresh_meta()
        await self._snapshot()
        return f"Typed into the page{' and pressed Enter' if submit else ''}. Now on {self.page.url}."

    async def _a_scroll(self, direction):
        dy = {"down": 700, "up": -700, "top": -10**6, "bottom": 10**6}.get(str(direction or "down").lower(), 700)
        self._note(f"scroll {direction}")
        await self.page.mouse.wheel(0, dy)
        await asyncio.sleep(0.4)
        await self._snapshot()
        return f"Scrolled {direction}."

    async def _a_back(self, who):
        self._note("back", who)
        await self.page.go_back(timeout=NAV_TIMEOUT_MS)
        await self._refresh_meta()
        await self._snapshot()
        return f"Went back to {self.page.url}."

    # user's own input from the live view (coordinates in viewport pixels)
    async def _u_input(self, ev):
        if not isinstance(ev, dict):
            raise BrowserError("Unknown input.")
        kind = ev.get("type")
        if kind == "click":
            x = max(0, min(_int_arg(ev, "x"), VIEWPORT["width"]))
            y = max(0, min(_int_arg(ev, "y"), VIEWPORT["height"]))
            await self.page.mouse.click(x, y)
            self._note(f"click at {x},{y}", "you")
        elif kind == "text":
            await self.page.keyboard.type(str(ev.get("text", ""))[:500], delay=10)
            self._note("typed text", "you")
        elif kind == "key":
            key = str(ev.get("key", ""))
            if key not in ("Enter", "Backspace", "Tab", "Escape", "ArrowUp", "ArrowDown", "ArrowLeft",
                           "ArrowRight", "PageUp", "PageDown", "Home", "End", "Delete", "Space"):
                raise BrowserError("That key isn't supported.")
            await self.page.keyboard.press(" " if key == "Space" else key)
        elif kind == "scroll":
            await self.page.mouse.wheel(0, max(-3000, min(_int_arg(ev, "dy"), 3000)))
        elif kind == "navigate":
            return await self._a_open(ev.get("url", ""), "you")
        elif kind == "back":
            return await self._a_back("you")
        elif kind == "reload":
            await self.page.reload(timeout=NAV_TIMEOUT_MS)
            self._note("reload", "you")
        else:
            raise BrowserError("Unknown input.")
        await asyncio.sleep(0.5)
        await self._refresh_meta()
        await self._snapshot()
        return "ok"

    # ---- sync API ----
    def open(self, url: str, who: str = "lumi") -> str:
        return self._call(self._a_open, url, who)

    def search(self, query: str, max_results: int = 6) -> List[Dict[str, str]]:
        query = " ".join(str(query or "").split())
        if not query:
            return []
        return self._call(self._a_search, query, max(1, min(int(max_results), 20)))

    def read(self) -> str:
        return self._call(self._a_read)

    def click(self, target: str, who: str = "lumi") -> str:
        return self._call(self._a_click, target, who)

    def type(self, text: str, field: str = "", submit: bool = False, who: str = "lumi") -> str:
        return self._call(self._a_type, text, field, submit, who)

    def scroll(self, direction: str = "down") -> str:
        return self._call(self._a_scroll, direction)

    def back(self, who: str = "lumi") -> str:
        return self._call(self._a_back, who)

    def user_input(self, ev: Dict[str, Any]) -> str:
        return self._call(self._u_input, ev if isinstance(ev, dict) else {})

    def state(self) -> Dict[str, Any]:
        return {"open": self.context is not None, "url": self.url, "title": self.title,
                "busy": self.busy, "seq": self.frame_seq, "blocked": self.blocked,
                "viewport": VIEWPORT, "log": list(self.log)[-20:], "guard": self.guard,
                "streaming": self._cdp is not None}

    def shutdown(self):
        if self._loop is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(self._close(), self._loop).result(15)
        except Exception:
            pass


def request_allowed_when_guarded(method: str) -> bool:
    """Under the read-only guard only reads go out: GET, HEAD, OPTIONS."""
    return (method or "GET").upper() in ("GET", "HEAD", "OPTIONS")


def _dead(e) -> bool:
    text = f"{type(e).__name__}: {e}"
    return any(s in text for s in ("Target page, context or browser has been closed", "Target closed",
                                   "Browser has been closed", "Connection closed", "has been disconnected",
                                   "browser has disconnected", "'NoneType' object has no attribute 'send'"))


_browser: Optional[LumiBrowser] = None
_browser_lock = threading.Lock()


def browser() -> LumiBrowser:
    global _browser
    with _browser_lock:
        if _browser is None:
            _browser = LumiBrowser()
        return _browser


def tool_result(fn, *args, **kw) -> str:
    """Run a browser action for a tool call: its text, or 'Error: ...' for the model."""
    try:
        return fn(*args, **kw)
    except BrowserError as e:
        return f"Error: {e}"
    except Exception as e:
        return f"Error: the browser failed ({type(e).__name__})."


# ===============================================================
# Agent tools
# ===============================================================
TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "browser_click",
        "description": "Click a link or button on the page open in your browser, by its visible text.",
        "parameters": {"type": "object", "properties": {
            "text": {"type": "string", "description": "The visible text of the link or button."}},
            "required": ["text"]}}},
    {"type": "function", "function": {
        "name": "browser_type",
        "description": "Type into a text box on the page open in your browser, optionally pressing Enter.",
        "parameters": {"type": "object", "properties": {
            "text": {"type": "string", "description": "What to type."},
            "field": {"type": "string", "description": "The box's placeholder or label; empty for the focused or first box."},
            "submit": {"type": "boolean", "description": "Press Enter afterwards."}},
            "required": ["text"]}}},
    {"type": "function", "function": {
        "name": "browser_scroll",
        "description": "Scroll the page open in your browser.",
        "parameters": {"type": "object", "properties": {
            "direction": {"type": "string", "enum": ["down", "up", "top", "bottom"]}},
            "required": ["direction"]}}},
    {"type": "function", "function": {
        "name": "browser_back",
        "description": "Go back to the previous page in your browser.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "browser_read",
        "description": "Read the main text of the page open in your browser right now.",
        "parameters": {"type": "object", "properties": {}}}},
]
TOOL_NAMES = frozenset(s["function"]["name"] for s in TOOL_SCHEMAS)


def run_tool(name: str, args: Dict[str, Any]) -> str:
    b = browser()
    args = args or {}
    if name == "browser_click":
        return tool_result(b.click, args.get("text", ""))
    if name == "browser_type":
        return tool_result(b.type, args.get("text", ""), args.get("field", "") or "", bool(args.get("submit")))
    if name == "browser_scroll":
        return tool_result(b.scroll, args.get("direction", "down"))
    if name == "browser_back":
        return tool_result(b.back)
    if name == "browser_read":
        return tool_result(b.read)
    return f"Error: unknown browser tool {name}"


# ===============================================================
# Web routes (/api/browser*): the live view
# ===============================================================
def register(router, server) -> None:
    """/api/browser*: watch (and use) Lumi's browser. Host only; input needs CSRF."""
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        if not server._is_local(request):
            return _json_error(403, "Lumi's browser can only be watched on this PC.")
        return None

    async def get_state(request):
        err = gate(request)
        if err:
            return err
        b = browser()
        b.watch()
        return web.json_response(b.state())

    async def get_frame(request):
        err = gate(request)
        if err:
            return err
        b = browser()
        b.watch()
        if not b.frame:
            return web.Response(status=204)
        return web.Response(body=b.frame, content_type="image/jpeg",
                            headers={"Cache-Control": "no-store", "X-Frame-Seq": str(b.frame_seq)})

    async def post_input(request):
        err = gate(request)
        if err:
            return err
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return _json_error(403, why)
        loop = asyncio.get_running_loop()
        try:
            out = await loop.run_in_executor(None, browser().user_input, body)
        except BrowserError as e:
            return _json_error(400, str(e))
        return web.json_response({"ok": True, "result": out if isinstance(out, str) else "ok",
                                  **browser().state()})

    router.add_get("/api/browser/state", get_state)
    router.add_get("/api/browser/frame", get_frame)
    router.add_post("/api/browser/input", post_input)
