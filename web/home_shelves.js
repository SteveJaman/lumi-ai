/* Home's media (this PC only): "Your feeds", one short list over who you follow on YouTube and Twitch, channels you
 * add without signing in (modules/home_channels.py, modules/follows.py) and Holodex (the activity snapshot), and
 * your Steam games (modules/steam.py; the full page opens from here). A video or stream plays in a window on the
 * page, in the site's own player. Everything from outside is written with textContent. */

import { appOn } from './optional_apps.js';
import { showGame } from './steam_page.js';
import { openWatch } from './watch_page.js';

const CSS = `
.hs-pic { position:relative; display:grid; place-items:center; width:100%; aspect-ratio:16/8; padding:10px; border:0; border-radius:10px; overflow:hidden; background:var(--bg-hover); color:var(--text); font:inherit; font-size:14px; font-weight:600; cursor:pointer; }
.hs-pic img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }
.hs-pic:hover img { filter:brightness(1.12); }
.hs-pic:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
.hs-name { margin:0; font-size:14px; font-weight:600; line-height:1.35; color:var(--text); display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; overflow-wrap:anywhere; }
.hs-sub { margin:0; font-size:13px; line-height:1.45; color:var(--text-dim); overflow-wrap:anywhere; } .hs-sub.err { color:var(--error-text, #e5534b); } .hs-sub:empty { display:none; }
.hs-sub b { font-weight:650; color:color-mix(in srgb, #EF4444 60%, var(--text)); }
.hs-tabs { display:flex; flex-wrap:wrap; gap:4px; }
.hs-tabs button { min-height:34px; padding:0 12px; border:0; border-radius:var(--shape-btn, 8px); background:none; color:var(--text-dim); font:inherit; font-size:13.5px; font-weight:600; cursor:pointer; }
.hs-tabs button:hover { background:var(--bg-hover); color:var(--text); }
.hs-tabs button[aria-pressed=true] { background:var(--accent-bg); color:var(--text); box-shadow:inset 0 -2px 0 var(--accent); }
.hs-tabs button:focus-visible { outline:2px solid var(--accent); outline-offset:1px; }
.hs-media { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:18px 16px; } .hs-media:empty { display:none; }
.hs-item { display:grid; align-content:start; gap:9px; min-width:0; }
.hs-item > div { display:grid; justify-items:start; gap:3px; min-width:0; }
.hs-watch { min-height:32px; margin-top:3px; }
.hs-notes { display:grid; gap:6px; } .hs-notes:empty { display:none; }
.hs-notes > div { display:flex; flex-wrap:wrap; align-items:center; gap:6px 12px; }
.hs-foot { display:flex; flex-wrap:wrap; gap:8px; } .hs-foot:empty { display:none; }
.hs-games { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:14px 24px; } .hs-games:empty { display:none; }
.hs-game { display:grid; grid-template-columns:44px minmax(0, 1fr) auto; align-items:center; gap:12px; min-width:0; }
.hs-game .hs-pic { width:44px; aspect-ratio:2/3; padding:2px; border-radius:7px; font-size:10px; overflow:hidden; }
.hs-game .hs-name { -webkit-line-clamp:2; }
.hs-panel { display:grid; gap:12px; } .hs-panel:not(:has(> :not([hidden]))) { display:none; }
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
.hs-player { margin:auto; width:min(1100px, calc(100vw - 32px)); max-width:none; padding:0; border:1px solid var(--border); border-radius:14px; overflow:hidden; background:#07090d; color:#fff; }
.hs-player::backdrop { background:rgba(4,6,10,.78); }
.hs-player header { display:flex; align-items:center; gap:10px; padding:10px 12px 10px 16px; }
.hs-player header p { flex:1; min-width:0; margin:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:14.5px; font-weight:600; }
.hs-player header button { min-height:36px; padding:0 14px; border:1px solid rgba(255,255,255,.3); border-radius:8px; background:none; color:#fff; font:inherit; font-size:13.5px; cursor:pointer; } .hs-player header button:hover { background:rgba(255,255,255,.12); }
.hs-player iframe { display:block; width:100%; aspect-ratio:16/9; max-height:calc(100vh - 110px); border:0; }
@media (max-width:1100px) { .hs-games { grid-template-columns:repeat(2, minmax(0, 1fr)); } }
@media (max-width:760px) {
  .hs-media, .hs-games { grid-template-columns:minmax(0, 1fr); gap:14px; }
  .hs-item { grid-template-columns:36% minmax(0, 1fr); align-items:center; gap:12px; }
  .hs-chip button, .hs-edit input:not([type=checkbox]), .hs-tabs button, .hs-watch { min-height:44px; }
}
`;

