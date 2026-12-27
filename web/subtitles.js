/* Live English subtitles for what plays on this PC (modules/live_translate.py), once for the whole page: the player
 * (web/media_player.js) and the "any sound on this PC" window (web/watch_page.js) both show these lines.
 * Lines are written with textContent. */

const CSS = `
.subs { display:flex; flex-direction:column; justify-content:flex-end; gap:4px; box-sizing:border-box; padding:8px 16px 10px; text-align:center; color:#fff; background:#07090d; overflow:hidden; }
.subs p { margin:0; font-size:14px; line-height:1.35; color:rgba(255,255,255,.62); overflow-wrap:anywhere; }
.subs .subs-now { font-size:var(--subs-size, 18px); font-weight:600; color:#fff; }
.subs .subs-ja { font-size:13px; }
.subs .subs-bad { color:#ff9b9b; }
`;
const ON = 'lumi-subs', JA = 'lumi-watch-ja';
const read = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const write = (k, v) => { try { localStorage.setItem(k, v ? '1' : '0'); } catch { /* fine */ } };

let api = null, socket = () => null, wired = null, on = false, busy = 0, st = { state: 'off', error: '' }, lines = [], note = '';
let showJa = read(JA) !== '0', turn = Promise.resolve();
const listeners = new Set();
const tell = () => { for (const fn of [...listeners]) fn(); };

function wire() {
  const s = socket();
  if (!s || s === wired) return;
  wired = s;
  s.on('translate_state', (x) => {
    st = { ...st, ...x };
    if (on && !busy && (x.state === 'off' || x.state === 'error')) {
      on = false;
      note = x.state === 'error' ? `Subtitles stopped. ${x.error}` : 'Subtitles stopped: nobody spoke for a while, or Gaming Mode came on.';
    }
    tell();
  });
  s.on('translate_line', (l) => {
    const i = lines.findIndex((r) => r.id === l.id);
    if (i >= 0) lines[i] = l; else lines = lines.concat(l).slice(-20);
    tell();
  });
}

export const subs = {
  setup(deps) {
    ({ api, socket } = deps);
    if (document.getElementById('subs-style')) return;
    const s = document.createElement('style');
    s.id = 'subs-style'; s.textContent = CSS;
    document.head.append(s);
  },
  isOn: () => on,
  /** Something to read: they are on, or they just stopped by themselves. */
  shows: () => on || !!note,
  /** Your choice from last time: subtitles come on with every livestream. */
  always: () => read(ON) === '1',
  remember: (v) => write(ON, v),
  ja: () => showJa,
  setJa(v) { showJa = v; write(JA, v); tell(); },
  on(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  /** Turn them on or off. One request after the other, and only the newest wish counts. */
  set(v) {
    if (v === on && !note) return turn;
    on = v; note = ''; lines = [];
    if (v) st = { state: 'loading', error: '' };
    busy += 1;
    tell();
    turn = turn.then(async () => {
      try {
        if (v !== on) return;
        wire();
        const got = await api('/api/translate', { method: 'POST', csrf: true, body: { action: v ? 'start' : 'stop' } });
        if (v === on) st = got;
      } catch (e) {
        if (v && on) { on = false; note = e.status === 404 ? 'Restart Lumi once to turn on subtitles.' : e.message; }
      } finally { busy -= 1; tell(); }
    });
    return turn;
  },
  /** Another video: what was said in the last one goes. */
  clear() { note = ''; lines = []; tell(); },
  draw(host) {
    const last = lines.slice(-2), out = [];
    const p = (text, cls) => { const n = document.createElement('p'); n.textContent = text; if (cls) n.className = cls; out.push(n); };
    last.forEach((l, i) => {
      const now = i === last.length - 1;
      p(l.en || '…', now ? 'subs-now' : '');
      if (now && showJa && l.ja) p(l.ja, 'subs-ja');
    });
    if (note) p(note, 'subs-bad');
    else if (on && st.state === 'loading') p('Loading the speech models. This takes about 15 seconds.');
    else if (on && !lines.length) p('Listening. Lines appear 1 to 3 seconds after each phrase.');
    else if (!on) p('Subtitles are off.');
    host.replaceChildren(...out);
  },
};
