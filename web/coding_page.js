// The Code page: one place for coding help. Pick who does it (PROVIDERS), and what changed, a
// terminal and the agents' jobs are beside it whoever you picked (modules/coding.py).
//
// A new provider is one entry in PROVIDERS: { id, label, about, mount(host, { api }) }.

import { injectClaudeStyles, el } from './claude_ui.js';
import { mountClaude } from './claude_page.js';
import { mountCodex } from './codex_page.js';
import { mountSync } from './sync_page.js';

/* Live conversations (web/sync_page.js); the quick chat when the server has none, or when you ask for it. */
const live = (provider, quickChat) => async (host, ctx) => {
  const quick = () => {
    stop();
    const inner = el('div'), back = el('button', 'btn btn-sm', 'Back to conversations');
    back.type = 'button';
    back.addEventListener('click', () => { host.replaceChildren(); start(); });
    host.replaceChildren(back, inner);
    quickChat(inner, ctx);
  };
  let stop = () => {};
  const start = async () => {
    try { stop = await mountSync(host, { ...ctx, provider, quick }); }
    catch (_) { host.replaceChildren(); quickChat(host, ctx); return; }
    if (!host.isConnected) stop();
  };
  await start();
  return () => stop();
};

const PROVIDERS = [
  { id: 'claude', label: 'Claude', about: 'Claude Code on your plan. It can edit files when Edit is on.', mount: live('claude', mountClaude) },
  { id: 'codex', label: 'Codex', about: 'Codex on your ChatGPT plan. It reads the project and changes nothing.', mount: live('codex', mountCodex) },
  { id: 'agents', label: 'Lumi’s agents', about: 'Local agents that plan, write and check. You approve every change.', mount: mountAgents },
];
const TOOLS = [
  { id: 'changes', label: 'Changes', about: 'What’s different from the last commit.', mount: mountChanges },
  { id: 'terminal', label: 'Terminal', about: 'Run a command in Lumi’s folder. You approve each one on its card.', mount: mountTerminal },
];
const KEY = 'lumi-code-tab';

function remembered() {
  try { return localStorage.getItem(KEY); } catch (_) { return null; }
}

/** Which tab the next visit opens on: old links to Claude or Codex land on their own tab. */
export function chooseCodingTab(id) {
  try { localStorage.setItem(KEY, id); } catch (_) { /* storage off: it opens on the first */ }
}

export function renderCodingPage(main, { api, openChat, setTeardown }) {
  injectClaudeStyles();
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  const sub = el('div', 'page-sub');
  titles.append(el('div', 'page-title', 'Code'), sub);
  header.append(titles);
  const body = el('div', 'page-scroll');
  const tabs = el('div', 'code-tabs');
  tabs.setAttribute('role', 'tablist');
  tabs.setAttribute('aria-label', 'Coding help');
  const pane = el('div', 'code-pane');
  pane.id = 'code-pane';
  pane.setAttribute('role', 'tabpanel');
  body.append(tabs, pane);
  page.append(header, body);
  main.replaceChildren(page);

  const all = [...PROVIDERS, ...TOOLS];
  const buttons = new Map();
  let shown = '', leave = null;
  const left = () => { if (leave) leave.then((f) => typeof f === 'function' && f()); leave = null; };
  if (setTeardown) setTeardown(left);
  function open(id, focus = false) {
    const tab = all.find((t) => t.id === id) || all[0];
    if (tab.id === shown) return;
    shown = tab.id;
    chooseCodingTab(tab.id);
    buttons.forEach((b, k) => { b.setAttribute('aria-selected', String(k === tab.id)); b.tabIndex = k === tab.id ? 0 : -1; });
    if (focus) buttons.get(tab.id).focus();
    pane.setAttribute('aria-labelledby', `code-tab-${tab.id}`);
    sub.textContent = tab.about;
    const host = el('div');                      // a fresh one, so a slow answer for the last tab lands nowhere
    left();
    pane.replaceChildren(host);
    leave = Promise.resolve(tab.mount(host, { api, openChat, openTab: open }));
  }
  for (const group of [PROVIDERS, TOOLS]) {
    const g = el('div', 'code-tabs__group');
    g.setAttribute('role', 'presentation');
    for (const t of group) {
      const b = el('button', 'code-tab', t.label);
      b.type = 'button';
      b.id = `code-tab-${t.id}`;
      b.setAttribute('role', 'tab');
      b.setAttribute('aria-controls', 'code-pane');
      b.addEventListener('click', () => open(t.id));
      buttons.set(t.id, b);
      g.append(b);
    }
    tabs.append(g);
  }
  tabs.addEventListener('keydown', (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const at = all.findIndex((t) => t.id === shown);
    open(all[(at + step + all.length) % all.length].id, true);
  });
  open(remembered());
  return { open };
}

