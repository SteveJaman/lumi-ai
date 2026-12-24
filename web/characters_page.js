// Characters: everything about Lumi, Lux and the ones you add, on one page (it was three: Personas,
// Profiles and Voice library). Each tab is { id, label, about, mount(host, tools) }; mount may return
// { unsaved() } so leaving a tab with changes asks first.

import { injectClaudeStyles, el } from './claude_ui.js';

const KEY = 'lumi-characters-tab';

/** Which tab the next visit opens on: old links to Profiles or Voice library land on their own tab. */
export function chooseCharactersTab(id) {
  try { localStorage.setItem(KEY, id); } catch (_) { /* storage off: it opens on the first */ }
}
function remembered() {
  try { return localStorage.getItem(KEY); } catch (_) { return null; }
}

export function renderCharactersPage(main, tabs) {
  injectClaudeStyles();                               // the Code page's tabs
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  const sub = el('div', 'page-sub');
  sub.id = 'persona-sub';
  titles.append(el('div', 'page-title', 'Characters'), sub);
  header.append(titles);
  const body = el('div', 'page-scroll');
  const bar = el('div', 'code-tabs');
  bar.setAttribute('role', 'tablist');
  bar.setAttribute('aria-label', 'Characters');
  const pane = el('div', 'code-pane');
  pane.id = 'characters-pane';
  pane.setAttribute('role', 'tabpanel');
  body.append(bar, pane);
  page.append(header, body);
  main.replaceChildren(page);

  const buttons = new Map();
  let shown = '', mounted = null;
  function open(id, focus = false) {
    const tab = tabs.find((t) => t.id === id) || tabs[0];
    if (tab.id === shown) return;
    if (mounted?.unsaved?.() && !confirm('Leave without saving your changes?')) return;
    shown = tab.id;
    mounted = null;
    chooseCharactersTab(tab.id);
    buttons.forEach((b, k) => { b.setAttribute('aria-selected', String(k === tab.id)); b.tabIndex = k === tab.id ? 0 : -1; });
    if (focus) buttons.get(tab.id).focus();
    pane.setAttribute('aria-labelledby', `characters-tab-${tab.id}`);
    sub.textContent = tab.about;
    const host = el('div');                           // a fresh one, so a slow answer for the last tab lands nowhere
    pane.replaceChildren(host);
    Promise.resolve(tab.mount(host, { open })).then((m) => { if (shown === tab.id) mounted = m || null; });
  }
  for (const t of tabs) {
    const b = el('button', 'code-tab', t.label);
    b.type = 'button';
    b.id = `characters-tab-${t.id}`;
    b.setAttribute('role', 'tab');
    b.setAttribute('aria-controls', 'characters-pane');
    b.addEventListener('click', () => open(t.id));
    buttons.set(t.id, b);
    bar.append(b);
  }
  bar.addEventListener('keydown', (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const at = tabs.findIndex((t) => t.id === shown);
    open(tabs[(at + step + tabs.length) % tabs.length].id, true);
  });
  open(remembered());
}
