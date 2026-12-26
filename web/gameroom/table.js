/* One table in the Game Room: whoever sits there, the game in the middle, what's said and what happened. The same for you
 * (web/gameroom/page.js) and for an invited guest (web/gameroom/play.html); only the door to the server differs.
 *
 * A game's own part is web/gameroom/games/<id>.js (and <id>.css beside it):
 *
 *   export default function (box, ctx) { return { draw(d), close() } }
 *
 *   draw(d) is called with every change, often with nothing new for you, so keep what the player is doing (a half-made
 *   choice, focus, a stroke) and only rebuild what changed. d is the match as this pair of eyes may see it:
 *     d.view    the game's view() from Python        d.opts    the options it was started with
 *     d.seat    whose view it is (null: watching)    d.can     may you act right now?
 *     d.seats   [{name, who, kind, team, mode, level}]          d.turn  the seats that may act
 *     d.free    may you act although nobody waits for you (a remark, a note)? See Game.free
 *     d.over    is it over?   d.result {winners, why, scores}   d.status "playing" | "paused" | "waiting" | "over" | "stopped"
 *     d.left()  seconds until time runs out, or null: call it whenever you draw a clock
 *     d.news    the log lines that are new since the last draw: [{what, text, seat, data, big}], for animation and sound
 *   ctx:
 *     ctx.act(action) -> Promise<true | false>       false: refused, and the player has been told why
 *     ctx.el(tag, className, text) ctx.svg(markup)   build with these; text from people never goes through innerHTML
 *     ctx.name(seat) ctx.face(seat, size) ctx.tell(text)  ctx.sound('place'|'take'|'card'|'dice'|'good'|'bad'|'tick'|'win'|'lose')
 *     ctx.still     true when the person asked for less motion
 *
 * Size: the table makes the whole part bigger or smaller (CSS zoom) until it fills the window, and gives it --gr-h, the height it
 * has, in its own pixels (unset on a phone, where the page scrolls). So don't use vh; a board that can be any size uses --gr-h and
 * is named in BOARDS. A length from getBoundingClientRect() is on the screen: divide it by ctx.zoom before using it as px.
 *
 * Rules for a game's part: everything works with a mouse, a finger and the keyboard (real buttons, visible focus, 40 px or
 * more to touch); it fits a 360 px wide phone and a big screen; colours come from the app's variables (--bg, --bg-elev,
 * --bg-inset, --bg-hover, --border, --text, --text-dim, --accent, --accent-2, --success, --warn, --error and the seat colours
 * --seat-0 ... --seat-7) so that light, dark and seasonal themes work; nothing is told by colour alone; class names start
 * with the game's id. It says in one line what you're to do now. */

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const svg = (markup) => { const t = document.createElement('template'); t.innerHTML = markup.trim(); return t.content.firstElementChild; };
const button = (cls, text, on) => { const b = el('button', cls, text); b.type = 'button'; b.addEventListener('click', on); return b; };
export { el, svg, button };

export function needSheet(href, then) {
  if ([...document.styleSheets].some((s) => s.href && s.href.includes(href)) || document.querySelector(`link[href="${href}"]`)) return;
  const l = el('link'); l.rel = 'stylesheet'; l.href = href; if (then) l.onload = then; document.head.appendChild(l);
}

/* ---- faces ---- */
const LUMI = { calm: 'neutral', think: 'curious', glad: 'happy', win: 'smug', oops: 'surprised', lose: 'sad', cross: 'annoyed', talk: 'greeting' };
const LUX = { calm: 'lux-gaming', think: 'lux-thinking', glad: 'lux-happy', win: 'lux-smug', oops: 'lux-surprised', lose: 'lux-angry', cross: 'lux-annoyed', talk: 'lux-greeting' };
const BOT = { easy: '<path d="M9 21q3 2 6 0"/><circle cx="8" cy="15" r="1.4"/><circle cx="16" cy="15" r="1.4"/>',
  medium: '<path d="M9 20h6"/><rect x="6.5" y="13.5" width="3" height="3"/><rect x="14.5" y="13.5" width="3" height="3"/>',
  hard: '<path d="M8 20l2-1 2 1 2-1 2 1"/><path d="M6.5 13l4 2M17.5 13l-4 2"/>' };
