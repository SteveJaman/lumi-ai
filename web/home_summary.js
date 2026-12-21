/* Home's first row (design/lumi-redesign "Home"): who is here, what's next, what's running and
 * the daily brief. Every tile reads state the app already has:
 *   companion  /api/status (pushed in by app.js's status poll: update(status))
 *   next up    the activity feed's snapshot (socket activity_update: next_event, due_soon)
 *   work       the same snapshot's agent run + /api/duet background tasks
 *   brief      GET /api/brief (modules/daily_brief.py latest(), read only)
 * The cast, timers, feed and utility cards stay below it, unchanged (web/activity.js).
 * A paired (remote) device only gets the companion tile: the rest is on the PC running Lumi. */

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};

const WHO = { lumi: 'Lumi', duo: 'Lumi and Lux', shadow: 'Lux' };
const PART = { memory: 'Memory', mic: 'Microphone', tts: 'Voice', vts: 'Avatar', self_model: 'Self model', discord: 'Discord' };
const OPEN = ['running', 'queued', 'paused', 'waiting'];

function ago(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 90) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

function tile(title, cls) {
  const t = el('section', `home-tile ${cls || ''}`);
  t.setAttribute('aria-label', title);
  const h = el('h2', 'home-tile-h', title);
  const body = el('div', 'home-tile-body');
  const foot = el('div', 'home-tile-foot');
  t.append(h, body, foot);
  return { t, body, foot };
}

function button(label, onClick, primary) {
  const b = el('button', `btn btn-sm${primary ? ' btn-primary' : ''}`, label);
  b.type = 'button';
  b.addEventListener('click', onClick);
  return b;
}

