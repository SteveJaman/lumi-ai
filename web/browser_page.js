/* The Browser page (nav "Browser", host only): Lumi's own headless browser, live
 * (modules/lumi_browser.py). Her searches, the pages she reads and her clicks show here as
 * they happen, with a log of what she did. You can use it too: click on the picture, type,
 * scroll, go back, or open an address, e.g. to answer a "verify you're human" check.
 * The screen is a JPEG fetched when it changes; nothing from a page runs in this one.
 */

const CSS = `
.bw { display:flex; flex-direction:column; gap:10px; min-height:0; }
.bw-bar { display:grid; grid-template-columns:auto auto minmax(0,1fr) auto; gap:6px; align-items:center; }
.bw-bar input { font:inherit; font-size:13px; color:var(--text); background:var(--bg); border:1px solid var(--border);
  border-radius:8px; padding:6px 10px; min-width:0; }
.bw-status { display:flex; gap:10px; align-items:center; font-size:12px; color:var(--text-dim); min-height:18px; }
.bw-dot { width:8px; height:8px; border-radius:50%; background:var(--text-dim); flex:none; }
.bw-dot.busy { background:#3ddc84; box-shadow:0 0 0 3px rgba(61,220,132,.2); animation:bw-pulse 1.2s infinite; }
.bw-dot.idle { background:#5aa9e6; }
@keyframes bw-pulse { 50% { box-shadow:0 0 0 6px rgba(61,220,132,.05); } }
.bw-warn { color:#e5a50a; font-weight:600; }
.bw-main { display:grid; grid-template-columns:minmax(0,1fr) 260px; gap:12px; align-items:start; }
.bw-screen { position:relative; border:1px solid var(--border); border-radius:10px; overflow:hidden; background:#111;
  aspect-ratio:1280 / 800; outline:none; }
.bw-screen:focus { border-color:var(--accent); }
.bw-screen img { width:100%; height:100%; display:block; object-fit:contain; cursor:pointer; user-select:none; }
.bw-empty { position:absolute; inset:0; display:grid; place-items:center; text-align:center; color:#aaa; font-size:13px; padding:20px; }
.bw-type { display:grid; grid-template-columns:minmax(0,1fr) auto auto; gap:6px; margin-top:8px; }
.bw-type input { font:inherit; font-size:13px; color:var(--text); background:var(--bg); border:1px solid var(--border); border-radius:8px; padding:6px 8px; min-width:0; }
.bw-log { border:1px solid var(--border); border-radius:10px; padding:10px; background:var(--bg-elev); font-size:12px;
  display:flex; flex-direction:column; gap:5px; max-height:520px; overflow:auto; }
.bw-log h3 { margin:0 0 4px; font-size:12px; letter-spacing:.05em; text-transform:uppercase; color:var(--text-dim); }
.bw-log .e { display:grid; grid-template-columns:44px minmax(0,1fr); gap:6px; }
.bw-log .w { font-weight:700; } .bw-log .w.lumi { color:var(--accent); } .bw-log .w.you { color:#c9a227; }
.bw-log .x { overflow-wrap:anywhere; }
.bw-hint { color:var(--text-dim); font-size:11px; }
@media (max-width: 1000px) { .bw-main { grid-template-columns:1fr; } }
`;

function injectStyle() {
  if (document.getElementById('bw-style')) return;
  const s = document.createElement('style');
  s.id = 'bw-style';
  s.textContent = CSS;
  document.head.appendChild(s);
}

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

