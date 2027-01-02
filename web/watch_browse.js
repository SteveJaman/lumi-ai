/* Watch (this PC only): For you, YouTube, Twitch and Holodex, four pages with one switch. Only For you mixes the platforms;
 * on the others the sections, the search, the lists, who is live and what plays are that platform's and nobody else's. What
 * plays from one platform moves to the corner when you open another one's page (web/media_player.js).
 * Data: /api/home/channels (who is live, newest videos), /api/watch (modules/watch.py), /api/holodex. Each page comes back as
 * you left it: section, filter, where you were in the list. Text from the sites is written with textContent. */

import { btn, channelPanel, clock, el, forYou, ghostCard, holoRows, liveRail, liveRows, mediaCard, needCss, picture, say, sideways, SITE, siteRows, tabBar, twRow, wantedTab, when, ytRow, clockTime } from './home_shelves.js';
import { mountTogether, togetherReady } from './watch_together.js';
import { subs } from './subtitles.js';
import { mountTwitchChat } from './twitch_chat.js';
import { endlessFeed, feedKey } from './watch_feed.js';
import { kept, linkOf, lists, openOutside, platformOf, player, same, setKept, siteOf, watch } from './media_player.js';
import { appOn } from './optional_apps.js';

const CSS = `
/* The whole page scrolls as one, like the sites' own: title, sections, player and cards. */
#main-content:has(> .wb) { overflow-x:hidden; overflow-y:auto; scrollbar-gutter:stable; } #main-content > .page.wb { flex:none; display:block; overflow:visible; min-height:100%; }
/* One column for the back link, title, sections, player and cards: they share their left and right edges. */
html[data-lumi-theme][data-ds][data-surface="web"] #main-content:has(> .wb) { --lumi-col:1480px; --page-side:max(var(--lumi-gutter), calc((100% - var(--lumi-col)) / 2)); }
html[data-lumi-theme][data-ds][data-surface="web"] #app-shell .wb .wb-top { display:grid; grid-template-columns:minmax(0, 1fr) auto minmax(0, 1fr); align-items:center; gap:10px 28px; padding-top:18px !important; padding-bottom:10px !important; }
.wb-top .page-title { line-height:1.2; }
/* The site tabs are in the middle on all four pages; the search ends the row. Back sits under the header, clear of its words. */
html[data-lumi-theme][data-ds][data-surface="web"] #app-shell .page.wb > .page-header.wb-top + .section-strip { margin-top:0; margin-bottom:12px; }
.wb-top > .hs-tabs { grid-column:2; flex-wrap:nowrap; } .wb-top > :is(.wb-find, .push) { grid-column:3; justify-self:end; } .wb-top > .wb-find { width:100%; }
/* Cards read like YouTube's: its typeface, a medium 16 px title on two lines, the channel, then the details. */
.wb { --font-sans:Roboto, Arial, sans-serif; }
.wb .hs-item .hs-name { font-size:16px; font-weight:500; line-height:22px; } .wb .hs-item .hs-sub { font-size:14px; line-height:20px; } .wb .hs-lane .hs-name { -webkit-line-clamp:2; }
.wb .hs-item .hs-sub > span { display:block; } .wb .hs-item .hs-sub > i { display:none; } .wb :is(.wb-part, .wb-line, .hs-rail-head) h2 { font-size:20px; font-weight:700; line-height:28px; }
@media (max-width:1300px) { .wb .page-sub { display:none; } }
.wb-find { display:flex; gap:8px; flex:1 1 260px; max-width:440px; margin-left:auto; } .wb-find input { height:40px; } #app-shell .wb-find .btn { min-height:40px; }
.wb-find input, .wb-field { flex:1; min-width:0; min-height:40px; box-sizing:border-box; padding:8px 12px; border:1px solid var(--border); border-radius:var(--shape-input, 10px); background:var(--bg-elev); color:var(--text); font:inherit; font-size:14px; }
.wb-stage { flex:none; display:grid; grid-template-columns:minmax(0, 1fr) 12px var(--wb-side, 340px); gap:0 4px; padding:0 var(--page-side) 12px; }
.wb-stage[hidden], .wb-find[hidden], .wb-bar[hidden], .wb .hs-tabs[hidden] { display:none !important; } .wb-stage.wide { grid-template-columns:minmax(0, 1fr); }
.wb-slot { width:100%; height:calc(clamp(300px, min(46vh, 100vh - 480px), 620px) + var(--wb-extra, 48px)); border-radius:12px; background:#07090d; }
.wb-stage.wide .wb-slot { height:calc(clamp(300px, 54vh, 760px) + var(--wb-extra, 48px)); }
.wb-grip { grid-column:2; grid-row:1; align-self:stretch; display:grid; place-items:center; border:0; border-radius:6px; cursor:col-resize; touch-action:none; } .wb-grip::before { content:''; width:4px; height:44px; border-radius:4px; background:var(--border); }
.wb-grip:hover::before, .wb-grip:focus-visible::before { background:var(--accent); } .wb-grip:focus-visible { outline:2px solid var(--accent); outline-offset:-2px; } .wb-stage.wide .wb-grip { display:none; } .wb.dragging iframe, body.wb-drag .mp iframe { pointer-events:none; }
/* Theater: the picture and the chat, nothing else. */
body.mp-theater :is(.sidebar, .section-strip, .topbar) { display:none !important; } body.mp-theater .app { grid-template-columns:minmax(0, 1fr) !important; }
body.mp-theater .wb :is(.wb-top, .wb-bar, .page-scroll) { display:none !important; }
body.mp-theater .wb-stage { flex:1 1 auto; min-height:0; grid-template-rows:minmax(0, 1fr) auto; padding:10px 12px; } body.mp-theater .wb-stage .wb-slot { height:100%; min-height:0; }
body.mp-theater #main-content > .page.wb { display:flex; flex-direction:column; min-height:0; position:fixed; inset:0; z-index:60; background:var(--bg); } body.mp-theater .mp { z-index:91; }
/* As on Twitch: no title or like bar and no tabs beside the chat. A permission you asked for still shows. */
body.mp-theater .wb-info:not(:has(.wb-ask)), body.mp-theater .wb-info:has(.wb-ask) > :not(.wb-ask), body.mp-theater .wb-side > .hs-tabs { display:none !important; }
.wb-info { grid-column:1 / -1; display:flex; flex-wrap:wrap; align-items:center; gap:6px 14px; padding-top:10px; min-width:0; }
.wb-info > div { flex:1 1 260px; min-width:0; }
.wb-info strong { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:15.5px; font-weight:650; color:var(--text); }
html[data-lumi-theme][data-ds] #app-shell .wb-info .btn[aria-pressed=true] { background:var(--accent-bg) !important; box-shadow:inset 0 0 0 1px var(--accent) !important; color:var(--accent-hi, var(--accent)) !important; }
.wb-facts { margin:2px 0 0; font-size:13.5px; color:var(--text-dim); font-variant-numeric:tabular-nums; } .wb-facts a { color:inherit; } .wb-facts b { color:var(--text); font-weight:600; }
.wb-info .wb-more-about { flex:1 0 100%; font-size:14px; color:var(--text-dim); } .wb-more-about summary { width:max-content; min-height:28px; cursor:pointer; color:var(--text); font-weight:600; } .wb-more-about p { max-width:80ch; max-height:240px; overflow-y:auto; margin:4px 0 0; line-height:1.5; white-space:pre-line; overflow-wrap:anywhere; }
.wb-tw { display:flex; flex-direction:column; gap:6px; height:100%; min-height:0; } .wb .wb-tw .wb-pick select { max-width:none; flex:1; min-width:0; } .wb-tw > :last-child { flex:1; min-height:0; }
.wb-ask { flex:1 0 100%; display:flex; flex-wrap:wrap; align-items:center; gap:8px 14px; padding:10px 14px; border:1px solid var(--border); border-radius:10px; font-size:14px; line-height:1.45; } .wb-ask p { flex:1 1 300px; max-width:75ch; margin:0; }
.wb-said { display:grid; grid-template-columns:32px minmax(0, 1fr); gap:2px 10px; padding:10px 4px; font-size:14px; line-height:1.45; } .wb-said .wb-face { grid-row:1 / 4; width:32px; height:32px; font-size:13px; }
.wb-said b { font-size:13px; font-weight:600; color:var(--text); } .wb-said b span, .wb-said small { font-size:12.5px; font-weight:400; color:var(--text-dim); } .wb-said p { margin:0; color:var(--text); white-space:pre-line; overflow-wrap:anywhere; }
.wb-side { grid-column:3; grid-row:1; display:flex; flex-direction:column; gap:8px; min-height:0; min-width:0; } .wb-stage.wide .wb-side { display:none; }
.wb-side > .hs-tabs { flex:none; flex-wrap:nowrap; gap:2px; overflow-x:auto; scrollbar-width:none; } .wb-side > .hs-tabs button { flex:1 0 auto; padding:0 7px; font-size:13px; white-space:nowrap; }
.wb-side .wb-in { flex:1 1 0; min-height:0; overflow-y:auto; scrollbar-width:thin; } .wb-side .wb-in[hidden] { display:none; }
.wb-chat { display:block; width:100%; height:100%; border:0; border-radius:10px; background:#18181b; }
.wb-live { display:grid; grid-template-columns:84px minmax(0, 1fr); align-items:center; gap:10px; width:100%; padding:6px; border:0; border-radius:10px; background:none; color:var(--text); font:inherit; text-align:left; cursor:pointer; }
.wb-live:hover { background:var(--bg-hover); } .wb-live[aria-current=true] { background:var(--accent-bg); }
.wb-live:focus-visible { outline:2px solid var(--accent); outline-offset:-2px; }
.wb-live i { position:relative; display:block; aspect-ratio:16/9; border-radius:6px; overflow:hidden; background:var(--bg-hover); } .wb-live img { width:100%; height:100%; object-fit:cover; }
.wb-live b, .wb-live small { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; } .wb-live b { font-size:13.5px; } .wb-live small { font-size:12.5px; color:var(--text-dim); }
.wb-bar { flex:none; display:flex; flex-wrap:wrap; align-items:center; gap:4px 12px; min-height:40px; padding:0 var(--page-side) 8px; }
:is(.wb-bar, .wb-top) .push { display:flex; gap:8px; margin-left:auto; }
.wb .page-scroll { display:block; overflow:visible; }
html[data-lumi-theme][data-ds] #app-shell .wb .page-scroll { padding-top:8px !important; }
.wb-body > .wb-body:empty, .wb-body[hidden], .wb-part[hidden] { display:none; }
.wb-body { display:grid; grid-template-columns:minmax(0, 1fr); gap:22px; }
.wb-part { display:grid; grid-template-columns:minmax(0, 1fr); gap:12px; min-width:0; } .wb-part > h2, .wb-line h2 { margin:0; font-size:17px; font-weight:650; color:var(--text); }
.wb-line { display:flex; flex-wrap:wrap; align-items:center; gap:6px 14px; }
.wb .hs-media { grid-template-columns:repeat(auto-fill, minmax(236px, 1fr)); gap:22px 16px; }
.wb .hs-item > div { position:relative; padding-right:36px; justify-self:stretch; }
.wb-more { position:absolute; top:-6px; right:-4px; width:34px; height:34px; border:0; border-radius:999px; background:none; color:var(--text-dim); font:inherit; font-size:18px; line-height:1; cursor:pointer; }
.wb-more:hover { background:var(--bg-hover); color:var(--text); } .wb-more:focus-visible, .wb-name:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
.wb-menu { position:fixed; inset:auto; margin:0; min-width:200px; max-width:290px; padding:6px; border:1px solid var(--border); border-radius:12px; background:var(--bg-elev); color:var(--text); box-shadow:0 14px 40px rgba(0,0,0,.35); }
.wb-menu button { display:block; width:100%; min-height:38px; padding:0 12px; border:0; border-radius:8px; background:none; color:inherit; font:inherit; font-size:14px; text-align:left; cursor:pointer; }
.wb-menu button:hover, .wb-menu button:focus-visible { background:var(--bg-hover); outline:none; box-shadow:inset 0 0 0 1px var(--border); }
.wb-chans { display:grid; grid-template-columns:repeat(auto-fill, minmax(270px, 1fr)); gap:0 28px; }
.wb-chan { position:relative; display:flex; align-items:center; gap:12px; min-width:0; padding:9px 40px 9px 0; border-bottom:1px solid var(--border); }
.wb-chan .wb-more { top:50%; transform:translateY(-50%); right:0; }
.wb-face { flex:none; display:grid; place-items:center; width:38px; height:38px; border-radius:50%; overflow:hidden; background:var(--bg-hover); color:var(--text-dim); font-size:15px; font-weight:700; } .wb-face.big { width:64px; height:64px; font-size:24px; } .wb-face img { width:100%; height:100%; object-fit:cover; }
.wb-name { display:block; max-width:100%; min-height:24px; padding:0; border:0; border-radius:4px; background:none; color:var(--text); font:inherit; font-size:14.5px; font-weight:650; text-align:left; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; cursor:pointer; } .wb-name:hover { text-decoration:underline; text-underline-offset:3px; }
.wb-chan > div { min-width:0; }
.wb-about { max-width:75ch; margin:0; font-size:14px; line-height:1.5; color:var(--text-dim); white-space:pre-line; overflow-wrap:anywhere; display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; }
.wb-cats { display:grid; grid-template-columns:repeat(auto-fill, minmax(130px, 1fr)); gap:20px 16px; }
.wb-cat { display:grid; gap:8px; padding:0; border:0; border-radius:10px; background:none; color:var(--text); font:inherit; font-size:14px; font-weight:600; text-align:left; cursor:pointer; } .wb-cat i { display:block; aspect-ratio:3/4; border-radius:10px; overflow:hidden; background:var(--bg-hover); } .wb-cat img { width:100%; height:100%; object-fit:cover; } .wb-cat:hover img { filter:brightness(1.12); } .wb-cat:focus-visible { outline:2px solid var(--accent); outline-offset:3px; }
.wb-cat span { overflow-wrap:anywhere; }
.wb-group { margin:auto; width:min(380px, calc(100vw - 32px)); padding:20px; border:1px solid var(--border); border-radius:14px; background:var(--bg-elev); color:var(--text); } .wb-group form { display:grid; gap:14px; } .wb-group label { display:grid; gap:8px; font-size:14px; } .wb-group::backdrop { background:rgba(4,6,10,.6); }
.wb-pick { display:inline-flex; align-items:center; gap:8px; font-size:13.5px; color:var(--text-dim); } .wb-pick select { min-height:36px; max-width:190px; padding:0 10px; border:1px solid var(--border); border-radius:var(--shape-input, 10px); background:var(--bg-elev); color:var(--text); font:inherit; font-size:13.5px; } .wb-pick select:focus-visible { outline:2px solid var(--accent); outline-offset:1px; }
.wb-tools { display:grid; grid-template-columns:minmax(0, 1fr); gap:10px; }
.wb-line > .push { margin-left:auto; }
@media (max-width:1100px) { .wb-stage { --wb-side:300px; } }
@media (max-width:860px) {
  .wb-stage, .wb-stage.wide { grid-template-columns:minmax(0, 1fr); padding-inline:0; }
  .wb-slot, .wb-stage.wide .wb-slot { height:calc(clamp(200px, 56.25vw, 44vh) + var(--wb-extra, 48px)); border-radius:0; }
  .wb-grip { display:none; }
  .wb-info { padding-inline:var(--page-side); } .wb-info > div:first-child { flex:1 0 100%; } .wb-side { grid-column:1; grid-row:auto; height:38vh; padding:8px var(--page-side) 0; }
}
@media (max-width:1180px) { html[data-lumi-theme][data-ds][data-surface="web"] #app-shell .wb .wb-top { grid-template-columns:minmax(0, 1fr) auto; } .wb-top > .hs-tabs { grid-column:1 / -1; grid-row:2; justify-self:center; } .wb-top > :is(.wb-find, .push) { grid-column:2; } .wb-top > .wb-find { width:min(340px, 38vw); } }
@media (max-width:760px) {
  html[data-lumi-theme][data-ds][data-surface="web"] #app-shell .wb .wb-top { grid-template-columns:minmax(0, 1fr); } .wb-top > * { grid-column:1 !important; grid-row:auto !important; } .wb-top > .wb-find { width:100%; } .wb-top > .push { justify-self:start; margin-left:0; } .wb-top > .hs-tabs { justify-self:start; }
  .wb .page-header { padding-bottom:8px !important; } .wb .page-sub { display:none; }
  .wb-find { flex-basis:100%; max-width:none; margin:0; } .wb-find input, .wb-field, .wb-menu button, #app-shell .wb .btn { min-height:44px !important; }
  .wb-bar .push { margin-left:0; } .wb-bar .hs-tabs { flex-wrap:nowrap; flex-basis:100%; min-width:0; overflow-x:auto; scrollbar-width:none; } .wb-bar .hs-tabs button { flex:none; }
  .wb .hs-media { grid-template-columns:minmax(0, 1fr); gap:14px; } .wb-more { width:44px; height:44px; top:-10px; right:-8px; }
  .wb-cats { grid-template-columns:repeat(3, minmax(0, 1fr)); gap:14px 12px; } .wb-chan { min-height:44px; }
  .wb-top .hs-tabs { flex:none; } #app-shell .wb .wb-pick select { height:44px !important; min-height:44px !important; max-width:150px; }
}
`;
const TABS = {
  watch: [['you', 'For you']],
  youtube: [['discover', 'Home'], ['channels', 'Subscriptions'], ['latest', 'Videos'], ['live', 'Live'], ['playlists', 'Playlists'], ['history', 'History'], ['later', 'Watch later']],
  twitch: [['channels', 'Following'], ['live', 'Live channels'], ['discover', 'Browse'], ['categories', 'Categories'], ['clips', 'Clips'], ['vods', 'Past broadcasts'], ['history', 'History'], ['later', 'Saved']],
  holodex: [['onair', 'Live'], ['upcoming', 'Upcoming'], ['agencies', 'Agencies'], ['talents', 'Talents'], ['clips', 'Clips'], ['favorites', 'Favorites'], ['later', 'Saved']],
};
const TITLE = { watch: 'For you', youtube: 'YouTube', twitch: 'Twitch', holodex: 'Holodex' };
const ABOUT = { watch: 'The best of everything you follow, from every platform.', youtube: 'Find something new, or see what your channels made.', twitch: 'Who is live, what they play, and what you missed.', holodex: 'VTubers you follow, live and coming up.' };
const FIND = { watch: 'Search YouTube or paste a link', youtube: 'Search YouTube or paste a link', twitch: 'Search Twitch or paste a link', holodex: 'Filter, or paste a link' };
/* A link typed into the search bar is added, not searched for. */
const LINK = /^(https?:\/\/)?((www|m|music)\.)?(youtube\.com|youtu\.be|holodex\.net|clips\.twitch\.tv|twitch\.tv)\/\S+$/i;
/* YouTube's own sections (their numbers are the API's); '' is made from your subscriptions. */
const SECTIONS = [['', 'Suggested'], ['0', 'Popular'], ['10', 'Music'], ['20', 'Gaming'], ['28', 'Science & tech'], ['27', 'Learning'], ['1', 'Film'], ['23', 'Comedy'], ['24', 'Entertainment'], ['26', 'How-to'], ['17', 'Sports'], ['25', 'News'], ['19', 'Travel'], ['15', 'Animals'], ['2', 'Cars']];
const LANGS = ['en', 'ja', 'ko', 'es', 'fr', 'de', 'pt', 'it', 'ru', 'zh', 'th', 'vi', 'id', 'tr', 'pl', 'ar'];
const LANDS = ['US', 'GB', 'CA', 'AU', 'JP', 'KR', 'DE', 'FR', 'ES', 'MX', 'BR', 'IT', 'IN', 'ID', 'TH', 'VN', 'PH', 'TW'];
const nameOf = (type, code) => { try { return new Intl.DisplayNames(undefined, { type }).of(code); } catch { return code; } };
const stored = (key, first) => { try { return localStorage.getItem(key) ?? first; } catch { return first; } };
const store = (key, v) => { try { localStorage.setItem(key, v); } catch { /* fine */ } };
const here = (navigator.language || 'en-US').split('-');
const PERIODS = [['day', 'Last 24 hours'], ['week', 'Last 7 days'], ['month', 'Last 30 days']];
const own = (site) => { const t = stored(`lumi-watch-tab-${site}`, ''); return TABS[site].some(([id]) => id === t) ? t : TABS[site][0][0]; };
const fresh = (site) => ({ tab: own(site), topic: '', got: {}, wide: {}, stack: [], group: '', at: 0, find: '', all: false });
const memory = { watch: fresh('watch'), youtube: fresh('youtube'), twitch: fresh('twitch'), holodex: fresh('holodex') };

