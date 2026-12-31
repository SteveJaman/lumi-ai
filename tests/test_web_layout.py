"""The web app's layout rules: one home for connections, and a sidebar that fits the window."""

import re
import glob
import os

import pytest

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


def test_sidebar_is_chats_first():
    places, side, html = read("web", "places.js"), read("web", "sidebar.js"), read("web", "index.html")
    assert "export const SIDE_DEFAULT = [];" in places                 # nothing pinned until you pin it
    assert "lumi-nav-chats-first" in places                            # old main pages leave saved pins once
    assert "'Search chats'" in side and "'Apps'" in side
    assert "sidebar.css" in html and html.index("shell.css") < html.index("sidebar.css")
    assert side.index("button('nav-search'") < side.index("'nav-item nav-settings'")      # Settings sits under Apps
    foot = html[html.index('class="sidebar-footer"'):html.index("</aside>")]
    at = [foot.index(p) for p in ('id="dot-ollama"', 'id="sp-dock"', 'id="user-me"', 'id="btn-logout"', 'id="theme-toggle"')]
    assert at == sorted(at) and "me-menu" not in html


def test_every_page_is_reachable_from_apps_or_settings():
    """A page is in a named Apps group or in ELSEWHERE; anything in neither lands under More."""
    import re
    side, app = read("web", "sidebar.js"), read("web", "app.js")
    ids = lambda text: set(re.findall(r"'([a-z]+)'", text))
    grouped = ids(side[side.index("const GROUPS = ["):side.index("const ELSEWHERE")])
    elsewhere = ids(side[side.index("const ELSEWHERE"):side.index("const INSIDE")])
    inside = ids(side[side.index("const INSIDE"):side.index("function groups()")])
    nav = set(_nav_ids(app))
    assert grouped | elsewhere | inside == nav and not grouped & elsewhere and not inside & (grouped | elsewhere)
    assert inside == {"masterduel"}                  # opens from its card on Activities
    assert "p.kind === 'page' && !named.has(p.id)" in side
    owns = app[app.index("const PRIMARY_OWNS = {"):]
    settings = ids(owns[owns.index("settings:"):owns.index("};")])
    assert elsewhere - {"projects", "dashboard", "steam"} == settings  # opened from Settings; the others have their own place, Steam is on Home


def test_phone_drawer_is_not_trapped_by_the_blurred_bar():
    css = read("web", "sidebar.css")
    assert "backdrop-filter: none !important" in css[css.index("@media (max-width: 760px)"):]
    assert ".nav-open .nav-all" in css


def test_every_nav_id_is_owned_by_a_primary_destination():
    import re
    app = read("web", "app.js")
    owns = app[app.index("const PRIMARY_OWNS = {"):]
    owns = owns[:owns.index("};")]
    owned = set(re.findall(r"'([a-z]+)'", owns))
    nav = _nav_ids(app)
    for pid in ["dashboard", "chat", "workspace", "games", "stage", "settings"]:
        assert re.search(rf"\b{pid}:\s*\[", owns)
    assert set(nav) <= owned, set(nav) - owned


def test_the_lumi_logo_opens_home_and_lumi_opens_there():
    app, side, html = read("web", "app.js"), read("web", "sidebar.js"), read("web", "index.html")
    brand = html[html.index('<div class="brand">'):html.index('id="nav-toggle"')]
    assert brand.count('href="#/dashboard"') == 2 and "nav-home" not in side        # the logo and the name
    assert "all.append(...home.map(" in side                                       # a phone shows no logo
    assert "ELSEWHERE = ['dashboard'," in side and "id : 'dashboard';" in app


def test_a_page_opened_from_settings_keeps_settings_lit():
    app, side = read("web", "app.js"), read("web", "sidebar.js")
    assert "state.viaSettings = state.view;" in app and "state.viaSettings = '';" in app
    assert "deps.viaSettings() ||" in side and "'active', !inSettings &&" in side


def test_steam_youtube_and_twitch_are_on_home():
    home, shelves = read("web", "home_summary.js"), read("web", "home_shelves.js")
    assert home.index("if (!isLocal) {") < home.index("mountFeeds(c,") < home.index("mountSteam(c,")   # this PC only
    assert "if (feed) feed.stop();" in home and "stopSteam" in home[home.index("function teardown()"):]
    assert "appOn('steam')" in home and "appOn('videos')" in shelves and "navigate('steam')" in shelves and "openSteam(" in shelves
    assert "innerHTML" not in shelves and "innerHTML" not in home              # what the sites send is text


