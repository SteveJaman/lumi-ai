/* Places: everything you can open from the sidebar, and which of them you pinned there.
 *
 * Pages (Chat, Jobs...) come from web/app.js; desk tools (Screenshots, Files...) from
 * web/activity.js. Every one is in the Apps panel (web/sidebar.js); the pin next to it keeps it in
 * the sidebar too, where a press and hold drags it into another order (web/pin_lists.js). The pins
 * are an ordered list of ids, saved per user in localStorage as lumi-nav-pins:<user>.
 */

import { loadPins, savePins } from './pin_lists.js';

export const SIDE_DEFAULT = [];   // the sidebar is your chats; apps join it when you pin them
const OLD_PRIMARY = ['dashboard', 'chat', 'workspace', 'games', 'stage', 'settings', 'tasks'];

const places = new Map();     // id -> { id, label, icon (svg markup), kind: 'page'|'tool', group, open() }
let user = '';
const listeners = new Set();

const sideKey = () => `lumi-nav-pins:${user}`;

export function setUser(name) { user = name || ''; }

export function register(list) {
  for (const p of list) places.set(p.id, p);
  changed();
}

export const get = (id) => places.get(id);
export const all = () => [...places.values()];
export const ids = () => [...places.keys()];

/* Codex came after many sidebars were saved: once per user, a saved sidebar that has Claude gets
 * Codex right after it (the two share the AI assistants section). Unpinning it later sticks. */
const CODEX_ADDED = () => `lumi-nav-codex-added:${user}`;
function addCodexOnce() {
  try {
    if (!places.has('codex') || localStorage.getItem(CODEX_ADDED())) return;
    const raw = JSON.parse(localStorage.getItem(sideKey()) || 'null');
    if (raw && Array.isArray(raw.ids) && raw.ids.includes('claude') && !raw.ids.includes('codex')) {
      const ids = [...raw.ids];
      ids.splice(ids.indexOf('claude') + 1, 0, 'codex');
      savePins(sideKey(), ids);
    }
    localStorage.setItem(CODEX_ADDED(), '1');
  } catch (_) { /* storage off: nothing to move */ }
}

/* The sidebar became chats first: every page now opens from Apps. Once per user, the old main
 * destinations leave the saved pins; anything else you pinned yourself stays. */
const CHATS_FIRST = () => `lumi-nav-chats-first:${user}`;
function applyChatsFirstOnce() {
  try {
    if (localStorage.getItem(CHATS_FIRST())) return;
    const raw = JSON.parse(localStorage.getItem(sideKey()) || 'null');
    if (raw && Array.isArray(raw.ids)) savePins(sideKey(), raw.ids.filter((id) => !OLD_PRIMARY.includes(id)));
    localStorage.setItem(CHATS_FIRST(), '1');
  } catch (_) { /* storage off: the default already applies */ }
}

export function sidePins() { applyChatsFirstOnce(); addCodexOnce(); return loadPins(sideKey(), SIDE_DEFAULT, ids()); }

export const isPinned = (id) => sidePins().includes(id);

function put(id, index) {                 // index null takes it out
  const cur = sidePins().filter((x) => x !== id);
  if (index !== null) cur.splice(Math.max(0, Math.min(index ?? cur.length, cur.length)), 0, id);
  savePins(sideKey(), cur);
  changed();
  return true;
}

export const pin = (id, index) => put(id, index);
export const unpin = (id) => put(id, null);
export const togglePin = (id) => (isPinned(id) ? unpin(id) : pin(id));

/* A drop from pin_lists.enableHoldDrag; the sidebar's pins are the only zone. */
export function drop(id, zoneName, index) {
  return zoneName === 'side-pinned' ? pin(id, index) : false;
}

export function onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); }
function changed() { for (const fn of [...listeners]) { try { fn(); } catch (e) { console.error('[places]', e); } } }

export const PIN_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 3h6l-1 6 3 3v2H7v-2l3-3zM12 14v7"/></svg>';

/* The pin button shown next to a place. It never starts a drag (data-no-drag). */
export function actionButtons(id) {
  const box = document.createElement('span');
  box.className = 'place-acts';
  const p = get(id), name = p ? p.label : id, on = isPinned(id);
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'place-pin' + (on ? ' on' : '');
  b.dataset.noDrag = '1';
  b.innerHTML = PIN_SVG;
  b.title = on ? `Unpin ${name} from the sidebar` : `Pin ${name} to the sidebar`;
  b.setAttribute('aria-label', b.title);
  b.setAttribute('aria-pressed', String(on));
  b.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); togglePin(id); });
  box.appendChild(b);
  return box;
}

const STYLE = `
.place-acts { display:inline-flex; align-items:center; gap:2px; margin-left:auto; flex:none; }
.place-acts button { display:grid; place-items:center; width:22px; height:22px; padding:0; border:0; border-radius:6px;
  background:transparent; color:var(--text-mute, #8a94a6); cursor:pointer; opacity:0; transition:opacity .12s, background .12s; }
.place-acts button svg { width:14px; height:14px; fill:none; stroke:currentColor; stroke-width:1.8; stroke-linejoin:round; stroke-linecap:round; }
.place-acts button:hover { background:var(--bg-hover, rgba(127,127,127,.15)); color:var(--text, inherit); }
.place-acts button:focus-visible { opacity:1; outline:2px solid var(--accent); outline-offset:1px; }
.place-pin.on { color:var(--accent); }
.place-pin.on svg { fill:currentColor; }
:is(.nav-row, .apps-cell):is(:hover, :focus-within) .place-acts button { opacity:1; }
@media (hover: none) { .place-acts button { opacity:1; } }
`;
(function injectStyle() {
  if (typeof document === 'undefined' || document.getElementById('places-style')) return;
  const s = document.createElement('style');
  s.id = 'places-style';
  s.textContent = STYLE;
  document.head.appendChild(s);
})();
