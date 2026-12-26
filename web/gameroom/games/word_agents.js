/* Word Agents: twenty-five cards. The clue givers also see whose each card is; everybody else learns it when a card is turned.
 * Whose a card is always shows as a colour, a pattern and a sign. */
const ICON = {
  0: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5a3 3 0 0 1 6 0M7.5 8.5h9l1.2 9.5h-11.4zM8 21h8M12 11.2c1.7 1.7 1.7 4.2 0 4.6-1.7-.4-1.7-2.9 0-4.6z"/></svg>',
  1: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="8" cy="16" r="4.4"/><path d="M11.5 12.2L20 3.5M13 15.5l7.5-5M8.6 10.8l4.8-7"/></svg>',
  n: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 8.5q3-2.6 6 0t6 0 6 0M3 13q3-2.6 6 0t6 0 6 0M6 17.5q3-2.6 6 0t6 0"/></svg>',
  x: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 17v-5.5a5.5 5.5 0 0 1 11 0V17M4.5 17.5h15M10 20.5h4M12 2.5v1.6M3.4 6.4l1.4 1M20.6 6.4l-1.4 1"/></svg>',
};
const KIND = { 0: 'lantern', 1: 'comet', n: 'fog', x: 'alarm' };

const wide = (word) => [...word].reduce((n, c) => n + ('mw'.includes(c) ? 1.6 : 'fijlrt'.includes(c) ? 0.65 : 1), 0);   // how much room a word takes

