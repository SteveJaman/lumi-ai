"""The web app's layout rules: one home for connections, and a sidebar that fits the window."""

import glob
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    return open(os.path.join(ROOT, *parts), encoding="utf-8").read()


def test_accounts_live_on_the_integrations_page_only():
    app = read("web", "app.js")
    assert "workspace.renderAccounts($('#accounts-holder'))" in app
    for section in ('id="int-accounts"', 'id="int-apps"', 'id="int-mcp"'):
        assert section in app
    tabs = app[app.index("const SETTINGS_TABS = ["):app.index("const _SETTINGS_ALIASES")]
    assert "'connections'" not in tabs                              # no second home in Settings
    assert "return navigate('integrations')" in app                 # old links still land somewhere
    assert "renderConnectionsTab" not in read("web", "workspace.js")


def test_every_message_points_at_integrations():
    stale = ("Settings → Connections", "Settings -> Connections", "Settings, then Connections")
    for path in glob.glob(os.path.join(ROOT, "modules", "*.py")) + glob.glob(os.path.join(ROOT, "web", "*.js")):
        text = open(path, encoding="utf-8").read()
        for s in stale:
            assert s not in text, (os.path.basename(path), s)


def test_sidebar_fits_the_window():
    css = read("web", "style.css")
    block = css[css.index("Sidebar that fits the window"):]
    assert ".app > .sidebar { overflow: hidden;" in block            # the page itself never scrolls
    assert ".sidebar .nav { flex: 1 1 auto; min-height: 0; overflow-y: auto;" in block
    assert ".sidebar .sidebar-footer { flex: none;" in block          # player and you stay pinned


def _nav_ids(app):
    block = app[app.index("const NAV = ["):app.index("];", app.index("const NAV = ["))]
    import re
    return re.findall(r"\{ id: '([a-z]+)'", block)


def test_sidebar_has_five_primary_destinations():
    import re
    places = read("web", "places.js")
    m = re.search(r"export const SIDE_DEFAULT = \[([^\]]*)\]", places)
    ids = re.findall(r"'([a-z]+)'", m.group(1))
    assert ids == ["dashboard", "chat", "workspace", "tasks", "stage"]


def test_every_nav_id_is_owned_by_a_primary_destination():
    import re
    app = read("web", "app.js")
    owns = app[app.index("const PRIMARY_OWNS = {"):]
    owns = owns[:owns.index("};")]
    owned = set(re.findall(r"'([a-z]+)'", owns))
    nav = _nav_ids(app)
    for pid in ["dashboard", "chat", "workspace", "tasks", "stage"]:
        assert re.search(rf"\b{pid}:\s*\[", owns)
    assert set(nav) <= owned, set(nav) - owned


def test_no_nav_entry_was_removed():
    nav = _nav_ids(read("web", "app.js"))
    for want in ("chat", "dashboard", "claude", "codex", "workspace", "browser", "tasks", "jobs",
                 "robinhood", "games", "stream", "stage", "personas", "persona", "voice", "hotkeys",
                 "instant", "memory", "models", "integrations", "pipeline", "settings"):
        assert want in nav, want


def test_chat_rail_uses_real_state_and_its_art_ships():
    import re
    rail = read("web", "chat_rail.js")
    app = read("web", "app.js")
    assert "import * as chatRail from './chat_rail.js';" in app
    assert "mountChatExtras(main);" in app and "if (_chatRail) _chatRail.update(s);" in app
    assert "sock.on('voice_state', onVoice)" in rail and "sock.off('voice_state', onVoice)" in rail
    for key in ("'tts'", "'mic'", "'vts'", "'memory'"):                # the /api/status boot block
        assert key in rail
    for art in re.findall(r"'([a-z-]+\.webp)'", rail):
        assert os.path.isfile(os.path.join(ROOT, "web", "art", art)), art
    for view in re.findall(r"view: '([a-z]+)'", rail):                  # every tile goes somewhere real
        assert view in _nav_ids(app), view
    assert ".chat-hero, .chat-hero-show, .chat-rail { display: none; }" in read("web", "style.css")


def test_section_strip_survives_pages_that_replace_main():
    app = read("web", "app.js")
    assert "main.prepend(strip);" in app and "keepStripFirst(main);" in app
    assert "if (state.view === 'chat') return;" in app


def test_shell_revamp_is_wired_and_its_art_ships():
    import re
    app = read("web", "app.js")
    shell = read("web", "shell_revamp.js")
    assert "import * as shell from './shell_revamp.js';" in app
    assert "mountShell();" in app and "shell.decorateHeader(main, state.view);" in app
    assert "await switchChannel(name);" in app and "await setPersona(id);" in app    # the real calls
    for art in re.findall(r"'([a-z-]+\.webp)'", shell):
        assert os.path.isfile(os.path.join(ROOT, "web", "art", art)), art
    nav = _nav_ids(app)
    for view in re.findall(r"view: '([a-z]+)'", shell):
        assert view in nav, view
    assert ".shell-talk, .shell-recent, .shell-who { display: none; }" in read("web", "style.css")
