/* Home's shelves, under the Today row (this PC only): your Steam games (modules/steam.py, the full page
 * opens from here), and what's live and new from who you follow on YouTube and Twitch, or from channels you add
 * without signing in (modules/home_channels.py, modules/follows.py). A video or stream plays in a window on the page, in the site's own
 * player. Everything from outside is written with textContent. */

import { appOn } from './optional_apps.js';
import { showGame } from './steam_page.js';

const CSS = `
.hs { display:grid; grid-template-columns:minmax(0, 1fr); gap:26px; margin:26px 0; }
.hs-head { display:flex; align-items:center; gap:10px; margin-bottom:12px; min-height:36px; }
.hs-head h2 { display:flex; align-items:center; gap:9px; margin:0 auto 0 0; font-size:17px; font-weight:650; color:var(--text); }
.hs-head svg { width:20px; height:20px; flex:none; fill:none; stroke:var(--accent); stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round; }
.hs-row { display:grid; grid-auto-flow:column; grid-auto-columns:minmax(210px, 250px); gap:14px; overflow-x:auto; padding:3px 3px 10px; scrollbar-width:thin; justify-content:start; }
.hs-row.games { grid-auto-columns:138px; }
.hs-card { display:flex; flex-direction:column; gap:7px; min-width:0; }
.hs-pic { position:relative; display:grid; place-items:center; width:100%; aspect-ratio:16/9; padding:10px; border:0; border-radius:10px; overflow:hidden; background:var(--bg-hover); color:var(--text); font:inherit; font-size:14px; font-weight:600; cursor:pointer; }
.games .hs-pic { aspect-ratio:2/3; }
.hs-pic img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }
.hs-pic:hover img { filter:brightness(1.12); }
.hs-pic:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
.hs-live { position:absolute; left:8px; top:8px; padding:2px 8px; border-radius:6px; background:#d92b3a; color:#fff; font-size:12px; font-weight:700; }
.hs-name { margin:0; font-size:14px; font-weight:600; line-height:1.35; color:var(--text); display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; overflow-wrap:anywhere; }
.games .hs-name { -webkit-line-clamp:1; }
.hs-sub { margin:0; font-size:13px; line-height:1.45; color:var(--text-dim); } .hs-sub.err { color:var(--error-text, #e5534b); } .hs-sub:empty { display:none; }
.hs-card .btn { margin-top:auto; }
.hs-edit { display:grid; gap:10px; margin-bottom:12px; } .hs-edit[hidden] { display:none; }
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
@media (max-width:760px) { .hs-row { grid-auto-columns:72%; } .hs-row.games { grid-auto-columns:36%; } .hs-chip button, .hs-edit input { min-height:44px; } }
`;

