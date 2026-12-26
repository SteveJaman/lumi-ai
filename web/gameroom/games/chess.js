/* Chess: the board (click, drag or keys), the clocks, the moves you can step back through, and the look back when it's over.
 * The server sends the start and the moves; every position on the way is worked out here. The pieces are drawn for Lumi. */
const FILES = 'abcdefgh';
const NAMES = { p: 'pawn', n: 'knight', b: 'bishop', r: 'rook', q: 'queen', k: 'king' };
const WORTH = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };
const FOOT = '<path d="M25 90c-2 0-3-1-3-3 0-7 5-11 12-11h32c7 0 12 4 12 11 0 2-1 3-3 3z"/>';
const ART = {
  p: `<path d="M42 50c0 12-5 18-11 26h38c-6-8-11-14-11-26z"/><path d="M37 45h26c5 0 5 8 0 8H37c-5 0-5-8 0-8z"/><circle cx="50" cy="32" r="13.5"/>${FOOT}`,
  n: `<path d="M33 77c0-15 13-19 14-31-5 1-9 4-13 9-4 6-12 6-15 0-2-4 0-8 3-12 5-6 5-13 11-18l-2-14 13 7c20-1 34 17 32 59z"/>${FOOT}<path class="chess-line" d="M54 24c12 9 15 26 13 43M24 50l4 2"/><circle class="chess-dot" cx="40" cy="33" r="3"/>`,
  b: `<path d="M41 62c0 6-4 10-8 15h34c-4-5-8-9-8-15z"/><path d="M50 19c15 10 21 20 21 30 0 7-4 12-9 15H38c-5-3-9-8-9-15 0-10 6-20 21-30z"/><circle cx="50" cy="14" r="6"/>${FOOT}<path class="chess-line" d="M59 31L47 45M37 64h26"/>`,
  r: `<path d="M37 44h26l4 33H33z"/><path d="M26 17h12v8h7v-8h10v8h7v-8h12v20l-9 9H35l-9-9z"/>${FOOT}<path class="chess-line" d="M36 46h28M34 70h32"/>`,
  q: `<path d="M20 34l13 20 3-30 14 27 14-27 3 30 13-20-9 34c-3 3-3 6-2 9H31c1-3 1-6-2-9z"/><circle cx="19" cy="30" r="5.5"/><circle cx="35" cy="20" r="5.5"/><circle cx="50" cy="45" r="0"/><circle cx="65" cy="20" r="5.5"/><circle cx="81" cy="30" r="5.5"/>${FOOT}<path class="chess-line" d="M30 67c12-4 28-4 40 0"/>`,
  k: `<path d="M46 5h8v7h7v8h-7v9h-8v-9h-7v-8h7z"/><path d="M50 27c6 0 9 5 8 11 5-6 22-6 23 8 1 10-9 17-12 23-1 3-1 5 0 8H31c1-3 1-5 0-8-3-6-13-13-12-23 1-14 18-14 23-8-1-6 2-11 8-11z"/>${FOOT}<path class="chess-line" d="M31 67c12-4 26-4 38 0M50 42v18"/>`,
};
const art = (p) => { const low = p.toLowerCase(); return `<svg viewBox="0 0 100 100" class="chess-art ${p === low ? 'black' : 'white'}" aria-hidden="true">${ART[low]}</svg>`; };
const at = (name) => FILES.indexOf(name[0]) + 8 * (Number(name[1]) - 1);
const nameOf = (q) => FILES[q & 7] + ((q >> 3) + 1);

