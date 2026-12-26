/* Mystery Detective: the people, places and things of a case, the notebook with everything found, and a board for your own marks.
 * Marks are yours alone and stay in this browser; the game itself never says what to conclude before the end. */
const SKIN = ['#f3cfb3', '#e4b08a', '#c98d63', '#9a6644', '#6f4630'], HAIR = { dark: '#3a2c2a', fair: '#e2be6a', red: '#b9502c', grey: '#b4b8bf' };
const CLOTH = ['#40618f', '#7a3f5d', '#4d7355', '#8a6a36', '#5b5077', '#a0503f', '#34717a'], NAMES = ['who', 'where', 'how', 'when', 'why'];
const inside = (p) => (/roof terrace|balcony|spiral stairs/.test(p) ? 'on ' : 'in ') + p;
const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);

export function portrait(p) {
  const n = p.look, pick = (div, mod) => Math.floor(n / div) % mod, skin = SKIN[pick(1, 5)], hair = HAIR[p.hair], cloth = CLOTH[pick(5, 7)], style = pick(35, 6), extra = pick(210, 6), wide = 24 + pick(1260, 5), mouth = pick(6300, 4), brow = pick(25200, 3);
  const back = [`<path d="M22 50Q20 14 50 14t28 36v38H22z" fill="${hair}"/>`, '', `<circle cx="50" cy="14" r="10" fill="${hair}"/>`, `<path d="M20 48Q20 16 50 16t30 32q4 14-4 24H24q-8-10-4-24z" fill="${hair}"/>`, '', `<path d="M66 28q22 8 14 44l-10 2z" fill="${hair}"/>`][style];
  const front = [`<path d="M25 44Q28 18 50 18t25 26Q62 38 56 27 44 42 25 44z" fill="${hair}"/>`, `<path d="M25 40Q25 17 50 17t25 23Q70 29 50 29T25 40z" fill="${hair}"/>`, `<path d="M25 42Q26 19 50 19t25 23Q64 27 50 27T25 42z" fill="${hair}"/>`,
    `<path d="M24 46q2-30 26-30t26 30q-7-14-14-14-12 7-24 0-7 0-14 14z" fill="${hair}"/>`, `<path d="M25 47q-4-9 0-16l5 9zM75 47q4-9 0-16l-5 9z" fill="${hair}"/><path d="M38 21q12-6 24 0-12 0-24 0z" fill="${hair}"/>`, `<path d="M25 43Q25 17 52 17q22 2 23 24Q60 40 38 27 32 34 25 43z" fill="${hair}"/>`][style];
  const more = ['', '<g fill="#fff3" stroke="#2c2f36" stroke-width="2"><circle cx="40" cy="48" r="8"/><circle cx="60" cy="48" r="8"/><path d="M48 47q2-2 4 0" fill="none"/></g>', `<path d="M37 61q7-7 13-1 6-6 13 1-6 4-13 1-7 3-13-1z" fill="${hair}"/>`,
    `<path d="M27 54q1 26 23 27 22-1 23-27-5 9-13 8-10-4-20 0-8 1-13-8z" fill="${hair}"/>`, `<ellipse cx="50" cy="22" rx="31" ry="5.500" fill="${cloth}"/><path d="M31 21q1-17 19-17t19 17z" fill="${cloth}"/><path d="M31 20q19 5 38 0v-4q-19 5-38 0z" fill="#fff8"/>`, '<circle cx="24" cy="58" r="3" fill="#e6bb55"/><circle cx="76" cy="58" r="3" fill="#e6bb55"/>'][extra];
  return `<svg viewBox="0 0 100 104" preserveAspectRatio="xMidYMid slice" class="mystery-face" aria-hidden="true"><rect width="100" height="104" fill="color-mix(in srgb, ${cloth} 24%, var(--bg-inset))"/>${back}<path d="M12 104q2-22 27-25h22q25 3 27 25z" fill="${cloth}"/><path d="M42 68h16v13q-8 8-16 0z" fill="${skin}"/><path d="M42 74q8 7 16 0v4q-8 7-16 0z" fill="#0002"/><path d="M39 79l11 11 11-11 3 4-14 17-14-17z" fill="#fff9"/>
    <circle cx="${50 - wide}" cy="51" r="5" fill="${skin}"/><circle cx="${50 + wide}" cy="51" r="5" fill="${skin}"/><ellipse cx="50" cy="48" rx="${wide}" ry="28" fill="${skin}"/><g fill="#23262c"><ellipse cx="40" cy="48" rx="2.700" ry="3.400"/><ellipse cx="60" cy="48" rx="2.700" ry="3.400"/></g>
    <g stroke="${hair}" stroke-width="2.600" stroke-linecap="round" fill="none">${['<path d="M35 40q5-3 10 0M55 40q5-3 10 0"/>', '<path d="M35 41l10-3M55 38l10 3"/>', '<path d="M35 38l10 2.500M55 40.500l10-2.500"/>'][brow]}</g><path d="M50 49q4 7-1 8" fill="none" stroke="#0004" stroke-width="2" stroke-linecap="round"/>
    <path d="${['M42 65q8 6 16 0', 'M43 67h14', 'M42 67q8-4 16 0', 'M43 65q9 5 14-1'][mouth]}" fill="none" stroke="#7c3b34" stroke-width="2.600" stroke-linecap="round"/>${front}${more}</svg>`;
}
const SHOE = { boots: '<path d="M7 3h7v11l7 3v4H7z"/>', heels: '<path d="M3 8q6 8 16 9l2 3H12L6 14v7H4z"/>', 'soft shoes': '<path d="M3 12q4 1 7-1l9 5q3 2 2 4H3z"/>' };
const shoe = (s) => `<svg viewBox="0 0 24 24" class="mystery-shoe" fill="currentColor" aria-hidden="true">${SHOE[s]}</svg>`;
const stars = '<g fill="#fff">' + [[40, 22], [96, 40], [150, 16], [214, 34], [300, 18], [372, 40], [446, 20], [520, 36], [570, 14]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="1.500"/>`).join('') + '</g>';
const SCENE = {
  train: '<path d="M0 84l90-46 70 36 90-52 120 60 90-40 140 50v50H0z" fill="#4a5a86"/><path d="M0 104h600v26H0z" fill="#dfe8f5"/><g fill="#7a2f3f"><rect x="150" y="62" width="104" height="38" rx="5"/><rect x="262" y="62" width="104" height="38" rx="5"/><path d="M374 62h54v-12h30v12q30 4 34 38H374z"/></g><g fill="#ffd98a">' + [160, 184, 208, 232, 272, 296, 320, 344, 386].map((x) => `<rect x="${x}" y="70" width="14" height="13" rx="2"/>`).join('') + '</g><path d="M140 103h370" stroke="#39415c" stroke-width="4"/><path d="M444 44q16-20 44-14t48-10" stroke="#fff9" stroke-width="9" fill="none" stroke-linecap="round"/>',
  hotel: '<path d="M0 92q75-14 150 0t150 0 150 0 150 0v38H0z" fill="#3d7391"/><path d="M190 104V46h40V28l70-18 70 18v18h40v58z" fill="#efe3cf"/><path d="M222 30l78-24 78 24z" fill="#a4503f"/><g fill="#f4b95c">' + [204, 236, 268, 320, 352, 384].map((x) => `<rect x="${x}" y="54" width="13" height="16" rx="6"/><rect x="${x}" y="80" width="13" height="14" rx="2"/>`).join('') + '</g><path d="M292 104V82q8-10 16 0v22z" fill="#6b3f2f"/><path d="M150 104h300l26 10H124z" fill="#c9b58c"/>',
  observatory: '<path d="M0 120L130 60l80 24 90-34 100 36 90-20 110 50v14H0z" fill="#414b78"/><path d="M196 130q104-70 208 0z" fill="#e8edf6"/><rect x="250" y="62" width="100" height="40" fill="#c8cfdd"/><path d="M246 64q0-46 54-46t54 46z" fill="#8fa0bd"/><path d="M296 20l24-14 12 6-18 40z" fill="#2c3454"/><g fill="#ffd98a"><rect x="264" y="76" width="12" height="14"/><rect x="324" y="76" width="12" height="14"/></g><path d="M470 22q-40 2-74 22" stroke="#fff8" stroke-width="3" fill="none"/><circle cx="472" cy="22" r="5" fill="#fff"/>',
  lighthouse: '<path d="M0 96q50-12 100 0t100 0 100 0 100 0 100 0 100 0v34H0z" fill="#2f5f7d"/><path d="M200 112q24-34 100-32t100 32q-90 18-200 0z" fill="#5b5f6d"/><path d="M282 84l6-54h24l6 54z" fill="#f2ede4"/><path d="M286 46h28l2 14h-32z" fill="#b8434a"/><path d="M286 30V16h28v14z" fill="#ffe08a"/><path d="M282 17l18-12 18 12z" fill="#7a2f3f"/><path d="M286 22L60 2v32zM314 22L540 2v32z" fill="#ffe08a44"/>',
};

export default function (box, ctx) {
  const { el, svg, button } = ctx;
  const root = el('div', 'mystery-root'), todo = el('p', 'gr-todo'), end = el('section', 'mystery-end'), file = el('section', 'mystery-file'), tabs = el('div', 'mystery-tabs'), cols = el('div', 'mystery-cols'), look = el('section', 'mystery-look'), book = el('section', 'mystery-book'), board = el('section', 'mystery-board');
  cols.append(look, book); root.append(todo, end, file, tabs, cols, board); box.append(root); end.hidden = true;
  let d = null, who = null, filter = 'all', tab = 'look', key = {}, seen = 0, marks = {}, dialog = null; const pick = {};
  const can = () => d.seat != null && d.can && d.status === 'playing' && d.view.to === d.seat && !d.view.end;
  const store = () => `mystery-marks-${d.id}-${d.seat}`;
  const changed = (name, ...bits) => { const k = JSON.stringify(bits); if (key[name] === k) return false; key[name] = k; return true; };
  const keepFocus = (into, draw) => { const id = into.contains(document.activeElement) && document.activeElement.dataset.f; draw(); if (id) into.querySelector(`[data-f="${CSS.escape(id)}"]:not(:disabled)`)?.focus(); };
  const b = (cls, text, f, on) => { const x = button(cls, text, on); x.dataset.f = f; return x; };
  const done = (k) => d.view.notes.some((n) => n.key === k), lists = () => ({ who: d.view.case.people.map((p) => p.name), where: d.view.case.places, how: d.view.case.things, when: d.view.case.hours, why: d.view.case.motives });

  for (const [id, text] of [['look', 'Look into it'], ['book', 'Notebook'], ['board', 'Your board']]) { const t = button('mystery-tab', text, () => { tab = id; showTab(); }); t.dataset.tab = id; tabs.append(t); }
  function showTab() { root.dataset.tab = tab; tabs.querySelectorAll('button').forEach((t) => { t.setAttribute('aria-pressed', String(t.dataset.tab === tab)); if (t.dataset.tab === tab) t.classList.remove('new'); }); }

  function drawFile() {
    const c = d.view.case, v = d.view; if (!changed('file', c.title, v.steps, v.tries, v.steps_of, v.tries_of, v.out, can(), v.end, d.seats.map((s) => s.name))) return;
    const art = svg(`<svg viewBox="0 0 600 130" preserveAspectRatio="xMidYMid slice" class="mystery-scene" aria-hidden="true"><rect width="600" height="130" fill="#26305a"/><circle cx="520" cy="30" r="13" fill="#f6ecc4"/>${stars}${SCENE[c.setting]}</svg>`);
    const text = el('div', 'mystery-story'); text.append(el('h3', '', c.title), el('p', '', c.what), el('p', 'dim', `${c.stuck}${c.hours.length === 1 ? ` It happened at ${c.hours[0]}.` : ''}`));
    const meters = el('div', 'mystery-meters'), num = (n, t) => { const x = el('div', 'mystery-num'); x.append(el('b', '', String(n)), el('span', '', t)); return x; };
    if (v.mode === 'together' || d.seats.length === 1) meters.append(num(v.steps, v.steps === 1 ? 'step left' : 'steps left'), num(v.tries, v.tries === 1 ? 'accusation' : 'accusations'));
    else d.seats.forEach((s, i) => { const x = el('div', 'mystery-rival'); x.style.setProperty('--seat', `var(--seat-${i})`); x.append(el('b', '', s.name), el('span', '', v.out[i] ? 'out of it' : `${v.steps_of[i]} steps, ${v.tries_of[i]} accusation${v.tries_of[i] === 1 ? '' : 's'}`)); meters.append(x); });
    if (d.seat != null && !v.end) { const a = button('btn btn-primary', 'Accuse', openAccuse); a.disabled = !can(); meters.append(a);
      if (v.steps === 0) { const g = button('btn', 'Give up', () => ctx.act({ type: 'give_up' })); g.disabled = !can(); meters.append(g); } }
    file.replaceChildren(art, text, meters);
  }

  function drawLook() {
    const v = d.view, c = v.case, on = can() && v.steps > 0; if (!changed('look', c.title, v.notes.length, on, who, v.found, !!v.end)) return;
    const people = el('div', 'mystery-people'); people.style.setProperty('--all', c.people.length); people.style.setProperty('--n', c.people.length === 6 ? 3 : c.people.length); people.setAttribute('role', 'group'); people.setAttribute('aria-label', 'People');
    c.people.forEach((p, i) => {
      const x = b('mystery-person', '', `p${i}`, () => { who = who === i ? null : i; drawLook(); }); x.setAttribute('aria-expanded', String(who === i)); x.classList.toggle('on', who === i); if (v.solution?.combo[0] === i) x.classList.add('culprit');
      const facts = el('span', 'mystery-traits'); facts.append(svg(shoe(p.shoes)), el('span', '', `${p.hair} hair, ${p.shoes}`)); x.append(svg(portrait(p)), el('b', '', p.name), el('small', '', p.role), facts); people.append(x);
    });
    const ask = el('div', 'mystery-ask'); ask.hidden = who == null && !!v.end;
    if (who == null) ask.append(el('p', 'dim', v.end ? '' : 'Pick somebody to ask them a question.')); else {
      const p = c.people[who], line = (name, topic, items, skip) => { const row = el('div', 'mystery-q'); row.append(el('span', '', name)); items.forEach((t, k) => { if (k === skip) return; const was = done(`ask${who}${topic}${k}`), q = b(`btn btn-sm${was ? ' was' : ''}`, cap(t), `q${topic}${k}`, () => ctx.act({ type: 'ask', who, topic, about: k })); q.disabled = !on || was; if (was) q.setAttribute('aria-label', `${t}, asked already`); row.append(q); }); return row; };
      ask.append(el('h4', '', `Ask ${p.name}, ${p.role}`), line(c.hours.length > 1 ? 'Where were you at' : 'Where were you', 'time', c.hours, -1), line('What about', 'person', c.people.map((x) => x.name), who)); if (c.hours.length > 1) ask.append(line('Were you in', 'place', c.places, -1));
    }
    const places = el('div', 'mystery-list'), things = el('div', 'mystery-list'); places.append(el('h4', '', 'Places')); things.append(el('h4', '', 'Things that could have been used'));
    const icon = (p) => svg(`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`), eye = '<circle cx="10.500" cy="10.500" r="6"/><path d="M15 15l6 6"/>', tick = '<path d="M5 12.500l4.500 4.500L19 7"/>', tube = '<path d="M9 3h6M10 3v7l-5 9q-1 2 1.500 2h11q2.500 0 1.500-2l-5-9V3M8 15h8"/>';
    c.places.forEach((p, i) => { const was = done(`place${i}`), x = b(`mystery-item${was ? ' was' : ''}`, '', `e${i}`, () => ctx.act({ type: 'examine', place: i })); x.append(icon(was ? tick : eye), el('span', '', cap(p)), el('small', '', was ? 'examined' : 'examine')); x.disabled = !on || was; places.append(x); });
    c.things.forEach((t, i) => { const was = done(`lab${i}`), got = v.found.includes(i), x = b(`mystery-item${was ? ' was' : ''}${got ? '' : ' lost'}`, '', `l${i}`, () => ctx.act({ type: 'lab', item: i })); x.append(icon(was ? tick : tube), el('span', '', cap(t)), el('small', '', was ? 'tested' : got ? 'to the lab' : 'not found yet')); x.disabled = !on || was || !got; things.append(x); });
    const two = el('div', 'mystery-two'); two.append(places, things); keepFocus(look, () => look.replaceChildren(people, ask, two));
  }

  function drawBook() {
    const v = d.view, c = v.case, solo = v.mode !== 'together' || d.seats.length === 1; if (!changed('book', c.title, v.notes.length, filter, v.shares, v.free, d.status, !!v.end)) return;
    const typed = book.querySelector('input')?.value || '', typing = book.contains(document.activeElement) && document.activeElement.tagName === 'INPUT';
    const sel = el('select', 'select'); sel.setAttribute('aria-label', 'Show in the notebook'); for (const [val, t] of [['all', 'Everything'], ['found', 'Traces and lab'], ...c.people.map((p, i) => [String(i), `What ${p.name} says`]), ...c.people.map((p, i) => [`m${i}`, `Everything about ${p.name}`])]) { const o = el('option', '', t); o.value = val; sel.append(o); } sel.value = filter; sel.addEventListener('change', () => { filter = sel.value; drawBook(); });
    const top = el('header'); top.append(el('h3', '', 'Notebook'), sel); const list = el('ol'); list.tabIndex = 0; list.setAttribute('aria-label', 'Notes');
    const about = (n, i) => n.by === i || n.says.some((x) => (x[0] === 'has' || x[0] === 'motive') && x[1] === i || x[0] === 'at' && x[3].includes(i));
    v.notes.forEach((n, i) => {
      if (filter === 'found' ? n.by != null : filter[0] === 'm' ? !about(n, Number(filter.slice(1))) : filter !== 'all' && n.by !== Number(filter)) return;
      const li = el('li', `${n.by == null ? n.key.startsWith('wrong') ? 'wrong' : 'trace' : 'said'}${i >= seen && !ctx.still ? ' new' : ''}`); if (n.by != null) li.append(svg(portrait(c.people[n.by]))); const t = el('p'); t.append(el('small', '', `Note ${i + 1}${solo ? '' : `, by ${ctx.name(n.seat)}`}`), el('span', '', n.text)); li.append(t); list.append(li);
    });
    if (!list.childElementCount) list.append(el('li', 'none', d.seat == null && v.mode === 'rivals' && !v.end ? 'Rivals keep their notes to themselves.' : v.notes.length ? 'No notes like that yet.' : 'Nothing yet. Every step you take is written down here.')); seen = v.notes.length;
    const parts = [top, list];
    if (!solo) { const pins = el('div', 'mystery-pins'); pins.append(el('h4', '', 'Thoughts on the board')); v.shares.slice(-5).forEach((s) => { const x = el('p'); x.style.setProperty('--seat', `var(--seat-${s.seat})`); x.append(el('b', '', `${ctx.name(s.seat)}: `), s.text); pins.append(x); });
      if (d.seat != null && !v.end) { const f = el('form', 'mystery-share'), i = el('input', 'input'), s = el('button', 'btn', 'Pin it'); i.maxLength = 200; i.value = typed; i.placeholder = 'Share a thought'; i.setAttribute('aria-label', 'Share a thought with the others'); s.disabled = !v.free.includes(d.seat) || d.status !== 'playing'; f.append(i, s); f.addEventListener('submit', async (e) => { e.preventDefault(); const t = i.value.trim(); if (t && await ctx.act({ type: 'share', text: t })) { const now = book.querySelector('input'); if (now) now.value = ''; } }); pins.append(f); } parts.push(pins); }
    book.replaceChildren(...parts); list.scrollTop = filter === 'all' ? list.scrollHeight : 0; if (typing) book.querySelector('input')?.focus();
  }

  /* your own marks: open, crossed out, circled */
  const MARK = ['open', 'crossed out', 'circled'];
  function drawBoard() {
    const v = d.view, c = v.case, L = lists(); if (!changed('board', c.title, v.notes.length, marks, d.seat, !!v.end)) return;
    const wrap = el('div', 'mystery-marks');
    for (const axis of v.parts) { const row = el('div', 'mystery-axis'); row.append(el('h4', '', cap(axis))); L[axis].forEach((t, i) => { const id = `${axis}${i}`, m = marks[id] || 0, x = b(`mystery-mark m${m}`, cap(t), id, () => { marks[id] = (m + 1) % 3; if (!marks[id]) delete marks[id]; try { sessionStorage.setItem(store(), JSON.stringify(marks)); } catch { /* only for this page then */ } drawBoard(); }); x.setAttribute('aria-label', `${t}: ${MARK[m]}`); row.append(x); }); wrap.append(row); }
    const table = el('table'), head = el('tr'), scroll = el('div', 'mystery-scroll'); head.append(el('th', '', 'Who')); c.hours.forEach((h) => head.append(el('th', '', h))); table.append(head);
    c.people.forEach((p, i) => {
      const tr = el('tr'); tr.append(el('th', '', p.name));
      c.hours.forEach((_, t) => { const td = el('td'); for (const n of v.notes) for (const x of n.says) {
        const place = x[0] === 'at' && x[1] === t && (n.by === i || x[3].includes(i)) ? x[2] : (x[0] === 'fine' || x[0] === 'odd') && x[2] === t && n.by === i ? x[1] : null; if (place == null) continue;
        const say = `${cap(c.places[place].replace(/^the /, ''))}${n.by === i ? '' : `, says ${c.people[n.by].name}`}`; if (![...td.children].some((q) => q.textContent === say)) td.append(el('span', n.by === i ? 'own' : '', say)); }
        tr.append(td); }); table.append(tr);
    });
    scroll.append(table); scroll.tabIndex = 0; scroll.setAttribute('aria-label', 'Who says who was where');
    keepFocus(board, () => board.replaceChildren(el('h3', '', 'Your board'), el('p', 'dim', 'Press to cross out, press again to circle. Only you see these marks.'), wrap, el('h4', '', 'Who was where, as they tell it'), scroll));
  }

  function openAccuse() {
    if (dialog) return; const v = d.view, L = lists(), names = { who: 'Who was it?', where: v.case.where, how: v.case.how, when: 'At what hour?', why: 'For what reason?' };
    dialog = el('dialog', 'mystery-dialog'); const form = el('form'), say = el('p', 'mystery-sum'), row = el('div', 'gr-row'); let sure = false; const fields = {};
    form.append(el('h3', '', 'Make an accusation')); for (const a of v.parts) { const l = el('label', '', names[a]), s = el('select', 'select'); const none = el('option', '', 'Choose'); none.value = ''; s.append(none); L[a].forEach((t, i) => { const o = el('option', '', cap(t)); o.value = i; s.append(o); }); if (pick[a] != null) s.value = pick[a]; else { const c = L[a].map((_, i) => i).filter((i) => marks[`${a}${i}`] === 2); if (c.length === 1) s.value = c[0]; } s.addEventListener('change', () => { pick[a] = s.value; sure = false; paint(); }); fields[a] = s; l.append(s); form.append(l); }
    const go = el('button', 'btn btn-primary'), no = button('btn', 'Not yet', () => dialog.close()); row.append(go, no); form.append(say, row); dialog.append(form); box.append(dialog);
    const ready = () => v.parts.every((a) => fields[a].value !== ''), t = (a) => L[a][fields[a].value];
    const paint = () => { go.disabled = !ready(); go.textContent = sure ? 'Yes, accuse' : 'Accuse'; const n = d.view.tries; say.textContent = !ready() ? 'Every part has to be right.' : sure ? `${t('who')}, ${inside(t('where'))}, with ${t('how')}${fields.when ? `, at ${t('when')}` : ''}${fields.why ? `, over ${t('why')}` : ''}. Are you sure? ${n === 1 ? 'This is the last accusation.' : `If any part is wrong, ${n - 1} ${n === 2 ? 'accusation is' : 'accusations are'} left.`}` : 'You’ll be asked once more before it counts.'; say.classList.toggle('sure', sure); };
    form.addEventListener('submit', async (e) => { e.preventDefault(); if (!ready()) return; if (!sure) { sure = true; paint(); return; } go.disabled = true; const action = { type: 'accuse' }; for (const a of v.parts) action[a] = Number(fields[a].value); if (await ctx.act(action)) dialog?.close(); else paint(); });
    dialog.addEventListener('close', () => { dialog.remove(); dialog = null; }); paint(); dialog.showModal();
  }

  function drawEnd() {
    const v = d.view, s = v.solution; end.hidden = !s; if (!s || !changed('end', d.id)) return; const p = v.case.people[s.combo[0]];
    const top = el('div', 'mystery-culprit'), t = el('div'), list = el('ol'); t.append(el('h3', '', `${v.end === 'solved' ? 'Solved' : 'Unsolved'}: ${p.full} ${v.case.did}`), el('p', '', `It was ${s.words}.`), el('p', 'dim', `Asked about ${s.hour}, ${p.name} would say it was spent ${inside(s.lie)}. That’s the lie. A careful detective needs about ${s.par} steps for this case.`)); top.append(svg(portrait(p)), t);
    s.proof.forEach((x) => { const li = el('li'); li.append(el('span', '', x.text)); const out = x.out.flat(); if (x.against.length) li.append(el('em', '', `These don’t fit together, so one of them lies: ${x.against.join(' and ')}.`)); li.append(el('small', '', out.length ? `Rules out ${out.join(', ')}.` : 'Narrows it down together with the others.')); if (!x.found) li.append(el('small', 'missed', 'Nobody found this out.')); list.append(li); });
    end.replaceChildren(top, el('h4', '', 'How it follows'), list); end.classList.toggle('in', !ctx.still);
  }

  function line() {
    const v = d.view; if (v.end || d.status !== 'playing') return ''; if (can()) return v.steps > 0 ? 'Your turn: examine a place, ask somebody, or send a thing to the lab.' : 'No steps left. Accuse somebody, or give up.';
    if (d.seat != null && v.mode === 'rivals' && v.out[d.seat]) return 'You’re out of accusations. The others go on.'; return `${ctx.name(v.to)} is looking into it.${v.free.includes(d.seat) ? ' You can share a thought meanwhile.' : ''}`;
  }
  showTab();
  return {
    draw(next) {
      const fresh = !d || d.id !== next.id || d.seat !== next.seat; d = next; if (fresh) { key = {}; seen = d.view.notes.length; who = null; marks = {}; try { marks = JSON.parse(sessionStorage.getItem(store()) || '{}'); } catch { /* none kept */ } }
      if (d.view.notes.length > seen && tab !== 'book') tabs.querySelector('[data-tab="book"]').classList.add('new');
      todo.textContent = line(); drawEnd(); drawFile(); drawLook(); drawBook(); drawBoard(); if (dialog && !can()) dialog.close();
      for (const n of d.news) ctx.sound(n.what === 'wrong' ? 'bad' : n.what === 'lab' || n.what === 'examine' ? 'place' : n.what === 'solved' ? 'good' : 'card');
    },
    close() { dialog?.close(); },
  };
}
