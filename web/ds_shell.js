/* Shell pieces of the 2026 design system (web/themes/ds.css). They only show while a
 * theme with "ds": true is active (html[data-ds]); with any other theme the old sidebar
 * footer is untouched.
 *
 *   - a collapse button on the brand row (remembered in localStorage 'lumi-side-collapsed')
 *   - footer option B: the profile button opens a menu with VTube / Mic / Ollama status,
 *     privacy, light/dark, edit profile, GitHub and sign out; a dot on your picture shows
 *     the worst status at a glance
 *   - the top bar: the Spotify mini player moves there; the Quick menu is added by
 *     activity.initQuickClaude
 * Everything is built with DOM calls and textContent.
 */

const SIDE_KEY = 'lumi-side-collapsed';
const ds = () => document.documentElement.hasAttribute('data-ds');
const SERVICES = [['dot-vts', 'VTube Studio'], ['dot-mic', 'Microphone'], ['dot-ollama', 'Ollama']];

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}
const stateOf = (dot) => (!dot ? '' : dot.classList.contains('err') ? 'err' : dot.classList.contains('warn') ? 'warn' : dot.classList.contains('ok') ? 'ok' : '');
const WORD = { ok: 'Ready', warn: 'Loading', err: 'Problem', '': 'Off' };

let built = false;

export function initShell({ openProfile } = {}) {
  if (built) return;
  built = true;
  collapseButton();
  profileMenu(openProfile);
  topBar();
}

function collapseButton() {
  const brand = document.querySelector('.sidebar .brand');
  if (!brand) return;
  const b = el('button', 'ds-collapse');
  b.type = 'button';
  b.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"></rect><path d="M9 4v16"></path></svg>';
  const set = (on) => {
    document.body.classList.toggle('ds-collapsed', on);
    b.setAttribute('aria-label', on ? 'Expand sidebar' : 'Collapse sidebar');
    b.title = on ? 'Expand sidebar' : 'Collapse sidebar';
    b.setAttribute('aria-expanded', String(!on));
    // collapsed nav: the label becomes the tooltip
    document.querySelectorAll('.sidebar .nav-item').forEach((n) => {
      const label = (n.querySelector('span') || n).textContent.trim();
      if (on) { n.title = label; n.setAttribute('aria-label', label); } else if (n.title === label) n.removeAttribute('title');
    });
  };
  let on = false;
  try { on = localStorage.getItem(SIDE_KEY) === '1'; } catch (_) {}
  set(on);
  b.addEventListener('click', () => {
    on = !document.body.classList.contains('ds-collapsed');
    set(on);
    try { localStorage.setItem(SIDE_KEY, on ? '1' : '0'); } catch (_) {}
  });
  brand.appendChild(b);
}

