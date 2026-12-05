/* The Claude page (nav "Claude"): the chat, with the environment beside it.
 *
 * It uses the same backend as the floating ✳ panel and the Island tab (modules/claude_chat.py):
 * /api/claude_chat sends a message or a slash command, /api/claude_chat/environment shows the
 * computer, folder, git branch, the project's CLAUDE.md instructions, Claude Code's saved
 * memory (read only) and how much of the context window this conversation has used.
 * Everything from files is written with textContent, never innerHTML.
 */

import { injectClaudeStyles, el, backendToggle, sessionPicker, showHistory, editToggle } from './claude_ui.js';

export async function renderClaudePage(main, { api }) {
  injectClaudeStyles();
  main.innerHTML = '';

  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  titles.append(el('div', 'page-title', 'Claude'),
    el('div', 'page-sub', 'Chat with Claude on this PC (Code reads your files, Chat is plain conversation), with its environment beside it.'));
  header.appendChild(titles);
  const body = el('div', 'page-scroll');
  const layout = el('div', 'cp');
  body.appendChild(layout);
  page.append(header, body);
  main.appendChild(page);

  // ── chat column ──
  const chat = el('div', 'cp-chat');
  const bar = el('div', 'qc-head');
  const model = el('select');
  for (const m of ['auto', 'haiku', 'sonnet', 'opus']) {
    const o = el('option', '', m);
    o.value = m;
    model.appendChild(o);
  }
  model.title = '/model: haiku is cheapest, opus strongest.';
  const fresh = el('button', 'btn btn-sm', 'New');
  const usage = el('button', 'btn btn-sm', 'Usage');
  const seg = backendToggle(async (b) => { await say(`/backend ${b}`); say('/history'); });
  const picker = sessionPicker((id) => say(`/switch ${id}`));
  const ed = editToggle((on) => say(`/edit ${on ? 'on' : 'off'}`));
  bar.append(el('span', 'qc-title', 'Conversation'), seg.el, ed.el, model, fresh, usage);
  const log = el('div', 'qc-log');
  const form = el('form', 'qc-form');
  const input = el('textarea');
  input.placeholder = 'Ask Claude… (/new, /sessions, /backend, /model)';
  const send = el('button', 'btn btn-primary', 'Send');
  send.type = 'submit';
  form.append(input, send);
  chat.append(bar, picker.el, log, form);
  layout.appendChild(chat);

  // ── environment column ──
  const side = el('div', 'cp-side');
  layout.appendChild(side);

  let env = null;
  const add = (who, text) => {
    log.appendChild(el('div', `qc-msg ${who}`, text));
    log.scrollTop = log.scrollHeight;
  };
  const row = (a, b) => {
    const r = el('div', 'cp-row');
    r.append(el('span', '', a), el('span', '', b || '—'));
    return r;
  };

  function drawSide() {
    side.innerHTML = '';
    const e = env || {};

    const where = el('div', 'cp-card');
    where.appendChild(el('h4', '', 'Environment'));
    where.append(row('Computer', e.computer), row('Folder', e.folder_name), row('Branch', e.branch));
    side.appendChild(where);

    const ctx = el('div', 'cp-card');
    ctx.appendChild(el('h4', '', 'Context'));
    const pct = Number(e.context_pct || 0);
    ctx.appendChild(row('Used', `${pct}%`));
    const track = el('div', 'cp-bar');
    const fill = el('i');
    fill.style.width = `${pct}%`;
    track.appendChild(fill);
    ctx.appendChild(track);
    const u = e.usage || {};
    const total = (u.input_tokens || 0) + (u.output_tokens || 0);
    ctx.appendChild(el('div', 'cp-muted', u.turns
      ? `${u.turns} message(s), ${total.toLocaleString()} tokens, $${(u.cost_usd || 0).toFixed(4)}`
      : 'No messages yet in this conversation.'));
    side.appendChild(ctx);

    const ins = el('div', 'cp-card');
    ins.appendChild(el('h4', '', 'Instructions'));
    const det = el('details');
    det.appendChild(el('summary', '', e.instructions ? 'CLAUDE.md (project rules)' : 'No CLAUDE.md found'));
    det.appendChild(el('pre', '', e.instructions || 'This folder has no CLAUDE.md.'));
    ins.appendChild(det);
    side.appendChild(ins);

    const mem = el('div', 'cp-card');
    const memory = e.memory || [];
    mem.appendChild(el('h4', '', `Memory (${memory.length})`));
    const list = el('ul', 'cp-mem');
    for (const m of memory) {
      const li = el('li');
      li.appendChild(el('b', '', m.title || m.name));
      if (m.hook) li.appendChild(el('small', '', m.hook));
      list.appendChild(li);
    }
    if (!memory.length) list.appendChild(el('li', 'cp-muted', 'Nothing saved yet.'));
    mem.appendChild(list);
    side.appendChild(mem);
  }

  async function refresh() {
    try {
      env = await api('/api/claude_chat/environment');
      if (env.pinned) model.value = env.pinned;
      seg.set(env.backend); ed.set(env.edit, env.backend);
      picker.set(env.sessions, env.active);
      drawSide();
    } catch (err) {
      add('sys', `Couldn't load the environment: ${err.message}`);
    }
  }

  let busy = false;
  async function say(text) {
    if (!text || busy) return;
    busy = true;
    send.disabled = true;
    if (!text.startsWith('/')) add('me', text);
    const wait = el('div', 'qc-msg sys', 'Claude is thinking…');
    log.appendChild(wait);
    try {
      const r = await api('/api/claude_chat', { method: 'POST', csrf: true, body: { text } });
      wait.remove();
      if (Array.isArray(r.history)) showHistory(log, r.history);
      if (r.ok && r.text) add(r.command ? 'sys' : 'claude', r.text + (r.command || !r.tokens ? '' : `\n— ${r.model}, ${r.tokens.toLocaleString()} tokens`));
      else add('sys', r.error);
      if (r.pinned) model.value = r.pinned;
      if (r.backend) { seg.set(r.backend); ed.set(r.edit, r.backend); }
    } catch (err) {
      wait.remove();
      add('sys', `Error: ${err.message}`);
    }
    busy = false;
    send.disabled = false;
    refresh();
  }

  form.onsubmit = (e) => {
    e.preventDefault();
    const t = input.value.trim();
    input.value = '';
    say(t);
  };
  input.onkeydown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
  };
  model.onchange = () => say(`/model ${model.value}`);
  fresh.onclick = () => { log.innerHTML = ''; say('/new'); };
  usage.onclick = () => say('/usage');

  drawSide();
  await refresh();
  say('/history');
}
