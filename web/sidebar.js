/* The sidebar: your chats, and everything else one click away.
 *
 *   New chat, Search chats, Apps, the apps you pinned   renderNav() fills #nav (chats.js draws the chats)
 *   Apps panel     every page and quick tool in named groups; the pin on a tile keeps it in the sidebar
 *   Profile menu   behind your name: profile, Settings, light/dark, what's connected, links, sign out
 *
 * On a phone the ☰ drawer lists the same apps in place of the panel. */

import * as places from './places.js';
import { enableHoldDrag } from './pin_lists.js';

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const svg = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
const APPS_ICON = svg('<rect x="4" y="4" width="6.5" height="6.5" rx="1.6"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.6"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.6"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.6"/>');
const SEARCH_ICON = svg('<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>');

/* Which group an app is drawn in. A page named nowhere here still shows, under More, so a new one
 * can't go missing. Settings has its own way in (the profile menu) and its pages open from there. */
const GROUPS = [
  ['Everyday', ['dashboard', 'chat', 'workspace', 'tasks', 'memory', 'browser', 'games', 'jobs', 'robinhood']],
  ['Lumi and Lux', ['stage', 'personas', 'persona', 'voice', 'stream', 'pipeline']],
  ['AI assistants', ['claude', 'codex']],
];
const ELSEWHERE = ['projects', 'settings', 'models', 'integrations', 'hotkeys', 'instant'];

function groups() {
  const all = places.all();
  const out = GROUPS.map(([name, ids]) => [name, ids.map(places.get).filter(Boolean)]);
  const named = new Set([...ELSEWHERE, ...GROUPS.flatMap(([, ids]) => ids)]);
  out.push(['Quick tools', all.filter((p) => p.kind !== 'page')]);
  out.push(['More', all.filter((p) => p.kind === 'page' && !named.has(p.id))]);
  return out.filter(([, list]) => list.length);
}

