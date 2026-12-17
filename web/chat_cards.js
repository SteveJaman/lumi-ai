/* Stateful chat cards (v1.2, modules/chat_cards.py).
 *
 * Approval, agent-task, timer, screen-look and memory-consolidation (v1.3) cards drawn in the chat, after the message that
 * was newest when each card was made (card.anchor = that message's archive_id). Cards with the
 * same anchor and tool share one bubble. State comes from the server (GET /api/cards on entry,
 * socket "chat_cards" on join, "chat_card" per change), so a reload shows every card as it is.
 * Buttons send "card_action" {card_id, action}; the server answers through the same approval /
 * timer backends as the Activity feed. Every server string is set with textContent.
 *
 *   mount({socket, scroll: () => element}) -> {decorate(), destroy()}
 */

import * as liveBrowser from './live_browser_card.js';

const STYLE = `
.cc-row { display:flex; gap:10px; margin:6px 0 10px 46px; max-width:min(640px, calc(100% - 46px)); }
.cc-group { flex:1; display:grid; gap:8px; padding:10px; border-radius:14px; border:1px solid var(--border, #2a3340);
  background:var(--accent-bg, rgba(255,255,255,.04)); }
.cc-group-head { font-size:11px; letter-spacing:.06em; text-transform:uppercase; color:var(--text-dim, #9aa4b2); }
.cc-card { display:grid; gap:6px; padding:10px 12px; border-radius:10px; background:rgba(0,0,0,.18);
  border-left:4px solid var(--accent, #5ef0d0); }
.cc-card[data-state=denied], .cc-card[data-state=failed], .cc-card[data-state=expired],
.cc-card[data-state=cancelled] { border-left-color:var(--warn, #c96); }
.cc-card[data-state=approved], .cc-card[data-state=done] { border-left-color:var(--success, #3a9); }
.cc-title { display:flex; gap:8px; align-items:center; font-weight:600; font-size:14px; }
.cc-kind { font-size:16px; }
.cc-state { margin-left:auto; font-size:12px; font-weight:500; padding:2px 8px; border-radius:999px;
  border:1px solid var(--border, #2a3340); white-space:nowrap; }
.cc-body { white-space:pre-wrap; font-size:13px; line-height:1.45; overflow-wrap:anywhere; color:var(--text, #e6edf3); }
.cc-meta { font-size:12px; color:var(--text-dim, #9aa4b2); }
.cc-actions { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
.cc-actions button { min-height:44px; min-width:44px; padding:0 16px; border-radius:10px; cursor:pointer;
  border:1px solid var(--border, #2a3340); background:transparent; color:inherit; font:inherit; }
.cc-actions button.cc-primary { background:var(--accent, #5ef0d0); color:#04201a; border-color:transparent; font-weight:600; }
.cc-actions button:focus-visible { outline:2px solid var(--accent, #5ef0d0); outline-offset:2px; }
.cc-actions button[disabled] { opacity:.55; cursor:progress; }
.cc-spin { width:14px; height:14px; border-radius:50%; border:2px solid currentColor; border-right-color:transparent;
  display:inline-block; animation:cc-spin .8s linear infinite; vertical-align:-2px; }
@keyframes cc-spin { to { transform:rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .cc-spin { animation:none; } }
.cc-error { color:var(--warn, #e8a06a); font-size:12px; }
.cc-bar { height:4px; border-radius:2px; background:var(--border, #2a3340); overflow:hidden; }
.cc-bar i { display:block; height:100%; background:var(--accent, #5ef0d0); transition:width .5s linear; }
.cc-card:focus-visible, .cc-diary summary:focus-visible { outline:2px solid var(--accent, #5ef0d0); outline-offset:2px; }
.cc-diary summary { cursor:pointer; font-size:12px; color:var(--text-dim, #9aa4b2); min-height:24px; display:flex; align-items:center; }
.cc-diary p { margin:6px 0 0; font-size:13px; line-height:1.5; font-style:italic; white-space:pre-wrap; overflow-wrap:anywhere; }
.cc-img { max-width:100%; border-radius:8px; display:block; }
@media (max-width: 767px) {
  .cc-row { margin-left:0; max-width:100%; }
  .cc-actions { flex-direction:column; align-items:stretch; }
  .cc-diary summary { min-height:44px; }
}
`;

