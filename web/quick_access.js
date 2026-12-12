/* Quick access: a drawer from the quick dock (or Ctrl+Shift+O) with the everyday desk tools that
 * used to crowd the dashboard: the screenshot shelf, the file shelf (drop, convert, find a file),
 * clipboard history and the Connections checklist. Host tabs only. The cards themselves come
 * from activity.js (mountActivity, kind 'quick'); they mount when the drawer opens and are torn
 * down when it closes, so a closed drawer costs nothing.
 */

import { mountActivity } from './activity.js';

const STYLE = `
.qa-drawer { position:fixed; top:0; right:0; bottom:0; width:min(440px, 100vw); z-index:900;
  display:flex; flex-direction:column; background:var(--bg-elev); color:var(--text);
  border-left:1px solid var(--border); box-shadow:0 12px 40px rgba(0,0,0,.25);
  transform:translateX(100%); transition:transform .34s cubic-bezier(.22, 1.2, .36, 1); }
.qa-drawer.open { transform:none; }
.qa-drawer[hidden] { display:none; }
.qa-head { display:flex; align-items:center; justify-content:space-between; gap:8px;
  padding:16px 18px; border-bottom:1px solid var(--border); }
.qa-title { font-size:16px; font-weight:650; }
.qa-sub { font-size:12.5px; color:var(--text-mute); margin-top:2px; }
.qa-body { flex:1; overflow-y:auto; overflow-x:hidden; padding:14px 16px 24px; }
.qa-body .act-card { min-width:0; }
.qa-body .act { margin-bottom:12px; }
.qa-body .act-shelf img { width:112px; height:70px; }
.qa-body .qa-flash { box-shadow:0 0 0 2px var(--accent); transition:box-shadow .3s ease; }
.qa-scrim { position:fixed; inset:0; z-index:899; background:rgba(0,0,0,.18); }
.qa-scrim[hidden] { display:none; }
.qa-scrim:not([hidden]) { animation:qa-fade .25s ease; }
@keyframes qa-fade { from { opacity:0; } }
@media (prefers-reduced-motion: reduce) { .qa-drawer { transition:none; } .qa-scrim:not([hidden]) { animation:none; } }
`;

let ctx = null;
let drawer = null, scrim = null, body = null, teardown = null, opener = null;

function build() {
  if (!document.getElementById('qa-style')) {
    const s = document.createElement('style');
    s.id = 'qa-style';
    s.textContent = STYLE;
    document.head.appendChild(s);
  }
  scrim = document.createElement('div');
  scrim.className = 'qa-scrim';
  scrim.hidden = true;
  scrim.addEventListener('click', close);

  drawer = document.createElement('aside');
  drawer.className = 'qa-drawer';
  drawer.id = 'quick-access';
  drawer.hidden = true;
  drawer.setAttribute('role', 'dialog');
  drawer.setAttribute('aria-modal', 'false');
  drawer.setAttribute('aria-labelledby', 'qa-title');

  const head = document.createElement('div');
  head.className = 'qa-head';
  const titles = document.createElement('div');
  const t = document.createElement('div');
  t.className = 'qa-title';
  t.id = 'qa-title';
  t.textContent = 'Quick access';
  const sub = document.createElement('div');
  sub.className = 'qa-sub';
  sub.textContent = 'Screenshots, files, clipboard and connections · Ctrl+Shift+O';
  titles.append(t, sub);
  const x = document.createElement('button');
  x.className = 'btn btn-ghost btn-sm';
  x.type = 'button';
  x.textContent = '✕';
  x.title = 'Close (Esc)';
  x.setAttribute('aria-label', 'Close quick access');
  x.addEventListener('click', close);
  head.append(titles, x);

  body = document.createElement('div');
  body.className = 'qa-body';
  drawer.append(head, body);
  document.body.append(scrim, drawer);
}

export function isOpen() { return !!drawer && !drawer.hidden; }

/* open(section?): 'screenshots' | 'files' | 'clipboard' | 'connections' scrolls to that card. */
export function open(section) {
  if (!ctx) return;
  if (!drawer) build();
  if (section) reveal(section);
  if (isOpen()) return;
  opener = document.activeElement;
  drawer.hidden = false;
  scrim.hidden = false;
  requestAnimationFrame(() => drawer.classList.add('open'));
  teardown = mountActivity(body, { api: ctx.api, socket: ctx.socket, csrf: ctx.csrf, kind: 'quick' });
  syncButton(true);
  drawer.querySelector('.qa-head button').focus();
}

export function close() {
  if (!isOpen()) return;
  drawer.classList.remove('open');
  drawer.hidden = true;
  scrim.hidden = true;
  if (teardown) { try { teardown(); } catch (_) {} teardown = null; }
  body.innerHTML = '';
  syncButton(false);
  if (opener && opener.focus) opener.focus();
}

export function toggle() { if (isOpen()) close(); else open(); }

function reveal(section, tries = 0) {
  const card = body && body.querySelector(`[data-qa="${section}"]`);
  if (!card) { if (tries < 20) setTimeout(() => reveal(section, tries + 1), 100); return; }
  card.scrollIntoView({ block: 'start', behavior: 'smooth' });
  card.classList.add('qa-flash');
  setTimeout(() => card.classList.remove('qa-flash'), 1200);
}

function syncButton(on) {
  document.body.classList.toggle('qa-open', on);
  const b = document.getElementById('nav-quick');
  if (b) { b.classList.toggle('active', on); b.setAttribute('aria-expanded', String(on)); }
}

/* init({api, socket, csrf}) once the shell is up (host tabs only). */
export function init(options) {
  ctx = options;
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && isOpen()) { e.preventDefault(); close(); return; }
    if (e.ctrlKey && e.shiftKey && !e.altKey && e.key.toLowerCase() === 'o') { e.preventDefault(); toggle(); }
  });
}
