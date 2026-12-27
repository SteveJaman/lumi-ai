/* The YouTube, Twitch and Holodex pages (this PC only), under one row of everyone you follow who is live: Discover, who you follow, search, channels, playlists or categories, and your
 * own lists, with the player on top (web/media_player.js). One layout for both sites, each with its own sections.
 * Data: /api/home/channels (who is live, newest videos) and /api/watch (modules/watch.py); Holodex: /api/holodex. Each page comes back as
 * you left it: section, filter, where you were in the list. Text from the sites is written with textContent. */

import { btn, channelPanel, clock, el, ghostCard, holoRows, liveRail, liveRows, mediaCard, needCss, picture, say, sideways, SITE, siteRows, tabBar, twRow, when, ytRow, clockTime } from './home_shelves.js';
import { kept, linkOf, lists, openOutside, player, same, setKept, siteOf, SUBS, SUBS_TIP } from './media_player.js';
import { subs } from './subtitles.js';
import { appOn } from './optional_apps.js';
import { openWatch } from './watch_page.js';

const CSS = `
.wb { display:flex; flex-direction:column; min-height:0; }
/* One column for the back link, title, sections, player and cards: they share their left and right edges. */
html[data-lumi-theme][data-ds][data-surface="web"] #main-content:has(> .wb) { --lumi-col:1480px; --page-side:max(var(--lumi-gutter), calc((100% - var(--lumi-col)) / 2)); }
html[data-lumi-theme][data-ds][data-surface="web"] #app-shell .wb .wb-top { display:flex; flex-wrap:wrap; align-items:center; gap:10px 28px; padding-top:18px !important; padding-bottom:10px !important; }
.wb-top .page-title { line-height:1.2; }
@media (min-width:1301px) { .wb-top > div:first-child { min-width:352px; } }        /* the site tabs stay put when you switch */
@media (max-width:1300px) { .wb .page-sub { display:none; } }
.wb-find { display:flex; gap:8px; flex:1 1 260px; max-width:440px; margin-left:auto; } .wb-find input { height:40px; } #app-shell .wb-find .btn { min-height:40px; }
.wb-find input, .wb-field { flex:1; min-width:0; min-height:40px; box-sizing:border-box; padding:8px 12px; border:1px solid var(--border); border-radius:var(--shape-input, 10px); background:var(--bg-elev); color:var(--text); font:inherit; font-size:14px; }
.wb-stage { flex:none; display:grid; grid-template-columns:minmax(0, 1fr) 340px; gap:0 16px; padding:0 var(--page-side) 12px; }
.wb-stage[hidden] { display:none; } .wb-stage.wide { grid-template-columns:minmax(0, 1fr); }
.wb-slot { width:100%; height:calc(clamp(300px, 46vh, 620px) + var(--wb-subs, 0px)); border-radius:12px; background:#07090d; }
.wb-stage.wide .wb-slot { height:calc(clamp(300px, 54vh, 760px) + var(--wb-subs, 0px)); }
.wb-info { grid-column:1; display:flex; flex-wrap:wrap; align-items:center; gap:6px 14px; padding-top:10px; min-width:0; }
.wb-info > div { flex:1 1 260px; min-width:0; }
.wb-info strong { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:15.5px; font-weight:650; color:var(--text); }
html[data-lumi-theme][data-ds] #app-shell .wb-info .btn[aria-pressed=true] { background:var(--accent-bg) !important; box-shadow:inset 0 0 0 1px var(--accent) !important; color:var(--accent-hi, var(--accent)) !important; }
.wb-side { grid-column:2; grid-row:1 / span 2; display:flex; flex-direction:column; gap:8px; min-height:0; min-width:0; } .wb-stage.wide .wb-side { display:none; }
.wb-side .wb-in { flex:1 1 0; min-height:0; overflow-y:auto; scrollbar-width:thin; } .wb-side .wb-in[hidden] { display:none; }
.wb-chat { display:block; width:100%; height:100%; border:0; border-radius:10px; background:#18181b; }
.wb-live { display:grid; grid-template-columns:84px minmax(0, 1fr); align-items:center; gap:10px; width:100%; padding:6px; border:0; border-radius:10px; background:none; color:var(--text); font:inherit; text-align:left; cursor:pointer; }
.wb-live:hover { background:var(--bg-hover); } .wb-live[aria-current=true] { background:var(--accent-bg); }
.wb-live:focus-visible { outline:2px solid var(--accent); outline-offset:-2px; }
.wb-live i { position:relative; display:block; aspect-ratio:16/9; border-radius:6px; overflow:hidden; background:var(--bg-hover); } .wb-live img { width:100%; height:100%; object-fit:cover; }
.wb-live b, .wb-live small { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; } .wb-live b { font-size:13.5px; } .wb-live small { font-size:12.5px; color:var(--text-dim); }
.wb-bar { flex:none; display:flex; flex-wrap:wrap; align-items:center; gap:4px 12px; min-height:40px; padding:0 var(--page-side) 8px; }
.wb-bar .push { display:flex; gap:8px; margin-left:auto; }
.wb .page-scroll { flex:1; min-height:0; display:block; overflow-y:auto; }
html[data-lumi-theme][data-ds] #app-shell .wb .page-scroll { padding-top:8px !important; }
.wb-body > .wb-body:empty { display:none; }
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
@media (max-width:1100px) { .wb-stage { grid-template-columns:minmax(0, 1fr) 300px; } }
@media (max-width:860px) {
  .wb-stage, .wb-stage.wide { grid-template-columns:minmax(0, 1fr); padding-inline:0; }
  .wb-slot, .wb-stage.wide .wb-slot { height:calc(clamp(200px, 56.25vw, 44vh) + var(--wb-subs, 0px)); border-radius:0; }
  .wb-info { padding-inline:var(--page-side); } .wb-side { grid-column:1; grid-row:auto; height:38vh; padding:8px var(--page-side) 0; }
}
@media (max-width:760px) {
  .wb .page-header { padding-bottom:8px !important; } .wb .page-sub { display:none; }
  .wb-find { flex-basis:100%; max-width:none; margin:0; } .wb-find input, .wb-field, .wb-menu button, #app-shell .wb .btn { min-height:44px !important; }
  .wb-bar .push { margin-left:0; } .wb-bar .hs-tabs { flex-wrap:nowrap; flex-basis:100%; min-width:0; overflow-x:auto; scrollbar-width:none; } .wb-bar .hs-tabs button { flex:none; }
  .wb .hs-media { grid-template-columns:minmax(0, 1fr); gap:14px; } .wb-more { width:44px; height:44px; top:-10px; right:-8px; }
  .wb-cats { grid-template-columns:repeat(3, minmax(0, 1fr)); gap:14px 12px; } .wb-chan { min-height:44px; }
  .wb-top .hs-tabs { flex:none; } #app-shell .wb .wb-pick select { height:44px !important; min-height:44px !important; max-width:150px; }
}
`;
const TABS = {
  youtube: [['discover', 'Discover'], ['latest', 'Latest'], ['live', 'Live'], ['channels', 'Channels'], ['playlists', 'Playlists'], ['mine', 'Your lists']],
  twitch: [['discover', 'Discover'], ['live', 'Live'], ['categories', 'Categories'], ['channels', 'Channels'], ['mine', 'Your lists']],
  holodex: [['onair', 'Live'], ['upcoming', 'Upcoming'], ['setup', 'Channels and groups']],
};
const ABOUT = { youtube: 'Find something new, or see what your channels made.', twitch: 'Find someone new, or see who you follow live.', holodex: 'VTubers you follow, live and coming up.' };
const FIND = { youtube: 'Search YouTube', twitch: 'Channels and categories', holodex: 'Filter by title, name or topic' };
/* YouTube's own sections (their numbers are the API's); '' is made from your subscriptions. */
const SECTIONS = [['', 'For you'], ['0', 'Popular'], ['10', 'Music'], ['20', 'Gaming'], ['28', 'Science & tech'], ['27', 'Learning'], ['1', 'Film'], ['23', 'Comedy'], ['24', 'Entertainment'], ['26', 'How-to'], ['17', 'Sports'], ['25', 'News'], ['19', 'Travel'], ['15', 'Animals'], ['2', 'Cars']];
const LANGS = ['en', 'ja', 'ko', 'es', 'fr', 'de', 'pt', 'it', 'ru', 'zh', 'th', 'vi', 'id', 'tr', 'pl', 'ar'];
const LANDS = ['US', 'GB', 'CA', 'AU', 'JP', 'KR', 'DE', 'FR', 'ES', 'MX', 'BR', 'IT', 'IN', 'ID', 'TH', 'VN', 'PH', 'TW'];
const nameOf = (type, code) => { try { return new Intl.DisplayNames(undefined, { type }).of(code); } catch { return code; } };
const stored = (key, first) => { try { return localStorage.getItem(key) ?? first; } catch { return first; } };
const store = (key, v) => { try { localStorage.setItem(key, v); } catch { /* fine */ } };
const here = (navigator.language || 'en-US').split('-');
const PERIODS = [['day', 'Last 24 hours'], ['week', 'Last 7 days'], ['month', 'Last 30 days']];
const own = (site) => { const t = stored(`lumi-watch-tab-${site}`, ''); return TABS[site].some(([id]) => id === t) ? t : TABS[site][0][0]; };
const fresh = (site) => ({ tab: own(site), topic: '', got: {}, wide: {}, stack: [], group: '', at: 0, find: '', all: false });
const memory = { youtube: fresh('youtube'), twitch: fresh('twitch'), holodex: fresh('holodex') };
let holo = null, setup = null;                            // Holodex: who is live, and your channels and groups
let feed = null, sideTab = 'live', wide = false;          // the last answer and the player's side, kept between visits
try { sideTab = localStorage.getItem('lumi-watch-side') || 'chat'; wide = sideTab === 'none'; } catch { /* fine */ }
const row2item = (r) => ({ kind: r.kind, id: r.id, title: r.title, who: r.who, cid: r.cid, secs: r.secs, embed: r.embed, live: r.live });
const fromKept = (x) => ({ ...x, site: siteOf(x), key: `${x.kind}:${x.id}`, live: false, soon: false, at: x.kind === 'tw' ? 'channel' : x.kind === 'clip' ? 'clip' : '',
  img: x.kind === 'yt' ? `https://i.ytimg.com/vi/${x.id}/mqdefault.jpg` : '' });