export function face(seat, mood = 'calm', size = 40) {
  const f = el('span', 'gr-face'); f.style.width = f.style.height = `${size}px`;
  if (seat.who === 'lumi' || seat.who === 'lux') {
    const i = el('img'); i.alt = ''; i.src = `/web/stickers/${(seat.who === 'lux' ? LUX : LUMI)[mood]}.webp`; i.draggable = false;
    f.append(i); f.classList.add(seat.who);
  } else if (seat.kind === 'bot') {
    f.append(svg(`<svg viewBox="0 0 24 28" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 8V4"/><circle cx="12" cy="3" r="1.3"/><rect x="3.5" y="8" width="17" height="16" rx="4.5"/>${BOT[seat.level] || BOT.medium}</svg>`));
    f.classList.add('bot');
  } else { f.textContent = seat.kind === 'open' ? '+' : (seat.name || '?').slice(0, 1).toUpperCase(); f.classList.add('person'); }
  return f;
}

/* ---- sounds, made here: no files ---- */
let audio = null;
export const mute = { get on() { try { return localStorage.getItem('lumi-gameroom-mute') === '1'; } catch { return false; } },
  set on(v) { try { localStorage.setItem('lumi-gameroom-mute', v ? '1' : '0'); } catch { /* fine */ } } };
const NOTES = { place: [[330, 0, .05]], take: [[260, 0, .05], [190, .05, .08]], card: [[520, 0, .03], [610, .03, .03]], good: [[523, 0, .08], [784, .08, .14]],
  bad: [[220, 0, .1], [175, .1, .16]], tick: [[880, 0, .025]], win: [[523, 0, .1], [659, .1, .1], [784, .2, .1], [1047, .3, .3]], lose: [[392, 0, .14], [330, .14, .14], [262, .28, .3]] };
export function sound(kind) {
  if (mute.on || document.hidden) return;
  try {
    audio ||= new (window.AudioContext || window.webkitAudioContext)();
    if (audio.state === 'suspended') { audio.resume(); if (audio.state === 'suspended') return; }
    const t = audio.currentTime;
    if (kind === 'dice') {
      for (let i = 0; i < 5; i++) {
        const b = audio.createBuffer(1, 900, audio.sampleRate), d = b.getChannelData(0);
        for (let j = 0; j < d.length; j++) d[j] = (Math.random() * 2 - 1) * (1 - j / d.length) ** 3;
        const s = audio.createBufferSource(), g = audio.createGain(); s.buffer = b; g.gain.value = .16; s.connect(g).connect(audio.destination); s.start(t + i * .06 + Math.random() * .02);
      }
      return;
    }
    for (const [hz, at, len] of NOTES[kind] || []) {
      const o = audio.createOscillator(), g = audio.createGain(); o.type = 'triangle'; o.frequency.value = hz;
      g.gain.setValueAtTime(0, t + at); g.gain.linearRampToValueAtTime(.09, t + at + .008); g.gain.exponentialRampToValueAtTime(.0008, t + at + len + .05);
      o.connect(g).connect(audio.destination); o.start(t + at); o.stop(t + at + len + .08);
    }
  } catch { /* no sound then */ }
}

/* ---- as big as the window lets it be ---- */
const BOARDS = new Set(['chess', 'battleship', 'ultimate', 'drawing']);         // these grow by themselves; only their text needs help
const ZOOMS = typeof CSS !== 'undefined' && CSS.supports?.('zoom', '1.5');
const kept = (key) => { try { return localStorage.getItem(key) === '1'; } catch { return false; } };
const keep = (key, on) => { try { localStorage.setItem(key, on ? '1' : '0'); } catch { /* fine */ } };

