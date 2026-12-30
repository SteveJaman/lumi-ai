/* Future Sight on this PC: community combos and counters for a Master Duel deck (routes: docs/future-sight/api.md).
   The server keeps the saved guides; a download happens only when you open a deck that isn't saved or press
   Refresh. Everything from the guide and card sites is put in with textContent, never as HTML. Each part of the page
   is built once and only the part that changed is drawn again. */
import { featureCard } from './gameroom/page.js';
import { IMPACTS, LINKS, askBody, branchesAt, counted, counterGroups, enterPick, filterBody, hasFilters, listedCombos,
  matchNote, noFilters, oldKept, safeLink, sheetRows, stepText, submissionsWith } from './master_duel_view.js';

const API = '/api/masterduel';
const TABS = [['overview', 'Overview'], ['combos', 'Combos'], ['counters', 'Counters'], ['spreadsheets', 'Spreadsheets'],
  ['saved', 'Saved']];
const POLL_MS = 5000;

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = String(text);
  return n;
};
const add = (parent, ...children) => {
  parent.append(...children.filter(Boolean));
  return parent;
};
const box = (tag, cls, ...children) => add(el(tag, cls), ...children);
const note = text => el('p', 'fs-note', text);
const badge = (text, cls = '') => el('span', 'fs-badge ' + cls, text);

/* Tiles, tabs and text buttons are drawn by future_sight.css alone; the rest look like the app's buttons. */
const PLAIN = /(^| )fs-(tab|card|combo|counter|stat|linkbtn|number|clear)( |$)/;

function button(title, act, cls = '') {
  const b = el('button', PLAIN.test(cls) ? 'fs-plain ' + cls : 'btn ' + cls, title);
  b.type = 'button';
  b.addEventListener('click', act);
  return b;
}

function input(type, label, placeholder = '') {
  const control = el('input');
  control.type = type;
  control.placeholder = placeholder;
  control.setAttribute('aria-label', label);
  return control;
}

function link(href, title, cls = 'btn') {
  const a = el('a', cls, title);
  a.href = href;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  return a;
}

const skeleton = (rows = 3) => {
  const holder = el('div', 'fs-skeleton');
  holder.setAttribute('role', 'status');
  holder.setAttribute('aria-label', 'Loading');
  for (let i = 0; i < rows; i++) holder.append(el('div', 'fs-bone'));
  return holder;
};

const art = (id, size = 'small') => API + '/card-image?id=' + encodeURIComponent(id) + '&size=' + size;
const missing = new Set();                              // pictures that failed: not asked for again on this visit

function picture(card, size = 'small', cls = '') {
  const fallback = () => el('span', 'fs-noart ' + cls, card.name);
  const src = art(card.id, size);
  if (!card.id || missing.has(src)) return fallback();
  const img = el('img', 'fs-art ' + cls);
  img.loading = 'lazy';
  img.alt = '';
  img.addEventListener('error', () => {
    missing.add(src);
    img.replaceWith(fallback());
  });
  img.src = src;
  return img;
}

/* A search box with a list under it, worked by keys, mouse or touch. load(text, signal) gives
   {items: [{label, meta, group, image, value}], empty}; a slower, older answer is dropped. */
let lists = 0;
function finder({ label, placeholder, load, pick, enter }) {
  const root = el('div', 'fs-finder');
  const field = input('text', label, placeholder);
  const clear = button('×', () => { reset(); field.focus(); }, 'fs-clear');
  const list = el('div', 'fs-options');
  list.id = 'fs-options-' + (++lists);
  list.setAttribute('role', 'listbox');
  list.setAttribute('aria-label', label);
  field.maxLength = 80;
  field.autocomplete = 'off';
  field.setAttribute('role', 'combobox');
  field.setAttribute('aria-autocomplete', 'list');
  field.setAttribute('aria-controls', list.id);
  clear.setAttribute('aria-label', 'Clear search');
  add(root, field, clear, list);

  let items = [], active = -1, seq = 0, timer = 0, control = null, loaded = null;
  const close = () => {
    list.hidden = true;
    active = -1;
    field.setAttribute('aria-expanded', 'false');
    field.removeAttribute('aria-activedescendant');
  };
  const show = (...nodes) => {
    list.replaceChildren(...nodes);
    list.hidden = false;
    field.setAttribute('aria-expanded', 'true');
  };
  function reset() {
    clearTimeout(timer);
    control?.abort();
    seq++;
    field.value = '';
    loaded = null;
    items = [];
    clear.hidden = true;
    close();
  }
  function choose(item) {
    const text = field.value.trim();
    reset();
    pick(item.value, text);
  }
  function mark(next) {
    if (!items.length) return;
    active = (next + items.length) % items.length;
    const options = list.querySelectorAll('[role="option"]');
    options.forEach((o, i) => o.setAttribute('aria-selected', String(i === active)));
    field.setAttribute('aria-activedescendant', options[active].id);
    options[active].scrollIntoView({ block: 'nearest' });
  }
  function draw({ items: found, empty }) {
    items = found;
    active = -1;
    field.removeAttribute('aria-activedescendant');
    if (!found.length) return show(el('div', 'fs-option-note', empty || 'Nothing matches.'));
    let group;
    const nodes = [];
    found.forEach((item, i) => {
      if (item.group && item.group !== group) nodes.push(el('div', 'fs-option-group', group = item.group));
      const option = el('div', 'fs-option');
      option.id = list.id + '-' + i;
      option.setAttribute('role', 'option');
      option.setAttribute('aria-selected', 'false');
      add(option, item.image && picture(item.image),
        box('span', 'fs-option-text', el('span', 'fs-option-name', item.label), item.meta && el('span', 'fs-option-meta', item.meta)));
      option.addEventListener('mousedown', e => e.preventDefault());
      option.addEventListener('click', () => choose(item));
      nodes.push(option);
    });
    show(...nodes);
  }
  async function run() {
    const text = field.value.trim();
    const mine = ++seq;
    control?.abort();
    control = new AbortController();
    try {
      const found = await load(text, control.signal);
      if (mine !== seq) return null;
      loaded = { text, ...found };
      draw(found);
      return found;
    } catch (e) {
      if (mine === seq) show(el('div', 'fs-option-note', e.message));
      return null;
    }
  }
  field.addEventListener('input', () => {
    clear.hidden = !field.value;
    clearTimeout(timer);
    loaded = null;
    items = [];
    active = -1;
    if (!field.value.trim()) {
      control?.abort();
      seq++;
      return close();
    }
    show(el('div', 'fs-option-note', 'Searching…'));
    timer = setTimeout(run, 30);
  });
  field.addEventListener('keydown', async e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (list.hidden && field.value.trim()) run();
      else mark(active < 0 && e.key === 'ArrowUp' ? items.length - 1 : active + (e.key === 'ArrowDown' ? 1 : -1));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (!list.hidden && active >= 0) return choose(items[active]);
      const text = field.value.trim();
      if (!text) return;
      clearTimeout(timer);
      const found = loaded?.text === text ? loaded : await run();
      if (!found || field.value.trim() !== text) return;
      const item = enter ? enter(found.items, text) : found.items.length === 1 ? found.items[0] : null;
      if (item) choose(item);
    } else if (e.key === 'Escape') {
      e.stopPropagation();
      if (list.hidden) reset();
      else close();
    }
  });
  field.addEventListener('focus', () => { if (field.value.trim() && loaded) draw(loaded); });
  root.addEventListener('focusout', e => { if (!root.contains(e.relatedTarget)) close(); });
  clear.hidden = true;
  close();
  return {
    root, field, reset,
    ask(text) {
      field.value = text;
      clear.hidden = false;
      field.focus();
      run();
    },
    offer(found) {
      loaded = { text: field.value.trim(), ...found };
      draw(found);
    },
  };
}

