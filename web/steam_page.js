/* Steam (opened from Home, host only; modules/steam.py): your library with every game you've played, a page per game
 * (achievements, news, your screenshots, install and uninstall), the store (its front page, categories, lists and search
 * from Steam's public data; Steam's own page refuses to be shown inside another) with a price watch, and your
 * screenshots. Everything that changes something happens in Steam: buying and uninstalling are asked there. */

import { arrows, needCss } from './home_shelves.js';

const CSS = `
.stm { max-width:1280px; margin:0 auto; display:grid; gap:26px; }
.stm, .stm .stm { grid-template-columns:minmax(0, 1fr); } .stm .stm { width:100%; } .stm > .hx-tabs { justify-self:start; max-width:100%; }
.stm h3 { margin:0; font-size:17px; font-weight:600; }
.stm button { font-family:inherit; }
.stm-row { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
.stm-row > .push { margin-left:auto; }
.stm-top { display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:18px; max-width:1280px; margin-inline:auto; }
#app-shell .stm-top .hx-tabs { display:flex; }
#app-shell .stm-top .hx-tab { border:0; background:transparent; color:var(--text-dim); font-size:14.5px; font-weight:600; padding:8px 18px; cursor:pointer; } #app-shell .stm-top .hx-tab:hover { color:var(--text); }
#app-shell .stm-top .hx-tab.on { background:var(--accent-bg); color:var(--text); box-shadow:inset 0 0 0 1px color-mix(in srgb, var(--accent) 55%, transparent); }
.stm-tick { display:flex; align-items:center; gap:8px; font-size:14px; color:var(--text); cursor:pointer; } .stm-tick input { width:18px; height:18px; margin:0; accent-color:var(--accent); }
.stm-field { font:inherit; font-size:14px; color:var(--text); background:var(--bg-elev); border:1px solid var(--border); border-radius:var(--shape-input, 10px); padding:8px 12px; min-width:0; }
.stm-search { flex:1 1 220px; max-width:340px; }
.stm-dim { font-size:13.5px; color:var(--text-dim); margin:0; }
.stm-msg { font-size:14px; color:var(--text-dim); margin:0; } .stm-msg:empty { display:none; } .stm-msg.err { color:var(--error-text, #e5534b); }

.stm-hero { position:relative; border-radius:var(--shape-card, 16px); overflow:hidden; background:#10151d; color:#fff; min-height:clamp(240px, 27vw, 370px); display:flex; align-items:flex-end; isolation:isolate; }
.stm-hero > img.bg { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; object-position:50% 20%; z-index:-2; }
.stm-hero::after { content:''; position:absolute; inset:0; z-index:-1; background:linear-gradient(to top, rgba(6,9,14,.9) 0, rgba(6,9,14,.5) 34%, rgba(6,9,14,0) 72%); }
.stm-hero .in { padding:22px 26px; width:100%; display:grid; gap:14px; }
.stm-hero .logo { max-width:min(320px, 60%); max-height:110px; object-fit:contain; object-position:0 100%; filter:drop-shadow(0 2px 10px rgba(0,0,0,.55)); }
.stm-hero h2 { margin:0; font-size:clamp(22px, 3vw, 34px); font-weight:700; line-height:1.15; text-wrap:balance; }
.stm-hero p { margin:0; font-size:14px; color:#dde4ee; }
.stm-hero .btn:not(.btn-primary) { background:rgba(14,19,27,.66); color:#fff; border-color:rgba(255,255,255,.28); }
.stm-hero .btn:not(.btn-primary):hover { background:rgba(14,19,27,.9); }
.stm-hero .btn, .stm-buy .btn { padding:9px 20px; font-size:14.5px; }

.stm-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(148px, 1fr)); gap:20px 16px; }
.stm-game { position:relative; min-width:0; }
.stm-cover { position:relative; display:grid; place-items:center; width:100%; aspect-ratio:2/3; padding:12px; border:0; border-radius:10px; overflow:hidden; cursor:pointer; background:var(--bg-hover); color:var(--text-dim); font-weight:600; font-size:14px; text-align:center; }
.stm-cover img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }
.stm-game.away .stm-cover img { filter:saturate(.35) brightness(.82); }
.stm-game.away .stm-cover:is(:hover, :focus-visible) img { filter:none; }
.stm-cover em { position:absolute; left:8px; top:8px; font:600 12px/1.3 var(--font-sans, inherit); color:#fff; background:rgba(8,12,18,.82); border-radius:6px; padding:3px 7px; }
.stm-go { position:absolute; right:8px; width:40px; height:40px; margin-top:-48px; border-radius:50%; border:0; cursor:pointer; background:var(--accent); color:var(--on-accent, #06221d); display:grid; place-items:center; box-shadow:0 3px 12px rgba(0,0,0,.45); }
.stm-go svg { width:16px; height:16px; margin-left:2px; }
.stm-game b { display:block; margin-top:9px; font-size:14px; font-weight:600; line-height:1.3; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.stm-game small { display:block; font-size:12.5px; color:var(--text-dim); margin-top:2px; }
.stm-bar { height:5px; border-radius:3px; background:var(--bg-hover); overflow:hidden; } .stm-bar i { display:block; height:100%; background:var(--accent); border-radius:3px; }
.stm-game .stm-bar { margin-top:7px; height:3px; }

.stm-shelf { display:grid; grid-auto-flow:column; grid-auto-columns:minmax(230px, 270px); gap:14px; overflow-x:auto; padding:2px 2px 10px; scroll-snap-type:x proximity; scrollbar-width:thin; }
.stm-shelf > * { scroll-snap-align:start; }
.stm-shop { display:grid; grid-template-columns:repeat(auto-fill, minmax(230px, 1fr)); gap:14px; }
.stm-item { position:relative; display:flex; flex-direction:column; text-align:left; font-size:14px; color:var(--text); background:var(--bg-elev); border:1px solid var(--border); border-radius:12px; overflow:hidden; padding:0; cursor:pointer; text-decoration:none; }
.stm-item:hover { border-color:var(--accent); }
.stm-item > img, .stm-item > .none { display:block; width:100%; aspect-ratio:460/215; object-fit:cover; background:var(--bg-hover); }
.stm-item > div:last-child { padding:10px 12px 12px; display:grid; gap:4px; }
.stm-item b { font-weight:600; line-height:1.3; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.stm-item p { margin:0; font-size:13px; line-height:1.45; color:var(--text-dim); display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; }
.stm-price { font-size:14px; font-variant-numeric:tabular-nums; } .stm-price s { color:var(--text-dim); margin-right:6px; }
.stm-price i { font-style:normal; font-weight:700; color:#0d2a17; background:#7fdc9c; border-radius:5px; padding:1px 6px; margin-left:8px; font-size:12.5px; }

.stm-show { display:grid; grid-template-columns:minmax(0, 1.9fr) minmax(280px, 1fr); border-radius:var(--shape-card, 16px); overflow:hidden; background:var(--bg-elev); border:1px solid var(--border); }
.stm-show-big { position:relative; display:block; height:100%; width:100%; padding:0; border:0; background:var(--bg-hover); cursor:pointer; aspect-ratio:616/353; min-width:0; } .stm-show-big img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }
.stm-show-side { display:flex; flex-direction:column; gap:12px; padding:18px 20px; min-width:0; } .stm-show-side h4, .stm-peek h4 { margin:0; font-size:21px; font-weight:650; line-height:1.2; text-wrap:balance; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.stm-show-side > .stm-price { margin-top:auto; font-size:16px; }
.stm-four { display:grid; grid-template-columns:1fr 1fr; gap:8px; } .stm-four > * { display:block; width:100%; aspect-ratio:16/9; padding:0; border:0; border-radius:7px; overflow:hidden; background:var(--bg-hover); cursor:pointer; } .stm-four img { width:100%; height:100%; object-fit:cover; display:block; }
.stm-head { display:flex; align-items:center; gap:8px 14px; min-height:36px; flex-wrap:wrap; } .stm-head .push { margin-left:auto; display:flex; align-items:center; gap:14px; } .stm-head .hs-arrows { gap:6px; }
.stm-link { border:0; background:none; padding:6px 2px; font-size:14px; font-weight:600; color:var(--accent-text, var(--accent)); cursor:pointer; } .stm-link:hover { text-decoration:underline; }
.stm-dots { display:flex; justify-content:center; gap:2px; } .stm-dots button { width:28px; height:24px; padding:0; border:0; background:none; cursor:pointer; display:grid; place-items:center; } .stm-dots button::before { content:''; width:18px; height:5px; border-radius:3px; background:var(--border-hi, var(--border)); } .stm-dots button.on::before { background:var(--accent); }
.stm-kinds { display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:12px; }
.stm-kind { position:relative; isolation:isolate; height:92px; display:flex; align-items:flex-end; padding:12px 14px; border:0; border-radius:10px; overflow:hidden; background:#18202b; color:#fff; font-size:15px; font-weight:650; text-align:left; cursor:pointer; }
.stm-kind img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; z-index:-2; } .stm-kind::after { content:''; position:absolute; inset:0; z-index:-1; background:linear-gradient(to top, rgba(6,9,14,.84), rgba(6,9,14,.12)); } .stm-kind:hover::after { background:linear-gradient(to top, rgba(6,9,14,.72), rgba(6,9,14,0)); }
.stm-list { display:grid; grid-template-columns:minmax(0, 1.75fr) minmax(280px, 1fr); gap:18px; align-items:start; } .stm-rows { display:grid; gap:6px; }
.stm-line { display:grid; grid-template-columns:168px minmax(0, 1fr) auto; gap:16px; align-items:center; padding:0 16px 0 0; text-align:left; font-size:14.5px; color:var(--text); background:var(--bg-elev); border:1px solid transparent; border-radius:9px; overflow:hidden; cursor:pointer; } .stm-line:is(:hover, .on) { border-color:var(--accent); }
.stm-line > img, .stm-line > .none { width:168px; aspect-ratio:460/215; object-fit:cover; background:var(--bg-hover); display:block; } .stm-line b { display:block; font-weight:600; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; } .stm-line small { display:block; margin-top:3px; font-size:13px; color:var(--text-dim); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; } .stm-line .stm-price { white-space:nowrap; }
.stm-peek { position:sticky; top:8px; display:grid; gap:12px; padding:18px; background:var(--bg-elev); border:1px solid var(--border); border-radius:var(--shape-card, 14px); }
.stm button:is(.stm-show-big, .stm-kind, .stm-line, .stm-item, .stm-link):focus-visible, .stm-four button:focus-visible, .stm-dots button:focus-visible { outline:2px solid var(--accent); outline-offset:2px; } .stm-show-big:focus-visible { outline-offset:-3px !important; }
.stm-more-row { display:flex; align-items:center; justify-content:center; gap:14px; }
@media (max-width:1100px) { .stm-list { grid-template-columns:minmax(0, 1fr); } .stm-peek { display:none; } }
@media (max-width:900px) { .stm-show { grid-template-columns:minmax(0, 1fr); } }
.stm-cols { display:grid; grid-template-columns:minmax(0, 1.55fr) minmax(300px, 1fr); gap:30px; align-items:start; }
.stm-cols > div { display:grid; gap:26px; min-width:0; }
.stm-part { display:grid; grid-template-columns:minmax(0, 1fr); gap:12px; min-width:0; }
.stm-stats { display:flex; flex-wrap:wrap; gap:14px 34px; margin:0; } .stm-stats div { min-width:0; }
.stm-stats dt { font-size:13px; color:var(--text-dim); } .stm-stats dd { margin:2px 0 0; font-size:16px; font-weight:600; font-variant-numeric:tabular-nums; }
.stm-news { display:grid; grid-template-columns:150px minmax(0, 1fr); gap:14px; padding-bottom:16px; border-bottom:1px solid var(--border); } .stm-news.bare { grid-template-columns:1fr; } .stm-news:last-child { border:0; padding:0; }
.stm-news img { width:100%; aspect-ratio:16/9; object-fit:cover; border-radius:8px; background:var(--bg-hover); }
.stm-news a { color:var(--text); font-weight:600; font-size:15px; text-decoration:none; } .stm-news a:hover { text-decoration:underline; }
.stm-news p { margin:4px 0 0; font-size:13.5px; line-height:1.55; color:var(--text-dim); max-width:70ch; }
.stm-ach { display:grid; grid-template-columns:44px minmax(0, 1fr); gap:12px; align-items:center; font-size:14px; }
.stm-ach img, .stm-ach .none { width:44px; height:44px; border-radius:7px; background:var(--bg-hover); display:block; } .stm-ach .none { display:grid; place-items:center; color:var(--text-dim); font-weight:600; } .stm-ach.no img { filter:grayscale(1); opacity:.6; }
.stm-ach b { font-weight:600; } .stm-ach p { margin:1px 0 0; font-size:13px; line-height:1.4; color:var(--text-dim); }
.stm-shots { display:grid; grid-template-columns:repeat(auto-fill, minmax(170px, 1fr)); gap:10px; } .stm-shots.big { grid-template-columns:repeat(auto-fill, minmax(240px, 1fr)); }
.stm-shots button { padding:0; border:0; border-radius:9px; overflow:hidden; cursor:zoom-in; background:var(--bg-hover); aspect-ratio:16/9; position:relative; }
.stm-shots img { width:100%; height:100%; object-fit:cover; display:block; }
.stm-shots button.film::after { content:'Trailer'; position:absolute; left:8px; bottom:8px; font:600 12.5px var(--font-sans, inherit); color:#fff; background:rgba(8,12,18,.85); padding:3px 8px; border-radius:6px; }
.stm-text { white-space:pre-line; font-size:14.5px; line-height:1.65; max-width:72ch; margin:0; } .stm-text.cut { max-height:15em; overflow:hidden; mask-image:linear-gradient(#000 70%, transparent); -webkit-mask-image:linear-gradient(#000 70%, transparent); }
.stm-tags { display:flex; flex-wrap:wrap; gap:6px; } .stm-tags span { font-size:13px; color:var(--text-dim); background:var(--bg-hover); border-radius:6px; padding:4px 9px; }
.stm-buy { display:grid; gap:12px; padding:18px; background:var(--bg-elev); border:1px solid var(--border); border-radius:var(--shape-card, 14px); } .stm-buy .stm-price { font-size:21px; font-weight:600; }
.stm-more { position:relative; } .stm-more summary { list-style:none; cursor:pointer; } .stm-more summary::-webkit-details-marker { display:none; }
.stm-menu { position:absolute; z-index:5; left:0; bottom:calc(100% + 6px); min-width:210px; display:grid; padding:6px; background:var(--bg-elev); border:1px solid var(--border-hi, var(--border)); border-radius:12px; box-shadow:0 10px 34px rgba(0,0,0,.35); }
#app-shell .stm-menu button { text-align:left; border:0 !important; background:none !important; box-shadow:none !important; color:var(--text) !important; font-size:14px; font-weight:500; padding:9px 11px; border-radius:8px; cursor:pointer; } #app-shell .stm-menu button:hover { background:var(--bg-hover) !important; }
.stm-hero.menu { overflow:visible; } .stm-hero.menu > img.bg, .stm-hero.menu::after { border-radius:inherit; }
.stm-view { border:0; padding:0; max-width:min(96vw, 1600px); background:none; color:#fff; } .stm-view::backdrop { background:rgba(4,6,10,.9); }
.stm-view :is(img, video) { display:block; max-width:96vw; max-height:84vh; margin:auto; border-radius:8px; } .stm-view .stm-row { justify-content:center; margin-top:12px; }
.stm-view .btn { background:rgba(255,255,255,.12); color:#fff; border-color:rgba(255,255,255,.3); }
@media (max-width:900px) { .stm-cols { grid-template-columns:1fr; } }
@media (max-width:760px) {
  .stm-grid { grid-template-columns:repeat(auto-fill, minmax(104px, 1fr)); gap:16px 12px; } .stm-search { max-width:none; flex-basis:100%; }
  #app-shell :is(.stm, .page:has(.stm)) :is(.btn, .hx-tab, .stm-field) { min-height:44px !important; }
  :is(.stm, .stm-head) > .hx-tabs { flex-wrap:nowrap; overflow-x:auto; scrollbar-width:none; max-width:100%; } :is(.stm, .stm-head) > .hx-tabs button { flex:none; white-space:nowrap; }
  .stm-link { min-height:44px; } .stm-kinds { grid-template-columns:repeat(2, minmax(0, 1fr)); } .stm-kind { height:78px; } .stm-line { grid-template-columns:112px minmax(0, 1fr); gap:2px 12px; padding-right:12px; } .stm-line > img, .stm-line > .none { width:112px; grid-row:1 / 3; height:100%; min-height:64px; aspect-ratio:auto; } .stm-line > div { padding-top:8px; } .stm-line .stm-price { padding-bottom:8px; }
  .stm-dots { display:none; } .stm-show-side { padding:14px; }
  .stm-hero .in { padding:16px; } .stm-hero .logo { max-height:74px; } .stm-news { grid-template-columns:96px minmax(0, 1fr); } .stm-shelf { grid-auto-columns:78%; }
  .stm-shots, .stm-shots.big { grid-template-columns:repeat(2, 1fr); }
}
`;

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = String(text);
  return n;
};
const btn = (text, cls, fn) => {
  const b = el('button', cls || 'btn', text);
  b.type = 'button';
  b.addEventListener('click', fn);
  return b;
};
const pic = (src, cls, alt = '') => {
  const i = el('img', cls);
  i.alt = alt;
  i.loading = 'lazy';
  i.src = src;
  return i;
};
const day = (t) => new Date(t * 1000).toLocaleDateString([], { month: 'short', day: 'numeric', year: new Date(t * 1000).getFullYear() === new Date().getFullYear() ? undefined : 'numeric' });
const ago = (t) => {
  if (!t) return 'Never';
  const d = Math.floor((Date.now() / 1000 - t) / 86400);
  return d < 1 ? 'Today' : d === 1 ? 'Yesterday' : d < 31 ? `${d} days ago` : day(t);
};
const hours = (h) => (!h ? 'Not played yet' : h < 1 ? `${Math.round(h * 60)} minutes` : `${h >= 10 ? Math.round(h).toLocaleString() : h} hours`);
const PLAY = '<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M3 2v12l11-6z"/></svg>';

