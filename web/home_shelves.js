/* Home's media (this PC only): "Watch", one short list over who you follow on YouTube and Twitch, channels you
 * add without signing in (modules/home_channels.py, modules/follows.py) and Holodex (the activity snapshot), and
 * Steam's deals, new releases, your price watch and your games (modules/steam.py). A video or stream opens on its
 * site's page (web/watch_browse.js), which shares this file's cards and sign-in panel. Everything from outside is
 * written with textContent. */

import { kept, lists, player, setKept, watch } from './media_player.js';
import { subs } from './subtitles.js';
import { appOn } from './optional_apps.js';
import { openSteam } from './steam_page.js';

const CSS = `
.hs-pic { position:relative; display:grid; place-items:center; width:100%; aspect-ratio:16/9; padding:10px; border:0; border-radius:10px; overflow:hidden; background:var(--bg-hover); color:var(--text); font:inherit; font-size:14px; font-weight:600; cursor:pointer; }
.hs-pic img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }
.hs-pic:hover img { filter:brightness(1.12); }
.hs-pic:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
.hs-name { margin:0; font-size:14px; font-weight:600; line-height:1.35; color:var(--text); display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; overflow-wrap:anywhere; }
.hs-sub { margin:0; font-size:13px; line-height:1.45; color:var(--text-dim); overflow-wrap:anywhere; } .hs-sub.err { color:var(--error-text, #e5534b); } .hs-sub:empty { display:none; }
.hs-sub i { font-style:normal; } .hs-sub b { font-weight:650; color:color-mix(in srgb, #EF4444 60%, var(--text)); }
.hs-tabs { display:flex; flex-wrap:wrap; gap:4px; }
.hs-tabs button { min-height:34px; padding:0 12px; border:0; border-radius:var(--shape-btn, 8px); background:none; color:var(--text-dim); font:inherit; font-size:13.5px; font-weight:600; cursor:pointer; }
.hs-tabs button:hover { background:var(--bg-hover); color:var(--text); }
.hs-tabs button[aria-pressed=true] { background:var(--accent-bg); color:var(--text); box-shadow:inset 0 -2px 0 var(--accent); }
.hs-tabs button:focus-visible { outline:2px solid var(--accent); outline-offset:1px; }
.hs-pic em { position:absolute; right:6px; bottom:6px; padding:1px 6px; border-radius:5px; background:rgba(5,7,12,.86); color:#fff; font-size:12px; font-style:normal; font-variant-numeric:tabular-nums; }
.hs-media { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:18px 16px; } .hs-media:empty { display:none; }
.hs-side { display:grid; grid-template-columns:minmax(0, 1fr) auto; align-items:center; gap:12px; min-width:0; }
.hs-arrows { display:flex; gap:6px; } .hs-arrows[hidden] { display:none; }
.hs-arrows button { display:grid; place-items:center; width:36px; height:36px; padding:0; border:1px solid var(--border); border-radius:999px; background:var(--bg-elev); color:var(--text); cursor:pointer; }
.hs-arrows button:hover:not(:disabled) { background:var(--bg-hover); } .hs-arrows button:disabled { opacity:.38; cursor:default; } .hs-arrows button:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
.hs-arrows svg { width:18px; height:18px; fill:none; stroke:currentColor; stroke-width:2; stroke-linecap:round; stroke-linejoin:round; }
.hs-side > .hs-tabs { flex-wrap:nowrap; overflow-x:auto; scrollbar-width:none; } .hs-side > .hs-tabs button { flex:none; }
.hs-rail { display:grid; gap:10px; min-width:0; } .hs-rail[hidden] { display:none; }
.hs-rail-head { display:flex; align-items:center; gap:8px 12px; min-height:36px; } .hs-rail-head h2 { margin:0; font-size:17px; font-weight:650; color:var(--text); } .hs-rail-head .hs-arrows { margin-left:auto; }
.hs-later { display:flex; align-items:center; justify-content:space-between; gap:12px; min-height:36px; } .hs-later[hidden] { display:none; } .hs-later h2 { margin:0; font-weight:650; color:var(--text); } .home-tile :is(.hs-later, .hs-rail-head) h2 { font-size:14.5px; }
.hs-lane { display:grid; grid-auto-flow:column; grid-auto-columns:var(--col, 236px); justify-content:start; gap:16px; margin:0 -4px; padding:4px 4px 10px; overflow-x:auto; overscroll-behavior-x:contain; scroll-snap-type:x proximity; scroll-padding-inline:4px; scrollbar-width:thin; scrollbar-color:var(--border) transparent; }
.hs-lane .hs-item { scroll-snap-align:start; } .hs-lane .hs-name { -webkit-line-clamp:1; }
.hs-ghost .hs-pic { cursor:default; } .hs-ghost .hs-line1 { width:80%; height:14px; border-radius:6px; background:var(--bg-hover); }
.hs-item .hs-acts { display:flex; flex-wrap:wrap; align-items:center; gap:2px 14px; }
.hs-item { --font-sans:Roboto, Arial, sans-serif; display:grid; align-content:start; gap:9px; min-width:0; }        /* as on the Watch pages */
.hs-item .home-link, .hs-game .home-link { padding:0; }
.hs-item > div { display:grid; align-content:start; justify-items:start; gap:3px; min-width:0; }
.hs-watch { min-height:32px; margin-top:3px; }
.hs-notes { display:grid; gap:6px; } .hs-notes:empty { display:none; }
.hs-notes > div { display:flex; flex-wrap:wrap; align-items:center; gap:6px 12px; }
.hs-foot { display:flex; flex-wrap:wrap; gap:8px; } .hs-foot:empty { display:none; }
.hs-games { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:18px 16px; } .hs-games:empty { display:none; }
.hs-game { display:grid; align-content:start; gap:9px; min-width:0; }
.hs-game .hs-pic { aspect-ratio:460/215; }

.hs-game > div { display:grid; align-content:start; justify-items:start; gap:3px; min-width:0; }
.hs-price { display:flex; flex-wrap:wrap; align-items:baseline; gap:2px 9px; margin:0; font-size:15px; font-weight:650; color:var(--text); }
.hs-price s { font-size:13px; font-weight:400; color:var(--text-dim); } .hs-price b { font-weight:700; color:color-mix(in srgb, #D99A2B 45%, var(--text)); }
.hs-panel { display:grid; gap:12px; } .hs-panel:not(:has(> .hs-edit:not([hidden]), > .hs-sub:not(:empty))) { display:none; }
.hs-panel h3 { margin:0; font-size:15px; }
.hs-edit { display:grid; gap:10px; } .hs-edit[hidden] { display:none; }
.hs-edit form, .hs-chips { display:flex; flex-wrap:wrap; gap:8px; }
.hs-edit input:not([type=checkbox]) { flex:1 1 220px; max-width:380px; min-width:0; min-height:38px; box-sizing:border-box; padding:8px 12px; border:1px solid var(--border); border-radius:var(--shape-input, 10px); background:var(--bg-elev); color:var(--text); font:inherit; font-size:14px; }
.hs-chip { display:inline-flex; align-items:center; gap:4px; padding:0 4px 0 12px; border:1px solid var(--border); border-radius:999px; font-size:13.5px; color:var(--text); }
.hs-chip button { min-width:32px; min-height:32px; border:0; border-radius:999px; background:none; color:var(--text-dim); font:inherit; font-size:16px; cursor:pointer; } .hs-chip button:hover { color:var(--text); background:var(--bg-hover); }
.hs-edit { padding:14px 16px; border:1px solid var(--border); border-radius:var(--shape-card, 14px); background:var(--bg-elev); }
.hs-edit input:not([type=checkbox]) { background:var(--bg-inset, var(--bg)); }
.hs-acct { display:grid; gap:10px; } .hs-line { display:flex; flex-wrap:wrap; align-items:center; gap:8px 12px; }
.hs-tell { display:flex; align-items:center; gap:9px; font-size:14px; color:var(--text); cursor:pointer; } .hs-tell[hidden] { display:none; }
.hs-edit .hs-tell input { flex:none; width:18px; height:18px; min-height:0; margin:0; padding:0; accent-color:var(--accent); }
.hs-code { padding:5px 14px; border-radius:8px; background:var(--accent-bg); color:var(--text); font-size:20px; font-weight:700; letter-spacing:.08em; user-select:all; }
.hs-steps { margin:0; padding-left:20px; font-size:14px; line-height:1.6; color:var(--text-dim); } .hs-steps a { color:var(--accent); }
.hs-all summary { cursor:pointer; font-size:14px; color:var(--text-dim); } .hs-all .hs-chips { margin-top:10px; max-height:220px; overflow-y:auto; } .hs-chip.plain { padding:4px 12px; }
@media (max-width:760px) {
  .hs-media, .hs-games { grid-template-columns:minmax(0, 1fr); gap:14px; }
  .hs-media .hs-item { grid-template-columns:42% minmax(0, 1fr); align-items:start; gap:12px; }
  .hs-lane { grid-auto-columns:min(72%, 260px); gap:12px; } .hs-arrows button { width:44px; height:44px; }
  .hs-game { grid-template-columns:42% minmax(0, 1fr); gap:12px; }
  .hs-chip button, .hs-edit input:not([type=checkbox]), .hs-tabs button, .hs-watch, .hs-line .btn { min-height:44px; }
}
`;

