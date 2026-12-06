/* Shell pieces of the 2026 design system (web/themes/ds.css). They only show while a
 * theme with "ds": true is active (html[data-ds]); with any other theme the old sidebar
 * footer is untouched.
 *
 *   - a collapse button on the brand row (remembered in localStorage 'lumi-side-collapsed')
 *   - the top bar holds the Quick menu (added by activity.initQuickClaude); the Spotify
 *     player and your account chip stay at the bottom of the sidebar, as before
 * Everything is built with DOM calls and textContent.
 */

const SIDE_KEY = 'lumi-side-collapsed';

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

let built = false;

export function initShell() {
  if (built) return;
  built = true;
  collapseButton();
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

function topBar() {
  const bar = document.getElementById('ds-topbar');
  if (!bar) return;
  bar.appendChild(el('div', 'ds-spacer'));
}
