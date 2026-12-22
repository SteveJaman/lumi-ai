/* "Help me choose" on the Robinhood page (modules/stock_guide.py): a few questions, an AI you pick, and up
 * to three explained choices plus waiting. Choosing one only fills the order ticket and previews it; placing
 * stays your click there. The countdown is how long the prices are fresh. When it ends you update them:
 * nothing is bought or sold because time ran out. All text is written with textContent. */

const CSS = `
.sg { display:flex; flex-direction:column; gap:12px; }
.sg h3 { margin:0; }
.sg-q { display:grid; grid-template-columns:repeat(auto-fit, minmax(190px, 1fr)); gap:12px; align-items:end; }
.sg-q .wide { grid-column:1 / -1; }
.sg-f { display:flex; flex-direction:column; gap:4px; font-size:12px; color:var(--text-dim); min-width:0; }
.sg-f input, .sg-f select { font:inherit; font-size:14px; color:var(--text); background:var(--bg); border:1px solid var(--border);
  border-radius:8px; padding:0 10px; height:38px; width:100%; box-sizing:border-box; }
.sg p { margin:0; font-size:14px; line-height:1.55; max-width:72ch; overflow-wrap:anywhere; }
.sg p.dim { color:var(--text-dim); font-size:12.5px; }
.sg-acts { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
.sg-acts .btn { min-height:38px; }
.sg-opts { display:grid; grid-template-columns:repeat(auto-fit, minmax(250px, 1fr)); gap:12px; align-items:stretch; }
.sg-o { border:1px solid var(--border); border-radius:10px; padding:12px; display:flex; flex-direction:column; gap:8px; background:var(--bg); min-width:0; }
.sg-o .t { font-size:16px; font-weight:650; color:var(--text); }
.sg-o ul { margin:0; padding-left:18px; font-size:13px; line-height:1.5; overflow-wrap:anywhere; }
.sg-o .l { font-size:12px; font-weight:650; color:var(--text-dim); }
.sg-o .risk { font-size:13px; line-height:1.5; border-left:3px solid #d29922; padding-left:9px; }
.sg-o .btn { margin-top:auto; min-height:38px; }
.sg-o details { font-size:12.5px; color:var(--text-dim); }
.sg-o summary { cursor:pointer; }
.sg-flag { font-size:12.5px; color:#d29922; }
.sg-time { font-size:13px; font-variant-numeric:tabular-nums; color:var(--text-dim); }
`;

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}
const usd = (v) => Number(v).toLocaleString(undefined, { style: 'currency', currency: 'USD' });
const pct = (v) => `${v > 0 ? 'up' : v < 0 ? 'down' : 'flat,'} ${Math.abs(v)}%`;

const GOALS = [['unsure', 'I’m not sure'], ['buy', 'Buy'], ['sell', 'Sell what I have']];
const HORIZONS = [['', 'Choose'], ['days', 'Within days'], ['months', 'In some months'], ['years', 'In several years']];
const RISKS = [['', 'Choose'], ['low', 'Any loss would upset me'], ['some', 'Some ups and downs are fine'], ['high', 'I could lose most of it']];

