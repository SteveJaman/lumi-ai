/* Places: everything you can open from the sidebar or the quick dock, and which of them
 * you keep where.
 *
 *   pinned   (📌)  shows in the sidebar           lumi-nav-pins:<user>
 *   starred  (★)   shows in the quick dock        lumi-dock-pins:<user>
 *
 * Both are ordered lists of place ids, saved per user in localStorage. A place can be in
 * both, one or neither (then it waits under More in each). Pages (Chat, Jobs...) come from
 * web/app.js; quick tools (Screenshots, Files...) from web/activity.js.
 *
 * Moving things: press and hold any place in the sidebar, its More list, the dock or the
 * dock's More panel, and drop it on any of those four (web/pin_lists.js). Dropping on the
 * sidebar pins it there, on the dock stars it, on a More list takes it out of that one;
 * the other list keeps it. In the sidebar, the 📌 button next to each place pins or unpins it
 * with a click; quick access has no buttons, only drag. Each list keeps at least MIN_ITEMS.
 */

import { loadPins, savePins, resetPins } from './pin_lists.js';

export const SIDE_DEFAULT = ['dashboard', 'chat', 'workspace', 'games', 'stage', 'settings'];   // Home, Chat, Workspace, Activities, Studio, Settings
const SIDE_DEFAULT_V2 = ['dashboard', 'chat', 'workspace', 'tasks', 'stage'];
export const DOCK_DEFAULT = ['browser', 'screenshots'];   // short; add more from its More
export const MIN_ITEMS = 1;   // the sidebar and the dock each keep at least this many

const places = new Map();     // id -> { id, label, icon (svg markup), kind: 'page'|'tool', group, open() }
let user = '';
const listeners = new Set();

const sideKey = () => `lumi-nav-pins:${user}`;
const dockKey = () => `lumi-dock-pins:${user}`;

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

/* Lumi 2.0 moved the sidebar to five destinations (Home, Chat, Workspace, Activity, Studio).
 * A sidebar saved before that would hide them, so once per user the saved pins are set to the
 * new default. Changes made after that stick. */
const PRIMARY_APPLIED = () => `lumi-nav-primary-v2:${user}`;
function applyPrimaryOnce() {
  try {
    if (localStorage.getItem(PRIMARY_APPLIED())) return;
    if (localStorage.getItem(sideKey())) savePins(sideKey(), [...SIDE_DEFAULT]);
    localStorage.setItem(PRIMARY_APPLIED(), '1');
  } catch (_) { /* storage off: the default already applies */ }
}

/* The redesign (design/lumi-redesign) has six destinations: Activities and Settings joined, and
 * Tasks moved under Workspace. Once per user, a sidebar still on the five-destination default
 * becomes the new default; a sidebar you arranged yourself is left as it is. */
const SIX_APPLIED = () => `lumi-nav-primary-v3:${user}`;
function applySixOnce() {
  try {
    if (localStorage.getItem(SIX_APPLIED())) return;
    const raw = JSON.parse(localStorage.getItem(sideKey()) || 'null');
    const saved = raw && Array.isArray(raw.ids) ? raw.ids : null;
    if (saved && saved.join() === SIDE_DEFAULT_V2.join()) savePins(sideKey(), [...SIDE_DEFAULT]);
    localStorage.setItem(SIX_APPLIED(), '1');
  } catch (_) { /* storage off: the default already applies */ }
}

export function sidePins() { applyPrimaryOnce(); applySixOnce(); addCodexOnce(); return loadPins(sideKey(), SIDE_DEFAULT, ids()); }

export function dockPins() { return loadPins(dockKey(), DOCK_DEFAULT, ids()); }

export const isPinned = (id) => sidePins().includes(id);
export const isStarred = (id) => dockPins().includes(id);

function put(which, id, index) {
  const cur = (which === 'side' ? sidePins() : dockPins()).filter((x) => x !== id);
  if (index === null) {                                       // take it out
    if (cur.length < MIN_ITEMS) { refused(which); return false; }   // keep at least one
  } else {
    cur.splice(Math.max(0, Math.min(index ?? cur.length, cur.length)), 0, id);
  }
  savePins(which === 'side' ? sideKey() : dockKey(), cur);
  changed();
  return true;
}

/* Taking out the last item is refused; the page shows why (a short note by the list). */
function refused(which) {
  window.dispatchEvent(new CustomEvent('lumi-place-refused', { detail: { which } }));
  const where = which === 'side' ? 'the sidebar' : 'quick access';
  const n = document.createElement('div');
  n.className = 'place-note';
  n.setAttribute('role', 'status');
  n.textContent = `Keep at least one item in ${where}.`;
  document.body.appendChild(n);
  setTimeout(() => n.remove(), 2200);
}
export const isLast = (which, id) => {
  const cur = which === 'side' ? sidePins() : dockPins();
  return cur.length <= MIN_ITEMS && cur.includes(id);
};

export const pin = (id, index) => put('side', id, index);
export const unpin = (id) => put('side', id, null);
export const star = (id, index) => put('dock', id, index);
export const unstar = (id) => put('dock', id, null);
export const togglePin = (id) => (isPinned(id) ? unpin(id) : pin(id));
export const toggleStar = (id) => (isStarred(id) ? unstar(id) : star(id));