export const SITE = {
  youtube: { name: 'YouTube', hint: 'Channel link or @name' },
  twitch: { name: 'Twitch', hint: 'Channel link or name' },
  holodex: { name: 'Holodex' },
};
export const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
export const btn = (label, cls, onClick) => {
  const b = el('button', cls, label);
  b.type = 'button';
  b.addEventListener('click', onClick);
  return b;
};
export function when(iso) {
  const s = (Date.now() - Date.parse(iso)) / 1000;
  if (!(s >= 0)) return '';
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return s < 86400 * 14 ? `${Math.round(s / 86400)} d ago` : new Date(iso).toLocaleDateString();
}
export function picture(src, fallback) {
  const i = el('img');
  i.alt = ''; i.loading = 'lazy'; i.referrerPolicy = 'no-referrer'; i.src = src;
  i.addEventListener('error', () => { if (fallback && !i.src.endsWith(fallback)) i.src = fallback; else i.remove(); });
  return i;
}
const ID = /^[0-9A-Za-z_-]{6,20}$/;                       // a Holodex row can also be a stream somewhere else
export function needCss() {
  if (document.getElementById('hs-style')) return;
  const s = el('style');
  s.id = 'hs-style';
  s.textContent = CSS;
  document.head.append(s);
}
/* A repeating look at the server, only while the tab is visible. */
export function clock() {
  const timers = [];
  return { every: (ms, fn) => timers.push(setInterval(() => { if (document.visibilityState === 'visible') fn(); }, ms)), stop: () => timers.forEach(clearInterval) };
}

/** A saved choice on this browser, and how to save it. */
function choice(key, all, first) {
  let v = null;
  try { v = localStorage.getItem(key); } catch { /* no storage */ }
  return [all.includes(v) ? v : first, (x) => { try { localStorage.setItem(key, x); } catch { /* fine */ } }];
}
export const say = (text, cls, ...more) => { const d = el('div'); d.append(el('p', `hs-sub ${cls || ''}`, text), ...more); return d; };
export function tabBar(label, tabs, pick) {
  const box = el('div', 'hs-tabs');
  box.setAttribute('role', 'group');
  box.setAttribute('aria-label', label);
  box.append(...tabs.map(([id, text]) => { const b = btn(text, '', () => pick(id)); b.dataset.tab = id; return b; }));
  box.mark = (id) => { for (const b of box.children) b.setAttribute('aria-pressed', String(b.dataset.tab === id)); };
  return box;
}

