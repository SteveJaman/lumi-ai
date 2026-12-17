/* The live browser card's body (v1.3, modules/live_browser.py), drawn inside a chat card of
 * kind "browser" by chat_cards.js: URL bar, the live page, who is controlling, loading and
 * dropped-stream states. Frames arrive over the chat's socket ("live_browser_frame", JPEG bytes
 * only while this tab sends the "live_browser_watch" heartbeat) and live in memory as a Blob;
 * nothing is stored. Your clicks, keys, scrolling and addresses go to POST /api/browser/live/input
 * (host only, CSRF), and only after Take over. Every server string is set with textContent.
 *
 *   attach({socket, api}) once; body(card) -> persistent element; detach()
 */

const STYLE = `
.lb { display:grid; gap:8px; }
.lb-who { display:flex; gap:8px; align-items:center; font-size:13px; font-weight:600; min-height:22px; }
.lb-dot { width:10px; height:10px; border-radius:50%; background:var(--text-dim, #9aa4b2); flex:none; }
.lb[data-who=lumi][data-acting=true] .lb-dot { background:#3ddc84; box-shadow:0 0 0 3px rgba(61,220,132,.25); animation:lb-pulse 1.2s infinite; }
.lb[data-who=you] .lb-dot { background:#e5a50a; box-shadow:0 0 0 3px rgba(229,165,10,.25); }
.lb[data-ended=true] .lb-dot { background:var(--text-dim, #9aa4b2); box-shadow:none; animation:none; }
@keyframes lb-pulse { 50% { box-shadow:0 0 0 6px rgba(61,220,132,.05); } }
@media (prefers-reduced-motion: reduce) { .lb-dot { animation:none !important; } }
.lb-bar { display:grid; grid-template-columns:auto auto minmax(0,1fr) auto; gap:6px; align-items:center; }
.lb-bar[hidden] { display:none; }
.lb-url { font:inherit; font-size:13px; color:inherit; background:color-mix(in srgb, currentColor 7%, transparent); border:1px solid var(--border, #2a3340);
  border-radius:8px; padding:0 10px; min-height:44px; min-width:0; grid-column:1 / -1; }
.lb-bar.you .lb-url { grid-column:auto; }
.lb button, .lb-bar button { min-height:44px; min-width:44px; padding:0 12px; border-radius:10px; cursor:pointer;
  border:1px solid var(--border, #2a3340); background:transparent; color:inherit; font:inherit; }
.lb button:focus-visible, .lb input:focus-visible, .lb-screen:focus-visible { outline:2px solid var(--accent, #5ef0d0); outline-offset:2px; }
.lb-screen { position:relative; border:1px solid var(--border, #2a3340); border-radius:10px; overflow:hidden; background:#111;
  aspect-ratio:1280 / 800; }
.lb-screen img { width:100%; height:100%; display:block; object-fit:contain; user-select:none; }
.lb[data-who=you] .lb-screen img { cursor:pointer; }
.lb-overlay { position:absolute; inset:0; display:grid; place-items:center; align-content:center; gap:10px; text-align:center;
  padding:16px; color:#ddd; background:rgba(10,12,16,.72); font-size:13px; }
.lb-overlay[hidden] { display:none; }
.lb-type { display:grid; grid-template-columns:minmax(0,1fr) auto auto; gap:6px; }
.lb-type[hidden] { display:none; }
.lb-type input { font:inherit; font-size:13px; color:inherit; background:color-mix(in srgb, currentColor 7%, transparent); border:1px solid var(--border, #2a3340);
  border-radius:8px; padding:0 10px; min-height:44px; min-width:0; }
.lb-err { color:var(--warn, #e8a06a); font-size:12px; }
@media (max-width: 767px) { .lb-type { grid-template-columns:1fr 1fr; } .lb-type input { grid-column:1 / -1; } }
`;

const VIEWPORT = { width: 1280, height: 800 };
const STALL_MS = 5000;          // the server sends a keep-alive every second while the stream is up
const HEARTBEAT_MS = 2000;
const KEYS = new Set(['Enter', 'Backspace', 'Tab', 'Escape', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight',
  'PageUp', 'PageDown', 'Home', 'End', 'Delete']);

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

let sock = null;
let api = null;
const views = new Map();          // card_id -> view
let styled = false;

function injectStyle() {
  if (styled || document.getElementById('lb-style')) { styled = true; return; }
  styled = true;
  const s = el('style');
  s.id = 'lb-style';
  s.textContent = STYLE;
  document.head.appendChild(s);
}

