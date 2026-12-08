"""The browse_url tool's module. Pages open in Lumi's own headless browser
(modules/lumi_browser.py), which the web app's Browser page shows live; no browser
window opens on the desktop. (This used to drive a visible Playwright Firefox, the
"Nightly" window, on data/browser_profile/.)"""

from modules.module import Module

CRASHED = "Browser crashed. Please use web_search instead."


class BrowserController(Module):
    """Kept as a module so everything that looks it up by name (the prompter's browse_url,
    the finance and everyday helpers) still finds it."""

    def __init__(self, signals, enabled=True):
        super().__init__(signals, enabled)
        self.prompt_injection.text = ""

    def browse_url(self, url):
        """Page text for the model ('System Info - Contents of ...'), or 'Error: ...'."""
        from modules import lumi_browser
        if "top-decks" in str(url or ""):
            url = "https://www.masterduelmeta.com/tier-list"
        print(f"\n\033[93m[Lumi's browser] opening: {url}\033[0m")
        out = lumi_browser.tool_result(lumi_browser.browser().open, url)
        return out if out.startswith("Error:") else f"System Info - Contents of {out}"
