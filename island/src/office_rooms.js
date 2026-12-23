/*
 * The office's rooms: Lumi's own, and one for each chat with an agent team (modules/office_rooms.py).
 *
 * Shared by the web app (web/office_rooms.js) and Lumi Island (island/src/office_rooms.js);
 * scripts/sync_themes.py copies it and office_rooms.css over. pipeline.js draws the room; this draws
 * what is around the picture (a card per room, the assignment, the steps) and decides which room shows:
 * the one at work, until you pick another. A room that just finished stays for LINGER_MS before the next
 * team's takes over, so you see the answer land. Looking into a room never switches your chat.
 *
 *   const office = LumiOffice.mount({
 *     strip, now, list,                  // elements: the room cards, the assignment line, the list below
 *     openChat: (chatId) => {},
 *   });
 *   office.attach(pipeline);             // LumiPipeline.mount(...)'s result, once there is one
 *   office.set(rooms);                   // the office_rooms payload's list
 *   office.draw(agents, approvals, rows) // her own office: agent_update, every open approval, her agents' rows
 *   office.shows(approval)               // is its agent in the room you're looking at?
 */
(function () {
  'use strict';

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const LINGER_MS = 12000;
  const STEP = { waiting: 'To do', running: 'Working', done: 'Done', failed: 'Failed', stopped: 'Stopped' };

  // How a room stands, in a word: [text, tone].
  function stateOf(room) {
    const asks = room.members.some((m) => m.status === 'waiting_approval');
    switch (room.status) {
      case 'running': return asks ? ['Needs you', 'ask'] : room.waiting ? [room.waiting === 'paused' ? 'Paused' : 'Waiting', 'held'] : ['Live', 'live'];
      case 'paused': return ['Paused', 'held'];
      case 'queued': return [room.ahead > 1 ? `${room.ahead} before it` : 'Next', 'next'];
      case 'done': return ['Done', 'done'];
      case 'failed': return ['Didn’t finish', 'bad'];
      case 'cancelled': return ['Cancelled', 'off'];
      default: return ['Free', 'off'];
    }
  }
  // What it's doing, in a sentence.
  function lineOf(room) {
    const at = room.steps.find((s) => s.status === 'running');
    switch (room.status) {
      case 'running':
        if (room.waiting) return room.waiting === 'paused' ? 'Paused.' : `Waiting: ${room.waiting}.`;
        if (room.phase === 'answering') return 'Lumi is writing the answer.';
        if (at) return `Step ${at.id} of ${room.steps.length}: ${at.name}.`;
        return 'Lumi is planning the steps.';
      case 'queued': return room.ahead ? 'Starts when the team before it is done. One team works at a time.' : 'Starting.';
      case 'paused': return 'Paused.';
      case 'done': return 'The answer is in the chat.';
      case 'failed': return 'It stopped before there was an answer.';
      case 'cancelled': return 'You cancelled this one.';
      default: return 'Ask for something in this chat and the team starts.';
    }
  }

  function mount(opts) {
    let rooms = [], picked = null, pl = null, shown;
    let agents = {}, approvals = [], rows = [];
    // The room at work shows by itself until you pick one ('' is Lumi's own).
    let following = '', overAt = 0, later = 0;
    function auto() {
      const at = rooms.find((r) => r.id === following), live = rooms.find((r) => r.status === 'running');
      if (!at) following = '';
      if (at && at.status === 'running') { overAt = 0; return following; }
      if (at && !overAt) overAt = Date.now();
      if (!live) return following;
      const left = at ? overAt + LINGER_MS - Date.now() : 0;
      clearTimeout(later);
      if (left > 0) { later = setTimeout(render, left); return following; }
      following = live.id; overAt = 0;
      return following;
    }
    function current() {
      if (picked && !rooms.some((r) => r.id === picked)) picked = null;          // that chat is gone
      const id = picked === null ? auto() : picked;
      return rooms.find((r) => r.id === id) || null;
    }
    function pick(id) {
      picked = id === auto() ? null : id;          // the one at work: follow along again
      render();
    }
    const roomOf = (ap) => (ap.office && rooms.some((r) => r.id === ap.office.room) ? ap.office.room : '');
    const shows = (ap) => roomOf(ap) === ((current() || {}).id || '');

    function render() {
      const room = current();
      if (pl) {
        pl.setRoom(room);
        if (!room) pl.update(agents);
        pl.setApprovals(approvals.filter(shows));
      }
      drawStrip(room);
      drawNow(room);
      drawList(room);
      const id = room ? room.id : '';
      if (id !== shown) { shown = id; if (opts.onRoom) opts.onRoom(room); }
    }

    const cards = new Map();                       // kept between pushes, so a click or focus isn't lost
    function card(id) {
      if (!cards.has(id)) {
        const b = el('button', 'of-room');
        b.type = 'button';
        b.append(el('span', 'of-title'), el('span', 'of-state'), el('span', 'of-steps'));
        b.addEventListener('click', () => pick(id));
        cards.set(id, b);
      }
      return cards.get(id);
    }
    function drawStrip(room) {
      if (!opts.strip) return;
      opts.strip.hidden = !rooms.length;
      const want = [];
      const put = (id, title, sub, state, tone, steps) => {
        const b = card(id), [t, s, dots] = b.children;
        t.textContent = title; b.title = sub ? `${title} (${sub})` : title;
        s.textContent = state; s.className = `of-state is-${tone}`;
        b.setAttribute('aria-pressed', String(((room && room.id) || '') === id));
        const key = steps.map((x) => x.status).join();
        if (dots.dataset.key !== key) { dots.dataset.key = key; dots.replaceChildren(...steps.map((x) => el('i', `is-${x.status}`))); }
        want.push(b);
      };
      const mine = approvals.filter((a) => !roomOf(a)).length;
      const busy = Object.values(agents).some((a) => a && a.status && a.status !== 'idle');
      put('', 'Lumi’s office', '', mine ? 'Needs you' : busy ? 'Working' : 'Free', mine ? 'ask' : busy ? 'live' : 'off', []);
      for (const r of rooms) {
        const asks = approvals.some((a) => roomOf(a) === r.id), [text, tone] = asks ? ['Needs you', 'ask'] : stateOf(r);
        put(r.id, r.title, r.project, text, tone, r.steps);
      }
      want.forEach((b, i) => { if (opts.strip.children[i] !== b) opts.strip.insertBefore(b, opts.strip.children[i] || null); });
      while (opts.strip.children.length > want.length) opts.strip.lastChild.remove();
      for (const id of cards.keys()) if (id && !rooms.some((r) => r.id === id)) cards.delete(id);
    }

    let line = null;
    function drawNow(room) {
      if (!opts.now) return;
      opts.now.hidden = !room;
      if (!room) return;
      if (!line) {
        line = { goal: el('strong', 'of-goal'), what: el('span', 'of-what'), open: el('button', 'of-open', 'Open the chat') };
        line.open.type = 'button';
        line.open.addEventListener('click', () => { const r = current(); if (r && opts.openChat) opts.openChat(r.id); });
        const words = el('div', 'of-words');
        words.append(line.goal, line.what);
        opts.now.append(words, line.open);
      }
      line.goal.textContent = room.goal || room.title;
      line.goal.title = room.goal || room.title;
      line.what.textContent = lineOf(room);
    }

    function drawList(room) {
      if (!opts.list) return;
      let out = rows;
      if (room) {
        const by = new Map(room.members.map((m) => [m.id, m]));
        out = room.steps.length
          ? room.steps.map((s) => {
            const m = by.get(s.agent) || {}, live = s.status === 'running';
            const asks = live && m.status === 'waiting_approval';
            return { name: `${s.id}. ${s.name}`, status: asks ? 'Needs you' : live && room.waiting ? stateOf(room)[0] : STEP[s.status] || s.status,
                     cls: asks ? 'waiting_approval' : s.status === 'failed' ? 'error' : live ? 'executing' : 'idle',
                     task: live && m.task ? m.task : s.task, title: s.task };
          })
          : room.members.filter((m) => m.kind !== 'lead').map((m) => ({ name: m.name, status: 'Ready', cls: 'idle', task: '', title: m.name }));
      }
      opts.list.replaceChildren(...out.map((r) => {
        const li = el('li', `pt s-${r.cls}`);
        li.title = r.title || r.name;
        li.append(el('span', 'pt-name', r.name), el('span', 'pt-status', r.status), el('span', 'pt-task', r.task));
        return li;
      }));
    }

    return {
      attach(pipeline) { pl = pipeline; render(); },
      set(next) { rooms = Array.isArray(next) ? next : []; render(); },
      draw(view, open, list) { agents = view || {}; approvals = open || []; rows = list || []; render(); },
      pick, shows,
      get room() { return current(); },
      destroy() { clearTimeout(later); pl = null; },
    };
  }

  window.LumiOffice = { mount, stateOf, lineOf };
})();
