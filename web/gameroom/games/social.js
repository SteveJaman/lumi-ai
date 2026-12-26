/* Night Ferry: the passengers on deck, each under their own lantern. Tap somebody to pick them; what you can do now is right below. */
const SKIN = ['#f1c9a5', '#c98d63', '#f6d7bd', '#8a5a3c', '#e8b48c', '#d9a077', '#a9714b', '#f3cdb0', '#b9805a'];
const HAIR = ['#3a2a22', '#7a3b22', '#23242b', '#c9a24a', '#4b3a5e', '#8b8f96', '#2a1c17', '#9c4a2a', '#54606b'];
/* what sits on each head, drawn over the face: beret, ribbon, bun, straw hat, cap and glasses, woolly hat and beard, scarf, curls, bowler and moustache */
const HEAD = [
  '<path d="M21 31c-3-11 6-18 20-17 12 1 19 7 17 15-9-5-26-5-37 2z" fill="var(--c)"/><path d="M42 14l2-5" stroke="var(--c)" stroke-width="3"/>',
  '<path d="M23 50c-6-22 3-33 17-33s23 11 17 33c-2-8-3-14-7-19-8 3-17 3-22 0-3 6-4 12-5 19z" fill="var(--h)"/><path d="M49 20l10-6-1 9 6 5-11 0z" fill="var(--c)"/>',
  '<circle cx="40" cy="13" r="7" fill="var(--h)"/><path d="M24 36c-1-13 6-19 16-19s17 6 16 19c-4-7-9-10-16-10s-12 3-16 10z" fill="var(--h)"/>',
  '<ellipse cx="40" cy="28" rx="28" ry="5" fill="#e2c072"/><path d="M27 27c0-12 5-16 13-16s13 4 13 16z" fill="#e9cd86"/><path d="M27 25h26" stroke="var(--c)" stroke-width="4"/>',
  '<path d="M24 31c0-11 6-16 16-16s16 5 16 16h9c1 3-2 4-5 4-8-4-26-4-36-1z" fill="var(--c)"/><g fill="none" stroke="#39424a" stroke-width="1.8"><circle cx="33.500" cy="40" r="5"/><circle cx="46.500" cy="40" r="5"/><path d="M38.500 40h3"/></g>',
  '<path d="M26 45c0 14 6 19 14 19s14-5 14-19c-4 6-8 5-14 5s-10 1-14-5z" fill="var(--h)"/><path d="M36 52q4 3 8 0" stroke="#fff" stroke-width="1.600" fill="none" stroke-linecap="round"/><path d="M24 32c0-12 6-17 16-17s16 5 16 17z" fill="var(--c)"/><rect x="22.500" y="28" width="35" height="7" rx="3.500" fill="color-mix(in srgb, var(--c) 65%, #fff)"/>',
  '<path d="M21 58c-6-28 5-42 19-42s25 14 19 42c-2-8-1-14-4-21-4-8-9-10-15-10s-11 2-15 10c-3 7-2 13-4 21z" fill="var(--c)"/>',
  '<g fill="var(--h)"><circle cx="25" cy="31" r="7"/><circle cx="30" cy="22" r="8"/><circle cx="40" cy="18" r="8.500"/><circle cx="50" cy="22" r="8"/><circle cx="55" cy="31" r="7"/></g>',
  '<ellipse cx="40" cy="29" rx="21" ry="4" fill="#39424a"/><path d="M27 28c-1-13 5-17 13-17s14 4 13 17z" fill="#4a555e"/><path d="M27 25h26" stroke="var(--c)" stroke-width="3.500"/><path d="M40 48c-3-3-8-1-10 1 4 3 8 2 10 0 2 2 6 3 10 0-2-2-7-4-10-1z" fill="var(--h)"/>'];
