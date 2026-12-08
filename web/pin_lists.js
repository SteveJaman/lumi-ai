/* Pinned lists you arrange yourself: the sidebar (pinned pages + "More") and the quick dock
 * (pinned tools + "More"). Drag an item with the mouse, or press and hold it (about a third of a
 * second) with a finger,
 * and move it to another spot in the same list or into the other one; let go to drop, Esc to
 * cancel. A plain click still just opens the item. The order is saved per user in
 * localStorage, so a phone and the PC can each keep their own.
 *
 *   loadPins(key, defaults, known)  -> ids in your order (unknown ids dropped)
 *   savePins(key, ids) / resetPins(key)
 *   enableHoldDrag(root, { zones, onDrop, onStart, onEnd })
 *     root:   element that contains every zone (events are delegated from it)
 *     zones:  () => [element with data-zone="..."]; items inside carry data-pin="<id>"
 *     onDrop: (id, zoneName, index, zoneEl) => void   index = position among that zone's items (DOM order)
 */

const HOLD_MS = 320;
const SLOP_PX = 6;

const STYLE = `
.pin-ghost { position:fixed; z-index:2000; pointer-events:none; opacity:.5; transform:translate(-50%,-50%) scale(1.05);
  box-shadow:0 10px 28px rgba(0,0,0,.28); border-radius:10px; background:var(--bg-elev); color:var(--text);
  display:flex; align-items:center; gap:8px; padding:6px 12px; font-size:13px; white-space:nowrap; }
.pin-ghost svg { width:16px; height:16px; flex:none; fill:none; stroke:currentColor; stroke-width:2;
  stroke-linecap:round; stroke-linejoin:round; color:var(--accent); }
.pin-lift { opacity:.35; }
/* where it will land: an item-sized dashed box that pushes the others aside */
.pin-drop { box-sizing:border-box; flex:none; border:2px dashed var(--accent); border-radius:10px;
  background:color-mix(in srgb, var(--accent) 10%, var(--bg-elev, transparent)); pointer-events:none;
  animation:pin-drop-in .14s ease-out; }
@keyframes pin-drop-in { from { opacity:0; transform:scale(.92); } to { opacity:1; transform:none; } }
.pin-zone.pin-over { outline:1px dashed var(--accent); outline-offset:2px; border-radius:10px; }
body.pin-dragging, body.pin-dragging * { cursor:grabbing !important; user-select:none !important; }
.pin-holding { transition:transform .3s ease; transform:scale(.97); }
`;

function injectStyle() {
  if (document.getElementById('pin-style')) return;
  const s = document.createElement('style');
  s.id = 'pin-style';
  s.textContent = STYLE;
  document.head.appendChild(s);
}

export function loadPins(key, defaults, known) {
  const ok = new Set(known);
  let ids = null;
  try {
    const raw = JSON.parse(localStorage.getItem(key) || 'null');
    if (raw && Array.isArray(raw.ids)) ids = raw.ids;
  } catch (_) { /* fall back to the defaults */ }
  const out = [];
  for (const id of ids || defaults) if (ok.has(id) && !out.includes(id)) out.push(id);
  if (!out.length) for (const id of defaults) if (ok.has(id) && !out.includes(id)) out.push(id);   // never empty
  return out;
}

export function savePins(key, ids) {
  try { localStorage.setItem(key, JSON.stringify({ v: 1, ids })); } catch (_) {}
}

export function resetPins(key) {
  try { localStorage.removeItem(key); } catch (_) {}
}