/* Where the page was: it opens there again. */
const place = { tab: 'library', open: null, back: [], at: 0, query: '', shelf: '', f: { text: '', sort: 'last', show: 'all', tag: '' }, shop: { off: 0, cents: '', tag: '', mine: false } };
const SHELVES = [['', 'Front page'], ['specials', 'Deals'], ['new_releases', 'New releases'], ['coming_soon', 'Coming soon'], ['top_sellers', 'Best sellers'], ['cheap', 'Under $10'], ['played', 'Most played'], ['watching', 'Price watch']];
/* Steam's own category names. */
const KINDS = ['Action', 'Adventure', 'RPG', 'Strategy', 'Simulation', 'Horror', 'Co-op', 'Open World', 'Roguelike', 'Puzzle', 'Racing', 'Sports', 'Anime', 'Visual Novel', 'Casual', 'Free to Play'];
/* Too broad to say what you like. */
const BROAD = new Set([...KINDS, 'Indie', 'Singleplayer', 'Multiplayer', 'Early Access', 'Great Soundtrack', '2D', '3D', 'Atmospheric', 'Story Rich', 'First-Person', 'Third Person', 'Violent', 'Gore', 'Mature', 'Nudity', 'Sexual Content', 'NSFW', 'Hentai', 'Massively Multiplayer', 'PvP', 'PvE', 'Action-Adventure', 'Online Co-Op', 'Local Co-Op', 'Exploration', 'Sandbox', 'Fantasy', 'Sci-fi', 'Funny', 'Difficult', 'Competitive', 'Controller', 'VR', 'Software', 'Utilities']);
/** What the page opens on next: { game }, { store: id }, { shelf }, or { tab }. */
export function openSteam({ game = 0, store = 0, shelf = null, tab = '' }) {
  Object.assign(place, { open: game ? { game } : store ? { store } : null, back: [], at: 0, tab: tab || (game ? 'library' : 'store') });
  if (shelf != null && SHELVES.some(([k]) => k === shelf)) {
    Object.assign(place, { shelf, query: '' });
    place.shop.tag = '';
  }
}
const where = () => (place.open?.game ? `game/${place.open.game}` : place.open?.store ? `store/${place.open.store}` : place.tab === 'store' && place.shelf ? place.shelf + (place.shop.tag ? `/${encodeURIComponent(place.shop.tag)}` : '') : place.tab);
/** The page's address after #/steam/: game/620, store/620, a shelf's name (with a category: top_sellers/Horror), or a tab's. */
export function openSteamAt(rest) {
  if (rest === where()) return;                                  // back to where you were: keep your place in it
  const [what, id] = rest.split('/'), n = Number(id);
  if ((what === 'game' || what === 'store') && Number.isInteger(n) && n > 0) openSteam({ [what]: n });
  else if (what && SHELVES.some(([k]) => k === what)) {
    openSteam({ shelf: what });
    try { place.shop.tag = decodeURIComponent(id || '').slice(0, 40); } catch { place.shop.tag = ''; }
  }
  else if (['library', 'store', 'shots'].includes(what)) openSteam({ tab: what });
}