const figure = (i) => `<svg viewBox="0 0 80 98" aria-hidden="true" style="--h:${HAIR[i]};--k:${SKIN[i]}"><path class="social-coat" d="M12 98c0-22 10-33 28-33s28 11 28 33z" fill="var(--c)"/><path d="M33 65l7 10 7-10" fill="none" stroke="color-mix(in srgb, var(--c) 45%, #fff)" stroke-width="3" stroke-linejoin="round"/>
  <circle cx="40" cy="80" r="1.800" fill="#fff" opacity=".7"/><circle cx="40" cy="89" r="1.800" fill="#fff" opacity=".7"/><rect x="35" y="55" width="10" height="13" rx="5" fill="var(--k)"/><circle cx="40" cy="40" r="17" fill="var(--k)"/>
  <g class="social-awake" fill="#2a2320"><circle cx="33.500" cy="40" r="2"/><circle cx="46.500" cy="40" r="2"/></g><g class="social-shut" fill="none" stroke="#2a2320" stroke-width="1.800" stroke-linecap="round"><path d="M31 40q2.500 2.500 5 0M44 40q2.500 2.500 5 0"/></g>
  ${i === 5 ? '' : `<path class="social-mouth" d="M${i === 8 ? '37 52.500q3 1.500 6 0' : '36 48q4 3.500 8 0'}" fill="none" stroke="#2a2320" stroke-width="1.700" stroke-linecap="round"/>`}${HEAD[i]}
  <g class="social-bag"><rect x="56" y="80" width="20" height="16" rx="2.500" fill="#9a6b41"/><path d="M62 80v-4h8v4" fill="none" stroke="#6d4727" stroke-width="2.200"/><path d="M56 87h20" stroke="#6d4727" stroke-width="1.500"/></g></svg>`;
const LANTERN = '<svg viewBox="0 0 34 44" aria-hidden="true"><path d="M17 0v7" stroke="currentColor" stroke-width="1.600"/><rect x="10" y="6" width="14" height="4" rx="1.500" fill="#7b4b2a"/><path class="social-paper" d="M9 10h16c7 6 7 18 0 24H9c-7-6-7-18 0-24z"/><path d="M12 10c-3 8-3 16 0 24M22 10c3 8 3 16 0 24M17 10v24" stroke="#7b4b2a" stroke-width="1" opacity=".5" fill="none"/><path class="social-flame" d="M17 17c4 4 4 6 4 8a4 4 0 0 1-8 0c0-2 2-4 4-8z"/><rect x="10" y="33" width="14" height="4" rx="1.500" fill="#7b4b2a"/></svg>';
const SCENE = '<svg class="social-sky" viewBox="0 0 900 340" preserveAspectRatio="xMidYMax slice" aria-hidden="true"><circle class="social-orb" cx="450" cy="46" r="24"/><g class="social-stars"><circle cx="90" cy="40" r="1.800"/><circle cx="210" cy="78" r="1.400"/><circle cx="330" cy="30" r="1.800"/><circle cx="530" cy="86" r="1.400"/><circle cx="600" cy="26" r="1.800"/><circle cx="690" cy="96" r="1.400"/><circle cx="860" cy="130" r="1.600"/><circle cx="40" cy="120" r="1.400"/></g><path class="social-isle" d="M0 214q70-46 150-22 60-40 120 4 40-10 70 18z"/><g class="social-waves"><path d="M-60 214q30-12 60 0t60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0V340H-60z"/><path d="M-90 238q30-10 60 0t60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0 60 0V340H-90z"/></g><path class="social-deck" d="M0 296h900v44H0z"/><path class="social-plank" d="M0 311h900M0 326h900"/></svg>';
const THE = { passenger: 'a passenger', purser: 'the purser', lamplighter: 'the lamplighter', snuffer: 'a snuffer', stowaway: 'the stowaway' };
const Big = (t) => t[0].toUpperCase() + t.slice(1);
const JOB = { passenger: 'You sleep at night and listen by day. Find the snuffers and vote them ashore.',
  purser: 'Look into one cabin a night. Snuffers have soot on their hands, and so does the stowaway.',
  lamplighter: 'Tend one lantern a night. It can’t be put out, but never the same one twice in a row.',
  snuffer: 'Put out one lantern a night, from the second night on. By day, nobody may notice.',
  stowaway: 'You want to go home. Get yourself voted ashore, and you win.' };
