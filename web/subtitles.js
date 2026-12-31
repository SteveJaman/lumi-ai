/* Live subtitles for what plays on this PC (modules/live_translate.py), once for the whole page: the player
 * (web/media_player.js) and the "any sound on this PC" window (web/watch_page.js) both show these lines.
 *
 * Languages, mode and what is listened to are kept by Lumi (data/tasks/subtitles.json); size, place and darkness are this
 * browser's. A line keeps its element while it grows, so nothing flickers, and the strip keeps its height, so nothing jumps.
 * YouTube and Twitch don't allow anything on top of their players, so the strip goes above or below the picture.
 * What was heard is written with textContent and goes nowhere else. */

const CSS = `
.subs { display:flex; flex-direction:column; justify-content:flex-end; gap:4px; box-sizing:border-box; padding:6px 16px 8px; text-align:center; color:#fff; background:rgba(7,9,13,var(--subs-dark, 1)); overflow:hidden; }
.subs p { margin:0; font-size:calc(var(--subs-size, 18px) * .78); line-height:1.32; color:#c9ced8; overflow-wrap:anywhere; text-wrap:balance; }
.subs .subs-now { font-size:var(--subs-size, 18px); font-weight:600; color:#fff; }
.subs .subs-who { font-weight:700; font-style:normal; }
.sset-row input[type=text] { min-width:0; width:210px; min-height:36px; padding:0 10px; border:1px solid var(--border, #333); border-radius:9px; background:var(--bg-elev, #14171d); color:var(--text, #fff); font:inherit; font-size:13.5px; }
.subs .subs-wait { color:#aab1bf; font-weight:500; } .subs .subs-unsure { font-style:italic; color:#d8c9a0; } .subs .subs-bad { color:#ffb1b1; }
.subs[data-dark=soft], .subs[data-dark=light] { text-shadow:0 0 3px #000, 0 1px 2px #000; }
.sset { position:fixed; inset:auto; margin:0; box-sizing:border-box; width:min(400px, calc(100vw - 16px)); max-height:min(640px, calc(100vh - 16px)); overflow-y:auto; padding:16px; border:1px solid var(--border, #333); border-radius:14px; background:var(--bg-elev, #14171d); color:var(--text, #fff); box-shadow:0 14px 40px rgba(0,0,0,.4); font-size:14px; }
.sset h2 { margin:0; font-size:16px; font-weight:650; } .sset h3 { margin:0 0 8px; font-size:13.5px; font-weight:650; }
.sset section { padding:14px 0 0; } .sset p { margin:4px 0 0; font-size:13px; line-height:1.45; color:var(--text-dim, #aaa); }
.sset .sset-err { color:var(--danger, #ff9b9b); }
.sset-row { display:flex; align-items:center; justify-content:space-between; gap:12px; min-height:40px; } .sset-row select { min-width:0; max-width:210px; min-height:36px; padding:0 10px; border:1px solid var(--border, #333); border-radius:9px; background:var(--bg-elev, #14171d); color:var(--text, #fff); font:inherit; font-size:13.5px; }
.sset-row input[type=checkbox], .sset-know input { width:18px; height:18px; margin:0; accent-color:var(--accent); }
.sset-modes { display:grid; gap:2px; } .sset-modes label { display:grid; grid-template-columns:20px 1fr; gap:0 10px; align-items:start; padding:7px 8px; border-radius:9px; cursor:pointer; } .sset-modes label:has(:checked) { background:var(--accent-bg, rgba(255,255,255,.1)); }
.sset-modes input { margin:2px 0 0; width:16px; height:16px; accent-color:var(--accent); } .sset-modes span { font-weight:600; } .sset-modes small { grid-column:2; font-size:12.5px; line-height:1.4; color:var(--text-dim, #aaa); }
.sset-know { display:flex; flex-wrap:wrap; gap:4px 16px; } .sset-know label { display:flex; align-items:center; gap:7px; min-height:32px; cursor:pointer; }
.sset :focus-visible { outline:2px solid var(--accent, #fff); outline-offset:1px; }
.sset button { min-height:38px; padding:0 14px; border:1px solid var(--border, #333); border-radius:9px; background:none; color:inherit; font:inherit; font-weight:600; cursor:pointer; } .sset button.first { border-color:transparent; background:var(--accent); color:var(--accent-ink, #07090d); } .sset button:disabled { opacity:.6; cursor:default; }
.sset progress { width:100%; height:8px; accent-color:var(--accent); }
@media (max-width:760px) { .sset label, .sset-row { min-height:44px; } .sset button, .sset-row select { min-height:44px; } }
`;
const MODES = [
  ['auto', 'Automatic', 'Appear when a language you don’t understand is spoken.'],
  ['always', 'Always on', 'Every line: translated, or as said when you understand it.'],
  ['original', 'Original', 'What is said, in its own language.'],
  ['translated', 'Translated', 'Only the translation.'],
  ['bilingual', 'Bilingual', 'The translation with the original under it.'],
  ['off', 'Off', 'Nothing is listened to.'],
];
const SIZES = { s: 15, m: 18, l: 24, xl: 32 }, DARK = { solid: 1, soft: 0.75, light: 0.5 };
const LOOK = 'lumi-subs-look', VOICES = ['#8ecbff', '#ffc27a', '#9fe8a0', '#f5a8d8', '#d7c2ff', '#ffe678', '#7fe3d8', '#ff9d9d', '#c5d86d', '#b3bdff', '#f2c6a0', '#d9d9d9'];   // one colour a speaker
const read = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const write = (k, v) => { try { localStorage.setItem(k, v); } catch { /* fine */ } };
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };

