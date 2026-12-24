/* PC control (Apps, host only): give Lumi a task, pick the apps she may use, watch her do it, take over or
 * stop her. modules/pc_control.py decides what she may do; this page only shows it and passes your clicks.
 * The picture and the state are asked for only while this page is open and visible.
 */

const CSS = `
.pcx { max-width:1180px; margin:0 auto; display:grid; gap:16px; }
.pcx-card { border:1px solid var(--border); border-radius:14px; background:var(--bg-elev); padding:18px; min-width:0; }
.pcx h3 { margin:0 0 10px; font-size:15px; font-weight:600; }
.pcx textarea, .pcx-tell input { width:100%; box-sizing:border-box; font:inherit; font-size:14px; color:var(--text); background:var(--bg);
  border:1px solid var(--border); border-radius:10px; padding:10px 12px; }
.pcx textarea { min-height:104px !important; resize:vertical; }
.pcx-form { display:grid; grid-template-columns:minmax(0,1.15fr) minmax(0,1fr); gap:24px; }
.pcx-pick { display:grid; gap:6px; }
.pcx-pick label { display:grid; grid-template-columns:auto minmax(0,1fr); gap:10px; align-items:start; padding:9px 11px; border:1px solid var(--border);
  border-radius:10px; cursor:pointer; }
.pcx-pick label:has(input:checked) { border-color:var(--accent); background:var(--accent-bg); }
.pcx-pick label:has(input:disabled) { cursor:default; opacity:.6; }
.pcx-pick input { margin:3px 0 0; accent-color:var(--accent); }
.pcx-pick b { display:block; font-size:14px; font-weight:600; }
.pcx-pick small { display:block; font-size:12.5px; line-height:1.4; color:var(--text-dim); overflow:hidden; text-overflow:ellipsis; }
.pcx-apps { max-height:300px; overflow:auto; }
.pcx-apps[hidden] { display:none; }
.pcx-apps small { white-space:nowrap; }
.pcx-head { display:flex; justify-content:space-between; align-items:baseline; gap:10px; }
.pcx-link { border:0; background:none; color:var(--accent); font:inherit; font-size:13px; cursor:pointer; padding:0; }
.pcx-go { display:flex; gap:14px; align-items:center; flex-wrap:wrap; margin-top:16px; }
.pcx-fine { font-size:12.5px; line-height:1.5; color:var(--text-dim); margin:0; }
.pcx-err { color:#e5534b; font-size:13px; min-height:18px; }
.pcx-run { display:grid; grid-template-columns:minmax(0,1fr) 330px; gap:16px; align-items:start; }
.pcx-top { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; margin-bottom:12px; }
.pcx-goal { font-size:16px; font-weight:600; overflow-wrap:anywhere; max-width:62ch; }
.pcx-now { display:flex; align-items:center; gap:8px; margin-top:4px; font-size:13.5px; color:var(--text-dim); }
.pcx-now::before { content:""; width:9px; height:9px; border-radius:50%; background:#3ddc84; flex:none; }
.pcx-now[data-s="waiting"]::before, .pcx-now[data-s="asking"]::before, .pcx-now[data-s="yours"]::before { background:#e5a50a; }
.pcx-now[data-s="failed"]::before, .pcx-now[data-s="stopped"]::before { background:#e5534b; }
.pcx-btns { display:flex; gap:8px; flex-wrap:wrap; }
.pcx-shot { position:relative; border-radius:10px; overflow:hidden; background:#15181d; min-height:220px; display:grid; place-items:center; }
.pcx-shot img { display:block; max-width:100%; max-height:62vh; }
.pcx-shot span { color:#a7b0bd; font-size:13px; padding:24px; text-align:center; }
.pcx-ask { border:1px solid #e5a50a; border-radius:12px; padding:14px; margin-bottom:12px; }
.pcx-ask p { margin:0 0 4px; font-weight:600; overflow-wrap:anywhere; }
.pcx-ask .pcx-btns { margin-top:12px; }
.pcx-tell { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:8px; margin-top:12px; }
.pcx-steps { list-style:none; margin:0; padding:0; display:grid; gap:9px; max-height:62vh; overflow:auto; font-size:13px; }
.pcx-steps li { display:grid; grid-template-columns:40px minmax(0,1fr); gap:8px; line-height:1.4; }
.pcx-steps time { color:var(--text-mute, var(--text-dim)); font-size:12px; padding-top:1px; }
.pcx-steps span { overflow-wrap:anywhere; }
.pcx-steps .bad span { color:#e5534b; } .pcx-steps .you span { color:var(--accent); } .pcx-steps .end span { font-weight:600; }
.pcx-result { white-space:pre-wrap; line-height:1.55; overflow-wrap:anywhere; margin:0 0 14px; max-width:70ch; }
@media (max-width: 1000px) { .pcx-form, .pcx-run { grid-template-columns:minmax(0,1fr); } }
`;

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = String(text);
  return n;
};
const button = (cls, text, run) => {
  const b = el('button', cls, text);
  b.type = 'button';
  b.addEventListener('click', run);
  return b;
};
const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }).replace(/\s?[AP]M/i, '');
const END = { done: 'Done', failed: 'It didn’t work out', stopped: 'Stopped' };