const ICON = { passenger: '<path d="M6 9h20v14H6zM11 9V6h10v3M6 15h20"/>', purser: '<circle cx="11" cy="12" r="5"/><path d="M14.500 15.500L25 26M21 22l3-3M18 19l2-2"/>', lamplighter: '<path d="M12 5h8M11 9h10l2 6-2 9H11l-2-9zM16 13c2 2 2 5 0 6-2-1-2-4 0-6z"/>',
  snuffer: '<path d="M5 24l14-11M17 8l8 9-6 2-5-6zM25 5c2 2-2 3 0 5"/>', stowaway: '<path d="M6 13h20v13H6zM6 13l4-6h12l4 6M12 19a4 4 0 0 1 8 0"/><circle cx="14" cy="19" r=".8"/><circle cx="18" cy="19" r=".8"/>' };
const KINDS = [['accuse', 'Accuse'], ['trust', 'Trust'], ['vouch', 'Vouch for'], ['ask', 'Question'], ['claim', 'Say your role'], ['found', 'Report a cabin'], ['deny', 'Deny it'], ['unvouch', 'Take back your vouch']];
const PERSON = new Set(['accuse', 'trust', 'vouch', 'ask', 'found']);

export default function (box, ctx) {
  const { el, svg, button } = ctx;
  let d = null, v = null, pick = null, kind = 'accuse', busy = false, hidden = false, built = '', stage = '', feedN = 0, feedKey = '', lineKey = '', endKey = '', sel = {};
  const say = (t) => (t || '').replace(/\{(\d)\}/g, (_, i) => ctx.name(Number(i)));
  const list = (a) => (a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} and ${a[a.length - 1]}`);
  const color = (i) => `var(--seat-${i}, var(--social-nine))`;
  const icon = (r) => svg(`<svg class="social-icon" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[r]}</svg>`);

  /* ---- the deck ---- */
  const scene = el('div', 'social-scene'); scene.append(svg(SCENE));
  const head = el('div', 'social-head'), when = el('b'), aboard = el('span'); head.append(when, aboard);
  const deck = el('div', 'social-deckrow'); deck.setAttribute('role', 'group'); deck.setAttribute('aria-label', 'Everybody on the ferry'); scene.append(head, deck);
  let people = [];
  function cast(n) {
    people = Array.from({ length: n }, (_, i) => {
      const b = button('social-person', '', () => { if (!b.classList.contains('can')) return; pick = pick === i ? null : i; ctx.sound('place'); refresh(); });
      b.style.setProperty('--c', color(i));
      const top = el('span', 'social-lantern'); top.append(svg(LANTERN));
      const fig = el('span', 'social-figure'); fig.append(svg(figure(i)));
      const name = el('b', 'social-name'), tags = el('span', 'social-tags'); b.append(top, fig, name, tags); deck.append(b);
      return { b, name, tags, key: '' };
    });
  }

  /* ---- what you do now ---- */
  const act = el('section', 'social-act'), row = el('div', 'social-now'), todo = el('p', 'gr-todo'), clock = el('span', 'social-clock'), panel = el('div', 'social-panel'); todo.setAttribute('role', 'status');
  row.append(todo, clock); act.append(row, panel);
  /* ---- your secret, the days, the talk, the end ---- */
  const card = el('section', 'social-card'), days = el('section', 'social-days'), feed = el('section', 'social-feed'), lines = el('div', 'social-lines'), end = el('section', 'social-end'); end.hidden = true;
  lines.tabIndex = 0; lines.setAttribute('role', 'log'); lines.setAttribute('aria-label', 'What has been said');
  feed.append(el('h3', '', 'What’s been said'), lines);
  const left = el('div', 'social-left'), right = el('div', 'social-right'), low = el('div', 'social-low'); left.append(act, end, feed); right.append(card, days); low.append(left, right); box.append(scene, low);

  const mine = () => v.me && v.me.alive && d.status === 'playing';
  const speaking = () => mine() && (v.phase === 'talk' || v.phase === 'defence') && (v.waiting.includes(d.seat) || v.me.free);
  const choosing = () => mine() && d.can && (v.phase === 'night' || v.phase === 'vote') && v.waiting.includes(d.seat);
  function allowed(i) {
    if (choosing()) return v.me.targets.includes(i);
    if (speaking() && PERSON.has(kind)) return i !== d.seat && (v.alive[i] || kind === 'found');
    return false;
  }
  async function go(action) {
    if (busy) return false; busy = true; refresh();
    const ok = await ctx.act(action); busy = false; if (ok) { pick = null; sel = {}; kind = 'accuse'; } refresh(); return ok;
  }

  function drawPeople() {
    const claims = {}, notes = {}, tally = {};
    for (const x of v.said) for (const m of x.marks) if (m.k === 'claim') claims[x.seat] = m.role;
    for (const a of v.me?.notes || []) if (a.act === 'read') notes[a.t] = a.soot ? 'Soot' : 'Clean';
    const today = v.days[v.days.length - 1], shown = today && today.day === v.day && today.votes.length ? today.votes[today.votes.length - 1] : null;
    if (shown) for (const t of Object.values(shown)) if (t != null) tally[t] = (tally[t] || 0) + 1;
    const talks = v.phase === 'talk' || v.phase === 'defence';
    people.forEach((p, i) => {
      const gone = v.gone[i], can = allowed(i) && !busy, tags = [];
      const role = v.roles?.[i] || gone?.role || (v.me?.seat === i && !hidden ? v.me.role : null) || (v.me?.partners.includes(i) && !hidden ? 'snuffer' : null);
      if (gone) tags.push([gone.how === 'ashore' ? 'Ashore' : 'Asleep', 'out']);
      if (role) tags.push([Big(role), 'role']); else if (gone?.side) tags.push([{ lantern: 'Passengers’ side', snuffer: 'Snuffer', own: 'Nobody’s side' }[gone.side], 'role']);
      if (!gone && claims[i] && !v.roles) tags.push([`Says ${claims[i]}`, 'says']);
      if (notes[i] && !hidden && !v.roles) tags.push([notes[i], notes[i] === 'Soot' ? 'soot' : 'clean']);
      if (v.vouch[i] != null) tags.push([`Vouches for ${ctx.name(v.vouch[i])}`, 'vouch']);
      if (v.mute.includes(i)) tags.push(['Vote doesn’t count', 'out']);
      if (tally[i]) tags.push([`${tally[i]} vote${tally[i] > 1 ? 's' : ''}`, 'votes']);
      for (const [k, t] of Object.entries(v.me?.picks || {})) if (t === i && !hidden) tags.push([`${ctx.name(Number(k))}’s pick`, 'soot']);
      const now = talks && v.waiting.includes(i), done = !gone && (v.phase === 'night' || v.phase === 'vote') && !v.waiting.includes(i) && !v.mute.includes(i);
      const key = JSON.stringify([tags, can, pick === i, now, done, ctx.name(i), d.seat, v.won]); if (key === p.key) return; p.key = key;
      p.b.className = `social-person${can ? ' can' : ''}${pick === i ? ' picked' : ''}${now ? ' now' : ''}${gone ? ` gone ${gone.how}` : ''}${done ? ' done' : ''}`;
      p.b.setAttribute('aria-disabled', String(!can)); p.b.tabIndex = can ? 0 : -1; p.b.setAttribute('aria-pressed', String(pick === i));
      p.name.textContent = ctx.name(i) + (i === d.seat ? ' (you)' : ''); p.tags.replaceChildren(...tags.map(([t, c]) => el('span', `social-tag ${c}`, t)));
      if (done && !v.won) p.tags.append(el('span', 'social-tag', 'Ready'));
      p.b.setAttribute('aria-label', [p.name.textContent, ...tags.map((t) => t[0]), now ? 'speaking' : '', done ? 'has chosen' : ''].filter(Boolean).join(', '));
    });
  }

  function line() {
    if (d.over) return '';
    const who = v.waiting.filter((i) => i !== d.seat);
    if (v.me && !v.me.alive) return v.gone[d.seat]?.how === 'ashore' ? 'You’re ashore. Watch how it ends.' : 'You’re asleep until the harbour. Watch how it ends.';
    if (v.phase === 'night') {
      if (!choosing()) return who.length ? `Night ${v.day}. ${who.length === 1 ? `${ctx.name(who[0])} is` : `${who.length} people are`} still choosing.` : `Night ${v.day}.`;
      return `Night ${v.day}. ` + ({ purser: 'Whose cabin do you look into?', lamplighter: 'Whose lantern do you tend?', snuffer: v.day > 1 ? 'Whose lantern do you put out?' : 'Nothing can be put out yet. Who might the purser be?' }[v.me.role] || 'Who do you think is a snuffer? Only you will know.');
    }
    if (v.phase === 'vote') return choosing() ? (v.ballot ? `It’s a tie between ${list(v.ballot.map(ctx.name))}. Vote once more.` : 'Who goes ashore? Everybody will see your vote.')
      : v.me && v.mute.includes(d.seat) ? 'You vouched for a snuffer, so your vote doesn’t count today.' : `The vote is on. Waiting for ${who.length > 3 ? `${who.length} people` : list(who.map(ctx.name))}.`;
    const s = v.order[v.at], rest = v.order.length - v.at - 1;
    if (s === d.seat && v.me) return v.phase === 'defence' ? 'You were accused most. What do you say?' : 'Your turn to speak.';
    return v.phase === 'defence' ? `${ctx.name(s)} was accused and may answer.` : `${ctx.name(s)} is speaking. ${rest ? `${rest} more after that, then the vote.` : 'Then comes the vote.'}`;
  }

  const WHY = { vote: (r) => `voted against ${ctx.name(r.y)}, who was innocent (day ${r.d})`, spared: (r) => `didn’t vote for ${ctx.name(r.y)}, a snuffer (day ${r.d})`, word: (r) => `vouched for ${ctx.name(r.y)}, a snuffer`,
    double: (r) => `claims the same role as ${ctx.name(r.y)}`, pushed: (r) => `accused ${ctx.name(r.y)}, who was innocent`, quiet: () => 'never takes a side', me: () => 'is accusing you' };
  let text = null, sayIt = null, more = null, chips = [], confirm = null, extra = null;
  function build(which) {
    built = which; panel.replaceChildren(); text = sayIt = more = confirm = extra = null; chips = [];
    if (which === 'choose') {
      confirm = button('btn btn-primary', '', () => { if (pick != null) go({ type: v.phase, target: pick }); });
      const r = el('div', 'gr-row'); r.append(confirm); extra = button('btn', 'Vote for nobody', () => go({ type: 'vote', target: null })); r.append(extra); panel.append(r);
    } else if (which === 'speak') {
      const f = el('form', 'social-free'); text = el('input', 'input'); text.maxLength = 220; text.placeholder = 'Say it in your own words'; text.setAttribute('aria-label', 'Say it in your own words');
      const b = el('button', 'btn btn-primary', 'Say it'); f.append(text, b);
      f.addEventListener('submit', async (e) => { e.preventDefault(); const t = text.value.trim(); if (!t) return; if (await go({ type: 'say', text: seats(t) }) && text) text.value = ''; });
      const r = el('div', 'social-kinds'); r.setAttribute('role', 'group'); r.setAttribute('aria-label', 'Or pick a statement');
      chips = KINDS.map(([k, t]) => { const c = button('social-chip', t, () => { kind = k; if (!PERSON.has(k)) pick = null; sel = {}; refresh(); }); r.append(c); return [k, c]; });
      more = el('div', 'gr-row social-more'); sayIt = button('btn btn-primary', 'Say this', () => { const m = marks(); if (m) go({ type: 'say', marks: m }); });
      extra = button('btn', 'Say nothing', () => go({ type: 'say', pass: true })); const last = el('div', 'gr-row'); last.append(sayIt, extra);
      panel.append(f, el('p', 'social-or', 'Or pick a statement'), r, more, last);
    }
  }
  function seats(t) {                                                              // names become {3}: people can have any name, the rules only know seats
    t = t.replace(/[{}]/g, '');
    const names = d.seats.map((s, i) => [s.name, i]).filter(([n]) => n).sort((a, b) => b[0].length - a[0].length); if (!names.length) return t;
    const low = new Map(names.map(([n, i]) => [n.toLowerCase(), i]).reverse());
    return t.replace(new RegExp(`(?<![\\p{L}\\p{N}])(?:${names.map(([n]) => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})(?![\\p{L}\\p{N}])`, 'giu'), (m) => `{${low.get(m.toLowerCase())}}`);
  }
  function marks() {
    if (PERSON.has(kind) && pick == null) return null;
    if (kind === 'claim') return [{ k: 'claim', role: sel.role || v.me.role }];
    if (kind === 'found') { const told = v.said.some((x) => x.seat === d.seat && x.marks.some((m) => m.k === 'claim' && m.role === 'purser')); return [...(told ? [] : [{ k: 'claim', role: 'purser' }]), { k: 'found', t: pick, soot: sel.soot !== 'clean' }]; }
    if (kind === 'accuse') return [{ k: 'accuse', t: pick, why: sel.why || '' }];
    return PERSON.has(kind) ? [{ k: kind, t: pick }] : [{ k: kind }];
  }
  function choice(label, options, value, on) {
    const l = el('label', 'social-choice', label), s = el('select', 'select'); for (const [val, t] of options) { const o = el('option', '', t); o.value = val; s.append(o); }
    s.value = value; s.addEventListener('change', () => on(s.value)); l.append(s); return l;
  }
  function drawPanel() {
    const which = choosing() ? 'choose' : speaking() ? 'speak' : ''; if (which !== built) build(which); panel.hidden = !which;
    if (which === 'choose') {
      const vote = v.phase === 'vote', n = pick == null ? '' : pick === d.seat ? 'your own' : `${ctx.name(pick)}’s`;
      confirm.disabled = pick == null || busy; extra.hidden = !vote; extra.disabled = busy;
      confirm.textContent = pick == null ? 'Tap somebody on deck' : vote ? `Vote for ${ctx.name(pick)}` : { purser: `Look into ${n} cabin`, lamplighter: `Tend ${n} lantern`, snuffer: v.day > 1 ? `Put out ${n} lantern` : `Note down ${ctx.name(pick)}` }[v.me.role] || `Note down ${ctx.name(pick)}`;
    } else if (which === 'speak') {
      const turn = v.waiting.includes(d.seat);
      if (kind === 'unvouch' && v.vouch[d.seat] == null) kind = 'accuse';
      for (const [k, c] of chips) { c.classList.toggle('on', k === kind); c.setAttribute('aria-pressed', String(k === kind)); c.hidden = k === 'unvouch' && v.vouch[d.seat] == null; }
      const facts = pick != null && kind === 'accuse' ? v.reasons[pick] || [] : [], key = JSON.stringify([kind, pick, facts]);
      if (more.dataset.key !== key) {
        more.dataset.key = key; more.replaceChildren();
        if (PERSON.has(kind)) more.append(el('span', 'dim', pick == null ? 'Tap the person you mean.' : ctx.name(pick)));
        if (facts.length) { sel.why ??= facts[0].why; more.append(choice('Because this player', [...facts.map((r) => [r.why, WHY[r.why](r)]), ['', 'just feels wrong']], sel.why, (x) => { sel.why = x; })); }
        if (kind === 'claim') more.append(choice('Say you are', Object.keys(v.mix).map((r) => [r, THE[r] + (r === v.me.role ? ' (true)' : '')]), sel.role || v.me.role, (x) => { sel.role = x; }));
        if (kind === 'found') more.append(choice('Say you saw', [['soot', 'soot on their hands'], ['clean', 'clean hands']], sel.soot || 'soot', (x) => { sel.soot = x; }));
        if (kind === 'vouch') more.append(el('span', 'dim', 'If they go ashore and were a snuffer, you lose a vote.'));
      }
      sayIt.disabled = busy || (PERSON.has(kind) && pick == null); extra.hidden = !turn; extra.disabled = busy;
    }
  }

  function drawCard() {
    const me = v.me, key = JSON.stringify([me && [me.role, me.partners, me.notes, me.alive, me.picks], hidden, v.gone, v.mix, d.over]); if (card.dataset.key === key) return; card.dataset.key = key; card.replaceChildren();
    if (me) {
      const top = el('div', 'social-cardtop'); top.append(el('h3', '', 'Your secret role'), button('btn btn-sm btn-ghost', hidden ? 'Show' : 'Hide', () => { hidden = !hidden; refresh(); card.querySelector('button')?.focus(); })); card.append(top);
      const face = el('div', `social-role${hidden ? ' hidden' : ''}`);
      if (hidden) face.append(el('p', 'dim', 'Hidden, in case somebody looks over your shoulder.'));
      else {
        const t = el('div'); t.append(el('b', '', Big(me.role)), el('p', '', JOB[me.role])); face.append(icon(me.role), t);
        const bits = [];
        if (me.partners.length) bits.push(`With you: ${list(me.partners.map((i) => ctx.name(i) + (v.alive[i] ? '' : ' (out)')))}.`);
        for (const a of me.notes) if (a.act !== 'hunch') bits.push(`Night ${a.night}: ` + (a.act === 'read' ? `${ctx.name(a.t)} has ${a.soot ? 'soot on their hands' : 'clean hands'}.` : a.act === 'tend' ? `you tended ${a.t === me.seat ? 'your own' : `${ctx.name(a.t)}’s`} lantern${a.held ? ', and it saved them' : ''}.` : `you wanted to put out ${ctx.name(a.t)}’s lantern.`));
        if (bits.length) { const ul = el('ul'); for (const b of bits) ul.append(el('li', '', b)); face.append(ul); }
      }
      card.append(face);
    }
    const mix = el('p', 'social-mix'); mix.append(el('b', '', 'Aboard at the start: '), Object.entries(v.mix).map(([r, n]) => `${n} ${r}${n > 1 ? 's' : ''}`).join(', ') + '.'); card.append(mix);
  }

  function drawDays() {
    const key = JSON.stringify([v.days, v.gone, d.seats.map((s) => s.name)]); if (lineKey === key) return; lineKey = key;
    const ol = el('ol'); days.replaceChildren(el('h3', '', 'Day by day'), v.days.length ? ol : el('p', 'dim', 'Nothing has happened yet.'));
    for (const x of v.days) {
      const li = el('li'); li.append(el('b', '', `Day ${x.day}`), el('p', '', x.asleep == null ? 'Every lantern stayed lit.' : `${ctx.name(x.asleep)}’s lantern went out.`));
      x.votes.forEach((votes, k) => {
        const by = {}; for (const [i, t] of Object.entries(votes)) (by[t ?? 'x'] ||= []).push(Number(i));
        const t = el('div', 'social-votes'); if (k) t.append(el('small', '', 'Second vote'));
        for (const [to, who] of Object.entries(by).sort((a, b) => (a[0] === 'x') - (b[0] === 'x') || b[1].length - a[1].length)) {
          const r = el('div', 'social-vote'), dots = el('span', 'social-dots'); for (const i of who) { const s = el('i'); s.style.setProperty('--c', color(i)); dots.append(s); }
          r.append(el('span', '', to === 'x' ? 'Nobody' : ctx.name(Number(to))), dots, el('small', '', list(who.map(ctx.name)))); t.append(r);
        }
        li.append(t);
      });
      if (x.votes.length && !(x.day === v.day && v.phase === 'vote')) li.append(el('p', '', x.ashore == null ? 'Nobody went ashore.' : `${ctx.name(x.ashore)} went ashore${v.gone[x.ashore]?.role ? `: ${THE[v.gone[x.ashore].role]}` : ''}.`));
      ol.append(li);
    }
  }

  function drawFeed() {
    const key = d.id + d.seats.map((s) => s.name).join('|'); if (feedKey !== key || v.said.length < feedN) { feedKey = key; feedN = 0; lines.replaceChildren(); }
    if (!v.said.length) { if (!lines.childElementCount) lines.append(el('p', 'dim', 'Nobody has spoken yet.')); return; }
    if (!feedN) lines.replaceChildren();
    const low = lines.scrollHeight - lines.scrollTop - lines.clientHeight < 70 || !feedN;
    for (; feedN < v.said.length; feedN++) {
      const x = v.said[feedN], before = v.said[feedN - 1];
      if (!before || before.day !== x.day) lines.append(el('h4', '', `Day ${x.day}`));
      const p = el('div', `social-line${x.aside ? ' aside' : ''}${x.seat === d.seat ? ' mine' : ''}${x.phase === 'defence' ? ' defence' : ''}${feedN >= v.said.length - 2 && !ctx.still ? ' fresh' : ''}`); p.style.setProperty('--c', color(x.seat));
      const strong = x.marks.some((m) => m.k === 'accuse' || (m.k === 'found' && m.soot)) ? 'Accusation' : x.marks.some((m) => m.k === 'vouch') ? 'Promise' : x.marks.some((m) => m.k === 'claim') ? 'Claim' : '';
      const name = el('b', '', ctx.name(x.seat)); if (x.aside || x.phase === 'defence' || strong) name.append(el('small', '', [x.phase === 'defence' ? 'answering' : x.aside ? 'in between' : '', strong.toLowerCase()].filter(Boolean).join(', ')));
      p.append(name, el('span', x.text ? '' : 'dim', x.text ? say(x.text) : 'Says nothing.')); lines.append(p);
    }
    if (low) lines.scrollTop = lines.scrollHeight;
  }

  function drawEnd() {
    end.hidden = !v.roles; act.hidden = !!v.roles; if (!v.roles) { endKey = ''; return; }
    const key = JSON.stringify([d.id, v.roles, d.seats.map((s) => s.name)]); if (key === endKey) return; endKey = key;
    end.replaceChildren(el('h3', '', { lantern: 'The lanterns reach the festival', snuffer: 'The ferry went dark' }[v.won])); const grid = el('div', 'social-reveal');
    const win = d.result?.winners || [];
    v.roles.map((r, i) => i).sort((a, b) => win.includes(b) - win.includes(a) || v.scores[b].total - v.scores[a].total).forEach((i) => {
      const r = v.roles[i], c = el('article', `social-was${win.includes(i) ? ' won' : ''}`); c.style.setProperty('--c', color(i));
      const t = el('div', 'social-wastop'), n = el('div'); n.append(el('b', '', ctx.name(i)), el('span', '', Big(r) + (win.includes(i) ? ', won' : ''))); t.append(icon(r), n, el('strong', '', `${v.scores[i].total} point${v.scores[i].total === 1 ? '' : 's'}`)); c.append(t);
      const did = v.acts.filter((a) => a.seat === i).map((a) => `Night ${a.night}: ` + { read: `looked in on ${ctx.name(a.t)}, ${a.soot ? 'soot' : 'clean'}`, tend: `tended ${a.t === i ? 'their own' : `${ctx.name(a.t)}’s`} lantern${a.held ? ' and saved it' : ''}`, snuff: `wanted ${ctx.name(a.t)}’s lantern out`,
        hunch: r === 'snuffer' ? `took ${ctx.name(a.t)} for the purser` : `suspected ${ctx.name(a.t)}` }[a.act]);
      const ul = el('ul'); for (const x of did) ul.append(el('li', '', x)); c.append(ul); grid.append(c);
    });
    end.append(grid);
  }

  function tick(x) {
    const s = x.left?.(); clock.hidden = s == null || d.over || d.status !== 'playing'; if (!clock.hidden) { clock.textContent = `${Math.ceil(s)} s left`; clock.classList.toggle('late', s < 10); }
  }
  function refresh() {
    if (!v) return;
    const now = `${v.phase}:${v.day}:${v.at}:${!!v.ballot}`; if (now !== stage) { const was = stage.split(':')[0]; stage = now; if (was !== v.phase || v.phase !== 'talk' || pick != null && !v.alive[pick]) { pick = null; sel = {}; } }
    if (pick != null && !allowed(pick)) pick = null;
    scene.classList.toggle('night', v.phase === 'night'); scene.classList.toggle('dark', v.won === 'snuffer');
    when.textContent = v.won ? 'The end of the trip' : `${v.phase === 'night' ? 'Night' : 'Day'} ${v.day} of ${v.limit}`; aboard.textContent = `${v.alive.filter(Boolean).length} still aboard`;
    todo.textContent = line(); drawPeople(); drawPanel(); drawCard(); drawDays(); drawFeed(); drawEnd(); tick(d);
  }
  return {
    draw(next) {
      d = next; v = d.view; if (people.length !== v.n) { deck.replaceChildren(); cast(v.n); }
      scene.style.setProperty('--n', v.n); refresh();
      for (const x of d.news) {
        const p = people[x.seat];
        if (x.what === 'asleep' || x.what === 'ashore') { ctx.sound(x.what === 'asleep' ? 'bad' : 'take'); if (p && !ctx.still) { p.b.classList.add('leaving'); setTimeout(() => p.b.classList.remove('leaving'), 1600); } }
        else if (x.what === 'dawn') ctx.sound('good'); else if (x.what === 'say') ctx.sound('card'); else if (x.what === 'votes' || x.what === 'pick') ctx.sound('place');
      }
    },
    tick,
    close() {},
  };
}