const ICON = { approval: '🛡️', task: '🛠️', timer: '⏱', image: '🖼️', coop: '⛏️', browser: '🌐', consolidation: '🌙' };
const STATE = {
  pending: 'Waiting for you', approved: 'Approved', denied: 'Denied', expired: 'Expired',
  running: 'Running', done: 'Done', failed: 'Failed', cancelled: 'Cancelled', stopped: 'Stopped', ended: 'Ended',
};
const LABEL = { approve: 'Approve', always: 'Always allow', deny: 'Deny', cancel: 'Cancel timer', skip: 'Skip step', stop: 'Stop co-op',
  takeover: 'Take over', handback: 'Hand back', close: 'Close' };
const GROUP = { approval: 'Approvals', task: 'Agent task', timer: 'Timers', image: 'Screen look', coop: 'Co-op Minecraft', browser: 'Live browser', consolidation: 'Memory consolidation' };

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

function injectStyle() {
  if (document.getElementById('cc-style')) return;
  const s = el('style');
  s.id = 'cc-style';
  s.textContent = STYLE;
  document.head.appendChild(s);
}

const mmss = (s) => {
  s = Math.max(0, Math.round(s));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return h ? `${h}h ${String(m).padStart(2, '0')}m` : `${m}:${String(sec).padStart(2, '0')}`;
};

export function groupKey(card) {
  return `${card.anchor ?? 'end'}|${card.kind === 'approval' ? 'approval' : card.tool || card.kind}`;
}

