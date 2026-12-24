/* Shared pieces of the Claude panels (floating ✳ panel and the Claude page):
 * their styles, and the Code | Chat switch.
 *
 * Code = Claude Code CLI with read-only file tools. Chat = the same CLI with every tool off.
 * Both run on your Claude plan; /backend code|chat on the server (modules/claude_chat.py) does the work.
 */

const CSS = `
:root { --qc-base: #0b141c; --qc-ink: #e8f1f4; --qc-fill: var(--accent); --qc-on: #04201b; }
html[data-theme="light"] { --qc-base: #ffffff; --qc-ink: #14232b; --qc-fill: var(--accent-hi, #2B7268); --qc-on: #ffffff; }

/* floating panel: fully solid (a flat base colour under the theme tint, so nothing shows through) */
.qc-panel { position:fixed; right:80px; bottom:18px; z-index:900; width:min(420px, calc(100vw - 36px));
  height:min(560px, calc(100vh - 120px)); display:none; flex-direction:column; border-radius:14px; overflow:hidden;
  border:1px solid var(--border-hi); background-color:var(--qc-base); background-image:linear-gradient(var(--bg-elev, transparent), var(--bg-elev, transparent));
  color:var(--text); box-shadow:0 12px 44px rgba(0,0,0,.45); opacity:1; backdrop-filter:none; }
.qc-panel.open { display:flex; }
body.view-claude .qc-panel { display:none !important; }

.cp-dhead { display:flex; align-items:center; justify-content:space-between; }
.cp-dlist { list-style:none; margin:8px 0; padding:0; display:grid; gap:4px; max-height:360px; overflow-y:auto; }
.cp-dsess { width:100%; text-align:left; display:grid; gap:2px; padding:7px 9px; border-radius:8px; border:1px solid transparent;
  background:none; color:inherit; font:inherit; cursor:pointer; }
.cp-dsess:hover { background:var(--bg-hover); }
.cp-dsess.on { border-color:var(--accent); background:var(--accent-bg); }
.cp-dtitle { font-size:13px; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.cp-dmeta { font-size:11.5px; color:var(--text-mute); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.cp-viewbar { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
.qc-head { display:flex; gap:8px; align-items:center; flex-wrap:wrap; padding:10px 12px; border-bottom:1px solid var(--border); }
.qc-head .qc-title { font-weight:700; flex:1; min-width:80px; }
.qc-head select { background-color:var(--qc-base); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:4px 6px; }
.qc-head select option { background:var(--qc-base); color:var(--text); }
.qc-log { flex:1; overflow-y:auto; padding:10px 12px; display:flex; flex-direction:column; gap:8px; font-size:14px; }
.qc-msg { padding:8px 10px; border-radius:10px; white-space:pre-wrap; word-break:break-word; max-width:92%; }
.qc-msg.me { align-self:flex-end; background:var(--accent-bg); }
.qc-msg.claude { align-self:flex-start; border:1px solid var(--border); }
.qc-msg .cp-code { display:block; margin:6px 0; padding:10px 12px; overflow-x:auto; white-space:pre; background:#0F1419; color:#E6EDF3; border-radius:8px; font:12.5px/1.55 "Cascadia Code", Consolas, monospace; }
.qc-msg .cp-code__lang { display:block; margin-bottom:4px; color:#8B949E; font-size:11px; text-transform:uppercase; }
.qc-msg.sys { align-self:center; color:var(--text-dim); font-size:12px; }
.qc-form { display:flex; gap:8px; padding:10px 12px; border-top:1px solid var(--border); }
.qc-form textarea { flex:1; resize:none; height:42px; border-radius:8px; border:1px solid var(--border); padding:8px;
  background:transparent; color:var(--text); font:inherit; }

.qc-sessions { padding:6px 12px; border-bottom:1px solid var(--border); }
.qc-sessions select { width:100%; background-color:var(--qc-base); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:5px 8px; }
.qc-sessions select option { background:var(--qc-base); color:var(--text); }

.qc-edit { border:1px solid var(--border-hi, var(--border)); background:var(--qc-base); color:var(--text); opacity:.75; border-radius:8px; padding:4px 10px; font:inherit; font-size:12px; font-weight:600; cursor:pointer; }
.qc-edit.on { background:var(--qc-fill); color:var(--qc-on); opacity:1; }
.qc-edit[hidden] { display:none; }

/* Code | Chat switch */
.qc-seg { display:inline-flex; background:var(--qc-base); border:1px solid var(--border-hi, var(--border)); border-radius:8px; overflow:hidden; }
.qc-seg button { border:0; background:transparent; color:var(--text); padding:4px 10px; font:inherit; font-size:12px; font-weight:600; cursor:pointer; }
.qc-seg button.on { background:var(--qc-fill); color:var(--qc-on); }
.qc-seg button:not(.on) { opacity:.75; }
.qc-seg button:not(.on):hover { background:var(--accent-bg); opacity:1; }

/* Claude page: solid, slightly translucent cards */
.cp { display:grid; grid-template-columns: minmax(0,1fr) 300px; gap:14px; align-items:start; }
.cp-chat { display:flex; flex-direction:column; height:clamp(360px, calc(100vh - 190px), 680px); border:1px solid var(--border); border-radius:12px;
  background:color-mix(in srgb, var(--qc-base) 88%, transparent); backdrop-filter:blur(10px); overflow:hidden; }
.cp-chat .qc-log { min-height:0; }
.cp-side { display:flex; flex-direction:column; gap:10px; }
.cp-card { border:1px solid var(--border); border-radius:12px; padding:10px 12px; font-size:13px;
  background:color-mix(in srgb, var(--qc-base) 88%, transparent); backdrop-filter:blur(10px); }
.cp-card h4 { margin:0 0 6px; font-size:12px; letter-spacing:.06em; text-transform:uppercase; color:var(--text-dim); }
.cp-row { display:flex; gap:8px; justify-content:space-between; align-items:center; padding:3px 0; }
.cp-row span:first-child { color:var(--text-dim); }
.cp-muted { color:var(--text-dim); font-size:12px; }
.cp-bar { height:6px; border-radius:3px; background:var(--border); overflow:hidden; margin-top:4px; }
.cp-bar i { display:block; height:100%; background:var(--accent); }
.cp-card details summary { cursor:pointer; }
.cp-card pre { white-space:pre-wrap; word-break:break-word; max-height:260px; overflow:auto; font-size:12px; margin:6px 0 0; }
.cp-mem { list-style:none; margin:0; padding:0; display:grid; gap:6px; }
.cp-mem small { color:var(--text-dim); display:block; }
@media (max-width: 900px) { .cp { grid-template-columns: 1fr; } }
.code-tabs { display:flex; flex-wrap:wrap; gap:6px 18px; margin-bottom:14px; border-bottom:1px solid var(--border); }
.code-tabs__group { display:flex; gap:2px; }
.code-tab { min-height:40px; padding:0 12px; border:0; border-bottom:2px solid transparent; margin-bottom:-1px; background:none; color:var(--text-dim);
  font:inherit; font-size:13.5px; cursor:pointer; }
.code-tab:hover { color:var(--text); }
.code-tab[aria-selected="true"] { color:var(--text); font-weight:600; border-bottom-color:var(--accent); }
.code-h { font-size:14px; margin:20px 0 8px; }
.code-job { display:grid; gap:10px; max-width:720px; justify-items:start; }
.code-job textarea, .code-term__form input { width:100%; box-sizing:border-box; padding:10px 12px; border:1px solid var(--border); border-radius:10px; background:var(--bg-elev); color:var(--text); font:inherit; }
.code-jobs { list-style:none; margin:0; padding:0; max-width:720px; display:grid; gap:4px; }
.code-changes { display:grid; grid-template-columns:minmax(200px,300px) minmax(0,1fr); gap:14px; align-items:start; }
.code-files { display:grid; gap:2px; max-height:calc(100vh - 240px); overflow-y:auto; }
.code-files__top, .code-diff__bar { display:flex; align-items:center; gap:8px; flex-wrap:wrap; justify-content:space-between; }
.code-diff { min-width:0; display:grid; gap:10px; }
.code-diff__name { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; font-weight:600; font-size:13px; }
.code-diff__text, .code-term { margin:0; padding:12px 14px; border-radius:10px; background:#0F1419; color:#E6EDF3; font:12.5px/1.55 "Cascadia Code", Consolas, monospace; overflow:auto; max-height:calc(100vh - 290px); min-height:120px; }
.code-term { white-space:pre-wrap; word-break:break-word; min-height:240px; }
.code-term__form { display:flex; gap:8px; margin-top:10px; }
.code-review { white-space:pre-wrap; font-size:13.5px; line-height:1.55; max-width:80ch; }
.code-review:empty { display:none; }
#app-shell .code-diff__text span, #app-shell .code-term span { font-family:inherit !important; }
.df-add { color:#7EE2A8; } .df-del { color:#FF9D96; } .df-hunk { color:#8CC2FF; } .df-meta { color:#9BA7B4; }
@media (max-width: 900px) { .code-changes { grid-template-columns:1fr; } .code-files { max-height:260px; } }
`;

