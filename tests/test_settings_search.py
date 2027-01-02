"""Settings search (web/settings_search.js): matching, and that every entry still names a real setting in a real place."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from modules import hotkey_config, optional_apps

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests" / "settings_search.test.mjs"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node isn't installed")


def node(*args):
    r = subprocess.run(["node", str(SCRIPT), *args], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def read(name):
    return (ROOT / "web" / name).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def index():
    return json.loads(node("--index"))


def test_matching():
    assert "settings search ok" in node()


def test_every_entry_is_still_on_its_page(index):
    files = [p for p in (ROOT / "web").rglob("*.js") if p.is_file() and p.name != "settings_search.js"]
    text = "\n".join(p.read_text(encoding="utf-8") for p in files) + read("index.html")
    text = text.replace("&amp;", "&") + "\n".join(m["label"] for m in hotkey_config.ACTIONS.values()) + "\n".join(a.label for a in optional_apps.APPS)
    for e in index:
        if e["at"].startswith("#"):
            assert re.search(rf"""id=["']{e['at'][1:]}["']|\.id = '{e['at'][1:]}'""", text), e["name"]
        else:
            assert e["find"] in text, f"{e['name']}: no longer in the app; update INDEX in web/settings_search.js"


def test_every_place_exists(index):
    app = read("app.js")
    tabs = app[app.index("const SETTINGS_TABS = ["):app.index("const _SETTINGS_ALIASES")]
    sections = {i for i in re.findall(r"\{ id: '([\w-]+)'", tabs) if not i.startswith("go-")}
    nav = app[app.index("const NAV = ["):]
    pages = set(re.findall(r"\{ id: '(\w+)'", nav[:nav.index("\n];")]))
    cast = app[app.index("function characterTabs()"):]
    parts = set(re.findall(r"\{ id: '(\w+)'", cast[:cast.index("\n}")]))
    used = {e["place"] for e in index}
    assert sections <= used, sections - used                     # each section can be found
    for place in used - sections - {""}:
        page, _, part = place.partition("/")
        assert page in pages and (not part or (page == "personas" and part in parts)), place


def test_new_shortcuts_apps_and_switches_are_listed(index):
    names = {e["find"] for e in index}
    own = read("own_page.js")
    switches = re.findall(r"^  \['\w+', '([^']+)',", own[own.index("const SWITCHES = ["):own.index("];")], re.M)
    assert switches
    missing = ({m["label"] for m in hotkey_config.ACTIONS.values()} | {a.label for a in optional_apps.APPS} | set(switches)) - names
    assert not missing, f"add these to INDEX in web/settings_search.js: {missing}"


def test_it_reads_no_values_and_sends_nothing():
    js = read("settings_search.js")
    assert "fetch(" not in js and "api(" not in js and "localStorage" not in js and "innerHTML" not in js
