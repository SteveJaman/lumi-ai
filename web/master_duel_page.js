/* The Master Duel helper page (modules/master_duel_app.py, /api/masterduel; this PC only): on or off,
 * replay or practice, your deck and hand, what each zone shows, and what has been read. Everything from the server is
 * written with textContent.
 */
import { featureCard } from './gameroom/page.js';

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
  titles.append(el('h1', 'page-title', 'Yu-Gi-Oh! Master Duel'),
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
  // Both sides as the game draws them: theirs on top and turned round, so their first zone is on the right.
  const board = el('div', 'fs-field');
  board.setAttribute('role', 'group');
  board.setAttribute('aria-label', 'The field');
  const zones = new Map();
  for (const [kind, player] of [['spell', 1], ['monster', 1], ['monster', 0], ['spell', 0]]) {
    for (let i = 0; i < 5; i++) {
      const id = `${kind}:${player}:${player ? 4 - i : i}`;
      const b = el('button', `fs-zone${player ? '' : ' yours'}`);
      b.type = 'button';
      b.addEventListener('click', () => { chosen = id; mark(); shown.focus(); });
      zones.set(id, b);
      board.append(b);
    }
  }
  let chosen = 'monster:0:0';
  let field = [];
  const picked = el('p', 'settings-hint');
  const shown = el('input');
  shown.type = 'text';
  shown.placeholder = 'Card name';
  shown.setAttribute('aria-label', 'The card this zone shows');
  const names = el('datalist');
  names.id = 'fs-deck-names';
  shown.setAttribute('list', names.id);
  const teachCard = button('It shows this card', () => ({ teach: chosen, card: shown.value }));
  const teaching = [teachCard, button('It is empty', () => ({ teach: chosen })),
    button('Forget this zone', () => ({ unteach: chosen })),
    button('The whole field is empty', () => ({ teach: 'all' }))];
  const allowed = () => { teachCard.disabled = !watching || !shown.value.trim(); };
  let watching = false;
  shown.addEventListener('input', allowed);
  shown.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !teachCard.disabled) teachCard.click(); });
  const says = { empty: 'Empty', changed: 'Not recognised', unknown: '?' };
  function mark() {
    for (const z of field) {
      const b = zones.get(z.zone), text = z.shows === 'card' ? z.card : says[z.shows];
      b.textContent = text;
      b.title = `${z.name}: ${text === '?' ? 'not known' : text}`;
      b.setAttribute('aria-label', b.title);
      b.setAttribute('aria-pressed', String(z.zone === chosen));
      b.dataset.shows = z.shows;
      if (z.zone === chosen) picked.textContent = `Picked: ${b.title}.`;
    }
  }

  const deckNote = el('div');
  const info = el('div');

  body.append(
    card('Setup', onRow, modeRow, msg),
    card('Deck', deck, button('Import deck', () => ({ deck: deck.value })), deckNote),
    card('Hand', hand, button('Note my hand', () => ({ hand: hand.value })),
      button('Clear board and hand', () => ({ reset: true }))),
    card('Field',
      el('p', 'settings-hint', 'Lumi learns what a zone looks like from you. With the game in view, start with "The whole field is empty" on an empty field. Then pick a zone and say which card it shows. Their side is on top. A card taught in one zone is not known in the others, and one zone can learn several looks of a card: teach it again when it is not recognised, such as sideways in Defense Position, or a Set card when it turns dark. Teach only while no menu covers the zone. What you teach stays on this PC.'),
      board, picked, shown, names, ...teaching),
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
    field = st.field;
    watching = st.diagnostics.watching;
    names.replaceChildren(...st.deck.names.map((n) => { const o = el('option'); o.value = n; return o; }));
    for (const b of teaching) b.disabled = !watching;
    allowed();
    mark();
    const db = st.database, d = st.diagnostics, conf = st.confidence;
    lines(info, [
      `Card database version ${db.schema}: ${db.cards} cards, ${db.verified} with rules. ${db.local ? 'Includes your local database.' : 'Built-in cards only.'}${db.error ? ` ${db.error}` : ''}`,
      `Banlist ${db.banlist || 'none'} (${db.banlist_source}; retrieved ${db.retrieved}).`,
      `Watching: ${d.watching ? 'yes' : 'no'}. Game window: ${d.window == null ? 'not looked' : !d.window ? 'not found' : d.board ? 'found' : 'found, but the field is not in plain view, so nothing is read'}.`
        + (d.seconds_since_read == null ? ' Nothing read yet.' : ` Last read ${d.seconds_since_read}s ago.`) + (d.error ? ` ${d.error}` : ''),
      `Life points: yours ${d.lp[0] ?? 'not read'}, theirs ${d.lp[1] ?? 'not read'}. Turn: ${d.turn || 'not read'}. Phase: ${d.phase || 'not read'}.`,
      `Your hand as you gave it: ${st.hand.join(', ') || 'none'}.`,
      ...conf.cards.map((x) => `${x.yours ? 'Yours' : 'Opponent'}, ${x.zone}: ${x.card} (${x.confidence})`),
      conf.uncertain.length ? `Changed and not recognised: ${conf.uncertain.join(', ')}.` : 'No zone is marked uncertain.',
      'Screen positions were checked at 1920x1080 on one duel field only. A zone is not recognised until you teach it under Field.',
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
    if (!document.hidden && !document.activeElement?.matches?.('textarea, select, input[type="text"]')) load();
  }, 3000);
  setTeardown(() => clearInterval(timer));
}

/* The helper's card among the games on Activities (web/gameroom/page.js puts it on the shelf). */
export function duelCard({ api }) {
  const { card, state } = featureCard('a', 'duel', 'Yu-Gi-Oh! Master Duel',
    'Go over a Master Duel replay or practice duel with Lumi and Lux. They stay quiet until you ask.');
  card.href = '#/masterduel';
  api('/api/masterduel').then((st) => {
    const watching = { replay: 'looking at a replay', practice: 'in a practice duel' }[st.mode] || 'not watching';
    state.textContent = `${st.on ? `On, ${watching}` : 'Off'}. ${st.database.cards.toLocaleString()} cards known.`;
  }).catch((e) => { state.textContent = e.message; });
  return card;
}