function makeView(cardId) {
  const root = el('div', 'lb');
  const who = el('div', 'lb-who');
  const dot = el('span', 'lb-dot');
  dot.setAttribute('aria-hidden', 'true');
  const whoText = el('span');
  whoText.setAttribute('role', 'status');
  who.append(dot, whoText);

  const bar = el('div', 'lb-bar');
  const back = el('button', '', '\u2039');
  back.type = 'button'; back.title = 'Back'; back.setAttribute('aria-label', 'Back');
  const reload = el('button', '', '\u21bb');
  reload.type = 'button'; reload.title = 'Reload'; reload.setAttribute('aria-label', 'Reload');
  const url = el('input', 'lb-url');
  url.type = 'text';
  url.setAttribute('aria-label', 'Address of the page in Lumi\u2019s browser');
  const go = el('button', '', 'Go');
  go.type = 'button';
  bar.append(back, reload, url, go);

  const screen = el('div', 'lb-screen');
  screen.tabIndex = 0;
  const img = el('img');
  img.alt = 'Live view of Lumi\u2019s browser';
  img.draggable = false;
  img.hidden = true;
  const loading = el('div', 'lb-overlay');
  loading.setAttribute('role', 'status');
  loading.append(el('span', '', 'Loading the page\u2026'));
  const dropped = el('div', 'lb-overlay');
  dropped.hidden = true;
  dropped.setAttribute('role', 'alert');
  const droppedText = el('span', '', 'Browser stream dropped');
  const reconnect = el('button', '', 'Reconnect');
  reconnect.type = 'button';
  dropped.append(droppedText, reconnect);
  screen.append(img, loading, dropped);

  const typeRow = el('div', 'lb-type');
  const typeIn = el('input');
  typeIn.type = 'text';
  typeIn.placeholder = 'Type into the page (click a box in the picture first)';
  typeIn.setAttribute('aria-label', 'Text to type into the page');
  const typeBtn = el('button', '', 'Type');
  typeBtn.type = 'button';
  const enterBtn = el('button', '', 'Type + Enter');
  enterBtn.type = 'button';
  typeRow.append(typeIn, typeBtn, enterBtn);
  const err = el('div', 'lb-err');
  err.setAttribute('role', 'alert');
  err.hidden = true;
  root.append(who, bar, screen, typeRow, err);

  const v = {
    cardId, root, card: null, hasFrame: false, lastEvent: Date.now(), objectUrl: null, beat: null, stall: null,
    editing: false,
  };

  function showError(msg) { err.hidden = !msg; err.textContent = msg || ''; }

  async function send(ev, btn) {
    if (btn) btn.disabled = true;
    try {
      await api('/api/browser/live/input', { method: 'POST', body: { card_id: cardId, ...ev }, csrf: true });
      showError('');
    } catch (e) {
      showError(e.message || 'That didn\u2019t work.');
    } finally {
      if (btn) btn.disabled = false;
    }
  }
  const mine = () => v.card && v.card.state === 'running' && (v.card.data || {}).controller === 'you';

  function watch() {
    if (sock && sock.connected && v.card && v.card.state === 'running') sock.emit('live_browser_watch', { card_id: cardId });
  }
  v.reconnect = () => {
    v.lastEvent = Date.now();
    dropped.hidden = true;
    loading.hidden = v.hasFrame;
    watch();
  };
  reconnect.addEventListener('click', v.reconnect);

  v.onFrame = (d) => {
    v.lastEvent = Date.now();
    dropped.hidden = true;
    if (d.url !== undefined && !v.editing) url.value = d.url || '';
    if (d.jpeg) {
      const data = d.jpeg instanceof Blob ? d.jpeg : new Blob([d.jpeg], { type: 'image/jpeg' });
      const next = URL.createObjectURL(data);
      img.src = next;
      if (v.objectUrl) URL.revokeObjectURL(v.objectUrl);
      v.objectUrl = next;
      v.hasFrame = true;
      img.hidden = false;
      loading.hidden = true;
    }
  };

  v.update = (card) => {
    v.card = card;
    const d = card.data || {};
    const running = card.state === 'running';
    const you = running && d.controller === 'you';
    root.dataset.who = you ? 'you' : 'lumi';
    root.dataset.acting = String(!!d.acting && running);
    root.dataset.ended = String(!running);
    whoText.textContent = !running ? 'Live view ended'
      : you ? 'You\u2019re controlling'
      : d.acting ? `Lumi is controlling${d.busy ? ` \u00b7 ${d.busy}` : ''}` : 'Lumi\u2019s browser \u00b7 idle';
    bar.classList.toggle('you', you);
    back.hidden = reload.hidden = go.hidden = !you;
    url.readOnly = !you;
    typeRow.hidden = !you;
    if (!v.editing && d.url !== undefined) url.value = d.url || '';
    screen.setAttribute('aria-label', you ? 'Lumi\u2019s browser: click, type or scroll here'
      : 'Lumi\u2019s browser (read only until you take over)');
    if (!running) {
      dropped.hidden = true;
      loading.hidden = true;
      v.stop();
    } else if (!v.beat) {
      v.start();
    }
  };

  v.start = () => {
    v.lastEvent = Date.now();
    watch();
    v.beat = setInterval(watch, HEARTBEAT_MS);
    v.stall = setInterval(() => {
      if (!v.card || v.card.state !== 'running') return;
      const down = !sock || !sock.connected || Date.now() - v.lastEvent > STALL_MS;
      if (down) { dropped.hidden = false; loading.hidden = true; }
    }, 1000);
  };
  v.stop = () => {
    clearInterval(v.beat); clearInterval(v.stall);
    v.beat = v.stall = null;
    if (v.objectUrl && v.card && v.card.state !== 'running') { /* keep the last picture on an ended card */ }
  };
  v.destroy = () => {
    v.stop();
    if (v.objectUrl) URL.revokeObjectURL(v.objectUrl);
    root.remove();
  };

  url.addEventListener('focus', () => { v.editing = true; });
  url.addEventListener('blur', () => { v.editing = false; });
  const open = () => { const u = url.value.trim(); if (mine() && u) { url.blur(); send({ type: 'navigate', url: u }, go); } };
  go.addEventListener('click', open);
  url.addEventListener('keydown', (e) => { if (e.key === 'Enter') open(); });
  back.addEventListener('click', () => send({ type: 'back' }, back));
  reload.addEventListener('click', () => send({ type: 'reload' }, reload));
  img.addEventListener('click', (e) => {
    if (!mine()) return;
    const r = img.getBoundingClientRect();
    const scale = Math.min(r.width / VIEWPORT.width, r.height / VIEWPORT.height);
    const w = VIEWPORT.width * scale, h = VIEWPORT.height * scale;
    const x = (e.clientX - r.left - (r.width - w) / 2) / scale;
    const y = (e.clientY - r.top - (r.height - h) / 2) / scale;
    if (x < 0 || y < 0 || x > VIEWPORT.width || y > VIEWPORT.height) return;
    screen.focus();
    send({ type: 'click', x: Math.round(x), y: Math.round(y) });
  });
  screen.addEventListener('wheel', (e) => {
    if (!mine()) return;
    e.preventDefault();
    send({ type: 'scroll', dy: Math.round(e.deltaY) });
  }, { passive: false });
  screen.addEventListener('keydown', (e) => {
    if (!mine()) return;
    if (KEYS.has(e.key)) { e.preventDefault(); send({ type: 'key', key: e.key }); }
    else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); send({ type: 'text', text: e.key }); }
  });
  const typeIt = async (enter) => {
    const text = typeIn.value;
    if (text) await send({ type: 'text', text });
    if (enter) await send({ type: 'key', key: 'Enter' });
    typeIn.value = '';
  };
  typeBtn.addEventListener('click', () => typeIt(false));
  enterBtn.addEventListener('click', () => typeIt(true));
  typeIn.addEventListener('keydown', (e) => { if (e.key === 'Enter') typeIt(true); });
  return v;
}

const onFrame = (d) => {
  const v = d && views.get(d.card_id);
  if (v) v.onFrame(d);
};

export function attach(opts) {
  injectStyle();
  sock = opts.socket;
  api = opts.api;
  if (sock) sock.on('live_browser_frame', onFrame);
}

export function detach() {
  if (sock) sock.off('live_browser_frame', onFrame);
  for (const v of views.values()) v.destroy();
  views.clear();
  sock = null;
}

/** The card's persistent body: the same element for the same card_id, updated in place. */
export function body(card) {
  injectStyle();
  let v = views.get(card.card_id);
  if (!v) { v = makeView(card.card_id); views.set(card.card_id, v); }
  v.update(card);
  return v.root;
}