export function mount(root, { api, socket, navigate, canSee, isLocal }) {
  const row = el('div', 'home-today');
  row.setAttribute('role', 'region');
  row.setAttribute('aria-label', 'Today');
  root.prepend(row);

  const who = tile('Companion', 'is-who');
  row.appendChild(who.t);
  const whoName = el('div', 'home-big');
  const whoLine = el('p', 'home-line');
  const whoParts = el('p', 'home-sub');
  who.body.append(whoName, whoLine, whoParts);
  who.foot.appendChild(button('Open chat', () => navigate('chat'), true));

  let next = null, work = null, brief = null;
  if (isLocal) {
    next = tile('Next up', 'is-next');
    work = tile('Active work', 'is-work');
    brief = tile('Daily brief', 'is-brief');
    row.append(next.t, work.t, brief.t);
    if (canSee('tasks')) work.foot.appendChild(button('Open tasks', () => navigate('tasks')));
    if (canSee('pipeline')) work.foot.appendChild(button('Pixel Office', () => navigate('pipeline')));
  }

  let snap = null;
  let duet = null;

  function drawWho(s) {
    if (!s) { whoName.textContent = 'Lumi'; whoLine.textContent = 'Checking in…'; return; }
    const mode = s.chat_mode || 'lumi';
    whoName.textContent = WHO[mode] || 'Lumi';
    whoName.dataset.mode = mode;
    const speaker = s.thinking_speaker === 'shadow' ? 'Lux' : (mode === 'shadow' ? 'Lux' : 'Lumi');
    whoLine.textContent = s.ai_speaking ? `${speaker} is speaking`
      : s.ai_thinking ? `${speaker} is thinking`
      : s.agent_mode ? 'Agent mode is on'
      : 'Here and ready';
    const boot = s.boot || {};
    const parts = Object.entries(PART).filter(([k]) => boot[k] && boot[k].state !== 'skipped');
    const down = parts.filter(([k]) => boot[k].state === 'error').map(([, v]) => v);
    const loading = parts.filter(([k]) => boot[k].state === 'loading').map(([, v]) => v);
    whoParts.dataset.tone = down.length ? 'bad' : loading.length ? 'busy' : 'ok';
    whoParts.textContent = down.length ? `Unavailable: ${down.join(', ')}`
      : loading.length ? `Starting: ${loading.join(', ')}`
      : parts.length ? `${parts.length} of ${parts.length} parts ready` : '';
  }

  function drawNext() {
    if (!next) return;
    next.body.replaceChildren();
    next.foot.replaceChildren();
    const ne = snap && snap.next_event;
    const due = ((snap && snap.due_soon) || []).slice(0, 2);
    if (!snap) { next.body.appendChild(el('p', 'home-sub', 'Waiting for the activity feed…')); return; }
    if (ne) {
      next.body.appendChild(el('div', 'home-big', ne.text));
      if (ne.join && /^https:\/\//i.test(ne.join)) {
        next.foot.appendChild(button('Join', () => window.open(ne.join, '_blank', 'noopener'), true));
      }
    }
    for (const d of due) {
      const line = el('p', 'home-line', d.title || '');
      if (d.text) line.appendChild(el('span', 'home-sub', ` · due ${d.text}`));
      next.body.appendChild(line);
    }
    if (!ne && !due.length) {
      next.body.append(el('div', 'home-big', 'Nothing scheduled'),
        el('p', 'home-sub', 'Add a class or calendar link under Classes and due dates.'));
    }
  }

  function drawWork() {
    if (!work) return;
    work.body.replaceChildren();
    const cur = snap && snap.current;
    if (cur) {
      work.body.appendChild(el('div', 'home-big', cur.task || cur.goal || 'Agent run'));
      work.body.appendChild(el('p', 'home-sub', `Step ${cur.step || 0}${cur.tool ? ` · ${cur.tool}` : ''}`));
    }
    const open = ((duet && duet.tasks) || []).filter((t) => OPEN.includes(t.status));
    for (const t of open.slice(0, cur ? 1 : 2)) {
      const line = el('p', 'home-line', t.goal || 'Background task');
      line.appendChild(el('span', 'home-sub', ` · ${t.status}`));
      work.body.appendChild(line);
    }
    if (!cur && !open.length) {
      work.body.append(el('div', 'home-big', 'Nothing running'),
        el('p', 'home-sub', duet && duet.enabled === false ? 'Background tasks are off.' : 'Queue a background task with !duet in the chat.'));
    }
  }

  async function loadDuet() {
    if (!work) return;
    try { duet = await api('/api/duet'); } catch (_) { duet = null; }
    drawWork();
  }

  async function loadBrief() {
    if (!brief) return;
    brief.body.replaceChildren();
    let r = null;
    try { r = await api('/api/brief'); } catch (_) { r = null; }
    if (!r) { brief.body.appendChild(el('p', 'home-sub', 'The brief is unavailable right now.')); return; }
    const b = r.brief;
    if (!r.enabled && !b) {
      brief.body.append(el('div', 'home-big', 'Briefs are off'), el('p', 'home-sub', 'Turn them on with !brief settings in the chat.'));
      return;
    }
    if (!b) {
      brief.body.append(el('div', 'home-big', 'No brief yet'),
        el('p', 'home-sub', 'Morning and evening briefs arrive the first time you sit down. Ask for one with !brief.'));
      return;
    }
    brief.body.appendChild(el('div', 'home-big', b.title || 'Your brief'));
    if (b.intro) brief.body.appendChild(el('p', 'home-line home-clamp', b.intro));
    if (b.time) brief.body.appendChild(el('p', 'home-sub', ago(b.time)));
  }

  const sock = isLocal && socket ? socket() : null;
  const onSnap = (s) => { if (s && s.type === 'activity_update') { snap = s; drawNext(); drawWork(); } };
  if (sock) sock.on('activity_update', onSnap);
  const timer = isLocal ? setInterval(loadDuet, 15000) : null;

  drawWho(null);
  drawNext();
  loadDuet();
  loadBrief();

  return {
    update(status) { drawWho(status); },
    teardown() {
      if (sock) sock.off('activity_update', onSnap);
      if (timer) clearInterval(timer);
      row.remove();
    },
  };
}
