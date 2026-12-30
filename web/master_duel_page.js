/* The Master Duel helper page (modules/master_duel_app.py, /api/masterduel; this PC only): on or off,
 * replay or practice, your deck and hand, and what has been read. Everything from the server is
 * written with textContent.
 */

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = String(text);
  return n;
};

const card = (title, ...rest) => {
  const s = el('section', 'settings-card');
  s.append(el('h3', 'settings-card-title', title), ...rest);
  return s;
};

export async function renderMasterDuelPage(main, { api, setTeardown, changed }) {
  main.innerHTML = '';
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  titles.append(el('h1', 'page-title', 'Master Duel'),
    el('div', 'page-sub', 'Replays and practice only: live competitive help is disabled. Lumi and Lux speak about a duel only when you ask.'));
  header.append(titles);
  const body = el('div', 'page-scroll fs-page');
  page.append(header, body);
  main.append(page);

  const msg = el('p', 'settings-hint');
  msg.setAttribute('role', 'status');

  const power = el('input');
  power.type = 'checkbox';
  const onRow = el('label', 'settings-field');
  onRow.append(el('span', '', 'Use the helper'), power);

  const pick = el('select');
  for (const [value, label] of [['', 'Not said (nothing is watched)'], ['replay', 'A replay'], ['practice', 'A practice duel']]) {
    const o = el('option', '', label);
    o.value = value;
    pick.append(o);
  }
  const modeRow = el('label', 'settings-field');
  modeRow.append(el('span', '', 'What you are looking at'), pick);

  const box = (label, rows, placeholder) => {
    const t = el('textarea');
    t.rows = rows;
    t.placeholder = placeholder;
    t.setAttribute('aria-label', label);
    return t;
  };
  const deck = box('Deck list', 10, 'One card per line, e.g. 3 Maliss <P> Dormouse');
  const hand = box('Cards in your hand', 3, 'Card names, separated by commas');
  const button = (label, send) => {
    const b = el('button', 'btn', label);
    b.type = 'button';
    b.addEventListener('click', () => post(send()));
    return b;
  };
  const deckNote = el('div');
  const info = el('div');

  body.append(
    card('Setup', onRow, modeRow, msg),
    card('Deck', deck, button('Import deck', () => ({ deck: deck.value })), deckNote),
    card('Hand', hand, button('Note my hand', () => ({ hand: hand.value })),
      button('Clear board and hand', () => ({ reset: true }))),
    card('Card data, confidence and diagnostics', info),
  );

  const lines = (host, list) => host.replaceChildren(...list.map((t) => el('p', 'settings-hint', t)));
  let deckShown = false;

  function draw(st) {
    power.checked = st.on;
    pick.value = st.mode;
    pick.disabled = !st.on;
    if (!deckShown) { deck.value = st.deck.text; deckShown = true; }
    const c = st.deck.check;
    lines(deckNote, !c ? ['No deck imported.']
      : [`${st.deck.main} main, ${st.deck.extra} extra. ${c.ok ? 'Passes' : 'Does not pass'} validation.`,
        ...c.errors, ...c.warnings]);
    const db = st.database, d = st.diagnostics, conf = st.confidence;
    lines(info, [
      `Card database version ${db.schema}: ${db.cards} cards, ${db.verified} with rules. ${db.local ? 'Includes your local database.' : 'Built-in cards only.'}${db.error ? ` ${db.error}` : ''}`,
      `Banlist ${db.banlist || 'none'} (${db.banlist_source}; retrieved ${db.retrieved}).`,
      `Watching: ${d.watching ? 'yes' : 'no'}. Game window: ${d.window == null ? 'not looked' : d.window ? 'found' : 'not found'}.`
        + (d.seconds_since_read == null ? ' Nothing read yet.' : ` Last read ${d.seconds_since_read}s ago.`) + (d.error ? ` ${d.error}` : ''),
      `Life points: ${d.lp ? d.lp.join(' and ') : 'not read'}. Phase: ${d.phase || 'not read'}.`,
      `Your hand as you gave it: ${st.hand.join(', ') || 'none'}.`,
      ...conf.cards.map((x) => `${x.yours ? 'Yours' : 'Opponent'}, ${x.zone}: ${x.card} (${x.confidence})`),
      conf.uncertain.length ? `Changed and not recognised: ${conf.uncertain.join(', ')}.` : 'No zone is marked uncertain.',
      'Screen positions were never checked against the real game, and field zones are not recognised until taught.',
    ]);
  }

  async function load() {
    try { draw(await api('/api/masterduel')); }
    catch (e) { msg.textContent = e.message; }
  }
  async function post(payload) {
    msg.textContent = 'Working…';
    try {
      const r = await api('/api/masterduel', { method: 'POST', csrf: true, body: payload });
      msg.textContent = r.message;
      if ('deck' in payload) deckShown = false;
      draw(r.status);
      if ('enabled' in payload && changed) changed(r.status.on);
    } catch (e) { msg.textContent = e.message; await load(); }
  }
  power.addEventListener('change', () => post({ enabled: power.checked }));
  pick.addEventListener('change', () => post({ mode: pick.value }));

  await load();
  const timer = setInterval(() => {
    if (!document.hidden && !document.activeElement?.matches?.('textarea, select')) load();
  }, 3000);
  setTeardown(() => clearInterval(timer));
}

/* The helper's place on the Activities page: what it is, whether it's on, and a way in. */
export async function mountDuelEntry(root, { api }) {
  const fan = el('div', 'fs-fan');
  fan.setAttribute('aria-hidden', 'true');
  fan.append(el('i'), el('i'), el('i'));
  const state = el('p', 'fs-state', 'Checking…');
  const words = el('div', 'fs-words');
  words.append(el('h2', '', 'Future Sight'),
    el('p', '', 'Go over a Master Duel replay or practice duel with Lumi and Lux. They stay quiet until you ask.'),
    state);
  const open = el('a', 'btn btn-primary', 'Open Future Sight');
  open.href = '#/masterduel';
  root.append(fan, words, open);
  try {
    const st = await api('/api/masterduel');
    const watching = { replay: 'looking at a replay', practice: 'in a practice duel' }[st.mode] || 'not watching';
    state.textContent = `${st.on ? `On, ${watching}` : 'Off'}. ${st.database.cards.toLocaleString()} cards known.`;
  } catch (e) { state.textContent = e.message; }
}
