/* Puzzle Defusal: the operator's wonder box with its locks, the guides' rule book, and the messages between them.
 * What a player is setting up on a lock stays there until that lock changes; nothing counts before its own button is pressed. */
const SIGN = {
  moon: '<path d="M15.6 3.2a9.2 9.2 0 1 0 5.2 12.6A7.6 7.6 0 0 1 15.6 3.2z"/>',
  star: '<path d="M12 2.2l2.9 6.3 6.9.8-5.1 4.7 1.4 6.8L12 17.4l-6.1 3.4 1.4-6.8L2.2 9.3l6.9-.8z"/>',
  leaf: '<path d="M20.5 3.5C10 3 3.6 8 4 16.2c.1 1.6.6 2.9 1.2 3.9C7.4 13.600 11 10.200 16 8.200 11.600 11.400 8.500 15 7.200 20.600 16.800 21.500 21.500 14 20.500 3.500z"/>',
  fish: '<path d="M2 12c3.200-5.200 9.600-6.600 14.300-2.400L21.800 6v12l-5.500-3.600C11.600 18.600 5.200 17.200 2 12z"/><circle cx="7" cy="11" r="1.300" fill="var(--hole)"/>',
  crown: '<path d="M2.500 7.200l5 4.300L12 4l4.500 7.500 5-4.300-2 12.300h-15z"/>',
  feather: '<path d="M20.800 2.800C12.500 3 6.300 7.300 5.800 14.800L3 21.200l1.800.6 2.400-4.600c7.400.300 12.900-5.200 13.600-14.400z"/><path d="M7.500 16L15.500 8" stroke="var(--hole)" stroke-width="1.300" fill="none"/>',
  cup: '<path d="M4 6h13v3h1.500a3.500 3.500 0 0 1 0 7H16a5.500 5.500 0 0 1-4.500 3h-2A5.500 5.500 0 0 1 4 13.500zM17 11v3h1.300a1.500 1.500 0 0 0 0-3z"/><path d="M4 21h13" stroke="currentColor" stroke-width="1.600"/>',
  heart: '<path d="M12 20.800C4.600 15.400 2 12 2 8.300 2 3.400 8.600 1.700 12 6.500c3.400-4.800 10-3.100 10 1.800 0 3.700-2.600 7.100-10 12.500z"/>',
  sun: '<circle cx="12" cy="12" r="5"/><path d="M12 1.800v3M12 19.200v3M1.800 12h3M19.200 12h3M4.800 4.800l2.100 2.100M17.100 17.100l2.100 2.100M19.200 4.800l-2.100 2.100M6.900 17.100l-2.100 2.100" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  cloud: '<path d="M7 19a5 5 0 0 1-.6-9.900A6.200 6.200 0 0 1 18.300 10.600 4.300 4.300 0 0 1 17.600 19z"/>',
};
const sign = (n) => `<svg viewBox="0 0 24 24" class="defusal-sign" fill="currentColor" aria-hidden="true">${SIGN[n] || ''}</svg>`;
/* the same marks inside a bigger drawing */
const signAt = (n, x, y, w) => `<g transform="translate(${x - w / 2} ${y - w / 2}) scale(${w / 24})">${SIGN[n]}</g>`;
const EYES = (y, a = 41, b = 59) => `<circle cx="${a}" cy="${y}" r="3.200" fill="#22252b"/><circle cx="${b}" cy="${y}" r="3.200" fill="#22252b"/>`;
const ANIMAL = {
  fox: `<path d="M22 24l18 12h20l18-12-4 34L50 82 26 58z" fill="#e07a3a"/><path d="M27 58l18-2 5 24zM73 58l-18-2-5 24z" fill="#fff3e6"/><path d="M27 31l8 7-6 6zM73 31l-8 7 6 6z" fill="#5a3324"/>${EYES(53)}<circle cx="50" cy="76" r="4" fill="#22252b"/>`,
  owl: `<path d="M24 26c8 6 14 7 26 7s18-1 26-7c4 30 0 54-26 58C24 80 20 56 24 26z" fill="#8a6a52"/><circle cx="39" cy="50" r="12" fill="#fbeed3"/><circle cx="61" cy="50" r="12" fill="#fbeed3"/><circle cx="39" cy="50" r="5" fill="#22252b"/><circle cx="61" cy="50" r="5" fill="#22252b"/><path d="M50 55l-5 6 5 7 5-7z" fill="#e9a63a"/>`,
  bear: `<circle cx="28" cy="32" r="11" fill="#7a5a43"/><circle cx="72" cy="32" r="11" fill="#7a5a43"/><circle cx="28" cy="32" r="5" fill="#d9b48c"/><circle cx="72" cy="32" r="5" fill="#d9b48c"/><circle cx="50" cy="55" r="29" fill="#7a5a43"/><ellipse cx="50" cy="66" rx="13" ry="10" fill="#e3c4a0"/>${EYES(50)}<ellipse cx="50" cy="61" rx="4.500" ry="3" fill="#22252b"/>`,
  rabbit: `<path d="M37 46C26 26 28 8 34 8s11 18 10 36zM63 46c11-20 9-38 3-38S55 26 56 44z" fill="#e8e3ea"/><path d="M37 38c-4-10-4-20-2-22s5 9 5 21zM63 38c4-10 4-20 2-22s-5 9-5 21z" fill="#f2a9bb"/><circle cx="50" cy="60" r="24" fill="#e8e3ea"/>${EYES(57)}<path d="M46 65h8l-4 5z" fill="#d9738d"/><rect x="46.500" y="71" width="7" height="7" rx="1" fill="#fff" stroke="#b9b3bd"/>`,
  cat: `<path d="M25 20l16 13h18l16-13 2 34c0 17-11 28-27 28S23 71 23 54z" fill="#6f7688"/><path d="M29 29l8 7-7 5zM71 29l-8 7 7 5z" fill="#f2a9bb"/><ellipse cx="40" cy="53" rx="5" ry="6" fill="#d8ec7a"/><ellipse cx="60" cy="53" rx="5" ry="6" fill="#d8ec7a"/><path d="M40 47.500v11M60 47.500v11" stroke="#22252b" stroke-width="2.600"/><path d="M46 63h8l-4 4z" fill="#f2a9bb"/><path d="M20 62l15 3M20 72l15-3M80 62l-15 3M80 72l-15-3" stroke="#e8e8ee" stroke-width="1.600"/>`,
  goose: `<path d="M40 90c-4-22 2-30 0-42-2-16 6-26 18-26 11 0 17 8 17 17s-7 14-13 15c-4 8 2 20 4 36z" fill="#f7f7f3" stroke="#c9ccd2"/><path d="M72 34l20 6-20 8c-4-4-4-10 0-14z" fill="#ec8f2f"/><circle cx="61" cy="35" r="3.200" fill="#22252b"/>`,
};
const METAL = { brass: ['#e6bb55', '#8a6217'], copper: ['#dd8a5f', '#83401f'], silver: ['#cdd6df', '#5e6b78'] };
const INK = { red: '#d8404f', blue: '#3b78d6', green: '#3a9a56', yellow: '#eec23b', white: '#f5f4ee', purple: '#8857c9', orange: '#ea8433' };
const PATTERN = {
  dots: '<g fill="#4b5563"><circle cx="13" cy="14" r="3.400"/><circle cx="27" cy="12" r="3.400"/><circle cx="20" cy="21" r="3.400"/><circle cx="12" cy="28" r="3.400"/><circle cx="28" cy="28" r="3.400"/></g>',
  stripes: '<path d="M8 13h24M6 20h28M8 27h24" stroke="#4b5563" stroke-width="3.200" stroke-linecap="round"/>',
  waves: '<path d="M7 14q4.500-5 8.700 0t8.700 0 8.700 0M7 21q4.500-5 8.700 0t8.700 0 8.700 0M7 28q4.500-5 8.700 0t8.700 0 8.700 0" fill="none" stroke="#4b5563" stroke-width="2.600" stroke-linecap="round"/>',
  rings: '<g fill="none" stroke="#4b5563" stroke-width="2.600"><circle cx="20" cy="20" r="3.200"/><circle cx="20" cy="20" r="8"/><circle cx="20" cy="20" r="12.800"/></g>',
  checks: '<path d="M10 10h7v7h-7zM24 10h7v7h-7zM17 17h7v7h-7zM10 24h7v7h-7zM24 24h7v7h-7z" fill="#4b5563"/>',
};
const stone = (p) => `<svg viewBox="0 0 40 40" class="defusal-stone" aria-hidden="true"><path d="M8 5q12-5 25 1 6 13 1 27-13 6-27 1Q1 20 8 5z" fill="#d6d3c7" stroke="#96938a"/>${PATTERN[p]}</svg>`;
const HEAD = { round: '<circle cx="20" cy="20" r="13"/>', square: '<rect x="8" y="8" width="24" height="24" rx="2"/>', diamond: '<path d="M20 4l16 16-16 16L4 20z"/>',
  clover: '<circle cx="20" cy="12" r="8"/><circle cx="11" cy="23" r="8"/><circle cx="29" cy="23" r="8"/>' };