export async function renderBrowserPage(main, { api, setTeardown }) {
  injectStyle();
  main.innerHTML = '';
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  titles.append(el('h1', 'page-title', 'Browser'),
    el('div', 'page-sub', "Lumi's own browser, live. Her searches and the pages she reads show up here. Click, type or scroll in it yourself, e.g. to pass a bot check."));
  header.append(titles);
  const body = el('div', 'page-scroll');
  const wrap = el('div', 'bw');

  const bar = el('div', 'bw-bar');
  const back = el('button', 'btn btn-sm', '‹ Back');
  const reload = el('button', 'btn btn-sm', '↻');
  reload.title = 'Reload'; reload.setAttribute('aria-label', 'Reload');
  const addr = el('input');
  addr.setAttribute('aria-label', 'Address');
  addr.placeholder = 'Address — Lumi\'s page shows here; type one and press Go to open it yourself';
  const go = el('button', 'btn btn-primary btn-sm', 'Go');
  bar.append(back, reload, addr, go);

  const status = el('div', 'bw-status');
  const dot = el('span', 'bw-dot');
  const statusText = el('span', '', 'Connecting…');
  const warn = el('span', 'bw-warn');
  status.append(dot, statusText, warn);

  const mainGrid = el('div', 'bw-main');
  const left = el('div');
  const screen = el('div', 'bw-screen');
  screen.tabIndex = 0;
  const img = el('img');
  img.alt = "Lumi's browser";
  img.draggable = false;
  img.style.display = 'none';
  const empty = el('div', 'bw-empty', "Lumi's browser isn't open yet. It starts the first time she searches or opens a page, or when you press Go.");
  screen.append(img, empty);
  const typeRow = el('div', 'bw-type');
  const typeIn = el('input');
  typeIn.setAttribute('aria-label', 'Type into the page');
  typeIn.placeholder = 'Type into the page (click a box in the picture first)';
  const typeBtn = el('button', 'btn btn-sm', 'Type');
  const enterBtn = el('button', 'btn btn-sm', 'Type + Enter');
  typeRow.append(typeIn, typeBtn, enterBtn);
  const hint = el('div', 'bw-hint', 'Tip: click the picture, then use the arrow keys, Enter, Backspace, Tab or the mouse wheel; they go to the page.');
  left.append(screen, typeRow, hint);

  const log = el('div', 'bw-log');
  mainGrid.append(left, log);
  wrap.append(bar, status, mainGrid);
  body.append(wrap);
  page.append(header, body);
  main.append(page);

  let seq = -1;
  let viewport = { width: 1280, height: 800 };
  let editingAddr = false;
  let stopped = false;
  let timer = null;
  let objectUrl = null;

  addr.addEventListener('focus', () => { editingAddr = true; });
  addr.addEventListener('blur', () => { editingAddr = false; });

  function renderLog(entries) {
    log.innerHTML = '';
    log.append(el('h3', '', 'What happened'));
    if (!entries.length) { log.append(el('div', 'bw-hint', 'Nothing yet.')); return; }
    for (const e of entries.slice().reverse()) {
      const row = el('div', 'e');
      const when = new Date(e.t * 1000);
      row.title = when.toLocaleTimeString();
      row.append(el('span', 'w ' + (e.who === 'you' ? 'you' : 'lumi'), e.who === 'you' ? 'You' : 'Lumi'), el('span', 'x', e.text));
      log.append(row);
    }
  }

  async function loadFrame(n) {
    try {
      const res = await fetch(`/api/browser/frame?seq=${n}`, { credentials: 'same-origin', cache: 'no-store' });
      if (res.status !== 200) return;
      const blob = await res.blob();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      objectUrl = URL.createObjectURL(blob);
      img.src = objectUrl;
      img.style.display = '';
      empty.style.display = 'none';
    } catch (_) { /* next poll */ }
  }

  async function poll() {
    if (stopped) return;
    try {
      const st = await api('/api/browser/state');
      viewport = st.viewport || viewport;
      if (!editingAddr) addr.value = st.url || '';
      dot.className = 'bw-dot ' + (st.busy ? 'busy' : (st.open ? 'idle' : ''));
      statusText.textContent = st.busy ? st.busy : (st.open ? (st.title || 'Idle') : 'Not open');
      warn.textContent = st.blocked ? 'This page is a bot check: answer it here, then ask Lumi again.' : '';
      renderLog(st.log || []);
      if (st.seq !== seq && st.seq > 0) { seq = st.seq; await loadFrame(seq); }
      if (!st.open && seq > 0) { img.style.display = 'none'; empty.style.display = ''; }
    } catch (e) {
      statusText.textContent = `Can't reach Lumi: ${e.message}`;
    }
    if (!stopped) timer = setTimeout(poll, document.hidden ? 2000 : 400);
  }

  async function send(ev, btn) {
    if (btn) btn.disabled = true;
    try {
      await api('/api/browser/input', { method: 'POST', body: ev, csrf: true });
      warn.textContent = '';
    } catch (e) {
      warn.textContent = e.message;
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  img.addEventListener('click', (e) => {
    const r = img.getBoundingClientRect();
    // object-fit: contain -> the picture may be letterboxed inside the box
    const scale = Math.min(r.width / viewport.width, r.height / viewport.height);
    const w = viewport.width * scale, h = viewport.height * scale;
    const x = (e.clientX - r.left - (r.width - w) / 2) / scale;
    const y = (e.clientY - r.top - (r.height - h) / 2) / scale;
    if (x < 0 || y < 0 || x > viewport.width || y > viewport.height) return;
    screen.focus();
    send({ type: 'click', x: Math.round(x), y: Math.round(y) });
  });
  screen.addEventListener('wheel', (e) => {
    e.preventDefault();
    send({ type: 'scroll', dy: Math.round(e.deltaY) });
  }, { passive: false });
  const KEYS = new Set(['Enter', 'Backspace', 'Tab', 'Escape', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight',
    'PageUp', 'PageDown', 'Home', 'End', 'Delete']);
  screen.addEventListener('keydown', (e) => {
    if (KEYS.has(e.key)) { e.preventDefault(); send({ type: 'key', key: e.key }); }
    else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); send({ type: 'text', text: e.key }); }
  });
  back.addEventListener('click', () => send({ type: 'back' }, back));
  reload.addEventListener('click', () => send({ type: 'reload' }, reload));
  const open = () => { const url = addr.value.trim(); if (url) { addr.blur(); send({ type: 'navigate', url }, go); } };
  go.addEventListener('click', open);
  addr.addEventListener('keydown', (e) => { if (e.key === 'Enter') open(); });
  const typeIt = async (enter) => {
    const text = typeIn.value;
    if (text) await send({ type: 'text', text });
    if (enter) await send({ type: 'key', key: 'Enter' });
    typeIn.value = '';
  };
  typeBtn.addEventListener('click', () => typeIt(false));
  enterBtn.addEventListener('click', () => typeIt(true));
  typeIn.addEventListener('keydown', (e) => { if (e.key === 'Enter') typeIt(true); });

  setTeardown(() => {
    stopped = true;
    if (timer) clearTimeout(timer);
    if (objectUrl) URL.revokeObjectURL(objectUrl);
  });
  poll();
}
