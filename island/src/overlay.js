// Desktop overlay page: draws what Lumi sends for a desktop action (modules/desktop_overlay.py).
// Events arrive as a JSON string from the Rust side (overlay_show -> "overlay-annotation").
// Coordinates are screen pixels; the window sits on the primary monitor, so they are divided by
// the device pixel ratio to land in CSS pixels. Only the events are read: nothing is clicked here.
(function () {
  const layer = document.getElementById('layer');
  const items = new Map(); // id -> element
  const ratio = window.devicePixelRatio || 1;

  function place(el, a) {
    if (a.kind === 'box') {
      el.className = 'ann-box';
      el.style.left = (a.x / ratio) + 'px';
      el.style.top = (a.y / ratio) + 'px';
      el.style.width = (a.w / ratio) + 'px';
      el.style.height = (a.h / ratio) + 'px';
      if (a.label) {
        const tag = document.createElement('div');
        tag.className = 'ann-label';
        tag.textContent = a.label;
        tag.style.left = '0';
        tag.style.top = '-30px';
        el.appendChild(tag);
      }
    } else {
      el.className = 'ann-status';
      el.textContent = a.label || '';
    }
  }

  function show(a) {
    if (!a || typeof a.id !== 'number') return;
    if (a.kind !== 'box' && a.kind !== 'status') return;
    let el = items.get(a.id);
    if (!el) {
      el = document.createElement('div');
      items.set(a.id, el);
      layer.appendChild(el);
    }
    el.textContent = '';
    place(el, a);
  }

  function clear(id) {
    const el = items.get(id);
    if (el) { el.remove(); items.delete(id); }
  }

  function onPayload(raw) {
    let msg;
    try { msg = typeof raw === 'string' ? JSON.parse(raw) : raw; } catch (_) { return; }
    if (!msg) return;
    if (msg.type === 'overlay_annotation') show(msg);
    else if (msg.type === 'overlay_annotation_clear') clear(msg.id);
  }

  const tauri = window.__TAURI__;
  if (tauri && tauri.event && tauri.event.listen) {
    tauri.event.listen('overlay-annotation', (e) => onPayload(e.payload));
  }
  window.lumiOverlay = { onPayload, items };
})();