let api = null, socket = () => null, wired = null, on = false, busy = 0, note = '', turn = Promise.resolve(), asked = null, panel = null;
let st = { state: 'off', error: '', pace: 'full', note: '', lang: '', voices: {} }, lines = [], settings = null, names = {}, setup = null, programs = [], keptDays = 0;
let look = { size: 'm', dark: 'solid', place: 'below' };
try { look = { ...look, ...JSON.parse(read(LOOK) || '{}') }; } catch { /* the usual look */ }
const listeners = new Set();
const tell = () => { for (const fn of [...listeners]) fn(); };
const post = (body) => api('/api/translate', { method: 'POST', csrf: true, body });
const langName = (code) => names[code] || (() => { try { return new Intl.DisplayNames(['en'], { type: 'language' }).of(code); } catch { return code; } })();

function take(d) {
  st = { ...st, ...Object.fromEntries(['state', 'error', 'pace', 'note', 'lang', 'voices', 'people'].filter((k) => k in d).map((k) => [k, d[k]])) };
  if (d.settings) settings = d.settings;
  if (d.languages) names = d.languages;
  if (d.setup) setup = d.setup;
  if (d.programs) programs = d.programs;
  if ('kept' in d) keptDays = d.kept;
}
function wire() {
  const s = socket();
  if (!s || s === wired) return;
  wired = s;
  s.on('translate_state', (x) => {
    take(x);
    if (on && !busy && (x.state === 'off' || x.state === 'error')) {
      on = false;
      note = x.state === 'error' ? `Subtitles stopped. ${x.error}` : 'Subtitles stopped because nobody spoke for a while.';
    }
    tell();
  });
  s.on('translate_line', (l) => {
    const i = lines.findIndex((r) => r.id === l.id);
    if (l.gone) lines = lines.filter((r) => r.id !== l.id);
    else if (i >= 0) lines[i] = l; else lines = lines.concat(l).slice(-20);
    tell();
  });
  s.on('translate_setup', (j) => {
    if (setup) setup.setup = j;
    if (j.state === 'done') load(true); else tell();
  });
}
function load(more = false) {
  asked = api(`/api/translate${more ? '?setup=1' : ''}`).then((d) => { take(d); tell(); }).catch(() => { asked = null; });
  return asked;
}

