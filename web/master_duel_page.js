/* Future Sight on this PC. The server owns duel state and history. Polling status never reads the game. */
import { featureCard } from './gameroom/page.js';

const API = '/api/masterduel';
const modes = { replay: 'Replay', practice: 'Practice' };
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

function label(title, input) {
  const l = el('label', 'fs-label');
  input.setAttribute('aria-label', title);
  l.append(el('span', '', title), input);
  return l;
}

function input(type, title, placeholder = '') {
  const control = el('input');
  control.type = type;
  control.placeholder = placeholder;
  control.setAttribute('aria-label', title);
  return control;
}

function box(title, rows, placeholder) {
  const control = el('textarea');
  control.rows = rows;
  control.placeholder = placeholder;
  control.setAttribute('aria-label', title);
  return control;
}

function select(options) {
  const control = el('select');
  for (const [value, title] of options) {
    const option = el('option', '', title);
    option.value = value;
    control.append(option);
  }
  return control;
}

function lines(host, list) {
  host.replaceChildren(...list.filter(Boolean).map(t => el('p', 'fs-note', t)));
}

function analysisView(result) {
  const view = el('div', 'fs-result');
  const { lines: routes, fallback, negated_step: step, uncertain, warnings } = result;
  const time = new Date(result.timestamp * 1000).toLocaleTimeString();
  const title = [result.speaker === 'lux' ? 'Lux' : 'Lumi', modes[result.mode], time,
    result.elapsed_ms + ' ms', result.cached && 'Cached'].filter(Boolean).join(' · ');
  view.append(el('h3', '', title));
  if (uncertain.length) {
    const caution = el('div', 'fs-caution');
    lines(caution, uncertain);
    view.append(caution);
  }
  if (!routes.length) view.append(el('p', '', 'No combo found from the available information.'));
  for (const [i, route] of routes.entries()) {
    const list = el('ol');
    list.append(...route.text.map(t => el('li', '', t)));
    view.append(el('h4', '', 'Route ' + (i + 1)), list);
    if (route.limits.length) view.append(el('p', 'fs-note', route.limits.join(' · ')));
  }
  if (step) {
    view.append(el('h4', '', 'If step ' + step + ' of route 1 is negated'));
    view.append(el('p', '', fallback ? fallback.text.join(' → ') : 'No recovery route found.'));
  }
  if (warnings?.length) {
    const risks = el('div', 'fs-caution');
    lines(risks, warnings);
    view.append(el('h4', '', 'Strategic warnings'), risks);
  }
  return view;
}