def test_one_player_that_stops_and_two_media_pages_for_this_pc():
    app, player, pages = read("web", "app.js"), read("web", "media_player.js"), read("web", "watch_browse.js")
    for site in ("youtube", "twitch"):
        assert re.search(rf"id: '{site}',[^\n]*hostOnly: true, app: 'videos'", app)
    assert re.search(r"id: 'holodex',[^\n]*hostOnly: true, app: 'holodex'", app)
    assert "player.stop();" in app[app.index("async function doLogout("):][:900]                  # signing out ends playback
    assert "frame.remove();" in player and "BroadcastChannel" in player and "player.stop();" in read("web", "watch_page.js")
    assert "innerHTML" not in player and "innerHTML" not in pages
    assert "createElement('iframe')" not in pages and pages.count("el('iframe'") == 1          # only Twitch's own chat


def test_one_row_of_everyone_live_on_home_and_the_watch_pages():
    shelves, pages, activity = read("web", "home_shelves.js"), read("web", "watch_browse.js"), read("web", "activity.js")
    assert "liveRail(" in pages and shelves.count("liveRail(") == 2                     # the pages, and Home's card
    rows = shelves[shelves.index("export function liveRows("):][:700]
    assert "h.source !== 'orgs'" in rows                                                # a whole group isn't who you follow
    assert "mutes" in shelves[shelves.index("export function holoRows("):][:300]
    assert not re.search(r"\b(sCard|hRelease|drawSports|hGroup)\b", activity)                                                      # Holodex moved off the bottom of Home
    assert "padding:0 var(--page-side)" in pages and "--lumi-gutter, 24px" not in pages  # every part shares its edges


def test_home_has_videos_for_you_with_a_refresh():
    shelves = read("web", "home_shelves.js")
    block = shelves[shelves.index("function forYou(api, count = 3)"):shelves.index("export function mountFeeds(")]
    assert "what=suggested" in block and "what=search" not in block          # searches are limited to 90 a day
    assert "mutes" in block and "'For you'" in shelves and "'New videos'" not in shelves
    assert "pool.next()" in shelves and "btn('Refresh'" in shelves


def test_recent_chat_falls_back_only_when_the_route_is_missing():
    home = read("web", "home_summary.js")
    line = next(x for x in home.splitlines() if "api('/api/chats/recent')" in x)
    assert "e.status === 404" in line and "throw e;" in line


def test_home_has_no_button_to_swap_its_art():
    app = read("web", "app.js")
    assert "dash-art" not in app and "holidayButton" not in app + read("web", "shell_revamp.js")
    assert "seasonal.on(() => shell.setHomeArt(" in app          # Home still follows the season by itself


def test_every_page_but_home_has_a_back_button():
    app, chat = read("web", "app.js"), read("web", "chats.js")
    strip = app[app.index("function mountSectionStrip("):app.index("const MOVED = {")]
    assert "if (state.view === 'dashboard') return;" in strip and "strip.append(backButton());" in strip
    assert "$('#chat-head').prepend(backButton());" in app and "head.querySelector('.back-home')" in chat
    assert "navigate(_trail.at(-1) || 'dashboard')" in app[app.index("function backButton("):app.index("function mountSectionStrip(")]
    assert "const STRIP_HIDDEN = ['games', 'masterduel'," in app          # no Activities / Master Duel tabs


def test_the_character_pages_are_one_and_old_links_still_open_their_tab():
    app, page = read("web", "app.js"), read("web", "characters_page.js")
    for tab in ("cast", "lumi", "lux", "voice"):
        assert f"{{ id: '{tab}', label:" in app
    for old in ("persona:", "voice:", "lux:"):
        assert f"{old} ['personas'," in app
    assert "persona: 'personas', voice: 'personas'" in read("web", "places.js")
    assert "mounted?.unsaved?.()" in page