export function mount({ socket, scroll, api }) {
  injectStyle();
  let sock = null;
  try { sock = socket && socket(); } catch (_) { sock = null; }    // not ready yet: cards still draw from /api/cards
  if (api) liveBrowser.attach({ socket: sock, api });
  const cards = new Map();          // card_id -> card
  const busy = new Map();           // card_id -> action in flight
  const errors = new Map();         // card_id -> inline error
  let enabled = true;

  function buildCard(card) {
    const c = el('div', 'cc-card');
    c.dataset.cardId = card.card_id;
    c.dataset.state = card.state || '';
    c.setAttribute('role', 'group');
    c.setAttribute('aria-label', `${GROUP[card.kind] || 'Card'}: ${card.title || ''}`);
    const t = el('div', 'cc-title');
    t.appendChild(el('span', 'cc-kind', ICON[card.kind] || '•'));
    t.appendChild(el('span', '', card.title || ''));
    const st = el('span', 'cc-state');
    if (busy.has(card.card_id) || (card.kind !== 'approval' && card.state === 'running')) {
      st.appendChild(el('span', 'cc-spin'));
      st.appendChild(document.createTextNode(' '));
    }
    st.appendChild(document.createTextNode(busy.has(card.card_id) ? 'Sending…' : (STATE[card.state] || card.state || '')));
    t.appendChild(st);
    c.appendChild(t);

    const d = card.data || {};
    if (card.kind === 'task') {
      const parts = [];
      if (d.step) parts.push(`Step ${d.step}`);
      if (d.tool) parts.push(`using ${d.tool}`);
      if (card.state === 'running' && d.since) parts.push(`${mmss(Date.now() / 1000 - d.since)} elapsed`);
      if (card.state !== 'running' && d.duration_s != null) parts.push(`took ${mmss(d.duration_s)}`);
      if (parts.length) c.appendChild(el('div', 'cc-meta', parts.join(' · ')));
    }
    if (card.kind === 'timer' && d.ends_at) {
      const left = d.ends_at - Date.now() / 1000;
      if (card.state === 'running') {
        c.appendChild(el('div', 'cc-meta', `${mmss(left)} left of ${mmss(d.seconds || 0)}`));
        const bar = el('div', 'cc-bar');
        const fill = el('i');
        fill.style.width = `${Math.max(0, Math.min(100, 100 - (left / (d.seconds || 1)) * 100))}%`;
        bar.appendChild(fill);
        c.appendChild(bar);
      } else {
        c.appendChild(el('div', 'cc-meta', `${mmss(d.seconds || 0)} timer`));
      }
    }
    if (card.kind === 'coop' && d.steps) {
      const parts = [`Step ${Math.min((d.step || 0) + 1, d.steps)} of ${d.steps}`];
      if (d.waiting) parts.push(d.waiting);
      c.appendChild(el('div', 'cc-meta', parts.join(' · ')));
      const bar = el('div', 'cc-bar');
      bar.setAttribute('role', 'progressbar');
      bar.setAttribute('aria-valuemin', '0');
      bar.setAttribute('aria-valuemax', String(d.steps));
      bar.setAttribute('aria-valuenow', String(d.step || 0));
      const fill = el('i');
      fill.style.width = `${Math.max(0, Math.min(100, ((d.step || 0) / d.steps) * 100))}%`;
      bar.appendChild(fill);
      c.appendChild(bar);
    }
    if (card.kind === 'browser') c.appendChild(liveBrowser.body(card));
    if (card.kind === 'consolidation') {
      c.tabIndex = 0;                          // focusable: a screen reader reads the whole card
      if (card.state === 'running') {
        c.setAttribute('aria-busy', 'true');
        c.appendChild(el('div', 'cc-meta', d.step ? `${d.step}…` : 'Starting…'));
      }
      if (card.state === 'done' && d.diary) {
        const det = el('details', 'cc-diary');
        det.appendChild(el('summary', '', 'Read the diary entry'));
        det.appendChild(el('p', '', d.diary));
        c.appendChild(det);
      }
    }
    if (card.kind === 'image') {
      if (d.has_image) {
        const img = el('img', 'cc-img');
        img.alt = 'Thumbnail of your screen';
        img.loading = 'lazy';
        img.src = `/api/cards/image/${encodeURIComponent(card.card_id)}`;
        img.onerror = () => img.replaceWith(el('div', 'cc-meta', 'The picture is no longer kept (Lumi restarted).'));
        c.appendChild(img);
      }
    }
    if (card.kind === 'consolidation' && card.state === 'failed') {
      const e = el('div', 'cc-error', `Sleep cycle failed: ${d.error || card.body || 'unknown error'}`);
      e.setAttribute('role', 'alert');
      c.appendChild(e);
    } else if (card.body) c.appendChild(el('div', 'cc-body', card.body));
    if (card.note) c.appendChild(el('div', 'cc-meta', card.note));

    const acts = card.actions || [];
    if (acts.length) {
      const row = el('div', 'cc-actions');
      for (const a of acts) {
        const b = el('button', a === 'approve' ? 'cc-primary' : '', LABEL[a] || a);
        b.type = 'button';
        b.disabled = busy.has(card.card_id);
        b.addEventListener('click', () => act(card.card_id, a));
        row.appendChild(b);
      }
      c.appendChild(row);
    }
    if (errors.has(card.card_id)) {
      const e = el('div', 'cc-error', errors.get(card.card_id));
      e.setAttribute('role', 'alert');
      c.appendChild(e);
    }
    return c;
  }

  function act(id, action) {
    if (!sock || !sock.connected) {
      errors.set(id, 'Not connected to Lumi. Try again in a moment.');
      draw();
      return;
    }
    errors.delete(id);
    busy.set(id, action);
    draw();
    sock.emit('card_action', { card_id: id, action });
    setTimeout(() => {                         // never a dead spinner
      if (busy.get(id) === action) {
        busy.delete(id);
        errors.set(id, 'No answer from Lumi. Try again.');
        draw();
      }
    }, 10000);
  }

  // Draw every group after its anchor message (or at the end for a card made before any
  // message, or a pending approval whose message is no longer on screen).
  function draw() {
    const box = scroll();
    if (!box) return;
    const focused = document.activeElement && document.activeElement.closest && document.activeElement.closest('.cc-card');
    const focusKey = focused ? [focused.dataset.cardId, document.activeElement.textContent] : null;
    box.querySelectorAll('.cc-row').forEach((n) => n.remove());
    if (!enabled) return;
    const groups = new Map();
    for (const card of cards.values()) {
      const k = groupKey(card);
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(card);
    }
    const tail = box.querySelector('.thinking-msg');
    for (const [k, list] of groups) {
      const anchor = list[0].anchor;
      let at = anchor != null ? box.querySelector(`[data-archive-id="${CSS.escape(String(anchor))}"]`) : null;
      if (!at && anchor != null && !list.some((c) => c.state === 'pending' || c.state === 'running')) continue;
      const row = el('div', 'cc-row');
      row.dataset.group = k;
      const g = el('div', 'cc-group');
      if (list.length > 1) g.appendChild(el('div', 'cc-group-head', `${GROUP[list[0].kind] || 'Cards'} (${list.length})`));
      list.sort((a, b) => a.created_at - b.created_at).forEach((c) => g.appendChild(buildCard(c)));
      row.appendChild(g);
      if (at) {
        // after the anchor message and any card rows already placed after it
        let ref = at;
        while (ref.nextElementSibling && ref.nextElementSibling.classList.contains('cc-row')) ref = ref.nextElementSibling;
        ref.after(row);
      } else if (tail) {
        tail.before(row);
      } else {
        box.appendChild(row);
      }
    }
    if (focusKey) {
      const again = [...box.querySelectorAll(`.cc-card[data-card-id="${CSS.escape(focusKey[0])}"] button`)]
        .find((b) => b.textContent === focusKey[1]);
      if (again) again.focus();
    }
  }

  function setAll(list) {
    cards.clear();
    for (const c of list || []) cards.set(c.card_id, c);
    draw();
  }

  const onCards = (d) => { enabled = !(d && d.enabled === false); setAll(d && d.cards); };
  const onCard = (d) => {
    const c = d && d.card;
    if (!c || !c.card_id) return;
    cards.set(c.card_id, c);
    if (!(c.actions || []).length) busy.delete(c.card_id);
    draw();
  };
  const onResult = (d) => {
    if (!d || !d.card_id) return;
    busy.delete(d.card_id);
    if (d.ok) errors.delete(d.card_id); else errors.set(d.card_id, d.error || 'That didn\u2019t work.');
    draw();
  };
  const onConnect = () => sock.emit('cards_join');
  const handlers = [['chat_cards', onCards], ['chat_card', onCard], ['card_action_result', onResult],
                    ['connect', onConnect]];
  if (sock) {
    for (const [ev, fn] of handlers) sock.on(ev, fn);
    if (sock.connected) sock.emit('cards_join');
  }
  // Elapsed / time left tick in place: only the clock text and the bar of a running task or
  // timer card change, so a button never moves under a click and an open <details> stays open.
  const tick = setInterval(() => {
    const box = scroll();
    if (!box) return;
    for (const c of cards.values()) {
      if (c.state !== 'running' || (c.kind !== 'task' && c.kind !== 'timer')) continue;
      const node = box.querySelector(`.cc-card[data-card-id="${CSS.escape(c.card_id)}"]`);
      if (!node) continue;
      const fresh = buildCard(c);
      const meta = node.querySelector('.cc-meta'), freshMeta = fresh.querySelector('.cc-meta');
      if (meta && freshMeta && meta.textContent !== freshMeta.textContent) meta.textContent = freshMeta.textContent;
      const fill = node.querySelector('.cc-bar > i'), freshFill = fresh.querySelector('.cc-bar > i');
      if (fill && freshFill) fill.style.width = freshFill.style.width;
    }
  }, 1000);

  return {
    decorate: draw,
    cards: () => [...cards.values()],
    destroy() {
      clearInterval(tick);
      if (sock) {
        try { sock.emit('cards_leave'); } catch (_) { /* gone */ }
        for (const [ev, fn] of handlers) sock.off(ev, fn);
      }
      liveBrowser.detach();
      document.querySelectorAll('.cc-row').forEach((n) => n.remove());
    },
  };
}
