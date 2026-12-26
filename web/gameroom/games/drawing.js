/* Wonky Lines: one sheet of paper, the pens, the guesses. A drawing is a list of commands (modules/gameroom/games/drawing.py);
 * `outline` has the same sums as `shape` there, so everybody and the sisters' eyes get the same picture. The paper is always white. */
const WIDE = 100, HIGH = 75;
const COLORS = { black: '#1d1d24', gray: '#8d929c', white: '#ffffff', red: '#dc3535', orange: '#f28a1e', yellow: '#f8d038', lime: '#93d154', green: '#2f9245',
  sky: '#86cdf3', blue: '#2c62cf', purple: '#8648bd', pink: '#f592bd', tan: '#ecc79c', brown: '#87532f' };
const LONGEST = 780, MOST = 300;                 // numbers in one stroke, commands in one drawing (a little under the server's limits)

/* ---- commands to pixels ---- */
function outline(cmd) {
  const { k, p } = cmd, pts = [];
  if (k === 'rect') return [[[p[0], p[1]], [p[0] + p[2], p[1]], [p[0] + p[2], p[1] + p[3]], [p[0], p[1] + p[3]]], true];
  if (k === 'circle' || k === 'ellipse') {
    const ry = k === 'ellipse' ? p[3] : p[2];
    for (let i = 0; i < 64; i++) pts.push([p[0] + p[2] * Math.cos(i * Math.PI / 32), p[1] + ry * Math.sin(i * Math.PI / 32)]);
    return [pts, true];
  }
  if (k === 'arc') {
    const a = p[3]; let b = p[4]; while (b <= a) b += 360; b = Math.min(b, a + 360);
    const n = Math.max(2, Math.ceil((b - a) / 6));
    for (let i = 0; i <= n; i++) { const t = (a + (b - a) * i / n) * Math.PI / 180; pts.push([p[0] + p[2] * Math.cos(t), p[1] - p[2] * Math.sin(t)]); }
    return [pts, false];
  }
  for (let i = 0; i + 1 < p.length; i += 2) pts.push([p[i], p[i + 1]]);
  if (k !== 'curve' || pts.length < 3) return [pts, k === 'poly'];
  const out = [], n = pts.length - 1;
  for (let i = 0; i < n; i++) {
    const a = pts[Math.max(0, i - 1)], b = pts[i], c = pts[i + 1], d = pts[Math.min(n, i + 2)];
    for (let j = 0; j < 10; j++) {
      const t = j / 10;
      out.push([0, 1].map((m) => .5 * (2 * b[m] + (c[m] - a[m]) * t + (2 * a[m] - 5 * b[m] + 4 * c[m] - d[m]) * t * t + (3 * b[m] - a[m] - 3 * c[m] + d[m]) * t ** 3)));
    }
  }
  return [[...out, pts[n]], false];
}
/** Draw one command, or its first `upto` points while it's still on its way. */
function paint(c, cmd, z, upto = Infinity) {
  let [pts, closed] = outline(cmd); const whole = upto >= pts.length;
  if (!whole) pts = pts.slice(0, Math.max(1, Math.floor(upto)));
  if (!pts.length) return;
  c.lineJoin = c.lineCap = 'round'; c.lineWidth = Math.max(1, cmd.w * z); c.strokeStyle = COLORS[cmd.c]; c.beginPath();
  pts.forEach(([x, y], i) => (i ? c.lineTo(x * z, y * z) : c.moveTo(x * z, y * z)));
  if (pts.length === 1) { c.beginPath(); c.arc(pts[0][0] * z, pts[0][1] * z, c.lineWidth / 2, 0, 7); c.fillStyle = COLORS[cmd.c]; c.fill(); return; }
  if (whole && cmd.f && pts.length > 2) { c.fillStyle = COLORS[cmd.f]; c.fill(); }
  if (whole && (closed || (cmd.f && cmd.k === 'stroke'))) c.closePath();
  c.stroke();
}
export function paintAll(canvas, cmds, width) {
  canvas.width = width; canvas.height = Math.round(width * HIGH / WIDE); const c = canvas.getContext('2d');
  c.fillStyle = '#fff'; c.fillRect(0, 0, canvas.width, canvas.height); for (const x of cmds) paint(c, x, width / WIDE);
}
const same = (a, b) => a === b || (a.k === b.k && a.c === b.c && a.f === b.f && a.w === b.w && a.p.length === b.p.length && a.p.every((x, i) => x === b.p[i]));
const grows = (a, b) => a.k === 'stroke' && b.k === 'stroke' && a.c === b.c && a.f === b.f && a.w === b.w && a.p.length < b.p.length && a.p.every((x, i) => x === b.p[i]);

