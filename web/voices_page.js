/* The Voice page (nav "Voice", host only): Lumi's Fish Audio voices (modules/voices.py).
 * Your saved voices with the active one marked (switching is heard on her next line),
 * add a voice by pasting its id or fish.audio link, and browse Fish Audio's voice library
 * (or your own voices) with your API key, with each voice's sample clip to listen to first.
 * Everything from the server is written with textContent; only fish.audio links are used.
 */

const CSS = `
.vc { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.25fr); gap:14px; align-items:start; }
.vc-col { display:flex; flex-direction:column; gap:12px; min-width:0; }
.vc-card { border:1px solid var(--border); border-radius:12px; padding:12px 14px; background:var(--bg-elev); }
.vc-card h3 { margin:0 0 8px; font-size:13px; letter-spacing:.05em; text-transform:uppercase; color:var(--text-dim); }
.vc-list { display:flex; flex-direction:column; gap:6px; }
.vc-row { display:grid; grid-template-columns:40px minmax(0,1fr) auto; gap:10px; align-items:center;
  border:1px solid var(--border); border-radius:10px; padding:7px 10px; }
.vc-row.on { border-color:var(--accent); background:var(--accent-bg); }
.vc-cover { width:40px; height:40px; border-radius:8px; object-fit:cover; background:var(--bg); display:block; }
.vc-cover.blank { display:grid; place-items:center; font-weight:800; color:var(--text-dim); }
.vc-name { font-weight:600; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.vc-sub { color:var(--text-dim); font-size:11px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-family:var(--mono, monospace); }
.vc-acts { display:flex; gap:6px; align-items:center; }
.vc-badge { font-size:11px; font-weight:800; color:var(--accent); }
.vc-add { display:grid; grid-template-columns:minmax(0,1.6fr) minmax(0,1fr) auto; gap:6px; }
.vc-add input, .vc-search input, .vc-search select {
  font:inherit; font-size:13px; color:var(--text); background:var(--bg); border:1px solid var(--border); border-radius:8px; padding:6px 8px; min-width:0; }
.vc-search { display:grid; grid-template-columns:minmax(0,1fr) auto auto; gap:6px; margin-bottom:8px; }
.vc-tabs { display:flex; gap:6px; margin-bottom:8px; }
.vc-tab { border:1px solid var(--border); background:transparent; color:var(--text); border-radius:999px; padding:4px 12px; font:inherit; font-size:12px; cursor:pointer; }
.vc-tab.on { background:var(--accent-bg); border-color:var(--accent); }
.vc-lib { display:grid; grid-template-columns:repeat(auto-fill, minmax(230px, 1fr)); gap:8px; }
.vc-item { border:1px solid var(--border); border-radius:10px; padding:9px; display:flex; flex-direction:column; gap:6px; min-width:0; }
.vc-item-top { display:grid; grid-template-columns:48px minmax(0,1fr); gap:8px; align-items:center; }
.vc-item .vc-cover { width:48px; height:48px; }
.vc-desc { font-size:12px; color:var(--text-dim); display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.vc-tags { display:flex; flex-wrap:wrap; gap:4px; }
.vc-tags span { font-size:10px; border-radius:6px; padding:1px 6px; background:var(--accent-bg); }
.vc-item-acts { display:flex; gap:6px; margin-top:auto; }
.vc-muted { color:var(--text-dim); font-size:12px; }
.vc-err { color:#e5534b; font-size:12px; }
.vc-ok { color:#3ddc84; font-size:12px; }
.vc-cast { display:flex; flex-direction:column; gap:8px; }
.vc-cast-row { display:grid; grid-template-columns:minmax(0,120px) minmax(0,1fr); gap:10px; align-items:center; }
.vc-cast-row label { font-weight:650; display:flex; align-items:center; gap:8px; min-width:0; }
.vc-cast-row label::before { content:""; width:10px; height:10px; border-radius:50%; flex:none; background:var(--persona-lumi, #5CF2D2); }
.vc-cast-row[data-who="shadow"] label::before { background:var(--persona-lux, #FF5A64); }
.vc-cast-row[data-who="custom"] label::before { background:var(--text-dim); }
.vc-cast-row select { font:inherit; font-size:13px; color:var(--text); background:var(--bg); border:1px solid var(--border); border-radius:8px; padding:6px 8px; min-width:0; }
.vc-who { display:flex; flex-wrap:wrap; gap:4px; margin-top:3px; }
.vc-who span { font-size:10.5px; font-weight:700; border-radius:6px; padding:1px 7px; background:var(--accent-bg); color:var(--accent); }
.vc-who span[data-who="shadow"] { background:color-mix(in srgb, var(--persona-lux, #FF5A64) 16%, transparent); color:var(--persona-lux, #FF5A64); }
.vc-usefor { font:inherit; font-size:12.5px; font-weight:650; color:var(--on-accent, #06362F); background:var(--accent); border:0; border-radius:8px; padding:5px 8px; cursor:pointer; max-width:150px; }
.vc-usefor:disabled { opacity:.6; cursor:default; }
.vc-usefor option { color:var(--text); background:var(--bg-elev); }
.vc-pager { display:flex; gap:8px; align-items:center; justify-content:flex-end; margin-top:8px; }
@media (max-width: 1100px) { .vc { grid-template-columns:1fr; } }
`;