export function renderMasterDuelPage(main, { api, setTeardown, changed }) {
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  titles.append(el('h1', 'page-title', 'Yu-Gi-Oh! Master Duel'),
    el('div', 'page-sub', 'Future Sight · Permitted replays and practice only. Choosing a mode reads the field once. Competitive assistance is disabled.'));
  header.append(titles);
  const body = el('div', 'page-scroll fs-page');
  const grid = el('div', 'fs-grid');
  page.append(header, body);
  main.replaceChildren(page);
  body.append(grid);

  let state, gone = false, revision = 0, loading = false, pending = '';
  function statusText() {
    const n = el('p', 'fs-note');
    n.setAttribute('role', 'status');
    return n;
  }
  const msg = statusText(), fieldNotice = statusText(), deckNotice = statusText(), knowledgeNotice = statusText();
  const button = (title, send, primary = false) => {
    const b = el('button', primary ? 'btn btn-primary' : 'btn', title);
    b.type = 'button';
    b.addEventListener('click', () => post(send()));
    return b;
  };

  const power = input('checkbox', 'Enable Future Sight');
  const pick = select([['', 'No session'], ...Object.entries(modes)]);
  const client = el('span', 'fs-client');
  const read = button('Read screen', () => ({ read: true }), true);
  const cancel = button('Cancel', () => ({ cancel: true }));
  const session = card('Future Sight', row(label('Enable Future Sight', power), label('Mode', pick),
    client, read, cancel), msg);
  session.classList.add('fs-session');
  power.addEventListener('change', () => post({ enabled: power.checked }));
  pick.addEventListener('change', () => post({ mode: pick.value }));

  const stats = el('dl', 'fs-stats');
  const values = ['Your LP', 'Opponent LP', 'Turn', 'Phase'].map(title => {
    const pair = el('div'), value = el('dd', '', '—');
    pair.append(el('dt', '', title), value);
    stats.append(pair);
    return value;
  });
  const fieldNote = el('p', 'fs-note');
  const seen = el('div');
  const board = el('div', 'fs-field');
  board.setAttribute('role', 'group');
  board.setAttribute('aria-label', 'Field zones');
  const zones = new Map();
  let chosen = 'monster:0:0';
  const picked = el('p', 'fs-note');
  const shown = input('text', 'Card in selected zone', 'Card name');
  const names = el('datalist');
  names.id = 'fs-deck-names';
  shown.setAttribute('list', names.id);
  const theirs = input('checkbox', 'Their card (Extra Monster Zone)');
  const teachCard = button('Teach card', () => ({ teach: chosen, card: shown.value,
    theirs: theirs.checked && chosen.startsWith('emz:') }));
  const teaching = [teachCard, button('Mark empty', () => ({ teach: chosen })),
    button('Forget zone', () => ({ unteach: chosen })),
    button('Teach empty field', () => ({ teach: 'all' }))];
  shown.addEventListener('input', controls);
  shown.addEventListener('keydown', e => { if (e.key === 'Enter' && !teachCard.disabled) teachCard.click(); });
  function zone(id, cls) {
    const b = el('button', cls, '?');
    b.type = 'button';
    b.addEventListener('click', () => {
      chosen = id;
      mark();
      controls();
      if (!shown.disabled) shown.focus();
    });
    zones.set(id, b);
    board.append(b);
  }
  // Opponent zones run in reverse, as drawn in the Steam client.
  for (const [kind, player] of [['spell', 1], ['monster', 1], ['monster', 0], ['spell', 0]]) {
    // The two Extra Monster Zones sit between the monster rows, above columns 2 and 4.
    if (kind === 'monster' && !player) {
      board.append(el('span'));
      zone('emz:x:0', 'fs-zone');
      board.append(el('span'));
      zone('emz:x:1', 'fs-zone');
      board.append(el('span'));
    }
    for (let i = 0; i < 5; i++) {
      zone(kind + ':' + player + ':' + (player ? 4 - i : i), 'fs-zone' + (player ? '' : ' yours'));
    }
  }

  function mark() {
    const says = { empty: 'Empty', changed: 'Unknown', unknown: '?' };
    for (const z of state.field) {
      const b = zones.get(z.zone), text = z.shows === 'card' ? z.card : says[z.shows];
      const title = z.name + ' · ' + (text === '?' ? 'Not read' : text);
      if (b.textContent !== text) b.textContent = text;
      b.title = title;
      b.setAttribute('aria-label', title);
      b.setAttribute('aria-pressed', String(z.zone === chosen));
      b.dataset.shows = z.shows;
      if (z.zone === chosen) picked.textContent = title;
    }
  }

  const readLog = button('Read duel log', () => ({ read_log: true }));
  const logList = el('div');
  const logGroup = details('Duel log', el('p', 'fs-note',
    'Open the duel log in the game, then read it here. Only the lines in view are read; card pictures and icons are not. '
    + 'Summons, used effects and locks read from your own lines are taken into the next analysis.'),
  row(readLog), logList);
  const field = card('Observed field', stats, fieldNote, board, seen, logGroup,
    details('Teach recognition', el('p', 'fs-note',
      'Click a card in the game so its details show, then read the screen: its art is then known in every zone. If a zone is still not recognised, teach it here. Only teach an empty field when all zones are empty. Lessons stay on this PC.'),
    picked, shown, names, label('Their card (Extra Monster Zone)', theirs), row(...teaching), fieldNotice));

  const risks = input('checkbox', 'Include strategic warnings');
  const ask = ['lumi', 'lux'].map(speaker => button(speaker === 'lumi' ? 'Ask Lumi' : 'Ask Lux',
    () => ({ analyse: true, speaker, warnings: risks.checked || speaker === 'lux' }), speaker === 'lumi'));
  const result = el('div');
  const history = el('div');
  const historyGroup = details('Analysis history', history);
  const analysis = card('Combo routes and recovery',
    el('p', 'fs-note', 'Lumi checks routes and recovery. Lux checks the risks. Analysis uses your saved deck, noted hand and last read.'),
    row(...ask, label('Include strategic warnings', risks)), result, historyGroup);

  const saved = select([]);
  const deckName = input('text', 'Deck name', 'Deck name');
  deckName.maxLength = 64;
  const deck = box('Deck list', 5, 'One card per line, e.g. 3 Maliss <P> Dormouse');
  const deckNote = el('div');
  const tags = input('text', 'Engines and variant', 'Engines or variant, separated by commas');
  const importDeck = button('Import deck', () => ({ deck: deck.value, name: deckName.value.trim(), tags: tags.value }));
  const deckFile = input('file', 'YDK or text file');
  deckFile.accept = '.ydk,.txt';
  const picture = input('file', 'Deck editor screenshot');
  picture.accept = 'image/png,image/jpeg';
  const remove = button('Delete deck', () => ({ delete_deck: saved.value }));
  // The file is only read into the list; you check it, then import.
  deckFile.addEventListener('change', async () => {
    const file = deckFile.files[0];
    if (!file) return;
    if (file.size > 20000) deckNotice.textContent = 'That file is too large for a deck list.';
    else {
      deck.value = await file.text();
      deckName.value = file.name.replace(/\.(ydk|txt)$/i, '').slice(0, 64);
      tags.value = '';
    }
    deckFile.value = '';
  });
  // Sent as a JPEG under the server's 1 MB request limit.
  picture.addEventListener('change', async () => {
    const file = picture.files[0];
    picture.value = '';
    if (!file) return;
    try {
      const image = await createImageBitmap(file);
      const canvas = el('canvas');
      let width = Math.min(image.width, 1920), data = '';
      do {
        canvas.width = width;
        canvas.height = Math.round(image.height * width / image.width);
        canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
        data = canvas.toDataURL('image/jpeg', 0.9);
        width = Math.round(width * 0.8);
      } while (data.length > 900000);
      post({ deck_screenshot: data });
    } catch {
      deckNotice.textContent = 'That picture could not be read.';
    }
  });
  const hand = box('Cards in your hand', 2, 'Card names, separated by commas');
  const handNote = el('p', 'fs-note');
  const noteHand = button('Note my hand', () => ({ hand: hand.value }));
  const reset = button('Clear board and hand', () => ({ reset: true }));
  saved.addEventListener('change', () => {
    if (saved.value) post({ select_deck: saved.value });
    else {
      deckName.value = '';
      deck.value = '';
      tags.value = '';
      editor.open = true;
      deckName.focus();
    }
  });
  const editor = details('Import or edit a deck', el('p', 'fs-note',
    'Load a .ydk or text file, or paste a list. A screenshot must be cropped to your Main and Extra Deck in the deck editor; only cards whose art Future Sight has already learned are recognised. Links are not opened.'),
  label('YDK or text file', deckFile), label('Deck editor screenshot', picture), deckName, tags, deck,
  row(importDeck, remove));
  // The Graveyard and banished cards are not read as lists: you type them, or add the card in the panel.
  const piles = [['gy', 'Graveyard'], ['banished', 'Banished']].map(([key, title]) => {
    const list = box('Your ' + title + ' cards', 2, 'Card names, separated by commas');
    const note = el('p', 'fs-note');
    const send = button('Note ' + title, () => ({ [key]: list.value }));
    const add = button('Add card in detail panel', () => ({ note_panel: key }));
    return { key, title, list, note, send, add };
  });
  const pileGroup = details('Graveyard and banished', el('p', 'fs-note',
    'Show a card in the game’s detail panel, choose Read screen, then add it here. You can also type the names.'),
  ...piles.flatMap(p => [p.note, p.list, row(p.send, p.add)]));
  const deckPanel = card('Deck and hand', label('Saved decks', saved), deckNote, editor,
    handNote, hand, row(noteHand, reset), pileGroup, deckNotice);

  const metaBox = box('Meta snapshot', 3,
    '{"source": "where it is from", "as_of": "2026-12-30", "decks": [{"name": "deck", "cards": ["card name"]}]}');
  const metaImport = button('Import meta', () => ({ meta_import: metaBox.value }));
  const metaNote = el('div'), theirDeck = el('div'), metaNotice = statusText();
  const metaPanel = card('Meta and opponent', metaNote, theirDeck,
    details('Import deck lists', el('p', 'fs-note',
      'Paste lists you are allowed to use. Nothing is downloaded. Guesses are never probabilities.'), metaBox, metaImport),
    metaNotice);
  const guideName = input('text', 'Deck type', 'Deck type, e.g. Maliss');
  guideName.maxLength = 64;
  const guideButton = button('Fetch counters and combos', () => ({ fetch_guide: guideName.value.trim() }));
  const guideNote = el('div'), guideNotice = statusText();
  guideName.addEventListener('input', controls);
  guideName.addEventListener('keydown', e => { if (e.key === 'Enter' && !guideButton.disabled) guideButton.click(); });
  const guidePanel = card('Counters and combos', el('p', 'fs-note',
    'Downloads one deck type from masterduelmeta.com, only when you press the button. Players submit it and it is not verified. Then ask, for example, how to counter that deck.'),
  row(guideName, guideButton), guideNote, guideNotice);
  const lookup = input('text', 'Card lookup', 'Exact card name');
  lookup.maxLength = 120;
  const lookupButton = button('Look up card', () => ({ lookup: lookup.value.trim() }));
  const refresh = button('Reload local database', () => ({ refresh: true }));
  const knowledge = el('div'), cardInfo = el('div'), diagnostics = el('div');
  lookup.addEventListener('input', controls);
  lookup.addEventListener('keydown', e => { if (e.key === 'Enter' && !lookupButton.disabled) lookupButton.click(); });
  const data = card('Card knowledge', knowledge, row(lookup, lookupButton), knowledgeNotice, cardInfo,
    details('Database and diagnostics', refresh, el('p', 'fs-note', 'Reloads the local database without downloading cards.'),
      diagnostics, el('h3', '', 'Recognition limits'),
      el('p', 'fs-note', 'Tested at 1920 × 1080 on one field. The reader can identify taught zones, life points, turn and phase. The Extra Monster Zones have not been tried in the game. The duel log is read only on request, and only the lines in view. It does not read face-down cards, or the Graveyard and banished lists. Enter your hand manually.')));
  const left = el('div', 'fs-column'), right = el('div', 'fs-column');
  left.append(field, deckPanel);
  right.append(analysis, metaPanel, guidePanel, data);
  grid.append(session, left, right);

  function logLine(e) {
    const who = { 0: 'You', 1: 'Opponent' }[e.whose];
    if (e.turn != null) return 'Turn ' + e.turn + (who ? ' · ' + who : '');
    if (e.phase) return { main1: 'Main 1', main2: 'Main 2', draw: 'Draw', standby: 'Standby', battle: 'Battle', end: 'End' }[e.phase] + ' Phase';
    return [who, e.card || e.title, e.action].filter(Boolean).join(' · ');
  }

  function controls() {
    const d = state?.diagnostics;
    const busy = !!(pending || d?.busy);
    const active = state?.on && state.mode;
    power.disabled = !state || pending === 'enabled';
    pick.disabled = !state?.on || ['enabled', 'mode'].includes(pending);
    read.disabled = busy || !active || !d?.reader_ready;
    readLog.disabled = read.disabled;
    cancel.hidden = !(d?.busy || ['read', 'analyse', 'cancel'].includes(pending));
    cancel.disabled = pending === 'cancel';
    for (const b of ask) b.disabled = busy || !active;
    for (const b of [saved, deckName, deck, tags, deckFile, picture, importDeck, remove, hand, noteHand, reset, lookup,
      refresh, metaBox, metaImport, guideName, ...piles.flatMap(p => [p.list, p.send])]) b.disabled = !state?.on || busy;
    guideButton.disabled = !state?.on || busy || !guideName.value.trim();
    for (const p of piles) p.add.disabled = !active || busy || !d?.inspected;
    lookupButton.disabled = !state?.on || busy || !lookup.value.trim();
    shown.disabled = busy || !active || !d?.board;
    for (const b of teaching) b.disabled = shown.disabled;
    teachCard.disabled = shown.disabled || !shown.value.trim();
    theirs.disabled = shown.disabled || !chosen.startsWith('emz:');
  }

  function draw(st, action) {
    const { database: db, diagnostics: d, confidence: conf } = st;
    const old = state;
    state = st;
    power.checked = st.on;
    pick.value = st.mode;
    client.textContent = !st.on ? 'Steam · Detection off' : d.window ? 'Steam · Master Duel detected'
      : d.steam_installed ? 'Steam · Installed, window not found'
      : d.steam_installed === false ? 'Steam · Master Duel not installed' : 'Steam · Status unknown';
    const missing = 'Not read';
    const phase = { main1: 'Main 1', main2: 'Main 2' }[d.phase] || d.phase;
    const metrics = [d.lp[0], d.lp[1], { yours: 'Yours', theirs: 'Opponent' }[d.turn], phase];
    values.forEach((v, i) => { v.textContent = metrics[i] ?? missing; });
    fieldNote.textContent = d.error || d.reader_error || (d.busy === 'reading' ? 'Reading the field…' : d.board
      ? 'Last read ' + d.seconds_since_read + 's ago · Opponent above, your zones below.'
      : d.window && d.seconds_since_read != null ? 'The field was obscured. Read again with the field in view.'
        : 'Choose a session and read the screen to identify the field.');
    mark();
    lines(seen, [
      d.inspected && 'Inspected · ' + d.inspected.card + ' (' + d.inspected.confidence + ')',
      ...conf.cards.map(c => (c.yours ? 'Yours' : 'Opponent') + ' · ' + c.zone + ' · ' + c.card + ' (' +
        c.confidence + (c.score == null ? '' : ', match ' + c.score.toFixed(2)) + ')'),
      conf.uncertain.length && 'Uncertain zones · ' + conf.uncertain.join(', '),
    ]);

    if (!old || old.deck.text !== st.deck.text || old.deck.name !== st.deck.name ||
        old.decks.join() !== st.decks.join() || ['deck', 'select_deck', 'delete_deck'].includes(action)) {
      tags.value = st.deck.tags.join(', ');
      saved.replaceChildren(...select([['', 'New deck'], ...st.decks.map(name => [name, name])]).children);
      saved.value = st.deck.name || '';
      deckName.value = st.deck.name || '';
      deck.value = st.deck.text;
      names.replaceChildren(...st.deck.names.map(n => { const o = el('option'); o.value = n; return o; }));
    }
    const check = st.deck.check;
    lines(deckNote, !st.on ? ['Enable Future Sight to choose and validate a deck.'] : !check ? ['No deck imported.'] : [
      st.deck.main + ' main · ' + st.deck.extra + ' extra · ' + (check.ok ? 'Valid' : 'Needs review'),
      st.deck.tags.length && 'Engines · ' + st.deck.tags.join(', '),
      ...check.errors, ...check.warnings,
    ]);
    if (['reset', 'deck', 'select_deck', 'delete_deck'].includes(action) || !st.on && old?.on) hand.value = '';
    if (!st.on && old?.on) cardInfo.replaceChildren();
    handNote.textContent = st.hand.length ? 'Noted · ' + st.hand.join(', ') : 'No cards noted in hand.';
    for (const p of piles) {
      if (['reset', 'deck', 'select_deck', 'delete_deck'].includes(action) || !st.on && old?.on) p.list.value = '';
      p.note.textContent = st[p.key].length ? p.title + ' · ' + st[p.key].join(', ') : 'Nothing noted in ' + p.title + '.';
    }

    const m = st.meta, their = st.opponent;
    lines(metaNote, !st.on ? ['Enable Future Sight to use a meta snapshot.'] : !m?.loaded ? ['No meta snapshot imported.'] : [
      'Snapshot from ' + m.source + ' · ' + m.as_of + ' · ' + m.age_days + ' days old',
      'Decks · ' + m.variants.join(', '),
      st.own_deck?.hypotheses[0] && 'Your deck looks like ' + st.own_deck.hypotheses[0].name,
    ]);
    lines(theirDeck, !st.on ? [] : !their?.confirmed.length ? ['Nothing of the opponent’s deck has been seen.'] : [
      'Seen · ' + their.confirmed.join(', '),
      ...their.hypotheses.map(h => 'Guess (' + h.strength + ') · ' + h.name + ' · from ' + h.evidence.join(', ')
        + (h.possible_hand_traps.length ? ' · may run, unseen: ' + h.possible_hand_traps.join(', ') : '')),
    ]);

    lines(guideNote, !st.on ? ['Enable Future Sight to fetch a guide.'] : !st.guides.length ? ['No guide saved.']
      : st.guides.map(g => g.name + ' · fetched ' + g.retrieved));

    lines(logList, st.log.length ? st.log.map(logLine) : ['No duel log read.']);

    lines(knowledge, db.cards == null ? ['Enable Future Sight to load card data and the Master Duel banlist.'] : [
      (db.local ? 'Local database' : 'Built-in cards') + ' · ' + db.cards.toLocaleString() + ' cards · ' + db.verified + ' with rules',
      'Supported archetypes · ' + db.archetypes.join(', '),
      'Master Duel banlist · ' + (db.banlist || 'Unavailable') + ' · ' + db.banlist_source,
      db.error,
    ]);
    lines(diagnostics, db.cards == null ? ['No active reader.'] : [
      'Schema ' + db.schema + ' · Retrieved ' + db.retrieved,
      d.governor && 'Resource governor · ' + d.governor,
      d.read_ms != null && 'Last screen read · ' + d.read_ms + ' ms',
      d.analysis_ms != null && 'Last analysis · ' + d.analysis_ms + ' ms',
      st.on && (d.reader_error || (d.reader_ready ? 'Screen reader ready' : 'Screen reader unavailable')),
    ]);
    if (old?.history[0]?.timestamp !== st.history[0]?.timestamp || old?.history.length !== st.history.length) {
      history.replaceChildren(...st.history.map(analysisView));
      historyGroup.hidden = !st.history.length;
    }
    if (old?.mode !== st.mode || old?.on !== st.on || ['read', 'deck', 'select_deck', 'delete_deck', 'hand','gy', 'banished', 'note_panel', 'reset', 'teach', 'unteach', 'refresh'].includes(action)) {
      result.replaceChildren(el('p', 'fs-note', st.mode ? 'Ask for an analysis of the current duel.' : 'Choose a replay or practice session to review combos.'));
    }
    controls();
  }

  async function load() {
    if (loading || pending || gone) return;
    loading = true;
    const current = revision;
    try {
      const st = await api(API);
      if (!gone && revision === current) draw(st);
    } catch (e) {
      if (!gone && revision === current) msg.textContent = e.message;
    } finally {
      loading = false;
    }
  }

  async function post(payload) {
    const action = Object.keys(payload)[0];
    if (action === 'delete_deck' && !confirm('Delete the deck "' + payload.delete_deck + '"?')) return;
    const current = ++revision;
    pending = action;
    const notice = ['teach', 'unteach'].includes(action) ? fieldNotice
      : ['deck', 'select_deck', 'delete_deck', 'deck_screenshot', 'hand', 'gy', 'banished', 'note_panel', 'reset'].includes(action) ? deckNotice
        : ['lookup', 'refresh'].includes(action) ? knowledgeNotice : action === 'meta_import' ? metaNotice : action === 'fetch_guide' ? guideNotice : msg;
    for (const n of [msg, fieldNotice, deckNotice, knowledgeNotice, metaNotice, guideNotice]) n.textContent = '';
    notice.textContent = action === 'read' ? 'Reading the field…' : action === 'analyse' ? 'Checking combo routes…' : 'Working…';
    if (action === 'lookup' || action === 'refresh') cardInfo.replaceChildren();
    if (action === 'analyse') result.replaceChildren(el('p', 'fs-note', msg.textContent));
    if (action === 'cancel') result.replaceChildren(el('p', 'fs-note', 'Cancelling…'));
    controls();
    try {
      const response = await api(API, { method: 'POST', csrf: true, body: payload });
      if (gone || revision !== current) return;
      draw(response.status, action);
      notice.textContent = response.message;
      if (action === 'enabled') changed?.(response.status.on);
      if (response.status.diagnostics.busy) {
        clearTimeout(timer);
        timer = setTimeout(poll, 500);
      }
      if (action === 'analyse') result.replaceChildren(analysisView(response.result));
      if (action === 'cancel') result.replaceChildren(el('p', 'fs-note', response.message));
      if (action === 'deck_screenshot') {
        // No name, so importing it can't overwrite a saved deck by accident.
        deck.value = response.result.text;
        deckName.value = '';
        tags.value = '';
        editor.open = true;
      }
      if (action === 'lookup') {
        const c = response.result;
        lines(cardInfo, [c.name + ' · ' + c.kind, c.supported ? 'Rules supported' : 'Description only',
          c.text, c.source + ' · ' + c.elapsed_ms + ' ms']);
      }
    } catch (e) {
      if (gone || revision !== current) return;
      notice.textContent = e.message;
      if (action === 'analyse' || action === 'cancel') result.replaceChildren(el('p', 'fs-note', e.message));
      if (state) {
        power.checked = state.on;
        pick.value = state.mode;
        saved.value = state.deck.name || '';
      }
    } finally {
      if (current === revision) {
        pending = '';
        controls();
      }
    }
  }

  controls();
  let timer;
  async function poll() {
    if (gone) return;
    if (!document.hidden) await load();
    if (!gone) timer = setTimeout(poll, state?.diagnostics.busy ? 500 : 5000);
  }
  setTeardown(() => { gone = true; clearTimeout(timer); });
  return poll();
}

/* The helper's card among the games on Activities. */
export function duelCard({ api }) {
  const { card, state } = featureCard('a', 'duel', 'Yu-Gi-Oh! Master Duel',
    'Review a replay or practice duel with Future Sight. Lumi and Lux stay quiet until you ask.');
  card.href = '#/masterduel';
  api(API).then(st => {
    const session = modes[st.mode] || 'No session';
    state.textContent = st.on && st.database.cards != null
      ? session + ' · ' + st.database.cards.toLocaleString() + ' cards known' : 'Off';
  }).catch(e => { state.textContent = e.message; });
  return card;
}