/* Arrows for something that scrolls sideways; they hide when it all fits. Touch, a trackpad and Tab work as usual. */
const ARROW = { '-1': 'M14.5 5.5L8 12l6.5 6.5', 1: 'M9.5 5.5L16 12l-6.5 6.5' };
export function arrows(lane, what) {
  const box = el('div', 'hs-arrows'), calm = matchMedia('(prefers-reduced-motion: reduce)');
  const [prev, next] = [-1, 1].map((way) => {
    const b = btn('', '', () => lane.scrollBy({ left: way * Math.max(200, lane.clientWidth * 0.8), behavior: calm.matches ? 'auto' : 'smooth' }));
    const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    s.setAttribute('viewBox', '0 0 24 24');
    s.setAttribute('aria-hidden', 'true');
    p.setAttribute('d', ARROW[way]);
    s.append(p);
    b.append(s);
    b.setAttribute('aria-label', `${way < 0 ? 'Back' : 'More'}: ${what}`);
    return b;
  });
  const fit = () => {
    const room = lane.scrollWidth - lane.clientWidth;
    box.hidden = room < 4;
    prev.disabled = lane.scrollLeft < 4;
    next.disabled = lane.scrollLeft > room - 4;
  };
  box.append(prev, next);
  box.hidden = true;
  lane.addEventListener('scroll', fit, { passive: true });
  new ResizeObserver(fit).observe(lane);
  box.fit = fit;
  return box;
}
/** A row of buttons that scrolls sideways instead of wrapping. */
export function sideways(bar, what) {
  const box = el('div', 'hs-side');
  box.append(bar, arrows(bar, what));
  return box;
}
/** Everyone you follow who is live, in one row. `draw(rows, card)` keeps your place and your focus. */
export function liveRail(fits = (w) => Math.max(1, Math.floor((w + 16) / 252))) {     // fits: how many cards the grid below has in a row, so both line up
  const box = el('section', 'hs-rail'), head = el('div', 'hs-rail-head'), name = el('h2', '', 'Live now'), count = el('span', 'hs-sub'), lane = el('div', 'hs-lane'), moves = arrows(lane, 'live streams');
  let drawn = '';
  box.setAttribute('aria-label', 'Who you follow, live now');
  head.append(name, count, moves);
  box.append(head, lane);
  box.hidden = true;
  new ResizeObserver(() => {
    const w = lane.clientWidth - 8, n = fits(w);
    if (w > 0) lane.style.setProperty('--col', `${(w - 16 * (n - 1)) / n}px`);
    moves.fit();
  }).observe(lane);
  return {
    box,
    draw(rows, card, extra = '', title = 'Live now') {
      box.hidden = !rows.length;
      name.textContent = title;
      const key = JSON.stringify([rows, extra]);
      if (key === drawn || lane.matches(':active')) return;      // never swap a card out from under a press
      drawn = key;
      const at = lane.contains(document.activeElement) ? document.activeElement.dataset.k : '', x = lane.scrollLeft;
      count.textContent = String(rows.length);
      lane.replaceChildren(...rows.map(card));
      lane.scrollLeft = x;
      if (at) [...lane.querySelectorAll('[data-k]')].find((n) => n.dataset.k === at)?.focus({ preventScroll: true });
      moves.fit();
    },
  };
}