export function renderWatchBrowse(main, { site, api, navigate, socket, setTeardown }) {
  needCss();
  if (!document.getElementById('wb-style')) { const s = el('style'); s.id = 'wb-style'; s.textContent = CSS; document.head.append(s); }
  try { localStorage.setItem('lumi-watch-site', site); } catch { /* fine */ }
  const name = SITE[site].name, m = memory[site], t = clock();
  let gone = false, failed = '', drawn = '', said = '', turn = 0, onView = [];      // onView: what Surprise me picks from
  const page = el('div', 'page wb'), head = el('div', 'page-header wb-top'), titles = el('div');
  titles.append(el('h1', 'page-title', name), el('div', 'page-sub', ABOUT[site]));
  const holoSite = site === 'holodex', videos = appOn('videos'), sites = tabBar('Site', [...(videos ? ['youtube', 'twitch'] : []), ...(appOn('holodex') ? ['holodex'] : [])].map((s) => [s, SITE[s].name]), (id) => navigate(id));
  sites.mark(site);

  // ── search ──
  const form = el('form', 'wb-find'), q = el('input'), go = el('button', 'btn', 'Search');
  q.type = 'search';
  q.maxLength = 100;
  q.placeholder = FIND[site];
  q.setAttribute('aria-label', holoSite ? FIND[site] : `Search ${name}`);
  if (holoSite) { q.value = m.find; q.addEventListener('input', () => { m.find = q.value; draw(); }); }
  go.type = 'submit';
  form.setAttribute('role', 'search');
  form.append(q, ...(holoSite ? [] : [go]));                 // Holodex filters as you type
  form.addEventListener('submit', (e) => { e.preventDefault(); const text = q.value.trim(); if (text && !holoSite) push({ view: 'search', q: text }); });
  head.append(titles, sites, form);

  // ── the player's place ──
  const stage = el('div', 'wb-stage'), slot = el('div', 'wb-slot'), info = el('div', 'wb-info'), side = el('div', 'wb-side');
  const sideHead = el('div', 'hs-tabs'), sideList = el('div', 'wb-in'), sideChat = el('div', 'wb-in');
  stage.hidden = true;
  side.append(sideHead, sideChat, sideList);
  stage.append(slot, side, info);

  const bar = el('div', 'wb-bar'), scroll = el('div', 'page-scroll'), body = el('div', 'wb-body');
  const tabs = tabBar(`${name} sections`, TABS[site], (id) => { m.tab = id; store(`lumi-watch-tab-${site}`, id); m.stack = []; m.at = 0; said = ''; draw(true); });
  const panel = channelPanel({ api, navigate, sites: holoSite ? [] : [site], onOpen: () => { manage.setAttribute('aria-expanded', 'true'); scroll.scrollTop = 0; }, onTake: () => load() });
  const manage = btn('Sign-in and channels', 'btn btn-sm', () => {
    const show = !panel.isOpen();
    panel.show(show ? [site] : []);
    manage.setAttribute('aria-expanded', String(show));
    if (show) scroll.scrollTop = 0;
  });
  manage.setAttribute('aria-expanded', 'false');
  const acts = el('div', 'push'), again = btn('Refresh', 'btn btn-sm', () => refresh());
  if (holoSite) acts.append(btn('Subtitles for any sound', 'btn btn-sm', () => openWatch({ api, socket })), again); else acts.append(manage);
  bar.append(tabs, acts);
  const rail = liveRail();
  const notes = el('div', 'hs-notes');
  notes.setAttribute('role', 'status');
  body.append(panel.box, notes, rail.box, el('div', 'wb-body'));
  const view = body.lastChild;
  scroll.append(body);
  page.append(head, stage, bar, scroll);
  main.replaceChildren(...main.querySelectorAll(':scope > .section-strip'), page);

  const look = (o) => api(`/api/watch/look?${new URLSearchParams({ site, ...o })}`);
  const tell = (text) => { said = text; draw(); };
  async function mark(what, bodyOf) { try { await lists.change(what, bodyOf); said = ''; draw(); } catch (e) { tell(e.message); } }
  const start = (r, at = 0, withSubs = false) => { said = ''; player.open({ ...row2item(r), page: site, subs: withSubs }, at); };

  // ── moving around: a channel, a playlist, a category or a search over a section ──
  const top = () => m.stack[m.stack.length - 1] || null;
  function push(entry) {
    const on = top();
    if (on) on.at = scroll.scrollTop; else m.at = scroll.scrollTop;
    m.stack.push({ ...entry, at: 0 });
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
    f.append(label, el('p', 'hs-sub', 'Groups are filters above Latest and Live. Leave it empty for no group.'), acts);
    f.addEventListener('submit', (e) => { e.preventDefault(); d.close(); mark('group', { channel: cid, group: i.value }); });
    d.append(f);
    d.addEventListener('close', () => d.remove());
    page.append(d);
    d.showModal();
  }
  function card(r, extra = [], showSite = false, at = 0, inRail = false) {
    if (!inRail) onView.push(r);
    const withSubs = r.live ? [btn('Watch with subtitles', 'btn btn-sm hs-watch', () => start(r, 0, true))] : [];
    const item = row2item(r), c = mediaCard(r, { onPlay: () => start(r, at), site: showSite, more: withSubs });
    c.lastChild.append(more(r.title, () => [
      ...extra,
      r.live || r.soon ? null : [kept('queue', r) ? 'Remove from up next' : 'Play next', () => setKept('queue', item, !kept('queue', r)).catch((e) => tell(e.message))],
      [kept('saved', r) ? 'Remove from saved' : 'Save', () => setKept('save', item, !kept('saved', r)).catch((e) => tell(e.message))],
      ...(r.cid && videos ? [[`Open ${r.who || 'channel'}`, () => openChannel(r.cid, r.who)], ...channelItems(r.cid, r.who)] : []),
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
    s.append(content);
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
  function discoverYouTube() {
    const mine = lists.get().topics, tools = el('div', 'wb-tools'), line = el('div', 'wb-line');
    if (m.topic.startsWith('t:') && !mine.includes(m.topic.slice(2))) m.topic = '';
    const chips = tabBar('Topic', [...SECTIONS, ...mine.map((t) => [`t:${t}`, t])], (id) => { m.at = 0; m.topic = id; turn += 1; draw(true); });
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
  const following = () => (feed ? feed.accounts[site] : null);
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
    const going = !live && lists.get().history ? lists.get().seen.filter((s) => siteOf(s) === site).slice(0, 4) : [];
    if (going.length) out.push(part('Continue watching', grid(going.map(seenCard))));
    if (list.length) out.push(going.length ? part('Newest from your channels', grid(list.map((r) => card(r)))) : grid(list.map((r) => card(r))));
    else out.push(say(m.group ? 'Nothing here from this group right now.' : live ? 'Nobody you follow is live right now.' : who.connected || x.channels.length ? 'No new videos from your channels.' : `This fills with the channels you follow on ${name}.`));
    if (x.quiet.length) out.push(say(`${name} didn’t answer for ${x.quiet.join(', ')}.`));
    return out;
  }
  function seenCard(s) {
    const r = fromKept(s), left = s.secs && s.pos ? `${clockTime(s.pos)} of ${clockTime(s.secs)}` : when(new Date(s.at * 1000).toISOString());
    return card({ ...r, secs: 0, at: left }, [['Remove from continue watching', () => mark('forget', { item: s })]], false, s.pos);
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
  function mineView() {
    const l = lists.get(), box = el('label', 'hs-tell'), on = el('input');
    on.type = 'checkbox';
    on.checked = l.history;
    on.dataset.k = 'history';
    on.addEventListener('change', () => mark('history', { on: on.checked }));
    box.append(on, 'Remember what I watch here');
    const seen = l.seen.map(seenCard);
    return [
      part('Up next', l.queue.length ? grid(l.queue.map((x) => card(fromKept(x), [], true))) : el('p', 'hs-sub', 'Pick Play next on a video. When a YouTube video ends, the next one starts.'),
        ...(l.queue.length ? [btn('Play', 'btn btn-sm', () => player.next()), btn('Clear', 'btn btn-sm', () => mark('clear', { list: 'queue' }))] : [])),
      part('Continue watching', seen.length ? grid(seen) : el('p', 'hs-sub', l.history ? 'What you start here shows up with where you stopped.' : 'Off. Turn it on to pick videos up where you stopped. Only what plays in Lumi, kept on this PC.'),
        box, ...(l.seen.length ? [btn('Clear', 'btn btn-sm', () => mark('clear', { list: 'seen' }))] : [])),
      part('Saved', l.saved.length ? grid(l.saved.map((x) => card(fromKept(x), [], true))) : el('p', 'hs-sub', 'Videos, streams and clips you save are kept here, not on your account.')),
    ];
  }

  /* A section or view that asks the site: `o` keeps its answer, so coming back needs no new request. */
  function asked(o, query, build, some = false) {       // some: one part of a page, so its answer leaves your place alone
    if (o.data && (Date.now() - o.got < 900000 || (site === 'youtube' && o.data.next === ''))) return build(o.data);
    if (o.error) return [say(o.error, 'err', o.login ? signIn() : btn('Try again', 'btn btn-sm', () => { o.error = ''; turn += 1; draw(!some); }), ...(o.view === 'search' ? [outside(o.q)] : []))];
    if (!o.busy) {
      o.busy = true;
      (typeof query === 'function' ? query() : look(query)).then((d) => { o.data = d; o.got = Date.now(); }, (e) => { o.error = e.message; o.login = !holoSite && !following()?.connected; }).finally(() => { o.busy = false; turn += 1; draw(!some); });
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
    const chips = tabBar('Whose streams', [['', 'Favorites'], ...names.map((n) => [n, n])], (id) => { store('lumi-holo-group', id); m.at = 0; turn += 1; draw(true); });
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
  function setupView() {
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
    return [
      block('Channels', 'Your Holodex favorites are always here. Add anyone else by link.', setup.channels || [], 'YouTube channel link or UC… id', (v) => ({ action: 'add', channel: v }), (v) => ({ action: 'remove', channel: v })),
      block('Groups', 'Each one becomes a button above the streams and shows everyone in it.', setup.shown || [], 'Group name, such as Hololive', (v) => ({ action: 'group_add', group: v }), (v) => { if (holoGroup() === v) store('lumi-holo-group', ''); return { action: 'group_remove', group: v }; }, setup.all_groups || []),
    ];
  }
  const VIEWS = {
    onair: () => holoView(true),
    upcoming: () => holoView(false),
    setup: setupView,
    discover: site === 'youtube' ? discoverYouTube : discoverTwitch,
    latest: () => feedView(false),
    live: () => feedView(true),
    channels: channelsView,
    mine: mineView,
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
      const kinds = tabBar('In this category', [['live', 'Live'], ['clips', 'Clips'], ['past', 'Past broadcasts']], (id) => { o.kind = id; o.at = 0; turn += 1; draw(true); });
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

  /* moved: another section or view, so its own place in the list; otherwise yours stays. */
  function draw(moved = false) {
    if (gone) return;
    // On a Live tab this site's streams are the page itself, so the row has the other sites'.
    const onLive = ['live', 'onair'].includes(m.tab), going = top() ? [] : liveRows(feed, holo && holo.now).filter((r) => !onLive || !(r.site === site || (holoSite && r.row)));
    rail.draw(going, (r) => card(r, [], true, 0, true), lists.get(), onLive ? 'Also live' : 'Live now');
    const o = top(), l = lists.get(), busy = o || m[m.tab];
    const key = JSON.stringify([turn, m.tab, m.stack.length, o && [o.view, o.id, o.q, o.live, o.error], busy && !!busy.data, busy?.data?.videos?.length, m.group, (holoSite || m.tab === 'channels') && [m.find, m.all], holo, feed && [feed[site], feed.accounts[site]], failed, said, l]);
    if (key === drawn && !moved) return;
    drawn = key;
    tabs.mark(o ? '' : m.tab);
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
  let shown = null, chatOf = '';
  function drawStage() {
    const now = player.now();
    stage.hidden = !now;
    if (!now) { shown = null; chatOf = ''; sideChat.replaceChildren(); player.slot(null); return; }
    const chat = now.kind === 'tw', l = lists.get();
    if (!same(shown, now)) player.slot(slot);
    shown = now;
    stage.classList.toggle('wide', wide);
    const error = player.error(), text = el('div'), who = now.cid ? btn(now.who || 'Channel', 'home-link', () => openChannel(now.cid, now.who)) : el('p', 'hs-sub', now.who);
    text.append(el('strong', '', now.title), who);
    text.firstChild.title = now.title;
    if (error) text.append(el('p', 'hs-sub err', error));
    const saved = kept('saved', now), save = btn(saved ? 'Saved' : 'Save', 'btn btn-sm', () => setKept('save', now, !saved).catch((e) => tell(e.message)));
    save.setAttribute('aria-pressed', String(saved));
    // English subtitles: on or off for this video, and remembered for every livestream after it
    const sub = btn('Subtitles', 'btn btn-sm', () => player.subtitles(!subs.isOn())), ja = btn('Japanese text', 'btn btn-sm', () => subs.setJa(!subs.ja())), big = btn('Large', 'btn btn-sm', () => player.large(true));
    sub.setAttribute('aria-pressed', String(subs.isOn()));
    sub.title = SUBS_TIP;
    ja.setAttribute('aria-pressed', String(subs.ja()));
    stage.style.setProperty('--wb-subs', subs.shows() ? `${SUBS}px` : '0px');
    const on = document.activeElement?.closest?.('.wb-info') && document.activeElement.textContent;
    const open = el('a', 'btn btn-sm', `Open on ${SITE[siteOf(now)].name}`);
    open.href = linkOf(now);
    open.target = '_blank';
    open.rel = 'noopener noreferrer';
    const fold = btn(wide ? (chat ? 'Show chat' : 'Show list') : (chat && sideTab === 'chat' ? 'Hide chat' : 'Hide list'), 'btn btn-sm', () => { wide = !wide; if (!wide && sideTab === 'none') sideTab = 'chat'; saveSide(); drawStage(); player.place(); });
    fold.setAttribute('aria-expanded', String(!wide));
    info.replaceChildren(text, ...(l.queue.length ? [btn('Next', 'btn btn-sm', () => player.next())] : []), sub, ...(subs.isOn() ? [ja] : []), big, save, open, fold, btn('Stop', 'btn btn-sm', () => player.stop()));
    if (on) [...info.querySelectorAll('.btn')].find((x) => x.textContent === on)?.focus({ preventScroll: true });
    // the side: Twitch's own chat, who else is live, what's next
    const choices = [...(chat ? [['chat', 'Chat']] : []), ['live', 'Live now'], ['next', 'Up next']], at = choices.some(([id]) => id === sideTab) ? sideTab : choices[0][0];
    sideHead.replaceChildren(...choices.map(([id, label]) => { const b = btn(label, '', () => { sideTab = id; saveSide(); drawStage(); }); b.setAttribute('aria-pressed', String(id === at)); return b; }));
    sideHead.setAttribute('role', 'group');
    sideHead.setAttribute('aria-label', 'Beside the player');
    sideChat.hidden = at !== 'chat';
    sideList.hidden = at === 'chat';
    if (!chat) { chatOf = ''; sideChat.replaceChildren(); }
    else if (at === 'chat' && !wide && chatOf !== now.id) {
      chatOf = now.id;
      const f = el('iframe', 'wb-chat'), dark = getComputedStyle(document.documentElement).colorScheme.includes('dark') || document.documentElement.dataset.mode === 'dark';
      f.src = `https://www.twitch.tv/embed/${now.id}/chat?parent=${encodeURIComponent(location.hostname)}${dark ? '&darkpopout' : ''}`;
      f.title = `${now.who} chat on Twitch`;
      sideChat.replaceChildren(f);
    }
    const rows = at === 'next' ? l.queue.map(fromKept) : liveRows(feed, holo && holo.now);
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
    if (gone) return;
    draw();
    if (player.now()) drawStage();
  }
  const off = player.on(() => { if (!gone) { drawStage(); draw(); } });
  if (innerWidth <= 860) wide = true;                       // a phone starts with the player alone; chat is a drawer
  drawStage();
  if (feed) panel.take(feed);
  draw(true);
  lists.load().then(() => draw());
  load();
  if (holoSite) api('/api/holodex').then((d) => { setup = d; turn += 1; draw(); }).catch(() => {});
  t.every(120000, load);
  setTeardown(() => {
    const o = top();
    if (o) o.at = scroll.scrollTop; else m.at = scroll.scrollTop;
    gone = true;
    off();
    panel.stop();
    t.stop();
    player.slot(null);
  });
}
