/* Steam (Apps, host only): your installed games with hours and artwork, what's running, a game's news, and
 * the store's prices and deals (modules/steam.py). Play starts the game in Steam; buying happens in Steam. */

const CSS = `
.stm { max-width:1180px; margin:0 auto; display:grid; gap:22px; }
.stm h3 { margin:0; font-size:16px; font-weight:600; }
.stm-head { display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:12px; }
.stm-now { display:flex; align-items:center; gap:14px; padding:14px 16px; border-radius:14px; background:var(--accent-bg); border:1px solid var(--border); }
.stm-now img { width:46px; height:64px; object-fit:cover; border-radius:7px; }
.stm-now b { display:block; font-size:16px; }
.stm-now span { font-size:13px; color:var(--text-dim); }
.stm-games { display:grid; grid-template-columns:repeat(auto-fill, minmax(158px, 1fr)); gap:16px; }
.stm-game { display:flex; flex-direction:column; min-width:0; }
.stm-cover { position:relative; aspect-ratio:2/3; border-radius:12px; overflow:hidden; background:var(--bg-hover, #222a36); border:0; padding:0; cursor:pointer; width:100%;
  display:grid; place-items:center; color:var(--text-dim); font:600 14px var(--font-sans, inherit); }
.stm-cover img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }
.stm-cover em { position:absolute; left:8px; bottom:8px; font:600 12px var(--font-sans, inherit); color:#fff; background:rgba(10,14,20,.78); border-radius:6px; padding:3px 7px; }
.stm-game b { margin-top:9px; font-size:14px; font-weight:600; line-height:1.3; }
.stm-game small { font-size:12.5px; color:var(--text-dim); margin:2px 0 9px; }
.stm-game .btn { margin-top:auto; }
.stm-game.on .stm-cover { outline:2px solid var(--accent); outline-offset:2px; }
.stm-news { display:grid; gap:14px; }
.stm-news article { max-width:75ch; }
.stm-news a, .stm-news strong { color:var(--text); font-weight:600; font-size:14.5px; }
.stm-news p { margin:3px 0 0; font-size:13.5px; line-height:1.5; color:var(--text-dim); }
.stm-find { display:flex; gap:8px; flex:0 1 380px; }
.stm-find input { flex:1; min-width:0; font:inherit; font-size:14px; color:var(--text); background:var(--bg); border:1px solid var(--border); border-radius:10px; padding:8px 12px; }
.stm-shop { display:grid; grid-template-columns:repeat(auto-fill, minmax(230px, 1fr)); gap:14px; }
.stm-item { display:block; text-align:left; font:inherit; color:var(--text); background:var(--bg-elev); border:1px solid var(--border); border-radius:12px; overflow:hidden; padding:0; cursor:pointer; }
.stm-item:hover { border-color:var(--accent); }
.stm-item img { display:block; width:100%; aspect-ratio:460/215; object-fit:cover; background:var(--bg-hover, #222a36); }
.stm-item div { padding:10px 12px 12px; }
.stm-item b { display:block; font-size:14px; font-weight:600; margin-bottom:4px; }
.stm-item s { color:var(--text-dim); margin-right:6px; } .stm-item span { font-size:13.5px; } .stm-item i { font-style:normal; color:#3aa76d; font-weight:600; margin-left:6px; }
.stm-msg { font-size:13.5px; color:var(--text-dim); min-height:20px; margin:0; }
.stm-msg:empty { display:none; }
.stm-msg.err { color:#e5534b; }
@media (max-width: 760px) { .stm-games { grid-template-columns:repeat(auto-fill, minmax(130px, 1fr)); } .stm-find { flex:1 1 100%; } }
`;

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = String(text);
  return n;
};
const ago = (t) => {
  if (!t) return 'never played';
  const d = Math.floor((Date.now() / 1000 - t) / 86400);
  return d < 1 ? 'played today' : d === 1 ? 'played yesterday' : d < 60 ? `played ${d} days ago` : `played ${Math.floor(d / 30)} months ago`;
};
const hours = (h) => (h ? `${h >= 10 ? Math.round(h).toLocaleString() : h} hours` : 'No hours yet');