/* ── Steam ── `card` is Home's { head, body }. Prices are the US store's; buying is done in Steam. */
const SHELF = { deals: 'specials', new: 'new_releases' };
export function priceLine(g) {
  const p = el('p', 'hs-price');
  if (g.off) p.append(el('b', '', `-${g.off}%`));
  p.append(g.price || (g.soon ? 'Coming soon' : 'No price yet'));
  if (g.was) { const s = el('s', '', g.was); s.setAttribute('aria-label', `Usually ${g.was}`); p.append(s); }
  return p;
}
export function mountSteam(card, { api, navigate }) {
  needCss();
  const TABS = [['library', 'Library'], ['deals', 'Deals'], ['new', 'New releases'], ['watching', 'Price watch']];
  let [tab, saveTab] = choice('lumi-home-steam', TABS.map(([id]) => id), 'deals');
  const row = el('div', 'hs-games'), note = el('div', 'hs-notes'), t = clock(), got = {}, bad = {}, busy = {};
  let gone = false, drawn = '', said = '', wrong = false, games = null;
  note.setAttribute('role', 'status');
  const tabs = tabBar('Steam section', TABS, (id) => { tab = id; saveTab(id); said = ''; draw(); load(); });
  card.head.append(tabs, btn('Open store', 'home-link', () => { openSteam(tab === 'library' ? { tab: 'library' } : { shelf: SHELF[tab] || '' }); navigate('steam'); }));
  card.body.append(row, note);
  const go = (to) => { openSteam(to); navigate('steam'); };
  const message = (text, isBad) => { said = text; wrong = !!isBad; draw(); };
  async function act(what, id, b) {
    if (b) b.disabled = true;
    try { message((await api('/api/steam', { method: 'POST', csrf: true, body: { do: what, id } })).message); }
    catch (e) { message(e.message, true); }
    if (b) b.disabled = false;
  }
  function tile(g, src, open, ...under) {
    const c = el('article', 'hs-game'), p = btn(g.name, 'hs-pic', open), d = el('div'), name = el('p', 'hs-name', g.name);
    p.setAttribute('aria-label', `Details: ${g.name}`);
    p.dataset.k = `g${g.id}`;
    if (src) p.append(picture(src));
    name.title = g.name;
    d.append(name, ...under.filter(Boolean));
    c.append(p, d);
    return c;
  }
  const playing = (g) => !!got.library?.playing && got.library.playing.id === g.id;
  function ownGame(g) {
    const on = playing(g), b = btn(on ? 'Running' : g.progress ? `${g.progress}% done` : g.update ? 'Update' : 'Play', 'btn btn-sm hs-watch', () => { said = `Starting ${g.name}…`; act('play', g.id, b); });
    b.disabled = on;
    b.setAttribute('aria-label', `${b.textContent}: ${g.name}`);
    return tile(g, `/api/steam/art/${g.id}?kind=header`, () => go({ game: g.id }), b);
  }
  function shopGame(g) {
    const have = games && games.get(g.id), eye = (got.watching || []).some((x) => x.id === g.id), acts = el('div', 'hs-acts');
    const date = g.date ? new Date(g.date * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' }) : '';
    const about = g.drop ? `${g.drop} cheaper than when you added it` : tab === 'deals' && g.ends ? `Ends ${new Date(g.ends * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' })}` : tab === 'new' && date ? `Out ${date}` : '';
    if (g.price !== 'Free') acts.append(btn(eye ? 'Stop watching' : 'Watch price', 'home-link', async (e) => { await act(eye ? 'unwatch' : 'watch', g.id, e.currentTarget); await load('watching', true); }));
    acts.lastChild?.setAttribute('aria-label', `${eye ? 'Stop watching' : 'Watch'} the price of ${g.name}`);
    return tile(g, g.image, () => go({ store: g.id }), priceLine(g), el('p', 'hs-sub', [about, have || ''].filter(Boolean).join(' · ')), acts);
  }
  const ghost = () => { const c = el('div', 'hs-game hs-ghost'); c.append(el('div', 'hs-pic'), el('div', 'hs-line1')); c.setAttribute('aria-hidden', 'true'); return c; };
  function rows() {
    if (tab === 'library') return got.library ? [...got.library.games].sort((a, b) => playing(b) - playing(a)).slice(0, 3) : null;
    if (tab === 'watching') return got.watching ? got.watching.slice(0, 3) : null;
    return got.shelves ? (got.shelves.find((s) => s.key === SHELF[tab])?.items || []).slice(0, 3) : null;
  }
  const EMPTY = { library: 'No games installed yet. The store and your full library are one click away.', deals: 'Steam lists no deals right now.', new: 'Steam lists no new releases right now.',
    watching: 'You’re not watching any prices. Press Watch price on a game and it shows up here with what it costs today.' };
  function draw() {
    if (gone) return;
    const list = rows(), from = SOURCE[tab], key = JSON.stringify([tab, list, said, bad[from], got.library?.playing, (got.watching || []).map((x) => x.id), games && games.size]);
    if (key === drawn) return;
    drawn = key;
    tabs.mark(tab);
    const at = row.contains(document.activeElement) ? document.activeElement.dataset.k : '';
    row.replaceChildren(...(list ? list.map(tab === 'library' ? ownGame : shopGame) : bad[from] ? [] : [ghost(), ghost(), ghost()]));
    if (at) [...row.querySelectorAll('[data-k]')].find((n) => n.dataset.k === at)?.focus();
    const out = [];
    if (said) out.push(say(said, wrong ? 'err' : ''));
    if (bad[from]) out.push(say(list ? `${bad[from]} Showing what Steam said before.` : bad[from], 'err', btn('Try again', 'btn btn-sm', () => load(from, true))));
    else if (list && !list.length) out.push(say(tab === 'library' && !got.library.found ? 'Steam isn’t installed on this PC.' : EMPTY[tab]));
    else if (list && tab !== 'library') out.push(say('US store prices, in US dollars. You buy in Steam.'));
    note.replaceChildren(...out);
  }
  const SOURCE = { library: 'library', deals: 'shelves', new: 'shelves', watching: 'watching' };
  const URLS = { library: '/api/steam', shelves: '/api/steam/look?list=shelves', watching: '/api/steam/look?list=watching' };
  async function load(what = SOURCE[tab], again = false) {
    if (busy[what] || (got[what] && !again)) return;
    busy[what] = true;
    try {
      const d = await api(URLS[what]);
      got[what] = what === 'library' ? d : d.items;
      bad[what] = '';
      if (what === 'library') games = new Map([...(games || []), ...d.games.map((g) => [g.id, 'Installed'])]);
    } catch (e) { bad[what] = e.message; }
    busy[what] = false;
    draw();
  }
  draw();
  load(); load('library'); load('watching');
  api('/api/steam/look?list=all').then((d) => { games = new Map([...d.items.games.map((g) => [g.id, 'You’ve played it']), ...(games || [])]); draw(); }).catch(() => {});
  t.every(15000, () => load('library', true));
  t.every(900000, () => { load('shelves', true); load('watching', true); });
  return () => { gone = true; t.stop(); };
}

/* ── who you follow ── sign-ins, alerts and channels added by hand. onTake(answer) runs with each answer. */
export function channelPanel({ api, navigate, sites, onTake, onOpen = () => {} }) {
  needCss();
  const box = el('div', 'hs-panel'), parts = {}, t = clock();
  let gone = false, last = null, hurry = 0;                       // hurry: a sign-in is open in another tab, look often
  for (const site of sites) {
    const edit = el('div', 'hs-edit'), acct = el('div', 'hs-acct'), form = el('form'), chips = el('div', 'hs-chips');
    const input = el('input'), send = el('button', 'btn', 'Add'), said = el('p', 'hs-sub err'), tell = el('label', 'hs-tell'), tick = el('input');
    input.placeholder = SITE[site].hint;
    input.maxLength = 300;
    input.setAttribute('aria-label', `Add a ${SITE[site].name} channel: ${SITE[site].hint}`);
    send.type = 'submit';
    said.setAttribute('role', 'status');
    tick.type = 'checkbox';
    tick.addEventListener('change', () => change({ do: 'alerts', on: tick.checked }, said, tick));
    tell.append(tick, 'Alert me when someone I follow goes live (YouTube and Twitch)');
    form.append(input, send);
    edit.append(el('h3', '', SITE[site].name), acct, tell, el('p', 'hs-sub', 'Channels you add without signing in'), form, chips);
    edit.hidden = true;
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!input.value.trim() || send.disabled) return;
      if (await change({ do: 'add', site, channel: input.value }, said, send)) input.value = '';
      input.focus();
    });
    box.append(edit, said);
    parts[site] = { edit, acct, chips, said, box: tick, tell, drawn: '' };
  }
  const post = (body) => api('/api/home/channels', { method: 'POST', csrf: true, body });
  async function change(body, said, b) {
    if (b) b.disabled = true;
    said.textContent = '';
    try { onTake(await post(body)); return true; }
    catch (e) { said.textContent = e.message; return false; }
    finally { if (b) b.disabled = false; }
  }
  const open = (p) => { p.edit.hidden = false; onOpen(); };

  /* YouTube: Google's page, in your own Firefox when it's there, else a new tab here. Twitch: a code to enter on twitch.tv. Lumi never sees a password. */
  async function signIn(site, b) {
    const p = parts[site], x = last && last.accounts[site];
    p.said.textContent = '';
    if (x && !x.ready) { open(p); p.acct.querySelector('input, button')?.focus(); return; }
    if (b) b.disabled = true;
    try {
      const r = await post({ do: 'sign_in', site });
      if (site === 'youtube' && r.opened) p.said.textContent = 'Google’s sign-in is open in Firefox. Finish there.';
      else if (site === 'youtube') {
        if (!/^https:\/\/accounts\.google\.com\//.test(r.url)) throw new Error('Google’s sign-in page didn’t open.');
        const tabTo = window.open('about:blank', '_blank');
        if (!tabTo) throw new Error('Your browser blocked the sign-in tab. Allow pop-ups for Lumi and try again.');
        tabTo.opener = null;
        tabTo.location.replace(r.url);
      } else open(p);
      hurry = Date.now() + 1800000;
      onTake(null);
    } catch (e) { p.said.textContent = e.message; }
    if (b) b.disabled = false;
  }

  function account(site, x) {
    const p = parts[site], name = SITE[site].name, box = p.acct;
    box.replaceChildren();
    if (x.connected) {
      const row = el('div', 'hs-line');
      row.append(el('p', 'hs-name', `Signed in${x.name ? ` as ${x.name}` : ''}`), el('p', 'hs-sub', `Following ${x.following.length} channel${x.following.length === 1 ? '' : 's'}`),
        btn('Refresh', 'btn btn-sm', (e) => change({ do: 'sync', site }, p.said, e.currentTarget)),
        btn('Sign out', 'btn btn-sm', (e) => change({ do: 'sign_out', site }, p.said, e.currentTarget)));
      box.append(row);
      if (x.following.length) {
        const all = el('details', 'hs-all'), list = el('div', 'hs-chips');
        list.append(...x.following.map((c) => el('span', 'hs-chip plain', c.name)));
        all.append(el('summary', '', 'Who you follow'), list);
        box.append(all);
      }
      return;
    }
    if (x.code) {
      const row = el('div', 'hs-line'), a = el('a', 'btn btn-sm btn-primary', 'Open Twitch');
      a.href = /^https:\/\/www\.twitch\.tv\//.test(x.url) ? x.url : 'https://www.twitch.tv/activate';
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      row.append(el('p', 'hs-name', 'Enter this code on Twitch:'), el('code', 'hs-code', x.code), a);
      box.append(row, el('p', 'hs-sub', 'Waiting for you to finish there…'));
    } else if (site === 'twitch' && !x.ready) {
      const steps = el('ol', 'hs-steps'), link = el('a', '', 'dev.twitch.tv/console/apps'), one = el('li', '', 'Open '), f = el('form'), i = el('input'), save = el('button', 'btn btn-primary', 'Save');
      link.href = 'https://dev.twitch.tv/console/apps/create';
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      one.append(link, ' and register an application (Twitch asks for two-factor sign-in first).');
      steps.append(one, el('li', '', 'Any name, redirect URL http://localhost, category Other, Client Type Public.'), el('li', '', 'Copy its Client ID here. No secret is needed.'));
      i.placeholder = 'Client ID';
      i.maxLength = 60;
      i.autocomplete = 'off';
      i.setAttribute('aria-label', 'Twitch Client ID');
      save.type = 'submit';
      f.append(i, save);
      f.addEventListener('submit', async (e) => { e.preventDefault(); if (await change({ do: 'client', site, channel: i.value }, p.said, save)) signIn(site); });
      box.append(el('p', 'hs-name', 'Set up Twitch once'), steps, f);
    } else if (site === 'youtube' && !x.ready) {
      const go = btn('Open Connections', 'btn btn-sm', () => navigate('integrations'));
      box.append(el('p', 'hs-sub', 'Add your Google client file on Connections first; YouTube uses the same one as Calendar and Gmail.'), go);
    } else {
      const go = btn(`Sign in to ${name}`, 'btn btn-sm btn-primary', () => signIn(site, go));
      box.append(el('p', 'hs-sub', `Sign in to see everyone you follow on ${name}. Lumi can only read the list.`), go);
    }
  }

  t.every(4000, () => { if (!gone && Date.now() < hurry) onTake(null); });
  return {
    box, signIn,
    isOpen: () => sites.some((s) => !parts[s].edit.hidden),
    show(which) { for (const s of sites) parts[s].edit.hidden = !which.includes(s); },
    take(d) {
      last = d;
      for (const site of sites) {
        const p = parts[site], x = d[site], who = d.accounts[site], key = JSON.stringify([x.channels, who, d.alerts]);
        p.box.checked = d.alerts;
        if (key === p.drawn) continue;                         // keep what you're typing
        p.drawn = key;
        p.tell.hidden = !who.connected;
        account(site, who);
        p.chips.replaceChildren(...x.channels.map((c) => {
          const chip = el('span', 'hs-chip', c.name), rm = btn('×', '', () => change({ do: 'remove', site, channel: c.id }, p.said, rm));
          rm.setAttribute('aria-label', `Remove ${c.name}`);
          chip.append(rm);
          return chip;
        }));
      }
      if (sites.every((x) => !d.accounts[x].code && d.accounts[x].connected)) hurry = 0;
    },
    stop() { gone = true; t.stop(); },
  };
}

