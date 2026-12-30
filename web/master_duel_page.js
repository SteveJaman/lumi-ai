/* Future Sight on this PC: community combos and counters for a Master Duel deck. The server keeps the saved
   guides; a download happens only when you open a deck that isn't saved or press Refresh. */
import { featureCard } from './gameroom/page.js';

const API = '/api/masterduel';
const LINKS = { arrow: ' → ', plus: ' + ', equals: ' = ', or: ' or ' };
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = String(text);
  return n;
};

function card(title, ...children) {
  const section = el('section', 'settings-card');
  section.append(el('h2', 'settings-card-title', title), ...children);
  return section;
}

function details(title, ...children) {
  const group = el('details', 'fs-details');
  group.append(el('summary', '', title), ...children);
  return group;
}

function row(...children) {
  const div = el('div', 'fs-row');
  div.append(...children);
  return div;
}

function input(type, title, placeholder = '') {
  const control = el('input');
  control.type = type;
  control.placeholder = placeholder;
  control.setAttribute('aria-label', title);
  return control;
}

function link(href, title) {
  const a = el('a', 'btn', title);
  a.href = href;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  return a;
}

const note = text => el('p', 'fs-note', text);
const list = (items, tag = 'ul') => {
  const n = el(tag, 'fs-list');
  n.append(...items.map(t => el('li', '', t)));
  return n;
};
const named = e => e.card + (e.label ? ' (' + e.label + ')' : '');
const stepText = step => step.map((e, i) => named(e) + (i + 1 < step.length ? LINKS[e.link] || ', ' : '')).join('');

/* Bookmarks and recent searches stay in this browser. */
function kept(key) {
  try {
    const value = JSON.parse(localStorage.getItem(key));
    return Array.isArray(value) ? value.filter(v => typeof v === 'string') : [];
  } catch {
    return [];
  }
}
function keep(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value.slice(0, 12))); } catch { /* private window */ }
}

function comboView(combo, open) {
  const view = details(combo.title);
  view.open = open;
  view.append(note('Opening: ' + (combo.opening || combo.start.join(' + ') || 'not listed')));
  if (combo.required) view.append(note('Also needs: ' + combo.required));
  if (combo.warning) {
    const caution = el('div', 'fs-caution');
    caution.append(note('Author’s warning: ' + combo.warning));
    view.append(caution);
  }
  view.append(el('h4', '', 'Steps'), combo.steps.length ? list(combo.steps.map(stepText), 'ol') : note('No steps written down.'));
  view.append(el('h4', '', 'Final board'), combo.end.length ? list(combo.end.map(named)) : note('Not listed.'));
  for (const branch of combo.alternatives) {
    view.append(el('h4', '', 'Alternative after step ' + branch.after + (branch.label ? ' · ' + branch.label : '')),
      list(branch.steps.map(stepText), 'ol'));
  }
  if (combo.vs.length) view.append(note('Marked against hand traps: ' + combo.vs.join(', ')));
  if (combo.notes) view.append(el('h4', '', 'Notes (excerpt)'), note(combo.notes));
  return view;
}

function counterViews({ counters = [], chokepoints = [], why = [] }) {
  const views = [];
  if (chokepoints.length) views.push(el('h4', '', 'Choke points'), list(chokepoints.map(named)));
  if (counters.length) {
    const backfire = counters.filter(c => c.impact === 'Backfire').map(c => c.card);
    if (backfire.length) {
      const caution = el('div', 'fs-caution');
      caution.append(note('Players say these can backfire: ' + backfire.join(', ')));
      views.push(caution);
    }
    views.push(el('h4', '', 'Counter cards'), list(counters.map(c =>
      [c.card, c.impact && c.impact + ' impact', c.label].filter(Boolean).join(' · '))));
  }
  for (const text of why) views.push(el('h4', '', 'Why (excerpt)'), note(text));
  return views.length ? views : [note('No counters are submitted for this deck.')];
}