export function enableHoldDrag(root, { zones, onDrop, onStart, onEnd }) {
  injectStyle();
  let hold = null;      // { item, id, x, y, timer, pointerId }
  let drag = null;      // { item, id, ghost, marker, zone, index }

  const items = (zone) => [...zone.querySelectorAll('[data-pin]')].filter((n) => !n.classList.contains('pin-ghost'));

  function cancelHold() {
    if (!hold) return;
    clearTimeout(hold.timer);
    hold.item.classList.remove('pin-holding');
    hold = null;
  }

  function start() {
    const { item, id, x, y, pointerId } = hold;
    hold.item.classList.remove('pin-holding');
    hold = null;
    const ghost = document.createElement('div');
    ghost.className = 'pin-ghost';
    const icon = item.querySelector('svg');
    if (icon) ghost.appendChild(icon.cloneNode(true));
    ghost.appendChild(document.createTextNode((item.dataset.label || item.textContent || '').trim()));
    document.body.appendChild(ghost);
    const marker = document.createElement('div');
    marker.className = 'pin-drop';
    item.classList.add('pin-lift');
    document.body.classList.add('pin-dragging');
    drag = { item, id, ghost, marker, zone: null, index: -1 };
    try { item.setPointerCapture(pointerId); } catch (_) {}
    if (navigator.vibrate) { try { navigator.vibrate(12); } catch (_) {} }
    if (onStart) onStart(id);
    move(x, y);
  }

  function zoneAt(x, y) {
    for (const z of zones()) {
      if (!z || !z.isConnected) continue;
      const r = z.getBoundingClientRect();
      if (r.width && x >= r.left - 8 && x <= r.right + 8 && y >= r.top - 8 && y <= r.bottom + 8) return z;
    }
    return null;
  }

  function move(x, y) {
    drag.ghost.style.left = `${x}px`;
    drag.ghost.style.top = `${y}px`;
    const zone = zoneAt(x, y);
    for (const z of zones()) if (z) z.classList.toggle('pin-over', z === zone);
    if (!zone) {
      drag.marker.remove();
      drag.zone = null;
      drag.index = -1;
      return;
    }
    const list = items(zone).filter((n) => n !== drag.item);
    const cs = getComputedStyle(zone);
    const grid = cs.display.includes('grid');
    // horizontal lists (the phone top bar) compare x, vertical ones y, grids both
    const horiz = cs.flexDirection === 'row';
    let index = list.length;
    for (let i = 0; i < list.length; i++) {
      const r = list[i].getBoundingClientRect();
      const before = grid ? (y < r.top || (y < r.bottom && x < r.left + r.width / 2))
        : horiz ? x < r.left + r.width / 2 : y < r.top + r.height / 2;
      if (before) { index = i; break; }
    }
    // only move the placeholder when the spot changes, so it doesn't flicker or re-animate
    if (zone === drag.zone && index === drag.index && drag.marker.isConnected) return;
    drag.zone = zone;
    drag.index = index;
    const anchor = list[index];
    const host = anchor ? anchor.parentNode : (list.length ? list[list.length - 1].parentNode : zone);
    if (anchor) host.insertBefore(drag.marker, anchor);
    else if (list.length) list[list.length - 1].after(drag.marker);
    else zone.appendChild(drag.marker);
    // the size of the item it stands for: a sibling's height; full width in the sidebar,
    // the dragged pill's width elsewhere (the dock, grids, the phone's top bar)
    const ref = (list[0] || drag.item).getBoundingClientRect();
    const m = drag.marker.style;
    m.height = `${Math.max(28, Math.round(ref.height))}px`;
    const fullRow = !grid && !horiz && zone.dataset.zone && zone.dataset.zone.startsWith('side');
    m.width = fullRow ? '' : `${Math.round(grid ? ref.width : drag.ghost.offsetWidth)}px`;
    m.alignSelf = zone.dataset.reverse ? 'flex-end' : '';
  }

  function finish(drop) {
    const d = drag;
    drag = null;
    d.ghost.remove();
    d.marker.remove();
    d.item.classList.remove('pin-lift');
    document.body.classList.remove('pin-dragging');
    for (const z of zones()) if (z) z.classList.remove('pin-over');
    // the click that ends a drag must not open the item
    const eat = (e) => { e.preventDefault(); e.stopPropagation(); };
    window.addEventListener('click', eat, { capture: true, once: true });
    setTimeout(() => window.removeEventListener('click', eat, { capture: true }), 50);
    if (drop && d.zone) onDrop(d.id, d.zone.dataset.zone, d.index, d.zone);
    if (onEnd) onEnd();
  }

  root.addEventListener('pointerdown', (e) => {
    if (drag || (e.pointerType === 'mouse' && e.button !== 0)) return;
    const item = e.target.closest('[data-pin]');
    if (!item || !root.contains(item) || e.target.closest('[data-no-drag]')) return;
    cancelHold();
    hold = { item, id: item.dataset.pin, x: e.clientX, y: e.clientY, pointerId: e.pointerId,
      pointerType: e.pointerType, timer: setTimeout(start, HOLD_MS) };
    item.classList.add('pin-holding');
  });
  window.addEventListener('pointermove', (e) => {
    if (drag) { e.preventDefault(); move(e.clientX, e.clientY); return; }
    if (hold && Math.hypot(e.clientX - hold.x, e.clientY - hold.y) > SLOP_PX) {
      // a mouse or pen drags as soon as it moves; a finger has to hold first, so it can still scroll
      if (hold.pointerType !== 'touch') {
        clearTimeout(hold.timer);
        start();
        move(e.clientX, e.clientY);
      } else cancelHold();
    }
  });
  window.addEventListener('pointerup', () => { if (drag) finish(true); else cancelHold(); });
  window.addEventListener('pointercancel', () => { if (drag) finish(false); else cancelHold(); });
  window.addEventListener('keydown', (e) => { if (e.key === 'Escape' && drag) { e.preventDefault(); finish(false); } });
  // a finger held still must drag, not scroll or open the long-press menu
  window.addEventListener('touchmove', (e) => { if (drag) e.preventDefault(); }, { passive: false });
  root.addEventListener('contextmenu', (e) => { if (hold || drag) e.preventDefault(); });
  root.addEventListener('dragstart', (e) => { if (e.target.closest && e.target.closest('[data-pin]')) e.preventDefault(); });
}
