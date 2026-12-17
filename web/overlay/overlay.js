/* OBS Browser Source overlays (v1.3): the bits every overlay page shares.
   Read only: this connects to the "/overlay" socket namespace, listens, and sends nothing
   but "which page am I" (overlay_join). With LUMI_OVERLAY_TOKEN set, the page's own ?token=
   goes along as the socket's auth. */

export const query = new URLSearchParams(location.search);
export const token = query.get('token') || '';

let errorEl = null;
export function showError(message) {
  if (!errorEl) {
    errorEl = document.createElement('div');
    errorEl.className = 'ov-error';
    errorEl.setAttribute('role', 'alert');
    errorEl.dataset.overlayError = '';
    document.body.append(errorEl);
  }
  errorEl.textContent = message;
  errorEl.hidden = false;
}
export function clearError() {
  if (errorEl) errorEl.hidden = true;
}

// The app loads socket.io's client from its CDN too; offline, the copy under web/vendor does.
function loadScript(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement('script');
    s.src = src;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error(src));
    document.head.append(s);
  });
}
export async function loadSocketIO() {
  if (window.io) return window.io;
  try {
    await loadScript('https://cdn.socket.io/4.7.5/socket.io.min.js');
  } catch (_) {
    await loadScript('/web/vendor/node_modules/socket.io-client/dist/socket.io.min.js');
  }
  return window.io;
}

// Readable text on a speaker's colour.
export function inkFor(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
  if (!m) return '#111';
  const n = parseInt(m[1], 16);
  const lin = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
  const L = 0.2126 * lin((n >> 16) & 255) + 0.7152 * lin((n >> 8) & 255) + 0.0722 * lin(n & 255);
  return L > 0.35 ? '#111' : '#fff';
}

export function formatTime(ms) {
  const s = Math.max(0, Math.floor((ms || 0) / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

/* connect(join, handlers) -> socket. `join` is sent on every (re)connect, e.g. {kind:'captions'}. */
export async function connect(join, handlers = {}) {
  let io;
  try {
    io = await loadSocketIO();
  } catch (_) {
    showError('The overlay couldn’t load socket.io (no internet and no copy in web\\vendor).');
    return null;
  }
  const socket = io('/overlay', { auth: { token }, reconnectionDelayMax: 5000 });
  let lostTimer = null;
  socket.on('connect', () => {
    clearTimeout(lostTimer);
    clearError();
    socket.emit('overlay_join', join);
  });
  socket.on('connect_error', (err) => {
    const msg = String((err && err.message) || err || '');
    clearTimeout(lostTimer);
    if (/token/i.test(msg)) showError('Overlay token invalid');
    else if (/off/i.test(msg)) showError('Overlays are turned off (LUMI_OVERLAYS=0).');
    else if (/PC running|network/i.test(msg)) showError(msg);
    else lostTimer = setTimeout(() => showError('Lumi isn’t reachable. Retrying…'), 3000);
  });
  socket.on('disconnect', () => {
    clearTimeout(lostTimer);
    lostTimer = setTimeout(() => showError('Lumi isn’t reachable. Retrying…'), 3000);
  });
  for (const [event, fn] of Object.entries(handlers)) socket.on(event, fn);
  return socket;
}