def test_no_nav_entry_was_removed():
    nav = _nav_ids(read("web", "app.js"))
    for want in ("chat", "dashboard", "code", "workspace", "browser", "tasks",
                 "games", "stream", "stage", "personas", "hotkeys",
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
    assert ".chat-hero, .chat-rail, .chat-rail-toggle { display: none; }" in read("web", "style.css")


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
    for art in re.findall(r"'([a-z-]+\.webp)'", shell):
        assert os.path.isfile(os.path.join(ROOT, "web", "art", art)), art
    nav = _nav_ids(app)
    for view in re.findall(r"view: '([a-z]+)'", shell):
        assert view in nav or f"{view}: ['personas'," in app, view


def test_chats_and_projects_replace_the_channels():
    app, page = read("web", "app.js"), read("web", "chats.js")
    assert "from './chats.js'" in app and "chats.css" in read("web", "index.html")
    assert 'id="chat-head"' in app and "id: 'projects'" in app and "'/api/chats'" in page
    for gone in ("switchChannel", "/api/channels", "channel_switch"):
        assert gone not in app + page
    assert 'id="duo-bar"' in app and "fitComposer" in app               # a group hides the persona switch


def test_home_reads_real_state():
    home, act = read("web", "home_summary.js"), read("web", "activity.js")
    for src in ("/api/duet", "/api/brief", "/api/chats/recent", "/api/timers", "next_event", "due_soon", "os_notifications"):
        assert src in home, src
    assert "activity_join" not in home and "activity_join" in act      # one feed subscription, handed to Home
    app = read("web", "app.js")
    assert "onState: home.feed" in app and "home.css" in read("web", "index.html")
    for i in ("dash-chat", "dash-task", "dash-office", "dash-refresh", "dash-cast", "dash-activity"):
        assert f'id="{i}"' in app, i
    assert "homeSummary.mount($('#dash-scroll')" in app and "if (_home) { _home.update(s); greetWho(s); }" in app


def test_home_never_guesses_a_percentage_or_an_unread_count():
    """A bar needs a percentage the task gave or a real total; a step number alone stays "Step 3"."""
    script = """
import { jobs, notifications } from './web/home_summary.js';
const now = Date.now() / 1000;
const run = jobs({ current: { goal: 'Tidy up', step: 3, started: now } }, null);
const team = jobs({}, { tasks: [{ id: 8, status: 'running', kind: 'team', goal: 'Notes', progress: { done: 2, total: 5, now: 'Checker' } }] });
const news = notifications({ notices: [{ id: 'duet3', title: 'Task 3', time: now, kind: 'done' }],
  os_notifications: [{ id: 'n1', app: 'Discord', title: 'New mention', time: now }] }, null);
console.log(JSON.stringify({ run, team, news }));
"""
    import json
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    r = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["run"][0]["step"] == 3 and out["run"][0].get("percent") is None and not out["run"][0].get("total")
    assert (out["team"][0]["done"], out["team"][0]["total"]) == (2, 5)
    assert {n["name"] for n in out["news"]} == {"Tasks", "Discord"}
    assert "unread" not in read("web", "home_summary.js").lower()


def test_theater_is_the_picture_and_a_live_chat_only():
    pages = read("web", "watch_browse.js")
    assert "body.mp-theater .wb-info:not(:has(.wb-ask))" in pages and "body.mp-theater .wb-side > .hs-tabs" in pages
    assert "solo = theater && !live && !rep" in pages and "at = !(theater && (live || rep)) &&" in pages


def test_brief_endpoint_is_read_only_and_host_only():
    import re
    sio = read("modules", "socketIO.py")
    assert 'r.add_get("/api/brief",' in sio
    assert not re.search(r'r\.add_post\("/api/brief"', sio)
    allow = sio[sio.index("_REMOTE_API_ALLOW = frozenset({"):]
    allow = allow[:allow.index("})")]
    assert "/api/brief" not in allow                                 # paired devices don't get it


def test_settings_are_grouped():
    app = read("web", "app.js")
    tabs = app[app.index("const SETTINGS_TABS = ["):app.index("const _SETTINGS_ALIASES")]
    for link in ("link: 'personas'", "link: 'voice'", "link: 'models'", "link: 'memory'", "link: 'integrations'"):
        assert link in tabs, link                                    # every option reachable from Settings
    assert "if (t.link && !canSee(t.link)) continue;" in app


def test_activities_and_studio_use_real_state_and_ship_their_art():
    shell = read("web", "shell_revamp.js")
    room, css = read("web", "gameroom", "page.js"), read("web", "gameroom", "room.css")
    assert "/api/game/status?game=minecraft" in room and "'/api/stage'" in shell
    for art in ("future-sight/banner.webp", "block-world-duo.webp"):         # the two large cards
        assert f"../art/{art}" in css and os.path.exists(os.path.join(ROOT, "web", "art", art)), art
    for art in ("banner-activities.webp", "banner-studio.webp", "banner-settings.webp", "card-lumi.webp", "card-lux.webp", "hero-duo.webp"):
        assert art in shell and os.path.exists(os.path.join(ROOT, "web", "art", art)), art


def test_access_pages_load_the_redesign_styles_only():
    for page in ("login.html", "setup.html"):
        html = read("web", page)
        assert '<link rel="stylesheet" href="/web/access.css">' in html
        assert html.index("studio.css") < html.index("access.css")    # loaded last
    assert "/auth/" not in read("web", "access.css")


def test_chat_rail_is_optional():
    rail = read("web", "chat_rail.js")
    assert "lumi-chat-rail" in rail and "Hide companion panel" in rail
    assert ".chat-rail[hidden] { display: none !important; }" in read("web", "style.css")


def test_celestial_pass_uses_real_pages_and_shipped_art():
    """Studio's cards say whose they are and only the sisters have a portrait; a single activity has an
    icon, never a scene (the art is the page's banner); every art file the code names ships in web/art."""
    shell = read("web", "shell_revamp.js")
    home = read("web", "home_summary.js")
    play = shell[shell.index("const PLAY"):shell.index("const STUDIO")]
    assert "icon: " in play and "art: " not in play and "if (canSee(t.view))" in shell
    rail = read("web", "chat_rail.js")
    assert "art: " not in rail[rail.index("const PLAY"):rail.index("const WORK")]
    assert "c.dataset.who = t.who" in shell
    import re
    for art in set(re.findall(r"'([\w-]+\.webp)'", shell + home)):
        assert os.path.isfile(os.path.join(ROOT, "web", "art", art)), art
    layout = read("web", "themes", "shell.css")
    assert ".home-tile" in layout and ".page-header.has-banner" in layout and ".shell-launch-card" in layout


def test_voices_are_picked_on_the_voice_page_not_in_chat():
    """Voices is a tab of the Characters page; every saved and library voice has a Use for…
    picker (Lumi, Lux, your personas) that saves a library voice first, then assigns it."""
    app = read("web", "app.js")
    page = read("web", "voices_page.js")
    assert 'id="duo-voice"' not in app and "id: 'voice', label: 'Voices'" in app
    assert "function useForPicker(" in page
    assert page.count("useForPicker(") >= 3
    assert "/api/voices/assign" in page and "'/api/voices/add'" in page


def test_replies_render_markdown_as_text_nodes_only():
    md = read("web", "md.js")
    assert "innerHTML" not in md and "insertAdjacentHTML" not in md and "https?:" in md
    assert "renderMarkdown(text, shown)" in read("web", "app.js")


def test_the_notices_button_stays_clear_of_send_when_a_long_message_pushes_the_team_panel_up():
    import json
    import shutil
    import subprocess
    import pytest
    node = shutil.which("node")
    if not node:
        pytest.skip("node isn't installed")
    app = read("web", "app.js")
    fn = app[app.index("function placeChatFoot() {"):app.index("window.addEventListener('resize', () => placeChatFoot());")]
    js = """
const foot = (panel, input) => { let got = null;
  const el = (r) => r && { offsetHeight: r[1] - r[0], getBoundingClientRect: () => ({ top: r[0], bottom: r[1] }) };
  const state = { view: 'chat' }, _chatFootRO = null; let _chatFootObserved = null;
  const window = { innerHeight: 897 }, $ = (s) => (s === '#chat-run' ? el(panel) : null);
  const document = { querySelector: (s) => (s === '.chat-input' ? el(input) : null),
    body: { style: { setProperty: (_, v) => { got = v; }, removeProperty: () => { got = null; } } } };
""" + fn + """
  placeChatFoot(); return got; };
console.log(JSON.stringify([foot([469, 621], [629, 827]), foot([665, 757], [765, 827]), foot(null, [765, 827]), foot(null, [400, 500])]));
"""
    out = json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout)
    assert out == ["438px", "242px", "142px", None]        # above the panel; the last: the box in mid-page on an empty chat