/* Where you were on each site (channel, search, topic, group) is kept over a refresh, for this tab only. Never what a site answered. */
const PLACE = 'lumi-watch-place', plain = (o) => Object.fromEntries(Object.entries(o).filter(([k, v]) => k !== 'error' && ['string', 'number', 'boolean'].includes(typeof v)));
try {
  const was = JSON.parse(sessionStorage.getItem(PLACE)) || {};
  for (const [site, m] of Object.entries(memory)) {
    const { stack, ...rest } = was[site] || {};
    Object.assign(m, plain(rest), Array.isArray(stack) ? { stack: stack.map(plain) } : {});
    m.tab = own(site);
  }
} catch { /* the start of each page */ }
function keepPlace() {
  try { sessionStorage.setItem(PLACE, JSON.stringify(Object.fromEntries(Object.entries(memory).map(([site, m]) => [site, { ...plain(m), stack: m.stack.map(plain) }])))); } catch { /* fine */ }
}
addEventListener('pagehide', keepPlace);
let holo = null, setup = null;                            // Holodex: who is live, and your channels and groups
let feed = null, sideTab = 'live', wide = false;          // the last answer and the player's side, kept between visits
try { sideTab = localStorage.getItem('lumi-watch-side') || 'chat'; wide = sideTab === 'none'; } catch { /* fine */ }
const row2item = (r) => ({ kind: r.kind, id: r.id, title: r.title, who: r.who, cid: r.cid, secs: r.secs, embed: r.embed, live: r.live, ...(r.site === 'holodex' ? { page: 'holodex' } : {}) });
const fromKept = (x) => ({ ...x, site: platformOf(x), key: `${x.kind}:${x.id}`, live: false, soon: false, at: x.kind === 'tw' ? 'channel' : x.kind === 'clip' ? 'clip' : '',
  img: x.kind === 'yt' ? `https://i.ytimg.com/vi/${x.id}/mqdefault.jpg` : '' });