export default function (box, ctx) {
  const { el, svg, button } = ctx;
  const todo = el('p', 'gr-todo'), sides = el('div', 'word_agents-sides'), felt = el('div', 'gr-felt word_agents-felt'), grid = el('div', 'word_agents-grid'),
    bar = el('div', 'word_agents-bar'), legend = el('ul', 'word_agents-legend'), log = el('section', 'word_agents-log'), clock = el('div', 'word_agents-clock');
  grid.setAttribute('role', 'group'); grid.setAttribute('aria-label', 'The words on the table'); clock.hidden = true;
  const left = el('div', 'word_agents-main'); felt.append(grid); left.append(bar, clock, felt, legend); box.append(todo, sides, left, log);
  let d = null, words = [], chosen = null, number = 2, barKey = '', sideKey = '', logKey = '';

  const cards = Array.from({ length: 25 }, (_, i) => {
    const c = el('button', 'word_agents-card'), sign = el('span', 'word_agents-sign'), word = el('span', 'word_agents-word'); c.type = 'button'; c.append(sign, word); grid.append(c);
    c.addEventListener('click', () => { if (c.getAttribute('aria-disabled') === 'true') return; if (chosen === i) touch(); else { chosen = i; drawCards(); drawBar(); ctx.sound('tick'); } });
    c.addEventListener('keydown', (e) => {
      const to = { ArrowLeft: i % 5 ? i - 1 : i + 4, ArrowRight: i % 5 < 4 ? i + 1 : i - 4, ArrowUp: (i + 20) % 25, ArrowDown: (i + 5) % 25 }[e.key];
      if (to != null) { e.preventDefault(); cards[to].focus(); } else if (e.key === 'Escape' && chosen != null) { chosen = null; drawCards(); drawBar(); }
    });
    return c;
  });
  async function touch() { const i = chosen; chosen = null; if (i != null) await ctx.act({ type: 'touch', word: i }); if (d) { drawCards(); drawBar(); } }

  /* the clue giver's form: made once, so that a half-written clue stays while others do things */
  const form = el('form', 'word_agents-form'), input = el('input', 'input'), count = el('output', 'word_agents-count'), give = el('button', 'btn btn-primary', 'Give the clue');
  input.maxLength = 24; input.placeholder = 'One word'; input.autocomplete = 'off'; input.spellcheck = false; input.setAttribute('aria-label', 'Your clue, one word'); count.setAttribute('aria-label', 'How many words it fits');
  const step = (by, label) => { const b = button('btn word_agents-step', by < 0 ? '−' : '+', () => { number = Math.max(0, Math.min(9, number + by)); count.textContent = String(number); }); b.setAttribute('aria-label', label); return b; };
  count.textContent = String(number);
  const row = el('div', 'word_agents-number'); row.append(el('span', '', 'for'), step(-1, 'One word fewer'), count, step(1, 'One word more')); form.append(input, row, give);
  form.addEventListener('submit', async (e) => {
    e.preventDefault(); const word = input.value.trim(); if (!word) { input.focus(); return; }
    if (await ctx.act({ type: 'clue', word, number })) { input.value = ''; number = 2; count.textContent = '2'; } else input.select();
  });

  const nameOf = (side) => (d.view.together ? (side === 0 ? 'Your side' : 'Decoys') : ['Lanterns', 'Comets'][side]);
  const says = (kind) => ({ 0: d.view.together ? 'your side’s' : 'the Lanterns’', 1: d.view.together ? 'a decoy' : 'the Comets’', n: 'fog', x: 'the alarm' })[kind];

  function drawCards() {
    const v = d.view, on = d.can && v.stage === 'guess';
    if (!on) chosen = null;
    cards.forEach((c, i) => {
      const seen = v.shown[i], known = seen ?? (v.key ? v.key[i] : null), look = `${KIND[known] ?? ''}${seen != null ? ' turned' : ''}`;
      c.children[1].textContent = words[i]; c.style.setProperty('--len', Math.max(5.5, wide(words[i])));
      if (c.dataset.look !== look) { c.dataset.look = look; c.className = `word_agents-card ${look}${v.key && seen == null ? ' key' : ''}`; c.children[0].replaceChildren(...(known == null ? [] : [svg(ICON[known])])); }
      c.classList.toggle('chosen', chosen === i); c.classList.toggle('live', on && seen == null);
      c.setAttribute('aria-disabled', String(!(on && seen == null))); c.setAttribute('aria-pressed', String(chosen === i));
      c.setAttribute('aria-label', `${words[i]}${known == null ? '' : `, ${says(known)}`}${seen != null ? ', turned over' : ''}`);
    });
  }
  function drawBar() {
    const v = d.view, entry = v.log[v.log.length - 1], mode = v.stage === 'clue' && d.can ? 'form' : v.stage === 'guess' ? 'clue' : 'wait';
    const key = JSON.stringify([mode, d.can, chosen, v.clue, entry?.picks.length, v.stage, v.side]); if (key === barKey) return;
    const fresh = barKey && !barKey.startsWith('["form"') && mode === 'form'; barKey = key; bar.className = `word_agents-bar ${mode}`; bar.style.setProperty('--side', `var(--seat-${v.side})`);
    if (mode === 'form') { bar.replaceChildren(form); if (fresh && matchMedia('(hover: hover)').matches && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || '')) input.focus({ preventScroll: true }); return; }
    if (mode === 'clue') {
      const clue = el('div', 'word_agents-clue'); clue.append(el('b', '', v.clue.word), el('span', '', `for ${v.clue.number}`));
      const pips = el('span', 'word_agents-pips'); pips.setAttribute('aria-label', `${entry.picks.length} of ${v.clue.number} touched`);
      for (let i = 0; i < v.clue.number; i++) pips.append(el('i', i < entry.picks.length ? 'on' : '')); clue.append(pips);
      const acts = el('div', 'word_agents-acts');
      if (d.can) { const t = button('btn btn-primary', chosen == null ? 'Pick a word' : `Touch “${words[chosen]}”`, touch); t.disabled = chosen == null; acts.append(t, button('btn', entry.picks.length ? 'Stop here' : 'Pass', () => ctx.act({ type: 'stop' }))); }
      bar.replaceChildren(clue, acts); return;
    }
    bar.replaceChildren(); bar.hidden = false;
  }
  function drawSides() {
    const v = d.view, key = JSON.stringify([v.left, v.turns, v.side, v.stage, d.seats.map((s) => s.name), d.seat]); if (key === sideKey) return; sideKey = key;
    sides.replaceChildren(...(v.together ? [0] : [0, 1]).map((t) => {
      const total = t === v.start ? 9 : 8, p = el('div', `word_agents-side ${KIND[t]}`); p.style.setProperty('--side', `var(--seat-${t})`); p.classList.toggle('on', v.stage !== 'over' && v.side === t); p.classList.toggle('won', !!v.won?.includes(t));
      const head = el('div', 'word_agents-head'), sign = el('span', 'word_agents-badge'); sign.append(svg(ICON[t])); head.append(sign, el('b', '', nameOf(t)), el('strong', '', String(v.left[t])), el('small', '', v.left[t] === 1 ? 'word to go' : 'words to go'));
      const pips = el('div', 'word_agents-left'); pips.setAttribute('aria-hidden', 'true'); for (let i = 0; i < total; i++) pips.append(el('i', i < total - v.left[t] ? 'on' : ''));
      const g = v.givers[t], guess = v.guessers[t]; p.append(head, pips, el('p', '', `${ctx.name(g)} gives the clues, ${guess.length ? `${guess.map(ctx.name).join(' and ')} ${guess.length > 1 ? 'guess' : 'guesses'}` : 'a computer guesses'}.`));
      return p;
    }));
    if (v.together) { const t = el('div', 'word_agents-side turns'), h = el('div', 'word_agents-head'); h.append(el('b', '', 'Turns left'), el('strong', '', String(v.turns))); const pips = el('div', 'word_agents-left'); for (let i = 0; i < d.opts.turns; i++) pips.append(el('i', i < v.turns ? 'on' : '')); t.append(h, pips, el('p', '', 'A decoy costs one extra.')); sides.append(t); }
  }
  function drawLog() {
    const v = d.view, key = JSON.stringify(v.log); if (key === logKey) return; logKey = key;
    const list = el('ol', '');
    for (const c of [...v.log].reverse()) {
      const li = el('li', KIND[c.side]); li.style.setProperty('--side', `var(--seat-${c.side})`);
      const h = el('div', ''); const s = el('span', 'word_agents-badge'); s.append(svg(ICON[c.side])); h.append(s, c.word ? el('b', '', c.word) : el('b', 'none', 'No clue in time'), ...(c.word ? [el('span', '', `for ${c.number}`)] : [])); li.append(h);
      if (c.picks.length) { const p = el('p', ''); c.picks.forEach((i) => { const hit = v.shown[i] === c.side, w = el('span', hit ? 'hit' : 'miss'); w.append(svg(ICON[v.shown[i]]), el('span', '', words[i])); w.title = says(v.shown[i]); p.append(w); }); li.append(p); }
      list.append(li);
    }
    log.replaceChildren(el('h3', '', 'Clues so far'), v.log.length ? list : el('p', 'dim', 'None yet.'));
  }
  function drawLegend() {
    const v = d.view; legend.hidden = !v.key; if (!v.key) return;
    legend.replaceChildren(...['0', '1', 'n', 'x'].map((k) => {
      const kind = k === '0' || k === '1' ? Number(k) : k, n = v.key.filter((x, i) => x === kind && v.shown[i] == null).length;
      const li = el('li', KIND[k]); li.append(svg(ICON[k]), el('span', '', `${{ 0: nameOf(0), 1: nameOf(1), n: 'Fog', x: 'The alarm' }[k]}: ${n}`)); return li;
    }));
  }
  function drawClock() {
    const s = d.left(); clock.hidden = s == null || d.over; if (clock.hidden) return;
    clock.style.setProperty('--part', String(Math.min(1, s / (d.view.clock || 90)))); clock.classList.toggle('late', s < 15); clock.textContent = `${Math.ceil(s)} seconds`;
  }
  return {
    draw(next) {
      d = next; const v = d.view; words = v.grid.split(' ');
      const own = v.mine === v.side, whose = v.together ? 'your side' : `the ${nameOf(v.side)}`;
      todo.textContent = v.stage === 'over' ? 'Everything is turned over. The faint cards were never touched.'
        : v.stage === 'clue' ? (d.can ? 'Your turn. Give one word that fits several of your words, and say how many.' : `${ctx.name(v.givers[v.side])} is thinking of a clue for ${v.together && !own ? 'the side' : whose}.`)
          : d.can ? 'Your turn. Pick a word the clue could mean, then touch it. You can stop at any time.' : `${ctx.name(v.lead)} is looking for the words that fit.`;
      drawCards(); drawBar(); drawSides(); drawLegend(); drawLog(); drawClock(); box.classList.toggle('word_agents-over', v.stage === 'over');
      let wait = 0;
      for (const n of d.news) {
        const at = n.data?.word;
        if (Number.isInteger(at)) {
          const c = cards[at], good = n.what === 'right' || n.what === 'last';
          if (!ctx.still) { c.style.animationDelay = `${wait}ms`; c.classList.remove('flip'); void c.offsetWidth; c.classList.add('flip'); setTimeout(() => { c.classList.remove('flip'); c.style.animationDelay = ''; }, 700 + wait); }
          setTimeout(() => ctx.sound(good ? 'good' : n.what === 'fog' ? 'take' : 'bad'), wait); wait += 420;
        } else if (n.what === 'clue') ctx.sound('card');
      }
    },
    tick(next) { d = next; drawClock(); },
    close() {},
  };
}