export async function renderSteamPage(main, { api, setTeardown }) {
  if (!document.getElementById('stm-style')) {
    const s = el('style');
    s.id = 'stm-style';
    s.textContent = CSS;
    document.head.append(s);
  }
  const page = el('div', 'page'), header = el('div', 'page-header'), titles = el('div');
  titles.append(el('div', 'page-title', 'Steam'), el('div', 'page-sub', 'Your games on this PC. Ask Lumi to start one, or what to play.'));
  header.append(titles);
  const scroll = el('div', 'page-scroll'), root = el('div', 'stm');
  scroll.append(root);
  page.append(header, scroll);
  main.replaceChildren(page);

  let gone = false, timer = 0, sel = 0, data = null, drawn = '';
  const msg = el('p', 'stm-msg');
  msg.setAttribute('role', 'status');
  const say = (t, bad) => { msg.textContent = t || ''; msg.classList.toggle('err', !!bad); };
  const now = el('div', 'stm-now'), lib = el('section'), games = el('div', 'stm-games'), news = el('section'), shop = el('section');
  news.hidden = true;
  now.style.display = 'none';

  async function act(body) {
    try { say((await api('/api/steam', { method: 'POST', csrf: true, body })).message); } catch (e) { say(e.message, true); }
  }
  const cover = (g) => {
    const i = el('img');
    i.alt = '';
    i.loading = 'lazy';
    i.src = `/api/steam/art/${g.id}`;
    i.addEventListener('error', () => i.remove());
    return i;
  };

  function draw() {
    const p = data.playing;
    now.style.display = p ? '' : 'none';
    if (p) {
      const t = el('div');
      t.append(el('span', '', 'Running now'), el('b', '', p.name));
      now.replaceChildren(cover(p), t);
    }
    games.replaceChildren(...data.games.map((g) => {
      const box = el('div', `stm-game${g.id === sel ? ' on' : ''}`), c = el('button', 'stm-cover', g.name);
      c.type = 'button';
      c.setAttribute('aria-label', `News about ${g.name}`);
      c.title = 'Show its news';
      c.append(cover(g));
      if (g.update) c.append(el('em', '', 'Update waiting'));
      c.addEventListener('click', () => showNews(g));
      const running = p && p.id === g.id, b = el('button', 'btn btn-sm', running ? 'Running' : 'Play');
      b.type = 'button';
      b.disabled = !!running;
      b.setAttribute('aria-label', running ? `${g.name} is running` : `Play ${g.name}`);
      b.addEventListener('click', () => { say(`Starting ${g.name}…`); act({ do: 'play', id: g.id }); });
      const small = el('small', '', `${hours(g.hours)}, ${ago(g.last)}`);
      small.title = `${g.gb} GB on disk${g.recent ? `, ${g.recent} hours in the last two weeks` : ''}`;
      box.append(c, el('b', '', g.name), small, b);
      return box;
    }));
    if (!data.games.length) games.replaceChildren(el('p', 'stm-msg', 'No installed Steam games found.'));
  }

  async function showNews(g) {
    sel = g.id;
    draw();
    news.hidden = false;
    const box = el('div', 'stm-news'), head = el('div', 'stm-head');
    head.append(el('h3', '', `${g.name} news`));
    box.append(el('p', 'stm-msg', 'Loading…'));
    news.replaceChildren(head, box);
    news.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    try {
      const { items } = await api(`/api/steam/look?news=${g.id}`);
      if (sel !== g.id) return;
      box.replaceChildren(...(items.length ? items.map((n) => {
        const a = el('article'), t = n.url ? el('a', '', n.title) : el('strong', '', n.title);
        if (n.url) { t.href = n.url; t.target = '_blank'; t.rel = 'noopener noreferrer'; }
        a.append(t, el('p', '', `${new Date(n.at * 1000).toLocaleDateString([], { month: 'long', day: 'numeric' })}. ${n.text}`));
        return a;
      }) : [el('p', 'stm-msg', 'No news for this game.')]));
    } catch (e) { box.replaceChildren(el('p', 'stm-msg err', e.message)); }
  }

  // ── the store ──
  const shopHead = el('div', 'stm-head'), shopTitle = el('h3', '', 'Deals today'), find = el('form', 'stm-find'), q = el('input'), items = el('div', 'stm-shop');
  q.type = 'search';
  q.placeholder = 'Search the Steam store';
  q.setAttribute('aria-label', 'Search the Steam store');
  find.append(q, el('button', 'btn', 'Search'));
  shopHead.append(shopTitle, find);
  shop.append(shopHead, items);
  async function store() {
    const text = q.value.trim();
    shopTitle.textContent = text ? `Results for “${text}”` : 'Deals today';
    items.replaceChildren(el('p', 'stm-msg', 'Loading…'));
    try {
      const r = await api(`/api/steam/look?q=${encodeURIComponent(text)}`);
      if (gone || text !== q.value.trim()) return;
      items.replaceChildren(...(r.items.length ? r.items.map((g) => {
        const b = el('button', 'stm-item'), d = el('div'), line = el('span');
        b.type = 'button';
        b.title = 'Open in Steam';
        if (g.image) { const i = el('img'); i.alt = ''; i.loading = 'lazy'; i.src = g.image; b.append(i); }
        if (g.was) line.append(el('s', '', g.was));
        line.append(g.price || 'No price');
        if (g.off) line.append(el('i', '', `${g.off}% off`));
        d.append(el('b', '', g.name), line);
        b.append(d);
        b.addEventListener('click', () => act({ do: 'store', id: g.id }));
        return b;
      }) : [el('p', 'stm-msg', 'Nothing on Steam matches that.')]));
    } catch (e) { items.replaceChildren(el('p', 'stm-msg err', e.message)); }
  }
  find.addEventListener('submit', (e) => { e.preventDefault(); store(); });

  async function load() {
    const d = await api('/api/steam');
    if (gone) return false;
    if (!d.found) { root.replaceChildren(el('p', 'stm-msg', 'Steam isn’t installed on this PC, or Steam is turned off in Lumi.')); return false; }
    const key = JSON.stringify(d);
    data = d;
    if (key !== drawn) { drawn = key; draw(); }
    return true;
  }
  async function tick() {
    if (gone) return;
    if (document.visibilityState === 'visible') { try { await load(); } catch { /* next time */ } }
    if (!gone) timer = setTimeout(tick, 6000);
  }
  setTeardown(() => { gone = true; clearTimeout(timer); });

  const head = el('div', 'stm-head');
  head.append(el('h3', '', 'Installed'));
  lib.append(head, games);
  root.append(now, msg, lib, news, shop);
  try { if (!(await load())) return; } catch (e) { root.replaceChildren(el('p', 'stm-msg err', e.message)); return; }
  store();
  timer = setTimeout(tick, 6000);
}