export function renderMasterDuelPage(main, { api, setTeardown, changed }) {
  const S = {
    status: null, on: false, deck: '', guide: null, guideState: 'none', guideError: '', tab: 'overview',
    comboId: '', step: 0, counterId: '', filters: noFilters(), found: null,
    impacts: [], counterText: '', sheets: null, allSheets: false, variants: [], answer: null, focusAt: 0,
  };
  let gone = false, sent = 0, adopted = 0, openSeq = 0, askSeq = 0, filterSeq = 0, cardSeq = 0, timer = 0, keptSeen = '';
  const busy = new Set(), opening = new Map(), cards = new Map(), scroll = {};
  let compact = false;
  try { compact = localStorage.getItem('fs-compact') === '1'; } catch { /* private window */ }

  const page = el('div', 'page fs-root is-wide');
  const header = el('div', 'page-header fs-head');
  const body = el('div', 'page-scroll fs-page');
  main.replaceChildren(page);

  /* ---- messages ---- */
  const msg = el('p', 'fs-msg');
  msg.setAttribute('role', 'status');
  const offline = el('p', 'fs-warn', 'This PC is offline. Saved guides still work; fetching a guide or a missing picture needs a connection.');
  offline.setAttribute('role', 'status');
  const say = text => { msg.textContent = text || ''; };
  const fail = e => say(e.status ? e.message : 'Lumi can’t be reached. Check that it is running, then try again.');

  /* ---- talking to the server ---- */
  function adopt(status, order) {
    if (!status || order < adopted) return;              // an older reply never overwrites a newer one
    adopted = order;
    const was = S.on;
    S.status = status;
    S.on = !!status.on;
    drawHeader();
    drawMarks();
    const kept = JSON.stringify([status.library, status.saved]);
    const news = kept !== keptSeen;                       // redraw lists only when they changed, so focus stays put
    keptSeen = kept;
    if (was !== S.on) draw();
    else if (news && S.tab === 'saved') drawSaved();
    else if (news && S.tab === 'overview' && !S.deck) drawOverview();
  }

  async function post(payload, key, quiet = false) {
    if (gone || busy.has(key)) return null;
    busy.add(key);
    sync();
    const order = ++sent;
    try {
      const reply = await api(API, { method: 'POST', csrf: true, body: payload });
      if (gone) return null;
      adopt(reply.status, order);
      return reply;
    } catch (e) {
      if (!gone && !quiet) fail(e);
      return null;
    } finally {
      busy.delete(key);
      if (!gone) sync();
    }
  }

  const get = (path, signal) => api(path, { signal });
  const query = values => new URLSearchParams(values).toString();

  /* ---- header ---- */
  const titles = box('div', 'fs-titles', el('h1', 'page-title', 'Future Sight'),
    el('div', 'page-sub', 'Yu-Gi-Oh! Master Duel · Community guides. It never reads or controls the game.'));

  async function searchDecks(text, signal) {
    const [decks, found] = await Promise.all([
      get(API + '/suggest?' + query({ q: text, limit: 8 }), signal),
      get(API + '/cards?' + query({ q: text }), signal),
    ]);
    const items = decks.suggestions.map(s => ({
      group: 'Decks', label: s.name, image: s.card,
      meta: [s.match === 'fuzzy' && 'close spelling', s.match === 'alias' && 'also called this', s.favorite && 'favorite',
        s.saved ? 'saved on this PC' : 'not fetched yet',
        s.variants.length && 'variants: ' + s.variants.join(', ')].filter(Boolean).join(' · '),
      value: { deck: s },
    })).concat(found.cards.slice(0, 5).map(c => ({
      group: 'Cards in saved guides', label: c.name, image: c, value: { card: c },
    })));
    if (!decks.catalog) {
      items.push({ group: 'Deck list', label: 'Download the deck list and search', meta: 'from masterduelmeta.com', value: { list: text } });
    }
    return { items, empty: 'No deck or card matches.' };
  }

  async function fullSearch(text) {
    say('Searching the deck list…');
    const reply = await post({ search: text }, 'search');
    if (!reply) return;
    say(reply.message);
    search.field.value = text;
    search.field.focus();
    search.offer({
      items: reply.result.matches.map(name => ({ group: 'Decks', label: name, value: { deck: { name } } })),
      empty: 'No deck type has that name.',
    });
  }

  const search = finder({
    label: 'Search a deck or a card', placeholder: 'Search a deck or card ( / )', load: searchDecks,
    pick(value, text) {
      if (value.list) return fullSearch(value.list);
      if (value.card) return openCard(value.card.id, value.card.name);
      if (text) post({ search: text }, 'recent:' + text, true);
      openDeck(value.deck.name);
    },
    enter(items) {
      const decks = items.filter(i => i.value.deck);
      const pick = enterPick(decks.map(i => i.value.deck));
      if (pick) return decks.find(i => i.value.deck === pick);
      if (!decks.length && items.length === 1) return items[0];
      say(decks.length ? 'Several decks match. Pick one from the list.' : 'No deck type matches.');
      return null;
    },
  });
  search.root.classList.add('fs-search');

  const power = input('checkbox', 'Enable Future Sight');
  power.setAttribute('role', 'switch');
  power.addEventListener('change', async () => {
    const reply = await post({ enabled: power.checked }, 'power');
    if (!reply) { power.checked = S.on; return; }
    say(reply.message);
    changed?.(reply.status.on);
    if (reply.status.on) start(reply.status);
  });
  const powerLabel = box('label', 'fs-power', power, el('span', '', 'Enabled'));
  const fresh = el('span', 'fs-fresh');
  const menu = el('details', 'fs-menu');
  const menuTop = el('summary', 'btn', '⋯');
  menuTop.setAttribute('aria-label', 'More options');
  const shut = act => () => { menu.open = false; act(); };
  const menuRefresh = button('Refresh this guide', shut(() => openDeck(S.deck, { refresh: true })));
  const menuRemove = button('Remove saved guide', shut(() => removeGuide(S.deck)));
  const menuClear = button('Clear search history', shut(() => clearHistory()));
  const menuLink = link('https://www.masterduelmeta.com/combos-and-counters', 'Open original page');
  add(menu, menuTop, box('div', 'fs-menu-list', menuRefresh, menuRemove, menuClear, menuLink));
  menu.addEventListener('keydown', e => { if (e.key === 'Escape') { menu.open = false; menuTop.focus(); } });
  add(header, titles, search.root, powerLabel, fresh, menu);

  /* ---- shell ---- */
  const off = box('section', 'fs-panel fs-off', el('h2', '', 'Future Sight is off'),
    note('Community combos and counters for Master Duel decks, when you ask. Turn it on with the switch above. Lumi and Lux stay quiet until you ask.'));
  const banner = el('section', 'fs-banner');
  banner.setAttribute('aria-label', 'Selected deck');
  const tablist = el('div', 'fs-tabs');
  tablist.setAttribute('role', 'tablist');
  tablist.setAttribute('aria-label', 'Future Sight sections');
  const panels = {}, tabs = {};
  const layout = el('div', 'fs-layout');
  const library = el('aside', 'fs-library fs-panel');
  library.setAttribute('aria-label', 'Combo library');
  const center = el('div', 'fs-main');
  const side = el('div', 'fs-side');
  for (const [name, text] of TABS) {
    const tab = button(text, () => setTab(name), 'fs-tab');
    tab.id = 'fs-tab-' + name;
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-controls', 'fs-panel-' + name);
    tabs[name] = tab;
    tablist.append(tab);
    const panel = el('div', 'fs-tabpanel');
    panel.id = 'fs-panel-' + name;
    panel.setAttribute('role', 'tabpanel');
    panel.setAttribute('aria-labelledby', tab.id);
    panels[name] = panel;
    center.append(panel);
  }
  tablist.addEventListener('keydown', e => {
    const at = TABS.findIndex(([name]) => name === S.tab);
    const next = e.key === 'ArrowRight' ? at + 1 : e.key === 'ArrowLeft' ? at - 1 : e.key === 'Home' ? 0
      : e.key === 'End' ? TABS.length - 1 : null;
    if (next === null) return;
    e.preventDefault();
    const name = TABS[(next + TABS.length) % TABS.length][0];
    setTab(name);
    tabs[name].focus();
  });
  const workspace = box('div', 'fs-workspace', banner, tablist, layout);
  const app = box('div', 'fs-app', offline, msg, off, workspace);
  body.append(app);
  add(page, header, body);

  /* ---- decks ---- */
  function forget(deck) {
    Object.assign(S, { deck, guide: null, guideState: 'none', comboId: '', step: 0, counterId: '', answer: null,
      found: null, filters: noFilters(), impacts: [], counterText: '', variants: [] });
    askSeq++;
    filterSeq++;
    resetFilterControls();
  }

  /* record: false shows what is saved and never downloads (the page opening, or following the chat). */
  async function openDeck(name, { refresh = false, combo = '', counter = '', tab = '', record = true } = {}) {
    if (!name || !S.on) return;
    const mine = ++openSeq;
    if (name !== S.deck) forget(name);
    if (tab) setTab(tab, false);
    else if (S.tab === 'saved') setTab('overview');
    if (!S.guide) S.guideState = 'loading';
    draw();
    await loadGuide(name, mine, combo, counter);         // the saved copy first: it needs no network
    if (mine !== openSeq || gone) return;
    loadVariants(name, mine);
    if (combo && S.comboId === combo) post({ selection: { deck: S.deck, combo } }, 'combo:' + combo, true);
    if (!record) {
      if (!S.guide) noGuide('No guide is saved for this deck yet. “Try again” fetches it.');
      return;
    }
    if (refresh) say('Refreshing ' + name + '…');
    else if (!S.guide) say('Fetching the guide for ' + name + '…');
    const order = ++sent, key = (refresh ? 'refresh:' : 'open:') + name;
    let pending = opening.get(key);                       // asked twice: one request, one answer
    if (!pending) {
      busy.add(key);
      pending = api(API, { method: 'POST', csrf: true, body: { [refresh ? 'refresh' : 'open']: name } })
        .finally(() => {
          busy.delete(key);
          opening.delete(key);
          if (!gone) sync();
        });
      opening.set(key, pending);
      sync();
    }
    let error = null;
    try {
      const reply = await pending;
      if (gone) return;
      adopt(reply.status, order);
      if (mine === openSeq) say(reply.message);
    } catch (e) {
      error = e;
    }
    if (gone) return;
    if (mine !== openSeq) {
      // A slower download finished after you moved on: put the deck on screen back as the chat's deck.
      if (S.deck !== name && S.guide) post({ selection: { deck: S.deck } }, 'selection', true);
      return;
    }
    if (error) fail(error);
    if (!S.guide || refresh) await loadGuide(name, mine, S.comboId || combo, counter);
    if (mine !== openSeq || gone) return;
    if (!S.guide) noGuide(error && !error.status ? 'Lumi can’t be reached.' : error?.message || 'No guide is saved for this deck.');
  }

  function noGuide(why) {
    S.guideState = 'missing';
    S.guideError = why;
    draw();
  }

  async function loadGuide(name, mine, combo, counter) {
    try {
      const guide = await get(API + '/guide?' + query({ deck: name }));
      if (gone || mine !== openSeq) return;
      S.guide = guide;
      S.deck = guide.deck.name;
      S.guideState = 'ready';
      const ids = guide.combos.map(c => c.id);
      const kept = S.status?.library?.combos?.[S.deck];
      const id = [combo, S.comboId, kept, ids[0]].find(c => c && ids.includes(c)) || '';
      if (id !== S.comboId) S.step = 0;
      S.comboId = id;
      S.counterId = [counter, S.counterId].find(c => c && [...guide.counters, ...guide.chokepoints].some(e => e.id === c)) || '';
      S.found = null;
      draw();
      if (hasFilters(S.filters)) applyFilters();
    } catch (e) {
      if (!gone && mine === openSeq && e.status !== 400) fail(e);
    }
  }

  async function loadVariants(name, mine) {
    try {
      const found = await get(API + '/suggest?' + query({ q: name.slice(0, 80), limit: 1 }));
      if (gone || mine !== openSeq) return;
      S.variants = found.suggestions[0]?.name === name ? found.suggestions[0].variants : [];
      drawBanner();
    } catch { /* the banner works without them */ }
  }

  async function removeGuide(name) {
    if (!name || !confirm('Remove the saved guide for ' + name + '?')) return;
    const reply = await post({ remove: name }, 'remove:' + name);
    if (!reply) return;
    say(reply.message);
    cards.clear();                                        // their "named in" lists may point at it
    if (name === S.deck) {
      openSeq++;
      forget('');
    }
    S.sheets = null;
    draw();
  }

  async function clearHistory() {
    if (!confirm('Clear recent searches and recently viewed guides?')) return;
    const reply = await post({ clear_history: true }, 'history');
    if (reply) say(reply.message);
  }

  async function favorite(deck, on) {
    const reply = await post({ favorite: { deck, on } }, 'favorite:' + deck);
    if (reply) say(reply.message);
  }

  const marked = (kind, deck, id) => !!S.status?.library?.bookmarks?.some(b => b.kind === kind && b.deck === deck && b.id === id);
  async function bookmark(kind, deck, id, on = !marked(kind, deck, id)) {
    const reply = await post({ bookmark: { kind, deck, id, on } }, 'bookmark:' + id);
    if (reply) say(reply.message);
  }
  function markButton(kind, id) {
    const b = button('', () => bookmark(kind, S.deck, id), 'btn-sm fs-mark');
    b.dataset.kind = kind;
    b.dataset.id = id;
    drawMark(b);
    return b;
  }
  function drawMark(b) {
    const on = marked(b.dataset.kind, S.deck, b.dataset.id);
    b.textContent = on ? '★ Bookmarked' : '☆ Bookmark';
    b.setAttribute('aria-pressed', String(on));
  }
  function drawMarks() {
    page.querySelectorAll('.fs-mark').forEach(drawMark);
    drawFavorite();
  }

  /* ---- banner ---- */
  let favoriteButton = null;
  const isFavorite = () => !!S.status?.library?.favorites?.includes(S.deck);
  function drawFavorite() {
    if (!favoriteButton) return;
    favoriteButton.textContent = isFavorite() ? '★ Favorite' : '☆ Add to favorites';
    favoriteButton.setAttribute('aria-pressed', String(isFavorite()));
  }

  function drawBanner() {
    favoriteButton = null;
    banner.hidden = !S.deck;
    if (!S.deck) return banner.replaceChildren();
    const g = S.guide;
    const text = box('div', 'fs-banner-text', badge('Deck type'), el('h2', 'fs-deck', S.deck),
      g && note(g.combos.length + ' combos · ' + g.counters.length + ' counters · ' + g.chokepoints.length + ' choke points'));
    if (S.variants.length) {
      text.append(box('div', 'fs-chips', el('span', 'fs-note', 'Variants:'),
        ...S.variants.map(name => button(name, () => openDeck(name), 'btn-sm fs-chip'))));
    }
    favoriteButton = button('', () => favorite(S.deck, !isFavorite()));
    const actions = box('div', 'fs-banner-actions', favoriteButton,
      button('Refresh', () => openDeck(S.deck, { refresh: true }), 'fs-refresh'),
      link(safeLink(g?.link) || S.status.link, 'Open on Master Duel Meta ↗'));
    banner.replaceChildren(...[g?.card?.id ? box('div', 'fs-banner-art', picture(g.card, 'art')) : null, text, actions].filter(Boolean));
    drawFavorite();
    sync();
  }

  /* ---- tabs ---- */
  function setTab(name, remember = true) {
    if (name === S.tab) return;
    const scroller = () => page.classList.contains('is-narrow') ? page : body;
    scroll[S.tab] = scroller().scrollTop;
    S.tab = name;
    closeDrawer(false);
    drawTabs();
    drawPanel();
    scroller().scrollTop = scroll[name] || 0;
    if (remember) post({ selection: { tab: name } }, 'tab:' + name, true);
  }
  function drawLibraryShown() {
    library.hidden = S.tab !== 'combos' || !S.guide?.combos.length;
    layout.classList.toggle('no-library', library.hidden);
  }
  function drawTabs() {
    for (const [name] of TABS) {
      const on = name === S.tab;
      tabs[name].setAttribute('aria-selected', String(on));
      tabs[name].tabIndex = on ? 0 : -1;
      panels[name].hidden = !on;
    }
    drawLibraryShown();
  }
  function drawPanel() {
    drawLibraryShown();
    if (S.tab === 'overview') drawOverview();
    else if (S.tab === 'combos') { drawList(); drawCombo(); }
    else if (S.tab === 'counters') drawCounters();
    else if (S.tab === 'spreadsheets') { drawSheets(); loadSheets(); }
    else drawSaved();
    drawAsk();
    sync();
  }

  /* What a tab shows instead of its content while there is no guide. */
  function waiting() {
    if (S.guideState === 'loading') return [skeleton(5)];
    if (S.guideState === 'missing') {
      return [box('section', 'fs-panel', el('h3', '', 'No guide to show'), note(S.guideError),
        box('div', 'fs-row', button('Try again', () => openDeck(S.deck)), link(S.status.link, 'Open original page ↗')))];
    }
    if (!S.guide) {
      return [box('section', 'fs-panel', el('h3', '', 'Choose a deck'), note('Type part of a deck’s name in the search box above.'))];
    }
    return null;
  }

  const chipCard = card => {
    const b = button(card.name, () => openCard(card.id, card.name), 'btn-sm fs-cardref');
    b.setAttribute('aria-label', 'Card details: ' + card.name);
    return b;
  };
  function tile(card, extra = '') {
    const b = button('', () => openCard(card.id, card.name), 'fs-card ' + extra);
    b.setAttribute('aria-label', 'Card details: ' + card.name + (card.count > 1 ? ', ' + card.count + ' copies' : ''));
    add(b, picture(card), el('span', 'fs-card-name', card.name), card.label && el('span', 'fs-card-label', card.label),
      card.count > 1 && el('span', 'fs-count', '×' + card.count));
    return b;
  }
  /* Cards in the order given, with the source's own joins between them. */
  function chain(line, small = compact) {
    const holder = el('div', 'fs-chain' + (small ? ' is-compact' : ''));
    line.forEach((c, i) => {
      holder.append(small ? chipCard(c) : tile(c));
      if (c.label && small) holder.append(el('span', 'fs-card-label', c.label));
      if (i + 1 < line.length) holder.append(el('span', 'fs-join', LINKS[c.link] || ','));
    });
    return holder;
  }
  const group = (rows, none) => rows.length ? box('div', 'fs-chain', ...counted(rows).map(c => tile(c))) : note(none);

  /* ---- overview ---- */
  function drawOverview() {
    const panel = panels.overview;
    if (!S.deck) {
      const names = [...new Set([...(S.status?.library?.favorites || []), ...(S.status?.saved || []).map(s => s.name)])];
      panel.replaceChildren(box('section', 'fs-panel', el('h3', '', 'Start with a deck'),
        note('Search above, or open one you already have.'),
        names.length ? box('div', 'fs-chips', ...names.map(n => button(n, () => openDeck(n), 'fs-chip')))
          : note('No guides are saved yet.')));
      return;
    }
    const wait = waiting();
    if (wait) return panel.replaceChildren(...wait);
    const g = S.guide;
    const stats = [['combos', g.combos.length, 'combos'], ['counters', g.counters.length, 'counter cards'],
      ['counters', g.chokepoints.length, 'choke points'], ['spreadsheets', g.sheets.length, 'listed spreadsheets']]
      .map(([tab, n, text]) => add(button('', () => setTab(tab), 'fs-stat'), el('strong', '', n), el('span', '', text)));
    panel.replaceChildren(...[box('div', 'fs-stats', ...stats),
      box('section', 'fs-panel', el('h3', '', 'Top combos'),
        ...(g.combos.length ? g.combos.slice(0, 3).map(c => comboPreview(c, null)) : [note('No combos are submitted for this deck.')])),
      box('section', 'fs-panel fs-choke', el('h3', '', 'Choke points'), group(g.chokepoints.slice(0, 8).map(c => c.card), 'None submitted.')),
      box('section', 'fs-panel', el('h3', '', 'Most listed counters'),
        group(g.counters.slice(0, 8).map(c => c.card), 'No counters are submitted for this deck.')),
      g.explanations.length ? box('section', 'fs-panel', el('h3', '', 'Why, in players’ words'), ...g.explanations.map(note)) : null,
      note('Fetched ' + String(g.retrieved).slice(0, 10) + ' · ' + g.source)].filter(Boolean));
  }

  /* ---- combo library ---- */
  const titleSearch = input('text', 'Search combo titles', 'Search combo titles');
  titleSearch.maxLength = 80;
  titleSearch.addEventListener('input', () => {
    S.filters.title = titleSearch.value;
    clearTimeout(timer);
    timer = setTimeout(applyFilters, 200);
  });
  const filterBox = el('details', 'fs-filters');
  const pickers = {};
  const pickerHosts = [['start', 'Starting cards I have'], ['exclude_start', 'Exclude starting cards'],
    ['end', 'Final board includes'], ['exclude', 'Exclude cards anywhere']].map(([key, text]) => {
    const chips = el('div', 'fs-chips');
    const find = finder({
      label: text, placeholder: 'Card name',
      async load(said, signal) {
        const found = await get(API + '/cards?' + query({ q: said, deck: S.deck }), signal);
        return { items: found.cards.map(c => ({ label: c.name, image: c, value: c })), empty: 'No card in this deck’s guide matches.' };
      },
      pick(card) {
        if (S.filters[key].length >= 20 || S.filters[key].some(c => c.id === card.id)) return;
        S.filters[key].push(card);
        drawChosen(key);
        applyFilters();
      },
    });
    pickers[key] = { find, chips };
    return box('div', 'fs-field', el('span', 'fs-fieldname', text), find.root, chips);
  });
  function drawChosen(key) {
    pickers[key].chips.replaceChildren(...S.filters[key].map(card => {
      const b = button(card.name + ' ×', () => {
        S.filters[key] = S.filters[key].filter(c => c.id !== card.id);
        drawChosen(key);
        applyFilters();
      }, 'btn-sm fs-chip');
      b.setAttribute('aria-label', 'Remove filter ' + card.name);
      return b;
    }));
  }
  const tagHost = el('div', 'fs-chips');
  const full = input('checkbox', 'Only combos whose documented starting cards I all have');
  full.addEventListener('change', () => { S.filters.full = full.checked; drawList(); });
  add(filterBox, el('summary', '', 'Filters'), ...pickerHosts,
    box('label', 'fs-check', full, el('span', '', 'Only full matches')),
    box('div', 'fs-field', el('span', 'fs-fieldname', 'Hand trap tags'), tagHost),
    note('With starting cards picked, the closest match is listed first. It compares the documented requirements only, not whether a line is playable.'));
  const resetButton = button('Reset all filters', () => {
    S.filters = noFilters();
    resetFilterControls();
    applyFilters();
  }, 'btn-sm');
  const libCount = el('p', 'fs-note');
  libCount.setAttribute('role', 'status');
  const comboList = el('div', 'fs-combos');
  const libToggle = button('Combo list and filters', () => {
    libToggle.setAttribute('aria-expanded', String(library.classList.toggle('is-open')));
  }, 'fs-libtoggle');
  libToggle.setAttribute('aria-expanded', 'false');
  add(library, libToggle, box('div', 'fs-libbody', titleSearch, filterBox, resetButton, libCount, comboList));

  function resetFilterControls() {
    titleSearch.value = '';
    full.checked = false;
    for (const key of Object.keys(pickers)) {
      pickers[key].find.reset();
      pickers[key].chips.replaceChildren();
    }
  }
  function drawTags() {
    const all = [...new Set((S.guide?.combos || []).flatMap(c => c.vs))].sort();
    tagHost.replaceChildren(...(all.length ? all.map(name => {
      const b = button(name, () => {
        const has = S.filters.tags.includes(name);
        S.filters.tags = has ? S.filters.tags.filter(t => t !== name) : [...S.filters.tags, name];
        b.setAttribute('aria-pressed', String(!has));
        applyFilters();
      }, 'btn-sm fs-chip');
      b.setAttribute('aria-pressed', String(S.filters.tags.includes(name)));
      return b;
    }) : [note('No combo here is tagged.')]));
  }

  async function applyFilters() {
    const mine = ++filterSeq, deck = S.deck;
    if (!hasFilters(S.filters)) {
      S.found = null;
      return drawList();
    }
    libCount.textContent = 'Filtering…';
    const order = ++sent;
    try {
      const reply = await api(API, { method: 'POST', csrf: true, body: { filter: { deck, combos: filterBody(S.filters) } } });
      if (gone || mine !== filterSeq || deck !== S.deck) return;
      adopt(reply.status, order);
      S.found = reply.result.combos;
      drawList();
    } catch (e) {
      if (!gone && mine === filterSeq) {
        libCount.textContent = 'The filter could not run.';
        fail(e);
      }
    }
  }

  function comboPreview(combo, found) {
    const open = button('', () => {
      if (S.tab !== 'combos') setTab('combos');
      selectCombo(combo.id);
    }, 'fs-combo');
    open.dataset.combo = combo.id;
    if (combo.id === S.comboId) open.setAttribute('aria-current', 'true');
    const need = [...combo.start, ...combo.required];
    add(open,
      box('span', 'fs-combo-art', ...combo.start.slice(0, 2).map(c => picture(c))),
      box('span', 'fs-combo-text', el('span', 'fs-combo-title', combo.title),
        el('span', 'fs-note', need.length ? 'Needs ' + stepText(need) : 'No starting cards listed'),
        box('span', 'fs-combo-end', ...combo.end.slice(0, 4).map(c => picture(c))),
        box('span', 'fs-chips', badge(combo.step_count + (combo.step_count === 1 ? ' step' : ' steps')),
          combo.votes ? badge((combo.votes > 0 ? '+' : '') + combo.votes + ' votes') : null,
          ...combo.vs.map(t => badge(t)), combo.warning ? badge('Author’s warning', 'is-warn') : null),
        found?.match ? el('span', 'fs-match is-' + found.match, matchNote(found)) : null));
    return open;
  }

  function drawList() {
    if (!S.guide) return;
    drawTags();
    const rows = listedCombos(S.guide.combos, hasFilters(S.filters) ? S.found : null, S.filters.full);
    libCount.textContent = rows.length + ' of ' + S.guide.combos.length + ' combos';
    resetButton.disabled = !hasFilters(S.filters) && !S.filters.full;
    comboList.replaceChildren(...(rows.length ? rows.map(r => comboPreview(r.combo, r.found))
      : [note('No documented combo matches. Reset the filters to see all of them.')]));
  }

  /* ---- walkthrough ---- */
  let steps = [], jump = null;
  function selectCombo(id) {
    if (S.comboId !== id) {
      S.comboId = id;
      S.step = 0;
      S.answer = null;
      post({ selection: { deck: S.deck, combo: id } }, 'combo:' + id, true);
    }
    comboList.querySelectorAll('.fs-combo').forEach(b => {
      if (b.dataset.combo === id) b.setAttribute('aria-current', 'true');
      else b.removeAttribute('aria-current');
    });
    library.classList.remove('is-open');
    libToggle.setAttribute('aria-expanded', 'false');
    drawCombo();
    drawAsk();
  }

  function selectStep(number, show = true) {
    S.step = number;
    steps.forEach(({ row, open }, i) => {
      row.classList.toggle('is-current', i + 1 === number);
      if (i + 1 === number) open.open = true;
    });
    if (jump) jump.value = String(number);
    if (show && number && steps[number - 1]) {
      const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
      steps[number - 1].row.scrollIntoView({ block: 'nearest', behavior: still ? 'auto' : 'smooth' });
    }
    drawAsk();
  }

  function branchView(b) {
    return box('details', 'fs-branch',
      el('summary', '', 'Alternative route ' + (b.after ? 'after step ' + b.after : 'from the start') + (b.label ? ' · ' + b.label : '')),
      box('ol', 'fs-substeps', ...b.steps.map(s => box('li', '', chain(s.cards)))));
  }

  function drawCombo() {
    const panel = panels.combos;
    steps = [];
    jump = null;
    const wait = waiting();
    if (wait) return panel.replaceChildren(...wait);
    const combo = S.guide.combos.find(c => c.id === S.comboId);
    if (!combo) return panel.replaceChildren(box('section', 'fs-panel', note('No combos are submitted for this deck.')));

    const head = box('section', 'fs-panel',
      box('div', 'fs-row fs-between', el('h3', 'fs-combo-heading', combo.title), markButton('combo', combo.id)),
      box('div', 'fs-summary',
        box('div', '', el('h4', '', 'Starting cards'), group(combo.start, 'Not listed.')),
        combo.required.length ? box('div', '', el('h4', '', 'Also needs'), chain(combo.required, false)) : null,
        box('div', '', el('h4', '', 'Final board'), group(combo.end, 'Not listed.'))),
      combo.warning ? box('div', 'fs-caution', note('Author’s warning: ' + combo.warning)) : null);

    const stepsList = el('ol', 'fs-steps');
    const before = branchesAt(combo, 0);
    if (before.length) stepsList.append(box('li', 'fs-branchrow', ...before.map(branchView)));
    for (const step of combo.steps) {
      const number = button(String(step.number), () => selectStep(step.number === S.step ? 0 : step.number, false), 'fs-number');
      number.setAttribute('aria-label', 'Select step ' + step.number);
      const open = box('details', 'fs-step-body', el('summary', '', stepText(step.cards)), chain(step.cards));
      open.open = true;
      const row = box('li', 'fs-step', number, open);
      stepsList.append(row);
      steps.push({ row, open });
      const branches = branchesAt(combo, step.number);
      if (branches.length) stepsList.append(box('li', 'fs-branchrow', ...branches.map(branchView)));
    }

    jump = el('select');
    jump.setAttribute('aria-label', 'Jump to step');
    for (let i = 0; i <= combo.steps.length; i++) {
      const option = el('option', '', i ? 'Step ' + i + ' of ' + combo.steps.length : 'Jump to step');
      option.value = String(i);
      jump.append(option);
    }
    jump.addEventListener('change', () => selectStep(Number(jump.value)));
    const move = by => selectStep(Math.min(Math.max((S.step || (by > 0 ? 0 : combo.steps.length + 1)) + by, 1), combo.steps.length));
    const every = open => walk.querySelectorAll('details').forEach(d => { d.open = open; });
    const detail = button(compact ? 'Detailed view' : 'Compact view', () => {
      compact = !compact;
      try { localStorage.setItem('fs-compact', compact ? '1' : '0'); } catch { /* private window */ }
      drawCombo();
    }, 'btn-sm');
    const focused = () => layout.classList.contains('is-focus');
    const full = button(focused() ? 'Leave full view' : 'Full view', () => {
      layout.classList.toggle('is-focus');
      full.textContent = focused() ? 'Leave full view' : 'Full view';
      full.setAttribute('aria-pressed', String(focused()));
    }, 'btn-sm');
    full.setAttribute('aria-pressed', String(focused()));
    const tools = box('div', 'fs-row fs-tools', button('‹ Previous', () => move(-1), 'btn-sm'), jump,
      button('Next ›', () => move(1), 'btn-sm'), button('Expand all', () => every(true), 'btn-sm'),
      button('Collapse all', () => every(false), 'btn-sm'), detail, full);
    const walk = box('section', 'fs-panel fs-walk', el('h3', '', 'Walkthrough (' + combo.step_count + ' documented steps)'),
      combo.steps.length ? tools : note('No steps are written down.'), stepsList);
    walk.addEventListener('keydown', e => {
      if (!combo.steps.length || e.target.tagName === 'SELECT' || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return;
      e.preventDefault();
      move(e.key === 'ArrowRight' ? 1 : -1);
    });

    panel.replaceChildren(...[head, walk,
      box('section', 'fs-panel', el('h3', '', 'Final board'), group(combo.end, 'Not listed.'),
        combo.vs.length ? note('Marked by its author against: ' + combo.vs.join(', ')) : null),
      combo.notes ? box('section', 'fs-panel', el('h3', '', 'Source notes (excerpt)'), note(combo.notes)) : null,
      link(safeLink(S.guide.link) || S.status.link, 'Open original guide ↗')].filter(Boolean));
    if (S.step) selectStep(S.step, false);
  }

  /* ---- counters ---- */
  const impactHost = el('div', 'fs-chips');
  impactHost.setAttribute('role', 'group');
  impactHost.setAttribute('aria-label', 'Filter by impact');
  for (const impact of IMPACTS) {
    const b = button(impact, () => {
      S.impacts = S.impacts.includes(impact) ? S.impacts.filter(i => i !== impact) : [...S.impacts, impact];
      drawCounters();
    }, 'btn-sm fs-chip');
    b.dataset.impact = impact;
    impactHost.append(b);
  }
  const counterSearch = input('text', 'Filter by counter card', 'Filter by counter card');
  counterSearch.maxLength = 80;
  counterSearch.addEventListener('input', () => { S.counterText = counterSearch.value; drawCounters(); });
  const counterBar = box('section', 'fs-panel', counterSearch, impactHost, button('Reset filters', () => {
    S.impacts = [];
    S.counterText = '';
    drawCounters();
  }, 'btn-sm'));
  const counterResults = el('div', 'fs-stack');

  function selectCounter(entry) {
    S.counterId = entry.id;
    drawCounters();
    drawAsk();
    openCard(entry.card.id, entry.card.name);
  }
  function counterTile(entry) {
    const b = button('', () => selectCounter(entry), 'fs-counter' + (entry.backfire ? ' is-backfire' : ''));
    b.dataset.counter = entry.id;
    b.setAttribute('aria-pressed', String(entry.id === S.counterId));
    add(b, picture(entry.card), box('span', 'fs-combo-text', el('span', 'fs-combo-title', entry.card.name),
      entry.impact && badge(entry.impact === 'Unrated' ? 'Unrated' : entry.impact + ' impact', 'is-' + entry.impact.toLowerCase()),
      entry.label && el('span', 'fs-note', entry.label),
      el('span', 'fs-note', 'In ' + entry.lists + (entry.lists === 1 ? ' submission' : ' submissions'))));
    return box('div', 'fs-entry', b, markButton('counter', entry.id));
  }
  const submissionView = s => box('div', 'fs-submission',
    box('div', 'fs-chain', ...s.counters.map(c => tile(c)),
      s.targets.length ? el('span', 'fs-join', '→') : null, ...s.targets.map(c => tile(c, 'is-target'))),
    s.targets.length ? note('Left of the arrow: counter cards. Right: the choke points the same player listed.') : null,
    s.explanation ? note('“' + s.explanation + '”') : null);

  function drawCounters() {
    const panel = panels.counters;
    const wait = waiting();
    if (wait) return panel.replaceChildren(...wait);
    if (counterBar.parentNode !== panel) panel.replaceChildren(counterBar, counterResults);
    counterSearch.value = S.counterText;
    impactHost.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(S.impacts.includes(b.dataset.impact))));
    const g = S.guide;
    const focused = document.activeElement?.dataset?.counter;
    const groups = counterGroups(g.counters, S.impacts, S.counterText);
    const picked = [...g.counters, ...g.chokepoints].find(c => c.id === S.counterId);
    const listed = picked ? submissionsWith(g.submissions, picked.card.id) : g.submissions;
    counterResults.replaceChildren(...[
      ...groups.map(([impact, rows]) => box('section', 'fs-panel',
        el('h3', '', impact === 'Backfire' || impact === 'Unrated' ? impact : impact + ' impact'),
        impact === 'Backfire' ? box('div', 'fs-caution', note('Players say these can backfire on you.')) : null,
        box('div', 'fs-grid-tiles', ...rows.map(counterTile)))),
      !groups.length ? box('section', 'fs-panel', note(g.counters.length ? 'No counter matches these filters.'
        : 'No counters are submitted for this deck.')) : null,
      box('section', 'fs-panel fs-choke', el('h3', '', 'Choke points: what to interrupt'),
        note('These are the deck’s own cards being targeted, not the cards you counter with.'),
        g.chokepoints.length ? box('div', 'fs-grid-tiles', ...g.chokepoints.map(counterTile)) : note('None submitted.')),
      box('section', 'fs-panel', el('h3', '', picked ? 'Listed together with ' + picked.card.name : 'What players listed together'),
        note('Each box is one player’s submission. It does not say which counter answers which target.'),
        picked ? button('Show every submission', () => {
          S.counterId = '';
          drawCounters();
          drawAsk();
        }, 'btn-sm') : null,
        ...(listed.length ? listed.map(submissionView)
          : [note(picked ? 'No submission in the saved guide names it.' : 'This saved guide holds no grouped submissions. Refresh it to get them.')])),
      g.explanations.length && !g.submissions.length ? box('section', 'fs-panel', el('h3', '', 'Why (excerpt)'), ...g.explanations.map(note)) : null,
      link(safeLink(g.link) || S.status.link, 'Open original guide ↗'),
    ].filter(Boolean));
    if (focused) counterResults.querySelector('[data-counter="' + CSS.escape(focused) + '"]')?.focus({ preventScroll: true });
  }

  /* ---- spreadsheets ---- */
  const sheetName = input('text', 'Spreadsheet name', 'Spreadsheet name');
  sheetName.maxLength = 120;
  const sheetText = el('textarea');
  sheetText.rows = 5;
  sheetText.maxLength = 20000;
  sheetText.placeholder = 'Paste rows as text or CSV';
  sheetText.setAttribute('aria-label', 'Spreadsheet rows');
  const sheetFile = input('file', 'Read rows from a CSV or text file');
  sheetFile.accept = '.csv,.tsv,.txt,text/csv,text/plain';
  sheetFile.addEventListener('change', async () => {
    const file = sheetFile.files[0];
    if (!file) return;
    if (file.size > 20000) say('That file is over 20,000 characters. Paste the part you need.');
    else {
      sheetText.value = await file.text();
      if (!sheetName.value) sheetName.value = file.name.replace(/\.[^.]+$/, '').slice(0, 120);
    }
    sheetFile.value = '';
    sync();
  });
  sheetText.addEventListener('input', () => sync());
  const sheetKeep = button('Keep rows', async () => {
    const reply = await post({ sheet: { deck: S.deck, name: sheetName.value, text: sheetText.value } }, 'sheet');
    if (!reply) return;
    say(reply.message);
    sheetName.value = sheetText.value = '';
    loadSheets();
  }, 'btn-primary');
  const sheetForm = box('section', 'fs-panel', el('h3', '', 'Import rows'),
    note('Stored on this PC with the deck, the name and the date.'), sheetName, sheetText, sheetFile, sheetKeep);
  const everyDeck = input('checkbox', 'Show imports for every deck');
  everyDeck.addEventListener('change', () => { S.allSheets = everyDeck.checked; drawSheets(); });
  const listedHost = el('section', 'fs-panel');
  const importsHost = el('section', 'fs-panel');

  async function loadSheets() {
    if (!S.on) return;
    try {
      const found = await get(API + '/sheets');
      if (gone) return;
      S.sheets = found;
      drawSheets();
    } catch (e) {
      if (!gone) fail(e);
    }
  }

  async function changeSheet(payload) {
    const reply = await post(payload, 'sheet');
    if (!reply) return;
    say(reply.message);
    loadSheets();
  }

  function sheetView(held) {
    const table = el('table');
    const said = input('text', 'Search rows of ' + held.document, 'Search rows');
    const column = el('select');
    column.setAttribute('aria-label', 'Column to search');
    for (let i = -1; i < held.columns; i++) {
      const option = el('option', '', i < 0 ? 'All columns' : held.rows[0]?.[i] || 'Column ' + (i + 1));
      option.value = String(i);
      column.append(option);
    }
    const headed = input('checkbox', 'First row is a header');
    headed.checked = held.rows.length > 1;
    const count = el('p', 'fs-note');
    const drawTable = () => {
      const { head, rows } = sheetRows(held.rows, said.value, Number(column.value), headed.checked);
      const line = (cells, tag) => box('tr', '', ...Array.from({ length: held.columns }, (_, i) => el(tag, '', cells[i] ?? '')));
      table.replaceChildren(box('thead', '', head && line(head, 'th')), box('tbody', '', ...rows.map(r => line(r, 'td'))));
      count.textContent = rows.length ? rows.length + ' rows' : 'No row matches.';
    };
    said.addEventListener('input', drawTable);
    column.addEventListener('change', drawTable);
    headed.addEventListener('change', drawTable);
    const name = input('text', 'New name for ' + held.document);
    name.value = held.document;
    name.maxLength = 80;
    const rename = button('Rename',
      () => changeSheet({ sheet_rename: { deck: held.deck, id: held.id, name: name.value } }), 'btn-sm');
    const remove = button('Delete', () => {
      if (!confirm('Delete the imported spreadsheet “' + held.document + '”?')) return;
      changeSheet({ sheet_delete: { deck: held.deck, id: held.id, confirm: true } });
    }, 'btn-sm btn-danger');
    const wrap = box('div', 'fs-tablewrap', table);
    wrap.tabIndex = 0;
    wrap.setAttribute('aria-label', 'Rows of ' + held.document);
    const view = box('details', 'fs-sheet', el('summary', '', held.document + ' · ' + held.deck + ' · imported ' + held.date),
      box('div', 'fs-row', said, column, box('label', 'fs-check', headed, el('span', '', 'First row is a header'))),
      wrap, count, box('div', 'fs-row', name, rename, remove));
    view.open = true;
    drawTable();
    return view;
  }

  function drawSheets() {
    const panel = panels.spreadsheets;
    if (sheetForm.parentNode !== panel) panel.replaceChildren(listedHost, importsHost, sheetForm);
    sheetForm.hidden = !S.deck;
    if (!S.sheets) {
      listedHost.replaceChildren(skeleton(2));
      importsHost.replaceChildren();
      return;
    }
    const listed = S.sheets.listed.filter(s => !S.deck || s.deck === S.deck);
    listedHost.replaceChildren(el('h3', '', 'Listed on Master Duel Meta'),
      ...(listed.length ? listed.map(s => box('div', 'fs-listed',
        el('strong', '', 'Sheet by ' + (s.author || 'a player')), note(s.deck + ' · updated ' + s.updated),
        ...(s.tabs.length ? s.tabs.map(t => note(t.name + (t.sections.length ? ': ' + t.sections.join(', ') : '')))
          : [note('No named tabs.')])))
        : [note('No spreadsheet is listed for this deck in the saved guide.')]),
      note('Their contents stay on the original page. Import rows below to keep your own copy.'),
      link(safeLink(S.sheets.link) || S.status.link, 'Open original page ↗'));
    const held = S.sheets.imports.filter(i => S.allSheets || !S.deck || i.deck === S.deck);
    importsHost.replaceChildren(el('h3', '', 'Your imported rows'),
      box('label', 'fs-check', everyDeck, el('span', '', 'Show imports for every deck')),
      ...(held.length ? held.map(sheetView) : [note('Nothing imported yet.')]));
    sync();
  }

  /* ---- saved ---- */
  function drawSaved() {
    const panel = panels.saved;
    const lib = S.status?.library;
    if (!lib) return panel.replaceChildren(skeleton(3));
    const section = (title, rows, none) => box('section', 'fs-panel', el('h3', '', title), ...(rows.length ? rows : [note(none)]));
    const line = (text, meta, act, remove) => box('div', 'fs-line',
      box('div', 'fs-combo-text', button(text, act, 'fs-linkbtn'), meta && el('span', 'fs-note', meta)),
      remove ? button('Remove', remove, 'btn-sm') : null);
    const marks = kind => lib.bookmarks.filter(b => b.kind === kind).map(b => line(b.title || b.id, b.deck,
      () => openDeck(b.deck, kind === 'combo' ? { combo: b.id, tab: 'combos' } : { counter: b.id, tab: 'counters' }),
      () => bookmark(kind, b.deck, b.id, false)));
    panel.replaceChildren(
      section('Favorite decks', lib.favorites.map(d => line(d, '', () => openDeck(d), () => favorite(d, false))),
        'No favorite decks yet.'),
      section('Bookmarked combos', marks('combo'), 'No bookmarked combos.'),
      section('Bookmarked counters and choke points', marks('counter'), 'No bookmarked counters.'),
      section('Saved guides', S.status.saved.map(g => line(g.name, g.combos + ' combos · ' + g.counters + ' counters · ' + g.age,
        () => openDeck(g.name), () => removeGuide(g.name))), 'No guides saved.'),
      section('Recently viewed', lib.viewed.map(v => line(v.deck, v.at.replace('T', ' '), () => openDeck(v.deck))),
        'Nothing viewed yet.'),
      section('Recent searches', lib.searches.length ? [box('div', 'fs-chips',
        ...lib.searches.map(t => button(t, () => search.ask(t), 'fs-chip'))), button('Clear history', () => clearHistory(), 'btn-sm')] : [],
      'Nothing searched yet.'),
      note('A saved guide is what players submitted for a deck type, not your own deck list.'));
  }

  /* ---- card panel ---- */
  const cardPanel = el('section', 'fs-panel fs-cardpanel');
  cardPanel.setAttribute('aria-label', 'Card details');
  let opener = null;
  const closeButton = button('Close', () => closeDrawer(true), 'btn-sm fs-close');
  const cardBody = box('div', 'fs-cardbody', el('h3', '', 'Card details'), note('Select a card to see it here.'));
  add(cardPanel, closeButton, cardBody);

  function closeDrawer(back) {
    cardPanel.classList.remove('is-open');
    if (back && opener?.isConnected) opener.focus();
  }

  async function openCard(id, name) {
    if (!id) return;
    if (!cardPanel.contains(document.activeElement)) opener = document.activeElement;
    const mine = ++cardSeq;
    cardPanel.classList.add('is-open');
    if (!page.classList.contains('is-wide')) closeButton.focus();
    let detail = cards.get(id);
    if (!detail) {
      cardBody.replaceChildren(el('h3', '', name || 'Card'), skeleton(4));
      try {
        detail = await get(API + '/card?' + query({ id }));
      } catch (e) {
        detail = { id, name: name || id, found: false, unavailable: true, reason: e.status ? e.message : 'Lumi can’t be reached.',
          references: [], images: {} };
      }
      if (gone) return;
      if (!detail.unavailable) {
        cards.set(id, detail);
        if (cards.size > 80) cards.delete(cards.keys().next().value);
      }
    }
    if (mine === cardSeq) drawCard(detail);
  }

  function drawCard(c) {
    const rows = [['Type', [c.type, c.race].filter(Boolean).join(' · ')], ['Attribute', c.attribute], ['Level', c.level],
      ['Rank', c.rank], ['Link', c.link], ['Scale', c.scale], ['ATK', c.atk], ['DEF', c.def]]
      .filter(([, v]) => v !== null && v !== undefined && v !== '');
    const where = { combo: 'Combo', counter: 'Counter card', chokepoint: 'Choke point' };
    const entries = [...(S.guide?.counters || []), ...(S.guide?.chokepoints || [])];
    const entry = entries.find(e => e.id === S.counterId && e.card.id === c.id) || entries.find(e => e.card.id === c.id);
    const listed = entry ? submissionsWith(S.guide.submissions, c.id).filter(s => s.explanation) : [];
    const source = safeLink(c.page);
    const jumpTo = r => openDeck(r.deck, r.where === 'combo' ? { combo: r.item, tab: 'combos' } : { counter: r.item, tab: 'counters' });
    cardBody.replaceChildren(...[
      el('h3', '', c.name),
      picture(c, 'full', 'fs-big'),
      c.unavailable ? box('div', 'fs-caution', note('The card database can’t be reached. ' + (c.reason || '')),
        button('Try again', () => openCard(c.id, c.name), 'btn-sm')) : null,
      !c.found && !c.unavailable ? note(c.reason || 'No card facts are available.') : null,
      rows.length ? box('dl', 'fs-facts', ...rows.flatMap(([k, v]) => [el('dt', '', k), el('dd', '', v)])) : null,
      c.text ? el('p', 'fs-effect', c.text) : null,
      entry ? box('div', 'fs-guidefacts', el('h4', '', 'In this deck’s guide'),
        note([entry.impact && (entry.impact === 'Unrated' ? 'Unrated' : entry.impact + ' impact'), entry.label].filter(Boolean).join(' · ')
          || 'Listed without a rating or label.'),
        entry.backfire ? box('div', 'fs-caution', note('Players say this can backfire.')) : null,
        ...listed.slice(0, 3).map(s => note('“' + s.explanation + '”'))) : null,
      c.references.length ? box('div', 'fs-refs', el('h4', '', 'Named in'), ...c.references.slice(0, 12).map(r =>
        button(r.deck + ' · ' + (r.title || where[r.where] || r.where), () => jumpTo(r), 'fs-linkbtn'))) : null,
      source ? link(source, 'Card source: ' + (c.source || 'database') + ' ↗', 'fs-source') : null,
    ].filter(Boolean));
  }

  /* ---- ask ---- */
  const askPanel = el('section', 'fs-panel fs-ask');
  askPanel.setAttribute('aria-label', 'Ask Lumi or Lux');
  const question = input('text', 'Question for Lumi or Lux', 'Ask about this guide (optional)');
  question.maxLength = 400;
  const about = el('p', 'fs-note');
  const anyStep = button('Forget the selected step', () => selectStep(0, false), 'btn-sm');
  let lastWho = 'lumi';
  const askButtons = ['lumi', 'lux'].map(who => {
    const face = el('img');
    face.src = '/web/art/face-' + who + '.webp';
    face.alt = '';
    return add(button('', () => askThem(who, question.value), 'fs-askbtn is-' + who),
      face, el('span', '', who === 'lumi' ? 'Ask Lumi' : 'Ask Lux'));
  });
  question.addEventListener('keydown', e => { if (e.key === 'Enter') askThem(lastWho, question.value); });
  const quick = box('div', 'fs-chips', ...['What cards do I need to start?', 'What is the final board?', 'What counters this deck?']
    .map(text => button(text, () => askThem(lastWho, text), 'btn-sm fs-chip')));
  const answer = el('div', 'fs-answer');
  answer.setAttribute('aria-live', 'polite');
  add(askPanel, el('h3', '', 'Ask'), about, anyStep, question, box('div', 'fs-row', ...askButtons), quick, answer);

  function drawAsk() {
    askPanel.hidden = !S.guide;
    const combo = S.tab === 'combos' && S.guide?.combos.find(c => c.id === S.comboId);
    const counter = S.tab === 'counters' && S.guide && [...S.guide.counters, ...S.guide.chokepoints].find(c => c.id === S.counterId);
    about.textContent = 'About: ' + [S.deck, combo && combo.title, combo && S.step && 'step ' + S.step, counter && counter.card.name]
      .filter(Boolean).join(' › ');
    anyStep.hidden = !(combo && S.step);
    answer.replaceChildren(...(S.answer ? [el('strong', '', S.answer.speaker === 'lux' ? 'Lux' : 'Lumi'), note(S.answer.answer),
      S.answer.choices.length ? box('div', 'fs-chips', ...S.answer.choices.map(n => button(n, () => openDeck(n), 'btn-sm fs-chip'))) : null]
      .filter(Boolean) : []));
  }

  async function askThem(who, text) {
    if (!S.guide || busy.has('ask')) return;
    lastWho = who;
    const mine = ++askSeq, deck = S.deck;
    busy.add('ask');
    sync();
    answer.replaceChildren(skeleton(2));
    const order = ++sent;
    try {
      const reply = await api(API, { method: 'POST', csrf: true,
        body: askBody(who, { deck, tab: S.tab, combo: S.comboId, step: S.step, counter: S.counterId }, text) });
      if (gone || mine !== askSeq || deck !== S.deck) return;
      adopt(reply.status, order);
      question.value = '';
      await follow(reply.result);
    } catch (e) {
      if (!gone && mine === askSeq) {
        drawAsk();
        fail(e);
      }
    } finally {
      busy.delete('ask');
      if (!gone) sync();
    }
  }

  /* Show what an answer is about. */
  async function follow(result) {
    if (result.deck && result.deck !== S.deck) await openDeck(result.deck);
    if (gone || (result.deck && result.deck !== S.deck)) return;
    showAbout(result.kind, result);
    S.answer = result;                                    // after showAbout: changing combo clears an old answer
    drawAsk();
  }

  function showAbout(kind, { combo, step, counter, card }) {
    if (['combo', 'steps', 'step', 'start', 'final', 'alternative'].includes(kind)) {
      if (S.tab !== 'combos') setTab('combos');
      if (combo && combo !== S.comboId && S.guide?.combos.some(c => c.id === combo)) {
        S.comboId = combo;
        S.answer = null;
        drawList();
        drawCombo();
      }
      selectStep(step || 0);
      if (kind === 'alternative') panels.combos.querySelectorAll('.fs-branch').forEach(d => { d.open = true; });
    } else if (['counter', 'card', 'impact'].includes(kind)) {
      if (kind === 'counter') setTab('counters');
      if (counter && S.tab === 'counters') {
        S.counterId = counter;
        drawCounters();
      }
      if (card) openCard(card, S.guide && [...S.guide.counters, ...S.guide.chokepoints].find(c => c.card.id === card)?.card.name);
    } else if (kind === 'sheet') setTab('spreadsheets');
  }

  add(side, cardPanel, askPanel);
  add(layout, library, center, side);

  /* ---- drawing and state ---- */
  function drawHeader() {
    power.checked = S.on;
    search.root.hidden = !S.on;
    menu.hidden = !S.on;
    fresh.hidden = !S.on || !S.guide;
    fresh.textContent = S.guide ? 'Guide ' + S.guide.age : '';
    fresh.classList.toggle('is-old', !!S.guide && S.guide.age_days > 14);
    if (S.status?.link) menuLink.href = safeLink(S.guide?.link) || S.status.link;
  }

  function draw() {
    drawHeader();
    off.hidden = !S.status || S.on;
    workspace.hidden = !S.on;
    if (!S.on) return;
    drawBanner();
    drawTabs();
    drawPanel();
  }

  /* Only what an operation changes is held back; the rest of the page stays usable. */
  function sync() {
    power.disabled = !S.status || busy.has('power');
    const loading = busy.has('open:' + S.deck) || busy.has('refresh:' + S.deck);
    menuRefresh.disabled = !S.deck || loading;
    menuRemove.disabled = !S.guide || loading;
    page.querySelectorAll('.fs-refresh').forEach(b => {
      b.disabled = loading;
      b.textContent = busy.has('refresh:' + S.deck) ? 'Refreshing…' : 'Refresh';
    });
    for (const b of [...askButtons, ...quick.querySelectorAll('button')]) b.disabled = busy.has('ask');
    sheetKeep.disabled = busy.has('sheet') || !sheetText.value.trim();
  }

  /* What the last chat or voice answer was about, shown here when it is newer than what was already seen. */
  async function poll() {
    if (gone || !S.on || document.hidden || busy.size) return;
    const order = ++sent;
    try {
      const status = await get(API);
      if (gone) return;
      adopt(status, order);
      const f = status.focus;
      if (!f || f.at <= S.focusAt) return;
      S.focusAt = f.at;
      if (f.deck !== S.deck) await openDeck(f.deck, { record: false });
      if (gone || f.deck !== S.deck || !S.guide) return;
      showAbout(f.kind, { combo: f.combo, step: f.step, counter: '', card: f.card });
    } catch { /* the next poll tries again */ }
  }

  async function start(status) {
    S.tab = status.library?.tab || 'overview';
    S.focusAt = status.focus?.at || 0;
    let storage = null;
    try { storage = localStorage; } catch { /* private window */ }
    const old = storage && oldKept(storage);
    if (old && await post({ migrate: old }, 'migrate', true)) {
      try { storage.setItem('fs-migrated', '1'); } catch { /* asked again next time; adding twice changes nothing */ }
    }
    if (gone) return;
    draw();
    if (status.deck && !S.guide) await openDeck(status.deck, { record: false });
  }

  async function load() {
    drawTabs();
    off.hidden = workspace.hidden = true;
    const holder = skeleton(6);
    app.append(holder);
    search.root.hidden = menu.hidden = fresh.hidden = true;
    power.disabled = true;
    const order = ++sent;
    try {
      const status = await get(API);
      if (gone) return;
      holder.remove();
      S.status = status;
      S.on = !!status.on;
      adopted = order;
      drawHeader();
      sync();
      if (status.on) await start(status);
      else draw();
    } catch (e) {
      if (gone) return;
      holder.remove();
      fail(e);
      const again = button('Try again', () => { again.remove(); say(''); load(); });
      app.append(again);
    }
  }

  /* ---- the window ---- */
  const size = () => {
    const width = body.clientWidth;
    if (!width) return;
    page.classList.toggle('is-wide', width >= 1060);
    page.classList.toggle('is-mid', width >= 700 && width < 1060);
    page.classList.toggle('is-narrow', width < 700);
  };
  const watch = new ResizeObserver(size);
  watch.observe(body);
  const online = () => { offline.hidden = navigator.onLine !== false; };
  const keys = e => {
    if (e.key === 'Escape' && cardPanel.classList.contains('is-open')) closeDrawer(true);
    else if (e.key === '/' && !e.ctrlKey && !e.metaKey && !/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)
        && !e.target.isContentEditable && !search.root.hidden) {
      e.preventDefault();
      search.field.focus();
    }
  };
  window.addEventListener('online', online);
  window.addEventListener('offline', online);
  window.addEventListener('keydown', keys);
  const polling = setInterval(poll, POLL_MS);
  online();
  setTeardown(() => {
    gone = true;
    clearInterval(polling);
    clearTimeout(timer);
    watch.disconnect();
    window.removeEventListener('online', online);
    window.removeEventListener('offline', online);
    window.removeEventListener('keydown', keys);
  });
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