const HOW = { helped: 'with the engine', fumble: 'at random', lent: 'moved by the computer' };
const ICONS = {
  chat: 'M4 5h16v11H10l-4.500 4v-4H4z', nochat: 'M4 5h16v11H10l-4.500 4v-4H4zM3 3l18 18', full: 'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5', small: 'M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5',
  sound: 'M4 10v4h3.500l4.500 4V6L7.500 10zM15.500 9a4 4 0 0 1 0 6M18 6.500a8 8 0 0 1 0 11', mute: 'M4 10v4h3.500l4.500 4V6L7.500 10zM16 9.500l5 5M21 9.500l-5 5', back: 'M15 5l-7 7 7 7',
};
const still = matchMedia('(prefers-reduced-motion: reduce)');

/** door: { get(since) -> Promise<match>, post(body) -> Promise<match>, guest, game(id) -> library entry, leave(), open(matchId) } */
export function mountTable(root, door) {
  needSheet('/web/gameroom/gameroom.css');
  let d = null, part = null, partBox = null, seen = 0, closed = false, tab = 'talk', peek = null, gotAt = 0, first = true, fails = 0;
  root.replaceChildren();
  const top = el('div', 'gr-top'), seats = el('ol', 'gr-seats'), note = el('div', 'gr-note'), mid = el('div', 'gr-mid'), side = el('aside', 'gr-side');
  seats.setAttribute('aria-label', 'Players'); note.setAttribute('role', 'status');
  const wrap = el('div', 'gr-table'); const main = el('div', 'gr-main'); main.append(note, mid); wrap.append(top, main, side); root.append(wrap);

  /* the size of everything: see "Size" at the top */
  let zoom = 1, shape = '';
  function fit(grow = true) {
    if (closed || !partBox) return;
    const wide = matchMedia('(min-width:981px)').matches, ui = wide && ZOOMS ? Math.min(1.6, Math.max(1, Math.min(innerWidth / 1700, innerHeight / 950))) : 1;
    for (const x of [top, side, note]) x.style.zoom = ui === 1 ? '' : ui.toFixed(3);
    const set = (k) => { zoom = k; partBox.style.zoom = k === 1 ? '' : k.toFixed(3); if (wide) partBox.style.setProperty('--gr-h', `${Math.floor(mid.clientHeight / k)}px`); else partBox.style.removeProperty('--gr-h'); };
    if (!wide || !ZOOMS) { set(1); return; }
    const w = mid.clientWidth, h = mid.clientHeight; if (!w || !h) return;
    const over = () => { part?.resize?.(); const r = partBox.getBoundingClientRect(); return Math.max(r.height / h, partBox.scrollWidth / Math.max(1, partBox.clientWidth)); };
    let k = zoom;
    if (grow) { k = Math.min(w / 800, h / 560); if (BOARDS.has(partBox.dataset.game)) k = 1 + (k - 1) * .45; k = Math.min(2.6, Math.max(1, k)); }
    set(k);
    for (let i = 0; i < 9 && k > .85 && over() > 1.004; i++) { k = Math.max(.85, k * Math.min(.97, Math.max(.8, 1 / Math.sqrt(over())))); set(k); }
    if (k < 1 && over() > 1.06) set(1);                                                     // too much for this window even when small: keep it readable and scroll
  }
  const sized = new ResizeObserver(() => fit()); sized.observe(mid);

  /* talk and log */
  const tabs = el('div', 'gr-tabs'); tabs.setAttribute('role', 'tablist');
  const talkTab = button('gr-tab', 'Table talk', () => show('talk')), logTab = button('gr-tab', 'Moves', () => show('log')), ruleTab = button('gr-tab', 'Rules', () => show('rules'));
  for (const t of [talkTab, logTab, ruleTab]) t.setAttribute('role', 'tab');
  tabs.append(talkTab, logTab, ruleTab);
  const talk = el('div', 'gr-talk'), log = el('ol', 'gr-log'), rules = el('div', 'gr-rules'); talk.setAttribute('aria-live', 'polite');
  const form = el('form', 'gr-say'), input = el('input', 'input'), send = el('button', 'btn btn-sm', 'Say');
  input.maxLength = 300; input.placeholder = 'Say something at the table'; input.setAttribute('aria-label', 'Say something at the table'); form.append(input, send);
  form.addEventListener('submit', async (e) => { e.preventDefault(); const t = input.value.trim(); if (!t) return; input.value = ''; if (!await post({ do: 'say', text: t })) input.value = t; });
  side.append(tabs, talk, log, rules, form);
  function show(which) {
    tab = which;
    for (const [n, b, x] of [['talk', talkTab, talk], ['log', logTab, log], ['rules', ruleTab, rules]]) { b.classList.toggle('on', n === which); b.setAttribute('aria-selected', String(n === which)); x.hidden = n !== which; }
    form.hidden = which !== 'talk';
  }
  show('talk');
  const aside = () => wrap.classList.toggle('alone', kept('lumi-gameroom-alone')); aside();
  const icon = (name, label, on, cls = '') => { const b = button(`btn btn-sm btn-ghost gr-icon ${cls}`, '', on); paint(b, name, label); return b; };
  const paint = (b, name, label) => { b.replaceChildren(svg(`<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${ICONS[name]}"/></svg>`)); b.setAttribute('aria-label', label); b.title = label; };
  const chatIcon = (b) => (kept('lumi-gameroom-alone') ? paint(b, 'nochat', 'Show chat') : paint(b, 'chat', 'Hide chat'));
  const soundIcon = (b) => (mute.on ? paint(b, 'mute', 'Turn the sound on') : paint(b, 'sound', 'Turn the sound off'));
  const full = () => { const b = top.querySelector('.gr-full'); if (b) document.fullscreenElement ? paint(b, 'small', 'Leave full screen') : paint(b, 'full', 'Full screen'); };
  document.addEventListener('fullscreenchange', full);

  const tell = (text, bad) => {
    const t = el('div', 'gr-toast' + (bad ? ' bad' : ''), text); t.setAttribute('role', bad ? 'alert' : 'status'); root.querySelector('.gr-toast')?.remove(); wrap.append(t);
    setTimeout(() => t.remove(), 4200);
  };
  async function post(body) {
    try { const r = await door.post(body); if (closed) return true; if (r && r.v != null && (!d || r.id === d.id)) take(r); else if (r && r.id && r.v != null) door.open(r.id); return true; }
    catch (e) { if (!closed) { tell(e.message, true); sound('bad'); } return false; }
  }

  /* moods come from what happened in the match, never from a timer or a dice roll */
  function mood(i) {
    const s = d.seats[i];
    if (d.busy === s.who) return 'think';
    if (d.status === 'over') return d.result.winners.includes(i) ? 'win' : d.result.winners.length || d.coop ? 'lose' : 'calm';
    const last = [...d.lines].reverse().find((x) => x.kind === 'event' && x.big > 0);
    if (last && d.lines.length && d.lines[d.lines.length - 1].n - last.n < 6 && last.seat != null) return last.seat === i || d.seats[last.seat].team === s.team ? 'glad' : last.big > 1 ? 'cross' : 'oops';
    return 'calm';
  }
  function drawSeats() {
    seats.classList.toggle('many', d.seats.length + d.watching.length > 3);
    seats.replaceChildren(...d.seats.map((s, i) => {
      const li = el('li', 'gr-seat'); li.style.setProperty('--seat', `var(--seat-${i})`);
      if (d.turn.includes(i) && d.status === 'playing') { li.classList.add('turn'); li.setAttribute('aria-current', 'true'); }
      const won = d.status === 'over' && d.result.winners.includes(i); if (won) li.classList.add('won');
      const text = el('div'); text.append(el('b', '', s.name + (i === d.seat && s.kind !== 'human' ? ' (you)' : '')));
      const bits = [];
      if (new Set(d.seats.map((x) => x.team)).size < d.seats.length && !d.coop) bits.push(`Team ${s.team + 1}`);
      if (s.kind === 'bot') bits.push(`computer, ${s.level}`); if (s.kind === 'sister') bits.push({ pro: 'game brain', assist: 'uses the engine' }[s.mode] || 'thinks for herself'); if (s.kind === 'guest') bits.push('guest');
      if (i === d.seat) bits.push('you');
      if (d.busy === s.who && s.kind === 'sister') bits.splice(0, bits.length, d.waking ? 'waking up…' : 'thinking…');
      if (bits.length) text.append(el('small', '', bits.join(', ')));
      li.append(face(s, mood(i), 46), text); if (s.mode === 'pro') li.title = `A program that only plays ${door.game(d.game)?.name || 'this game'} picks her moves. What she says is her own.`;
      if (won && !d.coop) li.append(el('span', 'gr-won', 'Won'));
      if (d.host && s.kind === 'open') li.append(button('btn btn-sm', 'Add a computer', () => post({ do: 'sit', seat: i, who: { who: 'bot', level: 'medium' } })));
      return li;
    }), ...d.watching.filter((w) => !d.seats.some((s) => s.who === w)).map((w) => {
      const li = el('li', 'gr-seat watching'), text = el('div'); text.append(el('b', '', w === 'lux' ? 'Lux' : 'Lumi'), el('small', '', d.busy === w ? 'about to say something' : 'watching'));
      li.append(face({ who: w }, d.busy === w ? 'think' : 'talk', 38), text); return li;
    }));
  }

  function drawTop() {
    wrap.dataset.game = d.game;
    const g = door.game(d.game) || { name: d.game }; const acts = el('div', 'gr-acts');
    const mine = d.seat != null || d.host;
    if (d.peeks) {
      const sel = el('select', 'select'); sel.setAttribute('aria-label', 'Whose hand to look into');
      for (const [v, t] of [['', 'What everybody sees'], ...d.seats.map((s, i) => [String(i), `What ${s.name} sees`])]) { const o = el('option', '', t); o.value = v; sel.append(o); }
      sel.value = peek == null ? '' : String(peek); sel.addEventListener('change', () => { peek = sel.value === '' ? null : Number(sel.value); drawPart([]); }); acts.append(sel);
    }
    if (mine && d.status === 'playing') acts.append(button('btn btn-sm', 'Pause', () => post({ do: 'pause' })));
    if (mine && d.status === 'paused') acts.append(button('btn btn-sm btn-primary', 'Resume', () => post({ do: 'resume' })));
    if (d.seat == null && d.status !== 'over' && d.status !== 'stopped' && !door.guest) { const b = button('btn btn-sm', 'Join the next round', () => post({ do: 'next' })); acts.append(b); }
    if (d.status === 'over' || d.status === 'stopped') {
      if (d.rematch) acts.append(button('btn btn-sm btn-primary', 'Go to the rematch', () => door.open(d.rematch)));
      else if (mine && !door.guest && !d.night) acts.append(button('btn btn-sm btn-primary', 'Rematch', () => post({ do: 'rematch' })));
    } else if (!door.guest) {
      if (d.host) acts.append(button('btn btn-sm', 'Invite', invite));
      if (d.seat != null || d.host) acts.append(button('btn btn-sm btn-danger', d.seat != null ? 'Leave' : 'Stop', leave));
    }
    const tools = el('div', 'gr-tools'), chat = icon('chat', '', () => { keep('lumi-gameroom-alone', !kept('lumi-gameroom-alone')); aside(); chatIcon(chat); }, 'gr-chat'); chatIcon(chat); tools.append(chat);
    if (document.fullscreenEnabled) tools.append(icon(document.fullscreenElement ? 'small' : 'full', document.fullscreenElement ? 'Leave full screen' : 'Full screen', () => { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen().catch(() => tell('Your browser didn’t allow full screen.', true)); }, 'gr-full'));
    const snd = icon('sound', '', () => { mute.on = !mute.on; soundIcon(snd); }); soundIcon(snd); tools.append(snd); acts.append(tools);
    const head = el('div', 'gr-title'); if (!door.guest) head.append(icon('back', 'Back to the Game Room', () => door.leave(), 'gr-back'));
    head.append(el('h2', '', g.name)); top.replaceChildren(head, seats, acts);
    rules.replaceChildren(el('p', '', g.rules || ''), ...(g.spoken ? [el('p', 'dim', `You can say a move too: “${g.spoken}”.`)] : []),
      ...(g.options || []).map((o) => el('p', 'dim', `${o.label}: ${(o.choices.find((c) => c[0] === d.opts[o.key]) || ['', ''])[1]}`)));
  }
  function leave() {
    const box = el('div', 'gr-ask'); box.setAttribute('role', 'alertdialog'); box.setAttribute('aria-label', 'Leave the match');
    const others = d.seats.some((s, i) => i !== d.seat && s.kind !== 'bot' && s.kind !== 'open');
    box.append(el('p', '', d.seat != null && others ? 'Leave the match? A computer takes your seat and they play on.' : 'Stop the match? It won’t count for anybody.'));
    const row = el('div', 'gr-row'); const no = button('btn', 'Keep playing', () => box.remove());
    row.append(button('btn btn-danger', d.seat != null ? 'Leave' : 'Stop it', async () => { box.remove(); if (await post({ do: d.seat != null ? 'leave' : 'stop' })) door.leave(); }), no); box.append(row); wrap.append(box); no.focus();
    box.addEventListener('keydown', (e) => { if (e.key === 'Escape') box.remove(); });
  }
  async function invite() {
    try {
      const r = await door.post({ do: 'invite' }); const box = el('div', 'gr-ask'); box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', 'Invite somebody');
      const base = r.origins[0] || location.origin, link = `${base}/web/gameroom/play.html#${r.key}`, f = el('input', 'input'); f.readOnly = true; f.value = link; f.setAttribute('aria-label', 'Invitation link');
      box.append(el('p', '', 'Send this link to one person. They can play or watch at this table for a day, and see nothing else of Lumi.'), f);
      if (!r.origins.length) box.append(el('p', 'dim', 'Lumi has no address outside this PC yet, so the link only opens here. Set up phone access in Settings to invite people elsewhere.'));
      const row = el('div', 'gr-row'); row.append(button('btn btn-primary', 'Copy the link', async (e) => { try { await navigator.clipboard.writeText(link); e.target.textContent = 'Copied'; } catch { f.select(); } }), button('btn', 'Close', () => box.remove()));
      box.append(row); wrap.append(box); f.select();
      box.addEventListener('keydown', (e) => { if (e.key === 'Escape') box.remove(); });
    } catch (e) { tell(e.message, true); }
  }

  function drawNote() {
    const n = d.status; note.className = 'gr-note'; note.replaceChildren();
    if (n === 'paused') note.append(el('b', '', 'Paused.'), el('span', '', d.pause_why || 'Nothing moves until you resume.'));
    else if (n === 'waiting') note.append(el('b', '', 'Waiting for a player.'), el('span', '', d.host ? 'Invite somebody, or give the free seat to a computer.' : 'The match starts when every seat is taken.'));
    else if (n === 'stopped') note.append(el('b', '', 'Stopped.'), el('span', '', 'This one doesn’t count.'));
    else if (n === 'over') { note.classList.add('over'); note.append(el('b', '', [...d.lines].reverse().find((x) => x.end)?.text || 'Over.'));
      const got = Object.entries(d.result.feats || {}).filter(([, a]) => a.length), alone = got.length === 1 && d.result.winners.length === 1 && d.result.winners[0] === Number(got[0][0]);
      for (const [i, a] of got) { const p = el('span', 'gr-got', alone ? '' : `${d.seats[i].name} `); for (const x of a) p.append(el('i', '', x)); note.append(p); } }
    note.hidden = !note.childElementCount;
  }
  function near(box) { return box.scrollHeight - box.scrollTop - box.clientHeight < 60; }
  function drawLines(fresh) {
    for (const x of fresh) {
      const box = x.kind === 'talk' ? talk : log, low = near(box);
      if (x.kind === 'talk') {
        const p = el('div', 'gr-line' + (x.who ? ` ${x.who}` : '')); const i = d.seats.findIndex((s) => s.name === x.name); if (i >= 0) p.style.setProperty('--seat', `var(--seat-${i})`);
        p.append(el('b', '', x.name), el('span', '', x.text)); talk.append(p);
      } else {
        const li = el('li', x.kind === 'note' ? 'note' : x.big > 1 ? 'big' : ''); if (x.seat != null) li.style.setProperty('--seat', `var(--seat-${x.seat})`);
        li.append(el('span', '', x.text)); if (HOW[x.how]) li.append(el('small', '', HOW[x.how])); log.append(li);
      }
      while (box.childElementCount > 160) box.firstElementChild.remove();
      if (low || first) box.scrollTop = box.scrollHeight;
    }
    if (!talk.childElementCount) { if (!talk.dataset.empty) { talk.dataset.empty = '1'; } }
    if (tab !== 'talk' && fresh.some((x) => x.kind === 'talk')) talkTab.classList.add('new'); if (tab === 'talk') talkTab.classList.remove('new');
  }

  function forPart(news) {
    const at = gotAt, left = d.left, on = d.status === 'playing';
    const eyes = d.peeks && peek != null ? { view: d.peeks[peek], seat: peek } : { view: d.view, seat: d.seat };
    return { ...d, ...eyes, over: d.status === 'over', left: () => (left == null ? null : Math.max(0, left - (on ? (performance.now() - at) / 1000 : 0))), news };
  }
  async function drawPart(news) {
    const id = d.game;
    if (!partBox || partBox.dataset.game !== id) {
      part?.close?.(); part = null; partBox = el('div', `gr-part ${id}`); partBox.dataset.game = id; mid.replaceChildren(partBox); needSheet(`/web/gameroom/games/${id}.css`, () => fit());
      const box = partBox;
      try {
        const m = await import(`/web/gameroom/games/${id}.js`); if (closed || box !== partBox) return;
        part = m.default(box, { act: (action) => post({ do: 'act', action }), el, svg, button, name: (i) => d.seats[i]?.name || '', face: (i, size) => face(d.seats[i], mood(i), size), tell, sound, get still() { return still.matches; }, get zoom() { return zoom; } });
      } catch (e) { console.error(e); box.replaceChildren(el('p', 'gr-note', 'This game’s board couldn’t be loaded. Reload the page.')); return; }
    }
    if (part) { try { part.draw(forPart(news)); } catch (e) { console.error('[gameroom]', id, e); }
      const now = `${id}/${d.status}/${d.view?.stage ?? d.view?.phase ?? ''}`; fit(now !== shape); shape = now; }
  }

  function take(next) {
    if (d && next.id === d.id && next.v < d.v) return;                       // an older answer that came late
    const before = d; d = next; gotAt = performance.now(); d.host = !door.guest && !!next.host;
    const fresh = d.lines.filter((x) => x.n > seen); if (fresh.length) seen = fresh[fresh.length - 1].n;
    drawTop(); drawSeats(); drawNote(); drawLines(fresh);
    if (!first) {
      if (before.status !== 'over' && d.status === 'over') sound(d.seat == null || d.result.winners.includes(d.seat) ? 'win' : 'lose');
    }
    drawPart(first ? [] : fresh.filter((x) => x.kind === 'event')); first = false; door.changed?.(d);
  }
  (async function follow() {
    while (!closed) {
      try { const r = await door.get(d ? d.v : ''); if (closed) return; fails = 0; wrap.classList.remove('lost'); if (!d || r.id !== d.id) { if (d) { seen = 0; first = true; talk.replaceChildren(); log.replaceChildren(); } d = null; take(r); } else if (r.v !== d.v) take(r); }
      catch (e) {
        if (closed) return;
        if (!d || e.status === 403 || e.status === 401) { note.hidden = false; note.className = 'gr-note'; note.replaceChildren(el('b', '', 'Can’t open this table.'), el('span', '', e.message), ...(door.guest ? [] : [button('btn btn-sm', 'Back to the Game Room', () => door.leave())])); if (e.status === 403 || e.status === 401 || e.status === 400 || e.status === 404) return; }
        wrap.classList.add('lost'); fails++; await new Promise((r) => setTimeout(r, Math.min(8000, 500 * 2 ** fails)));
      }
    }
  })();
  const pulse = setInterval(() => { if (d && d.left != null && d.status === 'playing' && part) part.tick?.(forPart([])); }, 250);
  return { close() { closed = true; clearInterval(pulse); sized.disconnect(); document.removeEventListener('fullscreenchange', full); part?.close?.(); root.replaceChildren(); }, get match() { return d; } };
}