export function reset(which) {
  resetPins(which === 'side' ? sideKey() : dockKey());
  changed();
}

/* A drop from pin_lists.enableHoldDrag. Zones: side-pinned, side-more, dock-pinned,
 * dock-more. A zone with data-reverse="1" is drawn bottom-up (the dock grows up from its
 * button), so its DOM index counts from the other end. */
let lastDropZone = null;
export const lastDrop = () => lastDropZone;

export function drop(id, zoneName, index, zoneEl) {
  lastDropZone = zoneName;
  if (zoneName === 'side-pinned') return pin(id, index);
  if (zoneName === 'side-more') return unpin(id);
  if (zoneName === 'dock-pinned') {
    const n = dockPins().filter((x) => x !== id).length;
    return star(id, zoneEl && zoneEl.dataset.reverse ? n - index : index);
  }
  if (zoneName === 'dock-more') return unstar(id);
  return false;
}

export function onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); }
function changed() { for (const fn of [...listeners]) { try { fn(); } catch (e) { console.error('[places]', e); } } }

/* While a drag is on, both menus open so any of the four spots can take the drop. */
export function dragging(on) {
  if (on) lastDropZone = null;
  window.dispatchEvent(new CustomEvent('lumi-place-drag', { detail: { on } }));
}

export const STAR_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5l2.6 5.3 5.8.8-4.2 4.1 1 5.8L12 16.8l-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z"/></svg>';
export const PIN_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 3h6l-1 6 3 3v2H7v-2l3-3zM12 14v7"/></svg>';

/* The 📌 button shown next to a place in the sidebar (and ☆ only if asked for: quick access
 * is filled by dragging). They never start a drag (data-no-drag). */
export function actionButtons(id, { pinButton = true, starButton = false } = {}) {
  const box = document.createElement('span');
  box.className = 'place-acts';
  const p = get(id);
  const name = p ? p.label : id;
  if (starButton) {
    const s = document.createElement('button');
    s.type = 'button';
    s.className = 'place-star' + (isStarred(id) ? ' on' : '');
    s.dataset.noDrag = '1';
    s.innerHTML = STAR_SVG;
    s.title = isStarred(id) ? `Remove ${name} from quick access` : `Add ${name} to quick access`;
    s.setAttribute('aria-label', s.title);
    s.setAttribute('aria-pressed', String(isStarred(id)));
    if (isStarred(id) && isLast('dock', id)) s.title = `${name} is the last item in quick access`;
    s.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); toggleStar(id); });
    box.appendChild(s);
  }
  if (pinButton) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'place-pin' + (isPinned(id) ? ' on' : '');
    b.dataset.noDrag = '1';
    b.innerHTML = PIN_SVG;
    b.title = isPinned(id) ? `Unpin ${name} from the sidebar` : `Pin ${name} to the sidebar`;
    b.setAttribute('aria-label', b.title);
    b.setAttribute('aria-pressed', String(isPinned(id)));
    if (isPinned(id) && isLast('side', id)) b.title = `${name} is the last item in the sidebar`;
    b.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); togglePin(id); });
    box.appendChild(b);
  }
  return box;
}

const STYLE = `
.place-acts { display:inline-flex; align-items:center; gap:2px; margin-left:auto; flex:none; }
.place-acts button { display:grid; place-items:center; width:22px; height:22px; padding:0; border:0; border-radius:6px;
  background:transparent; color:var(--text-mute, #8a94a6); cursor:pointer; opacity:0; transition:opacity .12s, background .12s; }
.place-acts button svg { width:14px; height:14px; fill:none; stroke:currentColor; stroke-width:1.8; stroke-linejoin:round; stroke-linecap:round; }
.place-acts button:hover { background:var(--bg-hover, rgba(127,127,127,.15)); color:var(--text, inherit); }
.place-acts button:focus-visible { opacity:1; outline:2px solid var(--accent); outline-offset:1px; }
.place-star.on { opacity:1; color:#f5b301; }
.place-star.on svg { fill:currentColor; }
.place-pin.on { color:var(--accent); }
.place-pin.on svg { fill:currentColor; }
:is(.nav-row, .gx-row, .gx-cell):is(:hover, :focus-within) .place-acts button { opacity:1; }
@media (hover: none) { .place-acts button { opacity:1; } }
.place-note { position:fixed; left:50%; bottom:24px; transform:translateX(-50%); z-index:9999; padding:8px 14px;
  border-radius:10px; background:var(--bg-elev, #14171d); color:var(--text, #e8ecf3); border:1px solid var(--border, #2a2f3a);
  box-shadow:0 6px 24px rgba(0,0,0,.25); font-size:13px; pointer-events:none; }
`;
(function injectStyle() {
  if (typeof document === 'undefined' || document.getElementById('places-style')) return;
  const s = document.createElement('style');
  s.id = 'places-style';
  s.textContent = STYLE;
  document.head.appendChild(s);
})();