const keyArt = (metal, head, teeth) => `<svg viewBox="0 0 40 112" class="defusal-key" aria-hidden="true"><g fill="${METAL[metal][0]}" stroke="${METAL[metal][1]}" stroke-width="1.800" stroke-linejoin="round">${HEAD[head]}<rect x="17" y="32" width="6" height="76" rx="2.500"/>${
  Array.from({ length: teeth }, (_, i) => `<rect x="23" y="${103 - i * 7.600}" width="11" height="4.600" rx="1.200"/>`).join('')}</g><circle cx="20" cy="19" r="4" fill="var(--bg-elev)" stroke="${METAL[metal][1]}"/></svg>`;
const clock = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;
const NAMES = { dials: 'Flower dials', ribbons: 'Ribbon row', pictures: 'Picture box', levers: 'Lamp levers', wheel: 'Number wheel', garden: 'Snail garden', keys: 'Key ring' };

export default function (box, ctx) {
  const { el, svg, button } = ctx;
  const root = el('div', 'defusal-root'), todo = el('p', 'gr-todo'), left = el('div', 'defusal-left'), talk = el('section', 'defusal-talk');
  const head = el('div', 'defusal-head'), body = el('div', 'defusal-body'), party = el('div', 'defusal-party'); party.setAttribute('aria-hidden', 'true');
  left.append(head, body, party); root.append(todo, left, talk); box.append(root);
  let d = null, page = null, panels = [], timers = [], bookKey = '';

  /* ---- the top of the box: clock, mistakes, locks ---- */
  head.append(svg(`<svg viewBox="0 0 600 120" class="defusal-roof" aria-hidden="true" preserveAspectRatio="xMidYMax meet">
    <path d="M300 6l6 12 13 2-9 9 2 13-12-6-12 6 2-13-9-9 13-2z" class="gold"/><path d="M299 40h2v14h-2z" class="gold"/>
    <path d="M80 118Q110 52 300 50t220 68z" class="roof"/><path d="M155 118Q175 62 300 50q-60 12-72 68zM445 118Q425 62 300 50q60 12 72 68z" class="stripe"/>
    <path d="M62 112h476v8H62z" class="gold"/>
    <g class="horn"><path d="M508 84q30 4 44-26l22 12Q556 106 508 98z"/><ellipse cx="563" cy="63" rx="8" ry="17" transform="rotate(-62 563 63)"/></g>
    <g class="crank"><path d="M92 92H50v-26" fill="none" stroke-width="7" stroke-linecap="round"/><circle cx="50" cy="60" r="10"/></g></svg>`));
  const time = el('div', 'defusal-time'), marks = el('div', 'defusal-marks'), meters = el('div', 'defusal-meters'); time.setAttribute('role', 'timer'); meters.append(marks, time); head.append(meters);
  const drawTime = () => {
    const t = d.left(); time.classList.toggle('low', t != null && t < 30 && !d.over);
    const text = d.over ? ({ calm: 'Calm', popped: 'Popped', time: 'Popped' }[d.view.end] || '') : t == null ? 'No clock' : clock(t); if (time.textContent !== text) time.textContent = text;
  };
  function drawMarks() {
    const v = d.view; marks.replaceChildren();
    const locks = el('span', 'defusal-pips'); locks.title = `${v.total - v.left} of ${v.total} locks open`;
    for (let i = 0; i < v.total; i++) locks.append(svg(`<svg viewBox="0 0 20 22" class="${i < v.total - v.left ? 'on' : ''}" aria-hidden="true"><path d="M5.500 10V${i < v.total - v.left ? '6a4 4 0 0 1 7.800-1.200' : '7a4.500 4.500 0 0 1 9 0v3'}" fill="none" stroke="currentColor" stroke-width="2.200" stroke-linecap="round"/><rect x="3" y="10" width="14" height="10" rx="2.500" fill="currentColor"/></svg>`));
    const say = el('span', '', `${v.total - v.left} of ${v.total} open`);
    const slips = el('span', 'defusal-pips slips'); slips.title = `${v.mistakes} mistakes`;
    for (let i = 0; i < v.most; i++) slips.append(svg(`<svg viewBox="0 0 20 22" class="${i < v.mistakes ? 'on' : ''}" aria-hidden="true"><path d="M4 20h12M5 16l10-3M5 12l10-3M5 8l10-3" stroke="currentColor" stroke-width="2.400" stroke-linecap="round"/></svg>`));
    marks.append(locks, say, slips, el('span', '', `${v.mistakes} of ${v.most} mistakes`));
  }

  /* ---- the locks ---- */
  const setIt = (i, set) => ctx.act({ type: 'do', lock: i, set });
  const make = {
    dials(x, i, on) {
      const now = x.answer ? [...x.answer] : [1, 1, 1], row = el('div', 'defusal-row'); const words = ['first', 'second', 'third'];
      x.seen.dials.forEach(([metal, s], k) => {
        const [fill, edge] = METAL[metal], col = el('div', 'defusal-dial'), b = button('defusal-turn', '', () => turn(1));
        const petals = Array.from({ length: 6 }, (_, p) => `<g transform="rotate(${p * 60} 50 50)"><ellipse cx="50" cy="19" rx="13" ry="17" fill="${fill}" stroke="${edge}" stroke-width="1.600"/><text x="50" y="21" text-anchor="middle" font-size="14" font-weight="700" fill="#2a2118" transform="rotate(${-p * 60} 50 16)">${p + 1}</text></g>`).join('');
        b.append(svg(`<svg viewBox="-4 -10 108 112" aria-hidden="true"><path d="M50 3l-6-10h12z" fill="var(--text)"/><g class="spin">${petals}</g><circle cx="50" cy="50" r="19" fill="#fffaf0" stroke="${edge}" stroke-width="2"/><g fill="#2b3440" color="#2b3440" style="--hole:#fffaf0">${signAt(s, 50, 50, 25)}</g></svg>`));
        const value = el('output', '', '1');
        const turn = (by) => { now[k] = (now[k] - 1 + by + 6) % 6 + 1; b.querySelector('.spin').style.transform = `rotate(${-(now[k] - 1) * 60}deg)`; value.textContent = now[k]; label(); ctx.sound('tick'); };
        const label = () => b.setAttribute('aria-label', `The ${words[k]} dial, ${metal}, with a ${s}, is set to ${now[k]}. Press to turn it.`); label();
        value.textContent = now[k]; b.querySelector('.spin').style.transform = `rotate(${-(now[k] - 1) * 60}deg)`;
        b.addEventListener('keydown', (e) => { const by = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 }[e.key]; if (by) { e.preventDefault(); if (on()) turn(by); } });
        b.dataset.live = '1'; col.append(b, el('span', '', `${metal} ${s}`), value); row.append(col);
      });
      return [row, go('Set the dials', () => setIt(i, now))];
    },
    ribbons(x, i, on) {
      const order = [], row = el('div', 'defusal-row defusal-ribbons'); const all = [];
      const paint = () => { all.forEach(({ b, c, n }) => { const at = order.indexOf(c); n.textContent = at < 0 ? '' : at + 1; b.classList.toggle('picked', at >= 0); b.setAttribute('aria-pressed', String(at >= 0)); }); pull.dataset.ready = order.length === 4 ? '1' : ''; pull.disabled = !on() || order.length < 4; };
      for (const [c, spots] of x.seen.ribbons) {
        const b = button('defusal-ribbon', '', () => { const at = order.indexOf(c); if (at >= 0) order.splice(at, 1); else order.push(c); ctx.sound('tick'); paint(); }), n = el('i');
        b.append(svg(`<svg viewBox="0 0 40 110" aria-hidden="true"><path d="M7 0h26v104l-13-10-13 10z" fill="${INK[c]}" stroke="#0005"/>${spots ? [[14, 16], [26, 30], [14, 44], [26, 58], [14, 72]].map(([a, z]) => `<circle cx="${a}" cy="${z}" r="4.600" fill="${c === 'white' || c === 'yellow' ? '#5b5560' : '#fff'}"/>`).join('') : ''}</svg>`), n, el('span', '', c), el('small', '', spots ? 'spotted' : 'plain'));
        b.dataset.live = '1'; row.append(b); all.push({ b, c, n });
      }
      const pull = go('Pull in this order', () => setIt(i, order)); pull.dataset.hold = '1'; paint();
      return [row, pull];
    },
    pictures(x, i) {
      const [a, stars] = x.seen.now, at = x.seen.at, stage = el('div', 'defusal-stage');
      stage.append(svg(`<svg viewBox="0 0 240 132" role="img" aria-label="Picture ${at + 1}: ${a}, ${stars} stars"><rect x="4" y="4" width="232" height="124" rx="10" fill="#26304a"/><path d="M4 14Q4 4 14 4h26q-6 50-36 80zM236 14q0-10-10-10h-26q6 50 36 80z" fill="#b8455a"/><ellipse cx="120" cy="118" rx="80" ry="8" fill="#3b4868"/><g transform="translate(68 22)">${ANIMAL[a]}</g><g fill="#ffd766" color="#ffd766">${
        Array.from({ length: stars }, (_, k) => signAt('star', 120 + (k - (stars - 1) / 2) * 24, 18, 18)).join('')}</g></svg>`), el('p', '', `Picture ${at + 1} of 3: ${a}, ${stars} star${stars === 1 ? '' : 's'}`));
      if (at < 2) return [stage, go('Next picture', () => setIt(i, 'next')), el('small', 'dim', 'It won’t come back, so tell your guide first.')];
      const pick = el('select', 'select'); pick.setAttribute('aria-label', 'Number to enter'); for (let n = 1; n <= 10; n++) { const o = el('option', '', String(n)); o.value = n; pick.append(o); }
      const row = el('div', 'gr-row'), again = go('Wind back', () => setIt(i, 'again')); again.classList.remove('btn-primary'); pick.dataset.live = '1'; row.append(pick, go('Enter this number', () => setIt(i, Number(pick.value))), again);
      return [stage, row];
    },
    levers(x, i) {
      const now = x.answer ? [...x.answer] : ['down', 'down', 'down'], lamps = el('div', 'defusal-row defusal-lamps'), row = el('div', 'defusal-row');
      for (const [n, lit] of Object.entries(x.seen.lamps)) { const l = el('div', `defusal-lamp${lit ? ' lit' : ''}`); l.append(svg(sign(n)), el('span', '', n), el('small', '', lit ? 'lit' : 'dark')); lamps.append(l); }
      ['left', 'middle', 'right'].forEach((w, k) => {
        const word = el('small', '', now[k]), b = button(`defusal-lever${now[k] === 'up' ? ' up' : ''}`, '', () => { now[k] = now[k] === 'up' ? 'down' : 'up'; b.classList.toggle('up', now[k] === 'up'); word.textContent = now[k]; b.setAttribute('aria-pressed', String(now[k] === 'up')); ctx.sound('tick'); });
        b.append(svg('<svg viewBox="0 0 50 80" aria-hidden="true"><rect x="18" y="8" width="14" height="64" rx="7" fill="var(--bg-inset)" stroke="var(--border-hi)"/><g class="arm"><path d="M25 40v-22" stroke="#8b95a3" stroke-width="7" stroke-linecap="round"/><circle cx="25" cy="15" r="10" fill="#d8404f" stroke="#7a1f2a"/></g><circle cx="25" cy="40" r="6" fill="#5e6b78"/></svg>'), el('span', '', w), word);
        b.setAttribute('aria-label', `${w} lever up`); b.setAttribute('aria-pressed', 'false'); b.dataset.live = '1'; row.append(b);
      });
      return [lamps, row, go('Set the levers', () => setIt(i, now))];
    },
    wheel(x, i) {
      const s = x.seen, [fill, edge] = METAL[s.metal], wrap = el('div', 'defusal-wheel');
      const slices = s.numbers.map((n, k) => `<g transform="rotate(${k * 45} 80 80)"><path d="M80 80L55 20A65 65 0 0 1 105 20z" fill="${k % 2 ? fill : `color-mix(in srgb, ${fill} 72%, #fff)`}" stroke="${edge}"/><text x="80" y="36" text-anchor="middle" font-size="18" font-weight="700" fill="#2a2118">${n}</text></g>`).join('');
      const bells = Array.from({ length: s.bells }, (_, k) => `<g transform="translate(${80 + (k - (s.bells - 1) / 2) * 30} 168)"><path d="M-9 8q3-3 3-10a6 6 0 0 1 12 0q0 7 3 10z" fill="#e6bb55" stroke="#8a6217"/><circle cy="11" r="2.800" fill="#8a6217"/></g>`).join('');
      wrap.append(svg(`<svg viewBox="0 0 160 186" role="img" aria-label="${s.metal} wheel with a ${s.sign} and ${s.bells} bells"><g class="spin">${slices}</g><circle cx="80" cy="80" r="24" fill="#fffaf0" stroke="${edge}" stroke-width="2"/><g fill="#2b3440" color="#2b3440" style="--hole:#fffaf0">${signAt(s.sign, 80, 80, 30)}</g><path d="M80 18l-8-15h16z" fill="var(--text)"/>${bells}</svg>`));
      const say = el('p'), info = el('span', 'dim', `${s.metal}, ${s.sign}, ${s.bells} bell${s.bells === 1 ? '' : 's'}`); let k = 0; const spin = wrap.querySelector('.spin');
      const move = () => { spin.style.transform = `rotate(${-k * 45}deg)`; say.replaceChildren('Under the arrow: ', el('b', '', String(s.numbers[((k % 8) + 8) % 8]))); }; move();
      timers.push(setInterval(() => { if (document.contains(wrap) && d.status === 'playing') { k++; move(); } }, 1500));
      const b = go('Let go now', () => setIt(i, s.numbers[k % 8])); return [wrap, info, say, b];
    },
    garden(x, i) {
      const grid = el('div', 'defusal-garden'); grid.setAttribute('role', 'img'); const [r, c] = x.seen.snail; grid.setAttribute('aria-label', `The snail is on ${x.seen.grid[r][c]}`);
      x.seen.grid.forEach((line, a) => line.forEach((p, b) => { const t = el('div', a === r && b === c ? 'here' : ''); t.append(svg(stone(p))); if (a === r && b === c) t.append(svg('<svg viewBox="0 0 40 40" class="snail" aria-hidden="true"><path d="M6 32q-1-5 4-6h18q3-8 4-14l3 .6q0 12-5 19.400z" fill="#e9b38c" stroke="#7c4a2c" stroke-width="1.400"/><circle cx="17" cy="20" r="10.500" fill="#c9668a" stroke="#6e2744" stroke-width="1.600"/><path d="M17 20m0-6a6 6 0 1 1-6 6 4 4 0 1 1 6.500 3" fill="none" stroke="#6e2744" stroke-width="1.600"/><path d="M33 12l-1.500-5M35.500 12.500l2-4.500" stroke="#7c4a2c" stroke-width="1.500" stroke-linecap="round"/></svg>')); grid.append(t); }));
      const pad = el('div', 'defusal-pad');
      for (const [w, a] of [['up', 'M12 19V5M5.500 11.500L12 5l6.500 6.500'], ['left', 'M19 12H5M11.500 5.500L5 12l6.500 6.500'], ['stay', ''], ['right', 'M5 12h14M12.500 5.500L19 12l-6.500 6.500'], ['down', 'M12 5v14M5.500 12.500L12 19l6.500-6.500']]) {
        const b = button(`btn ${w}`, a ? '' : 'Stay', () => setIt(i, [w])); if (a) { b.append(svg(`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.200" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${a}"/></svg>`)); b.setAttribute('aria-label', `Go ${w}`); } b.dataset.live = '1'; pad.append(b);
      }
      const row = el('div', 'defusal-plot'); row.append(grid, pad); return [row, el('p', '', `The snail is on ${x.seen.grid[r][c]}.`)];
    },
    keys(x, i, on) {
      let pick = null; const row = el('div', 'defusal-row defusal-keys'), tag = el('div', 'defusal-tag'), all = [];
      tag.append(svg(`<svg viewBox="0 0 24 24" class="defusal-sign" fill="currentColor" aria-hidden="true">${SIGN[x.seen.tag]}</svg>`), el('span', '', `The tag shows a ${x.seen.tag}`));
      const take = go('Take this key', () => setIt(i, pick)); take.dataset.hold = '1'; take.disabled = true;
      x.seen.keys.forEach(([m, h, t], k) => {
        const b = button('defusal-pick', '', () => { pick = k + 1; all.forEach((o, q) => { o.classList.toggle('picked', q === k); o.setAttribute('aria-pressed', String(q === k)); }); take.dataset.ready = '1'; take.disabled = !on(); take.textContent = `Take key ${pick}`; ctx.sound('tick'); });
        b.append(svg(keyArt(m, h, t)), el('b', '', String(k + 1)), el('small', '', m)); b.setAttribute('aria-label', `Key ${k + 1}: ${m}, ${h} head, ${t} teeth`); b.setAttribute('aria-pressed', 'false'); b.title = `${m}, ${h}, ${t} teeth`; b.dataset.live = '1'; all.push(b); row.append(b);
      });
      return [tag, row, take];
    },
  };
  function go(text, on) { const b = button('btn btn-sm btn-primary', text, on); b.dataset.live = '1'; return b; }
  const answerWords = (x) => (x.answer == null ? '' : Array.isArray(x.answer) ? x.answer.join(', ') : `${x.kind === 'keys' ? 'key ' : ''}${x.answer}`);

  function drawLocks() {
    const v = d.view, live = () => d.view.role === 'operator' && d.status === 'playing' && !d.view.end;
    let grid = body.querySelector('.defusal-locks'); if (!grid) { body.replaceChildren(); grid = el('div', 'defusal-locks'); body.append(grid); panels = []; bookKey = ''; }
    v.locks.forEach((x, i) => {
      const key = JSON.stringify([x.kind, x.seen, x.open, !!v.end, x.tried.length]); let p = panels[i];
      if (!p) { p = panels[i] = { box: el('section', 'defusal-lock'), key: '' }; grid.append(p.box); }
      if (p.key !== key) {
        const fresh = p.key && x.open; p.key = key; p.box.replaceChildren(); p.box.classList.toggle('open', x.open); p.box.setAttribute('aria-label', x.name);
        const top = el('header'); top.append(el('h3', '', x.name));
        if (x.open) top.append(el('span', 'done', 'Open')); else if (!v.end) { const b = button('btn btn-sm btn-ghost', 'Describe it', () => { input.value = d.view.locks[i].say; input.focus(); input.scrollIntoView({ block: 'nearest' }); }); b.dataset.live = '1'; top.append(b); }
        p.box.append(top);
        if (x.open && !v.end) { p.box.append(svg('<svg viewBox="0 0 120 70" class="defusal-opened" aria-hidden="true"><path d="M20 62h80" stroke="currentColor" stroke-width="4" stroke-linecap="round"/><path d="M60 60V36M60 44q-16 0-18-14 16 0 18 14zM60 40q2-14 18-16-2 16-18 16z" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/><circle cx="60" cy="18" r="6" fill="currentColor"/><circle cx="60" cy="8" r="5"/><circle cx="60" cy="28" r="5"/><circle cx="50" cy="18" r="5"/><circle cx="70" cy="18" r="5"/></svg>')); if (fresh && !ctx.still) p.box.classList.add('fresh'); }
        else {
          if (v.end) { const s = x.kind === 'pictures' ? { ...x, seen: { ...x.seen, at: 0, now: x.seen.scenes[0] } } : x; p.box.append(...make[x.kind](s, i, live)); p.box.querySelectorAll('.btn, select, small.dim, .defusal-stage p, .defusal-pad').forEach((b) => b.remove());
            if (x.kind === 'pictures') p.box.append(el('p', '', x.seen.scenes.map(([a, n], k) => `${k + 1}: ${a}, ${n}`).join('; ')));
            if (x.answer != null) p.box.append(el('p', 'answer', `Right setting: ${answerWords(x)}`)); }
          else p.box.append(...make[x.kind](x, i, live));
          if (x.tried.length) p.box.append(el('p', 'tried', `Wrong so far: ${x.tried.join('; ')}`));
        }
      }
      p.box.querySelectorAll('[data-live]').forEach((b) => { b.disabled = !live() || (b.dataset.hold && !b.dataset.ready); });
    });
  }

  /* ---- the book ---- */
  const cell = (art, text, cls = '') => { const c = el('div', `defusal-cell ${cls}`); if (art) c.append(typeof art === 'string' ? svg(art) : art); c.append(el('span', '', text)); return c; };
  const metalDot = (m) => `<svg viewBox="0 0 24 24" class="defusal-sign" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="${METAL[m][0]}" stroke="${METAL[m][1]}" stroke-width="2"/></svg>`;
  function pageBody(kind, p) {
    const out = [], r = p.rules, grid = (items, cls = '') => { const g = el('div', `defusal-cells ${cls}`); g.append(...items); return g; }, rule = (t, art) => { const x = el('p', 'rule'); if (art) x.append(svg(art)); x.append(el('span', '', t)); return x; };
    const intro = (t) => el('p', '', t);
    if (kind === 'dials' || kind === 'wheel') {
      out.push(intro(kind === 'dials' ? 'Each dial has a sign and is made of a metal. Find the sign:' : 'Find the sign in the middle of the wheel:'), grid(Object.entries(r.signs).map(([s, n]) => cell(sign(s), `${s} ${n}`))), intro('Then change that number by the metal:'));
      Object.keys(r.metals).forEach((m, k) => out.push(rule(p.lines[k + 1], metalDot(m))));
    } else if (kind === 'ribbons') {
      out.push(intro('The book’s order of colours. Leave out the ones that aren’t there.'), grid(r.order.map((c, k) => cell(`<svg viewBox="0 0 24 24" class="defusal-sign" aria-hidden="true"><path d="M6 2h12v20l-6-5-6 5z" fill="${INK[c]}" stroke="#0006"/></svg>`, `${k + 1}. ${c}`))), ...p.lines.slice(1).map((t) => rule(t)));
    } else if (kind === 'pictures') { out.push(intro(p.lines[0])); Object.keys(r).forEach((a, k) => out.push(rule(p.lines[k + 1], `<svg viewBox="0 0 100 100" class="defusal-sign big" aria-hidden="true">${ANIMAL[a]}</svg>`)));
    } else if (kind === 'levers') { out.push(intro(p.lines[0]), grid(['sun', 'moon', 'star', 'cloud'].map((s) => cell(sign(s), s)))); p.lines.slice(1).forEach((t) => out.push(rule(t)));
    } else if (kind === 'garden') { out.push(intro(p.lines[0])); Object.keys(r).forEach((a, k) => out.push(rule(p.lines[k + 1], stone(a))));
    } else { out.push(intro(p.lines[0])); Object.keys(r).forEach((s, k) => out.push(rule(p.lines[k + 1], sign(s))));
      out.push(grid(Object.keys(HEAD).map((h) => cell(`<svg viewBox="0 0 40 40" class="defusal-sign" aria-hidden="true"><g fill="${METAL.brass[0]}" stroke="${METAL.brass[1]}" stroke-width="2">${HEAD[h]}</g></svg>`, h))));
    }
    return out;
  }
  function drawBook(into) {
    const pages = d.view.pages, kinds = Object.keys(pages); if (!kinds.includes(page)) page = kinds[0];
    const key = JSON.stringify([kinds, page, pages[page].rules, !!d.view.end]); if (key === bookKey && into.querySelector('.defusal-book')) return; bookKey = key;
    const focused = into.contains(document.activeElement); const book = el('div', 'defusal-book'), tabs = el('div', 'defusal-tabs'), sheet = el('article'); tabs.setAttribute('role', 'tablist'); tabs.setAttribute('aria-label', 'Pages of the rule book');
    kinds.forEach((k, n) => { const t = button('defusal-tab', NAMES[k], () => { page = k; drawBook(into); }); t.setAttribute('role', 'tab'); t.setAttribute('aria-selected', String(k === page)); t.tabIndex = k === page ? 0 : -1;
      t.addEventListener('keydown', (e) => { const by = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key]; if (by) { e.preventDefault(); page = kinds[(n + by + kinds.length) % kinds.length]; drawBook(into); } }); tabs.append(t); });
    sheet.append(el('h3', '', NAMES[page]), ...pageBody(page, pages[page])); if (d.view.elsewhere?.length) sheet.append(el('p', 'foot', `In the other guide’s half: ${d.view.elsewhere.map((x) => x.toLowerCase()).join(', ')}.`));
    book.append(tabs, sheet); into.querySelector('.defusal-book')?.remove(); into.append(book); if (focused) tabs.querySelector('[aria-selected="true"]').focus();
  }

  /* ---- messages ---- */
  const list = el('ol', 'defusal-msgs'), quick = el('div', 'defusal-quick'), form = el('form', 'defusal-form'), input = el('textarea', 'input'), send = el('button', 'btn btn-primary', 'Send');
  list.setAttribute('aria-label', 'Messages'); list.setAttribute('aria-live', 'polite'); list.tabIndex = 0; input.maxLength = 240; input.rows = 2; input.setAttribute('aria-label', 'Message to the others'); form.append(input, send); talk.append(el('h3', '', 'Messages'), list, quick, form);
  const say = async (text) => { const t = text.trim(); if (!t) return false; return ctx.act({ type: 'tell', text: t }); };
  form.addEventListener('submit', async (e) => { e.preventDefault(); const t = input.value; if (!t.trim()) return; input.value = ''; if (!await say(t) && !input.value) input.value = t; });
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });
  let shown = '';
  function drawTalk() {
    const v = d.view, key = JSON.stringify([v.msgs.length, v.msgs.at(-1)]);
    if (key !== shown || !list.childElementCount) {
      const old = Number(list.dataset.n || 0); shown = key; list.dataset.n = v.msgs.length;
      list.replaceChildren(...v.msgs.map((m, k) => { const li = el('li', (m.seat === d.seat ? 'mine' : '') + (k >= old && old && !ctx.still ? ' new' : '')); li.style.setProperty('--seat', `var(--seat-${m.seat})`); li.append(el('b', '', ctx.name(m.seat) + (m.seat ? '' : ', operator')), el('span', '', m.text)); return li; }));
      if (!v.msgs.length) list.append(el('li', 'none', 'Nothing said yet.')); list.scrollTop = list.scrollHeight;
    }
    const may = d.seat != null && (v.free || []).includes(d.seat) && d.status === 'playing' && !v.end; form.hidden = quick.hidden = !(d.seat != null && !v.end); input.disabled = send.disabled = !may;
    input.placeholder = v.role === 'operator' ? 'Say what a lock looks like' : 'Say how to set it, or ask';
    const q = v.role === 'operator' ? ['Can you say that again?', 'Do you have that page?'] : ['Which lock is it?', 'Describe it once more, please.', 'Noted. Turn to the next picture.', 'That page is in the other half of the book.'].slice(0, v.guides > 1 ? 4 : 3);
    if (quick.dataset.for !== v.role) { quick.dataset.for = v.role; quick.replaceChildren(...q.map((t) => button('btn btn-sm', t, () => say(t)))); } quick.querySelectorAll('button').forEach((b) => { b.disabled = !may; });
  }

  function burst(kind) {
    party.replaceChildren(); if (ctx.still) return;
    for (let i = 0; i < (kind === 'calm' ? 18 : 70); i++) {
      const p = el('i', kind === 'calm' ? 'note' : ''), a = Math.random() * Math.PI * 2, far = 120 + Math.random() * 320; if (kind === 'calm') p.textContent = '♪';
      p.style.cssText = `--x:${Math.cos(a) * far}px;--y:${kind === 'calm' ? -120 - Math.random() * 180 : Math.sin(a) * far + 140}px;--r:${Math.random() * 720 - 360}deg;--c:${Object.values(INK)[i % 7]};animation-delay:${kind === 'calm' ? i * 70 : Math.random() * 120}ms`; party.append(p);
    }
    timers.push(setTimeout(() => party.replaceChildren(), 3200));
  }
  function line() {
    const v = d.view, names = d.seats.map((_, i) => i).filter((i) => i && i !== d.seat).map(ctx.name).join(' and ');
    if (v.end) return ''; if (v.role === 'watching') return `${ctx.name(0)} has the box, ${names} the rule book. ${d.peeks ? 'Choose above whose side you want to look at.' : 'They can only talk to each other.'}`;
    if (d.status !== 'playing') return '';
    if (v.role === 'operator') { if (!v.msgs.length) return `Describe a lock to ${names}. They have the rules, but can’t see the box.`; return v.awaited.includes(0) ? (v.msgs.at(-1).seat ? 'You have an answer. Set the lock, or ask again.' : 'Describe a lock, or set one.') : 'Your guide is looking it up. You can go on with another lock.'; }
    if (!v.msgs.length) return `${ctx.name(0)} sees the box. Wait for a description, or ask what’s there.`;
    return v.awaited.includes(d.seat) ? `Look it up in the book and tell ${ctx.name(0)} how to set it.` : `${ctx.name(0)} is busy with the box.`;
  }
  return {
    draw(next) {
      d = next; const v = d.view; root.dataset.role = v.role; root.classList.toggle('popped', !!v.end && v.end !== 'calm'); todo.textContent = line(); drawMarks(); drawTime();
      if (v.locks) drawLocks(); else body.querySelector('.defusal-locks')?.remove();
      if (v.pages) { body.querySelector('.defusal-shut')?.remove(); drawBook(body); } else { body.querySelector('.defusal-book')?.remove(); bookKey = ''; }
      if (!v.locks) panels = [];
      if (!v.locks && !v.pages) { if (!body.querySelector('.defusal-shut')) body.replaceChildren(svg('<svg viewBox="0 0 600 170" class="defusal-shut" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="3"><circle cx="150" cy="85" r="46"/><circle cx="150" cy="85" r="26"/><circle cx="300" cy="85" r="58"/><path d="M300 45v40l26 18" stroke-linecap="round"/><circle cx="450" cy="85" r="46"/><path d="M432 70q18-22 36 0t-18 44" stroke-linecap="round"/></g></svg>')); } else body.querySelector('.defusal-shut')?.remove();
      drawTalk();
      for (const n of d.news) { if (n.what === 'tell') ctx.sound('card'); else if (n.what === 'lock') ctx.sound('good'); else if (n.what === 'wrong') { ctx.sound('bad'); if (!ctx.still) { left.classList.remove('shake'); void left.offsetWidth; left.classList.add('shake'); } } else if (n.what === 'step' || n.what === 'turned') ctx.sound('place'); else if (n.what === 'pop') burst('pop'); else if (n.what === 'win') burst('calm'); }
    },
    tick(next) { d = { ...d, left: next.left, status: next.status }; drawTime(); },
    close() { timers.forEach((t) => { clearInterval(t); clearTimeout(t); }); },
  };
}