/* ── one shape for everything you can watch ── */
export const liveShot = (id) => `https://static-cdn.jtvnw.net/previews-ttv/live_user_${id}-440x248.jpg?t=${Math.floor(Date.now() / 180000)}`;
const watching = (n) => (n ? `${n.toLocaleString()} watching` : '');
export const ytRow = (r) => ({ kind: 'yt', site: 'youtube', id: r.id, key: `v:${r.id}`, title: r.title, who: r.channel, cid: r.cid ? `youtube:${r.cid}` : '', viewers: r.viewers || 0, live: !!r.live, soon: !!r.soon,
  secs: r.live || r.soon ? 0 : r.secs || 0, at: r.live ? watching(r.viewers) : r.soon ? startsAt(Date.parse(r.at)) : when(r.at || ''), img: `https://i.ytimg.com/vi/${r.id}/mqdefault.jpg`, embed: r.embed !== false });
export const twRow = (s) => ({ kind: 'tw', site: 'twitch', id: s.id, key: `t:${s.id}`, title: s.title || `${s.name} is live`, who: s.name, cid: `twitch:${s.id}`, viewers: s.viewers || 0, live: true, soon: false, secs: 0,
  at: [s.game, watching(s.viewers), s.since ? `for ${ran(s.since)}` : ''].filter(Boolean).join(' · '), game: s.game || '', gid: s.gid || '', tags: s.tags || [], img: liveShot(s.id), embed: true });