const SITE = {
  youtube: { name: 'YouTube', hint: 'Channel link or @name' },
  twitch: { name: 'Twitch', hint: 'Channel link or name' },
};
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const btn = (label, cls, onClick) => {
  const b = el('button', cls, label);
  b.type = 'button';
  b.addEventListener('click', onClick);
  return b;
};
function when(iso) {
  const s = (Date.now() - Date.parse(iso)) / 1000;
  if (!(s >= 0)) return '';
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return s < 86400 * 14 ? `${Math.round(s / 86400)} d ago` : new Date(iso).toLocaleDateString();
}
function picture(src, fallback) {
  const i = el('img');
  i.alt = ''; i.loading = 'lazy'; i.referrerPolicy = 'no-referrer'; i.src = src;
  i.addEventListener('error', () => { if (fallback && !i.src.endsWith(fallback)) i.src = fallback; else i.remove(); });
  return i;
}
const ID = /^[0-9A-Za-z_-]{6,20}$/;                       // a Holodex row can also be a stream somewhere else
function needCss() {
  if (document.getElementById('hs-style')) return;
  const s = el('style');
  s.id = 'hs-style';
  s.textContent = CSS;
  document.head.append(s);
}
/* A repeating look at the server, only while the tab is visible. */
function clock() {
  const timers = [];
  return { every: (ms, fn) => timers.push(setInterval(() => { if (document.visibilityState === 'visible') fn(); }, ms)), stop: () => timers.forEach(clearInterval) };
}

/* The site's own player over the page. Escape or Close stops it. */
export function play(site, id, title) {
  const d = el('dialog', 'hs-player'), head = el('header'), f = el('iframe');
  const link = site === 'youtube' ? `https://www.youtube.com/watch?v=${id}` : `https://www.twitch.tv/${id}`;
  f.src = site === 'youtube' ? `https://www.youtube-nocookie.com/embed/${id}?autoplay=1`
    : `https://player.twitch.tv/?channel=${id}&parent=${encodeURIComponent(location.hostname)}`;
  f.title = title;
  f.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
  f.allowFullscreen = true;
  f.referrerPolicy = 'strict-origin-when-cross-origin';
  d.setAttribute('aria-label', title);
  head.append(el('p', '', title), btn(`Open on ${SITE[site].name}`, '', () => { window.open(link, '_blank', 'noopener'); d.close(); }),
    btn('Close', '', () => d.close()));
  d.append(head, f);
  d.addEventListener('close', () => d.remove());
  document.body.append(d);
  d.showModal();
}

/* ── Steam ── `card` is Home's { head, body }. */
export function mountSteam(card, { api, navigate }) {
  needCss();
  const row = el('div', 'hs-games'), note = el('p', 'hs-sub'), t = clock();
  let gone = false, drawn = '';
  note.setAttribute('role', 'status');
  card.head.append(btn('Open Steam', 'home-link', () => navigate('steam')));
  card.body.append(row, note);
  const load = async () => {
    let d;
    try { d = await api('/api/steam'); } catch (e) { if (!gone) { note.textContent = e.message; note.classList.add('err'); } return; }
    if (gone) return;
    const key = JSON.stringify([d.found, d.playing, d.games]);
    if (key === drawn) return;
    drawn = key;
    note.classList.remove('err');
    note.textContent = !d.found ? 'Steam isn’t installed on this PC.' : d.games.length ? '' : 'No games installed yet. Open Steam to see your library and the store.';
    const on = (g) => !!d.playing && d.playing.id === g.id;
    const games = [...d.games].sort((a, b) => on(b) - on(a));                 // last played first; what's running leads
    row.replaceChildren(...games.slice(0, 3).map((g) => {
      const c = el('div', 'hs-game'), open = btn(g.name, 'hs-pic', () => { showGame(g.id); navigate('steam'); });
      open.append(picture(`/api/steam/art/${g.id}`));
      open.title = `Open ${g.name}`;
      open.setAttribute('aria-label', `Details: ${g.name}`);
      const go = btn(on(g) ? 'Running' : g.progress ? `${g.progress}% done` : g.update ? 'Update' : 'Play', 'btn btn-sm', async () => {
        go.disabled = true;
        note.classList.remove('err');
        note.textContent = `Starting ${g.name}…`;
        try { note.textContent = (await api('/api/steam', { method: 'POST', csrf: true, body: { do: 'play', id: g.id } })).message; }
        catch (e) { note.textContent = e.message; note.classList.add('err'); }
        go.disabled = false;
      });
      go.disabled = on(g);
      go.setAttribute('aria-label', `${go.textContent}: ${g.name}`);
      const name = el('p', 'hs-name', g.name);
      name.title = g.name;
      c.append(open, name, go);
      return c;
    }));
  };
  load();
  t.every(15000, load);
  return () => { gone = true; t.stop(); };
}