function fromFen(fen) {
  const out = Array(64).fill('');
  fen.split(' ')[0].split('/').forEach((row, i) => { let f = 0; for (const c of row) { if (c >= '1' && c <= '8') f += Number(c); else out[(7 - i) * 8 + f++] = c; } });
  return out;
}
function after(pos, m) {
  const p = [...pos], f = at(m), t = at(m.slice(2)), x = p[f];
  if (x.toLowerCase() === 'p' && (f & 7) !== (t & 7) && !p[t]) p[(f >> 3) * 8 + (t & 7)] = '';
  if (x.toLowerCase() === 'k' && Math.abs(f - t) === 2) { const [a, b] = t > f ? [t + 1, t - 1] : [t - 2, t + 1]; p[b] = p[a]; p[a] = ''; }
  p[f] = ''; p[t] = m[4] ? (x === 'P' ? m[4].toUpperCase() : m[4]) : x;
  return p;
}
const clock = (t) => { const s = Math.max(0, t), m = Math.floor(s / 60); return s < 10 ? `0:0${s.toFixed(1)}` : `${m}:${String(Math.floor(s % 60)).padStart(2, '0')}`; };

export default function (box, ctx) {
  const { el, svg, button } = ctx;
  let d = null, positions = [], looking = null, picked = null, guess = null, drag = null, turned = false, focus = 12, arrows = [], wantDraw = false, promo = null, listKey = '', backKey = '', lastTick = -1, quietClick = false;

  /* ---- what's on the page ---- */
  const todo = el('p', 'gr-todo'), felt = el('div', 'gr-felt chess-felt'), area = el('div', 'chess-board'), grid = el('div', 'chess-grid'), layer = el('div', 'chess-layer');
  const over = svg('<svg class="chess-arrows" viewBox="0 0 8 8" aria-hidden="true"></svg>');
  todo.setAttribute('role', 'status');
  grid.setAttribute('role', 'group'); grid.setAttribute('aria-label', 'Chess board. Arrow keys move, Enter picks a piece and puts it down.');
  const strip = () => { const s = el('div', 'chess-strip'), who = el('span', 'chess-who'), took = el('span', 'chess-took'), time = el('span', 'chess-clock'); s.append(who, took, time); return { s, who, took, time }; };
  const far = strip(), near = strip();
  area.append(grid, layer, over); felt.append(far.s, area, near.s);
  const side = el('div', 'chess-side'), offer = el('div', 'chess-offer'), moves = el('div', 'chess-moves'), steps = el('div', 'chess-steps'), acts = el('div', 'chess-acts'), ask = el('div', 'chess-ask'), back = el('div', 'chess-back');
  moves.setAttribute('role', 'group'); moves.setAttribute('aria-label', 'Moves');
  offer.hidden = ask.hidden = back.hidden = true;
  const icon = (path, label, on) => { const b = button('btn btn-sm chess-step', '', on); b.append(svg(`<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"/></svg>`)); b.setAttribute('aria-label', label); b.title = label; return b; };
  const count = () => d.view.moves.length, shown = () => (looking == null ? count() : looking);
  const go = (n) => { looking = n >= count() ? null : Math.max(0, n); picked = null; arrows = []; closePromo(); paint(); };
  const toStart = icon('M18 6l-6 6 6 6M7 6v12', 'To the start', () => go(0)), prev = icon('M15 6l-6 6 6 6', 'One move back', () => go(shown() - 1)),
    next = icon('M9 6l6 6-6 6', 'One move on', () => go(shown() + 1)), toEnd = icon('M6 6l6 6-6 6M17 6v12', 'To the last move', () => go(count())),
    flip = icon('M7 4v15M3.5 15.5L7 19l3.5-3.5M17 20V5M13.500 8.500L17 5l3.500 3.500', 'Turn the board around', () => { turned = !turned; paint(true); });
  steps.append(toStart, prev, next, toEnd, flip);
  const drawBtn = button('btn btn-sm', 'Offer a draw', () => {
    if (wantDraw) { wantDraw = false; paint(); return; }
    sure('Offer a draw? The offer goes with your next move.', 'Offer it', '', () => { wantDraw = true; paint(); });
  });
  const giveUp = button('btn btn-sm btn-danger', 'Resign', () => sure('Give up this match? The other side wins.', 'Resign', ' btn-danger', () => ctx.act({ type: 'resign' })));
  acts.append(drawBtn, giveUp);
  offer.append(el('span', '', ''), button('btn btn-sm btn-primary', 'Accept the draw', () => ctx.act({ type: 'accept' })), button('btn btn-sm', 'Play on', () => ctx.act({ type: 'decline' })));
  side.append(offer, moves, steps, acts, ask, back);
  const body = el('div', 'chess-body'); body.append(felt, side);
  const inner = el('div', 'chess-all'); inner.append(todo, body); box.append(inner);

  function sure(text, yes, cls, then) {
    const no = button('btn btn-sm', 'No', () => { ask.hidden = true; });
    ask.replaceChildren(el('p', '', text), button(`btn btn-sm${cls}`, yes, () => { ask.hidden = true; then(); }), no);
    ask.setAttribute('role', 'alertdialog'); ask.setAttribute('aria-label', text); ask.hidden = false; no.focus();
  }
  ask.addEventListener('keydown', (e) => { if (e.key === 'Escape') { ask.hidden = true; } });

  /* ---- squares ---- */
  const cells = Array.from({ length: 64 }, (_, q) => {
    const c = el('button', `chess-sq ${((q >> 3) + q) & 1 ? 'light' : 'dark'}`); c.type = 'button'; c.tabIndex = -1; c.append(el('i', 'chess-mark'));
    c.addEventListener('click', () => { if (quietClick) { quietClick = false; return; } press(q); });
    c.addEventListener('focus', () => { focus = q; for (const x of cells) x.tabIndex = x === c ? 0 : -1; });
    c.addEventListener('pointerdown', (e) => grab(e, q));
    grid.append(c); return c;
  });
  cells[focus].tabIndex = 0;
  const flipped = () => (d && d.seat === 1) !== turned;
  const spot = (q) => { const f = q & 7, r = q >> 3; return flipped() ? [7 - f, r] : [f, 7 - r]; };
  const mine = (p) => !!p && (p === p.toUpperCase()) === (d.seat === 0);
  const playing = () => d.can && looking == null && !guess;
  const targets = (q) => (playing() ? d.view.legal.filter((m) => m.startsWith(nameOf(q))) : []);

  function press(q) {
    if (!d) return;
    const pos = position();
    if (picked != null && picked !== q) {
      const to = targets(picked).filter((m) => m.slice(2, 4) === nameOf(q));
      if (to.length) { play(to, q); return; }
    }
    if (looking != null && d.can) { ctx.tell('You’re looking at an earlier position. Go back to the game to move.'); return; }
    picked = picked === q ? null : playing() && mine(pos[q]) ? q : null;
    if (picked != null && !targets(q).length) { ctx.tell(d.view.check ? 'That piece can’t get you out of check.' : 'That piece can’t move now.'); picked = null; }
    paint();
  }
  function play(options, q) {
    if (options.length > 1) { choose(options, q); return; }
    const m = options[0], action = { type: 'move', move: m };
    if (wantDraw) action.draw = true;
    guess = { n: count(), pos: after(position(), m), move: m }; picked = null; paint();                 // shown at once; the server has the last word
    ctx.act(action).then((ok) => { if (ok) wantDraw = false; if (guess && (!ok || count() > guess.n)) { guess = null; paint(); } });
  }
  function closePromo() { promo?.remove(); promo = null; }
  function choose(options, q) {
    closePromo();
    const [x, y] = spot(q), p = promo = el('div', 'chess-promo'), black = d.seat === 1;
    p.setAttribute('role', 'dialog'); p.setAttribute('aria-label', 'What should the pawn become?'); p.style.setProperty('--x', x); p.classList.toggle('low', y > 3);
    for (const k of 'qrbn') {
      const b = button('chess-choice', '', () => { closePromo(); play(options.filter((m) => m[4] === k), q); }); b.append(svg(art(black ? k : k.toUpperCase()))); b.setAttribute('aria-label', NAMES[k]); b.title = NAMES[k]; p.append(b);
    }
    const quit = () => { closePromo(); picked = null; paint(); cells[q].focus(); };
    p.append(button('chess-choice chess-nope', '×', quit)); p.lastChild.setAttribute('aria-label', 'Take the move back');
    p.addEventListener('keydown', (e) => {
      const all = [...p.children], i = all.indexOf(document.activeElement);
      if (e.key === 'Escape') { e.preventDefault(); quit(); } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); all[(i + (e.key === 'ArrowDown' ? 1 : -1) + 5) % 5].focus(); }
    });
    area.append(p); p.firstChild.focus();
  }

  /* ---- dragging ---- */
  function squareUnder(e) {
    const r = area.getBoundingClientRect(), x = Math.floor((e.clientX - r.left) / r.width * 8), y = Math.floor((e.clientY - r.top) / r.height * 8);
    if (x < 0 || x > 7 || y < 0 || y > 7) return null;
    return flipped() ? y * 8 + 7 - x : (7 - y) * 8 + x;
  }
  function grab(e, q) {
    quietClick = false;
    if (e.button || !d || !playing() || !mine(position()[q]) || !targets(q).length) return;
    drag = { q, x: e.clientX, y: e.clientY, on: false, id: e.pointerId, was: picked };
    cells[q].setPointerCapture?.(e.pointerId);
  }
  function move(e) {
    if (!drag || e.pointerId !== drag.id) return;
    if (!drag.on) {
      if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 5) return;
      drag.on = true; picked = drag.q; closePromo(); paint();
    }
    const r = area.getBoundingClientRect(), n = pieces.get(drag.q); if (!n) return;
    n.classList.add('held'); n.style.transform = `translate(${(e.clientX - r.left) / r.width * 800 - 50}%, ${(e.clientY - r.top) / r.height * 800 - 50}%)`;
    const over = squareUnder(e); for (const [i, c] of cells.entries()) c.classList.toggle('over', i === over && targets(drag.q).some((m) => m.slice(2, 4) === nameOf(i)));
  }
  function drop(e, off) {
    if (!drag || e.pointerId !== drag.id) return;
    const { q, on } = drag; drag = null; if (!on) return;
    quietClick = true; setTimeout(() => { quietClick = false; }, 0);
    pieces.get(q)?.classList.remove('held'); for (const c of cells) c.classList.remove('over');
    const to = off ? null : squareUnder(e), options = to == null ? [] : targets(q).filter((m) => m.slice(2, 4) === nameOf(to));
    if (options.length) play(options, to); else { if (to !== q) picked = null; paint(); }
  }
  const up = (e) => drop(e, false), lost = (e) => drop(e, true);
  grid.addEventListener('pointermove', move); grid.addEventListener('pointerup', up); grid.addEventListener('pointercancel', lost);

  inner.addEventListener('keydown', (e) => {
    if (grid.contains(e.target)) {
      const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
      if (step) { e.preventDefault(); const s = flipped() ? -1 : 1, f = (focus & 7) + step[0] * s, r = (focus >> 3) + step[1] * s; if (f >= 0 && f < 8 && r >= 0 && r < 8) cells[r * 8 + f].focus(); }
      else if (e.key === 'Escape' && picked != null) { e.preventDefault(); picked = null; paint(); }
      return;
    }
    if (promo?.contains(e.target) || ask.contains(e.target)) return;
    const n = { ArrowLeft: shown() - 1, ArrowRight: shown() + 1, Home: 0, End: count() }[e.key];
    if (n != null) { e.preventDefault(); go(n); }
  });

  /* ---- the position on the board ---- */
  const pieces = new Map();                      // square -> its element, so a piece slides instead of jumping
  function position() { return guess ? guess.pos : positions[shown()]; }
  function setPieces(pos, jump) {
    layer.classList.toggle('jump', !!jump || ctx.still);
    const free = [], need = [];
    for (const [q, n] of pieces) if (n.dataset.p !== pos[q]) { free.push([q, n]); pieces.delete(q); }
    for (let q = 0; q < 64; q++) if (pos[q] && !pieces.has(q)) need.push(q);
    for (const q of need) {
      const same = free.filter(([, n]) => n.dataset.p === pos[q]).sort((a, b) => Math.hypot((a[0] & 7) - (q & 7), (a[0] >> 3) - (q >> 3)) - Math.hypot((b[0] & 7) - (q & 7), (b[0] >> 3) - (q >> 3)))[0];
      let n = same?.[1];
      if (n) free.splice(free.indexOf(same), 1);
      else { n = el('span', 'chess-piece'); n.dataset.p = pos[q]; n.append(svg(art(pos[q]))); layer.append(n); }
      pieces.set(q, n);
    }
    for (const [, n] of free) { if (jump || ctx.still) n.remove(); else { n.classList.add('gone'); setTimeout(() => n.remove(), 190); } }
    for (const [q, n] of pieces) { if (drag?.on && drag.q === q) continue; const [x, y] = spot(q); n.style.transform = `translate(${x * 100}%, ${y * 100}%)`; n.classList.remove('held'); }
  }
  function paintArrows() {
    over.replaceChildren(...arrows.map(([m, cls]) => {
      const [a, b] = [spot(at(m)), spot(at(m.slice(2)))].map(([x, y]) => [x + .5, y + .5]), len = Math.hypot(b[0] - a[0], b[1] - a[1]), ux = (b[0] - a[0]) / len, uy = (b[1] - a[1]) / len;
      const s = [a[0] + ux * .3, a[1] + uy * .3], e = [b[0] - ux * .42, b[1] - uy * .42], tip = [b[0] - ux * .08, b[1] - uy * .08];
      const g = document.createElementNS('http://www.w3.org/2000/svg', 'g'); g.setAttribute('class', `chess-arrow ${cls}`);
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'path'); line.setAttribute('d', `M${s}L${e}`);
      const head = document.createElementNS('http://www.w3.org/2000/svg', 'polygon'); head.setAttribute('points', `${tip} ${e[0] - uy * .22},${e[1] + ux * .22} ${e[0] + uy * .22},${e[1] - ux * .22}`);
      g.append(line, head); return g;
    }));
  }
  function paint(jump) {
    if (!d) return;
    const v = d.view, n = shown(), pos = position(), last = guess ? guess.move : v.moves[n - 1], live = looking == null && !guess;
    const toMove = (positions.first + n) % 2, king = live ? (v.check ? v.to : null) : !guess && /[+#]$/.test(v.san[n - 1] || '') ? toMove : null;
    const goes = picked != null ? new Map(targets(picked).map((m) => [at(m.slice(2)), m])) : new Map(), flippedNow = flipped();
    cells.forEach((c, q) => {
      const p = pos[q], [x, y] = spot(q), name = nameOf(q), hot = goes.has(q);
      c.style.gridArea = `${y + 1} / ${x + 1}`;
      c.classList.toggle('last', !!last && (last.slice(0, 2) === name || last.slice(2, 4) === name)); c.classList.toggle('picked', picked === q);
      c.classList.toggle('check', king != null && p === (king ? 'k' : 'K')); c.classList.toggle('go', hot && !p); c.classList.toggle('hit', hot && !!p);
      c.classList.toggle('mine', playing() && mine(p) && targets(q).length > 0);
      c.dataset.file = y === 7 ? name[0] : ''; c.dataset.rank = x === 0 ? name[1] : '';
      c.setAttribute('aria-label', `${name}${p ? `, ${p === p.toUpperCase() ? 'white' : 'black'} ${NAMES[p.toLowerCase()]}` : ''}${hot ? (p ? ', you can take it' : ', you can go there') : ''}${king != null && p === (king ? 'k' : 'K') ? ', in check' : ''}`);
      c.setAttribute('aria-pressed', String(picked === q));
    });
    setPieces(pos, jump);
    const loser = d.over && live && v.won?.winners.length === 1 ? 1 - v.won.winners[0] : null;
    for (const [, x] of pieces) x.classList.toggle('fell', loser != null && x.dataset.p === (loser ? 'k' : 'K'));
    area.classList.toggle('past', looking != null && !d.over); area.dataset.side = flippedNow ? 'black' : 'white';
    paintArrows(); paintStrips(pos); paintWords(); paintMoves();
    prev.disabled = toStart.disabled = n === 0; next.disabled = toEnd.disabled = n === count();
    const seated = d.seat != null && !d.over;
    acts.hidden = !seated; giveUp.disabled = !d.can; giveUp.title = d.can ? '' : 'You can resign when it’s your turn';
    drawBtn.disabled = !wantDraw && !(seated && v.may_offer[d.seat]); drawBtn.title = drawBtn.disabled ? 'You offered one not long ago' : ''; drawBtn.textContent = wantDraw ? 'Take the offer back' : 'Offer a draw';
    if (!seated || (!d.can && ask.textContent.startsWith('Give up'))) ask.hidden = true;
    const offered = seated && d.can && v.offer === 1 - d.seat; offer.hidden = !offered; if (offered) offer.firstChild.textContent = `${ctx.name(v.offer)} offers a draw.`;
    paintBack();
  }
  function paintStrips(pos) {
    const have = [{}, {}]; let points = 0;
    for (const p of pos) if (p) { const c = p === p.toUpperCase() ? 0 : 1, k = p.toLowerCase(); have[c][k] = (have[c][k] || 0) + 1; points += WORTH[k] * (c ? -1 : 1); }
    const taken = [[], []];                       // by whom: what the other side lost up to this move
    for (let i = 1; i <= shown(); i++) {
      const m = d.view.moves[i - 1], was = positions[i - 1], x = was[at(m.slice(2))] || (was[at(m)].toLowerCase() === 'p' && m[0] !== m[2] ? ((positions.first + i - 1) % 2 ? 'P' : 'p') : '');
      if (x) taken[(positions.first + i - 1) % 2].push(x);
    }
    for (const [s, c] of [[far, flipped() ? 0 : 1], [near, flipped() ? 1 : 0]]) {
      s.c = c; const key = `${ctx.name(c)}|${taken[c].join('')}|${points}`;
      if (s.key !== key) {
        s.key = key; s.who.replaceChildren(svg(art(c ? 'k' : 'K')), el('b', '', ctx.name(c)));
        const order = 'pnbrq'; s.took.replaceChildren(...[...taken[c]].sort((a, b) => order.indexOf(a.toLowerCase()) - order.indexOf(b.toLowerCase())).map((p) => svg(art(p))));
        const up = c ? -points : points; if (up > 0) s.took.append(el('small', '', `+${up}`));
        s.took.setAttribute('role', 'img'); s.took.setAttribute('aria-label', `Taken: ${taken[c].map((p) => NAMES[p.toLowerCase()]).join(', ') || 'nothing'}${up > 0 ? `, ${up} ahead` : ''}`);
      }
      s.s.classList.toggle('turn', !d.over && d.view.to === c);
    }
    clocks(d);
  }
  function clocks(x) {
    const c = x.view.clock;
    for (const s of [far, near]) {
      s.time.hidden = !c; if (!c) continue;
      const runs = c.on && x.view.to === s.c && !x.over, t = runs && x.left() != null ? x.left() : c.left[s.c];
      s.time.textContent = clock(t); s.time.classList.toggle('runs', runs); s.time.classList.toggle('low', t < 20 && !x.over);
      if (runs && s.c === x.seat && t < 10 && t > 0 && Math.ceil(t) !== lastTick) { lastTick = Math.ceil(t); ctx.sound('tick'); }
    }
  }
  function paintWords() {
    const v = d.view, them = ctx.name(v.to); let t;
    if (looking != null) t = `${d.over ? '' : 'The game goes on. '}You’re looking at ${looking ? `the board after ${label(looking - 1)}` : 'the start'}.`;
    else if (d.over) t = '';
    else if (guess) t = 'Your move is on its way.';
    else if (d.can) t = (v.check ? 'You’re in check. ' : 'Your turn. ') + (picked != null ? 'Pick where it goes.' : v.check ? 'Get your king out of it.' : wantDraw ? 'Your next move carries the draw offer.' : `You play ${d.seat ? 'Black' : 'White'}.`);
    else t = `${them} ${v.check ? 'is in check and has to answer it' : 'is to move'}${wantDraw ? '. Your draw offer goes with your next move' : ''}.`;
    todo.textContent = t; todo.hidden = !t;
    if (looking != null && !d.over) todo.append(' ', button('btn btn-sm', 'Back to the game', () => go(count())));
  }
  const label = (i) => { const j = i + positions.first, n = positions.full + (j >> 1); return `${n}${j % 2 ? '…' : '.'} ${d.view.san[i]}`; };
  function paintMoves() {
    const v = d.view, key = `${v.san.length}|${v.san[v.san.length - 1] || ''}|${d.over}`;
    if (key !== listKey) {
      listKey = key; const rows = [], bad = new Map((v.analysis?.worst || []).map((w) => [w.ply, w.kind === 'mistake' ? '?' : '??'])); let row;
      v.san.forEach((s, i) => {
        const j = i + positions.first;
        if (j % 2 === 0 || !row) { row = el('div', 'chess-row'); row.append(el('span', 'chess-no', `${positions.full + (j >> 1)}.`)); if (j % 2) row.append(el('span')); rows.push(row); }
        const b = button('chess-ply', s, () => go(i + 1)); b.dataset.n = i + 1; if (bad.has(i)) b.append(el('em', '', bad.get(i))); row.append(b);
      });
      moves.replaceChildren(...(rows.length ? rows : [el('p', 'dim', 'The moves will be listed here.')]));
    }
    let on = null;
    for (const b of moves.querySelectorAll('.chess-ply')) { const here = Number(b.dataset.n) === shown(); b.classList.toggle('on', here); if (here) { b.setAttribute('aria-current', 'step'); on = b; } else b.removeAttribute('aria-current'); }
    if (on) { const a = on.getBoundingClientRect(), m = moves.getBoundingClientRect(); if (a.top < m.top || a.bottom > m.bottom) moves.scrollTop += a.top - m.top - m.height / 2 + a.height / 2; } else moves.scrollTop = 0;
  }

  /* ---- the look back ---- */
  const pawns = (c) => (Math.round(c / 10) / 10).toFixed(1), high = (c) => 50 - 46 * Math.tanh(c / 420);
  function paintBack() {
    const a = d.view.analysis; back.hidden = !a; side.classList.toggle('done', !!a); if (!a) { backKey = ''; return; }
    const key = `${d.id}|${count()}`;
    if (key !== backKey) {
      backKey = key;
      const n = Math.max(1, a.points.length - 1), x = (i) => (i / n) * 300, line = a.points.map((p, i) => `${x(i).toFixed(1)},${high(p).toFixed(1)}`).join(' ');
      const g = svg(`<svg class="chess-graph" viewBox="0 0 300 100" preserveAspectRatio="none" aria-hidden="true"><rect class="chess-dark" width="300" height="100"/><polygon class="chess-light" points="0,100 ${line} 300,100"/><path class="chess-even" d="M0 50H300"/><polyline class="chess-curve" points="${line}"/></svg>`);
      const plot = el('div', 'chess-plot'), here = el('i', 'chess-here'); plot.append(g, here, el('span', 'chess-top', 'White ahead'), el('span', 'chess-low', 'Black ahead'));
      for (const w of a.worst) { const m = button(`chess-pin${w.kind === 'mistake' ? '' : ' bad'}`, w.kind === 'mistake' ? '?' : '??', (e) => { e.stopPropagation(); show(w); }); m.style.left = `${x(w.ply + 1) / 3}%`; m.style.top = `${Math.min(87, Math.max(13, high(a.points[w.ply + 1])))}%`; m.tabIndex = -1; m.setAttribute('aria-hidden', 'true'); plot.append(m); }
      const pick = (e) => { const r = plot.getBoundingClientRect(); go(Math.round((e.clientX - r.left) / r.width * n)); };
      plot.addEventListener('pointerdown', (e) => { if (e.target.closest('.chess-pin')) return; pick(e); plot.setPointerCapture(e.pointerId); plot.onpointermove = pick; }); plot.addEventListener('pointerup', () => { plot.onpointermove = null; }); plot.addEventListener('pointercancel', () => { plot.onpointermove = null; });
      const list = el('ol', 'chess-worst');
      for (const w of a.worst) {
        const li = el('li'), b = button('chess-slip', '', () => show(w)); b.dataset.ply = w.ply;
        const what = { missed: 'let a forced mate go', allowed: 'let the other side force mate', blunder: `a blunder that cost about ${pawns(w.loss)} pawns`, mistake: `a mistake that cost about ${pawns(w.loss)} pawns` }[w.kind];
        b.append(el('b', '', `${ctx.name(w.seat)}, ${label(w.ply)}`), el('span', '', `${what[0].toUpperCase()}${what.slice(1)}. Better was ${w.better}.`)); li.append(b); list.append(li);
      }
      const sum = el('p', 'dim', [0, 1].map((c) => `${ctx.name(c)} gave away ${(a.average[c] / 100).toFixed(2)} pawns a move`).join(', ') + `. Looked at by ${a.by}.`);
      back.replaceChildren(el('h3', '', 'Looking back'), plot, ...(a.worst.length ? [list] : [el('p', '', 'No big mistakes on either side.')]), sum);
    }
    back.querySelector('.chess-here').style.left = `${(shown() / Math.max(1, a.points.length - 1)) * 100}%`;
    for (const b of back.querySelectorAll('.chess-slip')) b.classList.toggle('on', arrows.length > 0 && Number(b.dataset.ply) === looking);
  }
  function show(w) { go(w.ply); arrows = [[d.view.moves[w.ply], 'played'], [w.move, 'better']]; paint(); todo.textContent = `Before ${label(w.ply)}. The dashed arrow is what was played, the solid one is ${w.better}.`; todo.hidden = false; }

  return {
    draw(next) {
      const first = !d, v = next.view; d = next;
      if (first || positions.start !== v.start || positions.length > v.moves.length + 1) {
        positions = [fromFen(v.start)]; const f = v.start.split(' '); positions.start = v.start; positions.first = f[1] === 'b' ? 1 : 0; positions.full = Number(f[5]) || 1; looking = picked = guess = null; arrows = []; wantDraw = false; backKey = '';
      }
      while (positions.length <= v.moves.length) positions.push(after(positions[positions.length - 1], v.moves[positions.length - 1]));
      if (guess && v.moves.length > guess.n) guess = null;
      if (!playing()) { if (!drag) picked = null; if (!d.can) { drag = null; closePromo(); } }
      if (looking != null && looking >= v.moves.length) looking = null;
      paint(first);
      for (const n of d.news) { if (n.what === 'take') ctx.sound('take'); else if (n.what === 'move') ctx.sound('place'); else if (n.what === 'offer') ctx.sound('card'); if (n.data?.check) ctx.sound(v.to === d.seat ? 'bad' : 'good'); }
    },
    tick(x) { d = { ...d, left: x.left }; clocks(d); },
    close() { drag = null; closePromo(); },
  };
}