/** deps: { nav, view(), canSee(id), search(), editProfile() } */
export function createSidebar(deps) {
  const { nav } = deps;
  let appsBtn = null, pop = null;          // pop: { node, anchor, away, key }

  // ── one floating box at a time: the Apps panel or the profile menu ──
  function close({ focus = false } = {}) {
    if (!pop) return;
    const { node, anchor, away, key, keep } = pop;
    pop = null;
    document.removeEventListener('pointerdown', away, true);
    document.removeEventListener('keydown', key, true);
    if (keep) node.hidden = true; else node.remove();
    const btn = anchor();
    if (btn) { btn.setAttribute('aria-expanded', 'false'); if (focus) btn.focus(); }
  }
  function open(node, anchor, place, keep = false) {
    close();
    if (!keep) document.body.appendChild(node);
    node.hidden = false;
    const away = (e) => { if (!node.contains(e.target) && !anchor()?.contains(e.target)) close(); };
    const key = (e) => { if (e.key === 'Escape') { e.stopPropagation(); close({ focus: true }); } };
    document.addEventListener('pointerdown', away, true);
    document.addEventListener('keydown', key, true);
    anchor()?.setAttribute('aria-expanded', 'true');
    pop = { node, anchor, away, key, keep, place };
    place();
  }
  window.addEventListener('resize', () => { if (pop) pop.place(); });

  // ── apps ──
  function link(p, cls) {
    let n;
    if (p.kind === 'page') {               // a real link: middle-click and the hashchange route work
      n = el('a', cls);
      n.href = `#/${p.id}`;
      n.dataset.view = p.id;
      n.draggable = false;
      if (p.id === deps.view()) { n.classList.add('active'); n.setAttribute('aria-current', 'page'); }
    } else {
      n = el('button', cls);
      n.type = 'button';
      n.addEventListener('click', () => p.open());
    }
    n.innerHTML = p.icon;
    n.append(el('span', '', p.label));
    return n;
  }
  function row(p) {
    const r = el('div', 'nav-row');
    r.dataset.pin = p.id;
    r.dataset.label = p.label;
    const a = link(p, 'nav-item');
    a.title = p.label;
    a.setAttribute('aria-label', p.label);
    r.append(a, places.actionButtons(p.id));
    return r;
  }
  function fillApps(node) {
    node.replaceChildren(...groups().map(([name, list]) => {
      const s = el('section', 'apps-group');
      const grid = el('div', 'apps-grid');
      for (const p of list) {
        const cell = el('div', 'apps-cell gx-cell');
        cell.append(link(p, 'apps-item'), places.actionButtons(p.id));
        grid.append(cell);
      }
      s.append(el('h3', '', name), grid);
      return s;
    }));
  }
  function toggleApps() {
    if (pop && pop.node.classList.contains('apps-panel')) { close({ focus: true }); return; }
    const node = el('div', 'apps-panel');
    node.setAttribute('role', 'dialog');
    node.setAttribute('aria-label', 'Apps');
    fillApps(node);
    node.addEventListener('click', (e) => { if (e.target.closest('.apps-item')) close(); });
    open(node, () => appsBtn, () => {
      const side = nav.closest('.sidebar').getBoundingClientRect(), r = appsBtn.getBoundingClientRect();
      node.style.left = `${side.right + 8}px`;
      node.style.maxHeight = `${innerHeight - 24}px`;
      node.style.top = `${Math.max(12, Math.min(r.top, innerHeight - node.offsetHeight - 12))}px`;
    });
    (node.querySelector('.apps-item.active') || node.querySelector('.apps-item')).focus({ preventScroll: true });
  }

  function mark() {
    const view = deps.view();
    const pinned = places.sidePins();
    if (appsBtn) appsBtn.classList.toggle('active', !['chat', ...ELSEWHERE].includes(view) && !pinned.includes(view));
    nav.querySelectorAll('.nav-item[data-view]').forEach((n) => {
      const on = n.dataset.view === view;
      n.classList.toggle('active', on);
      if (on) n.setAttribute('aria-current', 'page'); else n.removeAttribute('aria-current');
    });
    const me = document.getElementById('user-me');
    if (me) me.classList.toggle('active', ELSEWHERE.includes(view) && view !== 'projects');
  }

  function render() {
    const button = (cls, icon, label, run) => {
      const b = el('button', `nav-item ${cls}`);
      b.type = 'button';
      b.title = label;
      b.setAttribute('aria-label', label);
      b.innerHTML = icon;
      b.append(el('span', '', label));
      b.addEventListener('click', run);
      return b;
    };
    appsBtn = button('nav-apps', APPS_ICON, 'Apps', toggleApps);
    appsBtn.setAttribute('aria-haspopup', 'dialog');
    appsBtn.setAttribute('aria-expanded', String(!!pop && pop.node.classList.contains('apps-panel')));

    const pins = el('div', 'nav-pins pin-zone');
    pins.dataset.zone = 'side-pinned';
    pins.append(...places.sidePins().map((id) => row(places.get(id))));

    const all = el('div', 'nav-all');      // the phone's drawer
    for (const [name, list] of groups()) all.append(el('div', 'nav-label', name), ...list.map((p) => link(p, 'nav-item')));

    nav.replaceChildren(button('nav-search', SEARCH_ICON, 'Search chats', deps.search), appsBtn, pins, all);
    if (pop && pop.node.classList.contains('apps-panel')) {   // a pin changed while it's open
      const at = pop.node.scrollTop;
      const pinId = document.activeElement?.closest('.apps-cell')?.querySelector('.apps-item')?.textContent;
      fillApps(pop.node);
      pop.node.scrollTop = at;
      if (pinId) [...pop.node.querySelectorAll('.apps-cell')].find((c) => c.querySelector('.apps-item').textContent === pinId)?.querySelector('.place-pin')?.focus();
    }
    mark();
  }

  // ── you ──
  function mountMenu() {
    const me = document.getElementById('user-me'), box = document.getElementById('me-menu');
    if (!me || !box) return;
    document.body.appendChild(box);        // the sidebar's blur would trap a fixed box inside it
    box.querySelector('[data-act="settings"]').hidden = !deps.canSee('settings');
    box.addEventListener('click', (e) => {
      const b = e.target.closest('[data-act]');
      if (!b) return;
      if (b.dataset.act === 'theme') return;           // stays open, so you can see it change
      close();
      if (b.dataset.act === 'profile') deps.editProfile();
    });
    me.addEventListener('click', () => {
      if (pop && pop.node === box) { close({ focus: true }); return; }
      open(box, () => me, () => {
        const r = me.getBoundingClientRect();
        box.style.left = `${Math.max(8, Math.min(r.left, innerWidth - box.offsetWidth - 8))}px`;
        box.style.top = `${r.top - box.offsetHeight - 8 > 8 ? r.top - box.offsetHeight - 8 : Math.min(r.bottom + 8, innerHeight - box.offsetHeight - 8)}px`;
      }, true);
      box.querySelector('[data-act]').focus({ preventScroll: true });
    });
  }

  mountMenu();
  places.onChange(render);
  enableHoldDrag(nav, {
    zones: () => [...document.querySelectorAll('[data-zone]')],
    onStart: () => { close(); places.dragging(true); },
    onEnd: () => places.dragging(false),
    onDrop: (id, zone, index, zoneEl) => places.drop(id, zone, index, zoneEl),
  });
  return { render, mark, close };
}