/** @param {{ api: Function, onPick: (order: object) => void }} o */
export function guideCard({ api, onPick }) {
  if (!document.getElementById('sg-style')) {
    const s = el('style'); s.id = 'sg-style'; s.textContent = CSS; document.head.appendChild(s);
  }
  const node = el('div', 'rh-card rh-wide sg');
  node.hidden = true;
  const form = { engine: 'local', goal: 'unsure', amount: '', horizon: '', risk: '', interest: '' };
  try { form.engine = localStorage.getItem('lumi-guide-ai') || 'local'; } catch (_) {}
  let engines = [];
  let job = null;
  let asking = false;       // the questions are open
  let msg = '';
  let busy = false;
  let freshUntil = 0;
  let waited = false;
  let clock = null;
  let poll = null;

  const button = (text, cls, fn) => {
    const b = el('button', `btn btn-sm ${cls}`.trim(), text);
    b.type = 'button'; b.disabled = busy; b.onclick = fn;
    return b;
  };
  function take(r) {
    job = r.job;
    if (job && job.result) freshUntil = Date.now() + job.price_seconds * 1000;
    clearTimeout(poll);
    if (job && job.state === 'working') poll = setTimeout(refresh, 1200);
  }
  async function refresh() {
    if (!node.isConnected) return;                  // you left the page; it is read again when you come back
    try { take(await api('/api/robinhood/guide')); } catch (e) { msg = e.message; }
    draw();
  }
  async function post(path, body) {
    busy = true; msg = ''; draw();
    try { take(await api(`/api/robinhood/guide/${path}`, { method: 'POST', csrf: true, body })); asking = false; waited = false; }
    catch (e) { msg = e.message; }
    busy = false; draw();
  }

  function field(name, control, wide) {
    const l = el('label', `sg-f${wide ? ' wide' : ''}`, name);
    l.appendChild(control);
    return l;
  }
  function choice(key, options, redraw) {
    const s = el('select');
    for (const [v, t, off] of options) { const o = el('option', '', t); o.value = v; o.disabled = !!off; s.appendChild(o); }
    s.value = form[key];
    s.onchange = () => { form[key] = s.value; if (redraw) draw(); };
    return s;
  }
  function text(key, placeholder, mode, max) {
    const i = el('input');
    i.value = form[key]; i.placeholder = placeholder; i.inputMode = mode; i.maxLength = max; i.autocomplete = 'off';
    i.oninput = () => { form[key] = i.value; };
    return i;
  }

  function drawQuestions() {
    const f = el('form', 'sg-q');
    f.onsubmit = (e) => {
      e.preventDefault();
      try { localStorage.setItem('lumi-guide-ai', form.engine); } catch (_) {}
      post('start', { ...form, amount: form.amount.trim() });
    };
    const ai = engines.find((x) => x.id === form.engine) || {};
    f.append(
      field('What do you want to do?', choice('goal', GOALS, true)),
      field(form.goal === 'sell' ? 'Sell up to how many dollars?' : 'How many dollars?', text('amount', 'Only what you can afford to lose', 'decimal', 8)),
      field('When might you need the money?', choice('horizon', HORIZONS)),
      field('How would a loss feel?', choice('risk', RISKS)),
    );
    if (form.goal !== 'sell') f.appendChild(field('Companies or topics you like (optional)', text('interest', 'Games, Apple, clean energy', 'text', 200)));
    f.appendChild(field('Which AI should help?', choice('engine', engines.map((x) => [x.id, x.ready ? x.label : `${x.label} (not ready)`, !x.ready]), true)));
    const why = el('div', 'wide');
    why.appendChild(el('p', 'dim', ai.note || ''));
    for (const x of engines) if (!x.ready) why.appendChild(el('p', 'dim', x.why));
    const acts = el('div', 'sg-acts wide');
    const go = el('button', 'btn btn-primary btn-sm', busy ? 'Starting…' : 'Research my choices');
    go.type = 'submit'; go.disabled = busy;
    acts.append(go, button('Close', '', () => { asking = false; msg = ''; draw(); }));
    f.append(why, acts);
    node.appendChild(f);
  }

  const title = (o) => (o.order.side === 'buy' ? `Buy ${usd(o.order.dollar_amount)} of ${o.order.symbol}`
    : `Sell ${+o.order.quantity} ${Number(o.order.quantity) === 1 ? 'share' : 'shares'} of ${o.order.symbol}`);

  function optionCard(o) {
    const c = el('div', 'sg-o');
    c.append(el('div', 't', title(o)), el('p', '', o.what));
    c.appendChild(el('p', 'dim', `${usd(o.price)} a share, ${pct(o.month_pct)} in a month, ${pct(o.year_pct)} in a year, not counting dividends.`));
    if (o.moved_pct) c.appendChild(el('div', 'sg-flag', `The price is ${pct(o.moved_pct)} since the research.`));
    for (const f of o.flags) c.appendChild(el('div', 'sg-flag', f));
    const list = (name, rows) => {
      if (!rows.length) return;
      const ul = el('ul');
      for (const r of rows) ul.appendChild(el('li', '', r));
      c.append(el('div', 'l', name), ul);
    };
    list('Why it could fit', o.why);
    list('Why it might not', o.against);
    c.appendChild(el('div', 'risk', o.risk));
    if (o.news.length) {
      const d = el('details');
      d.appendChild(el('summary', '', 'Recent headlines'));
      const ul = el('ul');
      for (const h of o.news) ul.appendChild(el('li', '', h));
      d.appendChild(ul); c.appendChild(d);
    }
    const b = button('Preview this order', 'btn-primary', () => onPick(o.order));
    b.classList.add('sg-pick');
    c.appendChild(b);
    return c;
  }

  function drawResult() {
    const r = job.result;
    if (r.summary) node.appendChild(el('p', '', r.summary));
    for (const n of r.notes) node.appendChild(el('p', 'sg-flag', n));
    if (waited) {
      node.appendChild(el('p', '', 'Okay, nothing was ordered. Your money stays where it is, and you can ask again any time.'));
    } else {
      const opts = el('div', 'sg-opts');
      for (const o of r.options) opts.appendChild(optionCard(o));
      const w = el('div', 'sg-o');
      w.append(el('div', 't', 'Wait'), el('p', '', r.options.length
        ? 'Do nothing for now. That’s a real choice: these companies and funds will still be there tomorrow, and you can read more first.'
        : 'The AI found nothing it could support with the facts, so waiting is the only choice here.'),
        button('I’ll wait', '', () => { waited = true; draw(); }));
      opts.appendChild(w);
      node.appendChild(opts);
      if (r.options.length) {
        const row = el('div', 'sg-acts');
        const left = el('span', 'sg-time');
        const again = button('Update prices', '', () => post('prices', {}));
        row.append(left, again);
        node.appendChild(row);
        const tick = () => {
          const s = Math.max(0, Math.ceil((freshUntil - Date.now()) / 1000));
          left.textContent = job.stale ? 'This research is over 15 minutes old. Ask again.'
            : s ? `Prices are fresh for ${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}. Nothing happens when this ends.`
              : 'These prices are old. Update them to continue.';
          for (const b of node.querySelectorAll('.sg-pick')) b.disabled = busy || !s || job.stale;
          again.disabled = busy || job.stale;
        };
        tick();
        clock = setInterval(() => { if (node.isConnected) tick(); else { clearInterval(clock); clock = null; } }, 1000);
      }
    }
    if (r.learn) node.append(el('h3', '', 'Worth knowing first'), el('p', '', r.learn));
    node.appendChild(el('p', 'dim', `Looked at ${r.looked_at.join(', ')}. The AI can be wrong and isn’t a licensed adviser. It can’t order anything: you preview and place an order yourself.`));
    const acts = el('div', 'sg-acts');
    acts.appendChild(button('Ask again', '', () => { asking = true; draw(); }));
    node.appendChild(acts);
  }

  function draw() {
    clearInterval(clock); clock = null;
    node.replaceChildren(el('h3', '', 'Help me choose'));
    const err = msg || (job && !asking && job.state === 'error' ? job.error : '');
    if (err) { const m = el('div', 'rh-err', err); m.setAttribute('role', 'alert'); node.appendChild(m); }
    if (job && job.state === 'working') {
      const p = el('p', '', `${job.step}…`);
      p.setAttribute('role', 'status');
      node.append(p, el('p', 'dim', 'This usually takes under a minute. You can leave this page and come back.'));
    } else if (asking) drawQuestions();
    else if (job && job.result) drawResult();
    else {
      node.appendChild(el('p', '', 'New to stocks? Answer a few questions and an AI looks up real prices and news, then explains up to three choices in plain words.'));
      const acts = el('div', 'sg-acts');
      acts.appendChild(button(err ? 'Try again' : 'Help me choose', 'btn-primary', () => { asking = true; msg = ''; draw(); }));
      node.appendChild(acts);
    }
  }

  async function load() {
    try {
      engines = (await api('/api/robinhood/guide/engines')).engines;
      if (!(engines.find((x) => x.id === form.engine) || {}).ready) form.engine = 'local';
      take(await api('/api/robinhood/guide'));
      node.hidden = false;
    } catch (_) { node.hidden = true; }              // a phone, or the guide is off
    draw();
  }
  return { node, load };
}
