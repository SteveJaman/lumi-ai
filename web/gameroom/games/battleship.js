/* Battleship: two seas. First you lay out your fleet (drag, tap or keyboard), then you aim at theirs. With a mouse a click fires;
 * with a finger you aim first and press Fire, because ten columns on a phone are narrow. Cells are named like "B7" everywhere. */
const NS = 'http://www.w3.org/2000/svg';
const spot = (cell) => [cell.charCodeAt(0) - 65, Number(cell.slice(1)) - 1];
const name = (r, c) => String.fromCharCode(65 + r) + (c + 1);
const list = (a) => (a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} and ${a[a.length - 1]}`);
const cap = (s) => s[0].toUpperCase() + s.slice(1);

/* The ships from above, bow to the right, one unit per cell. */
const hull = (n, w = .36, bow = .8) => `M.12 ${.5 - w * .8}Q.12 ${.5 - w} .3 ${.5 - w}H${n - bow}Q${n - .3} ${.5 - w * .85} ${n - .08} .5Q${n - .3} ${.5 + w * .85} ${n - bow} ${.5 + w}H.3Q.12 ${.5 + w} .12 ${.5 + w * .8}Z`;
const gun = (x, dir = 1, r = .13) => `<path class="bs-line" d="M${x} .46h${dir * .36}M${x} .54h${dir * .36}"/><circle class="bs-part" cx="${x}" cy=".5" r="${r}"/>`;
const SHIPS = {
  carrier: `<path class="bs-hull" d="M.12 .2Q.12 .12 .22 .12H4.2L4.9 .34V.66L4.2 .86H.22Q.12 .86 .12 .78Z"/><path class="bs-line dash" d="M.4 .62H4.5"/><path class="bs-line" d="M.9 .86L3 .4"/><rect class="bs-part" x="2.7" y=".16" width=".8" height=".2" rx=".05"/><circle class="bs-part" cx="3.75" cy=".26" r=".07"/><path class="bs-deck" d="M.5 .34l.3-.1v.2zM1.1 .34l.3-.1v.2z"/>`,
  battleship: `<path class="bs-hull" d="${hull(4, .37, 1.1)}"/>${gun(.62, -1)}${gun(2.62)}${gun(3.02, 1, .11)}<rect class="bs-part" x="1.15" y=".3" width="1.05" height=".4" rx=".1"/><circle class="bs-deck" cx="1.45" cy=".5" r=".11"/><circle class="bs-deck" cx="1.88" cy=".5" r=".09"/>`,
  cruiser: `<path class="bs-hull" d="${hull(3, .31, 1)}"/>${gun(2.1)}<rect class="bs-part" x=".95" y=".33" width=".72" height=".34" rx=".09"/><circle class="bs-deck" cx="1.3" cy=".5" r=".1"/><circle class="bs-line" cx=".5" cy=".5" r=".15"/>`,
  submarine: `<path class="bs-hull" d="M.12 .5Q.2 .27 .7 .25H2.3Q2.86 .28 2.9 .5Q2.86 .72 2.3 .75H.7Q.2 .73 .12 .5Z"/><path class="bs-part" d="M1.2 .5Q1.2 .37 1.45 .37H1.75Q2 .4 2 .5Q2 .6 1.75 .63H1.45Q1.2 .63 1.2 .5Z"/><circle class="bs-deck" cx="1.72" cy=".5" r=".06"/><path class="bs-line" d="M.3 .3V.7M2.35 .4v.2"/>`,
  destroyer: `<path class="bs-hull" d="${hull(2, .26, .8)}"/>${gun(1.28, 1, .1)}<rect class="bs-part" x=".6" y=".36" width=".42" height=".28" rx=".07"/>`,
};

export default function (box, ctx) {
  const { el, svg, button } = ctx;
  const todo = el('p', 'gr-todo'), felt = el('div', 'gr-felt battleship-felt'), bar = el('div', 'battleship-bar'), hear = el('p', 'battleship-hear'); hear.setAttribute('aria-live', 'polite');
  box.append(todo, bar, felt, hear);
  let d = null, seas = [], picked = [], draft = {}, chosen = null, recent = null, way = 'across', drag = null, barKey = '', finger = matchMedia('(pointer: coarse)').matches, sending = false, timers = [];
  const size = () => d.view.size, fleet = () => d.view.fleet, len = (n) => fleet().find((f) => f.name === n).size;
  const placing = () => d.view.phase === 'place' && d.seat != null && !d.view.placed[d.seat] && d.status !== 'stopped';

  /* ---- a sea ---- */
  function makeSea(owner, kind) {
    const n = size(), wrap = el('section', `battleship-sea ${kind}`), head = el('h3', 'battleship-name'), grid = el('div', 'battleship-grid'), water = el('div', 'battleship-water');
    grid.style.setProperty('--n', n);
    const top = el('div', 'battleship-cols'), left = el('div', 'battleship-rows');
    for (let i = 0; i < n; i++) { top.append(el('span', '', i + 1)); left.append(el('span', '', String.fromCharCode(65 + i))); }
    top.setAttribute('aria-hidden', 'true'); left.setAttribute('aria-hidden', 'true'); water.setAttribute('role', 'group');
    const pic = document.createElementNS(NS, 'svg'); pic.setAttribute('viewBox', `0 0 ${n} ${n}`); pic.setAttribute('aria-hidden', 'true');
    const layers = Object.fromEntries(['ships', 'ghost', 'marks'].map((x) => { const g = document.createElementNS(NS, 'g'); g.setAttribute('class', `bs-${x}`); pic.append(g); return [x, g]; }));
    const cells = {}, sea = { owner, kind, wrap, head, water, layers, cells, status: el('ul', 'battleship-fleet'), seen: -1, focus: 'A1' };
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) {
      const id = name(r, c), b = el('button', 'battleship-cell'); b.type = 'button'; b.dataset.at = id; b.tabIndex = -1; cells[id] = b; water.append(b);
      b.addEventListener('click', (e) => { if (!drag?.moved) clickCell(sea, id, e); });
      b.addEventListener('focus', () => { cells[sea.focus].tabIndex = -1; sea.focus = id; b.tabIndex = 0; if (kind === 'mine') ghostAt(sea, id); });
      b.addEventListener('pointerenter', (e) => { if (kind === 'mine' && e.pointerType === 'mouse' && !drag) ghostAt(sea, id); });
    }
    cells.A1.tabIndex = 0;
    water.addEventListener('keydown', (e) => {
      const step = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] }[e.key];
      if (step) { e.preventDefault(); const [r, c] = spot(sea.focus); cells[name((r + step[0] + n) % n, (c + step[1] + n) % n)].focus(); } else if (e.key.toLowerCase() === 'r' && placing()) { e.preventDefault(); turn(); }
    });
    water.addEventListener('pointerleave', () => { if (!drag) layers.ghost.replaceChildren(); });
    water.addEventListener('pointerdown', (e) => { finger = e.pointerType !== 'mouse'; if (!placing() || kind !== 'mine') return; const at = e.target.dataset?.at, ship = at && shipAt(at); if (ship) startDrag(e, ship, at); });
    water.append(pic); grid.append(el('span'), top, left, water); wrap.append(head, grid, sea.status); sea.grid = grid;
    return sea;
  }
  function shipPic(ship, at, dir, cls = '') {
    const [r, c] = spot(at), g = document.createElementNS(NS, 'g'); g.setAttribute('class', `bs-ship ${cls}`);
    g.setAttribute('transform', dir === 'down' ? `translate(${c + 1} ${r}) rotate(90)` : `translate(${c} ${r})`); g.innerHTML = SHIPS[ship]; return g;      // our own drawing, never text from anybody
  }
  const wayOf = (cells) => (cells.length > 1 && cells[0][0] !== cells[1][0] ? 'down' : 'across');
  function mark(at, hit, sunk, cls, delay) {
    const [r, c] = spot(at), g = document.createElementNS(NS, 'g'); g.setAttribute('transform', `translate(${c + .5} ${r + .5})`);
    const inner = document.createElementNS(NS, 'g'); inner.setAttribute('class', `bs-mark ${hit ? 'hit' : 'miss'} ${sunk ? 'sunk' : ''} ${cls}`); inner.style.setProperty('--d', `${delay}ms`);
    inner.innerHTML = hit ? '<path class="bs-flame" d="M0-.4L.1-.17.31-.27.22-.05.42.05.2.13.22.35.02.21-.18.37-.17.14-.4.08-.21-.04-.3-.26-.09-.17Z"/><path class="bs-x" d="M-.13-.13L.13.13M.13-.13L-.13.13"/>'
      : '<circle class="bs-ring" r=".24"/><circle class="bs-dot" r=".09"/>';
    if (cls.includes('fresh')) inner.innerHTML += '<circle class="bs-wave" r=".3"/><circle class="bs-shell" r=".16"/>';
    if (cls.includes('last')) inner.innerHTML += '<rect class="bs-last" x="-.46" y="-.46" width=".92" height=".92" rx=".14"/>';
    g.append(inner); return g;
  }

  function drawSea(s) {
    const v = d.view, o = s.owner, shots = v.shots[1 - o], known = v.ships[o] || v.sunk[o], sunk = new Set(v.sunk[o].flatMap((x) => x.cells)), hits = new Set(shots.filter((x) => x.hit).map((x) => x.at)), all = new Map(shots.map((x) => [x.at, x.hit]));
    const mine = o === d.seat, laying = s.kind === 'mine' && placing(), aim = s.kind === 'target' && d.can && v.phase === 'fire';
    const last = v.last && v.last.seat === 1 - o ? new Set(v.last.at) : new Set(), first = s.seen;
    if (laying) drawDraft(s);
    else {
      s.layers.ghost.replaceChildren(); const key = known.map((x) => x.name + x.cells.every((c) => hits.has(c))).join() + d.over;
      if (s.key !== key) { const fresh = s.key != null && !ctx.still && !d.over; s.layers.ships.replaceChildren(...known.map((x) => { const down = x.cells.every((c) => hits.has(c)); return shipPic(x.name, x.cells[0], wayOf(x.cells), (down ? 'down' : '') + (fresh && down ? ' fresh' : '')); })); s.key = key; }
    }
    if (first !== shots.length || s.marksOver !== d.over || s.lastKey !== [...last].join()) {
      s.layers.marks.replaceChildren(...shots.map((x, i) => mark(x.at, x.hit, sunk.has(x.at), (first >= 0 && i >= first && !ctx.still ? 'fresh ' : '') + (last.has(x.at) ? 'last' : ''), Math.max(0, i - first) * 190)));
      s.seen = shots.length; s.marksOver = d.over; s.lastKey = [...last].join();
    }
    const who = mine ? 'Your sea' : `${ctx.name(o)}’s sea`; if (s.head.textContent !== who) s.head.textContent = who; s.head.style.setProperty('--seat', `var(--seat-${o})`); s.water.setAttribute('aria-label', who);
    s.wrap.classList.toggle('aim', aim); s.wrap.classList.toggle('laying', laying);
    for (const [id, b] of Object.entries(s.cells)) {
      const shot = all.get(id), ship = laying ? shipAt(id) : known.find((x) => x.cells.includes(id))?.name;
      const text = `${id}: ${shot == null ? (ship || (mine || d.over ? 'water' : 'not shot at')) : (shot ? 'hit' : 'miss') + (sunk.has(id) ? `, sunk ${ship}` : ship ? `, ${ship}` : '')}${picked.includes(id) && aim ? ', aimed at' : ''}`;
      if (b.getAttribute('aria-label') !== text) b.setAttribute('aria-label', text);
      b.disabled = !(laying || (aim && shot == null)); b.classList.toggle('picked', aim && picked.includes(id));
    }
    if ((laying || aim) && s.cells[s.focus].disabled) { const f = Object.keys(s.cells).find((id) => !s.cells[id].disabled); if (f) { s.cells[s.focus].tabIndex = -1; s.focus = f; s.cells[f].tabIndex = 0; } }
    const gone = v.sunk[o].map((x) => x.name), stat = fleet().map((f) => { const k = v.ships[o]?.find((x) => x.name === f.name)?.cells.filter((c) => hits.has(c)).length; return [f.name, f.size, gone.includes(f.name), k || 0]; }), sk = JSON.stringify(stat);
    s.status.hidden = v.phase === 'place';
    if (s.statKey !== sk) {
      s.statKey = sk; s.status.setAttribute('aria-label', `${who}: ships`);
      s.status.replaceChildren(...stat.map(([n, k, down, h]) => { const li = el('li', down ? 'sunk' : ''), pips = el('span', 'battleship-pips'); for (let i = 0; i < k; i++) pips.append(el('i', down || i < h ? 'hit' : '')); li.append(el('span', '', cap(n)), pips, el('small', '', down ? 'sunk' : h ? `hit ${h} of ${k}` : 'afloat')); return li; }));
    }
  }

  /* ---- laying out the fleet ---- */
  const cellsOf = (ship, p) => { const [r, c] = spot(p.at); return Array.from({ length: len(ship) }, (_, i) => (p.way === 'across' ? name(r, c + i) : name(r + i, c))); };
  const inside = (ship, at, dir) => { const [r, c] = spot(at), n = size() - len(ship); return name(Math.min(Math.max(r, 0), dir === 'down' ? n : size() - 1), Math.min(Math.max(c, 0), dir === 'across' ? n : size() - 1)); };
  const shipAt = (cell) => Object.keys(draft).find((s) => cellsOf(s, draft[s]).includes(cell));
  function clash() {                                                     // the ships that are in each other's way
    const bad = new Set(), names = Object.keys(draft), sets = Object.fromEntries(names.map((n) => [n, cellsOf(n, draft[n]).map(spot)])), near = d.view.touch ? 0 : 1;
    for (const a of names) for (const b of names) if (a < b && sets[a].some(([r, c]) => sets[b].some(([y, x]) => Math.max(Math.abs(r - y), Math.abs(c - x)) <= near))) { bad.add(a); bad.add(b); }
    return bad;
  }
  function drawDraft(s) {
    const bad = clash(); s.key = null; s.layers.ships.replaceChildren(...Object.entries(draft).filter(([n]) => !(drag?.moved && drag.ship === n)).map(([n, p]) => shipPic(n, p.at, p.way, `${bad.has(n) ? 'bad' : ''} ${n === chosen ? 'chosen' : ''}`)));
  }
  function ghostAt(s, id) { s.layers.ghost.replaceChildren(); if (placing() && chosen && !draft[chosen]) s.layers.ghost.append(shipPic(chosen, inside(chosen, id, way), way)); }
  function changed() { drawSea(seas.find((s) => s.kind === 'mine')); drawBar(); drawTodo(); }
  function lay(ship, at, dir) {
    draft[ship] = { at: inside(ship, at, dir), way: dir }; seas.forEach((s) => s.layers.ghost.replaceChildren()); ctx.sound('place');
    recent = ship; chosen = fleet().map((f) => f.name).find((n) => !draft[n]) || ship; hear.textContent = `${cap(ship)} at ${draft[ship].at}, ${dir}.`; changed();
  }
  function turn(ship = chosen) {
    if (ship && draft[ship]) { const p = draft[ship], to = p.way === 'across' ? 'down' : 'across'; draft[ship] = { at: inside(ship, p.at, to), way: to }; hear.textContent = `${cap(ship)} at ${draft[ship].at}, ${to}.`; } else way = way === 'across' ? 'down' : 'across';
    changed(); const s = seas.find((x) => x.kind === 'mine'); if (s && s.water.contains(document.activeElement)) ghostAt(s, s.focus);
  }
  function anywhere() {
    const n = size(), gap = d.view.touch ? 0 : 1;
    for (;;) {
      const out = {}, full = [];
      for (const f of fleet()) {
        const spots = []; for (const w of ['across', 'down']) for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if ((w === 'down' ? r : c) + f.size <= n) { const p = { at: name(r, c), way: w }; if (!cellsOf(f.name, p).map(spot).some(([y, x]) => full.some(([a, b]) => Math.max(Math.abs(a - y), Math.abs(b - x)) <= gap))) spots.push(p); }
        if (!spots.length) break; const p = spots[Math.floor(Math.random() * spots.length)]; out[f.name] = p; full.push(...cellsOf(f.name, p).map(spot));
      }
      if (Object.keys(out).length === fleet().length) { draft = out; chosen = null; ctx.sound('card'); hear.textContent = 'The fleet is placed at random.'; changed(); return; }
    }
  }
  function startDrag(e, ship, from) {
    if (e.button) return; finger = e.pointerType !== 'mouse';
    const s = seas.find((x) => x.kind === 'mine'), old = draft[ship], hold = from && old ? cellsOf(ship, old).indexOf(from) : Math.floor((len(ship) - 1) / 2), dir = old ? old.way : way, x0 = e.clientX, y0 = e.clientY;
    drag = { ship, moved: false };
    const at = (ev) => { const b = s.water.getBoundingClientRect(), u = b.width / size(), c = Math.floor((ev.clientX - b.left) / u), r = Math.floor((ev.clientY - b.top) / u); return r < -1 || c < -1 || r > size() || c > size() ? null : inside(ship, name(Math.max(0, r - (dir === 'down' ? hold : 0)), Math.max(0, c - (dir === 'across' ? hold : 0))), dir); };
    const move = (ev) => {
      if (!drag.moved && Math.hypot(ev.clientX - x0, ev.clientY - y0) < 7) return;
      if (!drag.moved) { drag.moved = true; chosen = ship; box.classList.add('battleship-drag'); drawDraft(s); }
      ev.preventDefault(); const p = at(ev); s.layers.ghost.replaceChildren(...(p ? [shipPic(ship, p, dir)] : []));
    };
    const end = (ev) => {
      removeEventListener('pointermove', move); removeEventListener('pointerup', end); removeEventListener('pointercancel', end); box.classList.remove('battleship-drag');
      const moved = drag.moved, p = moved && ev.type === 'pointerup' ? at(ev) : null; s.layers.ghost.replaceChildren();
      setTimeout(() => { drag = null; if (p) lay(ship, p, dir); else if (moved) changed(); }, 0);                      // after the click that follows
    };
    addEventListener('pointermove', move, { passive: false }); addEventListener('pointerup', end); addEventListener('pointercancel', end);
  }

  /* ---- clicks ---- */
  function clickCell(s, id, e) {
    if (e.pointerType) finger = e.pointerType !== 'mouse';
    if (s.kind === 'mine' && placing()) {
      const there = shipAt(id);
      if (there) { if (there === chosen || there === recent) turn(there); else { chosen = recent = there; changed(); } } else if (chosen) lay(chosen, id, draft[chosen]?.way || way);
      return;
    }
    if (s.kind !== 'target' || !d.can || sending) return;
    const due = d.view.due;
    if (due === 1) { picked = [id]; if (!finger) { fire(); return; } } else if (picked.includes(id)) picked = picked.filter((x) => x !== id); else if (picked.length < due) picked.push(id); else { ctx.tell(`You have ${due} shots. Take one back first.`); return; }
    drawSea(s); drawBar(); drawTodo();
  }
  async function fire() {
    const at = picked; if (sending || at.length !== d.view.due) return; sending = true; picked = [];
    const ok = await ctx.act({ type: 'fire', at }); sending = false; if (!ok) { picked = at.filter((x) => !d.view.shots[d.seat].some((y) => y.at === x)); } drawSeas(); drawBar(); drawTodo();
  }

  function drawBar() {
    const v = d.view, lay1 = placing(), aim = d.can && v.phase === 'fire' && (v.due > 1 || finger), bad = lay1 ? clash() : new Set(), all = lay1 && Object.keys(draft).length === fleet().length;
    const key = JSON.stringify([lay1, aim, draft, chosen, way, picked, v.due, sending]); if (key === barKey) return; barKey = key;
    const had = bar.contains(document.activeElement) ? document.activeElement.dataset.do : null; bar.replaceChildren(); bar.hidden = !lay1 && !aim; if (bar.hidden) return;
    const add = (cls, text, on, off) => { const b = button(cls, text, on); b.disabled = !!off; b.dataset.do = text; bar.append(b); return b; };
    if (lay1) {
      const dock = el('div', 'battleship-dock'); dock.setAttribute('role', 'group'); dock.setAttribute('aria-label', 'Your ships');
      for (const f of fleet()) {
        const b = button('battleship-ship', null, () => { chosen = f.name; changed(); }); b.dataset.do = f.name; b.setAttribute('aria-pressed', String(chosen === f.name)); b.classList.toggle('on', chosen === f.name); b.classList.toggle('placed', !!draft[f.name]); b.classList.toggle('bad', bad.has(f.name));
        const p = svg(`<svg viewBox="0 0 ${f.size} 1" style="width:${f.size * 22}px" aria-hidden="true"><g class="bs-ship">${SHIPS[f.name]}</g></svg>`); b.append(p, el('span', '', `${cap(f.name)}, ${f.size}`), el('small', '', bad.has(f.name) ? 'in the way' : draft[f.name] ? 'placed' : 'to place'));
        b.addEventListener('pointerdown', (e) => startDrag(e, f.name)); dock.append(b);
      }
      bar.append(dock); add('btn', 'Turn', () => turn()); add('btn', 'Place at random', anywhere); add('btn', 'Start over', () => { draft = {}; way = 'across'; chosen = fleet()[0].name; changed(); }, !Object.keys(draft).length);
      add('btn btn-primary', 'Ready', async () => { sending = true; drawBar(); await ctx.act({ type: 'place', ships: fleet().map((f) => ({ name: f.name, ...draft[f.name] })) }); sending = false; drawBar(); }, !all || bad.size || sending);
    } else add('btn btn-primary battleship-fire', picked.length === v.due ? `Fire at ${list(picked)}` : v.due > 1 ? `Fire (${picked.length} of ${v.due} aimed)` : 'Fire', fire, picked.length !== v.due || sending);
    if (had) [...bar.querySelectorAll('button')].find((b) => b.dataset.do === had && !b.disabled)?.focus();
  }
  function drawTodo() {
    const v = d.view; let t = '';
    if (d.over) t = `All ships are shown now. ${ctx.name(v.won)} needed ${v.shots[v.won].length} shots.`;
    else if (placing()) { const bad = clash(), left = fleet().filter((f) => !draft[f.name]); t = bad.size ? `The ${list([...bad])} ${v.touch ? 'overlap' : 'are too close'}. Move one of them.` : left.length ? `Hide your fleet: drag the ships into your sea, or pick one and choose a cell. ${finger ? 'Tap a ship to turn it.' : 'Press R or click a ship to turn it.'}` : 'Your fleet is in place. Move what you like, then press Ready.'; }
    else if (v.phase === 'place') { const w = v.placed.map((x, i) => (x ? null : i)).filter((x) => x != null).map((i) => ctx.name(i)); t = `${list(w)} ${w.length > 1 ? 'are' : 'is'} hiding the fleet.`; }
    else if (d.can) t = v.due > 1 ? `Your salvo: aim ${v.due} shots at ${ctx.name(1 - d.seat)}’s sea.` : `Your shot. ${finger ? 'Aim at a cell, then fire.' : 'Click a cell of the sea you’re aiming at.'}`;
    else t = v.due > 1 ? `${ctx.name(v.to)} is aiming ${v.due} shots.` : `${ctx.name(v.to)} is aiming.`;
    if (todo.textContent !== t) todo.textContent = t;
  }
  function drawSeas() {
    const v = d.view, me = d.seat, key = `${me}/${v.size}/${placing()}`;
    if (box.dataset.key !== key) {
      box.dataset.key = key; seas = placing() ? [makeSea(me, 'mine')] : me == null ? [makeSea(0, 'plain'), makeSea(1, 'plain')] : [makeSea(1 - me, 'target'), makeSea(me, 'own')];
      felt.replaceChildren(...seas.map((s) => s.wrap)); if (placing() && !chosen) chosen = fleet()[0].name; seas.forEach((s) => { s.seen = -1; });
    }
    seas.forEach(drawSea);
  }

  return {
    draw(next) {
      if (d && next.id !== d.id) { draft = {}; picked = []; chosen = recent = null; way = 'across'; box.dataset.key = barKey = ''; }
      d = next; const v = d.view; picked = d.can && v.phase === 'fire' ? picked.filter((x) => !v.shots[d.seat].some((y) => y.at === x)).slice(0, v.due) : [];
      box.classList.toggle('battleship-mine', d.can && v.phase === 'fire'); drawSeas(); drawBar(); drawTodo();
      for (const n of d.news) {
        const at = ctx.still ? 0 : 330; if (n.what === 'hit' || n.what === 'sunk') timers.push(setTimeout(() => ctx.sound(n.what === 'sunk' ? (n.seat === d.seat ? 'good' : 'bad') : 'take'), at)); else if (n.what === 'miss') timers.push(setTimeout(() => ctx.sound('place'), at)); else ctx.sound('card');
        hear.textContent = n.text;
      }
    },
    close() { timers.forEach(clearTimeout); },
  };
}
