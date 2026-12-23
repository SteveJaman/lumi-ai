/* What the agent team thinks (modules/team.py), on this PC only.
 *
 * - In the team panel: under each agent, its thoughts as it writes them and what it looked up in between.
 *   The one at work is open by itself; the others open when you click them.
 * - Above the finished answer: the same, closed, read from GET /api/chats/thinking when you open it.
 *
 * `team_thought` brings one item at a time, whole, so a missed one only waits for the next.
 */
import { renderMarkdown } from './md.js';

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const secs = (s) => (s >= 60 ? `${Math.floor(s / 60)} min ${Math.round(s % 60)} s` : `${Math.max(1, Math.round(s || 0))} s`);

export function createTeamThinking({ api }) {
  const runs = new Map();       // run id -> {sections: {name: [items]}, steps: [], asked}
  const boxes = new Map();      // "run:section" -> its box in the panel

  const run = (id) => {
    if (!runs.has(id)) {
      runs.set(id, { sections: {}, steps: [], asked: null });
      if (runs.size > 12) { const old = runs.keys().next().value; runs.delete(old); for (const k of boxes.keys()) if (k.startsWith(`${old}:`)) boxes.delete(k); }
    }
    return runs.get(id);
  };

  function item(it) {
    if (it.kind === 'tool') return el('p', `tt-did${it.ok === false ? ' is-bad' : ''}`, it.ok === false ? `${it.text} (didn’t work)` : it.text);
    const d = el('div', 'tt-thought');
    if (it.live) d.textContent = it.text; else renderMarkdown(d, it.text);
    return d;
  }
  function fill(box, items) {
    const stick = !box._seen || box._bottom !== false;
    const kids = [...box.children];
    items.forEach((it, n) => {
      const key = `${it.kind}|${it.live ? 1 : 0}|${it.text.length}|${it.ok}`;
      const old = kids[n];
      if (old && old._key === key) return;
      if (old && it.live && old.classList.contains('tt-thought') && old._live) old.textContent = it.text;
      else { const now = item(it); if (old) old.replaceWith(now); else box.append(now); kids[n] = now; }
      kids[n]._key = key; kids[n]._live = !!it.live;
    });
    kids.slice(items.length).forEach((k) => k.remove());
    box._seen = true;
    if (stick) box.scrollTop = box.scrollHeight;
  }

  function load(id) {
    const r = run(id);
    if (!r.asked) {
      r.asked = api(`/api/chats/thinking?id=${encodeURIComponent(id)}`).then((got) => {
        r.steps = got.steps || [];
        for (const [name, items] of Object.entries(got.thoughts || {})) {
          if ((r.sections[name] || []).length <= items.length) r.sections[name] = items;
        }
        for (const [key, box] of boxes) if (key.startsWith(`${id}:`)) fill(box, r.sections[key.slice(String(id).length + 1)] || []);
        return r;
      }).catch((e) => { r.asked = null; throw e; });
    }
    return r.asked;
  }

  /** The box with one agent's thoughts, for the panel; the same node each time, so it keeps its place. */
  function box(id, section) {
    const key = `${id}:${section}`;
    let b = boxes.get(key);
    if (!b) {
      b = el('div', 'tt-box');
      b.tabIndex = 0;
      b.setAttribute('role', 'region');
      b.setAttribute('aria-label', 'What it was thinking');
      b.addEventListener('scroll', () => { if (b.isConnected && b.clientHeight) { b._bottom = b.scrollTop + b.clientHeight >= b.scrollHeight - 24; b._at = b.scrollTop; } });
      boxes.set(key, b);
    }
    if (!run(id).asked) load(id).catch(() => { /* the next redraw tries again */ });     // also after a reconnect
    fill(b, run(id).sections[section] || []);
    return b;
  }
  /** After the panel was rebuilt: a box taken out and put back starts at its top again. */
  function settle() {
    for (const b of boxes.values()) if (b.isConnected) b.scrollTop = b._bottom === false ? b._at || 0 : b.scrollHeight;
  }

  function thoughtFor(id, section) {
    return (run(id).sections[section] || []).reduce((n, it) => n + (it.kind === 'think' ? it.seconds || 0 : 0), 0);
  }

  /** Above a finished answer in the chat: closed until you open it. */
  function forMessage(id) {
    const d = el('details', 'tt-msg');
    d.append(el('summary', '', 'What the team was thinking'));
    const body = el('div', 'tt-msg-body');
    d.append(body);
    d.addEventListener('toggle', async () => {
      if (!d.open || body.dataset.ready) return;
      body.replaceChildren(el('p', 'tt-note', 'Loading'));
      runs.delete(id);                                     // the saved run, not what this tab caught of it
      let r;
      try { r = await load(id); } catch (e) { body.replaceChildren(el('p', 'tt-note', (e && e.message) || 'Couldn’t load it. Close this and open it again.')); return; }
      const parts = [['plan', 'Lumi', 'planned the work'], ...r.steps.map((s) => [String(s.id), s.name, s.task]), ['answer', 'Lumi', 'wrote the answer']];
      const results = Object.fromEntries(r.steps.map((s) => [String(s.id), s.result]));
      const kids = [];
      for (const [section, name, what] of parts) {
        const items = r.sections[section] || [];
        if (!items.length && !results[section]) continue;
        const part = el('section', 'tt-part');
        const head = el('div', 'tt-who');
        head.setAttribute('role', 'heading'); head.setAttribute('aria-level', '4');
        head.append(el('b', '', name), el('span', '', what));
        const t = thoughtFor(id, section);
        if (t) head.append(el('span', 'tt-secs', `Thought for ${secs(t)}`));
        part.append(head, ...items.map(item));
        if (results[section]) { const got = el('div', 'tt-result'); renderMarkdown(got, results[section]); part.append(el('p', 'tt-did', 'Its result'), got); }
        kids.push(part);
      }
      body.replaceChildren(...(kids.length ? kids : [el('p', 'tt-note', 'Nothing was kept for this answer.')]));
      body.dataset.ready = '1';
    });
    return d;
  }

  function listen(sock) {
    sock.on('team_thought', (p) => {
      if (!p || !p.item) return;
      const r = run(p.task);
      const items = r.sections[p.section] || (r.sections[p.section] = []);
      if (p.index > items.length) { r.asked = null; load(p.task).catch(() => {}); return; }     // missed some
      items[p.index] = p.item;
      const b = boxes.get(`${p.task}:${p.section}`);
      if (b) fill(b, items);
    });
    sock.on('connect', () => { for (const r of runs.values()) r.asked = null; });
  }

  return { box, settle, forMessage, listen, thoughtFor, secs };
}