export async function renderSteamPage(main, { api, setTeardown }) {
  if (!document.getElementById('stm-style')) {
    const s = el('style');
    s.id = 'stm-style';
    s.textContent = CSS;
    document.head.append(s);
  }
  needCss();
  const page = el('div', 'page'), header = el('div', 'page-header'), titles = el('div'), tools = el('div', 'stm-row');
  titles.append(el('h1', 'page-title', 'Steam'), el('div', 'page-sub', 'Your games, the store and your screenshots.'));
  header.append(titles, tools);
  const scroll = el('div', 'page-scroll'), top = el('div', 'stm-top'), tabs = el('div', 'hx-tabs'), msg = el('p', 'stm-msg'), root = el('div', 'stm');
  tabs.setAttribute('role', 'tablist');
  msg.setAttribute('role', 'status');
  top.append(tabs, msg);
  scroll.append(top, root);
  page.append(header, scroll);
  main.replaceChildren(page);

  let gone = false, timer = 0, quiet = 0, seq = 0, drawn = '';
  let data = { games: [], playing: null, drives: [] }, all = { games: [], more: {} }, watched = null, shelves = null, front = null, feed = null, knownAll = false, suggest = () => {};
  const kept = new Map();                                          // lists you paged through: Back returns to all of it
  let { tab, open } = place, resume = place.at;                                                 // open: { game: id } or { store: id } over a tab
  const asked = open, back = place.back, f = place.f, shop = place.shop;
  const say = (t, bad) => {
    clearTimeout(quiet);
    msg.textContent = t || '';
    msg.classList.toggle('err', !!bad);
    if (t && !bad) quiet = setTimeout(() => { msg.textContent = ''; }, 7000);
  };
  const look = (q) => api(`/api/steam/look?${q}`);
  async function act(what, id) {
    try {
      say((await api('/api/steam', { method: 'POST', csrf: true, body: { do: what, id } })).message);
      return true;
    } catch (e) { say(e.message, true); return false; }
  }
  const games = () => [...data.games, ...all.games.filter((g) => !data.games.some((x) => x.id === g.id))];
  const more = (id) => all.more[id] || { tags: [], done: 0, total: 0, cover: '' };
  const isOn = (g) => data.playing && data.playing.id === g.id;
  const wait = () => el('p', 'stm-msg', 'Loading…');
  const oops = (e, again) => { const box = el('div', 'stm-row'); box.append(el('p', 'stm-msg err', e.message), btn('Try again', 'btn btn-sm', again)); return box; };

  // ── getting around ──
  const TABS = [['library', 'Library'], ['store', 'Store'], ['shots', 'Screenshots']];
  for (const [id, name] of TABS) {
    const b = btn(name, 'hx-tab', () => { back.length = 0; tab = id; open = null; show(); });
    b.dataset.id = id;
    b.setAttribute('role', 'tab');
    tabs.append(b);
  }
  tools.append(btn('Friends', 'btn', () => act('friends')), btn('Downloads', 'btn', () => act('downloads')), btn('Big Picture', 'btn', () => act('bigpicture')));
  function go(next) {
    back.push({ tab, open, at: scroll.scrollTop });
    open = next;
    show();
  }
  function goBack() {
    const b = back.pop() || { tab, open: null, at: 0 };
    ({ tab, open } = b);
    resume = b.at;
    show();
    settle();
  }
  function show() {
    seq += 1;
    Object.assign(place, { tab, open });
    history.replaceState(null, '', `#/steam/${where()}`);
    for (const b of tabs.children) { b.classList.toggle('on', b.dataset.id === tab); b.setAttribute('aria-selected', String(b.dataset.id === tab)); }
    scroll.scrollTop = 0;
    if (open?.game) return gamePage(open.game);
    if (open?.store) return storePage(open.store);
    return { library: libraryTab, store: storeTab, shots: shotsTab }[tab]();
  }
  /* Back where you were in the list, once it is long enough to scroll there; your own scroll wins. */
  function settle() {
    if (!resume) return;
    scroll.scrollTop = resume;
    if (Math.abs(scroll.scrollTop - resume) < 4) resume = 0;
  }
  scroll.addEventListener('wheel', () => { resume = 0; }, { passive: true });
  const backRow = () => { const r = el('div', 'stm-row'); r.append(btn('Back', 'btn btn-sm', goBack)); return r; };
  const onKey = (e) => {
    if (e.key === 'Escape' && open && !document.querySelector('dialog[open]') && !/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) goBack();
  };
  document.addEventListener('keydown', onKey);

  // ── pieces ──
  function cover(g, box) {
    const i = pic(`/api/steam/art/${g.id}`);
    i.addEventListener('error', () => {                           // not in Steam's cache: the store's picture, else the name
      const other = more(g.id).cover;
      if (other && i.src !== other) i.src = other; else i.remove();
    });
    box.append(i);
  }
  function playButton(g, cls = 'btn btn-primary') {
    if (isOn(g)) { const b = btn('Running', cls, () => {}); b.disabled = true; return b; }
    if (!g.ready && !g.drive) return btn('Install', cls, () => act('install', g.id));
    return btn(g.progress ? `Downloading ${g.progress}%` : g.update ? 'Update and play' : 'Play', cls, () => { say(`Starting ${g.name}…`); act('play', g.id); });
  }
  function hero(g, line, buttons) {
    const box = el('section', 'stm-hero'), into = el('div', 'in'), bg = pic(`/api/steam/art/${g.id}?kind=hero`, 'bg'), logo = pic(`/api/steam/art/${g.id}?kind=logo`, 'logo', g.name), row = el('div', 'stm-row');
    bg.loading = logo.loading = 'eager';
    bg.addEventListener('error', () => { if (!bg.src.includes('header')) bg.src = `/api/steam/art/${g.id}?kind=header`; else bg.remove(); });
    logo.addEventListener('error', () => logo.replaceWith(el('h2', '', g.name)));
    row.append(...buttons);
    into.append(logo, el('p', '', line), row);
    box.append(bg, into);
    return box;
  }
  function price(g) {
    const p = el('span', 'stm-price');
    if (g.was) p.append(el('s', '', g.was));
    p.append(g.price || (g.soon ? 'Coming soon' : 'No price yet'));
    if (g.off) p.append(el('i', '', `-${g.off}%`));
    return p;
  }
  function shopCard(g) {
    const b = btn('', 'stm-item', () => go({ store: g.id })), d = el('div');
    b.append(g.image ? pic(g.image) : el('div', 'none'));
    d.append(el('b', '', g.name), price(g));
    if (g.players) d.append(el('p', '', `${g.players.toLocaleString()} at today’s busiest`));
    else if (g.soon) d.append(el('p', '', g.date ? `Coming ${day(g.date)}` : 'Coming soon'));
    else if (g.off && g.ends) d.append(el('p', '', `Sale ends ${day(g.ends)}`));
    else if (place.shelf === 'new_releases' && g.date) d.append(el('p', '', `Out ${day(g.date)}`));
    if (g.drop) d.append(el('p', '', `${g.drop} cheaper than when you added it`));
    const mine = games().find((x) => x.id === g.id);
    if (mine) d.append(el('p', '', mine.drive ? 'Installed' : 'You’ve played it'));
    b.append(d);
    return b;
  }
  function part(title, ...inside) {
    const s = el('section', 'stm-part');
    s.append(el('h3', '', title), ...inside);
    return s;
  }
  function newsRow(n) {
    const a = el('article', `stm-news${n.image ? '' : ' bare'}`), d = el('div'), t = el('a', '', n.title);
    if (n.image) { const i = pic(n.image); i.addEventListener('error', () => { i.remove(); a.classList.add('bare'); }); a.append(i); }
    if (n.url) { t.href = n.url; t.target = '_blank'; t.rel = 'noopener noreferrer'; }
    d.append(t, el('p', '', `${day(n.at)}. ${n.text}`));
    a.append(d);
    return a;
  }

  // One viewer for screenshots and trailers.
  const view = el('dialog', 'stm-view');
  view.setAttribute('aria-label', 'Picture');
  page.append(view);
  view.addEventListener('close', () => view.replaceChildren());
  view.addEventListener('click', (e) => { if (e.target === view) view.close(); });
  function openView(list, at) {
    const draw = () => {
      const x = list[at], row = el('div', 'stm-row');
      let big;
      if (x.hls) {
        big = el('video');
        big.controls = big.autoplay = true;
        big.poster = x.small;
        big.src = x.hls;
        big.addEventListener('error', () => { row.prepend(el('span', '', 'This browser can’t play the trailer.'), btn('Watch in Steam', 'btn', () => { view.close(); act('store', x.app); })); });
      } else big = pic(x.full, '', x.name || 'Screenshot');
      const step = (n) => { at = (at + n + list.length) % list.length; draw(); };
      if (list.length > 1) row.append(btn('Previous', 'btn', () => step(-1)));
      row.append(el('span', '', `${x.name ? `${x.name}, ` : ''}${at + 1} of ${list.length}`));
      if (list.length > 1) row.append(btn('Next', 'btn', () => step(1)));
      row.append(btn('Close', 'btn', () => view.close()));
      view.replaceChildren(big, row);
      view.onkeydown = (e) => { if (list.length > 1 && !x.hls && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) step(e.key === 'ArrowLeft' ? -1 : 1); };
    };
    draw();
    if (!view.open) view.showModal();
  }
  function shotGrid(list, big) {
    const g = el('div', `stm-shots${big ? ' big' : ''}`);
    g.append(...list.map((x, n) => {
      const b = btn('', x.hls || x.film ? 'film' : '', () => (x.film ? act('store', x.film) : openView(list.filter((y) => !y.film), list.slice(0, n).filter((y) => !y.film).length)));
      b.setAttribute('aria-label', x.film ? `${x.name}: watch it in Steam` : x.hls ? `Play ${x.name}` : `Open screenshot ${n + 1}`);
      b.append(pic(x.small));
      return b;
    }));
    return g;
  }
  const myShot = (x) => ({ small: `/api/steam/shot/${x.app}/${x.file}?small=1`, full: `/api/steam/shot/${x.app}/${x.file}`, name: day(x.at) });

  // ── the library ──
  let grid, count, first;
  function shown() {
    const t = f.text.trim().toLowerCase();
    const list = games().filter((g) => (!t || g.name.toLowerCase().includes(t)) && (!f.tag || more(g.id).tags.includes(f.tag))
      && (f.show === 'all' || (f.show === 'here' && g.drive) || (f.show === 'away' && !g.drive) || (f.show === 'update' && (g.update || g.progress != null))));
    const part = (g) => (more(g.id).total ? more(g.id).done / more(g.id).total : -1);
    const by = { last: (a, b) => (b.last || 0) - (a.last || 0), name: (a, b) => a.name.localeCompare(b.name), hours: (a, b) => b.hours - a.hours, gb: (a, b) => b.gb - a.gb, done: (a, b) => part(b) - part(a) };
    return list.sort(by[f.sort]);
  }
  function drawGrid() {
    if (!grid?.isConnected) return;
    const list = shown();
    count.textContent = `${list.length} ${list.length === 1 ? 'game' : 'games'}`;
    grid.replaceChildren(...list.map((g) => {
      const m = more(g.id), box = el('div', `stm-game${g.drive ? '' : ' away'}`), c = btn(g.name, 'stm-cover', () => go({ game: g.id }));
      c.setAttribute('aria-label', g.name);
      cover(g, c);
      const note = isOn(g) ? 'Running' : g.progress ? `Downloading ${g.progress}%` : g.update ? 'Update waiting' : '';
      if (note) c.append(el('em', '', note));
      box.append(c);
      if (g.drive && !isOn(g)) {
        const p = btn('', 'stm-go', () => { say(`Starting ${g.name}…`); act('play', g.id); });
        p.innerHTML = PLAY;
        p.setAttribute('aria-label', `Play ${g.name}`);
        p.title = 'Play';
        box.append(p);
      }
      const name = el('b', '', g.name);
      name.title = g.name;
      box.append(name, el('small', '', f.sort === 'gb' && g.gb ? `${g.gb} GB` : f.sort === 'last' ? ago(g.last) : f.sort === 'done' && m.total ? `${m.done} of ${m.total} achievements` : hours(g.hours)));
      if (m.total) { const bar = el('div', 'stm-bar'), i = el('i'); i.style.width = `${(100 * m.done) / m.total}%`; bar.append(i); bar.title = `${m.done} of ${m.total} achievements`; box.append(bar); }
      return box;
    }));
    if (!list.length) grid.replaceChildren(el('p', 'stm-msg', games().length ? 'No games match. Clear the search or pick another filter.' : 'No Steam games found on this PC.'));
  }
  function drawFirst() {
    if (!first?.isConnected) return;
    const g = games().find(isOn) || data.games[0];
    if (!g) { first.replaceChildren(); return; }
    const m = more(g.id), bits = [isOn(g) ? 'Running now' : g.last ? `Last played ${ago(g.last).toLowerCase()}` : 'Ready to play', hours(g.hours)];
    if (m.total) bits.push(`${m.done} of ${m.total} achievements`);
    first.replaceChildren(hero(g, bits.join(', '), [playButton(g), btn('Open game page', 'btn', () => go({ game: g.id }))]));
  }
  function libraryTab() {
    const mine = seq, bar = el('div', 'stm-row'), q = el('input', 'stm-field stm-search'), newsBox = el('section', 'stm-part');
    const pick = (label, opts, value, set) => {
      const s = el('select', 'stm-field');
      s.setAttribute('aria-label', label);
      s.append(...opts.map(([v, t]) => { const o = el('option', '', t); o.value = v; return o; }));
      s.value = value;
      s.addEventListener('change', () => { set(s.value); drawGrid(); });
      return s;
    };
    q.type = 'search';
    q.placeholder = 'Search your games';
    q.value = f.text;
    q.setAttribute('aria-label', 'Search your games');
    q.addEventListener('input', () => { f.text = q.value; drawGrid(); });
    const tags = {};
    for (const g of games()) for (const t of more(g.id).tags) tags[t] = (tags[t] || 0) + 1;
    const top12 = Object.entries(tags).sort((a, b) => b[1] - a[1]).slice(0, 24).map(([t]) => t).sort();
    if (f.tag && !top12.includes(f.tag)) f.tag = '';
    grid = el('div', 'stm-grid');
    count = el('p', 'stm-dim push');
    first = el('div');
    bar.append(q, pick('Which games', [['all', 'All games'], ['here', 'Installed'], ['away', 'Not installed'], ['update', 'Updates']], f.show, (v) => { f.show = v; }),
      pick('Sort by', [['last', 'Last played'], ['name', 'Name'], ['hours', 'Most played'], ['done', 'Achievements'], ['gb', 'Size']], f.sort, (v) => { f.sort = v; }),
      pick('Kind of game', [['', 'Any kind'], ...top12.map((t) => [t, t])], f.tag, (v) => { f.tag = v; }),
      btn('Pick one for me', 'btn', () => {
        const list = shown();
        if (list.length) go({ game: list[Math.floor(Math.random() * list.length)].id });
      }), count);
    const lib = el('section', 'stm-part');
    lib.append(bar, grid);
    if (data.drives.length) lib.append(el('p', 'stm-dim', data.drives.map((d) => `${d.drive} ${Math.round(d.games)} GB of games, ${Math.round(d.free)} GB free`).join('. ')));
    root.replaceChildren(first, newsBox, lib);
    drawFirst();
    drawGrid();
    const news = () => {
      if (mine !== seq || !feed?.length) return;
      const shelf = el('div', 'stm-shelf');
      shelf.append(...feed.map((n) => {
        const a = el('a', 'stm-item'), d = el('div');
        a.href = n.url || '#/steam';
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        const i = pic(n.image || `/api/steam/art/${n.app}?kind=header`);
        i.addEventListener('error', () => { const alt = `/api/steam/art/${n.app}?kind=header`; if (!i.src.endsWith(alt)) i.src = alt; else i.replaceWith(el('div', 'none')); });
        d.append(el('b', '', n.title), el('p', '', `${n.game}, ${day(n.at)}`));
        a.append(i, d);
        return a;
      }));
      newsBox.replaceChildren(el('h3', '', 'What’s new in your games'), shelf);
    };
    if (feed) news(); else look('list=feed').then((r) => { feed = r.items; news(); }).catch(() => {});
  }

  // ── one of your games ──
  async function gamePage(id) {
    const mine = seq, g = games().find((x) => x.id === id);
    if (!g) return goBack();
    const m = more(id), menu = el('details', 'stm-more'), sum = el('summary', 'btn', 'More'), list = el('div', 'stm-menu');
    const item = (t, fn) => list.append(btn(t, 'stm-mi', () => { menu.open = false; fn(); }));
    item('Store page', () => go({ store: id }));
    item('Community page', () => act('community', id));
    item('Guides', () => act('guides', id));
    if (g.drive) { item('Check the game files', () => act('verify', id)); item('Uninstall', () => act('uninstall', id)); }
    menu.append(sum, list);
    const top1 = hero(g, isOn(g) ? 'Running now' : g.progress ? `Downloading, ${g.progress}% done` : g.update ? 'An update is waiting' : g.drive ? 'Ready to play' : 'Not installed', [playButton(g), menu]);
    if (id === 1449850) {
      const review = el('a', 'btn', 'Open Future Sight');
      review.href = '#/masterduel';
      top1.querySelector('.stm-row').append(review);
    }
    top1.classList.add('menu');
    const stats = el('dl', 'stm-stats');
    for (const [k, v] of [['Last played', ago(g.last)], ['Play time', hours(g.hours)], ['Last two weeks', g.recent ? hours(g.recent) : 'None'], ...(m.total ? [['Achievements', `${m.done} of ${m.total}`]] : []), ...(g.gb ? [['On disk', `${g.gb} GB`]] : [])]) {
      const d = el('div');
      d.append(el('dt', '', k), el('dd', '', v));
      stats.append(d);
    }
    const cols = el('div', 'stm-cols'), left = el('div'), right = el('div'), newsBox = part('News', wait()), achBox = part('Achievements', wait()), shotBox = el('div');
    left.append(newsBox, shotBox);
    right.append(achBox);
    cols.append(left, right);
    root.replaceChildren(backRow(), top1, stats, cols);
    const news = async () => {
      try {
        const { items } = await look(`news=${id}`);
        if (mine === seq) newsBox.replaceChildren(el('h3', '', 'News'), ...(items.length ? items.map(newsRow) : [el('p', 'stm-msg', 'No news for this game.')]));
      } catch (e) { if (mine === seq) newsBox.replaceChildren(el('h3', '', 'News'), oops(e, news)); }
    };
    const own = async () => {
      try {
        const { achievements: a, shots } = await look(`game=${id}`);
        if (mine !== seq) return;
        if (shots.length) shotBox.replaceChildren(part('Your screenshots', shotGrid(shots.map(myShot))));
        if (!a.total) { achBox.replaceChildren(el('h3', '', 'Achievements'), el('p', 'stm-msg', 'None for this game, or Steam hasn’t saved them on this PC yet.')); return; }
        const bar = el('div', 'stm-bar'), i = el('i'), rows = el('div', 'stm-part');
        i.style.width = `${(100 * a.done) / a.total}%`;
        bar.append(i);
        const line = (x) => {
          const r = el('div', `stm-ach${x.done ? '' : ' no'}`), d = el('div');
          r.append(x.icon ? pic(x.icon) : el('span', 'none', '?'));
          d.append(el('b', '', x.name), el('p', '', [x.text, x.at ? `Got it ${day(x.at)}.` : '', x.share != null ? `${x.share}% of players have it.` : ''].filter(Boolean).join(' ')));
          r.append(d);
          return r;
        };
        const got = a.items.filter((x) => x.done), todo = a.items.filter((x) => !x.done);
        const draw = (full) => {
          const out = [];
          if (todo.length) out.push(el('p', 'stm-dim', 'Still to get, most common first'), ...todo.slice(0, full ? undefined : 5).map(line));
          if (got.length) out.push(el('p', 'stm-dim', 'You have'), ...got.slice(0, full ? undefined : 5).map(line));
          if (!full && a.total > out.filter((x) => x.tagName === 'DIV').length) { const r = el('div', 'stm-row'); r.append(btn(`Show all ${a.total}`, 'btn btn-sm', () => draw(true))); out.push(r); }
          rows.replaceChildren(...out);
        };
        draw(false);
        achBox.replaceChildren(el('h3', '', 'Achievements'), el('p', 'stm-dim', a.done === a.total ? `All ${a.total}. You finished it.` : `${a.done} of ${a.total}, ${Math.round((100 * a.done) / a.total)}%`), bar, rows);
      } catch (e) { if (mine === seq) achBox.replaceChildren(el('h3', '', 'Achievements'), oops(e, own)); }
    };
    news();
    own();
  }

  // ── the store ──
  let query = place.query;
  const cost = (g) => (g.price === 'Free' ? 0 : g.cents);
  const fits = (g) => (!shop.off || g.off >= shop.off) && (!shop.mine || !games().some((x) => x.id === g.id));
  const narrow = (g) => fits(g) && (shop.cents === '' || (cost(g) != null && cost(g) <= (shop.cents === 'free' ? 0 : Number(shop.cents)))) && (!shop.tag || (g.tags || []).includes(shop.tag));
  const filtered = () => shop.off || shop.cents !== '' || shop.tag || shop.mine;
  const own = (g) => { const m = games().find((x) => x.id === g.id); return m ? (m.drive ? 'Installed' : 'You’ve played it') : ''; };
  const chips = (l) => { const t = el('div', 'stm-tags'); t.append(...l.map((x) => el('span', '', x))); return t; };
  const rated = (g) => (g.rated ? `${g.rated.label}, ${g.rated.percent}% of ${g.rated.count.toLocaleString()} reviews` : '');
  /* The kind of game you've put the most time in that says something about your taste. Worked out here; only its name is looked up. */
  function favourite() {
    const sum = new Map();
    for (const g of games()) for (const t of more(g.id).tags || []) if (!BROAD.has(t)) sum.set(t, (sum.get(t) || 0) + Math.sqrt(g.hours || 0));
    const [best] = [...sum].sort((a, b) => b[1] - a[1]);
    return best && best[1] > 1 ? best[0] : '';
  }
  async function storeTab() {
    const mine = seq, find = el('form', 'stm-row'), q = el('input', 'stm-field stm-search'), box = el('div', 'stm');
    q.type = 'search';
    q.placeholder = 'Search the Steam store';
    q.value = query;
    q.setAttribute('aria-label', 'Search the Steam store');
    find.append(q, el('button', 'btn', 'Search'), btn('Open the store in Steam', 'btn push', () => act('storefront')));
    find.addEventListener('submit', (e) => { e.preventDefault(); query = place.query = q.value.trim(); fill(); });
    q.addEventListener('input', () => { if (!q.value && query) { query = place.query = ''; fill(); } });
    const parts = el('div', 'hx-tabs'), bar = el('div', 'stm-row');
    parts.setAttribute('role', 'group');
    parts.setAttribute('aria-label', 'Part of the store');
    const mark = () => {
      history.replaceState(null, '', `#/steam/${where()}`);
      for (const b of parts.children) { b.classList.toggle('on', b.dataset.id === place.shelf); b.setAttribute('aria-pressed', String(b.dataset.id === place.shelf)); }
    };
    /* Another part of the store, with a category or without. */
    function to(shelf, tag = '') {
      Object.assign(place, { shelf, query: '' });
      Object.assign(shop, { off: 0, cents: '', tag, mine: false });
      query = q.value = '';
      scroll.scrollTop = 0;
      mark();
      fill();
    }
    parts.append(...SHELVES.map(([k, name]) => { const b = btn(name, 'hx-tab', () => to(k)); b.dataset.id = k; return b; }));
    mark();
    root.replaceChildren(find, parts, bar, box);

    // the front page
    function row(title, items, all, note) {
      const s = el('section', 'stm-part'), head = el('div', 'stm-head'), lane = el('div', 'stm-shelf'), end = el('div', 'push');
      lane.append(...items.map(shopCard));
      if (all) end.append(btn('See all', 'stm-link', all));
      end.append(arrows(lane, title));
      if (all) end.firstChild.setAttribute('aria-label', `See all: ${title}`);
      head.append(el('h3', '', title), ...(note ? [el('p', 'stm-dim', note)] : []), end);
      s.append(head, lane);
      return s;
    }
    function four(g, press) {
      const f = el('div', 'stm-four');
      f.append(...g.shots.map((src, n) => {
        const i = pic(src), b = press ? btn('', 'stm-shot', () => press(src, true)) : el('div');
        if (press) { b.setAttribute('aria-label', `Screenshot ${n + 1} of ${g.name}`); b.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse') press(src); }); }
        b.append(i);
        return b;
      }));
      if (press) f.addEventListener('pointerleave', () => press(''));
      return f;
    }
    function featured(items) {
      const s = el('section', 'stm-part'), head = el('div', 'stm-head'), show = el('div', 'stm-show'), dots = el('div', 'stm-dots'), nav = el('div', 'hs-arrows push');
      let at = Math.min(place.slide || 0, items.length - 1);
      const step = (way) => { at = (at + way + items.length) % items.length; draw(); };
      nav.append(...[-1, 1].map((way) => {
        const b = btn('', 'stm-step', () => step(way));
        b.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${way < 0 ? 'M15 5l-7 7 7 7' : 'M9 5l7 7-7 7'}"/></svg>`;
        b.setAttribute('aria-label', way < 0 ? 'Previous featured game' : 'Next featured game');
        return b;
      }));
      dots.append(...items.map((g, n) => { const b = btn('', 'stm-dot', () => { at = n; draw(); }); b.setAttribute('aria-label', `Featured: ${g.name}`); return b; }));
      function draw() {
        place.slide = at;
        const g = items[at], big = btn('', 'stm-show-big', () => go({ store: g.id })), side = el('div', 'stm-show-side'), img = pic(g.big || g.image);
        img.loading = 'eager';
        big.setAttribute('aria-label', `Open ${g.name}`);
        big.append(img);
        const line = [own(g), g.soon ? (g.date ? `Coming ${day(g.date)}` : 'Coming soon') : rated(g)].filter(Boolean).join('. ');
        let held = '';
        side.append(el('h4', '', g.name), four(g, (src, keep) => { if (keep) held = held === src ? '' : src; img.src = src || held || g.big || g.image; }), chips((g.tags || []).slice(0, 4)), ...(line ? [el('p', 'stm-dim', line)] : []), price(g));
        show.replaceChildren(big, side);
        [...dots.children].forEach((b, n) => { b.classList.toggle('on', n === at); b.setAttribute('aria-current', String(n === at)); });
      }
      s.setAttribute('aria-label', 'Featured games');
      head.append(el('h3', '', 'Featured and best selling'), nav);
      s.append(head, show, dots);
      draw();
      return s;
    }
    function kinds(all) {
      const s = el('div', 'stm-kinds'), used = new Set();
      s.append(...KINDS.map((k) => {
        const b = btn('', 'stm-kind', () => to('top_sellers', k)), g = all.find((x) => x.shots.length && !used.has(x.id) && (x.tags || []).slice(0, 3).includes(k)) || all.find((x) => x.shots.length && !used.has(x.id) && (x.tags || []).includes(k))
          || all.find((x) => x.shots.length && !used.has(x.id));
        if (g) { used.add(g.id); b.append(pic(g.shots[0])); }
        b.append(k);
        return b;
      }));
      return part('Browse by category', s);
    }
    function lists(l) {
      const have = [['new_releases', 'New and popular'], ['top_sellers', 'Best sellers'], ['coming_soon', 'Coming soon'], ['cheap', 'Under $10']].filter(([k]) => l[k]?.length);
      const s = el('section', 'stm-part'), head = el('div', 'stm-head'), pick = el('div', 'hx-tabs'), body = el('div', 'stm-list'), rows = el('div', 'stm-rows'), peek = el('div', 'stm-peek'), end = el('div', 'push');
      if (!have.length) return s;
      let on = have.some(([k]) => k === place.list) ? place.list : have[0][0];
      const glance = (g, b) => {
        for (const x of rows.children) x.classList.toggle('on', x === b);
        peek.replaceChildren(el('h4', '', g.name), ...(rated(g) ? [el('p', 'stm-dim', rated(g))] : []), ...(g.short ? [el('p', 'stm-dim', g.short)] : []), chips((g.tags || []).slice(0, 5)), four(g));
      };
      function draw() {
        place.list = on;
        for (const b of pick.children) { b.classList.toggle('on', b.dataset.id === on); b.setAttribute('aria-pressed', String(b.dataset.id === on)); }
        rows.replaceChildren(...l[on].slice(0, 10).map((g) => {
          const b = btn('', 'stm-line', () => go({ store: g.id })), d = el('div');
          d.append(el('b', '', g.name), el('small', '', [own(g), on === 'coming_soon' && g.date ? `Coming ${day(g.date)}` : '', (g.tags || []).slice(0, 4).join(', ')].filter(Boolean).join('. ')));
          b.append(g.image ? pic(g.image) : el('div', 'none'), d, price(g));
          b.addEventListener('pointerenter', () => glance(g, b));
          b.addEventListener('focus', () => glance(g, b));
          return b;
        }));
        glance(l[on][0], rows.firstChild);
      }
      pick.setAttribute('role', 'group');
      pick.setAttribute('aria-label', 'Store lists');
      pick.append(...have.map(([k, name]) => { const b = btn(name, 'hx-tab', () => { on = k; draw(); }); b.dataset.id = k; return b; }));
      end.append(btn('See all', 'stm-link', () => to(on)));
      head.append(pick, end);
      peek.setAttribute('aria-hidden', 'true');                  // the same facts are on the game's page
      body.append(rows, peek);
      s.append(head, body);
      draw();
      return s;
    }
    function drawFront(d) {
      const l = d.lists, all = [...new Map([...Object.values(l).flat(), ...d.featured].map((g) => [g.id, g])).values()], like = el('div');
      box.replaceChildren(...(d.featured.length ? [featured(d.featured)] : []),
        ...(watched?.length ? [row('Your price watch', watched, () => to('watching'))] : []),
        ...(l.specials?.length ? [row('Special offers', l.specials, () => to('specials'))] : []), like, kinds(all), lists(l), el('p', 'stm-dim', 'US prices, in US dollars. You buy in Steam.'));
      like.hidden = true;
      settle();
      suggest = () => {                                          // again when the games you removed are known too
        const tag = favourite();
        if (!tag || mine !== seq || !like.isConnected) return;
        look(`browse=top_sellers&tag=${encodeURIComponent(tag)}`).then(({ items }) => {
          const fresh = items.filter((g) => !own(g));
          if (mine === seq && like.isConnected && fresh.length > 2) like.replaceWith(row(`Because you play: ${tag}`, fresh, () => to('top_sellers', tag)));
        }).catch(() => {});                                      // the page is whole without it
      };
      if (knownAll) suggest();
    }

    // one list, page by page
    let turn = 0;
    function pages(make, title) {
      const grid = el('div', 'stm-shop'), foot = el('div', 'stm-more-row'), count = el('p', 'stm-dim'), me = ++turn, key = make();
      const old = kept.get(key), seen = old && Date.now() - old.at < 600000 ? old.seen : new Map(), live = () => mine === seq && me === turn;
      let next = seen.size ? old.next : 0;
      const many = (n) => { count.textContent = n ? `${n.toLocaleString()} in the store` : ''; };
      const again = btn('Show more', 'btn', () => load());
      const draw = () => {
        const list = [...seen.values()].filter(query ? () => true : fits);
        const have = new Set([...grid.children].map((x) => x.dataset.id));
        if (list.length < have.size) grid.replaceChildren();
        for (const g of list) if (![...grid.children].some((x) => x.dataset.id === String(g.id))) { const c = shopCard(g); c.dataset.id = g.id; grid.append(c); }
        foot.replaceChildren(...(next ? [again] : []));
        return list.length;
      };
      async function load() {
        const from = next, focus = document.activeElement === again, before = grid.children.length;
        again.disabled = true;
        again.textContent = 'Loading…';
        try {
          for (let n = 0, was = draw(); n < 3; n += 1) {          // a strict discount can leave a page empty: look a little further
            const d = await look(`${make()}&start=${next}`);
            if (!live()) return;
            for (const g of d.items) seen.set(g.id, g);
            next = d.next;
            kept.set(key, { seen, next, total: d.total, at: Date.now() });
            many(d.total);
            if (draw() > was || !next) break;
          }
          if (!grid.children.length) box.replaceChildren(part(title, nothing()), foot);
          else if (!grid.isConnected || !from) show();
          if (focus) grid.children[before]?.focus({ preventScroll: true });
        } catch (e) {
          if (!live()) return;
          if (from) say(e.message, true); else box.replaceChildren(oops(e, fill));
        }
        again.disabled = false;
        again.textContent = 'Show more';
      }
      function show() {
        const s = el('section', 'stm-part'), head = el('div', 'stm-head');
        head.append(el('h3', '', title), count);
        s.append(head, grid);
        box.replaceChildren(s, foot);
        settle();
      }
      if (seen.size && draw()) { many(old.total); show(); return; }
      box.replaceChildren(wait());
      load();
    }
    function nothing() {
      const r = el('div', 'stm-row');
      r.append(el('p', 'stm-msg', query ? 'Nothing on Steam matches that. Try fewer words.' : filtered() ? 'Nothing here fits those filters.' : 'Steam lists nothing here right now.'));
      if (!query && filtered()) r.append(btn('Clear the filters', 'btn btn-sm', () => to(place.shelf)));
      return r;
    }
    function filters() {
      const pick = (label, opts, value, set) => {
        const s = el('select', 'stm-field');
        s.setAttribute('aria-label', label);
        s.append(...opts.map(([v, t]) => { const o = el('option', '', t); o.value = v; return o; }));
        s.value = value;
        s.addEventListener('change', () => { set(s.value); mark(); fill(true); });
        return s;
      };
      const tick = el('label', 'stm-tick'), box1 = el('input'), names = [...new Set([...KINDS, ...(shop.tag ? [shop.tag] : [])])].sort();
      box1.type = 'checkbox';
      box1.checked = shop.mine;
      box1.addEventListener('change', () => { shop.mine = box1.checked; fill(true); });
      tick.append(box1, 'Hide games I’ve played or installed');
      bar.replaceChildren(pick('Category', [['', 'Any category'], ...names.map((t) => [t, t])], shop.tag, (v) => { shop.tag = v; }),
        ...(place.shelf === 'cheap' ? [] : [pick('Price', [['', 'Any price'], ['free', 'Free'], ['1000', 'Up to $10'], ['2000', 'Up to $20'], ['4000', 'Up to $40']], shop.cents, (v) => { shop.cents = v; })]),
        pick('Discount', [['0', 'Any discount'], ['25', '25% off or more'], ['50', '50% off or more'], ['75', '75% off or more']], String(shop.off), (v) => { shop.off = Number(v); }),
        tick, el('p', 'stm-dim push', 'US prices, in US dollars'));
    }
    async function fill(keepBar) {
      const text = query, shelf = place.shelf, me = ++turn, still = () => mine === seq && me === turn;
      bar.hidden = !!text || !shelf;
      if (text) return pages(() => `browse=find&term=${encodeURIComponent(text)}`, `Results for “${text}”`);
      const name = SHELVES.find(([k]) => k === shelf)?.[1];
      if (shelf && !keepBar) filters();
      if (shelf && shelf !== 'played' && shelf !== 'watching') return pages(() => `browse=${shelf}&tag=${encodeURIComponent(shop.tag)}&cap=${shop.cents}`, shop.tag ? `${name}: ${shop.tag}` : name);
      box.replaceChildren(wait());
      try {
        const saved = look('list=watching').then((r) => r.items).catch(() => watched || []);
        if (!shelf) front = front && Date.now() - front.at < 600000 ? front : { ...(await look('list=front')), at: Date.now() };
        if (shelf === 'played') shelves = shelves || (await look('list=shelves')).items;
        watched = await saved;
        if (!still()) return;
        if (!shelf) return drawFront(front);
        const items = shelf === 'watching' ? watched : shelves.find((x) => x.key === shelf)?.items || [], shown = items.filter(narrow), g = el('div', 'stm-shop');
        g.append(...shown.map(shopCard));
        box.replaceChildren(part(name, shown.length ? g : shelf === 'watching' && !items.length ? el('p', 'stm-msg', 'You’re not watching any prices. Open a game and press Watch the price.') : nothing()));
        settle();
      } catch (e) { if (still()) box.replaceChildren(oops(e, fill)); }
    }
    fill();
  }
  async function storePage(id) {
    const mine = seq;
    root.replaceChildren(backRow(), wait());
    try {
      const [d, w] = await Promise.all([look(`page=${id}`), watched || look('list=watching').then((r) => r.items).catch(() => [])]);
      if (mine !== seq) return;
      watched = w;
      const own = games().find((x) => x.id === id), box = el('section', 'stm-hero'), into = el('div', 'in'), row = el('div', 'stm-row');
      if (d.back || d.image) box.append(pic(d.back || d.image, 'bg'));
      into.append(el('h2', '', d.name), el('p', '', d.short));
      if (own) { row.append(playButton(own), btn('Your game page', 'btn', () => go({ game: id }))); into.append(row); }
      box.append(into);
      const hls = document.createElement('video').canPlayType('application/vnd.apple.mpegurl');
      const media = [...d.movies.map((x) => (hls ? { small: x.image, hls: x.hls, name: x.name, app: id } : { small: x.image, film: id, name: x.name })), ...d.shots];
      const cols = el('div', 'stm-cols'), left = el('div'), right = el('div'), about = el('p', 'stm-text cut', d.about);
      if (media.length) left.append(part('Trailers and screenshots', shotGrid(media)));
      if (d.about) {
        const all1 = btn('Read all', 'btn btn-sm', () => { about.classList.remove('cut'); all1.remove(); }), r = el('div', 'stm-row');
        r.append(all1);
        left.append(part('About this game', about, r));
        requestAnimationFrame(() => { if (about.scrollHeight <= about.clientHeight + 4) { about.classList.remove('cut'); all1.remove(); } });
      }
      const buy = el('div', 'stm-buy'), acts = el('div', 'stm-row'), eye = btn('', 'btn', async () => {
        const on = watched.some((x) => x.id === id);
        eye.disabled = true;
        if (await act(on ? 'unwatch' : 'watch', id)) watched = on ? watched.filter((x) => x.id !== id) : [...watched, { id }];
        eye.disabled = false;
        label();
      });
      const label = () => { const on = watched.some((x) => x.id === id); eye.textContent = on ? 'Stop watching' : 'Watch the price'; };
      label();
      acts.append(btn(own ? 'See it in Steam' : 'Buy in Steam', 'btn btn-primary', () => act('store', id)));
      if (d.price !== 'Free' && !own?.drive) acts.append(eye);
      if (d.price === 'Free' && !own) acts.firstChild.textContent = 'Get it in Steam';
      buy.append(d.price ? price(d) : el('span', 'stm-price', d.soon ? 'Coming soon' : 'No price here'), acts);
      const facts = el('dl', 'stm-stats');
      for (const [k, v] of [['Reviews', d.reviews && `${d.reviews.label}, ${d.reviews.percent}% of ${d.reviews.count.toLocaleString()}`], ['Playing now', d.players != null && d.players.toLocaleString()], ['Critics', d.score && `${d.score} of 100`],
        [d.soon ? 'Coming' : 'Released', d.date], ['Made by', d.by], ['Published by', d.from !== d.by && d.from]]) {
        if (!v) continue;
        const x = el('div');
        x.append(el('dt', '', k), el('dd', '', v));
        facts.append(x);
      }
      right.append(buy, facts);
      if (d.tags.length || d.genres.length) right.append(part('Kind of game', chips(d.tags.length ? d.tags : d.genres)));
      if (d.features.length) right.append(part('Features', chips(d.features)));
      const need = d.needs.recommended || d.needs.minimum;
      if (need) right.append(part('What your PC needs', el('p', 'stm-text', d.needs.recommended && d.needs.minimum ? `${d.needs.minimum}\n\n${d.needs.recommended}` : need)));
      cols.append(left, right);
      root.replaceChildren(backRow(), box, cols);
    } catch (e) { if (mine === seq) root.replaceChildren(backRow(), oops(e, () => storePage(id))); }
  }

  // ── your screenshots ──
  async function shotsTab() {
    const mine = seq;
    root.replaceChildren(wait());
    try {
      const { items } = await look('list=shots');
      if (mine !== seq) return;
      const by = new Map();
      for (const x of items) by.set(x.app, [...(by.get(x.app) || []), x]);
      root.replaceChildren(...[...by].map(([app, l]) => part(`${games().find((g) => g.id === app)?.name || 'Another game'} (${l.length})`, shotGrid(l.map(myShot), true))));
      if (!items.length) root.replaceChildren(el('p', 'stm-msg', 'No screenshots yet. Press F12 in a Steam game to take one.'));
    } catch (e) { if (mine === seq) root.replaceChildren(oops(e, shotsTab)); }
  }

  // ── what's running and downloading, every few seconds ──
  async function load() {
    const d = await api('/api/steam');
    if (gone) return false;
    if (!d.found) { top.remove(); tools.remove(); root.replaceChildren(el('p', 'stm-msg', 'Steam isn’t installed on this PC, or Steam is turned off in Lumi.')); return false; }
    const key = JSON.stringify(d);
    data = d;
    if (key !== drawn) { drawn = key; if (tab === 'library' && !open) { drawFirst(); drawGrid(); } }
    return true;
  }
  async function tick() {
    if (gone) return;
    if (document.visibilityState === 'visible') { try { await load(); } catch { /* next time */ } }
    if (!gone) timer = setTimeout(tick, 6000);
  }
  setTeardown(() => { place.at = scroll.scrollTop || resume; gone = true; seq += 1; clearTimeout(timer); clearTimeout(quiet); document.removeEventListener('keydown', onKey); });

  root.append(wait());
  try { if (!(await load())) return; } catch (e) { root.replaceChildren(el('p', 'stm-msg err', e.message)); return; }
  show();
  settle();
  timer = setTimeout(tick, 6000);
  try { all = (await look('list=all')).items; } catch { /* the installed games still show */ }
  knownAll = true;
  if (gone) return;
  suggest();
  if (tab === 'library' && open === (open && asked)) { resume = resume || scroll.scrollTop; show(); settle(); }
}