/* ── Lumi's agents ── */
const DONE = { queued: 'Waiting', running: 'Working', paused: 'Paused', done: 'Finished', failed: 'Failed', cancelled: 'Cancelled' };

function mountAgents(host, { api, openChat }) {
  const form = el('form', 'code-job');
  const input = el('textarea');
  input.rows = 4;
  input.maxLength = 4000;
  input.placeholder = 'For example: add a "copy" button to code blocks in web/md.js, and check nothing else broke';
  input.setAttribute('aria-label', 'The job');
  const go = el('button', 'btn btn-primary', 'Start the job');
  go.type = 'submit';
  const note = el('p', 'cp-muted', 'It opens in a new chat, where you can watch the agents work and approve their changes.');
  note.setAttribute('role', 'status');
  form.append(input, go, note);
  const list = el('ul', 'code-jobs');
  host.append(form, el('h3', 'code-h', 'Earlier jobs'), list);

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    go.disabled = true;
    try {
      const r = await api('/api/coding/job', { method: 'POST', csrf: true, body: { text: input.value } });
      input.value = '';
      openChat(r.chat);
    } catch (err) { note.textContent = err.message; }
    go.disabled = false;
  });
  api('/api/coding').then((st) => {
    if (!st.jobs.length) { list.append(el('li', 'cp-muted', 'No jobs yet.')); return; }
    for (const j of st.jobs) {
      const li = el('li', 'code-job__row');
      const b = el('button', 'cp-dsess');
      b.type = 'button';
      b.append(el('span', 'cp-dtitle', j.goal),
        el('span', 'cp-dmeta', `${DONE[j.status] || j.status}, ${new Date(j.finished * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}`));
      b.disabled = !j.chat;
      b.addEventListener('click', () => openChat(j.chat));
      li.append(b);
      list.append(li);
    }
  }).catch((err) => { list.append(el('li', 'cp-muted', `Couldn’t load them: ${err.message}`)); });
}

/* ── what changed ── */
function drawDiff(box, text) {
  box.replaceChildren(...text.split('\n').map((line) => el('span',
    /^(\+\+\+|---|diff |index |new file|deleted file)/.test(line) ? 'df-meta' : line[0] === '+' ? 'df-add'
      : line[0] === '-' ? 'df-del' : line.startsWith('@@') ? 'df-hunk' : '', `${line}\n`)));
}