export async function renderPcPage(main, { api, setTeardown }) {
  if (!document.getElementById('pcx-style')) {
    const s = el('style');
    s.id = 'pcx-style';
    s.textContent = CSS;
    document.head.append(s);
  }
  const page = el('div', 'page'), header = el('div', 'page-header'), titles = el('div');
  titles.append(el('div', 'page-title', 'PC control'),
    el('div', 'page-sub', 'Ask her in the chat or out loud, or start a task here. She clicks and types while you watch.'));
  header.append(titles);
  const scroll = el('div', 'page-scroll'), root = el('div', 'pcx');
  scroll.append(root);
  page.append(header, scroll);
  main.replaceChildren(page);

  let gone = false, shown = '', ui = null, timer = 0, busy = false, shotUrl = '';
  const post = (body) => api('/api/pc', { method: 'POST', csrf: true, body });

  async function send(body, err) {
    if (err) err.textContent = '';
    try { draw(await post(body)); } catch (e) { if (err) err.textContent = e.message; }
  }

  // ── the form ──
  async function form(draft) {
    shown = 'form';
    ui = null;
    const card = el('section', 'pcx-card');
    card.append(el('p', 'pcx-fine', 'Looking at what is open…'));
    root.replaceChildren(card);
    let s;
    try { s = await api('/api/pc?full=1'); } catch (e) { card.replaceChildren(el('p', 'pcx-err', e.message)); return; }
    if (gone || shown !== 'form') return;
    if (!s.on) { card.replaceChildren(el('p', 'pcx-fine', 'PC control is off, or this PC doesn’t run Windows.')); return; }

    const goal = el('textarea');
    goal.placeholder = 'e.g. In Paint, draw a red circle and a blue square next to it';
    goal.maxLength = 2000;
    goal.setAttribute('aria-label', 'What should Lumi do?');
    goal.value = draft || s.draft || '';

    const apps = el('div', 'pcx-pick pcx-apps');
    const fillApps = (list, keep = []) => apps.replaceChildren(...(list.length ? list.map((w) => {
      const l = el('label'), i = el('input'), t = el('span');
      i.type = 'checkbox';
      i.value = String(w.id);
      i.checked = keep.includes(i.value);
      t.append(el('b', '', w.app), el('small', '', w.mode === 'look' ? `Look and scroll only. ${w.title}` : w.title));
      l.append(i, t);
      return l;
    }) : [el('p', 'pcx-fine', 'No open apps she could use. Name one in the task and she’ll ask to open it.')]));
    fillApps(s.windows);
    const picked = () => [...apps.querySelectorAll('input:checked')].map((i) => i.value);

    const who = el('div', 'pcx-pick');
    s.engines.forEach((e, n) => {
      const l = el('label'), i = el('input'), t = el('span');
      i.type = 'radio';
      i.name = 'pcx-engine';
      i.value = e.id;
      i.disabled = !e.ready;
      i.checked = s.engines.some((x) => x.ready && x.id === s.engine) ? e.id === s.engine : n === 0;
      t.append(el('b', '', e.label), el('small', '', e.ready ? e.note : e.why));
      l.append(i, t);
      who.append(l);
    });

    const err = el('div', 'pcx-err');
    err.setAttribute('role', 'alert');
    const go = button('btn btn-primary', 'Start', async () => {
      go.disabled = true;
      await send({ do: 'start', goal: goal.value, engine: who.querySelector('input:checked').value, windows: anyBox.checked ? [] : picked().map(Number), anywhere: anyBox.checked }, err);
      go.disabled = false;
    });
    const refresh = button('pcx-link', 'Refresh', async () => {
      try { fillApps((await api('/api/pc?full=1')).windows, picked()); } catch (e) { err.textContent = e.message; }
    });

    const left = el('div'), right = el('div'), head = el('div', 'pcx-head');
    head.append(el('h3', '', 'Apps she may use'), refresh);
    const any = el('label', 'pcx-any'), anyBox = el('input'), anyText = el('span');
    anyBox.type = 'checkbox';
    anyText.append(el('b', '', 'Any app she needs'), el('small', '', 'She can switch to and open apps without asking. What she never touches stays the same.'));
    any.append(anyBox, anyText);
    anyBox.addEventListener('change', () => { apps.hidden = anyBox.checked; });
    const anyPick = el('div', 'pcx-pick');
    anyPick.style.marginBottom = '6px';
    anyPick.append(any);
    left.append(el('h3', '', 'What should Lumi do?'), goal);
    const whoHead = el('h3', '', 'Who decides each step');
    whoHead.style.marginTop = '18px';
    left.append(whoHead, who);
    right.append(head, anyPick, apps);
    const cols = el('div', 'pcx-form');
    cols.append(left, right);
    const foot = el('div', 'pcx-go');
    foot.append(go, el('p', 'pcx-fine', 'Ctrl+Alt+C opens this from any app, and stops her. So do Esc twice and Ctrl+Alt+M. She waits while you use the mouse or keyboard.'));
    const rules = el('p', 'pcx-fine', 'She asks before sending, saving or deleting. Passwords, sign-ins and payments are always yours, and she never touches banking, trading or Lumi’s own windows.');
    rules.style.marginTop = '12px';
    const ear = el('label'), earBox = el('input'), earText = el('span');
    earBox.type = 'checkbox';
    earBox.checked = s.listen;
    earText.append(el('b', '', 'Start when I ask'), el('small', '', 'Say or type it to her on this PC, like “open Notepad and write a packing list”. She may then use any app she’s allowed in.'));
    ear.append(earBox, earText);
    earBox.addEventListener('change', async () => {
      try { await post({ do: 'listen', on: earBox.checked }); } catch (e) { earBox.checked = !earBox.checked; err.textContent = e.message; }
    });
    const earPick = el('div', 'pcx-pick');
    earPick.style.marginBottom = '18px';
    earPick.append(ear);
    card.replaceChildren(earPick, cols, foot, err, rules);
    goal.focus({ preventScroll: true });
  }

  // ── a running or finished task ──
  function runView() {
    shown = 'run';
    const card = el('section', 'pcx-card'), log = el('section', 'pcx-card'), wrap = el('div', 'pcx-run');
    const top = el('div', 'pcx-top'), text = el('div'), goal = el('div', 'pcx-goal'), now = el('div', 'pcx-now');
    now.setAttribute('role', 'status');
    text.append(goal, now);
    const btns = el('div', 'pcx-btns'), err = el('div', 'pcx-err');
    const take = button('btn', 'Take over', () => send({ do: ui.s.taken ? 'back' : 'take' }, err));
    const stop = button('btn btn-danger', 'Stop', () => send({ do: 'stop' }, err));
    btns.append(take, stop);
    top.append(text, btns);
    const ask = el('div', 'pcx-ask');
    ask.hidden = true;
    ask.setAttribute('role', 'alert');
    const result = el('p', 'pcx-result');
    const again = el('div', 'pcx-btns');
    again.append(button('btn btn-primary', 'New task', () => { post({ do: 'clear' }).catch(() => {}); form(); }),
      button('btn', 'Change and run again', () => { const g = ui.s.goal; post({ do: 'clear' }).catch(() => {}); form(g); }));
    const shot = el('div', 'pcx-shot'), img = el('img'), empty = el('span', '', 'The app she’s using shows here.');
    img.alt = 'The app Lumi is using';
    img.hidden = true;
    shot.append(img, empty);
    const tell = el('form', 'pcx-tell'), say = el('input');
    say.placeholder = 'Tell her something, e.g. “use the bigger brush”';
    say.setAttribute('aria-label', 'Tell Lumi something');
    const sayBtn = el('button', 'btn', 'Send');
    tell.append(say, sayBtn);
    tell.addEventListener('submit', (e) => {
      e.preventDefault();
      if (!say.value.trim()) return;
      send({ do: 'tell', text: say.value }, err);
      say.value = '';
    });
    card.append(top, ask, result, again, shot, tell, err);
    const steps = el('ol', 'pcx-steps');
    log.append(el('h3', '', 'Steps'), steps);
    wrap.append(card, log);
    root.replaceChildren(wrap);
    ui = { goal, now, take, btns, ask, askKey: '', result, again, shot, img, empty, tell, say, steps, n: -1, s: null, err };
  }

  function drawAsk(s) {
    const key = s.card ? s.card.id : s.question;
    if (key === ui.askKey) return;
    ui.askKey = key;
    ui.ask.hidden = !key;
    ui.ask.replaceChildren();
    if (s.card) {
      const id = s.card.id, b = el('div', 'pcx-btns');
      b.append(button('btn btn-primary', 'Allow', () => send({ do: 'answer', id, ok: true }, ui.err)),
        button('btn', 'Don’t allow', () => send({ do: 'answer', id, ok: false }, ui.err)));
      ui.ask.append(el('p', '', s.card.action), el('div', 'pcx-fine', s.card.why), b);
    } else if (key) {
      ui.ask.append(el('p', '', s.question), el('div', 'pcx-fine', 'Answer in the box under the picture.'));
      ui.say.focus({ preventScroll: true });
    }
  }

  function draw(snap) {
    const s = snap && snap.session;
    if (gone) return;
    if (!s) { if (shown !== 'form') form(); return; }
    if (shown !== 'run') runView();
    ui.s = s;
    ui.goal.textContent = s.goal;
    ui.now.dataset.s = s.state;
    ui.now.textContent = s.live ? s.note : END[s.state] || 'Finished';
    ui.take.textContent = s.taken ? 'Hand back' : 'Take over';
    ui.result.hidden = s.live;
    ui.result.textContent = s.live ? '' : s.result;
    ui.again.style.display = s.live ? 'none' : '';
    ui.btns.style.display = s.live ? '' : 'none';
    ui.shot.style.display = s.live ? '' : 'none';
    ui.tell.style.display = s.live ? '' : 'none';
    drawAsk(s);
    if (ui.n !== s.steps.length) {
      ui.n = s.steps.length;
      ui.steps.replaceChildren(...(s.steps.length ? s.steps.map((x) => {
        const li = el('li', `${x.ok ? '' : 'bad '}${x.kind}`);
        li.append(el('time', '', clock(x.t)), el('span', '', x.kind === 'you' && !/press Hand back/.test(x.text) ? `You: ${x.text}` : x.text));
        return li;
      }) : [el('li', '', '')]));
      ui.steps.scrollTop = ui.steps.scrollHeight;
    }
  }

  async function picture() {
    if (!ui || !ui.s || !ui.s.live) return;
    const r = await fetch('/api/pc/frame', { credentials: 'same-origin' });
    if (r.status !== 200 || gone || !ui) { if (ui) { ui.img.hidden = true; ui.empty.hidden = false; } return; }
    const url = URL.createObjectURL(await r.blob());
    ui.img.src = url;
    ui.img.hidden = false;
    ui.empty.hidden = true;
    if (shotUrl) URL.revokeObjectURL(shotUrl);
    shotUrl = url;
  }

  async function tick() {
    if (gone) return;
    if (!busy && document.visibilityState === 'visible') {
      busy = true;
      try {
        const s = await api('/api/pc');
        if (s.session || shown === 'run') draw(s);
        await picture();
      } catch { /* the next tick tries again */ }
      busy = false;
    }
    if (!gone) timer = setTimeout(tick, 800);
  }

  setTeardown(() => { gone = true; clearTimeout(timer); if (shotUrl) URL.revokeObjectURL(shotUrl); });
  try { draw(await api('/api/pc')); } catch (e) { root.replaceChildren(el('p', 'pcx-err', e.message)); return; }
  timer = setTimeout(tick, 800);
}