export function renderWatchBrowse(main, { site, api, navigate, socket, setTeardown }) {
  needCss();
  if (!document.getElementById('wb-style')) { const s = el('style'); s.id = 'wb-style'; s.textContent = CSS; document.head.append(s); }
  store('lumi-watch-site', site);
  const mixed = site === 'watch', name = TITLE[site], m = memory[site], t = clock(), want = wantedTab();
  if (want && TABS[site].some(([id]) => id === want)) { m.tab = want; m.stack = []; m.at = 0; }
  let gone = false, failed = '', drawn = '', said = '', turn = 0, onView = [];      // onView: what Surprise me picks from
  const page = el('div', 'page wb'), head = el('div', 'page-header wb-top'), titles = el('div');
  titles.append(el('h1', 'page-title', name), el('div', 'page-sub', ABOUT[site]));
  const holoSite = site === 'holodex', videos = appOn('videos'), sites = tabBar('Platform', ['watch', ...(videos ? ['youtube', 'twitch'] : []), ...(appOn('holodex') ? ['holodex'] : [])].map((s) => [s, TITLE[s]]), (id) => navigate(id));
  sites.mark(site);

  // ── search ──
  const form = el('form', 'wb-find'), q = el('input'), go = el('button', 'btn', 'Search');
  q.type = 'search';
  q.maxLength = 100;
  q.placeholder = FIND[site] || '';
  q.setAttribute('aria-label', FIND[site]);
  const isLink = () => LINK.test(q.value.trim());
  q.addEventListener('input', () => { go.textContent = isLink() ? 'Add link' : 'Search'; if (holoSite) { m.find = isLink() ? '' : q.value; draw(); } });
  if (holoSite) q.value = m.find;
  go.type = 'submit';
  form.setAttribute('role', 'search');
  form.append(q, ...(holoSite ? [] : [go]));      // Holodex filters as you type
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const text = q.value.trim();
    if (!text) return;
    if (isLink()) askLink(text);
    else if (mixed) { memory.youtube.stack.push({ view: 'search', q: text, at: 0 }); navigate('youtube'); }      // For you searches YouTube
    else if (!holoSite) push({ view: 'search', q: text });
  });
  head.append(titles, sites, form);

  // ── the player's place ──
  const stage = el('div', 'wb-stage'), grip = el('div', 'wb-grip'), slot = el('div', 'wb-slot'), info = el('div', 'wb-info'), side = el('div', 'wb-side');
  const facts = { of: '', d: {}, error: '', ask: false, open: false }, talk = { of: '', order: '', rows: null, next: '', error: '', busy: false };      // what the site says about it, and its comments
  const sideHead = el('div', 'hs-tabs'), sideList = el('div', 'wb-in'), sideChat = el('div', 'wb-in'), sideWith = el('div', 'wb-in');
  let withOff = null;
  stage.hidden = true;
  side.append(sideHead, sideChat, sideList, sideWith);
  stage.append(slot, grip, side, info);
  // The chat's width: drag, or the arrow keys.
  const SIDE = [260, 560], width = (n) => { const w = Math.max(SIDE[0], Math.min(SIDE[1], innerWidth * 0.5, n)); stage.style.setProperty('--wb-side', `${Math.round(w)}px`); grip.setAttribute('aria-valuenow', String(Math.round(w))); player.place(); return Math.round(w); };
  let sideW = Number(stored('lumi-watch-side-w', '')) || 0;
  grip.tabIndex = 0;
  for (const [k, v] of [['role', 'separator'], ['aria-orientation', 'vertical'], ['aria-label', 'Width of the chat'], ['aria-valuemin', SIDE[0]], ['aria-valuemax', SIDE[1]]]) grip.setAttribute(k, String(v));
  if (sideW) width(sideW);
  grip.addEventListener('pointerdown', (e) => {
    grip.setPointerCapture(e.pointerId);
    document.body.classList.add('wb-drag'); page.classList.add('dragging');         // the frames would swallow the pointer
    const from = e.clientX, start = side.offsetWidth, move = (x) => { sideW = width(start + from - x.clientX); };
    const done = () => { grip.removeEventListener('pointermove', move); document.body.classList.remove('wb-drag'); page.classList.remove('dragging'); store('lumi-watch-side-w', String(sideW)); };
    grip.addEventListener('pointermove', move);
    grip.addEventListener('lostpointercapture', done, { once: true });
  });
  grip.addEventListener('keydown', (e) => { const step = { ArrowLeft: 20, ArrowRight: -20 }[e.key]; if (step) { e.preventDefault(); sideW = width(side.offsetWidth + step); store('lumi-watch-side-w', String(sideW)); } });

  const bar = el('div', 'wb-bar'), scroll = main, cards = el('div', 'page-scroll'), body = el('div', 'wb-body');
  const tabs = tabBar(`${name} sections`, TABS[site], (id) => { m.tab = id; store(`lumi-watch-tab-${site}`, id); m.stack = []; m.at = stay(); said = ''; browsing = true; draw(true); });
  const panel = channelPanel({ api, navigate, sites: holoSite || mixed ? [] : [site], onOpen: () => { manage.setAttribute('aria-expanded', 'true'); scroll.scrollTop = 0; }, onTake: () => load() });
  const manage = btn('Sign-in and channels', 'btn btn-sm', () => {
    const show = !panel.isOpen();
    panel.show(show ? [site] : []);
    manage.setAttribute('aria-expanded', String(show));
    if (show) scroll.scrollTop = 0;
  });
  manage.setAttribute('aria-expanded', 'false');
  const acts = el('div', 'push'), again = btn('Refresh', 'btn btn-sm', () => refresh());
  if (!mixed) acts.append(holoSite ? again : manage);      // subtitles are switched on the player, where something plays
  tabs.hidden = mixed;
  if (mixed) bar.hidden = true; else bar.append(tabs, acts);
  const rail = liveRail();
  const notes = el('div', 'hs-notes');
  notes.setAttribute('role', 'status');
  body.append(panel.box, notes, rail.box, el('div', 'wb-body'));
  const view = body.lastChild;
  // Under an open video: a feed that grows as you scroll, in the section's place until you pick a section.
  const feedBox = el('section', 'wb-part'), feedGrid = el('div', 'hs-media'), feedEnd = el('div');
  feedBox.append(el('h2', '', 'More to watch'), feedGrid, feedEnd);
  feedBox.hidden = true;
  feedEnd.setAttribute('role', 'status');
  feedEnd.style.minHeight = '1px';
  body.append(feedBox);
  let browsing = m.stack.length > 0, endless = null, feedOf = '', loaded;
  const ready = new Promise((done) => { loaded = done; });
  const near = new IntersectionObserver((seen) => { if (seen.some((x) => x.isIntersecting)) endless?.more(); }, { root: main, rootMargin: '0px 0px 600px' });
  cards.append(body);
  page.append(head, stage, bar, cards);
  main.replaceChildren(...main.querySelectorAll(':scope > .section-strip'), page);

  const look = (o) => api(`/api/watch/look?${new URLSearchParams({ site, ...o })}`);
  const tell = (text) => { said = text; draw(); };
  async function mark(what, bodyOf) { try { await lists.change(what, bodyOf); said = ''; draw(); } catch (e) { tell(e.message); } }
  const start = (r, at = 0, withSubs = false) => { said = ''; if (mixed) { watch({ ...r, subs: withSubs }, at); return; } browsing = false; player.open({ ...row2item(r), page: site, subs: withSubs }, at); body.style.minHeight = ''; scroll.scrollTop = 0; draw(); };      // up to the player

  // ── moving around: a channel, a playlist, a category or a search over a section ──
  const top = () => m.stack[m.stack.length - 1] || null;
  // Another tab or chip keeps your place: the old height is held while the new list loads, so the page can't jump up.
  function stay() {
    const y = scroll.scrollTop, from = body.getBoundingClientRect().top - scroll.getBoundingClientRect().top + y;
    body.style.minHeight = `${Math.max(0, y + scroll.clientHeight - from)}px`;
    return y;
  }
  function push(entry) {
    const on = top();
    if (on) on.at = scroll.scrollTop; else m.at = scroll.scrollTop;
    m.stack.push({ ...entry, at: 0 });
    browsing = true;
    draw(true);
  }
  function back() { m.stack.pop(); draw(true); }
  const openChannel = (cid, who) => {
    const [where, id] = cid.split(':');
    if (where === site) push({ view: 'channel', id, name: who }); else { memory[where].stack.push({ view: 'channel', id, name: who, at: 0 }); navigate(where); }
  };

  // ── the ⋯ menu ──
  function menu(b, items) {
    const box = el('div', 'wb-menu');
    box.setAttribute('popover', 'auto');
    box.setAttribute('role', 'menu');
    for (const [label, fn] of items.filter(Boolean)) {
      const x = btn(label, '', () => { box.hidePopover(); fn(); });
      x.setAttribute('role', 'menuitem');
      box.append(x);
    }
    box.addEventListener('toggle', (e) => { if (e.newState === 'closed') { b.setAttribute('aria-expanded', 'false'); box.remove(); } });
    box.addEventListener('keydown', (e) => {
      const step = { ArrowDown: 1, ArrowUp: -1 }[e.key], all = [...box.children];
      if (step) { e.preventDefault(); all[(all.indexOf(document.activeElement) + step + all.length) % all.length].focus(); }
    });
    page.append(box);
    box.showPopover();
    b.setAttribute('aria-expanded', 'true');
    const r = b.getBoundingClientRect(), h = box.offsetHeight, w = box.offsetWidth;
    box.style.left = `${Math.max(8, Math.min(r.right - w, innerWidth - w - 8))}px`;
    box.style.top = `${r.bottom + h + 8 > innerHeight ? Math.max(8, r.top - h - 4) : r.bottom + 4}px`;
    box.firstChild.focus();
  }
  function more(label, items) {
    const b = btn('⋯', 'wb-more', () => menu(b, items()));
    b.setAttribute('aria-label', `More: ${label}`);
    b.setAttribute('aria-haspopup', 'menu');
    b.setAttribute('aria-expanded', 'false');
    return b;
  }
  function channelItems(cid, who) {
    const l = lists.get(), pinned = l.pins.includes(cid), quiet = l.mutes.includes(cid);
    return [[pinned ? 'Unpin channel' : 'Pin channel', () => mark('pin', { channel: cid, on: !pinned })],
      [quiet ? 'Unmute channel' : 'Mute channel', () => mark('mute', { channel: cid, on: !quiet })],
      [l.groups[cid] ? `Group: ${l.groups[cid]}` : 'Put in a group', () => askGroup(cid, who)]];
  }
  function askGroup(cid, who) {
    const d = el('dialog', 'wb-group'), f = el('form'), label = el('label', '', `Group for ${who}`), i = el('input', 'wb-field'), have = el('datalist'), acts = el('div', 'wb-line'), ok = el('button', 'btn btn-primary', 'Save');
    have.id = 'wb-groups';
    have.append(...[...new Set(Object.values(lists.get().groups))].sort().map((g) => { const o = el('option'); o.value = g; return o; }));
    i.setAttribute('list', have.id);
    i.maxLength = 40;
    i.placeholder = 'Music, study, friends…';
    i.value = lists.get().groups[cid] || '';
    ok.type = 'submit';
    acts.append(ok, btn('Cancel', 'btn', () => d.close()));
    label.append(i, have);
    f.append(label, el('p', 'hs-sub', 'Groups are filters above Videos and Live. Leave it empty for no group.'), acts);
    f.addEventListener('submit', (e) => { e.preventDefault(); d.close(); mark('group', { channel: cid, group: i.value }); });
    d.append(f);
    d.addEventListener('close', () => d.remove());
    page.append(d);
    d.showModal();
  }
  function card(r, extra = [], showSite = false, at = 0, inRail = false) {
    if (!inRail) onView.push(r);
    const withSubs = r.live && !subs.always() ? [btn('Watch with subtitles', 'btn btn-sm hs-watch', () => start(r, 0, true))] : [];
    const item = row2item(r), c = mediaCard(r, { onPlay: () => start(r, at), site: showSite, more: withSubs });
    c.lastChild.append(more(r.title, () => [
      ...extra,
      r.live || r.soon ? null : [kept('queue', r) ? 'Remove from up next' : 'Play next', () => setKept('queue', item, !kept('queue', r)).catch((e) => tell(e.message))],
      [kept('saved', r) ? 'Remove from saved' : siteOf(r) === 'youtube' && !r.live ? 'Watch later' : 'Save', () => setKept('save', item, !kept('saved', r)).catch((e) => tell(e.message))],
      ...(holoSite && r.cid ? [[`Open ${r.who || 'talent'}`, () => push({ view: 'talent', id: r.cid.split(':')[1], name: r.who })]] : r.cid && videos ? [[`Open ${r.who || 'channel'}`, () => openChannel(r.cid, r.who)]] : []),
      ...(r.cid && videos ? channelItems(r.cid, r.who) : []),
      r.kind === 'yt' && site === 'youtube' ? ['More like this', () => push({ view: 'search', q: likeThis(r.title), f: {} })] : null,
      r.gid && site === 'twitch' ? [`More ${r.game || 'like this'}`, () => push({ view: 'category', id: r.gid, name: r.game })] : null,
      [`Open on ${SITE[siteOf(r)].name}`, () => openOutside(linkOf(r))],
    ]));
    return c;
  }
  /** n rounded up to whole rows of the grid, so no card is left alone on a line. */
  const rowsOf = (n) => { const c = innerWidth <= 760 ? 1 : Math.max(1, Math.floor(((view.clientWidth || 900) + 16) / 252)); return Math.ceil(n / c) * c; };
  const grid = (cards) => { const g = el('div', 'hs-media'); g.append(...cards); return g; };
  function part(title, content, ...side) {
    const s = el('section', 'wb-part');
    if (title) { const h = el('div', 'wb-line'); h.append(el('h2', '', title), ...side); s.append(h); }
    if (content) s.append(content);
    return s;
  }
  function face(c, big) {
    const f = el('span', `wb-face${big ? ' big' : ''}`, c.img ? null : (c.name || '?').trim().charAt(0).toUpperCase());
    if (c.img) f.append(picture(c.img));
    f.setAttribute('aria-hidden', 'true');
    return f;
  }
  function channelRow(c) {
    const cid = `${site}:${c.id}`, r = el('div', 'wb-chan'), d = el('div'), l = lists.get();
    const about = c.by ? `Featured by ${c.by.join(', ')}${c.more ? ` and ${c.more} more` : ''}` : [c.live && 'Live now', c.from, l.pins.includes(cid) && 'pinned', l.mutes.includes(cid) && 'muted', l.groups[cid], c.game].filter(Boolean).join(' · ');
    const open = btn(c.name, 'wb-name', () => openChannel(cid, c.name));
    open.title = c.name;
    d.append(open, el('p', 'hs-sub', about));
    r.append(face(c), d, more(c.name, () => [...(site === 'twitch' ? [['Watch', () => start(twRow({ id: c.id, name: c.name, title: c.title }))]] : []), ...channelItems(cid, c.name)]));
    return r;
  }
  function categories(list) {
    const g = el('div', 'wb-cats');
    g.append(...list.map((c) => {
      const b = btn('', 'wb-cat', () => push({ view: 'category', id: c.id, name: c.name, img: c.img })), i = el('i');
      if (c.img) i.append(picture(c.img));
      b.append(i, el('span', '', c.name));
      return b;
    }));
    return g;
  }

  // ── Discover ──
  const change = (fn) => { fn(); turn += 1; draw(); };
  const heard = (r) => !lists.get().mutes.includes(r.cid);
  /** The answer a part of Discover keeps, by what was asked. */
  const slotOf = (key) => (m.got[key] ||= {});
  const likeThis = (title) => title.replace(/[[(【「|#].*$/u, (x, at) => (at > 12 ? '' : x)).replace(/[^\p{L}\p{N}\s'’-]/gu, ' ').split(/\s+/).filter(Boolean).slice(0, 7).join(' ') || title.slice(0, 60);
  function pick(label, options, value, on) {
    const box = el('label', 'wb-pick', label), s = el('select');
    s.append(...options.map(([v, text]) => { const o = el('option', '', text); o.value = v; return o; }));
    s.value = value;
    s.dataset.k = `pick:${label}`;
    s.addEventListener('change', () => change(() => on(s.value)));
    box.append(s);
    return box;
  }
  const lang = () => stored('lumi-watch-lang', LANGS.includes(here[0]) ? here[0] : '');
  const land = () => stored('lumi-watch-land', here[1]?.length === 2 ? here[1].toUpperCase() : 'US');
  const langPick = () => pick('Language', [['', 'Any'], ...LANGS.map((c) => [c, nameOf('language', c)])], lang(), (v) => store('lumi-watch-lang', v));
  const landPick = () => pick('Country', [...new Set([land(), ...LANDS])].map((c) => [c, nameOf('region', c)]), land(), (v) => store('lumi-watch-land', v));
  const surprise = () => btn('Surprise me', 'btn btn-sm', () => {
    const now = player.now(), all = onView.filter((r) => r.embed !== false && !r.soon && !same(r, now));
    if (all.length) start(all[Math.floor(Math.random() * all.length)]); else tell('Nothing to pick from yet. Try again when the page has loaded.');
  });
  /** The first few of a list, and a button for the rest. */
  function some(key, list, n, build) {
    const all = m.wide[key] || list.length <= n;
    return [build(all ? list : list.slice(0, n)), ...(all ? [] : [btn(`Show all ${list.length}`, 'btn btn-sm', () => change(() => { m.wide[key] = true; }))])];
  }
  function askTopic() {
    const d = el('dialog', 'wb-group'), f = el('form'), label = el('label', '', 'A topic to follow'), i = el('input', 'wb-field'), acts = el('div', 'wb-line'), ok = el('button', 'btn btn-primary', 'Add');
    i.maxLength = 60;
    i.placeholder = 'Indie games, lofi, woodworking…';
    ok.type = 'submit';
    acts.append(ok, btn('Cancel', 'btn', () => d.close()));
    label.append(i);
    f.append(label, el('p', 'hs-sub', 'Shows this month’s videos about it. Kept in Lumi, not on your account.'), acts);
    f.addEventListener('submit', async (e) => {
      e.preventDefault();
      const text = i.value.trim().replace(/\s+/g, ' ');
      if (!text) { i.focus(); return; }
      d.close();
      await mark('topic', { topic: text, on: true });
      if (lists.get().topics.includes(text)) change(() => { m.topic = `t:${text}`; });
    });
    d.append(f);
    d.addEventListener('close', () => d.remove());
    page.append(d);
    d.showModal();
  }
  /** Quick add: paste a link, see what it is, then watch or keep it. */
  function askLink(link) {
    const d = el('dialog', 'wb-group'), f = el('form'), label = el('label', '', 'A YouTube, Twitch or Holodex link'), i = el('input', 'wb-field');
    const out = el('p', 'hs-sub'), acts = el('div', 'wb-line'), find = el('button', 'btn btn-primary', 'Find');
    i.placeholder = 'https://youtu.be/…';
    find.type = 'submit';
    out.setAttribute('role', 'status');
    const idle = () => acts.replaceChildren(find, btn('Close', 'btn', () => d.close()));
    i.addEventListener('input', () => { out.textContent = ''; idle(); });
    f.addEventListener('submit', async (e) => {
      e.preventDefault();
      const url = i.value.trim();
      if (!url) { i.focus(); return; }
      find.disabled = true;
      out.textContent = 'Looking…';
      try {
        const { item, at } = await api('/api/watch', { method: 'POST', csrf: true, body: { do: 'resolve', url } });
        if (i.value.trim() !== url) return;
        out.textContent = [item.title, item.kind === 'tw' ? 'Twitch channel' : item.who, at ? `starts at ${clockTime(at)}` : '', item.embed ? '' : 'plays only on YouTube'].filter(Boolean).join(' · ');
        const keepIt = (what, list, text, done) => btn(kept(list, item) ? done : text, 'btn', async (ev) => {
          try { await setKept(what, item, true); ev.target.textContent = done; draw(); } catch (x) { out.textContent = x.message; }
        });
        acts.replaceChildren(btn(item.embed ? 'Watch now' : 'Open on YouTube', 'btn btn-primary', () => { d.close(); watch(item, at); }),
          keepIt('save', 'saved', 'Watch later', 'Saved'), keepIt('queue', 'queue', 'Play next', 'In up next'), btn('Close', 'btn', () => d.close()));
      } catch (x) { out.textContent = x.message; } finally { find.disabled = false; }
    });
    idle();
    label.append(i);
    f.append(label, out, acts);
    d.append(f);
    d.addEventListener('close', () => d.remove());
    page.append(d);
    d.showModal();
    i.value = link;
    f.requestSubmit();
  }
  function discoverYouTube() {
    const mine = lists.get().topics, tools = el('div', 'wb-tools'), line = el('div', 'wb-line');
    if (m.topic.startsWith('t:') && !mine.includes(m.topic.slice(2))) m.topic = '';
    const chips = tabBar('Topic', [...SECTIONS, ...mine.map((t) => [`t:${t}`, t])], (id) => { m.at = stay(); m.topic = id; turn += 1; draw(true); });
    chips.mark(m.topic);
    chips.dataset.strip = 'topic';
    const own = m.topic.startsWith('t:') ? m.topic.slice(2) : '';
    line.append(btn('Add a topic', 'btn btn-sm', askTopic), ...(own ? [btn('Remove this topic', 'btn btn-sm', () => mark('topic', { topic: own, on: false }))] : []), surprise());
    if (m.topic) line.append(landPick());
    tools.append(sideways(chips, 'topics'), line);
    const where = { region: land(), ...(lang() ? { lang: lang() } : {}) };
    if (own) {
      const query = { what: 'search', q: own, when: 'month', ...where }, o = slotOf(JSON.stringify(query));
      return [tools, ...asked(o, query, (d) => [d.videos.length ? grid(d.videos.map(ytRow).filter((r) => heard(r) && (r.live || r.secs > 60)).map((r) => card(r))) : say('Nothing new about this in the last month.', '', outside(own)), ...moreButton(o, query, 'videos')], true)];
    }
    const chart = (i) => ({ what: 'popular', ...(i ? { id: i } : {}), ...where });
    if (m.topic) {
      const query = chart(m.topic === '0' ? '' : m.topic), o = slotOf(JSON.stringify(query));
      return [tools, ...asked(o, query, (d) => [d.videos.length ? grid(d.videos.map(ytRow).filter(heard).map((r) => card(r))) : say('YouTube has nothing here for this country.'), ...moreButton(o, query, 'videos')], true)];
    }
    const near = slotOf('suggested'), pop = slotOf(JSON.stringify(chart('')));
    return [tools,
      ...asked(near, { what: 'suggested' }, (d) => {
        const vids = d.videos.map(ytRow).filter(heard), chans = d.channels.filter((c) => heard({ cid: `youtube:${c.id}` }));
        if (!chans.length) return [say('Your channels don’t feature others. The topics above still work.')];
        return [...(vids.length ? [part('New from channels yours recommend', el('p', 'hs-sub', 'You don’t follow these yet.'))] : []), ...(vids.length ? some('near', vids, rowsOf(9), (l) => grid(l.map((r) => card(r)))) : []),
          part('Channels you might like', el('span')), ...some('chans', chans, 12, (l) => { const box = el('div', 'wb-chans'); box.append(...l.map(channelRow)); return box; })];
      }, true),
      part('Popular right now', el('p', 'hs-sub', nameOf('region', land())), btn('See all', 'btn btn-sm', () => { m.at = 0; m.topic = '0'; turn += 1; draw(true); })),
      ...asked(pop, chart(''), (d) => [grid(d.videos.map(ytRow).filter(heard).slice(0, rowsOf(6)).map((r) => card(r)))], true)];
  }
  const recorded = (kind, v, who = v.who, login = v.login) => ({ kind, site: 'twitch', id: v.id, key: `${kind}:${v.id}`, title: v.title, who, cid: login ? `twitch:${login}` : '', live: false, soon: false, secs: v.secs,
    at: [when(v.at), v.views ? `${v.views.toLocaleString()} views` : ''].filter(Boolean).join(' · '), img: v.img, embed: true });
  function discoverTwitch() {
    const cats = lists.get().cats, tools = el('div', 'wb-tools'), line = el('div', 'wb-line'), where = lang() ? { lang: lang() } : {};
    line.append(langPick(), surprise());
    if (cats.length) { const c = tabBar('Pinned categories', cats.map((x) => [x.id, `Pinned: ${x.name}`]), (id) => push({ view: 'category', ...cats.find((x) => x.id === id) })); c.dataset.strip = 'cats'; tools.append(sideways(c, 'pinned categories')); }
    tools.append(line);
    const mine = { what: 'foryou', ...(cats.length ? { id: cats.slice(-6).map((c) => c.id).join(',') } : {}), ...where }, all = { what: 'streams', ...where };
    const a = slotOf(JSON.stringify(mine)), b = slotOf(JSON.stringify(all));
    return [tools,
      ...asked(a, mine, (d) => [
        ...(d.groups || []).flatMap((g) => {
          const rows = g.streams.map(twRow).filter(heard);
          const why = g.yours ? `${g.yours} channel${g.yours === 1 ? '' : 's'} you follow stream${g.yours === 1 ? 's' : ''} this` : 'Pinned by you';
          return rows.length ? [part(g.name, el('p', 'hs-sub', why), btn('See all', 'btn btn-sm', () => push({ view: 'category', id: g.id, name: g.name, img: g.img }))), grid(rows.slice(0, rowsOf(3)).map((r) => card(r)))] : [];
        }),
        ...(d.clips?.length ? [part('Clips of the day', grid(d.clips.map((c) => recorded('clip', c)).filter(heard).slice(0, rowsOf(5)).map((r) => card(r))))] : []),
      ], true),
      part('Popular right now', el('span')),
      ...asked(b, all, (d) => [grid(d.streams.map(twRow).filter(heard).map((r) => card(r))), ...moreButton(b, all, 'streams')], true)];
  }

  // ── what a section shows ──
  const following = () => (feed && !mixed ? feed.accounts[site] || null : null);
  /** Who you follow that is live on this page's platform; on For you, on all of them. */
  const liveHere = () => (mixed ? liveRows(feed, holo && holo.now) : holoSite ? (holo?.now && holo.now.source !== 'orgs' ? holoRows(holo.now).live : []) : siteRows(feed)[site].filter((r) => r.live));
  function inGroup(r) {
    const l = lists.get();
    return !m.group || (m.group === '*' ? l.pins.includes(r.cid) : l.groups[r.cid] === m.group);
  }
  function groupBar() {
    const l = lists.get(), groups = [...new Set(Object.entries(l.groups).filter(([c]) => c.startsWith(site)).map(([, g]) => g))].sort(), pins = l.pins.some((c) => c.startsWith(site));
    if (!groups.includes(m.group) && !(m.group === '*' && pins)) m.group = '';
    if (!groups.length && !pins) return [];
    const b = tabBar('Channel group', [['', 'Everyone'], ...(pins ? [['*', 'Pinned']] : []), ...groups.map((g) => [g, g])], (id) => { m.group = id; draw(); });
    b.mark(m.group);
    return [b];
  }
  const signIn = () => { const who = following(), b = btn(who?.ready ? `Sign in to ${name}` : `Set up ${name}`, 'btn btn-sm btn-primary', () => { panel.show([site]); manage.setAttribute('aria-expanded', 'true'); panel.signIn(site, b); }); return b; };
  function feedView(live) {
    if (!feed) return [failed ? el('span') : grid(Array.from({ length: 8 }, ghostCard))];
    const all = siteRows(feed)[site], list = all.filter((r) => (live ? r.live : !r.live) && inGroup(r)), out = groupBar(), x = feed[site], who = following();
    const going = !live && lists.get().history ? mineOf('seen').slice(0, 4) : [];
    if (going.length) out.push(part('Continue watching', grid(going.map(seenCard))));
    if (list.length) out.push(going.length ? part('Newest from your channels', grid(list.map((r) => card(r)))) : grid(list.map((r) => card(r))));
    else out.push(say(m.group ? 'Nothing here from this group right now.' : live ? 'Nobody you follow is live right now.' : who.connected || x.channels.length ? 'No new videos from your channels.' : `This fills with the channels you follow on ${name}.`));
    if (x.quiet.length) out.push(say(`${name} didn’t answer for ${x.quiet.join(', ')}.`));
    return out;
  }
  function seenCard(s) {
    const r = fromKept(s), left = s.secs && s.pos ? `${clockTime(s.pos)} of ${clockTime(s.secs)}` : when(new Date(s.at * 1000).toISOString());
    return card({ ...r, secs: 0, at: left }, [['Remove from continue watching', () => mark('forget', { item: s })]], mixed, s.pos);
  }
  function channelsView() {
    if (!feed) return [failed ? el('span') : say('Loading…')];
    const l = lists.get(), text = m.find.trim().toLowerCase(), live = new Set(siteRows(feed)[site].filter((r) => r.live).map((r) => r.cid));
    const own = site === 'youtube' ? 'subscription' : 'following';
    const everyone = [...following().following.map((c) => ({ ...c, from: own })), ...feed[site].channels.map((c) => ({ id: c.id, name: c.name, from: 'added by hand' }))]
      .map((c) => ({ ...c, live: live.has(`${site}:${c.id}`) }));
    const pin = (c) => l.pins.includes(`${site}:${c.id}`), list = everyone.filter((c) => c.name.toLowerCase().includes(text) && inGroup({ cid: `${site}:${c.id}` })).sort((a, b) => pin(b) - pin(a) || a.name.localeCompare(b.name));
    if (!everyone.length) return [say(`No channels yet. Sign in to ${name}, or add one by its link under Sign-in and channels.`)];
    const i = el('input', 'wb-field'), box = el('div', 'wb-chans'), line = el('div', 'wb-line');
    i.type = 'search';
    i.placeholder = `Find in ${everyone.length} channel${everyone.length === 1 ? '' : 's'}`;
    i.setAttribute('aria-label', i.placeholder);
    i.value = m.find;
    i.style.maxWidth = '340px';
    i.dataset.k = 'find';
    i.addEventListener('input', () => { m.find = i.value; draw(); });
    line.append(i);
    box.append(...list.slice(0, m.all ? undefined : 90).map(channelRow));
    return [...groupBar(), line, list.length ? box : say('No channel matches that.'), ...(list.length > 90 && !m.all ? [btn(`Show all ${list.length}`, 'btn btn-sm', () => { m.all = true; draw(); })] : [])];
  }
  /** One of your lists, this platform's part of it. */
  const mineOf = (key) => lists.get()[key].filter((x) => mixed || platformOf(x) === site);
  function historyView() {
    const l = lists.get(), box = el('label', 'hs-tell'), on = el('input'), seen = mineOf('seen').map(seenCard);
    on.type = 'checkbox';
    on.checked = l.history;
    on.dataset.k = 'history';
    on.addEventListener('change', () => mark('history', { on: on.checked }));
    box.append(on, 'Remember what I watch here');
    return [part('Watched in Lumi', seen.length ? grid(seen) : el('p', 'hs-sub', l.history ? 'What you start here shows up with where you stopped.' : 'Off. Turn it on to pick things up where you stopped. Only what plays in Lumi, kept on this PC.'),
      box, ...(seen.length ? [btn('Clear', 'btn btn-sm', () => mark('clear', { list: 'seen', site }))] : [])),
      ...(site === 'youtube' ? [say('YouTube doesn’t share your account’s own history with other apps.', '', outLink('Open it on YouTube', 'https://www.youtube.com/feed/history'))] : [])];
  }
  function laterView() {
    const queue = mineOf('queue'), saved = mineOf('saved');
    return [
      part('Up next', queue.length ? grid(queue.map((x) => card(fromKept(x)))) : el('p', 'hs-sub', site === 'twitch' ? 'Pick Play next on a past broadcast or clip.' : 'Pick Play next on a video. When one ends, the next one starts.'),
        ...(queue.length ? [btn('Play', 'btn btn-sm', () => start(fromKept(queue[0]))), btn('Clear', 'btn btn-sm', () => mark('clear', { list: 'queue', site }))] : [])),
      part(site === 'youtube' ? 'Watch later' : 'Saved', saved.length ? grid(saved.map((x) => card(fromKept(x)))) : el('p', 'hs-sub', `What you save from ${name} is kept here, not on your account.`)),
      ...(site === 'youtube' ? [say('YouTube doesn’t share your account’s own Watch later with other apps.', '', outLink('Open it on YouTube', 'https://www.youtube.com/playlist?list=WL'))] : []),
    ];
  }
  function outLink(text, href) {
    const a = el('a', 'btn btn-sm', text);
    a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer';
    return a;
  }

  // ── Twitch: clips and past broadcasts by category ──
  function byCategory(kind) {
    const pins = lists.get().cats, all = m.categories ||= {};
    return asked(all, { what: 'categories' }, (d) => {
      const list = [...pins, ...d.categories.filter((c) => !pins.some((p) => p.id === c.id))].slice(0, 24), at = list.find((c) => c.id === m.cat) || list[0];
      if (!at) return [say('Twitch has no categories to show right now.')];
      const tools = el('div', 'wb-tools'), line = el('div', 'wb-line'), chips = tabBar('Category', list.map((c) => [c.id, c.name]), (id) => { m.at = stay(); m.cat = id; turn += 1; draw(true); });
      chips.mark(at.id);
      chips.dataset.strip = 'cat';
      line.append(langPick(), pick('From', PERIODS, m.when || 'week', (v) => { m.when = v; }), surprise());
      tools.append(sideways(chips, 'categories'), line);
      const query = { what: kind === 'clip' ? 'clips' : 'past', id: at.id, when: m.when || 'week', ...(lang() ? { lang: lang() } : {}) }, o = slotOf(JSON.stringify(query));
      return [tools, ...asked(o, query, (got) => {
        const rows = got[query.what].map((v) => recorded(kind, v)).filter(heard);
        return [rows.length ? grid(rows.map((r) => card(r))) : say('Nothing here for this language and time.'), ...(kind === 'clip' ? moreButton(o, query, 'clips') : [])];
      }, true)];
    });
  }

  // ── For you: every platform ──
  let pool = null;
  function youView() {
    if (videos && !pool) { pool = forYou(api, 6); pool.start().catch(() => { pool.bad = true; }).finally(() => { turn += 1; draw(); }); }
    const seen = lists.get().history ? lists.get().seen.slice(0, rowsOf(3)) : [], picks = pool ? pool.rows() : [], soon = holo && holo.now ? holoRows(holo.now).upcoming.slice(0, rowsOf(3)) : [];
    const cats = lists.get().cats, tw = { what: 'foryou', ...(cats.length ? { id: cats.slice(-6).map((c) => c.id).join(',') } : {}) }, out = [];
    if (seen.length) out.push(part('Continue watching', grid(seen.map((s) => seenCard(s)))));
    if (pool) out.push(part('Videos picked for you', pool.ready() || pool.bad ? (picks.length ? grid(picks.map((r) => card(r, [], true))) : say(pool.bad ? 'YouTube didn’t answer.' : 'Follow a few channels on the YouTube page and this fills up.')) : grid(Array.from({ length: rowsOf(6) }, ghostCard)),
      btn('Refresh', 'btn btn-sm', async () => { try { await pool.next(); } catch (e) { said = e.message; } turn += 1; draw(); })));
    if (feed && feed.accounts.twitch.connected) {
      out.push(part('Live on Twitch, in what you follow'));
      out.push(...asked(slotOf(JSON.stringify(tw)), () => api(`/api/watch/look?${new URLSearchParams({ site: 'twitch', ...tw })}`), (d) => {
        const rows = (d.groups || []).flatMap((g) => g.streams.slice(0, 2)).map(twRow).filter(heard).slice(0, rowsOf(5));
        return [rows.length ? grid(rows.map((r) => card(r, [], true))) : say('Nothing new in the categories your channels stream.')];
      }, true));
    }
    if (soon.length) out.push(part('Coming up on Holodex', grid(soon.map((r) => card(r, [], true)))));
    return out.length ? out : [say('Sign in on the YouTube or Twitch page, or add favorites on the Holodex page, and this page fills with them.')];
  }

  /* A section or view that asks the site: `o` keeps its answer, so coming back needs no new request. */
  function asked(o, query, build, some = false) {       // some: one part of a page, so its answer leaves your place alone
    if (o.data && (Date.now() - o.got < 900000 || (site === 'youtube' && o.data.next === ''))) return build(o.data);
    if (o.error) return [say(o.error, 'err', o.login ? signIn() : btn('Try again', 'btn btn-sm', () => { o.error = ''; turn += 1; draw(!some); }), ...(o.view === 'search' ? [outside(o.q)] : []))];
    if (!o.busy) {
      o.busy = true;
      (typeof query === 'function' ? query() : look(query)).then((d) => { o.data = d; o.got = Date.now(); }, (e) => { o.error = e.message; o.login = !holoSite && !mixed && !following()?.connected; }).finally(() => { o.busy = false; turn += 1; draw(!some); });
    }
    return [grid(Array.from({ length: 8 }, ghostCard))];
  }
  function moreButton(o, query, into) {
    if (!o.data.next) return [];
    const b = btn('Load more', 'btn', async () => {
      b.disabled = true;
      try { const d = await look({ ...query, page: o.data.next }); o.data = { ...o.data, [into]: [...o.data[into], ...d[into].filter((x) => !o.data[into].some((y) => y.id === x.id))], next: d.next }; turn += 1; said = ''; draw(); }
      catch (e) { tell(e.message); b.disabled = false; }
    });
    return [b];
  }
  function outside(text) {
    const a = el('a', 'btn btn-sm', `Search on ${name}`);
    a.href = site === 'youtube' ? `https://www.youtube.com/results?search_query=${encodeURIComponent(text)}` : `https://www.twitch.tv/search?term=${encodeURIComponent(text)}`;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }

  // ── Holodex ──
  const holoGroup = () => stored('lumi-holo-group', '');
  const groupOf = (org, fresh) => api(`/api/holodex/org?name=${encodeURIComponent(org)}${fresh ? '&fresh=1' : ''}`);
  const saveSetup = async (body) => {
    try { setup = { ...setup, ...(await api('/api/holodex', { method: 'POST', csrf: true, body })) }; said = ''; turn += 1; draw(); return true; }
    catch (e) { tell(e.message); return false; }
  };
  async function readGroup(fresh) {                         // keeps what is shown until the new answer is here
    const org = holoGroup(), o = org && m.got[`org:${org}`];
    if (!o || !o.data || o.busy) return;
    o.data = await groupOf(org, fresh);
    o.got = Date.now();
    turn += 1;
  }
  async function refresh() {
    again.disabled = true;
    try {
      if (holoGroup()) await readGroup(true);
      else { const r = await api('/api/holodex', { method: 'POST', csrf: true, body: { action: 'refresh' } }); if (r.error) throw new Error(r.error); }
      said = '';
    } catch (e) { said = e.message; }
    again.disabled = false;
    await load();
  }
  function noKey() {
    const a = el('a', 'btn btn-sm', 'Open holodex.net');
    a.href = 'https://holodex.net';
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return say('Holodex needs a free API key. Sign in at holodex.net, open Account Settings from the account icon, copy the key into .env as HOLODEX_API_KEY, then restart Lumi.', '', a);
  }
  function holoView(live) {
    if (!holo) return [failed ? el('span') : grid(Array.from({ length: 8 }, ghostCard))];
    if (!holo.key) return [noKey()];
    const now = holo.now || {}, org = holoGroup(), names = [...new Set([...(holo.shown || []), ...(org ? [org] : [])])], text = m.find.trim().toLowerCase();
    const chips = tabBar('Whose streams', [['', 'Favorites'], ...names.map((n) => [n, n])], (id) => { store('lumi-holo-group', id); m.at = stay(); turn += 1; draw(true); });
    chips.mark(org);
    chips.dataset.strip = 'orgs';
    const tools = el('div', 'wb-tools');
    tools.append(sideways(chips, 'groups'));
    const show = (h) => {
      const all = holoRows(h)[live ? 'live' : 'upcoming'], rows = all.filter((r) => [r.title, r.who, r.topic, r.row.org].join(' ').toLowerCase().includes(text));
      if (rows.length) return [grid(rows.map((r) => card(r)))];
      return [say(all.length ? 'Nothing here matches that.' : live ? `${org ? `Nobody in ${org}` : 'Nobody you follow'} is live right now.` : 'Nothing scheduled in the next 24 hours.')];
    };
    if (org) return [tools, ...asked(slotOf(`org:${org}`), () => groupOf(org), show, true)];
    if (!now.checked) return [tools, say('Checking who is live…')];
    return [tools, ...(now.error ? [say(now.error, 'err')] : []), ...(now.source === 'orgs' ? [say('You have no Holodex favorites yet, so this shows your groups. Favorite someone on holodex.net, or add a channel under Channels and groups.')] : []), ...show(now)];
  }
  /** Pick one of your groups: for Talents and Clips. */
  function groupChips(names, at) {
    const chips = tabBar('Group', names.map((n) => [n, n]), (id) => { store('lumi-holo-agency', id); m.at = stay(); turn += 1; draw(true); });
    chips.mark(at);
    chips.dataset.strip = 'agency';
    return sideways(chips, 'groups');
  }
  const holoLook = (query) => () => api(`/api/holodex/browse?${new URLSearchParams(query)}`);
  const recordedHolo = (v, who = v.channel, id = v.cid) => ({ kind: 'yt', site: 'holodex', id: v.id, key: `yt:${v.id}`, title: v.title, who, cid: id ? `youtube:${id}` : '', live: false, soon: false, secs: v.secs, at: when(v.at), img: `https://i.ytimg.com/vi/${v.id}/mqdefault.jpg`, embed: true });
  function moreHolo(o, query, into) {
    if (!o.data.next) return [];
    const b = btn('Load more', 'btn', async () => {
      b.disabled = true;
      try { const d = await holoLook({ ...query, offset: o.data.next })(); o.data = { ...d, [into]: [...o.data[into], ...d[into].filter((x) => !o.data[into].some((y) => y.id === x.id))] }; turn += 1; draw(); }
      catch (e) { tell(e.message); b.disabled = false; }
    });
    return [b];
  }
  function talentRow(c) {
    const r = el('div', 'wb-chan'), d = el('div');
    d.append(btn(c.name, 'wb-name', () => push({ view: 'talent', id: c.id, name: c.name })), el('p', 'hs-sub', [c.group, c.fans ? `${c.fans.toLocaleString()} subscribers` : ''].filter(Boolean).join(' · ')));
    r.append(face({ name: c.name, img: c.photo }), d, more(c.name, () => [['Add to your channels', () => saveSetup({ action: 'add', channel: c.id })], ['Open on YouTube', () => openOutside(`https://www.youtube.com/channel/${c.id}`)]]));
    return r;
  }
  function byAgency(what) {
    if (!holo) return [failed ? el('span') : grid(Array.from({ length: 8 }, ghostCard))];
    if (!holo.key) return [noKey()];
    const names = holo.shown || [], kept = stored('lumi-holo-agency', ''), org = names.includes(kept) ? kept : names[0];
    if (!org) return [say('Add a group under Agencies first.')];
    const query = { what, org, ...(what === 'clips' ? { lang: lang() || 'en' } : {}) }, o = slotOf(JSON.stringify(query)), tools = el('div', 'wb-tools'), text = m.find.trim().toLowerCase();
    tools.append(groupChips(names, org));
    if (what === 'clips') { const line = el('div', 'wb-line'); line.append(langPick(), surprise()); tools.append(line); }
    return [tools, ...asked(o, holoLook(query), (d) => {
      if (what === 'clips') { const rows = d.clips.filter((c) => `${c.title} ${c.channel}`.toLowerCase().includes(text)).map((c) => recordedHolo(c)); return [rows.length ? grid(rows.map((r) => card(r))) : say('No clips in this language.'), ...moreHolo(o, query, 'clips')]; }
      const rows = d.talents.filter((c) => `${c.name} ${c.group}`.toLowerCase().includes(text)), box = el('div', 'wb-chans');
      box.append(...rows.map(talentRow));
      return [rows.length ? box : say('Nobody here matches that.'), ...moreHolo(o, query, 'talents')];
    }, true)];
  }
  function agenciesView() {
    if (holo && !holo.key) return [noKey()];
    if (!holo) return [say('Loading…')];
    const box = el('div', 'wb-chans');
    box.append(...(holo.shown || []).map((n) => {
      const r = el('div', 'wb-chan'), d = el('div');
      d.append(btn(n, 'wb-name', () => { store('lumi-holo-group', n); m.tab = 'onair'; m.at = 0; draw(true); }), el('p', 'hs-sub', 'Who is live now'));
      r.append(face({ name: n }), d, more(n, () => [['Talents', () => { store('lumi-holo-agency', n); m.tab = 'talents'; draw(true); }], ['Clips', () => { store('lumi-holo-agency', n); m.tab = 'clips'; draw(true); }]]));
      return r;
    }));
    return [box, ...setupView('groups')];
  }
  function favoritesView() {
    if (holo && !holo.key) return [noKey()];
    if (!holo) return [failed ? el('span') : grid(Array.from({ length: 4 }, ghostCard))];
    const now = holo.now || {}, r = now.source === 'orgs' ? { live: [], upcoming: [] } : holoRows(now), text = m.find.trim().toLowerCase(), fit = (x) => `${x.title} ${x.who}`.toLowerCase().includes(text);
    return [...(r.live.length ? [part('Live now', grid(r.live.filter(fit).map((x) => card(x))))] : []), ...(r.upcoming.length ? [part('Coming up', grid(r.upcoming.filter(fit).map((x) => card(x))))] : []),
      ...(!r.live.length && !r.upcoming.length ? [say(now.source === 'orgs' ? 'You have no Holodex favorites yet. Favorite someone on holodex.net, or add a channel here.' : 'None of your favorites are live or scheduled.')] : []), ...setupView('channels')];
  }
  function setupView(which) {
    if (holo && !holo.key) return [noKey()];
    if (!setup) return [say('Loading…')];
    const block = (title, about, list, hint, add, remove, names) => {
      const f = el('form'), i = el('input'), ok = el('button', 'btn', 'Add'), box = el('div', 'hs-edit'), chips = el('div', 'hs-chips');
      i.placeholder = hint;
      i.maxLength = 200;
      i.setAttribute('aria-label', hint);
      i.dataset.k = `add:${title}`;
      ok.type = 'submit';
      f.append(i, ok);
      if (names) { const d = el('datalist'); d.id = 'wb-orgs'; d.append(...names.map((n) => { const o = el('option'); o.value = n; return o; })); i.setAttribute('list', d.id); f.append(d); }
      f.addEventListener('submit', async (e) => { e.preventDefault(); if (!i.value.trim() || ok.disabled) return; ok.disabled = true; if (!await saveSetup(add(i.value.trim()))) ok.disabled = false; });
      chips.append(...list.map((n) => { const c = el('span', 'hs-chip', n), x = btn('×', '', () => { x.disabled = true; saveSetup(remove(n)); }); x.setAttribute('aria-label', `Remove ${n}`); c.append(x); return c; }));
      box.append(el('h3', '', title), el('p', 'hs-sub', about), f, chips);
      return box;
    };
    return [which === 'channels'
      ? block('Channels', 'Your Holodex favorites are always here. Add anyone else by link.', setup.channels || [], 'YouTube channel link or UC… id', (v) => ({ action: 'add', channel: v }), (v) => ({ action: 'remove', channel: v }))
      : block('Your groups', 'Each one becomes a button on Live, Upcoming, Talents and Clips.', setup.shown || [], 'Group name, such as Hololive', (v) => ({ action: 'group_add', group: v }), (v) => { if (holoGroup() === v) store('lumi-holo-group', ''); return { action: 'group_remove', group: v }; }, setup.all_groups || [])];
  }
  const VIEWS = {
    onair: () => holoView(true),
    upcoming: () => holoView(false),
    agencies: agenciesView,
    talents: () => byAgency('talents'),
    favorites: favoritesView,
    clips: () => (holoSite ? byAgency('clips') : byCategory('clip')),
    vods: () => byCategory('vod'),
    you: youView,
    talent(o) {
      const query = { what: 'talent', id: o.id, lang: lang() || 'en' };
      return asked(o, holoLook(query), (d) => {
        const c = d.talent, line = el('div', 'wb-line'), text = el('div'), now = holo && holo.now ? holoRows(holo.now) : { live: [], upcoming: [] }, own = [...now.live, ...now.upcoming].filter((r) => r.cid === `youtube:${o.id}`);
        text.append(el('h2', '', c.name), el('p', 'hs-sub', [c.org, c.group, c.fans ? `${c.fans.toLocaleString()} subscribers` : ''].filter(Boolean).join(' · ')));
        line.append(face({ name: c.name, img: c.photo }, true), text, btn('Add to your channels', 'btn btn-sm', () => saveSetup({ action: 'add', channel: c.id })), outLink('Open on YouTube', `https://www.youtube.com/channel/${c.id}`));
        return [line, ...(own.length ? [part('Live and coming up', grid(own.map((r) => card(r))))] : []),
          part('Past streams', d.past.length ? grid(d.past.map((v) => card(recordedHolo(v, c.name, c.id)))) : say('Nothing to show.')),
          ...(d.clips.length ? [part('Clips by fans', grid(d.clips.map((v) => card(recordedHolo(v)))))] : [])];
      });
    },
    discover: site === 'youtube' ? discoverYouTube : discoverTwitch,
    latest: () => feedView(false),
    live: () => feedView(true),
    channels: channelsView,
    history: historyView,
    later: laterView,
    playlists: () => asked(m.playlists ||= {}, { what: 'playlists' }, (d) => (d.playlists.length ? [playlistGrid(d.playlists)] : [say('You have no playlists on YouTube.')])),
    categories: () => asked(m.categories ||= {}, { what: 'categories' }, (d) => {
      const pinned = lists.get().cats;
      return [...(pinned.length ? [part('Pinned', categories(pinned)), part('Most watched right now', el('span'))] : []), categories(d.categories), ...moreButton(m.categories, { what: 'categories' }, 'categories')];
    }),
    search(o) {
      const f = (o.f ||= {}), query = { what: 'search', q: o.q, ...(o.live ? { live: '1' } : Object.fromEntries(Object.entries(f).filter(([, v]) => v))) };
      const again = (k) => (v) => { f[k] = v; o.data = null; o.error = ''; };
      const only = site === 'youtube' ? tabBar('Kind of result', [['', 'Everything'], ['live', 'Live now']], (id) => { o.live = id === 'live'; o.data = null; o.error = ''; draw(true); }) : null;
      if (only) only.mark(o.live ? 'live' : '');
      const narrow = el('div', 'wb-line');
      if (only) narrow.append(only, ...(o.live ? [] : [pick('Sort', [['', 'Best match'], ['date', 'Newest'], ['viewCount', 'Most viewed']], f.sort || '', again('sort')),
        pick('Uploaded', [['', 'Any time'], ['day', 'Today'], ['week', 'This week'], ['month', 'This month'], ['year', 'This year']], f.when || '', again('when')),
        pick('Length', [['', 'Any'], ['medium', '4 to 20 minutes'], ['long', 'Over 20 minutes']], f.length || '', again('length'))]));
      return [...(only ? [narrow] : []), ...asked(o, query, (d) => {
        const chans = d.channels || [], vids = (d.videos || []).map((v) => card(ytRow(v))), out = [];
        if (site === 'twitch') {
          const on = chans.filter((c) => c.live), offline = chans.filter((c) => !c.live);
          if (on.length) out.push(part('Live now', grid(on.map((c) => card(twRow(c))))));
          if (d.categories.length) out.push(part('Categories', categories(d.categories)));
          if (offline.length) { const box = el('div', 'wb-chans'); box.append(...offline.map(channelRow)); out.push(part('Channels', box)); }
        } else {
          if (chans.length) { const box = el('div', 'wb-chans'); box.append(...chans.map(channelRow)); out.push(part('Channels', box)); }
          if (vids.length) out.push(part(chans.length ? 'Videos' : '', grid(vids)), ...moreButton(o, query, 'videos'));
        }
        return out.length ? out : [say(`Nothing on ${name} matches that.`, '', outside(o.q))];
      })];
    },
    channel(o) {
      const cid = `${site}:${o.id}`, query = { what: 'channel', id: o.id };
      return asked(o, query, (d) => {
        const c = d.channel, line = el('div', 'wb-line'), l = lists.get(), text = el('div'), pinned = l.pins.includes(cid);
        o.name = c.name;
        text.append(el('h2', '', c.name), el('p', 'hs-sub', [c.fans != null ? `${c.fans.toLocaleString()} subscribers` : '', c.count ? `${c.count.toLocaleString()} videos` : '', l.groups[cid]].filter(Boolean).join(' · ')));
        line.append(face(c, true), text, btn(pinned ? 'Unpin' : 'Pin', 'btn btn-sm', () => mark('pin', { channel: cid, on: !pinned })), btn(l.groups[cid] ? 'Change group' : 'Put in a group', 'btn btn-sm', () => askGroup(cid, c.name)));
        const a = el('a', 'btn btn-sm', `Open on ${name}`);
        a.href = site === 'youtube' ? `https://www.youtube.com/channel/${o.id}` : `https://www.twitch.tv/${o.id}`;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        line.append(a);
        const out = [line];
        if (c.about) out.push(el('p', 'wb-about', c.about));
        if (site === 'twitch') {
          const clip = (kind) => (v) => card(recorded(kind, v, c.name, o.id));
          if (d.stream) out.push(part('Live now', grid([card(twRow(d.stream))])));
          else if (!following()?.connected) out.push(say('Sign in to see past broadcasts and clips.', '', signIn(), btn('Watch the channel', 'btn btn-sm', () => start(twRow({ id: o.id, name: c.name })))));
          else out.push(say(`${c.name} is offline.`));
          if (d.past.length) out.push(part('Past broadcasts', grid(d.past.map(clip('vod')))));
          if (d.clips.length) out.push(part('Most watched clips, last 30 days', grid(d.clips.map(clip('clip')))));
          return out;
        }
        if (d.playlists.length) out.push(part('Playlists', playlistGrid(d.playlists.slice(0, 8))));
        out.push(part('Newest videos', d.videos.length ? grid(d.videos.map((v) => card(ytRow(v)))) : say('No videos to show.')), ...moreButton(o, query, 'videos'));
        return out;
      });
    },
    playlist(o) {
      const query = { what: 'playlist', id: o.id };
      return asked(o, query, (d) => {
        const vids = d.videos.map(ytRow), all = btn('Play all', 'btn btn-sm', async () => {
          all.disabled = true;
          try { for (const v of vids.slice(1)) if (v.embed) await setKept('queue', row2item(v), true); } catch (e) { tell(e.message); }
          start(vids[0]);
        });
        return [part(o.name, vids.length ? grid(vids.map((v) => card(v))) : say('This playlist has nothing to show.'), ...(vids.length > 1 ? [all] : [])), ...moreButton(o, query, 'videos')];
      });
    },
    category(o) {
      const kind = o.kind ||= 'live', where = lang() ? { lang: lang() } : {}, pinned = lists.get().cats.some((c) => c.id === o.id), line = el('div', 'wb-line'), tools = el('div', 'wb-line');
      line.append(el('h2', '', o.name), btn(pinned ? 'Unpin' : 'Pin category', 'btn btn-sm', () => mark('cat', { id: o.id, name: o.name, img: o.img || `https://static-cdn.jtvnw.net/ttv-boxart/${o.id}-285x380.jpg`, on: !pinned })));
      const kinds = tabBar('In this category', [['live', 'Live'], ['clips', 'Clips'], ['past', 'Past broadcasts']], (id) => { o.kind = id; o.at = stay(); turn += 1; draw(true); });
      kinds.mark(kind);
      tools.append(kinds, langPick(), ...(kind === 'live' ? [] : [pick('From', PERIODS, o.when || 'week', (v) => { o.when = v; })]), surprise());
      const query = kind === 'live' ? { what: 'category', id: o.id, ...where } : { what: kind, id: o.id, when: o.when || 'week', ...where };
      const got = ((o.parts ||= {})[JSON.stringify(query)] ||= {});
      return [line, tools, ...asked(got, query, (d) => {
        if (kind !== 'live') {
          const rows = d[kind].map((v) => recorded(kind === 'clips' ? 'clip' : 'vod', v)).filter(heard);
          return [rows.length ? grid(rows.map((r) => card(r))) : say('Nothing here for this language and time.'), ...(kind === 'clips' ? moreButton(got, query, 'clips') : [])];
        }
        const rows = d.streams.map(twRow).filter(heard), n = new Map();
        for (const r of rows) for (const t of new Set(r.tags)) n.set(t, (n.get(t) || 0) + 1);
        const tags = [...n].filter(([, c]) => c > 1 && c < rows.length * 0.8).sort((a, b) => b[1] - a[1]).slice(0, 12).map(([t]) => t);
        if (!tags.includes(o.tag)) o.tag = '';
        const strip = el('div', 'wb-tools'), chips = tabBar('Tag', [['', 'All tags'], ...tags.map((t) => [t, t])], (t) => change(() => { o.tag = t; }));
        chips.mark(o.tag);
        chips.dataset.strip = 'tags';
        strip.append(sideways(chips, 'tags'));
        const list = rows.filter((r) => !o.tag || r.tags.includes(o.tag));
        return [...(tags.length ? [strip] : []), list.length ? grid(list.map((r) => card(r))) : say('Nobody is live here in this language right now.'), ...moreButton(got, query, 'streams')];
      }, true)];
    },
  };
  function playlistGrid(list) {
    return grid(list.map((p) => mediaCard({ kind: 'list', site: 'youtube', id: p.id, key: `l:${p.id}`, title: p.title, who: p.channel, at: `${p.count} video${p.count === 1 ? '' : 's'}`, img: p.img, embed: true },
      { onPlay: () => push({ view: 'playlist', id: p.id, name: p.title }), site: false })));
  }

  // ── more to watch, under what's open ──
  /** What your sign-in picks first (new from your channels and the ones they recommend; Twitch: your categories), then who
   *  you follow that is live, your channels' older uploads and this channel. Signed out, popular. Never a YouTube search. */
  function feedSources(now) {
    const id = now.cid?.split(':')[1], where = lang() ? { lang: lang() } : {};
    const fits = (r) => platformOf(r) === site && heard(r) && !r.soon && (r.live || !r.secs || r.secs > 60);
    const from = (ask) => async (page) => { const d = await ask(page); return { rows: d.rows.filter(fits), next: d.next }; };
    const channel = from(async (page) => {
      if (holoSite) {
        const d = await holoLook({ what: 'talent', id, lang: lang() || 'en' })();
        return { rows: [...d.past, ...d.clips].map((v) => recordedHolo(v)) };
      }
      const d = await look({ what: 'channel', id, ...(page ? { page } : {}) });
      if (site === 'youtube') return { rows: d.videos.map(ytRow), next: d.next };
      const past = (kind) => (v) => recorded(kind, v, d.channel.name, id);
      return { rows: [...(d.stream ? [twRow(d.stream)] : []), ...d.past.map(past('vod')), ...d.clips.map(past('clip'))] };
    });
    const live = from(async () => { await ready; return { rows: liveHere() }; });
    const signedIn = () => !!following()?.connected;
    const mix = (lists) => { const out = []; for (let n = 0; lists.some((l) => n < l.length); n++) for (const l of lists) if (n < l.length) out.push(l[n]); return out; };
    const picked = from(async () => {
      await ready;
      if (!signedIn()) return { rows: [] };
      if (site === 'twitch') {
        const cats = lists.get().cats.slice(-6).map((c) => c.id).join(',');
        const d = await look({ what: 'foryou', ...(cats ? { id: cats } : {}), ...where });
        return { rows: mix((d.groups || []).map((g) => g.streams.map(twRow))) };
      }
      const near = await look({ what: 'suggested' }).catch(() => ({ videos: [] }));      // your channels' own stay if this fails
      return { rows: mix([siteRows(feed)[site].filter((r) => !r.live), near.videos.map(ytRow)]) };
    });
    // Further down: your channels' newer uploads, a few channels at a time, in the order you watch them.
    const yours = from(async (page) => {
      await ready;
      if (site !== 'youtube') return { rows: [] };
      const all = [...new Set([...(following()?.following || []), ...(feed?.[site]?.channels || [])].map((c) => c.id))]
        .filter((c) => c !== id && heard({ cid: `youtube:${c}` }));
      const at = Number(page) || 0, got = await Promise.allSettled(all.slice(at, at + 4).map((c) => look({ what: 'channel', id: c })));
      if (got.length && got.every((g) => g.status === 'rejected')) throw got[0].reason;
      return { rows: mix(got.map((g) => (g.value ? g.value.videos.slice(0, 4).map(ytRow) : []))), next: at + 4 < all.length ? String(at + 4) : '' };
    });
    const popular = from(async (page) => {
      await ready;
      if (signedIn()) return { rows: [] };
      const query = site === 'youtube' ? { what: 'popular', region: land(), ...where } : { what: 'streams', ...where };
      const d = await look({ ...query, ...(page ? { page } : {}) });
      return { rows: site === 'youtube' ? d.videos.map(ytRow) : d.streams.map(twRow), next: d.next };
    });
    return [...(holoSite ? [] : [picked]), live, ...(holoSite ? [] : [yours]), ...(id ? [channel] : []), ...(holoSite ? [] : [popular])];
  }
  function newFeed(now) {
    endless?.stop();
    feedOf = feedKey(now);
    stay();                                                   // what plays next by itself must not pull the page up
    feedGrid.replaceChildren();
    feedEnd.replaceChildren();
    const mine = endlessFeed({
      sources: feedSources(now), skip: [feedOf],
      onRows: (rows) => feedGrid.append(...rows.map((r) => card(r, [], false, 0, true))),      // added below: nothing above moves
      onState: (s) => {
        feedEnd.replaceChildren(...(s.error ? [say(s.error, 'err', btn('Try again', 'btn btn-sm', () => mine.retry()))]
          : s.busy ? [say('Loading more…')] : s.done ? [say(feedGrid.childElementCount ? 'That’s everything for now.' : 'Nothing more to show right now.')] : []));
        if (!s.busy && !s.done && !s.error) { near.unobserve(feedEnd); near.observe(feedEnd); }      // still in view: asks again
      },
    });
    endless = mine;
    near.observe(feedEnd);
  }
  const watchingNow = () => !!shown && !stage.hidden && !browsing;
  function layout() {
    const on = watchingNow();
    view.hidden = on;
    feedBox.hidden = !on;
    if (on && feedOf !== feedKey(shown)) newFeed(shown);
  }

  /* moved: another section or view, so its own place in the list; otherwise yours stays. */
  function draw(moved = false) {
    if (gone) return;
    layout();
    const open = watchingNow();
    // For you shows everyone who is live; a platform's page only its own, and not on the tab that is that list already.
    const going = open || top() || !['you', 'channels', 'discover'].includes(m.tab) ? [] : liveHere();
    rail.draw(going, (r) => card(r, [], mixed, 0, true), lists.get());
    const o = top(), l = lists.get(), busy = o || m[m.tab];
    const key = JSON.stringify([open, turn, m.tab, m.stack.length, o && [o.view, o.id, o.q, o.live, o.error], busy && !!busy.data, busy?.data?.videos?.length, m.group, (holoSite || m.tab === 'channels') && [m.find, m.all], m.cat, m.when, holo, feed && (mixed ? feed : [feed[site], feed.accounts[site]]), failed, said, l]);
    if (key === drawn && !moved) return;
    drawn = key;
    tabs.mark(o || open ? '' : m.tab);
    const on = view.contains(document.activeElement) ? document.activeElement.dataset.k : '', caret = document.activeElement.selectionStart, y = scroll.scrollTop;
    const strips = Object.fromEntries([...view.querySelectorAll('[data-strip]')].map((x) => [x.dataset.strip, x.scrollLeft]));
    onView = [];
    const out = (o ? VIEWS[o.view](o) : VIEWS[m.tab]());
    if (o) { const b = el('div', 'wb-line'); b.append(btn('Back', 'btn btn-sm', back)); if (o.view === 'search') b.append(el('h2', '', `Results for “${o.q}”`)); out.unshift(b); }
    view.replaceChildren(...out);
    for (const x of view.querySelectorAll('[data-strip]')) x.scrollLeft = strips[x.dataset.strip] || 0;      // a phone scrolls these sideways
    const who = following(), lines = [];
    if (failed) lines.push(say(feed ? `${failed} Showing the last answer.` : failed, 'err', btn('Try again', 'btn btn-sm', load)));
    if (who?.error) lines.push(say(who.error, 'err', signIn()));
    else if (who && !who.connected && !o && ['latest', 'live'].includes(m.tab)) lines.push(say(`Sign in to see everyone you follow on ${name}. Lumi can only read.`, '', signIn()));
    if (said) lines.push(say(said, 'err'));
    notes.replaceChildren(...lines);
    scroll.scrollTop = moved ? (o ? o.at : m.at) || 0 : y;
    if (on) { const n = [...view.querySelectorAll('[data-k]')].find((x) => x.dataset.k === on); if (n) { n.focus({ preventScroll: true }); if (on === 'find') n.setSelectionRange(caret, caret); } }
  }

  // ── what's playing ──
  let shown = null, chatOf = '', infoOf = '';
  const many = (n) => n.toLocaleString(), short = (n) => new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 }).format(n);
  const isLive = (now) => now.kind === 'tw' || (now.kind === 'yt' && (facts.of === keyOf(now) && facts.d.live !== undefined ? facts.d.live || facts.d.soon : !!now.live));
  const keyOf = (x) => `${x.kind}:${x.id}`;
  /* Who watches, likes and your own like: asked when it starts, and once a minute while you look. */
  async function readFacts() {
    const now = shown;
    if (gone || !now || document.hidden || !['yt', 'tw'].includes(now.kind)) return;
    const of = keyOf(now);
    try { const d = await api(`/api/watch/now?${new URLSearchParams({ kind: now.kind, id: now.id })}`); if (shown && keyOf(shown) === of) { facts.d = d; facts.error = ''; } } catch (e) { if (shown && keyOf(shown) === of) facts.error = e.message; }
    if (!gone && shown && keyOf(shown) === of) drawStage();
  }
  async function rate(want) {
    const now = shown, of = keyOf(now), before = facts.d;
    if (!before.can_rate) { facts.ask = !facts.ask; drawStage(); return; }
    const rating = before.rating === want ? 'none' : want, step = (rating === 'like') - (before.rating === 'like');
    facts.d = { ...before, rating, ...(before.likes == null ? {} : { likes: Math.max(0, before.likes + step) }) };
    drawStage();
    try { await api('/api/watch', { method: 'POST', csrf: true, body: { do: 'rate', id: now.id, rating } }); facts.error = ''; }
    catch (e) { if (facts.of === of) { facts.d = before; facts.error = e.message; } }
    if (!gone && facts.of === of) drawStage();
  }
  async function clip(b) {
    const now = shown;
    if (now.kind === 'yt') { openOutside(`${linkOf(now)}${now.live ? '' : `&t=${Math.floor(player.position())}s`}`); return; }
    if (!facts.d.can_act) { facts.ask = !facts.ask; drawStage(); return; }
    b.disabled = true; b.textContent = 'Clipping…';
    try { const r = await api('/api/watch', { method: 'POST', csrf: true, body: { do: 'clip', id: now.id } }); openOutside(r.url); b.textContent = 'Finish it on Twitch'; } catch (e) { b.textContent = 'Clip'; facts.error = e.message; drawStage(); }
    b.disabled = false;
    setTimeout(() => { b.textContent = 'Clip'; }, 6000);
  }
  /* Twitch: a code to enter on twitch.tv, as for its sign-in. */
  function askTwitch() {
    const box = el('div', 'wb-ask'), text = el('p', '', 'To make clips and write in the chat here, Twitch needs two more permissions. Lumi uses them only when you press Clip or send a message you typed.');
    const go = btn('Continue at Twitch', 'btn btn-sm btn-primary', async () => {
      go.disabled = true;
      try {
        const r = await api('/api/home/channels', { method: 'POST', csrf: true, body: { do: 'sign_in', site: 'twitch', act: true } });
        text.replaceChildren('Enter ', el('b', 'hs-code', r.code), ' on Twitch’s page, then come back here.');
        openOutside(r.url);
        const until = Date.now() + 1500000, look = setInterval(async () => { await readFacts(); if (gone || facts.d.can_act || !facts.ask || Date.now() > until) { clearInterval(look); if (facts.d.can_act) { facts.ask = false; if (!gone) drawStage(); } } }, 5000);
      } catch (e) { text.textContent = e.message; go.disabled = false; }
    });
    box.append(text, go, btn('Not now', 'btn btn-sm', () => { facts.ask = false; drawStage(); }));
    return box;
  }
  /* The Twitch chat beside the player: Lumi's, with the emotes of your extensions, or Twitch's own. */
  let tw = null;
  function twitchChat(now, dark, host) {
    const box = el('div', 'wb-tw'), pick = el('label', 'wb-pick', 'Chat'), s = el('select'), body = el('div');
    for (const [v, label] of [['emotes', '7TV and BetterTTV emotes'], ['own', 'Twitch’s own']]) { const o = el('option', '', label); o.value = v; o.selected = v === stored('lumi-tw-chat', 'emotes'); s.append(o); }
    const fill = () => {
      tw?.stop(); tw = null;
      if (s.value === 'own') { body.replaceChildren(frameOf(`https://www.twitch.tv/embed/${now.id}/chat?parent=${host}${dark ? '&darkpopout' : ''}`, now)); return; }
      tw = mountTwitchChat(body, { login: now.id, me: () => facts.d.me || '', canSay: () => !!facts.d.can_act, ask: () => { facts.ask = true; drawStage(); info.scrollIntoView({ block: 'nearest' }); },
        send: (text) => api('/api/watch', { method: 'POST', csrf: true, body: { do: 'say', id: now.id, text } }) });
    };
    s.addEventListener('change', () => { store('lumi-tw-chat', s.value); fill(); });
    pick.append(s); box.append(pick, body);
    sideChat.replaceChildren(box);
    fill();
  }
  const frameOf = (src, now) => { const f = el('iframe', 'wb-chat'); f.src = src; f.title = `${now.who} chat on ${SITE[siteOf(now)].name}`; return f; };
  /* How long it has been live, as on Twitch and YouTube. */
  const clockLine = el('span');
  function tick() {
    const s = Math.floor((Date.now() - Date.parse(facts.d.since || '')) / 1000);
    if (s >= 0) clockLine.textContent = clockTime(s);
  }
  /* One more yes from Google, on its own page; what it is for is said first. */
  function askLikes() {
    const box = el('div', 'wb-ask'), go = btn('Continue at Google', 'btn btn-sm btn-primary', async () => {
      go.disabled = true;
      try {
        const r = await api('/api/home/channels', { method: 'POST', csrf: true, body: { do: 'sign_in', site: 'youtube', likes: true } });
        if (!r.opened) { if (!/^https:\/\/accounts\.google\.com\//.test(r.url)) throw new Error('Google’s page didn’t open.'); window.open(r.url, '_blank', 'noopener'); }
        text.textContent = 'Finish on Google’s page, then come back here.';
        addEventListener('focus', () => { chatOf = ''; readFacts(); }, { once: true });
      } catch (e) { text.textContent = e.message; go.disabled = false; }
    }), text = el('p', '', 'To like videos and read comments here, YouTube needs one more permission. Google will describe it as managing your YouTube account. Lumi uses it only to set your like or dislike when you click, and to read comments.');
    box.append(text, go, btn('Not now', 'btn btn-sm', () => { facts.ask = false; drawStage(); }));
    return box;
  }
  function drawInfo(now, queue) {
    const d = facts.of === keyOf(now) ? facts.d : {}, error = player.error() || facts.error, yt = now.kind === 'yt', live = isLive(now);
    const key = JSON.stringify([keyOf(now), now.title, now.who, now.cid, d, error, facts.ask, !!queue.length, live]);
    if (key === infoOf && info.firstChild) return;               // nothing new: a list you opened stays open
    infoOf = key;
    const text = el('div'), who = now.cid ? btn(now.who || 'Channel', 'home-link', () => (holoSite ? push({ view: 'talent', id: now.cid.split(':')[1], name: now.who }) : openChannel(now.cid, now.who))) : el('p', 'hs-sub', now.who);
    text.append(el('strong', '', now.title), who);
    text.firstChild.title = now.title;
    const line = el('p', 'wb-facts'), say1 = (n, word) => { if (line.childNodes.length) line.append(' · '); if (n) line.append(el('b', '', n), ' '); line.append(word); };
    if (live && d.viewers != null) say1(many(d.viewers), 'watching now');
    if (live && d.since && Date.parse(d.since) < Date.now()) { tick(); say1('', 'live for '); line.append(clockLine); }
    if (d.game) say1('', d.game);
    if (yt && !live && d.views != null) say1(many(d.views), 'views');
    if (yt && !live && d.at) say1('', when(d.at));
    if (yt && d.dislikes != null) { say1('', 'dislike estimate by '); const a = el('a', '', 'Return YouTube Dislike'); a.href = 'https://returnyoutubedislike.com/'; a.target = '_blank'; a.rel = 'noopener noreferrer'; line.append(a); }
    if (line.childNodes.length) text.append(line);
    if (error) text.append(el('p', 'hs-sub err', error));
    const acts = [];
    if (yt && d.can_rate !== undefined) {
      const like = btn(d.likes == null ? 'Like' : `Like ${short(d.likes)}`, 'btn btn-sm', () => rate('like')), no = btn(d.dislikes == null ? 'Dislike' : `Dislike ${short(d.dislikes)}`, 'btn btn-sm', () => rate('dislike'));
      like.setAttribute('aria-pressed', String(d.rating === 'like'));
      no.setAttribute('aria-pressed', String(d.rating === 'dislike'));
      if (d.likes != null) like.title = `${many(d.likes)} likes`;
      no.title = d.dislikes == null ? 'YouTube shows the number of dislikes only to the video’s owner' : `About ${many(d.dislikes)} dislikes, estimated by Return YouTube Dislike`;
      acts.push(like, no);
    }
    if (yt && !live) {
      const pick = el('label', 'wb-pick', 'Speed'), s = el('select');
      for (const v of [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2]) { const o = el('option', '', v === 1 ? 'Normal' : `${v}×`); o.value = String(v); o.selected = v === player.pace(); s.append(o); }
      s.addEventListener('change', () => player.speed(Number(s.value)));
      pick.append(s);
      acts.push(pick);
    }
    const copy = btn('Copy link', 'btn btn-sm', async () => { try { await navigator.clipboard.writeText(linkOf(now)); copy.textContent = 'Copied'; } catch { copy.textContent = 'Couldn’t copy'; } setTimeout(() => { copy.textContent = 'Copy link'; }, 1800); });
    acts.push(copy);
    if (['yt', 'tw'].includes(now.kind)) { const c = btn(yt ? 'Clip on YouTube' : 'Clip', 'btn btn-sm', () => clip(c)); c.title = yt ? 'YouTube makes clips only on its own page: this opens it here' : 'The last 90 seconds; you trim and publish it on Twitch'; if (yt || d.can_act !== undefined) acts.push(c); }
    if (live) acts.push(btn('Open chat in Firefox', 'btn btn-sm', () => openOutside(yt ? `https://www.youtube.com/live_chat?is_popout=1&v=${now.id}` : `https://www.twitch.tv/popout/${now.id}/chat?popout=`)));
    // a past stream's replay, on its own site: Twitch gives it to no other page, and YouTube's frame doesn't always fill
    if (now.kind === 'vod' || (ytChat.of === keyOf(now) && ytChat.d?.replay)) acts.push(btn('Chat replay in Firefox', 'btn btn-sm', () => openOutside(linkOf(now))));
    if (queue.length) acts.push(btn('Next', 'btn btn-sm', () => player.next()));
    if (facts.ask && yt && !d.can_rate) acts.push(askLikes());
    if (facts.ask && now.kind === 'tw' && !d.can_act) acts.push(askTwitch());
    if (d.about) { const more = el('details', 'wb-more-about'); more.open = facts.open; more.append(el('summary', '', 'About this video'), el('p', '', d.about)); more.addEventListener('toggle', () => { facts.open = more.open; }); acts.push(more); }
    const on = info.contains(document.activeElement) ? [...info.querySelectorAll('button, select, summary')].indexOf(document.activeElement) : -1;
    info.replaceChildren(text, ...acts);
    if (on >= 0) [...info.querySelectorAll('button, select, summary')][on]?.focus({ preventScroll: true });
  }
  /* A finished video has comments where a live one has its chat. */
  async function readTalk(more) {
    const of = talk.of, page = more ? talk.next : '';
    if (talk.busy) return;
    talk.busy = true;
    try {
      const d = await api(`/api/watch/comments?${new URLSearchParams({ id: of.slice(3), order: talk.order, page })}`);
      if (talk.of === of) { const had = more ? talk.rows : []; talk.rows = [...had, ...d.comments.filter((c) => !had.some((h) => h.id === c.id))]; talk.next = d.next; talk.error = ''; }
    } catch (e) { if (talk.of === of) { talk.rows ||= []; talk.error = e.message; } }
    talk.busy = false;
    if (gone) return;
    if (talk.of === of) drawTalk(); else if (talk.of) readTalk();
  }
  function drawTalk() {
    const y = sideChat.scrollTop, head = el('div', 'wb-line'), pick = el('label', 'wb-pick', 'Sort by'), s = el('select');
    for (const [v, label] of [['', 'Top'], ['time', 'Newest']]) { const o = el('option', '', label); o.value = v; o.selected = v === talk.order; s.append(o); }
    s.addEventListener('change', () => { talk.order = s.value; talk.rows = null; talk.next = ''; drawTalk(); readTalk(); });
    pick.append(s);
    head.append(pick);
    const rows = (talk.rows || []).map((c) => {
      const r = el('div', 'wb-said'), pic = el('span', 'wb-face', c.img ? '' : c.who.replace('@', '')[0] || '?'), name = el('b', '', c.who);
      if (c.img) pic.append(picture(c.img));
      name.append(el('span', '', ` ${when(c.at)}`));
      const n = [c.likes ? `${many(c.likes)} ${c.likes === 1 ? 'like' : 'likes'}` : '', c.replies ? `${many(c.replies)} ${c.replies === 1 ? 'reply' : 'replies'}` : ''].filter(Boolean).join(' · ');
      r.append(pic, name, el('p', '', c.text), ...(n ? [el('small', '', n)] : []));
      return r;
    });
    sideChat.replaceChildren(head, ...rows, ...(talk.error ? [el('p', 'hs-sub err', talk.error)] : !talk.rows ? [el('p', 'hs-sub', 'Reading the comments…')] : rows.length ? [] : [el('p', 'hs-sub', 'No comments yet.')]),
      ...(talk.next ? [btn('More comments', 'btn btn-sm', (e) => { e.currentTarget.disabled = true; readTalk(true); })] : []), btn('Write one on YouTube', 'btn btn-sm', () => openOutside(linkOf(shown))));
    sideChat.scrollTop = y;
  }
  /* YouTube's chat frame: opened on "Live chat", and for a past stream as its replay, told where the video is. */
  let ytChat = { of: '', d: null };
  function readChat(now) {
    const of = keyOf(now);
    ytChat = { of, d: null };
    const done = (d) => { if (!gone && ytChat.of === of) { ytChat.d = d; drawStage(); } };
    api(`/api/watch/look?${new URLSearchParams({ site: 'youtube', what: 'chat', id: now.id })}`).then(done, () => done({}));
  }
  function youtubeChat(now, dark, host) {
    // live chat only by video id: YouTube answers its frame with "Something went wrong" when a live one is given a token
    const rep = !!ytChat.d?.replay && !!ytChat.d.token;
    const url = rep ? `live_chat_replay?continuation=${encodeURIComponent(ytChat.d.token)}` : `live_chat?v=${now.id}`;
    const f = frameOf(`https://www.youtube.com/${url}&embed_domain=${host}${dark ? '&dark_theme=1' : ''}`, now);
    sideChat.replaceChildren(f);
    if (rep) {
      const clock = setInterval(() => {
        if (gone || !f.isConnected) clearInterval(clock);
        else f.contentWindow?.postMessage({ 'yt-player-video-progress': player.position() }, 'https://www.youtube.com');
      }, 500);
    }
  }
  function drawStage() {
    const playing = player.now(), now = playing && !mixed && platformOf(playing) === site ? playing : null;      // another platform's plays in the corner
    stage.hidden = !now || player.corner();
    if (!now || now.kind !== 'tw' || keyOf(now) !== facts.of) { tw?.stop(); tw = null; }
    if (!now) { shown = null; chatOf = infoOf = ''; sideChat.replaceChildren(); player.side(null); player.slot(null); layout(); return; }
    if (facts.of !== keyOf(now)) { Object.assign(facts, { of: keyOf(now), d: {}, error: '', ask: false, open: false }); setTimeout(readFacts); }
    const live = isLive(now), notes = now.kind === 'yt' && !live, chat = live || notes;      // its chat, or its comments
    if (now.kind === 'yt' && ytChat.of !== keyOf(now)) readChat(now);
    const rep = notes && ytChat.of === keyOf(now) && !!ytChat.d?.replay;      // a past stream: its chat again, beside its comments
    stage.style.setProperty('--wb-extra', `${player.extra()}px`);
    if (!same(shown, now)) player.slot(slot, scroll);
    shown = now;
    layout();
    // theater: a live video has its chat beside it, anything else has the picture alone
    const theater = player.where() === 'theater', solo = theater && !live && !rep, hidden = wide || solo;
    stage.classList.toggle('wide', hidden);
    const what = chat && (['chat', 'notes'].includes(sideTab) || theater) ? (notes && !rep ? 'comments' : 'chat') : 'list', fold = () => { wide = !wide; if (!wide && sideTab === 'none') sideTab = 'chat'; saveSide(); drawStage(); player.place(); };
    player.side(solo ? null : { what, open: !wide, toggle: fold });
    const queue = mineOf('queue');
    drawInfo(now, queue);
    tw?.draw();
    // the side: the site's own chat or the comments, who else is live, what's next
    const choices = [...(rep ? [['chat', 'Replay'], ['notes', 'Comments']] : chat ? [['chat', notes ? 'Comments' : 'Chat']] : []), ['live', 'Live'], ['next', 'Up next'], ...(togetherReady() ? [['together', 'Together']] : [])], at = !(theater && (live || rep)) && choices.some(([id]) => id === sideTab) ? sideTab : choices[0][0];
    sideHead.replaceChildren(...choices.map(([id, label]) => { const b = btn(label, '', () => { sideTab = id; saveSide(); drawStage(); }); b.setAttribute('aria-pressed', String(id === at)); return b; }));
    sideHead.setAttribute('role', 'group');
    sideHead.setAttribute('aria-label', 'Beside the player');
    const talking = at === 'chat' || at === 'notes', comments = notes && (!rep || at === 'notes');
    sideChat.hidden = !talking;
    sideList.hidden = talking || at === 'together';
    sideWith.hidden = at !== 'together';
    if (at === 'together' && !withOff) withOff = mountTogether(sideWith);
    if (!chat) { chatOf = ''; sideChat.replaceChildren(); }
    else if (talking && !hidden && chatOf !== `${live}:${comments}:${keyOf(now)}`) {
      if (!comments && now.kind === 'yt' && !ytChat.d) { talk.of = ''; chatOf = ''; sideChat.replaceChildren(el('p', 'hs-sub', 'Opening the chat…')); }
      else if (comments && facts.d.comments === undefined) sideChat.replaceChildren(el('p', 'hs-sub', facts.error || 'Reading the comments…'));
      else if (comments && !facts.d.comments) sideChat.replaceChildren(el('p', 'hs-sub', 'Comments need one more permission from YouTube.'), btn('Allow likes and comments', 'btn btn-sm', () => { facts.ask = true; drawStage(); }));
      else {
        chatOf = `${live}:${comments}:${keyOf(now)}`;
        if (comments) { Object.assign(talk, { of: keyOf(now), rows: null, next: '', error: '' }); drawTalk(); readTalk(); } else {
          const dark = getComputedStyle(document.documentElement).colorScheme.includes('dark') || document.documentElement.dataset.mode === 'dark', host = encodeURIComponent(location.hostname);
          talk.of = '';
          if (now.kind === 'tw') twitchChat(now, dark, host); else { tw?.stop(); tw = null; youtubeChat(now, dark, host); }
        }
      }
    }
    const rows = at === 'next' ? queue.map(fromKept) : liveHere();
    const y = sideList.scrollTop;
    sideList.replaceChildren(...(rows.length ? rows.map((r) => {
      const b = btn('', 'wb-live', () => start(r)), i = el('i'), d = el('span');
      if (r.img) i.append(picture(r.img));
      d.append(el('b', '', at === 'next' ? r.title : r.who), el('small', '', at === 'next' ? r.who : r.title), el('small', '', at === 'next' ? '' : r.at));
      b.append(i, d);
      b.title = r.title;
      b.setAttribute('aria-current', String(same(r, now)));
      return b;
    }) : [el('p', 'hs-sub', at === 'next' ? 'Nothing queued. Pick Play next on a video.' : 'Nobody else you follow is live.')]));
    sideList.scrollTop = y;
    player.place();
  }
  const saveSide = () => { try { localStorage.setItem('lumi-watch-side', wide ? 'none' : sideTab); } catch { /* fine */ } };

  async function load() {
    const wrong = (e) => { failed = e.status === 404 ? 'Restart Lumi to use this page.' : e.message; };
    failed = '';
    await Promise.all([
      videos ? api('/api/home/channels?all=1').then((d) => { feed = d; if (!gone) panel.take(d); }).catch(wrong) : null,
      appOn('holodex') ? api('/api/holodex?now=1').then((d) => { holo = d; if (setup) setup = { ...setup, ...d, all_groups: setup.all_groups }; }).catch(holoSite ? wrong : () => {}) : null,
      holoSite ? readGroup().catch(wrong) : null,
    ]);
    loaded();
    if (gone) return;
    draw();
    if (player.now()) drawStage();
  }
  const off = player.on(() => { if (!gone) { drawStage(); draw(); } });
  setTeardown(() => {
    const o = top();
    if (o) o.at = scroll.scrollTop; else m.at = scroll.scrollTop;
    gone = true;
    scroll.scrollTop = 0;                                   // the next page starts at its top
    off();
    endless?.stop();
    near.disconnect();
    if (withOff) withOff();
    tw?.stop();
    panel.stop();
    t.stop();
    player.side(null);
    player.slot(null);
  });
  if (innerWidth <= 860) wide = true;                       // a phone starts with the player alone; chat is a drawer
  drawStage();
  if (feed) panel.take(feed);
  draw(true);
  lists.load().then(() => draw());
  load();
  if (holoSite) api('/api/holodex').then((d) => { setup = d; turn += 1; draw(); }).catch(() => {});
  t.every(120000, load);
  t.every(60000, readFacts);
  t.every(1000, tick);
}
