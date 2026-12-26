/* Ultimate Tic-Tac-Toe: the big board as nine small ones; the board you must play in is lifted, the others step back. */
const WHERE = ['top left', 'top middle', 'top right', 'middle left', 'center', 'middle right', 'bottom left', 'bottom middle', 'bottom right'];
const X = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round"/></svg>';
const O = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="6.6" fill="none" stroke="currentColor" stroke-width="3.4"/></svg>';

export default function (box, ctx) {
  const { el, svg } = ctx;
  const todo = el('p', 'gr-todo'), felt = el('div', 'gr-felt ultimate-felt'), big = el('div', 'ultimate-big');
  felt.append(big); box.append(todo, felt);
  const cells = [];
  const boards = WHERE.map((w, b) => {
    const small = el('div', 'ultimate-small'); small.setAttribute('role', 'group'); small.setAttribute('aria-label', `Board ${b + 1}, ${w}`);
    for (let c = 0; c < 9; c++) {
      const x = el('button', 'ultimate-cell'); x.type = 'button'; x.addEventListener('click', () => ctx.act({ board: b, cell: c })); small.append(x); cells.push(x);
      x.addEventListener('keydown', (e) => {
        const step = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] }[e.key]; if (!step) return; e.preventDefault();
        let r = Math.floor(b / 3) * 3 + Math.floor(c / 3), k = (b % 3) * 3 + (c % 3);
        for (let i = 0; i < 9; i++) { r = (r + step[0] + 9) % 9; k = (k + step[1] + 9) % 9; const n = cells[(Math.floor(r / 3) * 3 + Math.floor(k / 3)) * 9 + (r % 3) * 3 + (k % 3)]; if (!n.disabled) { n.focus(); return; } }
      });
    }
    big.append(small); return small;
  });
  return {
    draw(d) {
      const v = d.view, open = (b) => v.big[b] == null && (v.next == null || v.next === b) && v.won == null;
      todo.textContent = d.over ? '' : d.can ? (v.next == null ? 'Your turn. Play in any open board.' : `Your turn. Play in the ${WHERE[v.next]} board.`)
        : v.next == null ? `${ctx.name(v.to)} may play anywhere.` : `${ctx.name(v.to)} plays in the ${WHERE[v.next]} board.`;
      boards.forEach((small, b) => {
        const w = v.big[b]; small.classList.toggle('open', open(b)); small.classList.toggle('done', w != null);
        small.style.setProperty('--seat', w === 0 || w === 1 ? `var(--seat-${w})` : 'var(--border-hi)');
        const mark = small.querySelector('.ultimate-won');
        if ((w === 0 || w === 1) && !mark) { const m = el('span', 'ultimate-won'); m.append(svg(w ? O : X)); small.append(m); } else if (w == null && mark) mark.remove();
        for (let c = 0; c < 9; c++) {
          const x = cells[b * 9 + c], who = v.cells[b][c]; const key = who == null ? '' : String(who);
          if (x.dataset.who !== key) { x.dataset.who = key; x.replaceChildren(...(who == null ? [] : [svg(who ? O : X)])); x.style.color = who == null ? '' : `var(--seat-${who})`; }
          x.disabled = !(d.can && open(b) && who == null); x.classList.toggle('last', !!v.last && v.last[0] === b && v.last[1] === c);
          x.setAttribute('aria-label', `Board ${b + 1}, square ${c + 1}: ${who == null ? 'free' : ctx.name(who)}`);
        }
      });
      for (const n of d.news) ctx.sound(n.what === 'board' ? 'good' : 'place');
    },
  };
}