function profileMenu(openProfile) {
  const me = document.getElementById('user-me');
  const footer = document.querySelector('.sidebar-footer');
  if (!me || !footer) return;
  me.style.position = 'relative';
  const health = el('span', 'ds-health');
  health.setAttribute('aria-hidden', 'true');
  me.appendChild(health);
  const sub = me.querySelector('.user-me__sub');
  const subText = sub ? sub.textContent : '';

  const menu = el('div', 'ds-menu');
  menu.id = 'ds-menu';
  menu.hidden = true;
  menu.setAttribute('role', 'menu');
  menu.setAttribute('aria-label', 'Account and status');
  footer.appendChild(menu);

  const rows = SERVICES.map(([id, label]) => {
    const row = el('div', 'ds-menu__row');
    row.setAttribute('role', 'presentation');
    const state = el('span', 'ds-menu__state');
    row.append(el('span', '', label), state);
    menu.appendChild(row);
    return { id, state };
  });
  const local = el('div', 'ds-menu__local');
  menu.appendChild(local);
  menu.appendChild(el('div', 'ds-menu__sep'));
  const item = (label, act, fn, cls = '') => {
    const b = el('button', `ds-menu__item ${cls}`.trim(), label);
    b.type = 'button';
    b.dataset.act = act;
    b.setAttribute('role', 'menuitem');
    b.addEventListener('click', () => { close(); fn(); });
    menu.appendChild(b);
    return b;
  };
  item('Edit profile', 'profile', () => openProfile && openProfile());
  const mode = item('Dark mode', 'mode', () => document.getElementById('theme-toggle')?.click());
  item('Appearance and themes', 'themes', () => { location.hash = '#/settings'; });
  const gh = el('a', 'ds-menu__item', 'Source on GitHub');
  gh.href = 'https://github.com/SteveJaman/lumi-ai';
  gh.target = '_blank';
  gh.rel = 'noopener noreferrer';
  gh.setAttribute('role', 'menuitem');
  menu.appendChild(gh);
  menu.appendChild(el('div', 'ds-menu__sep'));
  item('Sign out', 'logout', () => document.getElementById('btn-logout')?.click(), 'danger');

  function paint() {
    let worst = 'ok', any = false;
    for (const r of rows) {
      const s = stateOf(document.getElementById(r.id));
      r.state.textContent = WORD[s];
      r.state.className = `ds-menu__state ${s}`.trim();
      if (s) any = true;
      if (s === 'err' || (s === 'warn' && worst !== 'err')) worst = s;
    }
    health.className = `ds-health ${any ? worst : ''}`.trim();
    const priv = document.getElementById('lumi-privacy');
    local.textContent = priv ? priv.textContent : '';
    local.hidden = !local.textContent || local.textContent === '…';
    const dark = document.documentElement.getAttribute('data-theme') === 'dark';
    mode.textContent = dark ? 'Light mode' : 'Dark mode';
    if (sub && ds()) {
      const n = rows.filter((r) => ['warn', 'err'].includes(stateOf(document.getElementById(r.id)))).length;
      sub.textContent = n ? `${n} service${n > 1 ? 's' : ''} need${n > 1 ? '' : 's'} a look` : 'All systems ready';
    } else if (sub) sub.textContent = subText;
  }
  const watch = new MutationObserver(paint);
  for (const [id] of SERVICES) { const d = document.getElementById(id); if (d) watch.observe(d, { attributes: true, attributeFilter: ['class'] }); }
  new MutationObserver(paint).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'data-ds'] });
  const pills = document.querySelector('.status-pills');
  if (pills) new MutationObserver(paint).observe(pills, { subtree: true, childList: true, characterData: true });
  paint();

  function open() {
    paint();
    menu.hidden = false;
    me.setAttribute('aria-expanded', 'true');
    (menu.querySelector('.ds-menu__item') || menu).focus();
  }
  function close() {
    if (menu.hidden) return;
    menu.hidden = true;
    me.setAttribute('aria-expanded', 'false');
  }
  me.setAttribute('aria-haspopup', 'menu');
  me.setAttribute('aria-controls', 'ds-menu');
  me.setAttribute('aria-expanded', 'false');
  // Capture phase: with the design system on, the chip opens this menu instead of the profile dialog.
  me.addEventListener('click', (e) => {
    if (!ds()) return;
    e.stopImmediatePropagation();
    e.preventDefault();
    if (menu.hidden) open(); else close();
  }, true);
  document.addEventListener('click', (e) => { if (!footer.contains(e.target)) close(); });
  menu.addEventListener('keydown', (e) => {
    const items = [...menu.querySelectorAll('.ds-menu__item')].filter((n) => n.offsetParent);
    const i = items.indexOf(document.activeElement);
    if (e.key === 'Escape') { e.preventDefault(); close(); me.focus(); }
    else if (e.key === 'ArrowDown') { e.preventDefault(); items[(i + 1) % items.length]?.focus(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); items[(i - 1 + items.length) % items.length]?.focus(); }
  });
}

function topBar() {
  const bar = document.getElementById('ds-topbar');
  if (!bar) return;
  const sp = document.getElementById('sp-dock');
  if (sp) bar.appendChild(sp);
  bar.appendChild(el('div', 'ds-spacer'));
}
