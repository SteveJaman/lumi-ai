/* Card Chaos: the others along the top in playing order, the two piles in the middle, your hand as a fan. Cards fly from where
 * they were to where they go. A card is a code from the game: suit letter and what it does ("e7", "tg", "*p"). */
const SUIT = { e: 'Ember', t: 'Tide', m: 'Moss', d: 'Dusk' }, SUITS = 'etmd';
const KIND = { z: 'Snooze', b: 'Boomerang', g: 'Gift', s: 'Swap', c: 'Carousel', p: 'Prism', a: 'Avalanche' };
const SAYS = { z: 'the next player misses a turn', b: 'play turns round', g: 'the next player draws two', s: 'trade hands with a player', c: 'everybody passes a card on', p: 'fits on anything, you name the suit', a: 'the next player draws four, you name the suit' };
const SIGN = {                                      // 24 by 24
  e: '<path d="M12.600 1.500c.8 4.200 6.400 6.300 6.400 12.500a7 7 0 0 1-14 .2c0-3.100 1.700-4.800 2.700-7 .8 1.200 1.300 2.100 1.500 3.300C11.400 8.500 12.900 5.400 12.600 1.500z"/>',
  t: '<path d="M1.500 9.500c3.500-5 6-5 9 0s5.500 5 12 0v4.200c-6.500 5-9.500 4-12.500-.7s-5-4-8.500.7zM1.500 17c3.500-4 6-3.500 9-.3s6 3 12-.7v3.300c-6 3.600-9.500 3.300-12.500.2s-5-3.200-8.500.7z"/>',
  m: '<path d="M21 2.500C9.500 2.500 3.500 7 3.500 13.500c0 1.700.4 3.200 1.200 4.400L2.500 21.500l2 1 2-3.200c1.200.6 2.500.9 4 .9C18 20.200 21 13 21 2.500zM7.300 16.500C9.500 12.500 12.500 9.500 16.500 7c-3 3.200-5.500 6.500-7.200 10.300z"/>',
  d: '<path d="M15.500 1.800A10.500 10.500 0 1 0 22 17 9 9 0 0 1 15.500 1.800z"/><path d="M18.500 6.500l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>',
};
const PIC = {                                       // 32 by 32, drawn with lines
  z: '<path d="M5 8h9L5 19h9M18 13h8l-8 10h8"/>',
  b: '<path d="M6 25C5 13 11 6 25 6c2.500 0 2.500 4.500 0 4.800C15.500 11.500 12 16 11 25c-.3 2.300-4.800 2.300-5 0z"/><path d="M19 26c4-1 6.500-4 7-8M26 18l-3 1.500M26 18l1.600 3"/>',
  g: '<path d="M5 12h22v5H5zM7 17h18v10H7zM16 12v15M16 12c-7 0-8-7-4-7 3 0 4 4 4 7zM16 12c7 0 8-7 4-7-3 0-4 4-4 7z"/>',
  s: '<path d="M4 11h20M18 5l6 6-6 6M28 21H8M14 15l-6 6 6 6"/>',
  c: '<path d="M7 10a11 11 0 0 1 17-1M25 4v6h-6M25 22a11 11 0 0 1-17 1M7 28v-6h6"/><rect x="13" y="12" width="6" height="8" rx="1.500"/>',
  p: '<path d="M16 5 28 25H4zM2 17l8-2M21 13l9-3M23 17l8 0M25 21l6 3"/>',
  a: '<path d="M3 27 13 8l5 9 3-5 8 15z"/><path d="M10 14l3 2 3-2"/><circle cx="24" cy="6" r="2"/><circle cx="19" cy="4" r="1.200"/><circle cx="28" cy="11" r="1.300"/>',
};
const sign = (s) => `<svg class="card_chaos-sign" viewBox="0 0 24 24" aria-hidden="true">${SIGN[s]}</svg>`;
const pic = (k) => `<svg class="card_chaos-pic" viewBox="0 0 32 32" aria-hidden="true">${PIC[k]}</svg>`;
const title = (c) => (c[0] === '*' ? KIND[c[1]] : `${SUIT[c[0]]} ${KIND[c[1]] || c[1]}`);
const four = SUITS.split('').map((s) => `<i class="${s}"></i>`).join('');
const cards = (n) => (n === 1 ? 'one card' : `${n} cards`);

