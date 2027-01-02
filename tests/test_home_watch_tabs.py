"""Home's Watch card (web/home_shelves.js): picking Holodex keeps the tabs and Channels where they are.
Run in a headless Chromium with every request answered here: no server, no network."""

import mimetypes
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "http://lumi.test"

MOUNT = """async () => {
  const { mountFeeds, wantedTab } = await import('/web/home_shelves.js');
  const head = document.createElement('div'), body = document.createElement('div');
  head.className = 'home-head';
  head.style.cssText = 'display:flex;justify-content:flex-end;gap:12px';
  document.body.append(head, body);
  const acct = { connected: true, ready: true, following: [], error: '', code: '' };
  const site = { videos: [], streams: [], channels: [], quiet: [] };
  const api = async () => ({ youtube: site, twitch: site, accounts: { youtube: acct, twitch: acct }, alerts: false });
  window.went = [];
  window.wantedTab = wantedTab;
  mountFeeds({ head, body }, { api, navigate: (to) => window.went.push(to), onData: () => {} });
}"""

# Where each head button is, by its label; a hidden one is left out.
SPOTS = """() => Object.fromEntries([...document.querySelectorAll('.home-head button')]
  .filter((b) => b.offsetParent).map((b) => [b.textContent, Math.round(b.getBoundingClientRect().x)]))"""


def answer(route):
    path = route.request.url.removeprefix(ORIGIN)
    file = WEB.parent / path.lstrip("/")
    if path.startswith("/web/") and file.is_file():
        kind = "text/javascript" if file.suffix == ".js" else mimetypes.guess_type(file.name)[0]
        return route.fulfill(content_type=kind, body=file.read_bytes())
    if path.startswith("/api/"):
        return route.fulfill(content_type="application/json", body="{}")
    return route.fulfill(content_type="text/html", body="<!doctype html><title>t</title>")


@pytest.fixture
def page():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(f"no Chromium here: {e}")
        tab = browser.new_page()
        tab.route("**/*", answer)
        tab.goto(ORIGIN + "/")
        tab.evaluate(MOUNT)
        yield tab
        browser.close()


def pick(page, name):
    page.click(f".home-head button[data-tab='{name}']")


def test_holodex_keeps_the_tabs_and_channels_in_place(page):
    before = page.evaluate(SPOTS)
    assert "Channels" in before
    pick(page, "holodex")
    assert page.evaluate(SPOTS) == before

    page.click("text=Channels")                                  # Holodex's are set up on its own page
    assert page.evaluate("window.went") == ["holodex"]

    page.evaluate("""async () => {
      const { renderWatchBrowse } = await import('/web/watch_browse.js');
      const main = document.createElement('main');
      main.id = 'watch-page';
      document.body.append(main);
      renderWatchBrowse(main, { site: 'holodex', api: async () => ({}), navigate: () => {}, setTeardown: () => {} });
    }""")
    assert page.inner_text("#watch-page .wb-bar [aria-pressed=true]") == "Favorites"


def test_the_open_channel_panel_comes_back_after_holodex(page):
    pick(page, "youtube")
    page.click("text=Channels")
    page.wait_for_selector(".hs-edit", state="visible")
    pick(page, "holodex")
    assert not page.is_visible(".hs-edit")
    pick(page, "youtube")
    assert page.is_visible(".hs-edit")
    assert page.get_attribute("text=Channels", "aria-expanded") == "true"
