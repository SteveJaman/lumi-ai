/* Word Battle: your board in the middle, the others' colours beside it, a keyboard that remembers what's known.
 * Marks come as five digits: 2 in place, 1 somewhere else in the word, 0 not in it. Each has its own look, not only its own colour. */
const KEYS = ['qwertyuiop', 'asdfghjkl', 'zxcvbnm'];
const SAID = ['not in the word', 'somewhere else in the word', 'in place'];
const BACK = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 5h11v14H9l-6-7z"/><path d="M12 9.5l5 5M17 9.5l-5 5"/></svg>';
const FLIP = 260, STEP = 170;
const guesses = (n) => `${n} ${n === 1 ? 'guess' : 'guesses'}`;

export default function (box, ctx) {
  const { el, svg, button } = ctx;
  const todo = el('p', 'gr-todo'), felt = el('div', 'gr-felt wordle-felt'), others = el('div', 'wordle-others'), middle = el('div', 'wordle-middle'), foot = el('div', 'wordle-foot');
  const keyboard = el('div', 'wordle-keys'), said = el('p', 'wordle-hear'), past = el('ol', 'wordle-past'), clock = el('span', 'wordle-clock'), line = el('div', 'wordle-line');
  said.setAttribute('aria-live', 'polite'); keyboard.setAttribute('role', 'group'); keyboard.setAttribute('aria-label', 'Keyboard'); past.setAttribute('aria-label', 'Words so far');
  line.append(todo, clock); felt.append(others, middle);
  const legend = el('p', 'wordle-legend');
  for (const [m, t] of [['2', 'in place'], ['1', 'somewhere else'], ['0', 'not in the word']]) { const s = el('span'); s.append(el('i', `wordle-tile m${m}`, 'a'), document.createTextNode(t)); legend.append(s); }
  foot.append(keyboard, legend); box.append(line, felt, foot, past, said);

  let d = null, draft = '', sending = false, round = 0, boards = [], timers = [];
  const keys = {};
  KEYS.forEach((row, i) => {
    const r = el('div', 'wordle-row');
    if (i === 2) r.append(key('Enter', 'wordle-key wide', () => enter()));
    for (const c of row) { const k = key(c, 'wordle-key', () => type(c)); keys[c] = k; r.append(k); }
    if (i === 2) { const b = key('', 'wordle-key wide', () => rub()); b.setAttribute('aria-label', 'Delete'); b.append(svg(BACK)); r.append(b); }
    keyboard.append(r);
  });
  function key(text, cls, on) { const b = button(cls, text, on); b.addEventListener('mousedown', (e) => e.preventDefault()); return b; }          // the focus stays where it was

  /* ---- a board ---- */
  function makeBoard(i, size) {
    const wrap = el('section', `wordle-board ${size}`), grid = el('div', 'wordle-grid'), rows = [];
    const head = el('div', 'wordle-who'); wrap.append(head, grid);
    for (let r = 0; r < 6; r++) {
      const row = el('div', 'wordle-guess'), tiles = []; row.setAttribute('role', 'img');
      for (let c = 0; c < 5; c++) { const t = el('span', 'wordle-tile'); tiles.push(t); row.append(t); }
      const by = el('span', 'wordle-by'); row.append(by); grid.append(row); rows.push({ row, tiles, by });
    }
    return { i, wrap, head, rows, n: -1 };
  }
  function setTile(t, letter, mark) { t.textContent = letter || ''; t.className = 'wordle-tile' + (mark ? ` m${mark}` : letter ? ' typed' : ''); }
  function drawBoard(b) {
    const v = d.view, data = v.boards[b.i], shared = v.mode !== 'race', mine = v.mine === b.i, was = b.n;
    b.rows.forEach(({ row, tiles, by }, r) => {
      const g = data.rows[r];
      if (g) {
        const fresh = was >= 0 && r >= was && !ctx.still;
        row.classList.toggle('lost', !g.marks); row.classList.remove('now');
        row.setAttribute('aria-label', g.marks ? `Guess ${r + 1}: ` + [...g.marks].map((m, c) => (g.word ? `${g.word[c].toUpperCase()} ` : '') + SAID[m]).join(', ') : `Guess ${r + 1}: lost, out of time`);
        tiles.forEach((t, c) => {
          const letter = g.word ? g.word[c] : '', mark = g.marks[c];
          if (!fresh) { if (!t.dataset.flip) setTile(t, letter, mark); else if (letter) t.dataset.flip = letter; return; }
          setTile(t, letter, null); t.dataset.flip = letter || '-'; t.style.animationDelay = `${c * STEP}ms`; t.classList.add('flip');
          later(() => { setTile(t, letter, mark); t.style.animationDelay = `${-FLIP / 2}ms`; t.classList.add('flip'); }, c * STEP + FLIP / 2);
          later(() => { t.classList.remove('flip'); t.style.animationDelay = ''; delete t.dataset.flip; }, c * STEP + FLIP);
        });
        if (shared && by.dataset.seat !== String(g.seat)) { by.dataset.seat = g.seat; by.textContent = d.seats.length > 1 ? ctx.name(g.seat) : ''; by.style.setProperty('--seat', `var(--seat-${g.seat})`); }
      } else {
        delete by.dataset.seat; by.textContent = ''; row.classList.remove('lost');
        const typing = mine && r === data.rows.length && !data.done && v.phase === 'guess' && d.seat != null;
        row.classList.toggle('now', typing); row.setAttribute('aria-label', typing ? `Guess ${r + 1}, you're writing: ${draft || 'nothing yet'}` : `Guess ${r + 1}: free`);
        tiles.forEach((t, c) => { delete t.dataset.flip; setTile(t, typing ? draft[c] : '', null); });
      }
    });
    b.n = data.rows.length;
    b.wrap.classList.toggle('solved', data.done === 'solved');
    const state = data.done === 'solved' ? `found it with ${guesses(data.rows.length)}` : data.done === 'failed' ? 'didn’t find it' : guesses(data.rows.length);
    if (!shared && b.head.dataset.key !== `${state}`) { b.head.dataset.key = state; b.head.replaceChildren(el('b', '', b.i === d.seat ? 'You' : ctx.name(b.i)), el('small', '', state)); b.head.style.setProperty('--seat', `var(--seat-${b.i})`); }
    b.head.hidden = shared || (mine && d.seats.length === 1);
  }
  function later(f, ms) { timers.push(setTimeout(f, ms)); }

  function layout() {
    const v = d.view, key = `${v.boards.length}/${v.mine}/${d.over}`;
    if (box.dataset.key === key) return;
    const had = Object.fromEntries(boards.map((b) => [b.i, b.n])); box.dataset.key = key;
    const main = v.mine ?? (v.boards.length === 1 ? 0 : null);
    boards = v.boards.map((_, i) => { const b = makeBoard(i, i === main ? 'big' : main == null ? 'middling' : 'small'); b.n = had[i] ?? -1; return b; });
    middle.replaceChildren(...boards.filter((b) => b.i === main || main == null).map((b) => b.wrap)); others.replaceChildren(...boards.filter((b) => main != null && b.i !== main).map((b) => b.wrap));
    others.hidden = !others.childElementCount; middle.classList.toggle('all', main == null);
  }

  function drawKeys() {
    const v = d.view, best = {}, rows = v.mine == null ? (v.mode === 'race' ? [] : v.boards[0].rows) : v.boards[v.mine].rows;
    for (const g of rows) if (g.word) [...g.word].forEach((c, i) => { best[c] = Math.max(best[c] ?? 0, Number(g.marks[i])); });
    for (const c in keys) {
      const m = best[c]; keys[c].className = 'wordle-key' + (m == null ? '' : ` m${m}`); keys[c].setAttribute('aria-label', c.toUpperCase() + (m == null ? '' : `, ${SAID[m]}`));
    }
  }
  function drawPast() {
    const v = d.view, race = v.mode === 'race';
    past.hidden = !v.past.length || v.rounds === 1;
    past.replaceChildren(...v.past.map((p, i) => {
      const li = el('li'); const who = p.by.map((s) => (s === d.seat ? 'you' : ctx.name(s))); const n = race ? p.tries[p.by[0]] : p.tries[0];
      li.append(el('b', '', p.word.toUpperCase()), el('span', '', !p.by.length ? 'nobody found it' : v.mode === 'together' || d.seats.length === 1 ? `found with ${guesses(n)}` : `${who.join(' and ')}, ${guesses(n)}`)); li.value = i + 1; return li;
    }));
  }

  /* ---- writing ---- */
  const writing = () => d && d.seat != null && d.status === 'playing' && d.view.phase === 'guess' && !d.view.boards[d.view.mine].done && !sending;
  function redraw() { const b = boards.find((x) => x.i === d.view.mine); if (b) drawBoard(b); }
  function type(c) { if (writing() && draft.length < 5) { draft += c; redraw(); ctx.sound('tick'); } }
  function rub() { if (writing() && draft) { draft = draft.slice(0, -1); redraw(); } }
  function shake() { const b = boards.find((x) => x.i === d.view.mine), r = b?.rows[d.view.boards[b.i].rows.length]?.row; if (r && !ctx.still) { r.classList.remove('shake'); void r.offsetWidth; r.classList.add('shake'); } }
  async function enter() {
    if (!writing()) return;
    if (!d.can) { ctx.tell(`It’s ${ctx.name(d.turn[0])}’s guess. Yours is kept.`); return; }
    if (draft.length < 5) { ctx.tell('A guess has five letters.'); shake(); return; }
    const word = draft; sending = true; draft = '';                       // the match may answer with the new row before act() is done
    const row = d.view.boards[d.view.mine].rows.length, ok = await ctx.act({ word }); sending = false;
    if (!ok && d.view.phase === 'guess' && d.view.boards[d.view.mine].rows.length === row) { draft = word; redraw(); shake(); }
  }
  function onKey(e) {
    if (e.ctrlKey || e.metaKey || e.altKey || !box.isConnected || !writing()) return;
    const at = e.target instanceof Element ? e.target : document.body;
    if (at.closest('input, textarea, select, [contenteditable], [role="dialog"], [role="alertdialog"]') || document.querySelector('.gr-ask')) return;
    if (e.key === 'Enter') { if (!at.closest('button, a')) { e.preventDefault(); enter(); } } else if (e.key === 'Backspace') { e.preventDefault(); rub(); } else if (/^[a-z]$/i.test(e.key)) { e.preventDefault(); type(e.key.toLowerCase()); }
  }
  document.addEventListener('keydown', onKey);

  function todoText() {
    const v = d.view, me = v.mine == null || d.seat == null ? null : v.boards[v.mine], word = v.word?.toUpperCase();
    if (d.over) return `The word was ${word}.`;
    if (v.phase === 'break') return `The word was ${word}. The next one comes in a moment.`;
    const left = me ? 6 - me.rows.length : 0, hard = v.hard ? ' Use every letter you’ve found.' : '';
    if (d.can) return `${v.mode === 'race' ? 'Find the word.' : 'Your guess.'} ${left === 1 ? 'This is the last one.' : `${left} guesses left.`}${hard}`;
    if (me?.done) return me.done === 'solved' ? 'You’ve found it. The others are still at it.' : 'No guesses left. The others are still at it.';
    if (v.mode === 'race') return 'They’re all after the same word. Its letters are shown at the end.';
    return `${ctx.name(v.to)} is guessing.${me ? ' You can write yours already.' : ''}`;
  }
  function tick(x) {
    const left = x.left(); clock.hidden = left == null || x.over;
    if (left != null) { const n = Math.ceil(left); clock.textContent = x.view.phase === 'break' ? `Next word in ${n}` : `${Math.floor(n / 60)}:${String(n % 60).padStart(2, '0')}`; clock.classList.toggle('late', x.view.phase === 'guess' && n <= 10); }
  }

  return {
    draw(next) {
      const other = d && next.id !== d.id; d = next; const v = d.view;
      if (v.round !== round || other) { round = v.round; draft = ''; timers.forEach(clearTimeout); timers = []; for (const b of boards) { b.n = 0; b.head.dataset.key = ''; for (const { tiles } of b.rows) for (const t of tiles) { delete t.dataset.flip; t.style.animationDelay = ''; setTile(t); } } }
      layout(); const grew = boards.some((b) => b.n >= 0 && b.i === (v.mine ?? 0) && v.boards[b.i].rows.length > b.n);
      box.classList.toggle('wordle-end', v.phase !== 'guess'); box.classList.toggle('wordle-shared', v.mode !== 'race'); todo.textContent = todoText();
      boards.forEach(drawBoard); drawPast(); tick(d);
      foot.hidden = (v.mine == null && v.mode === 'race') || d.over; keyboard.classList.toggle('off', !writing() && !sending);
      if (grew && !ctx.still) later(drawKeys, 4 * STEP + FLIP); else drawKeys();
      for (const n of d.news) {
        if (n.what === 'guess') { if (v.mine == null || n.data.board === v.mine) ctx.sound('place'); } else if (n.what === 'solved') ctx.sound('good'); else if (n.what === 'failed' || n.what === 'late') ctx.sound('bad');
        if (n.what !== 'guess' || v.mode !== 'race' || n.seat === d.seat) said.textContent = n.text;
      }
    },
    tick,
    close() { document.removeEventListener('keydown', onKey); timers.forEach(clearTimeout); },
  };
}