function injectStyle() {
  if (document.getElementById('vc-style')) return;
  const s = document.createElement('style');
  s.id = 'vc-style';
  s.textContent = CSS;
  document.head.appendChild(s);
}

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

const FISH = /^https:\/\/([a-z0-9-]+\.)*fish\.audio\//i;

function cover(url, name) {
  if (url && FISH.test(url)) {
    const img = el('img', 'vc-cover');
    img.src = url; img.alt = ''; img.loading = 'lazy'; img.referrerPolicy = 'no-referrer';
    return img;
  }
  return el('div', 'vc-cover blank', (name || '?').slice(0, 1).toUpperCase());
}

// One sample clip plays at a time.
let _audio = null;
let _playingBtn = null;
function playSample(url, btn) {
  if (!url || !FISH.test(url)) return;
  if (_audio && _playingBtn === btn) { _audio.pause(); _audio = null; btn.textContent = '▶ Sample'; _playingBtn = null; return; }
  if (_audio) { _audio.pause(); if (_playingBtn) _playingBtn.textContent = '▶ Sample'; }
  _audio = new Audio(url);
  _playingBtn = btn;
  btn.textContent = '■ Stop';
  _audio.addEventListener('ended', () => { btn.textContent = '▶ Sample'; _audio = null; _playingBtn = null; });
  _audio.play().catch(() => { btn.textContent = '▶ Sample'; });
}

function fmt(n) {
  if (n >= 1e6) return `${(n / 1e6).toFixed(1)}M`;
  if (n >= 1e3) return `${(n / 1e3).toFixed(1)}k`;
  return String(n);
}