/* ── Your feeds ── `onData` gets each answer of /api/home/channels (Home's notifications name the new ones). */
export function mountFeeds(card, { api, navigate, socket, openHolodex, onData }) {
  needCss();
  const SITES = appOn('videos') ? ['youtube', 'twitch'] : [], holo = appOn('holodex'), t = clock();
  const TABS = [['all', 'All'], ...SITES.map((s) => [s, SITE[s].name]), ...(holo ? [['holodex', 'Holodex']] : [])];
  let tab = 'all', more = false, gone = false, last = null, failed = '', holodex, drawn = '', hurry = 0;   // hurry: a sign-in is open in another tab, look often
  const tabs = el('div', 'hs-tabs'), panel = el('div', 'hs-panel'), media = el('div', 'hs-media'), notes = el('div', 'hs-notes'), foot = el('div', 'hs-foot'), parts = {};
  tabs.setAttribute('role', 'group');
  tabs.setAttribute('aria-label', 'Filter feeds');
  tabs.append(...TABS.map(([id, label]) => {
    const b = btn(label, '', () => filter(id));
    b.dataset.tab = id;
    return b;
  }));
  notes.setAttribute('role', 'status');
  const manage = btn('Channels', 'home-link', () => {
    if (tab === 'holodex') { openHolodex(); return; }
    const show = mine().every((s) => parts[s].edit.hidden);
    for (const s of mine()) parts[s].edit.hidden = !show;
    manage.setAttribute('aria-expanded', String(show));
  });
  card.head.append(tabs, manage);
  card.body.append(panel, media, notes, foot);
  const mine = () => (tab === 'all' ? SITES : SITES.filter((s) => s === tab));
  function filter(id) {
    if (!TABS.some(([x]) => x === id)) return;
    tab = id;
    more = false;
    for (const b of tabs.children) b.setAttribute('aria-pressed', String(b.dataset.tab === id));
    const open = SITES.some((s) => !parts[s].edit.hidden);
    for (const s of SITES) parts[s].edit.hidden = !(open && mine().includes(s));
    manage.textContent = id === 'holodex' ? 'Favorites and subtitles' : 'Channels';
    if (id === 'holodex') manage.removeAttribute('aria-expanded'); else manage.setAttribute('aria-expanded', String(open));
    draw();
  }

  for (const site of SITES) {
    const edit = el('div', 'hs-edit'), acct = el('div', 'hs-acct'), form = el('form'), chips = el('div', 'hs-chips');
    const input = el('input'), send = el('button', 'btn', 'Add'), said = el('p', 'hs-sub err'), tell = el('label', 'hs-tell'), box = el('input');
    input.placeholder = SITE[site].hint;
    input.maxLength = 300;
    input.setAttribute('aria-label', `Add a ${SITE[site].name} channel: ${SITE[site].hint}`);
    send.type = 'submit';
    said.setAttribute('role', 'status');
    box.type = 'checkbox';
    box.addEventListener('change', () => change({ do: 'alerts', on: box.checked }, said, box));
    tell.append(box, 'Alert me when someone I follow goes live (YouTube and Twitch)');
    form.append(input, send);
    edit.append(el('h3', '', SITE[site].name), acct, tell, el('p', 'hs-sub', 'Channels you add without signing in'), form, chips);
    edit.hidden = true;
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!input.value.trim() || send.disabled) return;
      if (await change({ do: 'add', site, channel: input.value }, said, send)) input.value = '';
      input.focus();
    });
    panel.append(edit, said);
    parts[site] = { edit, acct, chips, said, box, tell, drawn: '' };
  }
  const post = (body) => api('/api/home/channels', { method: 'POST', csrf: true, body });
  async function change(body, said, b) {
    if (b) b.disabled = true;
    said.textContent = '';
    try { take(await post(body)); return true; }
    catch (e) { said.textContent = e.message; return false; }
    finally { if (b) b.disabled = false; }
  }
  const open = (p) => { p.edit.hidden = false; manage.setAttribute('aria-expanded', 'true'); };

  /* YouTube: Google's page in a new tab. Twitch: a code to enter on twitch.tv. Lumi never sees a password. */
  async function signIn(site, b) {
    const p = parts[site], x = last && last.accounts[site];
    p.said.textContent = '';
    if (x && !x.ready) { open(p); p.acct.querySelector('input, button')?.focus(); return; }
    const tabTo = site === 'youtube' ? window.open('about:blank', '_blank') : null;      // now, or the browser blocks it
    if (b) b.disabled = true;
    try {
      const r = await post({ do: 'sign_in', site });
      if (site === 'youtube') {
        if (!/^https:\/\/accounts\.google\.com\//.test(r.url)) throw new Error('Google’s sign-in page didn’t open.');
        if (!tabTo) throw new Error('Your browser blocked the sign-in tab. Allow pop-ups for Lumi and try again.');
        tabTo.opener = null;
        tabTo.location.replace(r.url);
      } else open(p);
      hurry = Date.now() + 1800000;
      await load();
    } catch (e) { if (tabTo) tabTo.close(); p.said.textContent = e.message; }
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

  const shot = (id) => `https://static-cdn.jtvnw.net/previews-ttv/live_user_${id}-440x248.jpg?t=${Math.floor(Date.now() / 180000)}`;
  const video = (site, r) => ({ site, id: r.id, key: `v:${r.id}`, title: r.title, who: r.channel, live: !!r.live, at: r.live ? '' : when(r.at || ''),
    img: `https://i.ytimg.com/vi/${r.id}/mqdefault.jpg`, embed: r.embed !== false });
  /* Each site's rows, live first, all in one shape. */
  function rows() {
    const out = { youtube: [], twitch: [], holodex: [] };
    if (last) {
      if (SITES.includes('youtube')) out.youtube = last.youtube.videos.map((v) => video('youtube', v));
      if (SITES.includes('twitch')) out.twitch = [
        ...last.twitch.streams.map((s) => ({ site: 'twitch', id: s.id, key: `t:${s.id}`, title: s.title || s.name, who: s.name, live: true, at: [s.game, `${s.viewers.toLocaleString()} watching`].filter(Boolean).join(', '), img: shot(s.id), embed: true })),
        ...last.twitch.channels.filter((c) => c.live).map((c) => ({ site: 'twitch', id: c.id, key: `t:${c.id}`, title: `${c.name} is live`, who: c.name, live: true, at: '', img: shot(c.id), embed: true }))];
    }
    if (holo && holodex) {
      const ok = (r) => r && ID.test(r.id || '');
      const soon = (r) => { const d = new Date(r.start * 1000); return r.start ? `starts ${d.toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' })}` : 'upcoming'; };
      out.holodex = [...(holodex.live || []).filter(ok).map((r) => ({ ...video('holodex', { ...r, live: true }), row: r, at: r.viewers ? `${r.viewers.toLocaleString()} watching` : '' })),
        ...(holodex.upcoming || []).filter(ok).map((r) => ({ ...video('holodex', { ...r, live: false }), at: soon(r), soon: true }))];
    }
    return out;
  }
  function picked() {
    const by = rows();
    if (tab !== 'all') return by[tab];
    // A turn for each site, live ones first; a stream on both YouTube and Holodex shows once.
    const seen = new Set();
    return [by.twitch, by.youtube, by.holodex.filter((r) => !r.soon)].flatMap((l) => l.map((r, i) => ({ r, i })))
      .sort((a, b) => b.r.live - a.r.live || a.i - b.i).map((x) => x.r).filter((r) => !seen.has(r.key) && seen.add(r.key));
  }
  function item(r) {
    const c = el('article', 'hs-item'), text = el('div'), site = r.site === 'holodex' ? 'Holodex' : SITE[r.site].name;
    const p = btn('', 'hs-pic', () => {
      if (r.site === 'twitch') play('twitch', r.id, r.title);
      else if (r.embed) play('youtube', r.id, r.title);
      else window.open(`https://www.youtube.com/watch?v=${r.id}`, '_blank', 'noopener');
    });
    p.dataset.k = r.key;
    p.setAttribute('aria-label', `${r.live ? 'Watch live' : r.soon ? 'Open' : 'Watch'}: ${r.title}`);
    p.append(picture(r.img, r.site === 'twitch' ? '' : `https://i.ytimg.com/vi/${r.id}/hqdefault.jpg`));
    const name = el('p', 'hs-name', r.title), sub = el('p', 'hs-sub');
    name.title = r.title;
    if (r.live) sub.append(el('b', '', 'Live'), ' · ');
    sub.append([site, r.who, r.at].filter(Boolean).join(' · '));
    text.append(name, sub);
    if (r.live && r.row) text.append(btn('Watch with subtitles', 'btn btn-sm hs-watch', () => openWatch({ api, socket, video: r.row })));
    c.append(p, text);
    return c;
  }
  const say = (text, cls, ...more_) => { const d = el('div'); d.append(el('p', `hs-sub ${cls || ''}`, text), ...more_); return d; };
  function siteNotes(site, count) {
    if (!last) return failed ? [] : [say('Loading…')];
    const x = last[site], who = last.accounts[site], name = SITE[site].name, out = [];
    if (who.error) out.push(say(who.error, 'err'));
    if (!who.connected || who.error) {
      const none = !x.channels.length, b = btn(`Sign in to ${name}`, 'btn btn-sm', () => signIn(site, b));
      if (none || who.error || tab === site) out.push(say(none ? `See who you follow on ${name}, or add channels under Channels.` : `Sign in to see everyone you follow on ${name}.`, '', b));
    }
    const some = x.channels.length || who.connected;
    const off = site === 'twitch' && tab === site ? x.channels.filter((c) => c.live === false).map((c) => c.name) : [];
    const line = [off.length ? `Offline: ${off.join(', ')}.` : '', x.quiet.length ? `${name} didn’t answer for ${x.quiet.join(', ')}.` : '',
      some && !count && !who.error && tab === site ? (site === 'youtube' ? 'No new videos.' : 'Nobody you follow is live right now.') : ''].filter(Boolean).join(' ');
    if (line) out.push(say(line));
    return out;
  }
  function draw() {
    if (gone) return;
    const list = picked(), key = JSON.stringify([tab, more, list, failed, holodex && [holodex.error, holodex.checked], last && [last.accounts, last.twitch.channels, last.twitch.quiet, last.youtube.channels.length, last.youtube.quiet]]);
    if (key === drawn) return;                               // nothing new: keep your place and your focus
    drawn = key;
    const at = card.body.contains(document.activeElement) ? document.activeElement.dataset.k : '';
    media.replaceChildren(...list.slice(0, more ? 24 : tab === 'all' ? 3 : 6).map(item));
    if (at) [...media.querySelectorAll('[data-k]')].find((n) => n.dataset.k === at)?.focus();
    const out = mine().flatMap((s) => siteNotes(s, list.length));
    if (failed && SITES.length && tab !== 'holodex') out.push(say(failed, 'err'));
    if (tab === 'holodex') {
      if (!holodex) out.push(say('Holodex needs a free API key (HOLODEX_API_KEY in .env). It shows your favorite streamers here.'));
      else if (holodex.error) out.push(say(holodex.error, 'err'));
      else if (!list.length) out.push(say('None of your favorites are live or scheduled.'));
    }
    if (tab === 'all' && !list.length && !out.length) out.push(say('Nothing new from your channels right now.'));
    notes.replaceChildren(...out);
    const cap = tab === 'all' ? 3 : 6;
    foot.replaceChildren(...(list.length > cap ? [Object.assign(btn(more ? 'Show fewer' : `Show ${Math.min(24, list.length) - cap} more`, 'btn btn-sm', () => { more = !more; draw(); foot.querySelector('button')?.focus(); }))] : []));
  }
  function take(d) {
    if (gone) return;
    last = d;
    failed = '';
    for (const site of SITES) {
      const p = parts[site], x = d[site], who = d.accounts[site], key = JSON.stringify([x.channels, who, d.alerts]);
      p.box.checked = d.alerts;
      if (key === p.drawn) continue;                         // keep what you're typing
      p.drawn = key;
      p.tell.hidden = !who.connected;
      account(site, who);
      p.chips.replaceChildren(...x.channels.map((c) => {
        const chip = el('span', 'hs-chip', c.name);
        const rm = btn('×', '', () => change({ do: 'remove', site, channel: c.id }, p.said, rm));
        rm.setAttribute('aria-label', `Remove ${c.name}`);
        chip.append(rm);
        return chip;
      }));
    }
    if (SITES.every((s) => !d.accounts[s].code && d.accounts[s].connected)) hurry = 0;
    draw();
    onData(d);
  }
  async function load() {
    try { take(await api('/api/home/channels')); }
    catch (e) { if (!gone) { failed = e.message; draw(); } }
  }
  filter('all');
  if (SITES.length) {
    load();
    t.every(120000, load);
    t.every(4000, () => { if (Date.now() < hurry) load(); });
  }
  return { filter, holodex(h) { holodex = h; draw(); }, stop() { gone = true; t.stop(); } };
}
