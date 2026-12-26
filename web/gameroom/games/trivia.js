/* Trivia Showdown: a wheel picks the category, the question is the biggest thing on the table, and nobody sees who picked what before the reveal. */
const LETTERS = 'ABCD';
const ICON = {
  animals: '<circle cx="7" cy="9" r="1.9"/><circle cx="12" cy="6.4" r="1.9"/><circle cx="17" cy="9" r="1.9"/><path d="M12 11.5c3 0 5 3 5 5 0 2.4-2.6 2-5 2s-5 .4-5-2c0-2 2-5 5-5z"/>',
  space: '<circle cx="12" cy="12" r="5"/><path d="M7.4 14.4C4.6 16.5 3 18.4 3.6 19.200c.9 1.2 5.9-1.3 10.7-5s8-7.6 7.2-8.700c-.6-.7-3 .2-6 1.9"/>',
  places: '<path d="M12 21c4.5-5 6.5-8.4 6.5-11.500a6.5 6.5 0 0 0-13 0C5.5 12.6 7.5 16 12 21z"/><circle cx="12" cy="9.5" r="2.3"/>',
  history: '<path d="M4 8l8-4.5L20 8zM5 20.500h14M6.8 11v6.5M12 11v6.5M17.2 11v6.5"/>',
  science: '<path d="M9.5 3.500h5M10.5 3.500v6L5 18.800c-.7 1.2 0 2.2 1.3 2.200h11.400c1.3 0 2-1 1.3-2.2L13.5 9.500v-6M7.8 15h8.4"/>',
  body: '<path d="M12 20.5C6 16 3.5 12.6 3.5 9.3A4.3 4.3 0 0 1 12 7.600a4.3 4.3 0 0 1 8.5 1.700c0 3.3-2.5 6.7-8.5 11.200z"/><path d="M6 12h3l1.5-2.5 2.5 5 1.5-2.5H18"/>',
  food: '<path d="M7 3.500v5a2.5 2.5 0 0 0 5 0v-5M9.5 3.5V21M17 21v-7.500c-2-1-2-8 0-10z"/>',
  music: '<circle cx="7.5" cy="17.5" r="2.7"/><circle cx="17" cy="15.5" r="2.7"/><path d="M10.2 17.5V6l9.5-2v11.5"/>',
  art: '<path d="M12 6.5C10 5 7 4.5 3.5 4.800v13.400c3.5-.3 6.5.2 8.5 1.8 2-1.6 5-2.1 8.5-1.8V4.8C17 4.5 14 5 12 6.500zM12 6.5V20"/>',
  sports: '<circle cx="12" cy="12" r="8.5"/><path d="M12 3.500c-3 5-3 12 0 17M3.5 12c5-3 12-3 17 0"/>',
  numbers: '<path d="M12 3.5L21 19.5H3z"/><path d="M9.8 13.500h4.4M12 11.300v4.4"/>',
  myths: '<path d="M4 20c0-8 3-13 9-14l1.5-2.5L16 6.500c3 1 4.5 3 4.5 5.500l-5 .5c1 3 .5 5.5-1 7.500z"/><circle cx="15" cy="9" r=".6"/>',
};
const CATS = Object.keys(ICON);
const TICK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.500l4.5 4.5L19 7.5"/></svg>', CROSS = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7l10 10M17 7L7 17"/></svg>';
const icon = (c) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICON[c]}</svg>`;

function wheelMarkup() {
  let out = '';
  CATS.forEach((c, i) => {
    const a = (i * 30 - 15) * Math.PI / 180, b = (i * 30 + 15) * Math.PI / 180, p = (t, r) => `${(100 + r * Math.sin(t)).toFixed(1)} ${(100 - r * Math.cos(t)).toFixed(1)}`;
    out += `<path class="slice s${i % 4}" data-c="${c}" d="M${p(a, 94)}A94 94 0 0 1 ${p(b, 94)}L${p(b, 34)}A34 34 0 0 0 ${p(a, 34)}z"/><g transform="rotate(${i * 30} 100 100) translate(87 20)"><g class="pic" transform="scale(1.08)">${ICON[c]}</g></g>`;
  });
  return `<svg class="trivia-wheel" viewBox="0 0 200 200" aria-hidden="true"><g class="spin">${out}</g><path class="hand" d="M100 1l9 -0L100 19L91 1z"/><circle class="hub" cx="100" cy="100" r="30"/></svg>`;
}

export default function (box, ctx) {
  const { el, svg, button } = ctx;
  const head = el('div', 'trivia-head'), todo = el('p', 'gr-todo'), felt = el('div', 'gr-felt trivia-felt'), stage = el('div', 'trivia-stage'), scores = el('ol', 'trivia-scores');
  const ring = svg('<svg class="trivia-ring" viewBox="0 0 60 60" role="timer"><circle cx="30" cy="30" r="26"/><circle class="run" cx="30" cy="30" r="26" pathLength="100" transform="rotate(-90 30 30)"/><text x="30" y="37" text-anchor="middle"></text></svg>');
  const info = el('div', 'trivia-info'), pips = el('ol', 'trivia-pips'); pips.setAttribute('aria-label', 'Questions'); info.append(todo, pips); head.append(info, ring); felt.append(stage); box.append(head, felt, scores);
  scores.setAttribute('aria-label', 'Points');
  let d = null, shape = '', buttons = [], turned = 0, lastTick = -1, sent = '';

  async function answer(i) {
    if (!d?.can || d.view.stage !== 'ask' || d.view.mine != null || sent) return;
    if (buttons[i]?.disabled) return;
    sent = `${d.view.n}`; buttons[i].classList.add('mine'); if (!await ctx.act({ type: 'answer', choice: i })) buttons[i]?.classList.remove('mine'); sent = '';
  }
  function onKey(e) {
    if (e.ctrlKey || e.altKey || e.metaKey || e.repeat || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName || '')) return;
    const i = '1234'.indexOf(e.key) >= 0 ? '1234'.indexOf(e.key) : e.key.length === 1 ? LETTERS.indexOf(e.key.toUpperCase()) : -1;
    if (i >= 0 && d?.can && d.view.stage === 'ask') { e.preventDefault(); answer(i); }
  }
  document.addEventListener('keydown', onKey);

  function buildCard(v) {
    const card = el('div', 'trivia-card'), w = svg(wheelMarkup()), spin = w.querySelector('.spin'), at = CATS.indexOf(v.category);
    const words = el('div', ''); words.append(el('small', '', `Question ${v.n} of ${v.of}`), el('strong', '', v.topic), el('span', '', `${v.level[0].toUpperCase() + v.level.slice(1)}, ${v.worth} points`));
    card.append(w, words); stage.replaceChildren(card); w.querySelector(`[data-c="${v.category}"]`).classList.add('hit');
    const from = turned; turned = Math.ceil(from / 360) * 360 + 720 - at * 30;
    if (ctx.still) spin.style.transform = `rotate(${turned}deg)`;
    else { spin.style.transform = `rotate(${from}deg)`; void spin.getBoundingClientRect(); spin.classList.add('go'); spin.style.transform = `rotate(${turned}deg)`; words.classList.add('late'); }
  }
  function buildQuestion(v) {
    const top = el('div', 'trivia-tag'); top.append(svg(icon(v.category)), el('span', '', `${v.topic}, ${v.level}, ${v.worth} points`));
    const q = el('h3', 'trivia-q', v.q), list = el('div', 'trivia-answers'); q.tabIndex = -1; list.setAttribute('role', 'group'); list.setAttribute('aria-label', 'Answers');
    buttons = v.choices.map((c, i) => { const b = button('trivia-answer', '', () => answer(i)); b.append(el('span', `trivia-letter l${i}`, LETTERS[i]), el('span', 'trivia-text', c), el('span', 'trivia-who')); list.append(b); return b; });
    stage.replaceChildren(top, q, list, el('div', 'trivia-why'));
  }
  function paintQuestion(v) {
    const r = v.result, out = Object.fromEntries(v.out.map((x) => [x.choice, x.seat]));
    buttons.forEach((b, i) => {
      const right = r && r.right === i, mine = (v.mine ?? (r && d.seat != null ? r.picks[d.seat] : null)) === i, who = r ? Object.entries(r.picks).filter(([, c]) => c === i).map(([s]) => Number(s)) : i in out ? [out[i]] : [];
      const wrong = r ? !right && who.length > 0 : i in out;
      b.disabled = !d.can || v.stage !== 'ask' || v.mine != null || i in out;
      b.classList.toggle('mine', mine || (!!sent && b.classList.contains('mine'))); b.classList.toggle('right', !!right); b.classList.toggle('wrong', !!wrong); b.classList.toggle('pale', !!r && !right && !wrong);
      const faces = b.querySelector('.trivia-who'), key = `${who}|${right}|${wrong}`;
      if (faces.dataset.key !== key) { faces.dataset.key = key; faces.replaceChildren(...who.map((s) => { const f = ctx.face(s, 28); f.title = ctx.name(s); return f; }), ...(right ? [svg(TICK)] : wrong ? [svg(CROSS)] : [])); }
      b.setAttribute('aria-label', `${LETTERS[i]}: ${v.choices[i]}${right ? ', the right answer' : wrong ? ', wrong' : ''}${mine ? ', your answer' : ''}${who.length ? `, picked by ${who.map(ctx.name).join(' and ')}` : ''}`);
    });
    const why = stage.querySelector('.trivia-why');
    if (r && !why.childElementCount) { why.append(el('b', '', `${LETTERS[r.right]}, ${v.choices[r.right]}.`), ...(r.why ? [el('span', '', r.why)] : [])); why.setAttribute('role', 'status'); }
  }
  function buildEnd(v) {
    const end = el('div', 'trivia-end'), rank = [...new Set(v.sides)].map((t) => { const who = v.sides.map((x, i) => (x === t ? i : -1)).filter((i) => i >= 0); return { who, points: who.reduce((a, i) => a + v.scores[i], 0) }; }).sort((a, b) => b.points - a.points);
    if (v.need != null) {
      const ok = v.reached >= v.need, big = el('div', `trivia-target ${ok ? 'ok' : ''}`); big.append(el('strong', '', `${v.reached} of ${v.of}`), el('span', '', ok ? `Target reached: ${v.need} were needed.` : `${v.need} were needed this time.`)); end.append(big);
    } else {
      const pod = el('ol', 'trivia-podium'); let place = 0;
      rank.forEach((r, i) => { if (!i || r.points !== rank[i - 1].points) place = i + 1; if (i > 2) return; const li = el('li', `p${place} at${i}`), f = el('div', 'faces'); f.append(...r.who.map((s) => ctx.face(s, r.who.length > 2 ? 34 : 50))); li.append(f, el('b', '', r.who.map(ctx.name).join(' and ')), el('span', '', `${String(r.points).replace('-', '−')} points`), el('div', 'step', String(place))); pod.append(li); }); end.append(pod);
    }
    const list = el('ol', 'trivia-review'); v.review.forEach((q, n) => { const li = el('li', ''), ok = d.seat != null ? v.marks[n][d.seat] : null; if (ok != null) { const m = svg(ok ? TICK : CROSS); m.setAttribute('aria-label', ok ? 'You had it' : 'You missed it'); m.classList.add(ok ? 'ok' : 'no'); li.append(m); } else li.append(svg(icon(q.category))); const p = el('div', ''); p.append(el('span', '', q.q), el('b', '', q.right)); li.append(p); list.append(li); });
    end.append(el('h3', '', 'The questions again'), list); stage.replaceChildren(end);
  }
  function drawScores(v) {
    const top = Math.max(1, ...v.scores), solo = v.scores.length === 1;
    scores.hidden = v.stage === 'over' && v.need == null && v.scores.length <= 3 && new Set(v.sides).size === v.sides.length;
    scores.replaceChildren(...v.scores.map((x, i) => {
      const li = el('li', ''); li.style.setProperty('--seat', `var(--seat-${i})`); li.style.setProperty('--part', String(Math.max(0, x) / top));
      const gain = v.result?.gained[i], state = v.stage === 'ask' ? (v.out.some((o) => o.seat === i) ? 'out for this one' : v.answered.includes(i) ? 'has answered' : 'thinking') : v.stage === 'reveal' && gain ? `${gain > 0 ? '+' : '−'}${Math.abs(gain)}` : '';
      const s = el('small', v.stage === 'reveal' ? (gain > 0 ? 'up' : 'down') : v.answered.includes(i) ? 'in' : '', state); li.append(ctx.face(i, 30), el('b', '', ctx.name(i)), s, el('strong', '', String(x).replace('-', '−'))); return li;
    }));
    if (v.need != null) { const li = el('li', 'target'); li.style.setProperty('--part', String(Math.min(1, v.reached / v.need))); li.append(el('b', '', solo ? 'Right so far' : 'Right together'), el('small', '', `target ${v.need} of ${v.of}`), el('strong', '', String(v.reached))); scores.prepend(li); }
  }
  function drawPips(v) {
    pips.replaceChildren(...Array.from({ length: v.of }, (_, n) => {
      const m = v.marks[n], li = el('li', n + 1 === v.n && v.stage !== 'over' ? 'now' : ''), ok = m && (v.need != null ? m.filter(Boolean).length * 2 >= m.length : d.seat != null ? m[d.seat] : null);
      if (m) { li.classList.add(ok == null ? 'done' : ok ? 'ok' : 'no'); if (ok != null) li.append(svg(ok ? TICK : CROSS)); } li.setAttribute('aria-label', `Question ${n + 1}${m ? (ok == null ? ', done' : ok ? ', right' : ', wrong') : ''}`); return li;
    }));
  }
  function drawRing() {
    const v = d.view, s = d.left(); const on = v.stage === 'ask' || v.stage === 'read' || v.stage === 'reveal'; ring.style.visibility = on && s != null && !d.over ? '' : 'hidden'; if (!on || s == null) return;
    ring.querySelector('.run').style.strokeDasharray = `${Math.max(0, Math.min(1, s / v.span)) * 100} 100`; ring.querySelector('text').textContent = v.stage === 'ask' ? String(Math.ceil(s)) : ''; ring.setAttribute('aria-label', `${Math.ceil(s)} seconds left`);
    ring.classList.toggle('late', v.stage === 'ask' && s <= 5); ring.classList.toggle('calm', v.stage !== 'ask');
    const whole = Math.ceil(s); if (v.stage === 'ask' && d.can && whole <= 5 && whole > 0 && whole !== lastTick && d.status === 'playing') { lastTick = whole; ctx.sound('tick'); }
  }
  return {
    draw(next) {
      d = next; const v = d.view, want = v.stage === 'over' ? `over${d.seat}` : v.stage === 'card' ? `card${v.n}` : `q${v.n}`;
      if (want !== shape) { shape = want; lastTick = -1; if (v.stage === 'over') buildEnd(v); else if (v.stage === 'card') buildCard(v); else buildQuestion(v); if (!ctx.still) { stage.classList.remove('in'); void stage.offsetWidth; stage.classList.add('in'); } }
      if (v.stage === 'read' || v.stage === 'ask' || v.stage === 'reveal') paintQuestion(v);
      const pick = v.result && d.seat != null ? v.result.picks[d.seat] : null, waiting = v.scores.map((_, i) => i).filter((i) => !v.answered.includes(i));
      todo.textContent = v.stage === 'over' ? (v.need != null ? (v.reached >= v.need ? 'You made it.' : 'Not this time.') : 'That’s the match.') : v.stage === 'card' ? 'Coming up.'
        : v.stage === 'read' ? 'Read the question. The buzzers open in a moment.'
          : v.stage === 'reveal' ? (d.seat == null ? 'Here’s the answer.' : pick == null ? 'You gave no answer.' : pick === v.result.right ? (v.result.gained[d.seat] && v.need == null ? `Right, ${v.result.gained[d.seat]} points.` : 'Right.') : 'Not this one.')
            : d.can ? (v.mode === 'buzzer' ? 'Be the first with the right answer, or be careful.' : 'Pick an answer.') : v.mine != null ? (v.mode === 'buzzer' ? 'That was wrong. The others can still answer.' : `Your answer is in. Waiting for ${waiting.map(ctx.name).join(' and ')}.`) : 'They’re thinking.';
      drawPips(v); drawScores(v); drawRing();
      for (const n of d.news) { if (n.what === 'reveal') { const ok = d.seat == null || n.data.who.includes(d.seat); ctx.sound(ok ? 'good' : 'bad'); } else if (n.what === 'card') ctx.sound('card'); else if (n.what === 'answer') ctx.sound('place'); else if (n.what === 'buzz' && !n.data.right) ctx.sound('take'); }
    },
    tick(next) { d = next; drawRing(); },
    close() { document.removeEventListener('keydown', onKey); },
  };
}