const ICON = {
  steam: '<circle cx="15.5" cy="8.5" r="4.5"/><circle cx="15.5" cy="8.5" r="1.6"/><path d="M11.2 10l-3 4.2M3 12.5l5 2.2"/><circle cx="7.5" cy="16.5" r="3"/>',
  youtube: '<rect x="2.5" y="5.5" width="19" height="13" rx="4"/><path d="M10.3 9.3v5.4l4.6-2.7z"/>',
  twitch: '<path d="M5 3.5h15v10l-4 4h-4l-3 3v-3H5z"/><path d="M11 8v4M15.5 8v4"/>',
};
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
function shelf(root, icon, title) {
  const box = el('section'), head = el('div', 'hs-head'), h = el('h2'), row = el('div', 'hs-row');
  box.setAttribute('aria-label', title);
  h.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICON[icon]}</svg>`;
  h.append(title);
  head.append(h);
  box.append(head, row);
  root.append(box);
  return { box, head, row };
}

/* The site's own player over the page. Escape or Close stops it. */
function play(site, id, title) {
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

export function mountShelves(after, { api, navigate }) {
  if (!document.getElementById('hs-style')) {
    const s = el('style');
    s.id = 'hs-style';
    s.textContent = CSS;
    document.head.append(s);
  }
  const root = el('div', 'hs');
  after.after(root);
  const timers = [];
  let gone = false;
  const every = (ms, fn) => timers.push(setInterval(() => { if (document.visibilityState === 'visible') fn(); }, ms));

  // ── Steam ──
  function steam() {
    const s = shelf(root, 'steam', 'Steam'), note = el('p', 'hs-sub');
    note.setAttribute('role', 'status');
    s.row.classList.add('games');
    s.head.append(btn('Open Steam', 'btn btn-sm', () => navigate('steam')));
    s.box.append(note);
    let drawn = '';
    const load = async () => {
      let d;
      try { d = await api('/api/steam'); } catch (e) { note.textContent = e.message; note.classList.add('err'); return; }
      if (gone) return;
      const key = JSON.stringify([d.found, d.playing, d.games]);
      if (key === drawn) return;
      drawn = key;
      note.classList.remove('err');
      note.textContent = !d.found ? 'Steam isn’t installed on this PC.' : d.games.length ? '' : 'No games installed yet. Open Steam to browse the store.';
      s.row.replaceChildren(...d.games.slice(0, 12).map((g) => {
        const c = el('div', 'hs-card'), on = d.playing && d.playing.id === g.id;
        const open = btn(g.name, 'hs-pic', () => { showGame(g.id); navigate('steam'); });
        open.append(picture(`/api/steam/art/${g.id}`));
        open.title = `Open ${g.name}`;
        const go = btn(on ? 'Running' : g.progress ? `${g.progress}% done` : g.update ? 'Update' : 'Play', 'btn btn-sm', async () => {
          go.disabled = true;
          note.classList.remove('err');
          note.textContent = `Starting ${g.name}…`;
          try { note.textContent = (await api('/api/steam', { method: 'POST', csrf: true, body: { do: 'play', id: g.id } })).message; }
          catch (e) { note.textContent = e.message; note.classList.add('err'); }
          go.disabled = false;
        });
        go.disabled = !!on;
        go.setAttribute('aria-label', `${go.textContent}: ${g.name}`);
        const name = el('p', 'hs-name', g.name);
        name.title = g.name;
        c.append(open, name, go);
        return c;
      }));
    };
    load();
    every(15000, load);
  }

  // ── YouTube and Twitch ──
  function channels() {
    const parts = {}, SITES = ['youtube', 'twitch'];
    let hurry = 0;                                           // while a sign-in is open in another tab, look often
    for (const site of SITES) {
      const s = shelf(root, site, SITE[site].name), edit = el('div', 'hs-edit'), acct = el('div', 'hs-acct'), form = el('form'), chips = el('div', 'hs-chips');
      const input = el('input'), send = el('button', 'btn', 'Add'), said = el('p', 'hs-sub err'), note = el('p', 'hs-sub');
      const tell = el('label', 'hs-tell'), box = el('input');
      input.placeholder = SITE[site].hint;
      input.maxLength = 300;
      input.setAttribute('aria-label', `Add a ${SITE[site].name} channel: ${SITE[site].hint}`);
      send.type = 'submit';
      said.setAttribute('role', 'status');
      box.type = 'checkbox';
      box.addEventListener('change', () => change({ do: 'alerts', on: box.checked }, said, box));
      tell.append(box, 'Alert me when someone I follow goes live (YouTube and Twitch)');
      form.append(input, send);
      edit.append(acct, tell, el('p', 'hs-sub', 'Channels you add without signing in'), form, chips);
      edit.hidden = true;
      const toggle = btn('Channels', 'btn btn-sm', () => { edit.hidden = !edit.hidden; toggle.setAttribute('aria-expanded', String(!edit.hidden)); });
      toggle.setAttribute('aria-expanded', 'false');
      const enter = btn(`Sign in to ${SITE[site].name}`, 'btn btn-sm btn-primary', () => signIn(site));
      enter.hidden = true;
      s.head.append(enter, toggle);
      s.head.after(said, edit);
      s.box.append(note);
      note.textContent = 'Loading…';
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (!input.value.trim() || send.disabled) return;
        if (await change({ do: 'add', site, channel: input.value }, said, send)) input.value = '';
        input.focus();
      });
      parts[site] = { ...s, edit, acct, chips, said, note, toggle, enter, box, tell, drawn: '' };
    }
    const post = (body) => api('/api/home/channels', { method: 'POST', csrf: true, body });
    async function change(body, said, b) {
      if (b) b.disabled = true;
      said.textContent = '';
      try { draw(await post(body)); return true; }
      catch (e) { said.textContent = e.message; return false; }
      finally { if (b) b.disabled = false; }
    }
    const open = (p) => { p.edit.hidden = false; p.toggle.setAttribute('aria-expanded', 'true'); };

    /* YouTube: Google's page in a new tab. Twitch: a code to enter on twitch.tv. Lumi never sees a password. */
    async function signIn(site) {
      const p = parts[site], x = last && last.accounts[site];
      p.said.textContent = '';
      if (x && !x.ready) { open(p); p.acct.querySelector('input, button')?.focus(); return; }
      const tab = site === 'youtube' ? window.open('about:blank', '_blank') : null;      // now, or the browser blocks it
      p.enter.disabled = true;
      try {
        const r = await post({ do: 'sign_in', site });
        if (site === 'youtube') {
          if (!/^https:\/\/accounts\.google\.com\//.test(r.url)) throw new Error('Google’s sign-in page didn’t open.');
          if (!tab) throw new Error('Your browser blocked the sign-in tab. Allow pop-ups for Lumi and try again.');
          tab.opener = null;
          tab.location.replace(r.url);
        } else open(p);
        hurry = Date.now() + 1800000;
        await load();
      } catch (e) { if (tab) tab.close(); p.said.textContent = e.message; }
      p.enter.disabled = false;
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
        box.append(el('p', 'hs-sub', `Sign in to see everyone you follow on ${name}. Lumi can only read the list.`));
      }
    }

    function card(site, id, title, sub, img, live, embed = true) {
      const c = el('div', 'hs-card'), p = btn('', 'hs-pic', () => {
        if (embed) play(site, id, title); else window.open(`https://www.youtube.com/watch?v=${id}`, '_blank', 'noopener');
      });
      p.setAttribute('aria-label', `${live ? 'Watch live' : 'Watch'}: ${title}`);
      p.append(picture(img));
      if (live) p.append(el('span', 'hs-live', 'Live'));
      const name = el('p', 'hs-name', title);
      name.title = title;
      c.append(p, name, el('p', 'hs-sub', sub));
      return c;
    }
    const shot = (id) => `https://static-cdn.jtvnw.net/previews-ttv/live_user_${id}-440x248.jpg?t=${Math.floor(Date.now() / 180000)}`;
    let last = null;
    function draw(d) {
      if (gone) return;
      last = d;
      for (const site of SITES) {
        const p = parts[site], x = d[site], who = d.accounts[site], key = JSON.stringify([x, who, d.alerts]);
        p.box.checked = d.alerts;
        if (key === p.drawn) continue;                       // nothing new: keep what you're typing and where you scrolled
        p.drawn = key;
        p.enter.hidden = who.connected && !who.error;
        p.tell.hidden = !who.connected;
        account(site, who);
        p.chips.replaceChildren(...x.channels.map((c) => {
          const chip = el('span', 'hs-chip', c.name);
          const rm = btn('×', '', () => change({ do: 'remove', site, channel: c.id }, p.said, rm));
          rm.setAttribute('aria-label', `Remove ${c.name}`);
          chip.append(rm);
          return chip;
        }));
        const live = site === 'twitch' ? x.channels.filter((c) => c.live) : [];
        const cards = site === 'youtube'
          ? x.videos.map((v) => card(site, v.id, v.title, [v.channel, v.live ? '' : when(v.at)].filter(Boolean).join(', '), `https://i.ytimg.com/vi/${v.id}/mqdefault.jpg`, v.live, v.embed !== false))
          : [...x.streams.map((s) => card(site, s.id, s.title || s.name, [s.name, s.game, `${s.viewers.toLocaleString()} watching`].filter(Boolean).join(', '), shot(s.id), true)),
            ...live.map((c) => card(site, c.id, c.name, 'Live on Twitch', shot(c.id), true))];
        p.row.replaceChildren(...cards);
        const off = site === 'twitch' ? x.channels.filter((c) => c.live === false).map((c) => c.name) : [];
        const none = !x.channels.length && !who.connected;
        p.note.textContent = [who.error, none ? `Sign in to see who you follow, or add channels under Channels.` : '', off.length ? `Offline: ${off.join(', ')}.` : '',
          x.quiet.length ? `${SITE[site].name} didn’t answer for ${x.quiet.join(', ')}.` : '',
          !none && !cards.length && !who.error ? (site === 'youtube' ? 'No new videos.' : 'Nobody you follow is live right now.') : ''].filter(Boolean).join(' ');
      }
      if (SITES.every((s) => !d.accounts[s].code) && SITES.every((s) => d.accounts[s].connected)) hurry = 0;
    }
    async function load() {
      try { draw(await api('/api/home/channels')); }
      catch (e) { if (!gone) for (const p of Object.values(parts)) p.note.textContent = e.message; }
    }
    load();
    every(120000, load);
    every(4000, () => { if (Date.now() < hurry) load(); });
  }

  if (appOn('steam')) steam();
  if (appOn('videos')) channels();
  return () => { gone = true; timers.forEach(clearInterval); root.remove(); };
}
