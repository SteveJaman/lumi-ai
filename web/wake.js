/* Wake word indicator (v1.3, modules/wake_word.py).
 *
 * A pill in the chat status row: "Say 'Hey Lumi'" while she waits, "Listening..." (with who is
 * listening) after the wake word, an inline error when the engine can't run. Hidden while
 * LUMI_WAKE_WORD is off. State comes from /api/status (`wake`) on mount and from the socket
 * `wake_state` push after that. The pill is a button: Enter/Space/click shows or hides a line that
 * says what it means. Every server string is set with textContent.
 *
 *   mount({ api, socket: () => socket, host: element }) -> { destroy(), update(state) }
 */

const STYLE = `
.wake-wrap { display:inline-flex; flex-direction:column; gap:4px; align-items:flex-start; }
.wake-pill { display:inline-flex; align-items:center; gap:8px; min-height:32px; cursor:pointer; }
.wake-pill:focus-visible { outline:2px solid var(--accent, #5ef0d0); outline-offset:2px; }
.wake-dot { width:9px; height:9px; border-radius:50%; background:var(--text-dim, #9aa4b2); flex:none; }
.wake-pill[data-state=listening] { border-color:var(--accent, #5ef0d0); }
.wake-pill[data-state=listening] .wake-dot { background:var(--accent, #5ef0d0); animation:wake-pulse 1.2s ease-in-out infinite; }
.wake-pill[data-state=unavailable] { border-color:var(--warn, #e8a06a); }
.wake-pill[data-state=unavailable] .wake-dot { background:var(--warn, #e8a06a); }
.wake-pill[data-state=loading] .wake-dot { border:2px solid currentColor; border-right-color:transparent; background:none;
  width:10px; height:10px; animation:wake-spin .8s linear infinite; }
.wake-note { font-size:12px; color:var(--text-dim, #9aa4b2); max-width:340px; overflow-wrap:anywhere; }
.wake-note.wake-error { color:var(--warn, #e8a06a); }
@keyframes wake-pulse { 0%,100% { transform:scale(1); opacity:1; } 50% { transform:scale(1.5); opacity:.55; } }
@keyframes wake-spin { to { transform:rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .wake-dot { animation:none !important; } }
@media (max-width: 767px) { .wake-pill { min-height:44px; min-width:44px; padding:0 14px; } .wake-wrap { max-width:100%; } }
`;

const NAMES = { lumi: 'Lumi', lux: 'Lux' };

export function label(st) {
  if (!st || !st.enabled || st.state === 'off') return '';
  if (st.state === 'listening') return `Listening\u2026${st.persona ? ' (' + (NAMES[st.persona] || st.persona) + ')' : ''}`;
  if (st.state === 'unavailable') return 'Wake word unavailable';
  return "Say \u2018Hey Lumi\u2019";
}

export function explain(st) {
  if (!st) return '';
  if (st.state === 'listening') return 'Heard the wake word. What you say next goes to her until you stop talking for a few seconds.';
  if (st.state === 'unavailable') return st.error || 'The wake word engine could not start.';
  return 'Background talk is ignored until you say the wake word. Push to talk still works.';
}

export function mount({ api, socket, host }) {
  if (!host) return { destroy() {}, update() {} };
  if (!document.getElementById('wake-style')) {
    const st = document.createElement('style');
    st.id = 'wake-style';
    st.textContent = STYLE;
    document.head.appendChild(st);
  }
  const wrap = document.createElement('span');
  wrap.className = 'wake-wrap';
  wrap.hidden = true;
  const pill = document.createElement('button');
  pill.type = 'button';
  pill.className = 'mode-chip wake-pill';
  pill.id = 'wake-pill';
  pill.setAttribute('aria-live', 'polite');
  const dot = document.createElement('span');
  dot.className = 'wake-dot';
  dot.setAttribute('aria-hidden', 'true');
  const text = document.createElement('span');
  pill.append(dot, text);
  const note = document.createElement('span');
  note.className = 'wake-note';
  note.id = 'wake-note';
  note.hidden = true;
  pill.setAttribute('aria-controls', 'wake-note');
  wrap.append(pill, note);
  host.appendChild(wrap);

  let showNote = false;
  let current = null;

  function update(st) {
    current = st;
    const text_ = label(st);
    wrap.hidden = !text_;
    if (!text_) return;
    pill.dataset.state = st.state;
    text.textContent = text_;
    pill.setAttribute('aria-expanded', String(showNote));
    const err = st.state === 'unavailable';
    note.className = 'wake-note' + (err ? ' wake-error' : '');
    note.textContent = explain(st);
    note.hidden = !(showNote || err);       // an error is always visible
  }

  pill.addEventListener('click', () => { showNote = !showNote; update(current); });

  // Loading state until the first answer.
  wrap.hidden = true;
  const onPush = (st) => update(st);
  let sock = null;
  try { sock = socket && socket(); } catch { sock = null; }
  if (sock) sock.on('wake_state', onPush);
  Promise.resolve(api('/api/status')).then((s) => {
    if (s && s.wake) update(s.wake);
  }).catch(() => {});

  return {
    update,
    destroy() {
      if (sock) sock.off('wake_state', onPush);
      wrap.remove();
    },
  };
}