export function injectClaudeStyles() {
  if (document.getElementById('claude-ui-style')) return;
  const s = document.createElement('style');
  s.id = 'claude-ui-style';
  s.textContent = CSS;
  document.head.appendChild(s);
}

export function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

/** The Code | Chat switch. onPick('code'|'chat') is called on a click; set(backend) shows the current one. */
export function backendToggle(onPick) {
  const wrap = el('div', 'qc-seg');
  wrap.setAttribute('role', 'group');
  wrap.setAttribute('aria-label', 'Claude backend');
  const btns = {};
  for (const [id, label, tip] of [
    ['code', 'Code', 'Claude Code: can read files in the project folder'],
    ['chat', 'Chat', 'Claude chat: plain conversation, no tools'],
  ]) {
    const b = el('button', '', label);
    b.type = 'button';
    b.title = `${tip} (uses your Claude plan)`;
    b.onclick = () => onPick(id);
    btns[id] = b;
    wrap.appendChild(b);
  }
  const set = (backend) => {
    const cur = backend === 'chat' ? 'chat' : 'code';
    for (const [id, b] of Object.entries(btns)) {
      b.classList.toggle('on', id === cur);
      b.setAttribute('aria-pressed', String(id === cur));
    }
  };
  set('code');
  return { el: wrap, set };
}