export async function renderVoicesPage(main, { api }) {
  injectStyle();
  main.innerHTML = '';
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  titles.append(el('div', 'page-title', 'Voice'),
    el('div', 'page-sub', 'Pick the Fish Audio voice each of them speaks with. A switch is heard on their next line; no restart. In chat: !voice <name> (Lumi), !lux voice <name> (Lux).'));
  header.append(titles);
  const body = el('div', 'page-scroll');
  const grid = el('div', 'vc');
  const left = el('div', 'vc-col');
  const right = el('div', 'vc-col');
  grid.append(left, right);
  body.appendChild(grid);
  page.append(header, body);
  main.appendChild(page);

  // ---------------- who speaks with which voice ----------------
  const castCard = el('div', 'vc-card');
  castCard.append(el('h3', '', 'Who speaks with which voice'));
  const castList = el('div', 'vc-cast');
  const castMsg = el('div', 'vc-muted', 'Lux and your own personas use Lumi’s voice until you give them one.');
  castCard.append(castList, castMsg);

  // ---------------- saved voices ----------------
  const savedCard = el('div', 'vc-card');
  savedCard.append(el('h3', '', 'Your voices'));
  const savedMsg = el('div', 'vc-muted');
  const list = el('div', 'vc-list');
  savedCard.append(list, savedMsg);

  const addCard = el('div', 'vc-card');
  addCard.append(el('h3', '', 'Add a voice'));
  const addRow = el('div', 'vc-add');
  const idIn = el('input'); idIn.placeholder = 'Voice id or fish.audio link';
  const nameIn = el('input'); nameIn.placeholder = 'Name (optional)';
  const addBtn = el('button', 'btn btn-primary btn-sm', 'Add');
  addRow.append(idIn, nameIn, addBtn);
  const addMsg = el('div', 'vc-muted',
    'Open a voice on fish.audio and copy the id from its link (fish.audio/m/<id>), or paste the whole link. With no name, Lumi asks Fish Audio for it.');
  addCard.append(addRow, addMsg);
  left.append(castCard, savedCard, addCard);

  let state = { active: null, voices: [], cast: [] };
  const keep = (res) => ({ active: res.active, voices: res.voices, cast: res.cast || state.cast || [] });

  // "Use for…": give one voice to Lumi, Lux or one of your personas, saving it first if it's
  // a library voice you haven't added yet. One picker on every saved and library voice.
  function useForPicker(voice, msgNode) {
    const sel = el('select', 'vc-usefor');
    sel.setAttribute('aria-label', `Use ${voice.name} for…`);
    const head = el('option', '', 'Use for…'); head.value = ''; sel.append(head);
    for (const c of state.cast || []) {
      const o = el('option', '', c.voice === voice.id ? `${c.name} ✓` : c.name);
      o.value = c.id;
      o.disabled = c.voice === voice.id;
      sel.append(o);
    }
    sel.addEventListener('change', async () => {
      const who = (state.cast || []).find((c) => c.id === sel.value);
      if (!who) return;
      sel.disabled = true;
      try {
        if (!state.voices.some((v) => v.id === voice.id)) {
          state = keep(await api('/api/voices/add', { method: 'POST', csrf: true,
            body: { id: voice.id, name: voice.name, cover: voice.cover || '', sample: voice.sample || '' } }));
        }
        state = keep(await api('/api/voices/assign', { method: 'POST', body: { persona: who.id, id: voice.id }, csrf: true }));
        renderSaved(); markSaved();
        say(msgNode, `${who.name} now speaks with ${voice.name}.`, 'vc-ok');
      } catch (e) {
        say(msgNode, e.message, 'vc-err');
        sel.value = '';
      } finally { sel.disabled = false; }
    });
    return sel;
  }

  function renderCast() {
    castList.innerHTML = '';
    const cast = state.cast || [];
    if (!cast.length || !state.voices.length) {
      castList.append(el('div', 'vc-muted', state.voices.length ? 'No one to assign yet.' : 'Add a voice first, then pick who speaks with it.'));
      return;
    }
    for (const c of cast) {
      const row = el('div', 'vc-cast-row');
      row.dataset.who = c.id === 'lumi' || c.id === 'shadow' ? c.id : 'custom';
      const sel = el('select');
      sel.id = `vc-cast-${c.id}`;
      const lab = el('label', '', c.name);
      lab.htmlFor = sel.id;
      if (c.id !== 'lumi') {
        const o = el('option', '', 'Same as Lumi'); o.value = ''; sel.append(o);
      }
      for (const v of state.voices) {
        const o = el('option', '', v.name); o.value = v.id; sel.append(o);
      }
      if (c.voice && !state.voices.some((v) => v.id === c.voice)) {
        const o = el('option', '', `Unsaved voice ${c.voice.slice(0, 6)}…`); o.value = c.voice; sel.append(o);
      }
      sel.value = c.voice || '';
      sel.addEventListener('change', async () => {
        const name = sel.value ? sel.options[sel.selectedIndex].textContent : 'Lumi’s voice';
        sel.disabled = true;
        try {
          const res = await api('/api/voices/assign', { method: 'POST', body: { persona: c.id, id: sel.value }, csrf: true });
          state = keep(res);
          renderSaved(); markSaved();
          say(castMsg, `${c.name} now speaks with ${name}.`, 'vc-ok');
        } catch (e) {
          sel.value = c.voice || '';
          say(castMsg, e.message, 'vc-err');
        } finally { sel.disabled = false; }
      });
      row.append(lab, sel);
      castList.append(row);
    }
  }

  function say(node, text, cls = 'vc-muted') { node.className = cls; node.textContent = text; }

  function renderSaved() {
    renderCast();
    list.innerHTML = '';
    if (!state.voices.length) { list.append(el('div', 'vc-muted', 'No voices yet. Add one below or from the library.')); return; }
    for (const v of state.voices) {
      const on = v.id === state.active;
      const row = el('div', 'vc-row' + (on ? ' on' : ''));
      const mid = el('div');
      mid.style.minWidth = '0';
      mid.append(el('div', 'vc-name', v.name), el('div', 'vc-sub', v.id));
      const users = (state.cast || []).filter((c) => c.voice && c.voice === v.id);
      if (users.length) {
        const who = el('div', 'vc-who');
        for (const c of users) { const t = el('span', '', c.name); t.dataset.who = c.id; who.append(t); }
        mid.append(who);
      }
      const acts = el('div', 'vc-acts');
      if (v.sample) {
        const s = el('button', 'btn btn-sm', '▶ Sample');
        s.title = "Fish Audio's sample clip for this voice";
        s.addEventListener('click', () => playSample(v.sample, s));
        acts.append(s);
      }
      acts.append(useForPicker(v, savedMsg));
      const ren = el('button', 'btn btn-sm', 'Rename');
      ren.addEventListener('click', () => {
        const name = prompt('New name for this voice', v.name);
        if (name && name.trim()) act('/api/voices/rename', { id: v.id, name: name.trim() }, 'Renamed.', ren);
      });
      acts.append(ren);
      if (!on) {
        const del = el('button', 'btn btn-sm', 'Remove');
        del.addEventListener('click', () => {
          if (confirm(`Remove ${v.name} from your voices? (It stays on Fish Audio; you can add it again.)`))
            act('/api/voices/remove', { id: v.id }, 'Removed.', del);
        });
        acts.append(del);
      }
      row.append(cover(v.cover, v.name), mid, acts);
      list.append(row);
    }
  }

  async function act(path, payload, okText, btn) {
    if (btn) btn.disabled = true;
    try {
      const res = await api(path, { method: 'POST', body: payload, csrf: true });
      state = keep(res);
      renderSaved();
      markSaved();
      say(savedMsg, okText, 'vc-ok');
      return res;
    } catch (e) {
      say(savedMsg, e.message, 'vc-err');
      return null;
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function loadSaved() {
    try {
      state = await api('/api/voices');
      renderSaved();
    } catch (e) {
      say(savedMsg, `Couldn't load voices: ${e.message}`, 'vc-err');
    }
  }

  addBtn.addEventListener('click', async () => {
    const id = idIn.value.trim();
    if (!id) { say(addMsg, 'Paste a voice id or link first.', 'vc-err'); return; }
    say(addMsg, nameIn.value.trim() ? 'Adding…' : 'Adding… (asking Fish Audio for its name, this can take a while)');
    addBtn.disabled = true;
    try {
      const res = await api('/api/voices/add', { method: 'POST', body: { id, name: nameIn.value.trim() }, csrf: true });
      state = keep(res);
      renderSaved();
      markSaved();
      idIn.value = ''; nameIn.value = '';
      say(addMsg, `Added ${res.voice.name}. Pick who speaks with it from Use for….`, 'vc-ok');
    } catch (e) {
      say(addMsg, e.message, 'vc-err');
    } finally {
      addBtn.disabled = false;
    }
  });

  // ---------------- Fish Audio library ----------------
  const libCard = el('div', 'vc-card');
  libCard.append(el('h3', '', 'Fish Audio voice library'));
  const tabs = el('div', 'vc-tabs');
  const tabAll = el('button', 'vc-tab on', 'Library');
  const tabMine = el('button', 'vc-tab', 'My voices');
  tabs.append(tabAll, tabMine);
  const search = el('div', 'vc-search');
  const qIn = el('input'); qIn.placeholder = 'Search voices (e.g. Bijou, anime, narrator)';
  const sortSel = el('select');
  for (const [v, t] of [['task_count', 'Most used'], ['score', 'Top rated'], ['created_at', 'Newest']]) {
    const o = el('option', '', t); o.value = v; sortSel.append(o);
  }
  const goBtn = el('button', 'btn btn-sm', 'Search');
  search.append(qIn, sortSel, goBtn);
  const libMsg = el('div', 'vc-muted', 'Uses your Fish Audio API key. Listen to a sample, then Add it, or give it to Lumi, Lux or one of your personas with Use for….');
  const lib = el('div', 'vc-lib');
  const pager = el('div', 'vc-pager');
  const prev = el('button', 'btn btn-sm', '‹ Prev');
  const pageInfo = el('span', 'vc-muted');
  const next = el('button', 'btn btn-sm', 'Next ›');
  pager.append(prev, pageInfo, next);
  const open = el('a', 'vc-muted', 'Browse it on fish.audio ↗');
  open.href = 'https://fish.audio/app/voice-library/'; open.target = '_blank'; open.rel = 'noopener noreferrer';
  const importBtn = el('button', 'btn btn-sm', 'Import my voices');
  importBtn.title = "Save every voice made by your API key's Fish Audio account to Lumi's list";
  importBtn.addEventListener('click', async () => {
    importBtn.disabled = true;
    say(libMsg, 'Importing your voices… (Fish Audio can take up to a minute for this)');
    try {
      const res = await api('/api/voices/import', { method: 'POST', body: {}, csrf: true });
      state = keep(res);
      renderSaved();
      markSaved();
      if (!res.found) say(libMsg, "This API key's Fish Audio account has no voices of its own. If you made them on another account, add that account's key in Integrations.", 'vc-err');
      else if (res.full) say(libMsg, `Imported ${res.added}. Your list is full, so some were left out.`, 'vc-err');
      else if (!res.added) say(libMsg, 'All your voices are already saved.', 'vc-ok');
      else say(libMsg, `Imported ${res.added} voice${res.added === 1 ? '' : 's'}.`, 'vc-ok');
    } catch (e) {
      say(libMsg, e.message, 'vc-err');
    } finally {
      importBtn.disabled = false;
    }
  });
  tabs.append(importBtn);
  libCard.append(tabs, search, libMsg, lib, pager, open);
  right.append(libCard);

  let mine = false;
  let pageNo = 1;
  let total = 0;
  let pageSize = 12;
  const itemButtons = new Map();     // voice id -> its Add button, to mark saved ones

  function markSaved() {
    const ids = new Set(state.voices.map(v => v.id));
    for (const [id, btns] of itemButtons) {
      const saved = ids.has(id);
      btns.add.textContent = saved ? 'Saved' : 'Add';
      btns.add.disabled = saved;
      btns.slot.replaceChildren(useForPicker(btns.voice, libMsg));
    }
  }

  function renderLibrary(items) {
    lib.innerHTML = '';
    itemButtons.clear();
    for (const it of items) {
      const card = el('div', 'vc-item');
      const top = el('div', 'vc-item-top');
      const t = el('div');
      t.style.minWidth = '0';
      const meta = [it.author && `by ${it.author}`, it.languages.join(', '), `${fmt(it.uses)} uses`].filter(Boolean).join(' · ');
      t.append(el('div', 'vc-name', it.title), el('div', 'vc-sub', meta));
      top.append(cover(it.cover, it.title), t);
      card.append(top);
      if (it.description) card.append(el('div', 'vc-desc', it.description));
      if (it.tags.length) {
        const tags = el('div', 'vc-tags');
        for (const tg of it.tags) tags.append(el('span', '', tg));
        card.append(tags);
      }
      const acts = el('div', 'vc-item-acts');
      if (it.sample) {
        const s = el('button', 'btn btn-sm', '▶ Sample');
        s.addEventListener('click', () => playSample(it.sample, s));
        acts.append(s);
      }
      const add = el('button', 'btn btn-sm', 'Add');
      const payload = { id: it.id, name: it.title, cover: it.cover, sample: it.sample };
      add.addEventListener('click', () => act('/api/voices/add', payload, `Added ${it.title}.`, add));
      const slot = el('span');
      acts.append(add, slot);
      itemButtons.set(it.id, { add, slot, voice: { id: it.id, name: it.title, cover: it.cover, sample: it.sample } });
      card.append(acts);
      lib.append(card);
    }
    markSaved();
  }

  async function loadLibrary() {
    goBtn.disabled = prev.disabled = next.disabled = true;
    say(libMsg, mine ? 'Loading your voices… (Fish Audio can take up to a minute for this)' : 'Searching…');
    try {
      const qs = new URLSearchParams({ q: qIn.value.trim(), page: String(pageNo), sort: sortSel.value, mine: mine ? '1' : '0' });
      const res = await api(`/api/voices/library?${qs}`);
      total = res.total; pageSize = res.page_size;
      renderLibrary(res.items);
      const pages = Math.max(1, Math.ceil(total / pageSize));
      pageInfo.textContent = `Page ${pageNo} of ${pages}`;
      prev.disabled = pageNo <= 1;
      next.disabled = pageNo >= pages;
      say(libMsg, res.items.length ? `${fmt(total)} voice${total === 1 ? '' : 's'}.`
        : (mine ? "You haven't made any voices on Fish Audio yet." : 'No voices match that.'));
    } catch (e) {
      lib.innerHTML = '';
      pageInfo.textContent = '';
      say(libMsg, e.message, 'vc-err');
    } finally {
      goBtn.disabled = false;
    }
  }

  const fresh = () => { pageNo = 1; loadLibrary(); };
  goBtn.addEventListener('click', fresh);
  qIn.addEventListener('keydown', e => { if (e.key === 'Enter') fresh(); });
  sortSel.addEventListener('change', fresh);
  prev.addEventListener('click', () => { if (pageNo > 1) { pageNo--; loadLibrary(); } });
  next.addEventListener('click', () => { pageNo++; loadLibrary(); });
  tabAll.addEventListener('click', () => { mine = false; tabAll.classList.add('on'); tabMine.classList.remove('on'); fresh(); });
  tabMine.addEventListener('click', () => { mine = true; tabMine.classList.add('on'); tabAll.classList.remove('on'); fresh(); });

  await loadSaved();
  loadLibrary();
}
