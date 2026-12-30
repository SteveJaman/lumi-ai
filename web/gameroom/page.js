/* The Game Room in Activities: the shelf of games, setting a table, the matches that are on, Game Night, records and the
 * switches. The table itself is table.js. Everything comes from /api/gameroom*; what a seat may not see never gets here. */
import { el, svg, button, face, mountTable, needSheet } from './table.js';
import { art } from './art.js';

const S = { tab: 'play', open: null, category: 'All', world: false };          // world: Minecraft's own screen is open
const WHO = [['me', 'You'], ['lumi', 'Lumi'], ['lux', 'Lux'], ['easy', 'Computer, easy'], ['medium', 'Computer, medium'], ['hard', 'Computer, hard'], ['open', 'Free seat for a guest']];
const ago = (t) => { const m = (Date.now() / 1000 - t) / 60; return m < 1 ? 'just now' : m < 60 ? `${Math.round(m)} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : new Date(t * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }); };

/** Open Minecraft's own screen in Activities, now or when the page opens. */
let live = null;
export function showMinecraft() { if (S.open) live?.leave(); S.open = null; S.tab = 'play'; S.world = true; live?.draw(); }

/** A large card for a game with its own screen: built once and kept, since the shelf draws itself again every few seconds. */
export function featureCard(tag, kind, name, blurb) {
  const card = el(tag, `gr-game gr-feature is-${kind}`), art = el('i', 'gr-feature-art'), state = el('small', '', 'Checking…');
  art.setAttribute('aria-hidden', 'true'); card.append(art, el('b', '', name), el('span', '', blurb), state);
  return { card, state };
}

function minecraftCard(api, root) {
  const { card, state } = featureCard('button', 'minecraft', 'Minecraft', 'She joins your world, plays on her own and takes your orders.');
  card.type = 'button';
  card.addEventListener('click', () => {
    showMinecraft();
    const panel = root.closest('.gr-host')?.querySelector('#game-card'); if (!panel) return;
    panel.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
    panel.querySelector('#game-toggle')?.focus({ preventScroll: true });
  });
  api('/api/game/status?game=minecraft').then((s) => {
    state.textContent = s?.agent?.crashed ? 'Game agent crashed' : s?.agent?.running ? 'Playing now' : s?.enabled ? 'Starting' : 'Off';
  }).catch(() => { state.textContent = 'Status unavailable'; });
  return card;
}

export function mountGameRoom(root, { api, setTeardown = () => {}, host = true, minecraft = false, duel = null }) {
  needSheet('/web/gameroom/gameroom.css'); needSheet('/web/gameroom/room.css');
  let lobby = null, table = null, timer = 0, gone = false, setup = null;
  root.classList.add('gr'); root.replaceChildren(el('p', 'dim', 'Opening the Game Room…'));
  const page = root.closest('.gr-host'); page?.classList.add('has-room');                    // Minecraft's panel is only there on its own screen (style.css)
  if (!minecraft) S.world = false;
  const world = minecraft ? minecraftCard(api, root) : null;
  const post = (body) => api('/api/gameroom', { method: 'POST', body, csrf: true });
  const game = (id) => lobby?.games.find((g) => g.id === id);
  const note = (text, bad) => { root.querySelector('.gr-said')?.remove(); const p = el('p', `gr-said${bad ? ' bad' : ''}`, text); p.setAttribute('role', bad ? 'alert' : 'status'); root.prepend(p); setTimeout(() => p.remove(), 6000); };
  const run = async (body, then) => { try { const r = await post(body); if (r.games) lobby = r; then ? then(r) : draw(); } catch (e) { note(e.message, true); } };

  function open(id) {
    S.open = id; table?.close(); root.replaceChildren(); root.closest('.gr-host')?.classList.add('at-table');
    table = mountTable(root, { get: (v) => api(`/api/gameroom/match?id=${encodeURIComponent(S.open)}&since=${v}${host && document.hasFocus() && matchMedia('(display-mode: fullscreen)').matches ? '&full=1' : ''}`), post: (b) => post({ id: S.open, ...b }), game,
      leave: () => { table?.close(); table = null; S.open = null; root.closest('.gr-host')?.classList.remove('at-table'); load(); }, open });
  }
  async function load(quiet) {
    clearTimeout(timer); if (gone) return;
    try { lobby = await api('/api/gameroom'); if (gone || S.open) return; if (!quiet || !root.contains(document.activeElement) || document.activeElement.tagName === 'BUTTON') draw(quiet); }
    catch (e) {
      if (gone) return;
      page?.classList.remove('has-room');                                                     // no shelf to open Minecraft from: show its panel
      root.replaceChildren(el('p', 'gr-said', e.status === 404 ? 'The Game Room is new. Restart Lumi once to open it.' : `The Game Room can’t be opened: ${e.message}`)); if (e.status === 404) return;
    }
    timer = setTimeout(() => load(true), 5000);
  }

  /* ---- the shelf ---- */
  function names(seats) { return seats.map((s) => s.name).join(', '); }
  function liveRow(m) {
    const li = el('li', 'gr-live'), t = el('div', 'gr-live-text'), f = el('span', 'gr-faces'); m.seats.slice(0, 4).forEach((s) => f.append(face(s, 'calm', 34)));
    t.append(el('b', '', game(m.game)?.name || m.game), el('small', '', `${names(m.seats)}, ${{ playing: m.auto ? 'started by themselves' : 'playing now', paused: 'paused', waiting: 'waiting for a player' }[m.status]}`));
    li.append(f, t, button('btn btn-sm btn-primary', m.seat != null ? (m.status === 'paused' ? 'Carry on' : 'Back to the table') : 'Watch', () => open(m.id))); return li;
  }
  function drawPlay(box) {
    if (lobby.asked) {
      const a = lobby.asked, b = el('section', 'gr-asked'), t = el('div'); t.append(el('b', '', `${a.who === 'lux' ? 'Lux' : 'Lumi'} wants to play ${game(a.game)?.name}`), el('p', '', a.line));
      b.append(face({ who: a.who }, 'talk', 64), t, button('btn btn-primary', 'Play', () => run({ do: 'asked', yes: true }, (r) => r.id && open(r.id))), button('btn', 'Not now', () => run({ do: 'asked', yes: false }))); box.append(b);
    }
    if (lobby.live.length) { const ul = el('ul', 'gr-lives gr-tables'); const all = S.tables || lobby.live.length <= 6; ul.append(...(all ? lobby.live : lobby.live.slice(0, 6)).map(liveRow)); box.append(el('h3', '', lobby.live.length > 1 ? 'Tables' : 'On the table'), ul);
      if (!all) { const more = button('btn btn-sm btn-ghost', `Show all ${lobby.live.length} tables`, () => { S.tables = true; draw(); }); more.style.justifySelf = 'start'; box.append(more); } }
    if (!lobby.live.length && !lobby.asked) { const h = el('div', 'gr-hello'); h.append(el('h3', '', 'What are we playing?'), el('p', '', 'Pick a game, or just say it: “Lux, play chess with me.”')); box.append(h); }
    const cats = ['All', ...new Set(lobby.games.map((g) => g.category))], bar = el('div', 'gr-cats'); bar.setAttribute('role', 'group'); bar.setAttribute('aria-label', 'Kind of game');
    if (!cats.includes(S.category)) S.category = 'All';
    for (const c of cats) { const b = button('gr-chip', c, () => { S.category = c; draw(); }); b.setAttribute('aria-pressed', String(c === S.category)); bar.append(b); }
    const shelf = el('ul', 'gr-shelf');
    for (const g of lobby.games.filter((x) => S.category === 'All' || x.category === S.category)) {
      const li = el('li'), b = button('gr-game', null, () => { setup = { game: g }; preset('lumi'); draw(); });
      b.append(svg(art(g.id)), el('b', '', g.name), el('span', '', g.blurb), el('small', '', g.seats[0] === g.seats[1] ? `${g.seats[0]} players` : `${g.seats[0]} to ${g.seats[1]} players`)); li.append(b); shelf.append(li);
    }
    const large = [[duel, 'Cards and dice'], [world, 'Co-op']].filter(([card, kind]) => card && ['All', kind].includes(S.category));      // real games with their own screens
    const features = el('div', 'gr-features'); features.append(...large.map(([card]) => card));
    box.append(bar, ...(large.length ? [features] : []), shelf);
  }

  /* ---- setting a table ---- */
  const seatNow = (w) => ['easy', 'medium', 'hard'].includes(w) ? { who: 'bot', level: w } : w;
  function preset(kind) {
    const g = setup.game, base = { lumi: ['me', 'lumi'], lux: ['me', 'lux'], both: ['me', 'lumi', 'lux'], sisters: ['lumi', 'lux'], bot: ['me', 'medium'], solo: ['me'] }[kind] || ['me', 'lumi'];
    const seats = base.slice(0, Math.max(g.seats[1], 1)); while (seats.length < g.seats[0]) seats.push('medium');
    if (g.needs_teams && seats.length % 2) seats.push('medium');
    setup.kind = kind; setup.seats = seats.map((w, i) => ({ who: w, mode: '', team: g.needs_teams ? i % 2 : i })); setup.teams = g.needs_teams; setup.opts ||= Object.fromEntries(g.options.map((o) => [o.key, o.default]));
  }
  /* how a sister plays when you don't pick: the same rule as Room.usual */
  const usual = () => { const g = setup.game; return g.brain && lobby.settings.skill === 'pro' && !Object.entries(g.together || {}).some(([k, v]) => v.includes(setup.opts[k])) ? 'pro' : 'own'; };
  function drawSetup(box) {
    const g = setup.game, s = setup, head = el('div', 'gr-sethead'), t = el('div'); const how = el('details'); how.append(el('summary', '', 'How it’s played'), el('p', 'dim', g.rules)); t.append(el('h3', '', g.name), el('p', 'dim', g.blurb), how); head.append(svg(art(g.id)), t);
    box.append(button('btn btn-sm btn-ghost gr-back', 'All games', () => { setup = null; draw(); }), head);
    const quick = el('div', 'gr-cats'); quick.setAttribute('role', 'group'); quick.setAttribute('aria-label', 'Who plays');
    const kinds = [['lumi', g.coop ? 'You and Lumi' : 'You against Lumi', 2], ['lux', g.coop ? 'You and Lux' : 'You against Lux', 2], ['both', 'All three of you', 3], ['sisters', g.coop ? 'Lumi and Lux' : 'Lumi against Lux', 2], ['bot', g.coop ? 'You and a computer' : 'You against the computer', 2], ['solo', 'Just you', 1]];
    for (const [k, label, n] of kinds) if (n <= g.seats[1] && (k !== 'solo' || g.seats[0] === 1)) { const b = button('gr-chip', label, () => { preset(k); draw(); }); b.setAttribute('aria-pressed', String(s.kind === k)); quick.append(b); }
    box.append(quick);
    const list = el('ol', 'gr-setseats');
    s.seats.forEach((x, i) => {
      const li = el('li'); li.style.setProperty('--seat', `var(--seat-${i})`);
      const who = el('select', 'select'); who.setAttribute('aria-label', `Player ${i + 1}`);
      for (const [v, label] of WHO) { if (v === 'open' && !lobby.host) continue; const taken = ['me', 'lumi', 'lux'].includes(v) && s.seats.some((y, j) => j !== i && y.who === v); if (taken || (['easy', 'medium', 'hard'].includes(v) && !g.levels.includes(v))) continue; const o = el('option', '', label); o.value = v; who.append(o); }
      if (g.levels.includes('master')) { const o = el('option', '', 'Computer, master (Stockfish)'); o.value = 'master'; who.append(o); }
      who.value = x.who; who.addEventListener('change', () => { x.who = who.value; x.mode = ''; s.kind = ''; draw(); });
      li.append(face({ who: x.who, kind: ['lumi', 'lux'].includes(x.who) ? 'sister' : x.who === 'me' ? 'human' : x.who === 'open' ? 'open' : 'bot', name: 'You', level: x.who }, 'calm', 44), who);
      if ((g.assist || g.brain) && ['lumi', 'lux'].includes(x.who)) {
        const m = el('select', 'select'); m.setAttribute('aria-label', 'How she plays'); for (const [v, l] of [...(g.brain ? [['pro', 'Plays to win, with her game brain']] : []), ['own', 'Thinks for herself'], ...(g.assist ? [['assist', `Consults ${g.assist}`]] : [])]) { const o = el('option', '', l); o.value = v; m.append(o); }
        m.value = x.mode || usual(); m.addEventListener('change', () => { x.mode = m.value; }); li.append(m);
      }
      if (s.teams) { const tm = el('select', 'select'); tm.setAttribute('aria-label', 'Team'); for (const n of [0, 1]) { const o = el('option', '', `Team ${n + 1}`); o.value = n; tm.append(o); } tm.value = x.team % 2; tm.addEventListener('change', () => { x.team = Number(tm.value); }); li.append(tm); }
      if (s.seats.length > g.seats[0]) { const r = button('btn btn-sm btn-ghost', 'Remove', () => { s.seats.splice(i, 1); s.kind = ''; if (!s.teams) s.seats.forEach((y, j) => { y.team = j; }); draw(); }); r.setAttribute('aria-label', `Remove player ${i + 1}`); li.append(r); }
      list.append(li);
    });
    box.append(el('h4', '', 'At the table'), list);
    const row = el('div', 'gr-row');
    if (s.seats.length < g.seats[1]) row.append(button('btn btn-sm', 'Add a player', () => { const free = ['me', 'lumi', 'lux'].find((w) => !s.seats.some((x) => x.who === w)) || 'medium'; s.seats.push({ who: free, mode: '', team: s.teams ? s.seats.length % 2 : s.seats.length }); s.kind = ''; draw(); }));
    if (!g.needs_teams && g.teams.length && s.seats.length >= 4) { const b = button('gr-chip', 'Play in teams', () => { s.teams = !s.teams; s.seats.forEach((x, i) => { x.team = s.teams ? i % 2 : i; }); draw(); }); b.setAttribute('aria-pressed', String(!!s.teams)); row.append(b); }
    if (row.childElementCount) box.append(row);
    if (g.options.length) {
      const o = el('div', 'gr-opts');
      for (const x of g.options) { const l = el('label', '', x.label), sel = el('select', 'select'); x.choices.forEach(([, label], i) => { const op = el('option', '', label); op.value = i; sel.append(op); }); sel.value = x.choices.findIndex((c) => c[0] === s.opts[x.key]); sel.addEventListener('change', () => { s.opts[x.key] = x.choices[sel.value][0]; draw(); }); l.append(sel); o.append(l); }
      box.append(el('h4', '', 'Rules for this match'), o);
    }
    const in_ = s.seats.map((x) => x.who), out = ['lumi', 'lux'].filter((w) => !in_.includes(w));
    if (out.length) {
      const f = el('fieldset', 'gr-watchers'); f.append(el('legend', '', 'Watching and commenting'));
      for (const w of out) { const l = el('label'), c = el('input'); c.type = 'checkbox'; c.checked = !!s[`watch_${w}`]; c.addEventListener('change', () => { s[`watch_${w}`] = c.checked; }); l.append(c, w === 'lux' ? 'Lux' : 'Lumi'); f.append(l); }
      box.append(f);
    }
    const go = button('btn btn-primary gr-go', 'Start the match', () => { go.disabled = true; run({ do: 'start', game: g.id, seats: s.seats.map((x) => (['lumi', 'lux'].includes(x.who) ? { who: x.who, mode: x.mode || usual() } : x.who === 'master' ? { who: 'bot', level: 'master' } : seatNow(x.who))),
      opts: s.opts, teams: s.teams ? s.seats.map((x) => x.team % 2) : null, watching: out.filter((w) => s[`watch_${w}`]), shuffle: !s.teams && !g.coop, reveal: !in_.includes('me') && !in_.includes('open') }, (m) => { setup = null; open(m.id); }).finally(() => { go.disabled = false; }); });
    box.append(go);
  }

  /* ---- Game Night ---- */
  const N = { games: null, players: ['me', 'lumi', 'lux'], how: 'rounds', rounds: 1, random: true };
  const HOWS = [['rounds', 'Everybody at one table'], ['league', 'Everybody meets everybody'], ['knockout', 'Knock-out']];
  const nameOf = (n, pid) => n.players.find((p) => p.pid === pid)?.name || pid;
  function drawNight(box) {
    const n = lobby.night, on = n && n.status !== 'over';
    if (n) {
      const s = el('section', 'gr-night'); s.append(el('h3', '', n.status === 'over' ? (n.early ? 'Game Night ended early' : n.champion ? `${nameOf(n, n.champion)} won Game Night` : 'Game Night ended level') : `Game ${Math.min(n.done + 1, n.total)} of ${n.total}`));
      if (on) {
        const step = n.next, line = n.status === 'break' ? `Next is ${game(step.game)?.name}: ${step.who.map((p) => nameOf(n, p)).join(', ')}. It starts in ${n.in} seconds.` : n.status === 'paused' ? (n.idea || 'Paused. Carry on when you like.') : `${game(step?.game)?.name} is being played.`;
        s.append(el('p', '', line)); if (n.wish) { const w = el('div', 'gr-asked'), t = el('div'); t.append(el('b', '', `${n.wish.who === 'lux' ? 'Lux' : 'Lumi'} would rather play ${game(n.wish.game)?.name}`), el('p', '', n.wish.line)); w.append(face({ who: n.wish.who }, 'talk', 56), t, button('btn', 'Play that instead', () => run({ do: 'night_next', wish: true }, (r) => (r.night?.match ? open(r.night.match) : draw())))); s.append(w); } const row = el('div', 'gr-row');
        if (n.match) row.append(button('btn btn-primary', 'Go to the table', () => open(n.match)));
        if (n.status === 'break') row.append(button('btn btn-primary', 'Start it now', () => run({ do: 'night_next' }, (r) => (r.night?.match ? open(r.night.match) : draw()))));
        row.append(n.status === 'paused' ? button('btn btn-primary', 'Resume', () => run({ do: 'night_resume' })) : button('btn', 'Pause', () => run({ do: 'night_pause' })), button('btn btn-danger', 'End Game Night', () => run({ do: 'night_stop' }))); s.append(row);
      }
      const ol = el('ol', 'gr-score'); for (const [p, x] of Object.entries(n.score).sort((a, b) => b[1] - a[1])) { const li = el('li'); li.append(el('span', '', nameOf(n, p)), el('b', '', `${x} ${x === 1 ? 'point' : 'points'}`)); ol.append(li); }
      s.append(ol); if (n.results.length) { const ul = el('ul', 'gr-results'); n.results.forEach((r) => ul.append(el('li', '', `${game(r.game)?.name || r.game}: ${r.ending}`))); s.append(ul); }
      box.append(s); if (on) return;
    }
    N.games ||= lobby.games.filter((g) => g.seats[0] <= 3 && g.seats[1] >= 3 && !g.coop && !g.needs_teams).map((g) => g.id).slice(0, 4);
    box.append(el('h3', '', 'Plan a Game Night'), el('p', 'dim', 'Several games in a row with one score: three points for a win, one for a draw. There’s a short break between games, and you can stop at any time.'));
    const games = el('div', 'gr-cats'); games.setAttribute('role', 'group'); games.setAttribute('aria-label', 'Games');
    for (const g of lobby.games) { const b = button('gr-chip', g.name, () => { N.games = N.games.includes(g.id) ? N.games.filter((x) => x !== g.id) : [...N.games, g.id]; draw(); }); b.setAttribute('aria-pressed', String(N.games.includes(g.id))); games.append(b); }
    const who = el('div', 'gr-cats'); who.setAttribute('role', 'group'); who.setAttribute('aria-label', 'Players');
    for (const [v, label] of WHO.slice(0, 6)) { const b = button('gr-chip', label, () => { N.players = N.players.includes(v) ? N.players.filter((x) => x !== v) : [...N.players, v]; draw(); }); b.setAttribute('aria-pressed', String(N.players.includes(v))); who.append(b); }
    const o = el('div', 'gr-opts'); const pick = (label, items, key) => { const l = el('label', '', label), sel = el('select', 'select'); items.forEach(([v, t]) => { const x = el('option', '', t); x.value = v; sel.append(x); }); sel.value = N[key]; sel.addEventListener('change', () => { N[key] = key === 'rounds' ? Number(sel.value) : key === 'random' ? sel.value === 'true' : sel.value; }); l.append(sel); o.append(l); };
    pick('How you play', HOWS, 'how'); pick('Rounds', [[1, 'Once through'], [2, 'Twice'], [3, 'Three times']], 'rounds'); pick('Order', [['true', 'Shuffled'], ['false', 'As picked']], 'random');
    box.append(el('h4', '', 'Games'), games, el('h4', '', 'Players'), who, o, button('btn btn-primary gr-go', 'Start Game Night', () => run({ do: 'night', games: N.games, players: N.players.map(seatNow), how: N.how, rounds: N.rounds, random: N.random }, (r) => (r.night?.match ? open(r.night.match) : draw()))));
  }

  /* ---- records ---- */
  const R = { game: '', data: null, ask: '' };
  async function drawRecords(box) {
    const wait = el('p', 'dim', 'Looking it up…'); box.append(wait);
    try { R.data = await api(`/api/gameroom/history?game=${R.game}`); } catch (e) { wait.textContent = e.message; return; }
    if (S.tab !== 'records' || !box.isConnected) return; const h = R.data; box.replaceChildren();
    const sel = el('select', 'select gr-filter'); sel.setAttribute('aria-label', 'Game'); for (const [v, t] of [['', 'All games'], ...lobby.games.map((g) => [g.id, g.name])]) { const o = el('option', '', t); o.value = v; sel.append(o); } sel.value = R.game; sel.addEventListener('change', () => { R.game = sel.value; draw(); }); box.append(sel);
    if (!h.matches.length) { box.append(el('p', 'dim', 'No match has been played to the end here yet.')); return; }
    const wrap = el('div', 'gr-tablewrap'), tb = el('table', 'gr-board'), hr = el('tr'); for (const x of ['Player', 'Points', 'Won', 'Lost', 'Drawn', 'Streak', 'Best']) { const th = el('th', '', x); th.scope = 'col'; hr.append(th); } const thd = el('thead'); thd.append(hr); const body = el('tbody');
    for (const p of h.table) { const tr = el('tr'), th = el('th'); th.scope = 'row'; const n = el('span', 'gr-who'); n.append(face({ who: p.pid, kind: p.kind, name: p.name, level: p.pid.split(':')[1] }, 'calm', 30), el('span', '', p.name + (p.brain ? ' (game brain)' : p.assisted ? ' (with the engine)' : ''))); th.append(n); tr.append(th, ...[p.points, p.won, p.lost, p.drew, p.streak, p.best].map((x) => el('td', '', x))); body.append(tr); }
    tb.append(thd, body); wrap.append(tb); box.append(el('h3', '', 'Leaderboard'), wrap);
    const all = Object.entries(h.achievements).filter(([, a]) => a.length);
    if (all.length) { box.append(el('h3', '', 'Achievements')); const g = el('div', 'gr-feats'); for (const [pid, a] of all) { const d = el('section'); d.append(el('h4', '', h.table.find((p) => p.pid === pid)?.name || pid)); const ul = el('ul'); a.slice().reverse().forEach((x) => { const li = el('li'); li.append(el('b', '', x.name), el('small', '', `${x.about}, ${ago(x.at)}`)); ul.append(li); }); d.append(ul); g.append(d); } box.append(g); }
    const ul = el('ul', 'gr-lives'); for (const m of h.matches) {
      const li = el('li', 'gr-live'), t = el('div', 'gr-live-text'), won = m.seats.filter((s) => s.result === 'won').map((s) => s.name); t.append(el('b', '', game(m.game)?.name || m.game), el('small', '', `${names(m.seats)}. ${won.length ? `${won.join(' and ')} won` : m.seats.some((s) => s.result === 'played') ? 'Played to the end' : m.seats.some((s) => s.result === 'lost') ? 'Lost together' : 'A draw'}${m.why ? ` (${m.why})` : ''}, ${ago(m.ended)}`));
      li.append(t, button('btn btn-sm', 'Look back', () => open(m.id)));
      if (lobby.host) li.append(R.ask === m.id ? button('btn btn-sm btn-danger', 'Really delete', () => run({ do: 'delete', id: m.id }, () => { R.ask = ''; draw(); })) : button('btn btn-sm btn-ghost', 'Delete', () => { R.ask = m.id; draw(); })); ul.append(li);
    }
    box.append(el('h3', '', 'Matches'), ul);
    if (lobby.host) box.append(R.ask === 'all' ? button('btn btn-danger', 'Yes, delete every finished match and record', () => run({ do: 'delete', all: true }, () => { R.ask = ''; draw(); })) : button('btn btn-ghost', 'Delete all records', () => { R.ask = 'all'; draw(); }));
  }

  /* ---- switches ---- */
  function drawSettings(box) {
    const s = lobby.settings, sw = (key, label, about) => { const l = el('label', 'gr-switch'), t = el('span'), c = el('input'); c.type = 'checkbox'; c.checked = s[key]; c.disabled = !lobby.host; c.setAttribute('role', 'switch'); t.append(el('b', '', label), el('small', '', about)); c.addEventListener('change', () => run({ do: 'settings', set: { [key]: c.checked } })); l.append(t, c); return l; };
    box.append(sw('autonomous', 'They may play by themselves', 'Lumi and Lux start matches with each other or the computer when it’s quiet. Never in Gaming Mode, a call or Do Not Disturb.'),
      sw('invites', 'They may ask you to play', 'Now and then, when you’re at the PC. If you say no, they leave it for a few hours.'),
      sw('voice', 'Speak at the table', 'What they say during a match is spoken, not only written.'));
    const l = el('label', 'gr-switch'), t = el('span'), sel = el('select', 'select'); t.append(el('b', '', 'Table talk'), el('small', '', 'How often they comment on a match. They still answer when you say something to them.'));
    for (const [v, n] of [['quiet', 'Quiet'], ['some', 'Now and then'], ['lots', 'A lot']]) { const o = el('option', '', n); o.value = v; sel.append(o); } sel.value = s.commentary; sel.disabled = !lobby.host; sel.addEventListener('change', () => run({ do: 'settings', set: { commentary: sel.value } })); l.append(t, sel); box.append(l);
    const k = el('label', 'gr-switch'), kt = el('span'), ks = el('select', 'select'); kt.append(el('b', '', 'How Lumi and Lux play'), el('small', '', 'With her game brain, a program that only plays that game picks her moves, as well as it can, and she does the talking. Or she thinks for herself: slower, and she makes mistakes. You can pick differently for each match.'));
    for (const [v, n] of [['pro', 'To win'], ['own', 'Thinking for themselves']]) { const o = el('option', '', n); o.value = v; ks.append(o); } ks.value = s.skill || 'pro'; ks.disabled = !lobby.host; ks.addEventListener('change', () => run({ do: 'settings', set: { skill: ks.value } })); k.append(kt, ks); box.append(k);
    if (!lobby.host) box.append(el('p', 'dim', 'These can be changed on the PC Lumi runs on.'));
    if (lobby.invites.length) { box.append(el('h3', '', 'Invitations that still work')); const ul = el('ul', 'gr-lives'); for (const x of lobby.invites) { const li = el('li', 'gr-live'), d = el('div', 'gr-live-text'); d.append(el('b', '', x.name || 'Not used yet'), el('small', '', `Until ${new Date(x.until * 1000).toLocaleString(undefined, { weekday: 'short', hour: '2-digit', minute: '2-digit' })}`)); li.append(d, button('btn btn-sm', 'Take it back', () => run({ do: 'revoke', guest: x.id }))); ul.append(li); } box.append(ul); }
  }

  function draw(quiet) {
    if (S.open || !lobby) return;
    page?.classList.add('has-room'); page?.classList.toggle('at-world', S.world); page?.classList.toggle('at-shelf', S.tab === 'play' && !setup && !S.world);
    if (quiet && (S.world || setup || S.tab === 'records' || S.tab === 'settings')) return;
    const bar = el('div', 'gr-tabs gr-pagetabs'); bar.setAttribute('role', 'tablist');
    for (const [id, label] of [['play', 'Games'], ['night', 'Game Night'], ['records', 'Records'], ['settings', 'Settings']]) { const b = button(`gr-tab${S.tab === id ? ' on' : ''}`, label, () => { S.tab = id; setup = null; S.world = false; draw(); }); b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(S.tab === id)); bar.append(b); }
    const box = el('div', 'gr-body'); const said = root.querySelector('.gr-said'); root.replaceChildren(...(said ? [said] : []), bar, box);
    if (S.world) box.append(button('btn btn-sm btn-ghost gr-back', 'All games', () => { S.world = false; draw(); }));
    else if (S.tab === 'play') setup ? drawSetup(box) : drawPlay(box); else ({ night: drawNight, records: drawRecords, settings: drawSettings })[S.tab](box);
  }
  (async () => { await load(); if (S.open && !gone) open(S.open); })();
  live = { draw: () => { setup = null; draw(); }, leave: () => { table?.close(); table = null; page?.classList.remove('at-table'); load(); } };
  setTeardown(() => { gone = true; live = null; clearTimeout(timer); table?.close(); });
  return { open };
}
