/* ============================================================
   Lumi's avatar in the chat while VTube Studio is down (v1.0.1).

   VTube Studio is where she normally lives. When it's closed or the
   connection drops (modules/vtubeStudio.py pushes "vts_status"), a small
   panel slides into the chat with her Live2D model (web/live2d-stage.js)
   or VRM (web/vrm-stage.js), driven by the same motion frames. When VTS
   connects again the panel goes away. Close hides it for this tab.

   Nothing shows when there's no model on this PC, when VTS is turned off
   in Lumi (state "skipped": you don't use it), at boot before the first
   connect, or on a remote device (the avatar files are host only).

   start(host, { socket }) -> stop()
   ============================================================ */

const DISMISS_KEY = 'lumi.vtsFallback.dismissed';

// Down means: the connection failed, or it dropped and is retrying. Not the first connect at boot.
export function vtsDown(st) {
  if (!st || st.connected) return false;
  if (st.state === 'error') return true;
  return st.state === 'loading' && /^reconnecting/.test(st.detail || '');
}

async function hasModel() {
  for (const url of ['/api/avatar/live2d/status', '/api/avatar/status']) {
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
  let cleanup = null;
  let stopped = false;
  let modelKnown = null;           // null: not asked yet

  async function show() {
    if (panel || stopped || sessionStorage.getItem(DISMISS_KEY)) return;
    if (modelKnown === null) modelKnown = await hasModel();
    if (!modelKnown || panel || stopped) return;
    panel = document.createElement('aside');
    panel.className = 'vts-fallback';
    panel.setAttribute('aria-label', 'Lumi’s avatar while VTube Studio is offline');
    panel.innerHTML = `
      <div class="vts-fallback-head">
        <span class="vts-fallback-note">VTube Studio is offline</span>
        <button type="button" class="vts-fallback-close" aria-label="Hide the avatar">×</button>
      </div>
      <div class="vts-fallback-stage"></div>`;
    panel.querySelector('.vts-fallback-close').addEventListener('click', () => {
      sessionStorage.setItem(DISMISS_KEY, '1');
      hide();
    });
    host.append(panel);
    requestAnimationFrame(() => panel && panel.classList.add('is-in'));
    const stage = panel.querySelector('.vts-fallback-stage');
    try {
      const [live2d, vrm] = await Promise.all([import('/web/live2d-stage.js'), import('/web/vrm-stage.js')]);
      if (!panel || panel.querySelector('.vts-fallback-stage') !== stage) return;
      cleanup = await live2d.mount(stage, { socket });
      if (cleanup === null) cleanup = await vrm.mount(stage);
      if (!panel) { if (typeof cleanup === 'function') cleanup(); cleanup = null; }
    } catch (_) {
      stage.textContent = 'The avatar couldn’t load.';
    }
  }

  function hide() {
    if (typeof cleanup === 'function') { try { cleanup(); } catch (_) { /* gone anyway */ } }
    cleanup = null;
    if (panel) { panel.remove(); panel = null; }
  }

  function apply(st) {
    if (stopped) return;
    if (vtsDown(st)) show(); else hide();
  }

  const onStatus = (st) => apply(st);
  if (socket) socket.on('vts_status', onStatus);
  // Where things stand now (the push only says when it changes).
  fetch('/api/status', { credentials: 'same-origin', cache: 'no-store' })
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => {
      const v = d && d.boot && d.boot.vts;
      if (v) apply({ state: v.state, detail: v.detail, connected: v.state === 'ready' });
    })
    .catch(() => {});

  return () => {
    stopped = true;
    if (socket) socket.off('vts_status', onStatus);
    hide();
  };
}