def test_subtitles_are_part_of_the_one_player():
    """On and off while a video plays, wherever it shows; every mode but Off comes on by itself; they stop with the video."""
    player, pages, subs = read("web", "media_player.js"), read("web", "watch_browse.js"), read("web", "subtitles.js")
    assert "player.subtitles(!subs.isOn())" in player and "!!item.subs || subs.always()" in player
    stop = player[player.index("  stop(keepSubs"):][:700]
    assert "subs.set(false)" in stop and "if (!keepSubs)" in stop
    assert "innerHTML" not in subs and "textContent" in subs
    assert "openWatch({ api, socket, video" not in pages + read("web", "home_shelves.js")


def test_only_for_you_mixes_the_platforms():
    pages, player = read("web", "watch_browse.js"), read("web", "media_player.js")
    assert "r.site === site" not in pages                                     # rows are picked per platform, not filtered out of a mix
    here = pages[pages.index("  const liveHere = ()"):].splitlines()[0]
    assert "mixed ? liveRows(" in here and "siteRows(feed)[site]" in here
    assert "platformOf(playing) === site ? playing : null" in pages           # another platform's video plays in the corner
    assert "wb-where" not in pages and "navigate('youtube')" in pages      # no picker: For you searches YouTube
    assert "platformOf(x) === site" in pages
    tabs = pages[pages.index("const TABS = {"):pages.index("const TITLE")]
    for site, names in {"youtube": ("Home", "Subscriptions", "Videos", "Live", "Playlists", "History", "Watch later"), "twitch": ("Following", "Live channels", "Browse", "Categories", "Clips", "Past broadcasts"),
                        "holodex": ("Live", "Upcoming", "Agencies", "Talents", "Clips", "Favorites")}.items():
        row = next(x for x in tabs.splitlines() if x.strip().startswith(site))
        assert all(f"'{n}'" in row for n in names), site
    assert "=== 'holodex' ? 'holodex' : siteOf(item)" in player.replace("|| item.site === 'holodex' ", "")