const voiceName = (n) => st.voices[n] || `Speaker ${n}`;
/** Whose line it is, once there is more than one voice to tell apart. */
const whose = (l) => (l.voice && Object.keys(st.voices).length > 1 ? l.voice : 0);
/** What to write for one line in this mode: [main, under it]. */
function words(l) {
  const mode = settings?.mode || 'bilingual';
  if (mode === 'original' || (l.done && !l.out)) return [l.text, ''];
  if (!l.out) return ['', l.text];                                     // on its way: the original meanwhile
  return [l.out, mode === 'bilingual' ? l.text : ''];
}
/** A short word on what it is doing, for the button that opens the settings. */
function status() {
  if (!on) return note ? 'Stopped' : '';
  if (st.state === 'loading') return 'Loading';
  if (st.note === 'program') return 'No sound yet';
  if (st.note === 'waiting') return `${langName(st.lang)}: not needed`;
  if (st.note === 'other') return `${langName(st.lang)} isn’t supported`;
  if (st.pace === 'behind') return 'Catching up';
  const where = st.lang ? langName(st.lang) : 'Listening';
  return st.note === 'words' ? `${where}, not translated` : st.pace === 'light' ? `${where}, light` : where;
}

export const subs = {
  setup(deps) {
    ({ api, socket } = deps);
    if (document.getElementById('subs-style')) return;
    const s = el('style');
    s.id = 'subs-style'; s.textContent = CSS;
    document.head.append(s);
    wire();
    load();
  },
  isOn: () => on,
  /** Something to read. In Automatic it takes no room while a language you know is spoken. */
  shows: () => (on && !(settings?.mode === 'auto' && !lines.length)) || !!note,
  /** They come on with whatever plays, until you pick Off. */
  always: () => !!settings && settings.mode !== 'off',
  status,
  look: () => look,
  /** How tall the strip is, always the same for one look. */
  tall(scale = 1) { const two = settings?.mode === 'bilingual'; return Math.round(SIZES[look.size] * scale * (two ? 4.4 : 3.4)) + 18; },
  on(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  /** Turn them on or off. One request after the other, and only the newest wish counts. */
  set(v) {
    if (v === on && !note) return turn;
    on = v; note = ''; lines = [];
    if (v) st = { ...st, state: 'loading', error: '', note: '' };
    busy += 1;
    tell();
    turn = turn.then(async () => {
      try {
        if (v !== on) return;
        wire();
        if (v && settings?.mode === 'off') take(await post({ action: 'settings', settings: { mode: 'auto' } }));
        const got = await post({ action: v ? 'start' : 'stop' });
        if (v === on) take(got);
      } catch (e) {
        if (v && on) { on = false; note = e.status === 404 ? 'Restart Lumi once to turn on subtitles.' : e.message; }
      } finally { busy -= 1; tell(); }
    });
    return turn;
  },
  /** Another video: what was said in the last one goes. */
  clear() { note = ''; lines = []; tell(); },
  /** The lines, each in its own element for as long as it lives. */
  draw(host) {
    host.dataset.dark = look.dark;
    host.style.setProperty('--subs-dark', DARK[look.dark]);
    const last = lines.slice(-2), out = [], had = host._subs ||= new Map();
    const p = (key, text, cls, who = 0) => {
      const n = had.get(key) || el('p'), name = who ? `${voiceName(who)}: ` : '', sig = `${who}\n${name}${text}`;
      if (n._sig !== sig) {
        n._sig = sig;
        if (who) { const b = el('span', 'subs-who', name); b.style.color = VOICES[(who - 1) % VOICES.length]; n.replaceChildren(b, text); } else n.textContent = text;
      }
      if (n.className !== cls) n.className = cls;
      had.set(key, n); out.push(n);
    };
    last.forEach((l, i) => {
      const now = i === last.length - 1, [main, under] = words(l), odd = l.unsure ? ' subs-unsure' : '', who = whose(l);
      if (main) p(`${l.id}a`, l.unsure ? `${main} (?)` : main, (now ? 'subs-now' : '') + odd, who);
      if (under && (now || !main)) p(`${l.id}b`, under, main ? '' : 'subs-wait', main ? 0 : who);
    });
    if (note) p('note', note, 'subs-bad');
    else if (on && st.state === 'loading') p('note', 'Loading the speech models…', '');
    else if (on && !lines.length) p('note', st.note === 'program' ? `Waiting for ${settings.source} to play something.` : st.note === 'other' ? `This sounds like ${langName(st.lang)}, which Lumi can’t subtitle yet.` : 'Listening…', '');
    for (const [k, n] of had) if (!out.includes(n)) had.delete(k);
    if (out.length !== host.childNodes.length || out.some((n, i) => host.childNodes[i] !== n)) host.replaceChildren(...out);
  },
  /** Mode, languages, looks and what is listened to, beside `anchor`. */
  settings(anchor) {
    if (panel) { panel.hidePopover(); return; }
    const box = panel = el('div', 'sset');
    box.setAttribute('popover', 'auto');
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-label', 'Subtitle settings');
    let bad = '', listed = 0;
    const change = async (d) => {
      bad = '';
      try { take(await post({ action: 'settings', settings: d })); } catch (e) { bad = e.message; }
      if (d.mode) { if (d.mode === 'off') subs.set(false); else if (!on && subs.wanted()) subs.set(true); }
      tell(); fill();
    };
    const pick = (label, options, value, fn, hint) => {
      const l = el('label', 'sset-row', label), s = el('select');
      s.append(...options.map(([v, t]) => { const o = el('option', '', t); o.value = v; return o; }));
      s.value = value; s.dataset.k = label;
      s.addEventListener('change', () => fn(s.value));
      l.append(s);
      return hint ? [l, el('p', '', hint)] : [l];
    };
    const tick = (label, value, fn, hint) => {
      const l = el('label', 'sset-row', label), i = el('input');
      i.type = 'checkbox'; i.checked = value; i.dataset.k = label;
      i.addEventListener('change', () => fn(i.checked));
      l.append(i);
      return hint ? [l, el('p', '', hint)] : [l];
    };
    const button = (label, fn, cls = '') => { const b = el('button', cls, label); b.type = 'button'; b.dataset.k = label; b.addEventListener('click', fn); return b; };
    const part = (title, ...more) => { const s = el('section'); if (title) s.append(el('h3', '', title)); s.append(...more); return s; };
    const setLook = (d) => { look = { ...look, ...d }; write(LOOK, JSON.stringify(look)); tell(); fill(); };
    function getting() {
      const j = setup.setup, gb = (n) => (n < 1e8 ? `${Math.ceil(n / 1e6)} MB` : `${(n / 1e9).toFixed(1)} GB`);
      const extra = setup.speech && setup.wide && setup.words && !setup.voices;      // only the voice model: subtitles work already
      if (j.state === 'running') { const bar = el('progress'); bar.max = Math.max(1, j.total); bar.value = j.done; bar.setAttribute('aria-label', 'Downloading'); return part('Setting up', bar, el('p', '', `${gb(j.done)} of ${gb(j.total)}. You can keep using Lumi.`)); }
      const out = [el('p', '', extra ? `To label who is speaking in a collab, Lumi needs a ${gb(setup.missing)} voice model, once. Voice prints stay in this PC’s memory and are never saved or sent.`
        : `Lumi needs ${gb(setup.missing)} of speech and translation models, once. They run on this PC’s processor; nothing you watch leaves it.`)];
      if (j.state === 'error') out.push(el('p', 'sset-err', j.error));
      const b = button(`Download ${gb(setup.missing)}`, async () => { b.disabled = true; try { take(await post({ action: 'setup' })); bad = ''; } catch (e) { bad = e.message; } fill(); }, 'first');
      return part(extra ? 'Tell speakers apart' : 'Set up subtitles', ...out, b);
    }
    function fill() {
      if (!panel) return;
      const at = box.contains(document.activeElement) ? document.activeElement.dataset.k : '', y = box.scrollTop, all = Object.entries(names), s = settings;
      const out = [el('h2', '', 'Subtitles')];
      if (bad) out.push(el('p', 'sset-err', bad));
      if (!s) out.push(el('p', '', 'Loading…'));
      else {
        if (setup && (setup.missing > 0 || setup.setup.state === 'running')) out.push(getting());
        const modes = el('div', 'sset-modes');
        modes.setAttribute('role', 'radiogroup');
        modes.setAttribute('aria-label', 'Subtitle mode');
        modes.append(...MODES.map(([id, name, about]) => { const l = el('label'), i = el('input'); i.type = 'radio'; i.name = 'subs-mode'; i.checked = s.mode === id; i.dataset.k = id; i.addEventListener('change', () => change({ mode: id })); l.append(i, el('span', '', name), el('small', '', about)); return l; }));
        const know = el('div', 'sset-know');
        know.append(...all.map(([id, name]) => { const l = el('label'), i = el('input'); i.type = 'checkbox'; i.checked = s.understand.includes(id); i.dataset.k = `know-${id}`; i.addEventListener('change', () => change({ understand: all.map(([x]) => x).filter((x) => (x === id ? i.checked : s.understand.includes(x))) })); l.append(i, name); return l; }));
        const voices = Object.keys(st.voices);
        listed = voices.length;
        const speaker = (n) => {
          const l = el('label', 'sset-row', `Speaker ${n}`), i = el('input');
          i.type = 'text'; i.maxLength = 24; i.value = st.voices[n]; i.placeholder = 'Name'; i.dataset.k = `voice-${n}`;
          l.style.color = VOICES[(n - 1) % VOICES.length];
          i.addEventListener('change', async () => { bad = ''; try { take(await post({ action: 'rename', voice: Number(n), name: i.value })); } catch (e) { bad = e.message; } tell(); });
          const m = el('select');
          m.dataset.k = `merge-${n}`; m.setAttribute('aria-label', `Merge or remove speaker ${n}`);
          m.append(new Option('Keep', ''), ...voices.filter((x) => x !== n).map((x) => new Option(`Same as ${voiceName(x)}`, x)), new Option('Remove', 'remove'));
          m.addEventListener('change', () => act(m.value === 'remove' ? { action: 'remove_voice', voice: Number(n) } : { action: 'merge', voice: Number(n), into: Number(m.value) }));
          l.append(i, m);
          return l;
        };
        const act = async (body) => { bad = ''; try { take(await post(body)); } catch (e) { bad = e.message; } tell(); };
        const said = (line) => {
          const l = el('label', 'sset-row', line.text.length > 40 ? `${line.text.slice(0, 40)}…` : line.text), m = el('select');
          m.dataset.k = `line-${line.id}`;
          m.append(...(line.voice ? [] : [new Option('Nobody', '')]), ...voices.map((x) => new Option(voiceName(x), x)), new Option('Someone new', 'new'));
          m.value = line.voice ? String(line.voice) : '';
          m.addEventListener('change', () => act({ action: 'fix_line', line: line.id, voice: m.value }));
          l.append(m);
          return l;
        };
        if (voices.length || st.state === 'on') {
          const recent = lines.filter((x) => x.done).slice(-4), add = el('button', '', 'Add speaker');
          add.type = 'button'; add.disabled = !recent.length; add.dataset.k = 'add-voice';
          add.title = 'The last line was somebody new';
          add.addEventListener('click', () => act({ action: 'fix_line', line: recent[recent.length - 1].id, voice: 'new' }));
          out.push(part('Speakers',
            ...pick('People talking', [['0', 'Auto detect'], ...Array.from({ length: 12 }, (_, i) => [String(i + 1), String(i + 1)])], String(st.people || 0), (v) => act({ action: 'people', people: Number(v) })),
            el('p', '', `Voices heard so far: ${voices.length}.`),
            ...voices.map(speaker), add,
            ...(recent.length ? [el('p', '', 'Wrong name on a line? Pick who said it:'), ...recent.map(said)] : []),
            el('p', '', 'Add speaker means the last line was somebody new. Names last until the subtitles stop. Nothing about a voice is saved.')));
        }
        out.push(part('', modes),
          part('Languages', ...pick('Translate into', all, s.to, (v) => change({ to: v })), ...pick('Spoken language', [['auto', 'Detect it'], ...all], s.spoken, (v) => change({ spoken: v }))),
          part('You understand', know),
          part('Look', ...pick('Text size', [['s', 'Small'], ['m', 'Medium'], ['l', 'Large'], ['xl', 'Extra large']], look.size, (v) => setLook({ size: v })),
            ...pick('Background', [['solid', 'Solid'], ['soft', 'Soft'], ['light', 'Light']], look.dark, (v) => setLook({ dark: v })),
            ...pick('Position', [['below', 'Below the picture'], ['above', 'Above the picture']], look.place, (v) => setLook({ place: v }), 'YouTube and Twitch don’t allow text on top of their players.')),
          part('Sound', ...pick('Listen to', [['', 'Everything but Lumi'], ...[...new Set([...programs, ...(s.source ? [s.source] : [])])].map((p) => [p, p.replace(/\.exe$/i, '')])], s.source, (v) => change({ source: v }), 'Pick your browser to leave out calls and other programs. A call has other people in it: ask them before you subtitle it.'),
            ...tick('Also subtitle Lumi and Lux', s.own_voice, (v) => change({ own_voice: v })),
            ...(setup?.sharp ? tick('Hear more exactly', s.sharp, (v) => change({ sharp: v }), 'The graphics card hears every finished line once more: fewer mistakes, for 1.6 GB of its memory. Not used during games.') : []),
            ...tick('Translate on the graphics card', s.card, (v) => change({ card: v }), 'Quicker, with 1.6 GB of its memory. Not used during games.')),
          part('Privacy', ...tick('Keep a transcript', s.keep, (v) => change({ keep: v }), 'Off: lines are gone once you’ve read them. On: a text file a day in data/tasks/subtitles on this PC. Never part of Lumi’s memory.'),
            ...(keptDays ? [button(`Delete ${keptDays} saved transcript${keptDays === 1 ? '' : 's'}`, async (e) => { e.target.disabled = true; try { take(await post({ action: 'forget' })); } catch (x) { bad = x.message; } fill(); })] : [])));
      }
      box.replaceChildren(...out);
      box.scrollTop = y;
      if (at) [...box.querySelectorAll('[data-k]')].find((n) => n.dataset.k === at)?.focus({ preventScroll: true });
    }
    const off = subs.on(() => {          // a new voice joins the list, but not while you're typing a name
      const joined = Object.keys(st.voices).length !== listed && !document.activeElement?.dataset.k?.startsWith('voice-');
      if (setup?.setup.state === 'running' || !settings || joined) fill();
    });
    box.addEventListener('toggle', (e) => { if (e.newState === 'closed') { off(); box.remove(); panel = null; anchor.setAttribute('aria-expanded', 'false'); anchor.focus({ preventScroll: true }); } });
    (document.fullscreenElement || anchor.closest('[role=dialog]') || document.body).append(box);
    fill();
    box.showPopover();
    anchor.setAttribute('aria-expanded', 'true');
    const place = () => { const r = anchor.getBoundingClientRect(), h = box.offsetHeight, w = box.offsetWidth; box.style.left = `${Math.max(8, Math.min(r.left, innerWidth - w - 8))}px`; box.style.top = `${Math.max(8, r.top - h - 8 >= 8 ? r.top - h - 8 : Math.min(r.bottom + 8, innerHeight - h - 8))}px`; };
    place();
    load(true).then(() => { fill(); if (panel) place(); });
    box.querySelector('input:checked')?.focus();
  },
  /** Is there something playing they would be for? The player says. */
  wanted: () => false,
};