export function renderMasterDuelPage(main, { api, setTeardown, changed }) {
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  titles.append(el('h1', 'page-title', 'Yu-Gi-Oh! Master Duel'),
    el('div', 'page-sub', 'Future Sight · Community combos and counters. It never reads or controls the game.'));
  header.append(titles);
  const body = el('div', 'page-scroll fs-page');
  const grid = el('div', 'fs-grid');
  page.append(header, body);
  main.replaceChildren(page);
  body.append(grid);

  let state, gone = false, busy = false, tab = 'combos';
  const msg = el('p', 'fs-note');
  msg.setAttribute('role', 'status');
  const button = (title, act, primary = false) => {
    const b = el('button', primary ? 'btn btn-primary' : 'btn', title);
    b.type = 'button';
    b.addEventListener('click', act);
    return b;
  };

  const power = input('checkbox', 'Enable Future Sight');
  power.addEventListener('change', () => post({ enabled: power.checked }));
  const powerLabel = el('label', 'fs-label');
  powerLabel.append(power, el('span', '', 'Enable Future Sight'));
  const session = card('Future Sight', row(powerLabel), msg);
  session.classList.add('fs-session');

  const query = input('text', 'Deck type', 'Deck type, e.g. Maliss');
  query.maxLength = 80;
  const search = text => {
    if (!text) return;
    keep('fs-recent', [text, ...kept('fs-recent').filter(t => t !== text)]);
    query.value = text;
    post({ search: text });
  };
  const find = () => search(query.value.trim());
  const findButton = button('Search', find, true);
  query.addEventListener('input', controls);
  query.addEventListener('keydown', e => { if (e.key === 'Enter') find(); });
  const matches = el('div', 'fs-row'), recent = el('div', 'fs-row'), bookmarks = el('div', 'fs-row');
  const saved = el('div', 'fs-row');
  const finder = card('Deck search', row(query, findButton), matches, el('h4', '', 'Recent searches'), recent,
    el('h4', '', 'Bookmarks'), bookmarks, el('h4', '', 'Saved decks'), saved);

  const title = el('h3'), age = note(''), content = el('div'), answer = note('');
  answer.setAttribute('role', 'status');
  const tabs = [['combos', 'Combos'], ['counters', 'Counters']].map(([name, text]) => {
    const b = button(text, () => {
      tab = name;
      drawGuide();
    });
    b.dataset.tab = name;
    return b;
  });
  const refresh = button('Refresh', () => post({ refresh: state.deck }));
  const mark = button('Bookmark', () => {
    const all = kept('fs-bookmarks');
    keep('fs-bookmarks', all.includes(state.deck) ? all.filter(d => d !== state.deck) : [state.deck, ...all]);
    draw(state);
  });
  const remove = button('Remove saved guide', () => {
    if (confirm('Remove the saved guide for ' + state.deck + '?')) post({ remove: state.deck });
  });
  const ask = ['lumi', 'lux'].map(who => button(who === 'lumi' ? 'Ask Lumi' : 'Ask Lux', () => post({ ask: who })));
  const guideLink = link('https://www.masterduelmeta.com/combos-and-counters', 'Open original guide');
  const sheets = el('div');
  const sheetName = input('text', 'Spreadsheet name', 'Spreadsheet name');
  sheetName.maxLength = 120;
  const sheetText = el('textarea');
  sheetText.rows = 4;
  sheetText.maxLength = 20000;
  sheetText.placeholder = 'Paste rows as text or CSV';
  sheetText.setAttribute('aria-label', 'Spreadsheet rows');
  const sheetButton = button('Keep rows',
    () => post({ sheet: { deck: state.deck, name: sheetName.value, text: sheetText.value } }));
  const view = el('div');
  view.append(title, age, row(...tabs, refresh, mark, remove), content, row(...ask, guideLink), answer,
    details('Spreadsheets', sheets, sheetName, sheetText, row(sheetButton)));
  const empty = note('Search for a deck to see its combos and counters.');
  const guideCard = card('Guide', empty, view);

  grid.append(session, finder, guideCard);

  const open = name => post({ open: name });
  function chips(host, names, none, act = open) {
    host.replaceChildren(...(names.length ? names.map(name => button(name, () => act(name)))
      : none ? [note(none)] : []));
  }

  function drawGuide() {
    const guide = state?.guide;
    empty.hidden = !!guide;
    view.hidden = !guide;
    if (!guide) return;
    for (const b of tabs) b.setAttribute('aria-pressed', String(b.dataset.tab === tab));
    title.textContent = guide.name;
    age.textContent = 'Saved guide ' + guide.age + ' · ' + state.source + ' · player submissions, not verified';
    const combos = guide.combos || [];
    content.replaceChildren(...(tab === 'counters' ? counterViews(guide)
      : combos.length ? combos.map((c, i) => comboView(c, i === 0)) : [note('No combos are submitted for this deck.')]));
  }

  function controls() {
    power.disabled = !state || busy;
    const off = !state?.on || busy;
    for (const b of [query, refresh, mark, remove, sheetName, sheetText, sheetButton, ...ask]) b.disabled = off;
    findButton.disabled = off || !query.value.trim();
  }

  function draw(st) {
    if (state?.deck !== st.deck) answer.textContent = '';
    state = st;
    power.checked = st.on;
    guideLink.href = st.link;
    chips(recent, kept('fs-recent'), 'Nothing searched yet.', search);
    chips(bookmarks, kept('fs-bookmarks'), 'No bookmarks.');
    chips(saved, st.saved.map(g => g.name), 'No guides saved.');
    st.saved.forEach((g, i) => { saved.children[i].title = g.combos + ' combos · ' + g.counters + ' counters · ' + g.age; });
    mark.textContent = kept('fs-bookmarks').includes(st.deck) ? 'Remove bookmark' : 'Bookmark';
    const listed = (st.guide?.sheets || []).map(s => note('Sheet by ' + (s.author || 'a player') + ' · updated '
      + s.updated + ' · ' + (s.tabs.map(t => t.name).join(', ') || 'no named tabs')));
    sheets.replaceChildren(...(listed.length ? listed : [note('No spreadsheet is listed for this deck.')]),
      note('Its contents stay on the original page. Paste rows here to keep your own copy.'),
      ...st.imports.map(h => details(h.document + ' · pasted ' + h.date, list(h.rows))));
    drawGuide();
    controls();
  }

  async function post(payload) {
    if (busy || gone) return;
    const action = Object.keys(payload)[0];
    busy = true;
    msg.textContent = 'Working…';
    controls();
    try {
      const response = await api(API, { method: 'POST', csrf: true, body: payload });
      if (gone) return;
      if (action === 'search') chips(matches, response.result.matches, '');
      draw(response.status);
      msg.textContent = response.message;
      if (action === 'ask') answer.textContent = response.result.answer;
      if (action === 'sheet') sheetText.value = sheetName.value = '';
      if (action === 'enabled') {
        matches.replaceChildren();
        changed?.(response.status.on);
      }
    } catch (e) {
      if (gone) return;
      await load();                       // a failed refresh still leaves the saved copy on screen
      msg.textContent = e.message;
    } finally {
      busy = false;
      if (!gone) controls();
    }
  }

  async function load() {
    try {
      const st = await api(API);
      if (!gone) draw(st);
    } catch (e) {
      if (!gone) msg.textContent = e.message;
    }
  }

  view.hidden = true;
  controls();
  setTeardown(() => { gone = true; });
  return load();
}

/* The helper's card among the games on Activities. */
export function duelCard({ api }) {
  const { card, state } = featureCard('a', 'duel', 'Yu-Gi-Oh! Master Duel',
    'Community combos and counters with Future Sight. Lumi and Lux stay quiet until you ask.');
  card.href = '#/masterduel';
  api(API).then(st => {
    state.textContent = st.on ? st.deck || 'No deck chosen' : 'Off';
  }).catch(e => { state.textContent = e.message; });
  return card;
}