/** The sheet. show(cmds, slowly): what's new appears stroke by stroke. */
function sheet(canvas) {
  const c = canvas.getContext('2d'), base = document.createElement('canvas'), b = base.getContext('2d');
  let cmds = [], done = 0, part = 0, inBase = 0, rate = 0, last = 0, frame = 0, extra = null, live = null, z = 1;
  const wipe = () => { b.fillStyle = '#fff'; b.fillRect(0, 0, base.width, base.height); inBase = 0; };
  function size() {
    const w = Math.round(canvas.getBoundingClientRect().width * Math.min(3, window.devicePixelRatio || 1)); if (!w || w === canvas.width) return;
    canvas.width = base.width = w; canvas.height = base.height = Math.round(w * HIGH / WIDE); z = w / WIDE; wipe(); draw();
  }
  function draw() {
    if (inBase > done) wipe();
    while (inBase < done) paint(b, cmds[inBase++], z);
    c.drawImage(base, 0, 0);
    if (part > 0 && cmds[done]) paint(c, cmds[done], z, part);
    if (live) paint(c, live, z);
    if (extra) extra(c, z);
  }
  function step(t) {
    let left = rate * Math.min(80, t - (last || t)); last = t; frame = 0;
    while (left > 0 && done < cmds.length) {
      const n = outline(cmds[done])[0].length, need = Math.max(6, n) - part;
      if (left < need) { part += left; left = 0; } else { left -= need; done++; part = 0; }
    }
    draw(); if (done < cmds.length) frame = requestAnimationFrame(step); else last = 0;
  }
  const watch = new ResizeObserver(size); watch.observe(canvas);
  return {
    show(next, slowly) {
      let k = 0; const most = Math.min(done, next.length); while (k < most && same(cmds[k], next[k])) k++;
      const was = k < done ? cmds[k] : null, now = next[k]; part = was && now && grows(was, now) ? was.p.length / 2 : k === done ? part : 0;
      if (k < inBase) wipe();
      done = k; cmds = next.slice(); size();
      if (!slowly || document.hidden) { done = cmds.length; part = 0; cancelAnimationFrame(frame); frame = 0; draw(); return; }
      let points = 0; for (let i = done; i < cmds.length; i++) points += Math.max(6, outline(cmds[i])[0].length);
      rate = (points - part) / Math.min(3200, 260 + (cmds.length - done) * 190); if (!frame && done < cmds.length) { last = 0; frame = requestAnimationFrame(step); } else if (!frame) draw();
    },
    /** what's under the pen right now, on top of the rest */
    live(cmd) { live = cmd; draw(); },
    over(fn) { extra = fn; draw(); }, draw, close() { cancelAnimationFrame(frame); watch.disconnect(); },
  };
}

/* ---- icons ---- */
const icon = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const ICON = {
  brush: icon('<path d="M4 20c4 0 5-1 5-3.4A2.6 2.6 0 0 0 4.6 15C3.8 17 5 18.500 4 20z"/><path d="M9 15 19 5"/>'), line: icon('<path d="M5 19 19 5"/>'),
  rect: icon('<rect x="4" y="6" width="16" height="12" rx="1"/>'), ellipse: icon('<ellipse cx="12" cy="12" rx="8.500" ry="6.500"/>'),
  eraser: icon('<path d="M8 19h12"/><path d="m5 14 8-8 6 6-7 7H9z"/>'), fill: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="6" width="16" height="12" rx="2" fill="currentColor" opacity=".55" stroke="currentColor" stroke-width="2"/></svg>',
  undo: icon('<path d="M9 7 4 12l5 5"/><path d="M4 12h10a6 6 0 0 1 6 6"/>'), clear: icon('<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>'), next: icon('<path d="M5 12h14M13 6l6 6-6 6"/>'),
};
const TOOLS = [['brush', 'Brush'], ['line', 'Straight line'], ['rect', 'Box'], ['ellipse', 'Oval'], ['eraser', 'Eraser']], SIZES = [[.7, 'Thin'], [1.5, 'Medium'], [3, 'Thick'], [6, 'Very thick']];

