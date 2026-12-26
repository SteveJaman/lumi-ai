/* Liar's Dice: cups round the table, your own dice in front of you, the bid in the middle. After a call the cups come up and the
 * matching dice are counted one by one. */
const PIPS = { 1: [[12, 12]], 2: [[7, 7], [17, 17]], 3: [[6.5, 6.5], [12, 12], [17.5, 17.5]], 4: [[7, 7], [17, 7], [7, 17], [17, 17]], 5: [[7, 7], [17, 7], [12, 12], [7, 17], [17, 17]],
  6: [[7, 6.4], [17, 6.4], [7, 12], [17, 12], [7, 17.6], [17, 17.6]] };
const pips = (f, wild) => (f === 1 && wild ? '<path d="M12 5.6l1.9 4.2 4.5.5-3.4 3 1 4.5-4-2.4-4 2.4 1-4.5-3.4-3 4.5-.5z"/>' : PIPS[f].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="${f === 1 ? 2.9 : 2.1}"/>`).join(''));
const flat = (f, wild, cls = '') => `<svg class="liars_dice-die ${cls}${f === 1 && wild ? ' wild' : ''}" viewBox="0 0 24 24" aria-hidden="true"><rect x="1" y="1" width="22" height="22" rx="5.5"/>${pips(f, wild)}</svg>`;
const CUP = '<svg class="liars_dice-cup" viewBox="0 0 80 74" aria-hidden="true"><ellipse class="shade" cx="40" cy="67" rx="35" ry="6"/><path class="body" d="M17 11 8 62q0 8 32 8t32-8L63 11z"/><path class="light" d="M24 14 17 63q4 2 8 3l5-51z"/><path class="band" d="M10.500 48q29 9 59 0l1.200 7q-30 10-61.400 0z"/><ellipse class="top" cx="40" cy="11" rx="23" ry="6"/></svg>';
/* which way the cube must be turned to show a face */
const BACK = 'translateZ(calc(var(--s) / -2))';
const TURN = { 1: [0, 0], 2: [0, -90], 3: [90, 0], 4: [-90, 0], 5: [0, 90], 6: [0, 180] };
const WORDS = 'no one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty twenty-one twenty-two twenty-three twenty-four twenty-five twenty-six twenty-seven twenty-eight twenty-nine thirty'.split(' ');
const said = (q, f) => `${WORDS[q] ?? q} ${f}${q === 1 ? '' : 's'}`;

function lowest(bid, f, total, wild) {             // the same rule as lowest() in the game
  if (!bid) return wild && f === 1 ? null : 1;
  const [n, g] = bid; const q = wild && f === 1 ? (g === 1 ? n + 1 : Math.ceil(n / 2)) : wild && g === 1 ? 2 * n + 1 : f > g ? n : n + 1;
  return q <= total ? q : null;
}

export default function (box, ctx) {
  const { el, svg, button } = ctx;
  const line = el('div', 'liars_dice-line'), todo = el('p', 'gr-todo'), clock = el('span', 'liars_dice-clock'); line.append(todo, clock);
  const felt = el('div', 'gr-felt liars_dice-felt'), others = el('div', 'liars_dice-others'), mid = el('div', 'liars_dice-mid'), mine = el('div', 'liars_dice-mine');
  const bids = el('ol', 'liars_dice-bids'); bids.setAttribute('aria-label', 'Bids this round');
  const ctl = el('div', 'liars_dice-ctl');
  felt.append(others, mid, bids, mine); box.append(line, felt, ctl);

  let face = 0, count = 0, shownRound = -1, revealed = -1, timers = [], last = null, seatsKey = '', bidKey = '';
  const later = (ms, f) => timers.push(setTimeout(f, ms));
  const stopTimers = () => { timers.forEach(clearTimeout); timers = []; };

  /* the bid control */
  const step = el('div', 'liars_dice-step'), less = button('btn', '\u2212', () => pick(face, count - 1)), num = el('output', 'liars_dice-num'), more = button('btn', '+', () => pick(face, count + 1));
  less.setAttribute('aria-label', 'One die fewer'); more.setAttribute('aria-label', 'One die more'); step.append(less, num, more); step.setAttribute('role', 'group'); step.setAttribute('aria-label', 'How many dice');
  const faces = el('div', 'liars_dice-faces'); faces.setAttribute('role', 'group'); faces.setAttribute('aria-label', 'Which face');
  const faceBtn = [1, 2, 3, 4, 5, 6].map((f) => { const b = button('liars_dice-face', null, () => pick(f, null)); faces.append(b); return b; });
  const go = button('btn btn-primary liars_dice-go', '', () => ctx.act({ type: 'bid', n: count, face }));
  const liar = button('btn btn-danger', 'Liar!', () => ctx.act({ type: 'liar' })), spot = button('btn', 'Spot on', () => ctx.act({ type: 'spot' }));
  const doing = el('div', 'liars_dice-doing'); doing.append(go, liar, spot); ctl.append(step, faces, doing);
  ctl.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (/^[1-6]$/.test(e.key)) { e.preventDefault(); if (!faceBtn[e.key - 1].disabled) { pick(Number(e.key), null); faceBtn[e.key - 1].focus(); } }
    else if (e.key === 'ArrowUp') { e.preventDefault(); if (!more.disabled) pick(face, count + 1); } else if (e.key === 'ArrowDown') { e.preventDefault(); if (!less.disabled) pick(face, count - 1); }
  });
  /* n null: keep the number if it's high enough for this face, else the lowest that is */
  function pick(f, n) {
    const v = last.view, total = v.left.reduce((a, b) => a + b, 0), low = lowest(v.bid, f, total, v.opts.wild);
    if (low == null) return;
    face = f; count = n == null ? (count >= low && count <= low + 1 ? count : low) : Math.min(total, Math.max(low, n)); drawCtl();
  }
  function drawCtl() {
    const v = last.view, total = v.left.reduce((a, b) => a + b, 0), wild = v.opts.wild, on = last.can;
    faceBtn.forEach((b, i) => {
      const f = i + 1, low = lowest(v.bid, f, total, wild); b.disabled = !on || low == null; b.classList.toggle('on', on && f === face); b.setAttribute('aria-pressed', String(f === face));
      if (b.dataset.wild !== String(wild)) { b.dataset.wild = String(wild); b.replaceChildren(svg(flat(f, wild))); }
      b.setAttribute('aria-label', low == null ? `${f}s can’t be bid now` : `${f}s, at least ${WORDS[low]}`);
    });
    const low = lowest(v.bid, face, total, wild), can = on && low != null; num.textContent = can ? String(count) : '\u2013'; less.disabled = !can || count <= low; more.disabled = !can || count >= total;
    go.disabled = !can; go.textContent = can ? `Bid ${said(count, face)}` : 'Bid'; liar.disabled = spot.disabled = !on || !v.bid; spot.hidden = !v.opts.spot;
  }
  function firstPick(v) {                             // start from the lowest raise on what you hold most of
    const total = v.left.reduce((a, b) => a + b, 0), wild = v.opts.wild, dice = v.dice[last.seat] || []; let best = -99;
    for (let f = 1; f <= 6; f++) { const low = lowest(v.bid, f, total, wild); if (low == null) continue; const x = dice.filter((d) => d === f || (wild && d === 1)).length - low - (v.bid && f !== v.bid[1] ? .1 : 0); if (x > best) { best = x; face = f; count = low; } }
    if (best === -99) { face = 0; count = 0; }
  }

  /* the table */
  const cube = (f, wild) => {
    const c = el('span', 'liars_dice-cube'), i = el('span', 'liars_dice-in');
    for (let k = 1; k <= 6; k++) { const s = el('span', `liars_dice-side liars_dice-s${k}`); s.append(svg(flat(k, wild))); i.append(s); }
    c.append(i); c.dataset.f = f; return c;
  };
  function turnTo(c) { const [x, y] = TURN[c.dataset.f]; c.firstChild.style.transform = `${BACK} rotateX(${x}deg) rotateY(${y}deg)`; }
  const cups = new Map();
  function buildSeats(d) {
    const n = d.view.left.length, from = d.seat ?? -1; cups.clear(); others.replaceChildren(); others.dataset.n = n - (d.seat == null ? 0 : 1);
    for (let k = 1; k <= n; k++) {
      const i = (from + k + n) % n; if (i === d.seat) continue;
      const p = el('div', 'liars_dice-seat'); p.style.setProperty('--seat', `var(--seat-${i})`); const stand = el('div', 'liars_dice-stand'), dice = el('div', 'liars_dice-dice');
      const cup = svg(CUP); stand.append(dice, cup); const name = el('b', '', ctx.name(i)), left = el('small'); p.append(stand, name, left); others.append(p); cups.set(i, { p, dice, left });
    }
  }
  const words = (n) => (n === 0 ? 'out' : n === 1 ? 'one die' : `${WORDS[n]} dice`);
  const lossOf = (v, i) => (v.stage !== 'bid' && v.last ? v.last.lost[i] || 0 : 0);
  function drawSeats(d) {
    const v = d.view, open = v.stage !== 'bid', wild = v.opts.wild;
    for (const [i, c] of cups) {
      const gone = lossOf(v, i); c.p.classList.toggle('turn', v.to === i && !d.over); c.p.classList.toggle('open', open && !!v.dice[i]?.length); c.p.classList.toggle('out', !v.left[i] && !open);
      c.left.textContent = gone && settled(v) ? `${words(v.left[i])}, lost ${gone}` : words(v.left[i] + (gone && !settled(v) ? gone : 0)); c.left.classList.toggle('lost', !!gone && settled(v));
      const key = `${v.round}:${open}:${v.left[i]}`; if (c.dice.dataset.key === key) continue; c.dice.dataset.key = key;
      c.dice.replaceChildren(...(open ? (v.dice[i] || []).map((f) => { const x = svg(flat(f, wild)); x.dataset.f = f; return x; }) : []));
      c.dice.setAttribute('aria-label', open ? `${ctx.name(i)} had ${(v.dice[i] || []).join(', ')}` : ''); if (open) c.dice.setAttribute('role', 'img'); else c.dice.removeAttribute('role');
    }
    const own = d.seat == null ? null : v.dice[d.seat]; mine.hidden = d.seat == null; if (own == null) return;
    const key = `${v.round}:${own.join('')}`; const row = mine.querySelector('.liars_dice-row');
    if (mine.dataset.key !== key || !row) {
      const roll = mine.dataset.key !== undefined && !ctx.still; mine.dataset.key = key; const r = el('div', 'liars_dice-row'); r.setAttribute('role', 'img'); r.setAttribute('aria-label', own.length ? `Your dice: ${own.join(', ')}` : 'You have no dice');
      own.forEach((f, k) => { const c = cube(f, wild); c.style.setProperty('--k', k); r.append(c); turnTo(c); });
      mine.replaceChildren(r, el('p', 'liars_dice-own'));
      if (roll) { r.classList.add('rolling'); r.childNodes.forEach((c, k) => { c.firstChild.style.transition = 'none'; c.firstChild.style.transform = `${BACK} rotateX(${-520 - 90 * k}deg) rotateY(${-430 + 70 * k}deg)`; }); void r.offsetWidth; r.childNodes.forEach((c) => { c.firstChild.style.transition = ''; turnTo(c); }); setTimeout(() => r.classList.remove('rolling'), 1300); }
    }
    const gone = lossOf(v, d.seat); mine.lastChild.textContent = !v.left[d.seat] && settled(v) ? 'You’re out. You can watch the rest.' : gone && settled(v) ? `You lose ${words(gone)}, ${words(v.left[d.seat])} left.` : `Your ${own.length === 1 ? 'last die' : 'dice'}, only you see ${own.length === 1 ? 'it' : 'them'}.`;
    mine.classList.toggle('open', open); if (open) mine.lastChild.textContent = gone && settled(v) || !v.left[d.seat] && settled(v) ? mine.lastChild.textContent : 'Your dice.';
  }
  const settled = (v) => v.stage === 'bid' || revealed === v.round;
  const hits = (v) => { const f = v.last.bid[1]; return [...others.querySelectorAll('.liars_dice-die'), ...mine.querySelectorAll('.liars_dice-cube')].filter((x) => Number(x.dataset.f) === f || (v.opts.wild && x.dataset.f === '1')); };
  function mark(v, n) { const all = hits(v); felt.classList.add('counting'); all.forEach((x, i) => x.classList.toggle('hit', i < n)); }

  function bidCard(q, f, wild, note) {
    const c = el('div', 'liars_dice-bid'); c.append(el('span', 'liars_dice-q', String(q)), el('span', 'liars_dice-x', '\u00d7'), svg(flat(f, wild, 'big')), el('p', '', note)); return c;
  }
  function verdict(v) {
    const x = v.last, [q, f, by] = x.bid, there = `There ${x.count === 1 ? 'is' : 'are'} ${said(x.count, f)}.`;
    const one = Object.keys(x.lost).map(Number)[0], cost = (i) => `${ctx.name(i)} loses ${x.lost[i] === 1 ? 'a die' : words(x.lost[i])}`;
    return [there, x.kind === 'spot' ? (x.right ? `Spot on! Everybody but ${ctx.name(x.by)} loses a die.` : `Not spot on. ${cost(x.by)}.`) : x.right ? `It was a lie. ${cost(one)}.` : `The bid by ${ctx.name(by)} is true. ${cost(one)}.`];
  }
  function drawMid(d) {
    const v = d.view, wild = v.opts.wild;
    if (v.stage === 'bid') {
      const key = `${v.round}:${v.bid}`; if (key === bidKey) return; bidKey = key; felt.classList.remove('counting');
      const total = v.left.reduce((a, b) => a + b, 0);
      mid.replaceChildren(v.bid ? bidCard(v.bid[0], v.bid[1], wild, `${ctx.name(v.bid[2])} bids ${said(v.bid[0], v.bid[1])}`) : el('p', 'liars_dice-none', 'No bid yet'), el('p', 'liars_dice-total', `${total} dice in play${wild ? ', ones are wild' : ''}`));
      if (v.bid && !ctx.still) mid.firstChild.classList.add('pop'); return;
    }
    const key = `show:${v.round}`; if (key === bidKey) return; bidKey = key; const x = v.last, [q, f, by] = x.bid;
    const c = bidCard(0, f, wild, `${ctx.name(x.by)} ${x.kind === 'spot' ? 'says spot on to' : 'calls'} ${ctx.name(by)}’s ${said(q, f)}`); c.classList.add('count'); const n = c.firstChild, out = el('div', 'liars_dice-verdict'); out.setAttribute('role', 'status');
    mid.replaceChildren(c, out);
    const end = () => {
      revealed = v.round; n.textContent = x.count; mark(v, 99); c.classList.add(x.right || x.kind === 'spot' ? 'false' : 'true'); const [a, b] = verdict(v); out.replaceChildren(el('b', '', a), el('span', '', b));
      if (last) drawSeats(last);
      if (last.free) { const go_ = button('btn btn-sm', 'Next round', () => ctx.act({ type: 'next' })); go_.disabled = true; later(1200, () => { go_.disabled = false; }); out.append(go_); }
    };
    const live = d.news.some((e) => e.what === 'reveal') && !ctx.still;
    if (!live) { end(); return; }
    felt.classList.add('counting'); const pace = Math.min(230, 1700 / Math.max(1, x.count)); let at = 750;
    for (let i = 1; i <= x.count; i++, at += pace) later(at, () => { n.textContent = i; mark(v, i); n.classList.remove('bump'); void n.offsetWidth; n.classList.add('bump'); ctx.sound('tick'); });
    later(at + 250, () => { end(); const mineLost = d.seat != null && x.lost[d.seat]; ctx.sound(mineLost ? 'bad' : 'good'); });
  }
  function drawBids(d) {
    const v = d.view, key = `${v.round}:${v.bids.length}`; if (bids.dataset.key === key) return; bids.dataset.key = key;
    bids.replaceChildren(...v.bids.map(([q, f, by]) => { const li = el('li'); li.style.setProperty('--seat', `var(--seat-${by})`); li.append(el('b', '', ctx.name(by)), el('span', 'liars_dice-n', String(q)), svg(flat(f, v.opts.wild))); li.setAttribute('aria-label', `${ctx.name(by)}: ${said(q, f)}`); return li; }));
    bids.scrollLeft = bids.scrollWidth;
  }
  function drawClock(d) { const t = d.view.stage === 'bid' ? d.left() : null; clock.textContent = t == null ? '' : `${Math.ceil(t)} s`; clock.classList.toggle('hurry', t != null && t < 10); }

  return {
    draw(d) {
      const v = d.view, fresh = !last || last.view.round !== v.round || last.view.stage !== v.stage || last.seat !== d.seat || last.can !== d.can || String(last.view.bid) !== String(v.bid); last = d;
      const key = `${d.seat}|${d.seats.map((s) => s.name)}`; if (key !== seatsKey) { seatsKey = key; buildSeats(d); mine.removeAttribute('data-key'); bidKey = ''; }
      if (shownRound !== v.round) { stopTimers(); shownRound = v.round; if (d.news.some((e) => e.what === 'roll')) { ctx.sound('dice'); if (!ctx.still) { others.classList.add('shake'); setTimeout(() => others.classList.remove('shake'), 700); } } }
      if (v.stage === 'bid') revealed = -1;
      const n = v.to == null ? '' : ctx.name(v.to);
      todo.textContent = d.over ? '' : v.stage === 'show' ? 'Cups up. Count the dice.' : d.can ? (v.bid ? `Your turn: bid higher than ${said(v.bid[0], v.bid[1])}, or call it a lie.` : 'Your turn: open with a bid.') : d.seat != null && !v.left[d.seat] ? `You’re out. ${n} is thinking.` : `${n} ${v.bid ? 'has to raise or call' : 'opens the round'}.`;
      line.hidden = !todo.textContent;
      drawSeats(d); drawMid(d); drawBids(d); drawClock(d);
      ctl.hidden = d.seat == null || d.over || !v.left[d.seat] && v.stage === 'bid' || !d.can && !d.free && d.status !== 'playing' && d.status !== 'paused';
      if (fresh && d.can) firstPick(v); if (!ctl.hidden) drawCtl();
      for (const e of d.news) if (e.what === 'bid') ctx.sound('place');
    },
    tick(d) { drawClock(d); },
    close() { stopTimers(); },
  };
}