function ran(iso) { const m = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60000)); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`; }
function startsAt(ms) { return ms > 0 ? `starts ${new Date(ms).toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' })}` : 'upcoming'; }
export function clockTime(s) { const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = String(Math.floor(s % 60)).padStart(2, '0'); return h ? `${h}:${String(m).padStart(2, '0')}:${x}` : `${m}:${x}`; }

/** A row as a card. `more` goes under the text; `site: false` leaves the site's name out (its own page). */
export function mediaCard(r, { onPlay, site = true, more = [] }) {
  const c = el('article', 'hs-item'), text = el('div'), p = btn('', 'hs-pic', () => onPlay(r)), out = r.embed === false;
  p.dataset.k = r.key;
  p.setAttribute('aria-label', `${out ? `Open on ${SITE[r.site === 'twitch' ? 'twitch' : 'youtube'].name}` : r.live ? 'Watch live' : r.soon ? 'Open' : 'Watch'}: ${r.title}`);
  if (r.img) p.append(picture(r.img, r.kind === 'yt' ? `https://i.ytimg.com/vi/${r.id}/hqdefault.jpg` : ''));
  if (r.secs) p.append(el('em', '', clockTime(r.secs)));
  const name = el('p', 'hs-name', r.title), sub = el('p', 'hs-sub');
  name.title = r.title;
  // Whose it is, then the details: one line on Home, two on the Watch pages (watch_browse.js), like the sites' own.
  const about = el('span'), rest = [site && SITE[r.site].name, r.at, r.hint, out && 'opens on YouTube'].filter(Boolean).join(' · ');
  if (r.live) about.append(el('b', '', 'Live'), rest ? ' · ' : '');
  about.append(rest);
  if (r.who) sub.append(el('span', '', r.who));
  if (r.who && about.textContent) sub.append(el('i', '', ' · '));
  if (about.textContent) sub.append(about);
  text.append(name, sub, ...more);
  c.append(p, text);
  return c;
}
export const ghostCard = () => { const c = el('div', 'hs-item hs-ghost'), d = el('div'); c.setAttribute('aria-hidden', 'true'); d.append(el('div', 'hs-line1')); c.append(el('div', 'hs-pic'), d); return c; };

/** /api/home/channels as rows per site, live first and your pinned channels ahead; muted channels are left out. */
export function siteRows(d) {
  const { pins, mutes } = lists.get(), out = { youtube: [], twitch: [] };
  if (!d) return out;
  out.youtube = d.youtube.videos.map(ytRow);
  out.twitch = [...d.twitch.streams, ...d.twitch.channels.filter((c) => c.live)].map(twRow);
  for (const k of Object.keys(out)) out[k] = out[k].filter((r) => !mutes.includes(r.cid)).sort((a, b) => b.live - a.live || (a.live && b.live ? pins.includes(b.cid) - pins.includes(a.cid) : 0));
  return out;
}

/** Holodex's streams (modules/holodex.py) as rows, muted channels left out. `row` is what the subtitles page takes. */
export function holoRows(h) {
  const { mutes } = lists.get(), out = { live: [], upcoming: [] };
  for (const k of Object.keys(out)) {
    const live = k === 'live';
    out[k] = ((h && h[k]) || []).filter((r) => r && ID.test(r.id || '')).map((r) => {
      const topic = String(r.topic || '').replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
      return { ...ytRow({ ...r, cid: r.channel_id, live, soon: !live, at: '' }), site: 'holodex', row: r, topic,
        at: [topic, live ? watching(r.viewers) : startsAt(r.start * 1000), live && r.start ? `for ${ran(new Date(r.start * 1000).toISOString())}` : ''].filter(Boolean).join(' · ') };
    }).filter((r) => !mutes.includes(r.cid));
  }
  return out;
}
/** Everyone you follow who is live on any site: pinned first, then by viewers. A stream on both YouTube and Holodex shows
    once. Without favorites Holodex lists whole groups, and those are not people you follow. */
export function liveRows(d, h) {
  const by = siteRows(d), { pins } = lists.get(), seen = new Map();
  for (const r of [...by.youtube, ...by.twitch, ...(h && h.source !== 'orgs' ? holoRows(h).live : [])]) {
    if (!r.live) continue;
    const had = seen.get(r.key);
    if (had) seen.set(r.key, { ...had, row: r.row || had.row }); else seen.set(r.key, r);
  }
  return [...seen.values()].sort((a, b) => pins.includes(b.cid) - pins.includes(a.cid) || b.viewers - a.viewers);
}

/* ── For you ── a few videos at a time from the newest of your channels and of channels yours recommend (Discover's list).
   What Refresh passes over, or you play, doesn't come back until everything has had its turn. */
const PASSED = 'lumi-home-passed';
export function forYou(api, count = 3) {
  let own = null, near = [], set = [], at = 0, passed;
  try { passed = new Set(JSON.parse(localStorage.getItem(PASSED)) || []); } catch { passed = new Set(); }
  const pass = (rows) => {
    for (const r of rows) passed.add(r.id);
    passed = new Set([...passed].slice(-500));
    try { localStorage.setItem(PASSED, JSON.stringify([...passed])); } catch { /* fine */ }
  };
  const ok = (r) => !r.soon && !lists.get().mutes.includes(r.cid);
  function pick() {                                          // two of yours and one you don't follow yet, no channel twice
    const out = [], left = (l) => l.filter((r) => ok(r) && !passed.has(r.id) && !out.some((x) => x.id === r.id || (x.cid && x.cid === r.cid)));
    for (let n = 0; n < count * 2; n += 1) { const r = out.length < count && left((n % 5 === 2 || n % 5 === 4 ? near : own) || [])[0]; if (r) out.push(r); }
    return out;
  }
  async function read() {
    const [mine, others] = await Promise.allSettled([api('/api/home/channels?all=1'), api('/api/watch/look?site=youtube&what=suggested')]);
    if (others.status === 'fulfilled') near = others.value.videos.map((v) => ({ ...ytRow(v), hint: 'suggested' }));
    if (mine.status === 'rejected') throw mine.reason;
    own = siteRows(mine.value).youtube.filter((r) => !r.live);
    at = Date.now();
  }
  return {
    ready: () => !!own,
    rows: () => set.filter(ok),
    pass,
    async start() { await read(); set = pick(); },
    /** The next three. True when everything had its turn, so it starts over. */
    async next() {
      if (!own || Date.now() - at > 300000) await read();
      pass(set);
      let fresh = pick(), over = false;
      if (!fresh.length) { passed = new Set(); fresh = pick(); over = fresh.length > 0; }
      set = fresh;
      return over;
    },
  };
}

/* The Watch page's section Home asked for; read once, by watch_browse.js. */
let wanted = '';
export const wantedTab = () => { const t = wanted; wanted = ''; return t; };

/* ── Watch ── `onData` gets each answer of /api/home/channels (Home's notifications name the new ones). */
export function mountFeeds(card, { api, navigate, socket, onData }) {
  needCss();
  const SITES = appOn('videos') ? ['youtube', 'twitch'] : [], holo = appOn('holodex'), t = clock();
  const TABS = [['all', 'All'], ...SITES.map((s) => [s, SITE[s].name]), ...(holo ? [['holodex', 'Holodex']] : [])];
  let [tab, saveTab] = choice('lumi-home-watch', TABS.map(([id]) => id), 'all');
  let more = false, gone = false, last = null, failed = '', holodex, drawn = '', opened = false;   // opened: you want the channels panel
  const tabs = tabBar('Filter what to watch', TABS, (id) => { saveTab(id); filter(id); });
  const rail = liveRail(() => 3), later = el('div', 'hs-later'), laterName = el('h2'), media = el('div', 'hs-media'), notes = el('div', 'hs-notes'), foot = el('div', 'hs-foot');
  notes.setAttribute('role', 'status');
  const pool = SITES.length ? forYou(api) : null;
  let told = '', poolFailed = false;
  const again = btn('Refresh', 'btn btn-sm', async () => {
    if (again.getAttribute('aria-disabled')) return;         // not `disabled`: that would drop the keyboard's place
    again.setAttribute('aria-disabled', 'true');
    told = '';
    try { if (await pool.next()) told = 'You’ve been through everything new, so this starts over.'; poolFailed = false; }
    catch (e) { told = e.message; }
    again.removeAttribute('aria-disabled');
    draw();
  });
  again.setAttribute('aria-label', 'Refresh: show other videos for you');
  later.append(laterName, again);
  later.hidden = true;
  const mine = () => (tab === 'all' ? SITES : SITES.filter((s) => s === tab));
  const panel = channelPanel({ api, navigate, sites: SITES, onOpen: () => { opened = true; manage.setAttribute('aria-expanded', 'true'); }, onTake: (d) => (d ? take(d) : load()) });
  // Holodex's channels are set up on its own page: the button stays, so the tabs don't move under the pointer.
  const away = () => tab === 'holodex' || !SITES.length;
  const manage = btn('Channels', 'home-link', () => {
    if (away()) { wanted = 'favorites'; navigate('holodex'); return; }
    opened = !panel.isOpen();
    panel.show(opened ? mine() : []);
    manage.setAttribute('aria-expanded', String(opened));
  });
  const browse = btn('Browse', 'home-link', () => {
    navigate(tab === 'all' ? 'watch' : tab);
  });
  card.head.append(tabs, manage, browse);
  card.body.append(panel.box, rail.box, later, media, notes, foot);
  function filter(id) {
    if (!TABS.some(([x]) => x === id)) return;
    tab = id;
    more = false;
    tabs.mark(id);
    panel.show(opened ? mine() : []);
    manage.hidden = !SITES.length && !holo;
    if (away()) manage.removeAttribute('aria-expanded'); else manage.setAttribute('aria-expanded', String(opened));
    browse.setAttribute('aria-label', id === 'all' ? 'Browse everything to watch' : `Browse ${SITE[id].name}`);
    draw();
  }

  /* Live streams are the row on top; this is the rest: videos for you, or what Holodex has coming up. */
  const live = () => liveRows(SITES.length ? last : null, holo ? holodex : null).filter((r) => tab === 'all' || r.site === tab || (tab === 'holodex' && r.row));
  const rest = () => (tab === 'holodex' ? holoRows(holodex).upcoming : tab === 'twitch' || !pool ? [] : pool.ready() ? pool.rows() : poolFailed ? siteRows(last).youtube.filter((r) => !r.live) : []);
  function item(r) {
    const under = [];
    if (r.live && !subs.always()) under.push(btn('Watch with subtitles', 'btn btn-sm hs-watch', () => watch({ ...r, subs: true })));
    else if (!r.live && !r.soon && r.kind === 'yt') {
      const on = kept('saved', r), b = btn(on ? 'Saved' : 'Save for later', 'home-link', async () => { b.disabled = true; try { await setKept('save', r, !on); } catch (e) { failed = e.message; draw(); } b.disabled = false; });
      b.setAttribute('aria-pressed', String(on));
      b.setAttribute('aria-label', `${on ? 'Saved' : 'Save for later'}: ${r.title}`);
      under.push(b);
    }
    return mediaCard(r, { onPlay: (x) => { if (pool && x.kind === 'yt' && !x.live) pool.pass([x]); watch(x); }, site: tab === 'all', more: under });
  }
  function siteNotes(site, count) {
    if (!last) return failed ? [] : [say('Loading…')];
    const x = last[site], who = last.accounts[site], name = SITE[site].name, out = [];
    if (who.error) out.push(say(who.error, 'err'));
    if (!who.connected || who.error) {
      const none = !x.channels.length, b = btn(`Sign in to ${name}`, 'btn btn-sm', () => panel.signIn(site, b));
      if (none || who.error || tab === site) out.push(say(none ? `See who you follow on ${name}, or add channels under Channels.` : `Sign in to see everyone you follow on ${name}.`, '', b));
    }
    const some = x.channels.length || who.connected;
    const off = site === 'twitch' && tab === site ? x.channels.filter((c) => c.live === false).map((c) => c.name) : [];
    const line = [off.length ? `Offline: ${off.join(', ')}.` : '', x.quiet.length ? `${name} didn’t answer for ${x.quiet.join(', ')}.` : '',
      some && !count && !live().length && !who.error && tab === site ? (site === 'youtube' ? 'No new videos.' : 'Nobody you follow is live right now.') : ''].filter(Boolean).join(' ');
    if (line) out.push(say(line));
    return out;
  }
  function draw() {
    if (gone) return;
    const list = rest(), cap = 3, l = lists.get(), on = live();
    rail.draw(on, item, tab);
    const key = JSON.stringify([tab, more, list, on.length, failed, told, poolFailed, pool && pool.ready(), l.saved.length, holodex && [holodex.error, holodex.checked], last && [last.accounts, last.twitch.channels, last.twitch.quiet, last.youtube.channels.length, last.youtube.quiet]]);
    if (key === drawn) return;                               // nothing new: keep your place and your focus
    drawn = key;
    const at = card.body.contains(document.activeElement) ? document.activeElement.dataset.k : '';
    const wait = !last && !failed && SITES.length && tab !== 'holodex' && !list.length && !on.length;
    const yours = pool && ['all', 'youtube'].includes(tab), picking = yours && !pool.ready() && !poolFailed;
    media.replaceChildren(...(wait || picking ? [ghostCard(), ghostCard(), ghostCard()] : list.slice(0, more ? 24 : cap).map(item)));
    if (at) [...media.querySelectorAll('[data-k]')].find((n) => n.dataset.k === at)?.focus();
    later.hidden = !(picking || list.length || (yours && last?.youtube.videos.length));
    laterName.textContent = yours ? 'For you' : 'Coming up';
    again.hidden = !yours;
    const out = wait || picking ? [] : mine().flatMap((s) => siteNotes(s, list.length));
    if (failed && SITES.length && tab !== 'holodex') out.push(say(last ? `${failed} Showing the last answer.` : failed, 'err', btn('Try again', 'btn btn-sm', load)));
    if (tab === 'holodex') {
      if (!holodex) out.push(say('Holodex needs a free API key (HOLODEX_API_KEY in .env). It shows your favorite streamers here.'));
      else if (holodex.error) out.push(say(holodex.error, 'err'));
      else if (!list.length && !on.length) out.push(say('None of your favorites are live or scheduled.'));
    }
    if (yours && told) out.push(say(told));
    if (tab === 'all' && !list.length && !on.length && !out.length && !wait) out.push(say('Nothing new from your channels right now.'));
    notes.replaceChildren(...out);
    foot.replaceChildren(...(tab === 'holodex' && list.length > cap ? [btn(more ? 'Show fewer' : `Show ${Math.min(24, list.length) - cap} more`, 'btn btn-sm', () => { more = !more; draw(); foot.querySelector('button')?.focus(); })] : []));
  }
  function take(d) {
    if (gone) return;
    last = d;
    failed = '';
    panel.take(d);
    draw();
    onData(d);
  }
  async function load() {
    try { take(await api('/api/home/channels')); }
    catch (e) { if (!gone) { failed = e.message; draw(); } }
  }
  filter(tab);
  let off = () => {};
  if (SITES.length) {
    off = player.on(draw);
    lists.load();
    load();
    pool.start().catch(() => { poolFailed = true; }).finally(draw);
    t.every(120000, load);
  }
  return { filter, holodex(h) { holodex = h; draw(); }, stop() { gone = true; off(); panel.stop(); t.stop(); } };
}