/** The sheet with pens: your strokes show at once and travel to the table in small pieces. */
function pad(ctx, canvas, paper) {
  const { el, svg } = ctx, pen = { tool: 'brush', color: 'black', w: 1.5, fill: false };
  let mine = [], server = [], queue = [], busy = false, now = null, on = false, key = null, at = null;
  const box = el('div', 'drawing-tools'), colors = el('div', 'drawing-colors'), tools = el('div', 'drawing-pens'), sizes = el('div', 'drawing-sizes'); box.append(colors, tools, sizes);
  colors.setAttribute('role', 'group'); colors.setAttribute('aria-label', 'Colors'); tools.setAttribute('role', 'group'); tools.setAttribute('aria-label', 'Tools'); sizes.setAttribute('role', 'group'); sizes.setAttribute('aria-label', 'Line width');
  const marks = [];
  const press = (label, inside, is, fn) => { const b = el('button', 'drawing-tool'); b.type = 'button'; b.title = label; b.setAttribute('aria-label', label); b.append(inside);
    b.addEventListener('click', () => { fn(); mark(); }); if (is) marks.push([b, is]); return b; };
  const mark = () => { for (const [b, is] of marks) b.setAttribute('aria-pressed', String(is())); box.style.setProperty('--pen', COLORS[pen.tool === 'eraser' ? 'white' : pen.color]); };
  for (const name of Object.keys(COLORS)) { const dot = el('span', 'drawing-dot'); dot.style.background = COLORS[name];
    colors.append(press(name[0].toUpperCase() + name.slice(1), dot, () => pen.tool !== 'eraser' && pen.color === name, () => { pen.color = name; if (pen.tool === 'eraser') pen.tool = 'brush'; })); }
  for (const [id, label] of TOOLS) tools.append(press(label, svg(ICON[id]), () => pen.tool === id, () => { pen.tool = id; }));
  tools.append(press('Fill shapes and closed strokes', svg(ICON.fill), () => pen.fill, () => { pen.fill = !pen.fill; }),
    press('Undo', svg(ICON.undo), null, () => { if (on && !now && mine.length) { mine.pop(); queue.push({ type: 'undo' }); paper.show(mine); flush(); } }),
    press('Clear the sheet', svg(ICON.clear), null, () => { if (on && !now && mine.length) { mine = []; queue.push({ type: 'clear' }); paper.show(mine); flush(); } }));
  for (const [w, label] of SIZES) { const dot = el('span', 'drawing-nib'); dot.style.width = dot.style.height = `${5 + w * 3}px`; sizes.append(press(label, dot, () => pen.w === w, () => { pen.w = w; })); }
  mark();

  async function flush() {
    if (busy || !queue.length) return;
    let action = null;
    if (queue[0].type) action = queue.shift();
    else {
      const cmds = []; let points = 0;
      while (queue.length && !queue[0].type && cmds.length < 20 && points < 900) {
        const q = queue[0], p = q.cmd.p.slice(q.sent);
        if (p.length) { cmds.push(q.sent ? { add: true, p } : { ...q.cmd, p }); q.sent += p.length; points += p.length; }
        if (q.open) break; queue.shift();
      }
      if (cmds.length) action = { type: 'draw', cmds };
    }
    if (!action) return;
    const k = key; busy = true; const ok = await ctx.act(action); busy = false;
    if (k !== key) return;
    if (!ok) { queue = []; now = null; mine = server.slice(); paper.live(null); paper.show(mine); } else if (queue.length) flush(); else settle();
  }
  function settle() { if (!busy && !queue.length && !now && on) { mine = server.slice(); paper.show(mine); } }
  const beat = setInterval(() => { if (now?.open) flush(); }, 220);

  const r1 = (x) => Math.round(x * 10) / 10, spot = (e) => { const r = canvas.getBoundingClientRect(); return [r1(Math.min(WIDE, Math.max(0, (e.clientX - r.left) / r.width * WIDE))), r1(Math.min(HIGH, Math.max(0, (e.clientY - r.top) / r.height * HIGH)))]; };
  function start([x, y]) {
    if (!on || now) return;
    if (mine.length >= MOST) { ctx.tell('The sheet is full. Undo something first.', true); return; }
    const rub = pen.tool === 'eraser', color = rub ? 'white' : pen.color, w = rub ? Math.max(3, pen.w * 1.8) : pen.w;
    if (pen.tool === 'brush' || rub) { const cmd = { k: 'stroke', p: [x, y], c: color, f: pen.fill && !rub ? color : null, w: r1(w) }; now = { cmd, sent: 0, open: true }; queue.push(now); paper.live(cmd); }
    else now = { from: [x, y], cmd: { k: pen.tool, p: [], c: pen.fill && pen.tool !== 'line' && pen.color !== 'black' ? 'black' : pen.color, f: pen.fill && pen.tool !== 'line' ? pen.color : null, w } };
  }
  function move([x, y]) {
    if (!now) return;
    const p = now.cmd.p;
    if (now.from) {
      const [a, b] = now.from; now.cmd.p = now.cmd.k === 'line' ? [a, b, x, y] : now.cmd.k === 'rect' ? [Math.min(a, x), Math.min(b, y), Math.abs(x - a), Math.abs(y - b)].map(r1) : [(a + x) / 2, (b + y) / 2, Math.abs(x - a) / 2, Math.abs(y - b) / 2].map(r1);
      paper.live(now.cmd); return;
    }
    if (Math.hypot(x - p[p.length - 2], y - p[p.length - 1]) < .5) return;
    p.push(x, y); paper.live(now.cmd);
    if (p.length >= LONGEST) { const keep = { ...now.cmd, p: [x, y] }; now.open = false; mine.push(now.cmd); now = { cmd: keep, sent: 0, open: true }; queue.push(now); paper.show(mine); paper.live(keep); }
  }
  function stop() {
    if (!now) return; const n = now; now = null;
    if (n.from) {
      const p = n.cmd.p, big = p.length && (n.cmd.k === 'line' ? Math.hypot(p[2] - p[0], p[3] - p[1]) : Math.max(p[2], p[3])) > .8;
      if (big) { if (n.cmd.k !== 'line') { p[2] = Math.max(.2, p[2]); p[3] = Math.max(.2, p[3]); } mine.push(n.cmd); queue.push({ cmd: n.cmd, sent: 0 }); }
    } else { n.open = false; mine.push(n.cmd); }
    paper.live(null); paper.show(mine); flush();
  }
  canvas.addEventListener('pointerdown', (e) => { if (!on || e.button > 0 || (now && e.pointerId !== at)) return; e.preventDefault(); canvas.focus({ preventScroll: true }); at = e.pointerId; try { canvas.setPointerCapture(at); } catch { /* fine */ } keys = null; paper.over(null); start(spot(e)); });
  canvas.addEventListener('pointermove', (e) => { if (!now || e.pointerId !== at) return; for (const x of e.getCoalescedEvents?.().length ? e.getCoalescedEvents() : [e]) move(spot(x)); });
  for (const n of ['pointerup', 'pointercancel']) canvas.addEventListener(n, (e) => { if (e.pointerId === at) { if (n === 'pointerup') move(spot(e)); at = null; stop(); } });
  /* with the keyboard: the arrows move the pen, space puts it down and lifts it */
  let keys = null;
  const cross = (c, z) => { if (!keys) return; c.save(); c.lineWidth = Math.max(1.5, z * .35); c.strokeStyle = now ? '#dc3535' : '#1d1d24'; c.beginPath(); const [x, y] = keys.map((v) => v * z), r = 2.4 * z; c.arc(x, y, r * .55, 0, 7); c.moveTo(x - r, y); c.lineTo(x + r, y); c.moveTo(x, y - r); c.lineTo(x, y + r); c.stroke(); c.restore(); };
  canvas.addEventListener('keydown', (e) => {
    if (!on || e.ctrlKey || e.metaKey || e.altKey) return;
    const s = e.shiftKey ? 5 : 1, by = { ArrowLeft: [-s, 0], ArrowRight: [s, 0], ArrowUp: [0, -s], ArrowDown: [0, s] }[e.key];
    if (!by && e.key !== ' ' && e.key !== 'Enter') return; e.preventDefault(); keys ||= [WIDE / 2, HIGH / 2]; paper.over(cross);
    if (by) { keys = [Math.min(WIDE, Math.max(0, keys[0] + by[0])), Math.min(HIGH, Math.max(0, keys[1] + by[1]))]; move(keys); } else if (now) stop(); else start(keys);
    paper.draw();
  });
  canvas.addEventListener('blur', () => { if (keys) { stop(); keys = null; paper.over(null); } });
  const undoKey = (e) => { if (on && (e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'z' && !e.target.closest?.('input, textarea')) { e.preventDefault(); tools.children[6].click(); } };
  document.addEventListener('keydown', undoKey);
  return {
    box,
    /** which: a name for this one drawing, so that a new one starts clean */
    set(active, which, drawing) {
      server = drawing; if (which !== key || active !== on) { key = which; queue = []; now = null; mine = drawing.slice(); keys = null; paper.live(null); paper.over(null); }
      on = active; box.hidden = !on; canvas.classList.toggle('pen', on); if (on) canvas.tabIndex = 0; else canvas.removeAttribute('tabindex');
      if (on) { settle(); }
    },
    async sent() { for (let i = 0; i < 60 && (busy || queue.length); i++) { flush(); await new Promise((r) => setTimeout(r, 50)); } },
    get empty() { return !mine.length; },
    close() { clearInterval(beat); document.removeEventListener('keydown', undoKey); },
  };
}

/* ---- the table's part ---- */
export default function (box, ctx) {
  const { el, svg, button } = ctx, all = el('div', 'drawing-all');
  const todo = el('p', 'gr-todo drawing-todo'), info = el('div', 'drawing-info'), where = el('span', 'drawing-where'), letters = el('div', 'drawing-letters'), clock = el('div', 'drawing-clock'), bar = el('i'), secs = el('b');
  clock.append(bar, secs); clock.setAttribute('role', 'timer'); info.append(where, letters, clock);
  const stage = el('div', 'drawing-stage'), frame = el('div', 'drawing-frame'), canvas = el('canvas', 'drawing-canvas'), cover = el('div', 'drawing-cover'); frame.append(canvas, cover); stage.append(frame);
  canvas.setAttribute('role', 'img'); const paper = sheet(canvas), pens = pad(ctx, canvas, paper); stage.append(pens.box);
  const side = el('div', 'drawing-side'), form = el('form', 'drawing-form'), input = el('input', 'input'), send = el('button', 'btn btn-primary', 'Guess'), under = el('div', 'drawing-under'), stream = el('ol', 'drawing-stream'), score = el('ol', 'drawing-score');
  input.autocomplete = 'off'; input.spellcheck = false; input.enterKeyHint = 'send'; form.append(input, send); stream.setAttribute('aria-live', 'polite'); stream.setAttribute('aria-label', 'Guesses'); score.setAttribute('aria-label', 'Points');
  const end = el('div', 'drawing-end'), body = el('div', 'drawing-body'); body.append(stage, side); side.append(form, under, stream, score); all.append(todo, info, body, end); box.append(all);
  const giveUp = button('btn btn-sm btn-ghost', 'I give up on this one', () => ctx.act({ type: 'give_up' })), handIn = button('btn btn-primary', 'Hand it in', async () => { handIn.disabled = true; await pens.sent(); await ctx.act({ type: 'done' }); handIn.disabled = false; });
  let d = null, was = '', first = true, saidFor = '';

  form.addEventListener('submit', async (e) => {
    e.preventDefault(); const text = input.value.trim(); if (!text || !d) return;
    input.value = ''; const chain = d.view.mode === 'telephone'; const ok = await ctx.act(chain ? { type: 'write', text } : { type: 'guess', text });
    if (!ok && !input.value) { input.value = text; input.select(); }
  });
  const put = (node, ...kids) => node.replaceChildren(...kids.filter(Boolean));
  const join = (names) => (names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`);

  function time() {
    const v = d.view, left = d.left(), on = left != null && d.status !== 'over' && (v.mode === 'telephone' || v.phase === 'choose' || v.phase === 'reveal' || v.running);
    clock.hidden = !on; if (!on) return;
    const s = Math.ceil(left + (v.more || 0)), most = v.mode === 'telephone' ? (v.kind === 'picture' ? v.time + 30 : 60) : v.phase === 'draw' ? v.time : v.phase === 'choose' ? 25 : 9;
    secs.textContent = `${s} s`; bar.style.transform = `scaleX(${Math.min(1, s / most)})`; clock.classList.toggle('low', s <= 10 && v.phase !== 'reveal');
  }
  function pattern(v) {
    const kids = [];
    if (v.category) kids.push(el('span', 'drawing-kind', v.category));
    if (v.pattern && !v.word) {
      const row = el('span', 'drawing-tiles'); row.setAttribute('role', 'img'); row.setAttribute('aria-label', `Letters: ${v.pattern.split('').map((c) => (c === '_' ? 'blank' : c === ' ' ? 'space' : c)).join(' ')}`);
      for (const w of v.pattern.split(' ')) { const g = el('span', 'drawing-word'); for (const c of w) g.append(el('span', c === '_' ? 'blank' : 'known', c === '_' ? '' : c)); row.append(g); }
      const n = v.pattern.split(' ').map((w) => w.replace(/-/g, '').length); kids.push(row, el('span', 'drawing-count', n.join(' + ')));
    }
    put(letters, ...kids);
  }
  function points(v) {
    const pair = v.score.length === 2;
    const order = v.score.map((s, i) => i).sort((a, b) => v.score[b] - v.score[a] || a - b);
    put(score, ...(pair ? [(() => { const li = el('li', 'pair'); li.append(ctx.face(0, 24), ctx.face(1, 24), el('span', '', 'Together'), el('b', '', String(v.score[0]))); return li; })()]
      : order.map((i) => { const li = el('li', i === v.drawer ? 'draws' : ''); li.style.setProperty('--seat', `var(--seat-${i})`); const got = v.solved.find((x) => x.seat === i);
        li.append(ctx.face(i, 24), el('span', '', ctx.name(i)), el('small', '', v.phase === 'over' ? '' : i === v.drawer ? 'draws' : got ? `got it, ${got.points}` : v.gave.includes(i) ? 'gave up' : ''), el('b', '', String(v.score[i]))); return li; })));
  }
  function guesses(v) {
    const low = stream.scrollHeight - stream.scrollTop - stream.clientHeight < 40;
    const rows = v.guesses.map((g) => { const li = el('li'); li.style.setProperty('--seat', `var(--seat-${g.seat})`); li.append(el('b', '', ctx.name(g.seat)), el('span', '', g.text)); if (g.seat === d.seat && v.close.includes(g.text)) { li.classList.add('close'); li.append(el('small', '', 'very close')); } return li; });
    for (const x of v.solved) { const li = el('li', 'right'); li.style.setProperty('--seat', `var(--seat-${x.seat})`); li.append(el('b', '', ctx.name(x.seat)), el('span', '', `got it, ${x.points} points`)); rows.push(li); }
    put(stream, ...rows); if (low) stream.scrollTop = stream.scrollHeight;
  }
  async function save(cmds, name, b) {
    const c = document.createElement('canvas'); paintAll(c, cmds, 1600); const blob = await new Promise((r) => c.toBlob(r, 'image/png')); if (!blob) return;
    const a = el('a'); a.href = URL.createObjectURL(blob); a.download = `${name.replace(/[^\p{L}\p{N} '-]+/gu, '').slice(0, 60).trim() || 'drawing'}.png`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); b.textContent = 'Saved';
  }
  function picture(cmds, name, wide = 640) {
    const f = el('div', 'drawing-print'), c = el('canvas'); c.setAttribute('role', 'img'); c.setAttribute('aria-label', cmds.length ? `The drawing: ${name}` : 'An empty sheet'); paintAll(c, cmds, wide);
    f.append(c); if (cmds.length) f.append(button('btn btn-sm drawing-save', 'Save as PNG', (e) => save(cmds, name, e.currentTarget))); return f;
  }

  function guess(v) {
    const me = d.seat, draws = me === v.drawer && me != null, may = d.can || d.free, got = v.solved.some((x) => x.seat === me), gave = v.gave.includes(me), key = `${v.round} ${v.phase}`, who = ctx.name(v.drawer);
    const guesser = v.phase === 'draw' && me != null && !draws && !got && !gave;
    where.textContent = `Drawing ${v.round} of ${v.total}`; pattern(v);
    /* one line: what to do now */
    const word = (t) => el('mark', 'drawing-secret', t);
    if (v.phase === 'choose') put(todo, document.createTextNode(draws ? 'Your turn to draw. Pick a word.' : `${who} picks a word to draw.`));
    else if (v.phase === 'reveal') put(todo, document.createTextNode('The word was '), word(v.word));
    else if (draws) put(todo, document.createTextNode(v.done ? 'You’re done drawing: ' : 'Draw: '), word(v.word), document.createTextNode(v.done ? '' : v.running ? ' No letters or numbers.' : ' The clock starts with your first stroke.'));
    else if (got) put(todo, document.createTextNode('You’ve got it: '), word(v.word));
    else if (gave) put(todo, document.createTextNode('You gave up on this one. Wait for the next word.'));
    else put(todo, document.createTextNode(me == null ? `${who} is drawing.` : v.started ? `What is ${who} drawing? Write your guess.` : `${who} is about to draw.`));
    canvas.setAttribute('aria-label', draws ? 'Your sheet. Arrow keys move the pen, space puts it down and lifts it.' : `${who}’s drawing`);

    const active = draws && v.phase === 'draw' && !v.done && may; pens.set(active, String(v.round), v.drawing);
    if (!active) paper.show(v.phase === 'choose' ? [] : v.drawing, !ctx.still && !first && !draws);
    /* over the paper: the choice, who we're waiting for, the word at the end */
    if (key + draws + may !== was) {
      was = key + draws + may; const kids = []; cover.className = 'drawing-cover';
      if (v.phase === 'choose' && draws && v.offers) {
        const row = el('div', 'drawing-offers');
        v.offers.forEach((o, i) => { const b = button('drawing-offer', '', () => ctx.act({ type: 'choose', word: i })); b.disabled = !may; b.append(el('b', '', o.word), el('small', '', o.category), el('small', '', `${['Easy', 'Medium', 'Hard'][o.level]}${o.bonus ? `, ${o.bonus} extra points` : ''}`)); row.append(b); });
        kids.push(row); if (may) setTimeout(() => { if (!box.contains(document.activeElement)) row.firstElementChild.focus({ preventScroll: true }); if (innerWidth < 760) all.scrollIntoView({ block: 'start', behavior: ctx.still ? 'auto' : 'smooth' }); }, 60);
      } else if (v.phase === 'choose') { const w = el('div', 'drawing-wait'); w.append(ctx.face(v.drawer, 72), el('p', '', `${who} is thinking about it`)); kids.push(w); }
      else if (v.phase === 'reveal') {
        cover.classList.add('low'); const card = el('div', 'drawing-reveal'), list = el('p'); card.append(el('b', '', v.word));
        const n = v.score.length - 1;
        list.textContent = v.solved.length ? `${n === 1 || v.solved.length < n ? join(v.solved.map((x) => ctx.name(x.seat))) : 'Everybody'} got it. ${n === 1 ? `${v.drawer_points} points for the two of you.` : `${v.drawer_points} points for ${who}.`}` : 'Nobody got it.';
        card.append(list); if (d.free && me != null) card.append(button('btn btn-sm', 'Go on', () => ctx.act({ type: 'next' }))); kids.push(card);
      }
      put(cover, ...kids); cover.hidden = !kids.length;
    }
    form.hidden = me == null || draws || v.phase !== 'draw'; input.disabled = send.disabled = !(guesser && may && v.started); input.maxLength = 40; input.placeholder = got ? 'You’ve got it' : v.started ? 'Your guess' : 'Wait for the first stroke'; input.setAttribute('aria-label', 'Your guess'); send.textContent = 'Guess';
    if (guesser && v.started && may && saidFor !== String(v.round)) { saidFor = String(v.round); input.value = ''; if (!box.closest('.gr-table')?.querySelector('.gr-say input:focus') && matchMedia('(pointer: fine)').matches) input.focus({ preventScroll: true }); }
    put(under, guesser && v.started && may ? giveUp : null); under.hidden = !under.childElementCount;
    guesses(v); points(v);
  }

  function gallery(v) {
    if (was === 'gallery') return; was = 'gallery';
    const grid = el('div', 'drawing-gallery');
    for (const x of v.past) {
      const card = el('figure', 'drawing-card'), cap = el('figcaption'); card.style.setProperty('--seat', `var(--seat-${x.by})`);
      const names = x.solved.map((y) => `${ctx.name(y.seat)} after ${Math.round(y.secs)} s`);
      cap.append(el('b', '', x.word), el('span', '', `Drawn by ${ctx.name(x.by)}`), el('span', 'dim', names.length ? `Guessed by ${join(names)}` : 'Nobody guessed it')); card.append(picture(x.cmds, x.word), cap); grid.append(card);
    }
    points(v); score.classList.add('final'); put(end, score, el('h3', '', 'All drawings of this match'), grid);
  }

  function chain(v) {
    const key = `${v.lap} ${v.step} ${v.task ? 1 : 0}`, t = v.task, may = d.can || d.free, draws = !!t && t.given != null, tell = !!t && t.picture != null;
    where.textContent = `Step ${v.step} of ${v.steps}${v.laps > 1 ? `, round ${v.lap} of ${v.laps}` : ''}`; put(letters);
    if (!t) put(todo, document.createTextNode(d.seat == null ? (v.kind === 'picture' ? 'Everybody is drawing the sentence they got.' : v.step === 1 ? 'Everybody is writing a sentence.' : 'Everybody is saying what they see.') : 'You’re done with this step. The others are still busy.'));
    else if (draws) put(todo, document.createTextNode('Draw this: '), el('mark', 'drawing-secret', t.given));
    else put(todo, document.createTextNode(tell ? 'What does this drawing show? Write one sentence.' : 'Write a short sentence for the next player to draw.'));
    stage.hidden = !draws && !tell; body.classList.toggle('one', stage.hidden); cover.hidden = true;
    canvas.setAttribute('aria-label', draws ? 'Your sheet. Arrow keys move the pen, space puts it down and lifts it.' : 'The drawing you describe');
    pens.set(draws && may, key, v.drawing); if (!(draws && may)) paper.show(tell ? t.picture : v.drawing, false);
    form.hidden = !t || draws; input.disabled = send.disabled = !may; input.maxLength = 90; input.placeholder = tell ? 'What you see' : 'Who does what, and where?'; input.setAttribute('aria-label', tell ? 'What the drawing shows' : 'Your sentence'); send.textContent = 'Done';
    if (key !== was) { was = key; input.value = ''; if (t && !draws && !first && matchMedia('(pointer: fine)').matches) input.focus({ preventScroll: true }); }
    put(under, draws && may ? handIn : null); under.hidden = !under.childElementCount;
    put(stream); stream.hidden = true;
    put(score, ...d.seats.map((s, i) => { const li = el('li', v.in.includes(i) ? 'ready' : ''); li.style.setProperty('--seat', `var(--seat-${i})`); li.append(ctx.face(i, 24), el('span', '', ctx.name(i)), el('small', '', v.in.includes(i) ? 'done' : v.kind === 'picture' ? 'drawing' : 'writing')); return li; }));
  }
  function chains(v) {
    if (was === 'chains') return; was = 'chains';
    put(end, ...v.chains.map((c, i) => {
      const sec = el('section', 'drawing-chain'), row = el('ol'); sec.append(el('h3', '', `Chain ${i + 1}`), el('p', 'dim', c.kept ? 'Something of the first sentence made it to the end.' : 'Nothing of the first sentence was left at the end.'), row);
      c.steps.forEach((s, k) => {
        const li = el('li'); if (s.seat != null) li.style.setProperty('--seat', `var(--seat-${s.seat})`);
        if (s.kind === 'words') { const q = el('blockquote', '', s.text); li.append(q, el('span', 'dim', s.seat == null ? 'dealt by the game' : `${k ? 'seen' : 'written'} by ${ctx.name(s.seat)}`)); } else li.append(picture(s.cmds, `Chain ${i + 1} by ${ctx.name(s.seat)}`, 480), el('span', 'dim', `drawn by ${ctx.name(s.seat)}`));
        row.append(li);
      }); return sec;
    }));
  }

  return {
    draw(next) {
      d = next; const v = d.view, over = d.over || v.phase === 'over'; all.classList.toggle('over', over); info.hidden = body.hidden = over; end.hidden = !over;
      if (over) { pens.set(false, 'over', []); put(todo, document.createTextNode(v.mode === 'telephone' ? 'Here’s what became of the sentences.' : v.score.length === 2 ? `You made ${v.score[0]} points together.` : 'That was the last drawing.')); (v.mode === 'telephone' ? chains : gallery)(v); }
      else { (v.mode === 'telephone' ? chain : guess)(v); time(); }
      const heard = new Set(d.news.map((n) => n.what)); for (const [what, s] of [['right', 'good'], ['close', 'card'], ['letter', 'tick'], ['step', 'card'], ['guess', 'place']]) if (heard.has(what)) { ctx.sound(s); break; }
      first = false;
    },
    tick(next) { d = next; if (!d.over && d.view.phase !== 'over') time(); },
    close() { pens.close(); paper.close(); },
  };
}
