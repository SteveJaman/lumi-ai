/* ============================================================
   The sisters' avatars in the chat while VTube Studio is down (v1.0.1,
   two slots since v1.1.2).

   VTube Studio is where they normally live: Lumi's on port 8001, Lux's
   own on 8002 (modules/vtubeStudio.py). When one is closed or its
   connection drops (the server pushes "vts_status" for Lumi's and
   "vts_lux_status" for Lux's), a small panel slides into the chat with
   that sister's Live2D model (web/live2d-stage.js; Lumi can also use a
   VRM, web/vrm-stage.js), driven by her own motion frames: each mouth
   moves only on her own lines. When VTS connects again her slot goes.
   Close hides the panel for this tab.

   Lux's slot shows only while she's in the chat (Duo, or Lux has it),
   and only when her model folder is set (data/avatars/live2d_lux.json).

   Nothing shows when there's no model on this PC, when VTS is turned off
   in Lumi (state "skipped": you don't use it), at boot before the first
   connect, or on a remote device (the avatar files are host only).

   start(host, { socket }) -> stop()
   ============================================================ */

const DISMISS_KEY = 'lumi.vtsFallback.dismissed';
const NAMES = { lumi: 'Lumi', lux: 'Lux' };
const ORDER = ['lumi', 'lux'];

// Down means: the connection failed, or it dropped and is retrying. Not the first connect at boot.
export function vtsDown(st) {
  if (!st || st.connected) return false;
  if (st.state === 'error') return true;
  return st.state === 'loading' && /^reconnecting/.test(st.detail || '');
}

// Which slots to show: Lumi's whenever her VTS is down; Lux's when hers is down and she's in the chat.
export function slotsFor({ lumiDown, luxDown, mode }) {
  const out = [];
  if (lumiDown) out.push('lumi');
  if (luxDown && (mode === 'duo' || mode === 'shadow')) out.push('lux');
  return out;
}

async function hasModel(who) {
  const urls = who === 'lux'
    ? ['/api/avatar/live2d/lux/status']
    : ['/api/avatar/live2d/status', '/api/avatar/status'];
  for (const url of urls) {
    try {
      const r = await fetch(url, { credentials: 'same-origin', cache: 'no-store' });
      if (r.ok && (await r.json()).model) return true;
    } catch (_) { /* next */ }
  }
  return false;
}

export function start(host, { socket } = {}) {
  if (!host) return () => {};
  let panel = null;
  let stopped = false;
  const view = { lumiDown: false, luxDown: false, mode: 'lumi' };
  const models = {};              // who -> true/false once asked
  const slots = new Map();        // who -> { el, cleanup }
  let drawing = Promise.resolve();

  function note() {
    const down = [...slots.keys()];
    if (down.length === 1 && down[0] === 'lux') return 'Lux’s VTube Studio is offline';
    return 'VTube Studio is offline';
  }

  function ensurePanel() {
    if (panel) return panel;
    panel = document.createElement('aside');
    panel.className = 'vts-fallback';
    panel.setAttribute('aria-label', 'Avatars while VTube Studio is offline');
    panel.innerHTML = `
      <div class="vts-fallback-head">
        <span class="vts-fallback-note"></span>
        <button type="button" class="vts-fallback-close" aria-label="Hide the avatars">×</button>
      </div>
      <div class="vts-fallback-slots"></div>`;
    panel.querySelector('.vts-fallback-close').addEventListener('click', () => {
      sessionStorage.setItem(DISMISS_KEY, '1');
      removeAll();
    });
    host.append(panel);
    requestAnimationFrame(() => panel && panel.classList.add('is-in'));
    return panel;
  }

  async function mountSlot(who) {
    const p = ensurePanel();
    const el = document.createElement('figure');
    el.className = 'vts-fallback-slot';
    el.dataset.who = who;
    el.innerHTML = `<div class="vts-fallback-stage"></div><figcaption class="vts-fallback-name">${NAMES[who]}</figcaption>`;
    const box = p.querySelector('.vts-fallback-slots');
    const after = ORDER.slice(ORDER.indexOf(who) + 1).map((w) => slots.get(w)?.el).find(Boolean);
    box.insertBefore(el, after || null);
    const slot = { el, cleanup: null };
    slots.set(who, slot);
    layout();
    const stage = el.querySelector('.vts-fallback-stage');
    try {
      const live2d = await import('/web/live2d-stage.js');
      // One canvas for both sisters (the Live2D plugin can't draw on a second one): the slot row.
      let cleanup = await live2d.mount(stage, { socket, who, scene: box });
      if (cleanup === null && who === 'lumi') cleanup = await (await import('/web/vrm-stage.js')).mount(stage);
      if (slots.get(who) !== slot) { if (typeof cleanup === 'function') cleanup(); return; }
      slot.cleanup = cleanup;
    } catch (_) {
      stage.textContent = 'The avatar couldn’t load.';
    }
  }

  function unmountSlot(who) {
    const slot = slots.get(who);
    if (!slot) return;
    slots.delete(who);
    if (typeof slot.cleanup === 'function') { try { slot.cleanup(); } catch (_) { /* gone anyway */ } }
    slot.el.remove();
    if (!slots.size && panel) { panel.remove(); panel = null; }
    layout();
  }

  function removeAll() {
    [...slots.keys()].forEach(unmountSlot);
    if (panel) { panel.remove(); panel = null; }
    mark();
  }

  function mark() {      // the chat makes room for the panel (no reliance on :has())
    host.classList.toggle('has-vts-fallback', !!panel);
    host.classList.toggle('has-vts-two', !!panel && slots.size > 1);
  }

  function layout() {
    mark();
    if (!panel) return;
    panel.classList.toggle('is-two', slots.size > 1);
    panel.querySelector('.vts-fallback-note').textContent = note();
  }

  async function draw() {
    if (stopped) return;
    const want = sessionStorage.getItem(DISMISS_KEY) ? [] : slotsFor(view);
    for (const who of want) {
      if (!(who in models)) models[who] = await hasModel(who);
      if (stopped) return;
    }
    const show = want.filter((w) => models[w]);
    [...slots.keys()].filter((w) => !show.includes(w)).forEach(unmountSlot);
    for (const who of show) if (!slots.has(who)) await mountSlot(who);
  }

  // One redraw at a time, in order: a slot never mounts twice.
  const redraw = () => { drawing = drawing.then(draw, draw); return drawing; };

  const onLumi = (st) => { view.lumiDown = vtsDown(st); redraw(); };
  const onLux = (st) => { view.luxDown = vtsDown(st); redraw(); };
  const onMode = (e) => { view.mode = (e && e.detail && e.detail.mode) || 'lumi'; redraw(); };
  if (socket) { socket.on('vts_status', onLumi); socket.on('vts_lux_status', onLux); }
  window.addEventListener('lumi:chatmode', onMode);
  // Where things stand now (the pushes only say when something changes).
  fetch('/api/status', { credentials: 'same-origin', cache: 'no-store' })
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => {
      if (!d || stopped) return;
      const v = d.boot && d.boot.vts;
      if (v) view.lumiDown = vtsDown({ state: v.state, detail: v.detail, connected: v.state === 'ready' });
      if (d.vts_lux) view.luxDown = vtsDown(d.vts_lux);
      if (d.chat_mode) view.mode = d.chat_mode;
      redraw();
    })
    .catch(() => {});

  return () => {
    stopped = true;
    if (socket) { socket.off('vts_status', onLumi); socket.off('vts_lux_status', onLux); }
    window.removeEventListener('lumi:chatmode', onMode);
    removeAll();
  };
}