export default function (box, ctx) {
  const { el, svg, button } = ctx;
  const frag = (html) => { const t = document.createElement('template'); t.innerHTML = html; return t.content; };       // only ever this file's own drawings
  function face(c, tag = 'span') {
    const n = el(tag, `card_chaos-card ${c[0] === '*' ? 'any' : c[0]}`), k = c[1], num = !KIND[k];
    const plus = k === 'g' ? '+2' : k === 'a' ? '+4' : '';
    n.append(frag(`<span class="card_chaos-corner">${num ? `<b>${k}</b>` : plus ? `<b>${plus}</b>` : pic(k)}${c[0] === '*' ? `<span class="card_chaos-four">${four}</span>` : sign(c[0])}</span>`
      + `<span class="card_chaos-mid">${num ? `<b>${k}</b>` : pic(k)}</span>${c[0] === '*' ? '' : `<span class="card_chaos-ghost">${sign(c[0])}</span>`}<span class="card_chaos-name">${num ? SUIT[c[0]] : KIND[k]}</span>`));
    return n;
  }
  const back = () => { const n = el('span', 'card_chaos-card back'); n.append(frag(`<span class="card_chaos-four">${four}</span>`)); return n; };

  const todo = el('p', 'gr-todo'), felt = el('div', 'gr-felt card_chaos-felt'), seats = el('div', 'card_chaos-seats'), mid = el('div', 'card_chaos-table'), hand = el('div', 'card_chaos-hand'), acts = el('div', 'card_chaos-acts');
  const pile = button('card_chaos-pile', null, () => { if (canDraw()) ctx.act({ type: 'draw' }); }), pileN = el('small'); pile.append(back(), back(), pileN);
  const heap = el('div', 'card_chaos-heap'), info = el('div', 'card_chaos-info'); heap.setAttribute('role', 'img');
  mid.append(pile, heap, info); felt.append(seats, mid); hand.setAttribute('role', 'group'); hand.setAttribute('aria-label', 'Your hand');
  box.append(todo, felt, acts, hand);

  let d = null, sel = null, call = false, from = null, tiles = new Map(), seatKey = '', handKey = '', heapKey = '', actKey = '', state = '', had = [], timers = [], closed = false;
  const me = () => d.seat, canDraw = () => d.can && d.view.stage === 'turn' && !d.view.pending;
  const nextOf = (i, k = 1) => { const o = d.view.order, n = o.length; return o[(((o.indexOf(i) + d.view.dir * k) % n) + n) % n]; };

  /* playing a card: some need a suit or a player first */
  function needs(c) { return c[0] === '*' && d.view.hand.length > 1 ? 'suit' : c[1] === 's' && d.view.hand.length > 1 ? (d.view.order.length === 2 ? null : 'who') : null; }
  async function send(c, more = {}) {
    const v = d.view;
    if (v.stage === 'pass') { sel = null; ctx.act({ type: 'pass', card: c }); return; }
    const a = { type: 'play', card: c, ...more };
    if (c[0] === '*' && !a.suit) a.suit = v.suit;
    if (c[1] === 's' && v.hand.length > 1 && a.with == null) a.with = v.order.find((i) => i !== me());
    if (!v.opts.call && v.hand.length === 2 && c[1] !== 's') a.call = call;
    sel = null; if (await ctx.act(a)) call = false; else redraw();
  }
  function tap(c, i, node, touch, tight) {
    const v = d.view; if (!d.can || (v.stage !== 'pass' && !v.can.includes(c))) return;
    from = node.getBoundingClientRect();
    if (needs(c) && v.stage !== 'pass') { sel = sel?.i === i ? null : { c, i }; redraw(); if (sel) acts.querySelector('button')?.focus({ preventScroll: true }); return; }
    if ((v.stage === 'pass' || (touch && tight)) && sel?.i !== i) { sel = { c, i }; redraw(); return; }       // a narrow strip under a finger: the second tap plays it
    send(c);
  }
  function redraw() { drawHand(); drawActs(); }

  /* the others */
  function buildSeats() {
    const v = d.view, o = v.order, at = me() == null ? 0 : o.indexOf(me()); tiles = new Map(); seats.replaceChildren();
    const list = o.map((_, k) => o[(at + k) % o.length]).filter((i) => i !== me()); seats.dataset.n = list.length;
    for (const i of list) {
      const t = el('div', 'card_chaos-seat'); t.style.setProperty('--seat', `var(--seat-${i})`); const fan = el('div', 'card_chaos-fan'), name = el('b', '', ctx.name(i)), n = el('small');
      const text = el('div'); text.append(name, n); t.append(fan, text); seats.append(t); tiles.set(i, { t, fan, n });
    }
  }
  function drawSeats() {
    const v = d.view, key = `${d.seat}|${d.seats.map((s) => s.name)}|${v.order}`; if (key !== seatKey) { seatKey = key; buildSeats(); }
    const turn = d.over || v.stage === 'show' ? [] : d.turn; seats.classList.toggle('back', v.dir < 0);
    for (const [i, x] of tiles) {
      const n = v.counts[i], open = v.hands, pal = me() != null && v.teams[i] === v.teams[me()]; x.t.classList.toggle('turn', turn.includes(i)); x.t.classList.toggle('one', n === 1 && !open);
      const bits = [n ? cards(n) : 'no cards']; if (v.opts.goal && v.stage !== 'pass') bits.push(`${v.score[i]} points`); if (pal) bits.push('your partner'); if (v.stage === 'pass') bits.push(v.picked.includes(i) ? 'has picked' : 'is picking');
      x.n.textContent = bits.join(', ');
      const most = tiles.size > 3 ? 5 : 9, k = open ? open[i].join() : String(Math.min(n, most)); if (x.fan.dataset.key === k + !!open) continue; x.fan.dataset.key = k + !!open;
      x.fan.classList.toggle('open', !!open);
      if (open) { x.fan.replaceChildren(...open[i].map((c) => { const s = el('span', `card_chaos-chip ${c[0] === '*' ? 'any' : c[0]}`); s.append(frag(KIND[c[1]] ? pic(c[1]) : `<b>${c[1]}</b>`)); s.title = title(c); return s; })); x.fan.setAttribute('role', 'img'); x.fan.setAttribute('aria-label', open[i].map(title).join(', ') || 'no cards left'); }
      else { const m = Math.min(n, most); x.fan.replaceChildren(...Array.from({ length: m }, (_, q) => { const b = back(); b.style.setProperty('--a', `${(q - (m - 1) / 2) * 9}deg`); return b; })); x.fan.removeAttribute('role'); x.fan.removeAttribute('aria-label'); }
    }
  }

  /* the middle */
  function drawMid() {
    const v = d.view, on = canDraw(); pile.disabled = !on; pile.classList.toggle('want', on && !v.can.length); pileN.textContent = `${v.pile} left`; pile.setAttribute('aria-label', on ? `Draw a card, ${v.pile} left` : `Draw pile, ${v.pile} left`);
    const key = v.trail.map((x) => x.join()).join(';'); if (key !== heapKey) {
      heapKey = key; heap.replaceChildren(...v.trail.slice(-4).map(([c], k, all) => { const n = face(c); const h = (c.charCodeAt(0) * 7 + c.charCodeAt(1) * 13 + (v.trail.length - all.length + k) * 5) % 17; n.style.setProperty('--a', `${k === all.length - 1 ? h / 4 - 2 : h - 8}deg`); return n; }));
    }
    heap.setAttribute('aria-label', `Top card: ${title(v.top)}`);
    const suit = el('p', `card_chaos-suit ${v.suit}`); suit.append(frag(sign(v.suit)), el('span', '', v.top[0] === '*' ? `${SUIT[v.suit]} was named` : SUIT[v.suit]));
    const way = el('p', 'card_chaos-way'); if (v.order.length > 2) way.append(svg(`<svg viewBox="0 0 40 16" class="${v.dir > 0 ? '' : 'back'}" aria-hidden="true"><path d="M3 8h32M28 2l7 6-7 6M16 2l7 6-7 6"/></svg>`));
    if (!d.over && v.stage !== 'show') { const n = v.stage === 'pass' ? null : nextOf(v.to); way.append(el('span', '', n == null ? 'Cards go this way' : n === me() ? 'You’re next' : `${ctx.name(n)} is next`)); } else way.hidden = true;
    const bits = [suit, way]; if (v.pending) bits.unshift(el('p', 'card_chaos-due', `${v.pending.n} cards waiting`)); if (v.opts.goal && me() != null) bits.push(el('p', 'card_chaos-way', `You have ${v.score[me()]} of ${v.opts.goal} points`)); info.replaceChildren(...bits);
  }

  /* your hand: a fan, in as many rows as fingers need */
  function drawHand() {
    const v = d.view, own = v.hand || []; hand.hidden = me() == null; if (hand.hidden) return;
    const W = hand.clientWidth || 340, small = W < 560, cw = small ? 64 : 82, ch = Math.round(cw * 1.46), n = own.length, least = small ? 40 : 30;
    if (sel && own[sel.i] !== sel.c) sel = null;
    const key = `${own}|${v.can}|${d.can}|${v.stage}|${sel?.i}|${W}|${v.pick}`; if (key === handKey) return; handKey = key;
    let rows = 1; const per = () => Math.ceil(n / rows), step = () => Math.min(cw + 5, per() > 1 ? (W - cw - 12) / (per() - 1) : cw); while (step() < least && rows < 6) rows++;
    const s = step(), p = per(), focus = hand.contains(document.activeElement) ? [...hand.children].indexOf(document.activeElement) : -1, fresh = own.slice(); for (const c of had) { const i = fresh.indexOf(c); if (i >= 0) fresh.splice(i, 1); }
    const rowH = Math.round(ch * (small ? 0.62 : 0.7)); let kept = own.filter((c) => c === v.pick).length ? v.pick : null;
    hand.style.height = `${ch + rowH * (rows - 1) + 34}px`; hand.style.setProperty('--w', `${cw}px`);
    hand.replaceChildren(...own.map((c, i) => {
      const r = Math.floor(i / p), k = i % p, len = Math.min(p, n - r * p), off = k - (len - 1) / 2, ok = d.can && (v.stage === 'pass' || v.can.includes(c)), b = face(c, 'button'); b.type = 'button';
      const bend = rows === 1 ? Math.min(3.2, 26 / Math.max(1, len)) : 0; b.style.setProperty('--x', `${W / 2 + off * s - cw / 2}px`); b.style.setProperty('--y', `${22 + r * rowH + (bend ? Math.min(14, off * off * bend * 0.16) : 0)}px`); b.style.setProperty('--a', `${off * bend}deg`);
      if (ok && v.stage !== 'pass') b.classList.add('ok'); if (d.can && !ok) b.classList.add('no'); if (sel?.i === i) b.classList.add('sel'); if (kept === c) { b.classList.add('sel'); kept = null; }
      const w = fresh.indexOf(c); if (w >= 0 && state && !ctx.still) { fresh.splice(w, 1); b.classList.add('new'); }
      b.setAttribute('aria-disabled', String(!ok)); b.setAttribute('aria-label', `${title(c)}${KIND[c[1]] ? `, ${SAYS[c[1]]}` : ''}${d.can && v.stage !== 'pass' ? (ok ? ', fits' : ', doesn’t fit') : ''}`); b.title = KIND[c[1]] ? `${title(c)}: ${SAYS[c[1]]}` : title(c);
      let touch = false; b.addEventListener('pointerdown', (e) => { touch = e.pointerType === 'touch'; }); b.addEventListener('click', () => tap(c, i, b, touch, s < 56));
      b.addEventListener('keydown', (e) => { const g = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (g) { e.preventDefault(); hand.children[(i + g + n) % n].focus(); } });
      return b;
    }));
    had = own.slice(); if (focus >= 0 && n) hand.children[Math.min(focus, n - 1)].focus({ preventScroll: true });
  }

  function drawActs() {
    const v = d.view, key = JSON.stringify([d.can, d.free, v.stage, v.pending, v.uncalled, v.drawn, sel, call, v.hand.length, v.can.length, d.over, v.round, v.pick, d.seat]); if (key === actKey) return;
    const held = acts.contains(document.activeElement); actKey = key; const out = []; acts.classList.toggle('ask', false);
    const add = (cls, text, on) => { const b = button(`btn ${cls}`, text, on); out.push(b); return b; };
    const callButton = () => { if (!v.opts.call && v.hand.length === 2 && v.can.some((c) => c[1] !== 's')) { const b = add(`card_chaos-call${call ? ' on' : ''}`, call ? '“Last card!” will be said' : 'Say “last card” with it', () => { call = !call; drawActs(); }); b.setAttribute('aria-pressed', String(call)); } };
    if (d.over || me() == null) { /* nothing to press */ }
    else if (v.stage === 'show') { if (d.free) { const b = add('btn-primary', 'Next round', () => ctx.act({ type: 'next' })); b.disabled = true; timers.push(setTimeout(() => { b.disabled = false; }, 2700)); } }
    else if (!d.can) { /* the line above says what we wait for */ }
    else if (sel && v.stage !== 'pass' && needs(sel.c)) {
      const { c } = sel; acts.classList.add('ask'); out.push(el('span', 'card_chaos-q', needs(c) === 'suit' ? `${title(c)}: which suit?` : 'Trade hands with whom?'));
      if (needs(c) === 'suit') for (const s of SUITS) { const b = button(`card_chaos-pick ${s}`, null, () => send(c, { suit: s })); b.append(frag(sign(s)), el('span', '', SUIT[s])); out.push(b); }
      else for (const i of tiles.keys()) add('', `${ctx.name(i)}, ${cards(v.counts[i])}`, () => send(c, { with: i }));
      if (needs(c) === 'suit') callButton();
      add('btn-ghost', 'Cancel', () => { sel = null; redraw(); });
    } else {
      if (v.uncalled != null && v.uncalled !== me() && v.stage === 'turn') add('btn-danger', `Catch ${ctx.name(v.uncalled)}: no “last card”`, () => ctx.act({ type: 'catch' }));
      if (sel) add('btn-primary', v.stage === 'pass' ? `Pass ${title(sel.c)} to ${ctx.name(nextOf(me()))}` : `Play ${title(sel.c)}`, () => send(sel.c));
      callButton();
      if (v.stage === 'drawn') { if (!sel) add('btn-primary', `Play ${title(v.drawn)}`, () => { const i = v.hand.indexOf(v.drawn); from = hand.children[i]?.getBoundingClientRect(); if (needs(v.drawn)) { sel = { c: v.drawn, i }; redraw(); } else send(v.drawn); }); add('', 'Keep it', () => ctx.act({ type: 'keep' })); }
      else if (v.pending) { add('btn-primary', `Take ${v.pending.n} cards`, () => ctx.act({ type: 'take' })); if (v.pending.card === 'a' && v.opts.doubt) add('btn-danger', 'Doubt it', () => ctx.act({ type: 'doubt' })); }
      else if (v.stage === 'turn') add(v.can.length ? '' : 'btn-primary', 'Draw a card', () => ctx.act({ type: 'draw' }));
    }
    acts.replaceChildren(...out); if (held) acts.querySelector('button:not(:disabled)')?.focus({ preventScroll: true });
  }

  function line() {
    const v = d.view, who = v.to == null ? '' : ctx.name(v.to), rank = KIND[v.top[1]] || v.top[1];
    if (d.over) return '';
    if (v.stage === 'show') return `${v.last.winners.map(ctx.name).join(' and ')} ${v.last.winners.length > 1 ? 'win' : 'wins'} the round and ${v.last.gain} points.`;
    if (v.stage === 'pass') { const w = d.turn.filter((i) => i !== me()).map(ctx.name); return d.can ? `Carousel: pick a card to pass to ${ctx.name(nextOf(me()))}.` : `Carousel: waiting for ${w.join(', ')} to pick a card.`; }
    if (!d.can) return v.pending ? `${who} has to deal with ${v.pending.n} cards.` : `${who} is playing.`;
    if (v.pending) return `${ctx.name(v.pending.by)} played ${KIND[v.pending.card]} on you. Take the cards${v.can.length ? `, or answer with ${v.pending.card === 'a' ? 'an Avalanche' : 'a Gift'}` : ''}${v.pending.card === 'a' && v.opts.doubt ? `, or doubt it if you think they had a ${SUIT[v.pending.suit]} card` : ''}.`;
    if (v.stage === 'drawn') return `You drew ${title(v.drawn)} and it fits.`;
    if (v.hand.length === 1 && v.can.length) return 'Your turn. Play your last card!';
    return v.can.length ? `Your turn. Match ${SUIT[v.suit]}${v.top[0] === '*' ? '' : KIND[v.top[1]] ? ` or another ${rank}` : ` or a ${rank}`}, or draw.` : 'Your turn. Nothing fits, so draw a card.';
  }

  /* cards on their way */
  const spot = (i) => (i === me() ? hand : tiles.get(i)?.fan)?.getBoundingClientRect();
  function fly(node, a, b, wait = 0, end = null) {
    if (!a || !b || closed) return; const root = box.getBoundingClientRect(), w = 60, h = 88, z = ctx.zoom || 1, c = (r) => [(r.left + r.width / 2 - root.left) / z - w / 2, (r.top + Math.min(r.height, 150 * z) / 2 - root.top) / z - h / 2];
    const [x, y] = c(a), [p, q] = c(b); node.classList.add('fly'); box.append(node);
    const m = node.animate([{ transform: `translate(${x}px, ${y}px) scale(.8) rotate(-8deg)`, opacity: 1 }, { transform: `translate(${(x + p) / 2}px, ${(y + q) / 2 - 26}px) scale(1.06) rotate(4deg)`, opacity: 1, offset: .55 }, { transform: `translate(${p}px, ${q}px) scale(1) rotate(0deg)`, opacity: 1 }],
      { duration: 380, delay: wait, easing: 'cubic-bezier(.3, .7, .3, 1)', fill: 'backwards' });
    m.onfinish = m.oncancel = () => { node.remove(); end?.(); };
  }
  function show(news) {
    let wait = 0; const deck = pile.getBoundingClientRect(), top = heap.getBoundingClientRect();
    const deal = (i, n) => { for (let k = 0; k < Math.min(n || 0, 8); k++) fly(back(), deck, spot(i), wait + k * 70); };
    for (const e of news) {
      const x = e.data || {};
      if (e.what === 'play') {
        ctx.sound('card'); const last = heap.lastElementChild; if (last && !ctx.still) { last.style.visibility = 'hidden'; fly(face(x.card), e.seat === me() && from ? from : spot(e.seat), top, wait, () => { last.style.visibility = ''; }); }
        from = null; wait += 300; if (x.n && x.who != null && !ctx.still) deal(x.who, x.n); if (x.n) ctx.sound(x.who === me() ? 'bad' : 'take');
        if (x.card[1] === 's' && x.who != null && !ctx.still) for (let k = 0; k < 3; k++) { fly(back(), spot(e.seat), spot(x.who), wait + k * 60); fly(back(), spot(x.who), spot(e.seat), wait + k * 60); }
      } else if (e.what === 'draw' && x.n) { ctx.sound('card'); if (!ctx.still) deal(e.seat, x.n); wait += 200; }
      else if (e.what === 'doubt' || e.what === 'catch') { ctx.sound(x.who === me() ? 'bad' : 'good'); if (!ctx.still) deal(x.who, x.n); wait += 200; }
      else if (e.what === 'carousel') { ctx.sound('take'); if (!ctx.still) for (const i of d.view.order) { const o = d.view.order, n = o.length, to = o[(((o.indexOf(i) + x.dir) % n) + n) % n]; fly(back(), spot(i), spot(to), wait); } wait += 250; }
      else if (e.what === 'round') ctx.sound('good'); else if (e.what === 'deal') ctx.sound('card');
    }
  }

  const sized = new ResizeObserver(() => { if (d) drawHand(); }); sized.observe(box);
  const esc = (e) => { if (e.key === 'Escape' && sel) { sel = null; redraw(); } }; box.addEventListener('keydown', esc);
  return {
    draw(next) {
      const eyes = d && d.seat !== next.seat; d = next; const v = d.view; if (eyes) { had = v.hand.slice(); handKey = actKey = ''; sel = null; } if (!d.can) { sel = null; } if (v.hand.length !== 2) call = false;
      todo.textContent = line(); todo.hidden = !todo.textContent; drawSeats(); drawMid(); drawActs(); drawHand(); felt.classList.toggle('mine', !!d.can); state = state || 'on';
      if (d.news.length) show(d.news);
    },
    resize() { if (d) drawHand(); },
    close() { closed = true; sized.disconnect(); timers.forEach(clearTimeout); },
  };
}