function mountChanges(host, { api }) {
  const layout = el('div', 'code-changes');
  const files = el('div', 'code-files');
  const right = el('div', 'code-diff');
  const bar = el('div', 'code-diff__bar');
  const name = el('span', 'code-diff__name', 'Pick a file to see its changes');
  const out = el('pre', 'code-diff__text');
  out.tabIndex = 0;
  const answer = el('div', 'code-review');
  answer.setAttribute('role', 'status');
  const ask = PROVIDERS.filter((p) => p.id !== 'agents').map((p) => {
    const b = el('button', 'btn btn-sm', `Review with ${p.label}`);
    b.type = 'button';
    b.addEventListener('click', () => review(p, b));
    return b;
  });
  bar.append(name, ...ask);
  right.append(bar, answer, out);
  layout.append(files, right);
  host.append(layout);
  let picked = '';

  async function review(p, b) {
    ask.forEach((x) => { x.disabled = true; });
    answer.textContent = `${p.label} is reading ${picked || 'every change'}. This can take a minute or two.`;
    try {
      const r = await api('/api/coding/review', { method: 'POST', csrf: true, body: { provider: p.id, path: picked } });
      answer.textContent = r.text || 'It had nothing to say.';
    } catch (err) { answer.textContent = err.message; }
    ask.forEach((x) => { x.disabled = false; });
    b.focus();
  }
  async function show(c, b) {
    files.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b));
    picked = c ? c.path : '';
    answer.textContent = '';
    name.textContent = c ? c.path : 'Every change';
    out.textContent = '';
    if (!c) return;
    try { const r = await api(`/api/coding/diff?path=${encodeURIComponent(c.path)}`); if (picked === c.path) drawDiff(out, r.diff); }
    catch (err) { out.textContent = err.message; }
  }
  async function load() {
    try {
      const st = await api('/api/coding');
      const again = el('button', 'btn btn-sm', 'Refresh');
      again.type = 'button';
      again.addEventListener('click', load);
      const top = el('div', 'code-files__top');
      top.append(el('span', 'cp-muted', st.problem || `${st.changes.length || 'No'} changed file${st.changes.length === 1 ? '' : 's'} on ${st.branch}`), again);
      const rows = st.changes.map((c) => {
        const b = el('button', 'cp-dsess');
        b.type = 'button';
        const count = c.added == null ? '' : `, +${c.added} −${c.removed}`;
        b.append(el('span', 'cp-dtitle', c.path), el('span', 'cp-dmeta', c.private ? 'Private, not shown' : `${{ new: 'New', deleted: 'Deleted', changed: 'Changed' }[c.state]}${count}`));
        b.disabled = c.private;
        b.addEventListener('click', () => show(c, b));
        return b;
      });
      if (st.changes.length > 1) {
        const every = el('button', 'cp-dsess');
        every.type = 'button';
        every.append(el('span', 'cp-dtitle', 'Every change'), el('span', 'cp-dmeta', 'Review them together'));
        every.addEventListener('click', () => show(null, every));
        rows.unshift(every);
      }
      files.replaceChildren(top, ...rows);
      ask.forEach((x) => { x.disabled = !st.changes.length; });
    } catch (err) { files.replaceChildren(el('p', 'cp-muted', err.message)); }
  }
  load();
}

/* ── the terminal ── */
function mountTerminal(host, { api }) {
  const log = el('pre', 'code-term');
  log.tabIndex = 0;
  log.setAttribute('role', 'log');
  log.setAttribute('aria-label', 'Terminal output');
  const form = el('form', 'code-term__form');
  const input = el('input');
  input.type = 'text';
  input.autocomplete = 'off';
  input.spellcheck = false;
  input.placeholder = 'pytest tests/test_md.py -q';
  input.setAttribute('aria-label', 'Command');
  const go = el('button', 'btn btn-primary', 'Run');
  go.type = 'submit';
  form.append(input, go);
  host.append(log, form);
  const past = [];
  let at = 0;
  const add = (cls, text) => { log.append(el('span', cls, `${text}\n`)); log.scrollTop = log.scrollHeight; };
  add('df-meta', 'Nothing run yet.');
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const command = input.value.trim();
    if (!command) return;
    if (!past.length) log.replaceChildren();
    past.push(command);
    at = past.length;
    input.value = '';
    go.disabled = true;
    add('df-hunk', `> ${command}`);
    const wait = el('span', 'df-meta', 'Waiting for your OK on the card, then running.\n');
    log.append(wait);
    try { const r = await api('/api/coding/run', { method: 'POST', csrf: true, body: { command } }); wait.remove(); add('', r.output); }
    catch (err) { wait.remove(); add('df-del', err.message); }
    go.disabled = false;
    input.focus();
  });
  input.addEventListener('keydown', (e) => {
    const step = { ArrowUp: -1, ArrowDown: 1 }[e.key];
    if (!step || !past.length) return;
    e.preventDefault();
    at = Math.max(0, Math.min(past.length, at + step));
    input.value = past[at] || '';
  });
  input.focus();
}