/** The session picker: a <select> of your Lumi sessions. onPick(id) when you choose one. */
export function sessionPicker(onPick) {
  const wrap = el('div', 'qc-sessions');
  const sel = el('select');
  sel.title = 'Your Claude sessions. Each one is a named Claude Code session ("Lumi: ...") you can also resume with claude --resume.';
  sel.setAttribute('aria-label', 'Claude session');
  sel.onchange = () => onPick(sel.value);
  wrap.appendChild(sel);
  const set = (sessions, active) => {
    sel.innerHTML = '';
    const rows = sessions || [];
    if (!rows.length) {
      const o = el('option', '', 'No sessions yet');
      o.value = '';
      sel.appendChild(o);
    }
    for (const s of rows) {
      const o = el('option', '', `${s.title} · ${s.backend}${s.turns ? ` · ${s.turns}` : ''}`);
      o.value = s.id;
      sel.appendChild(o);
    }
    if (active) sel.value = active;
  };
  return { el: wrap, set };
}

// ``` fenced blocks -> <pre class="cp-code"> with a light highlighter. Text only (textContent), never HTML.
const FENCE = /```([\w+-]*)[^\n]*\n([\s\S]*?)(?:```|$)/g;
const TOKENS = /(\/\/[^\n]*|#[^\n]*|\/\*[\s\S]*?\*\/)|("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`)|\b(\d+(?:\.\d+)?)\b|\b(const|let|var|function|return|if|else|for|while|of|in|new|class|import|from|export|async|await|def|try|except|catch|finally|with|as|None|True|False|null|true|false|undefined|this|self|lambda|yield|raise|throw|elif|pass|break|continue)\b/g;
const HASH_COMMENT = new Set(['py', 'python', 'sh', 'bash', 'shell', 'ps1', 'powershell', 'yaml', 'yml', 'toml', 'rb']);

function codeBlock(lang, src) {
  const pre = el('pre', 'cp-code');
  if (lang) pre.appendChild(el('span', 'cp-code__lang', lang));
  const code = el('code');
  const hashOk = HASH_COMMENT.has(lang.toLowerCase());
  let last = 0;
  for (const m of src.replace(/\n$/, '').matchAll(TOKENS)) {
    if (m[1] && m[1][0] === '#' && !hashOk) continue;
    if (m.index > last) code.appendChild(document.createTextNode(src.slice(last, m.index)));
    const cls = m[1] ? 'tk-c' : m[2] ? 'tk-s' : m[3] ? 'tk-n' : 'tk-k';
    code.appendChild(el('span', cls, m[0]));
    last = m.index + m[0].length;
  }
  code.appendChild(document.createTextNode(src.slice(last).replace(/\n$/, '')));
  pre.appendChild(code);
  return pre;
}

/** One chat message node; Claude's ``` code blocks become highlighted blocks. */
export function msgNode(who, text) {
  const box = el('div', `qc-msg ${who}`);
  const s = String(text ?? '');
  if (who !== 'claude' || !s.includes('```')) { box.textContent = s; return box; }
  let last = 0;
  for (const m of s.matchAll(FENCE)) {
    if (m.index > last) box.appendChild(document.createTextNode(s.slice(last, m.index).replace(/\n$/, '')));
    box.appendChild(codeBlock(m[1] || '', m[2]));
    last = m.index + m[0].length;
  }
  if (last < s.length) box.appendChild(document.createTextNode(s.slice(last).replace(/^\n/, '')));
  return box;
}

/** Replace a chat log with the saved back-and-forth of a session. */
export function showHistory(log, items) {
  log.innerHTML = '';
  for (const m of items || []) log.appendChild(msgNode(m.role === 'me' ? 'me' : 'claude', m.text));
  log.scrollTop = log.scrollHeight;
}

/** The Edit switch: lets Claude Code create and change files (only meaningful in Code mode). */
export function editToggle(onPick) {
  const b = el('button', 'qc-edit', '✎ Edit');
  b.type = 'button';
  let on = true;
  b.onclick = () => onPick(!on);
  const set = (edit, backend) => {
    on = edit !== false;
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', String(on));
    b.hidden = backend === 'chat';
    b.title = on ? 'Edits on: Claude can create and change files here (not secrets or protected files). Click for read-only.'
                 : 'Edits off: read-only. Click to let Claude change files.';
  };
  set(true, 'code');
  return { el: b, set };
}