def test_the_five_sizes_move_the_box_and_never_the_frame():
    player = read("web", "media_player.js")
    view = player[player.index("  view(v) {"):player.index("  toggle() {")]
    assert "frame" not in view.replace("frame stays where it is", "") and "append" not in view
    assert "box.requestFullscreen" in player and "frame.requestFullscreen" not in player        # Lumi's own keeps the subtitles
    assert ".mp iframe { display:block; order:2;" in player and "position:absolute" not in player[player.index("const CSS"):player.index("const ICON")]     # nothing on top of the sites' players
    keys = player[player.index("function onKey(e)"):player.index("function make()")]
    assert "textarea" in keys and "dialog[open]" in keys and "e.ctrlKey" in keys


def test_the_players_volume_and_mute_come_back_after_a_refresh():
    """Set both, load the page again, and YouTube's new player is told them; its own starting values don't replace them."""
    import json
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    src = read("web", "media_player.js").replace("import { subs } from './subtitles.js';",
                                                 "const subs = new Proxy({}, { get: (_, k) => (k === 'tall' ? () => 0 : k === 'look' ? () => ({ size: 'm' }) : () => '') });")
    js = """
const store = {}, told = [], win = { postMessage: (m) => told.push(JSON.parse(m)) };       // every player frame answers as `win`
const fake = () => new Proxy({ style: { setProperty() {} }, dataset: {}, classList: { toggle() {}, remove() {} }, contentWindow: win },
  { get: (t, k) => (k in t ? t[k] : (t[k] = k === 'querySelector' ? () => fake() : () => {})) });
let hear;
Object.assign(globalThis, { localStorage: { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } }, location: { hostname: 'x', origin: 'http://x' }, innerWidth: 1200, innerHeight: 800,
  document: { createElement: fake, importNode: fake, head: fake(), body: fake(), addEventListener() {} }, addEventListener: (e, f) => { if (e === 'message') hear = f; },
  DOMParser: class { parseFromString() { return { documentElement: {} }; } }, ResizeObserver: class { observe() {} }, BroadcastChannel: class { postMessage() {} },
  setInterval: () => 0, clearInterval() {} });
const load = async (n) => (await import('data:text/javascript,' + encodeURIComponent(SRC + '//' + n))).player;
const open = (p) => { told.length = 0; p.open({ kind: 'yt', id: 'abcdefghijk' }); };
const from = (d) => hear({ origin: 'https://www.youtube-nocookie.com', source: win, data: JSON.stringify(d) });
let p = await load(1);
open(p); from({ event: 'onReady' }); p.volume(35); p.mute();
p = await load(2);
open(p); from({ event: 'initialDelivery', info: { volume: 100, muted: false } }); from({ event: 'onReady' }); from({ event: 'infoDelivery', info: { volume: 100, muted: false } });
const sent = told.filter((m) => ['setVolume', 'mute', 'unMute'].includes(m.func)).map((m) => [m.func, ...m.args]);
console.log(JSON.stringify([sent, JSON.parse(store['lumi-watch-sound'] || 'null')]));
process.exit(0);
""".replace("SRC", json.dumps(src))
    r =subprocess.run(["node", "--input-type=module", "-"], input=js, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [[["setVolume", 35], ["mute"]], {"v": 35, "m": True}]


def test_the_mini_player_keeps_one_subtitle_line_and_a_plain_bar():
    player = read("web", "media_player.js")
    assert ".mp.mini .subs .subs-line:not(.subs-now)" in player and ".mp.mini .mp-site" in player and "mini: 0.5" in player


def test_the_islands_assistants_come_from_one_list():
    page, code = read("island", "src", "index.html"), read("island", "src", "island.js")
    assert "<span>Assistants</span>" in page and "<span>Claude</span>" not in page and "cl-t-" not in page
    listed = set(re.findall(r"^    (\w+): \{ name:", code[code.index("const ASSISTANTS = {"):][:600], re.M))
    behind = set(re.findall(r'"(\w+)": \(\w+_chat\.send', read("modules", "island_bridge.py")))
    assert listed == behind == {"claude", "codex"}


def test_watch_pages_scroll_as_one_page_and_the_player_goes_along():
    pages, player = read("web", "watch_browse.js"), read("web", "media_player.js")
    assert "#main-content:has(> .wb) { overflow-x:hidden; overflow-y:auto;" in pages
    assert ".wb .page-scroll { display:block; overflow:visible; }" in pages          # the cards don't scroll on their own
    assert "player.slot(slot, scroll)" in pages and "addEventListener('scroll', follow" in player
    assert "scroll.scrollTop = 0;                                   // the next page" in pages
    assert "box.style.clipPath = `inset(" in player                                  # never drawn over what is above the page


def test_twitch_chat_is_drawn_as_text_with_checked_pictures():
    chat, pages, player = read("web", "twitch_chat.js"), read("web", "watch_browse.js"), read("web", "media_player.js")
    assert "innerHTML" not in chat and "insertAdjacentHTML" not in chat and "justinfan" in chat      # read without an account
    assert "PASS " not in chat and "oauth" not in chat.lower()
    assert all(h in chat for h in ("cdn.7tv.app", "cdn.betterttv.net", "cdn.frankerfacez.com"))
    assert "live_chat?v=${now.id}" in pages and "live_chat_replay?continuation=" in pages and "Return YouTube Dislike" in pages
    assert "what: 'chat', id: now.id" in pages          # the server reads id; "i" found nothing
    assert 'm.at = stay()' in pages and 'm.at = 0; said' not in pages      # a tab keeps your place
    assert "canSeek() ? SEEK : 0" in player and "max-content minmax(0, 1fr)" in player


def test_twitch_chat_lines_and_emotes():
    """Emote places count whole characters, and an overlay is told apart."""
    import json
    import shutil
    import subprocess
    if not shutil.which("node"):
        return
    src = read("web", "twitch_chat.js").replace("import { btn, el } from './home_shelves.js';", "")
    js = "globalThis.matchMedia = () => ({ matches: false });\n" + src + """
const m = parse('@emotes=25:2-6;display-name=Ada\\\\sB :ada!a@b PRIVMSG #bee :\\u{1F600} Kappa hi Wide');
const e = new Map([['Wide', { src: 'w', over: true }]]);
console.log(JSON.stringify([m.what, m.to, m.who, m.tags['display-name'], pieces(m.text, m.tags.emotes, e), parse('PING :x').what]));
"""
    got = json.loads(subprocess.run(["node", "--input-type=module", "-"], input=js, capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert got[:4] == ["PRIVMSG", "#bee", "ada", "Ada B"] and got[5] == "PING"
    assert [p.get("text", p.get("name")) for p in got[4]] == ["\U0001F600 ", "Kappa", " hi ", "Wide"] and got[4][3]["over"]
