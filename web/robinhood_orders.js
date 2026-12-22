/* The order ticket on the Robinhood page (modules/robinhood_orders.py). You fill it, Robinhood simulates
 * it, and only your own click on "Place order" sends it: scripted clicks (isTrusted false) do nothing,
 * no key places an order, and nothing is filled in for you. Server text is written with textContent. */

const CSS = `
.ro { display:flex; flex-direction:column; gap:10px; }
.ro-head { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
.ro-head h3 { margin:0; }
.ro-head .sp { margin-left:auto; }
.ro-form { display:grid; grid-template-columns:repeat(auto-fit, minmax(132px, 1fr)); gap:10px; align-items:end; }
.ro-f { display:flex; flex-direction:column; gap:4px; font-size:12px; color:var(--text-dim); min-width:0; }
.ro-f input, .ro-f select, .ro-cap input { font:inherit; font-size:14px; color:var(--text); background:var(--bg);
  border:1px solid var(--border); border-radius:8px; padding:0 10px; height:38px; width:100%; box-sizing:border-box; }
.ro-cap { display:flex; align-items:center; gap:8px; font-size:13px; color:var(--text-dim); flex-wrap:wrap; }
.ro-cap input { width:90px; height:34px; }
.ro-sum { font-size:17px; font-weight:650; color:var(--text); overflow-wrap:anywhere; }
.ro-line { font-size:13px; line-height:1.5; color:var(--text); overflow-wrap:anywhere; }
.ro-alert { border:1px solid #d29922; border-radius:8px; padding:8px 10px; font-size:13px; overflow-wrap:anywhere; }
.ro-alert b { display:block; margin-bottom:4px; }
.ro-acts { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
.ro-acts .btn { min-height:38px; }
.ro-o { display:flex; align-items:center; gap:10px; padding:6px 0; border-top:1px solid var(--border); font-size:13px; }
.ro-o span { min-width:0; overflow-wrap:anywhere; }
.ro-o .btn { margin-left:auto; }
`;

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

const usd = (v) => Number(v).toLocaleString(undefined, { style: 'currency', currency: 'USD', maximumFractionDigits: 4 });
const shares = (q) => `${+q} ${Number(q) === 1 ? 'share' : 'shares'}`;

/** "Buy $25.00 of AAPL at the market price" */
export function describe(o) {
  const what = o.dollar_amount ? `${usd(o.dollar_amount)} of ${o.symbol}` : `${shares(o.quantity)} of ${o.symbol}`;
  const how = o.type === 'limit'
    ? `at ${usd(o.limit_price)} or ${o.side === 'buy' ? 'less' : 'more'} a share` : 'at the market price';
  return `${o.side === 'buy' ? 'Buy' : 'Sell'} ${what} ${how}`;
}

/** Outside 9:30 to 16:00 New York time on a weekday. Holidays aren't known here. */
export function marketClosed(now = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', weekday: 'short',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(now).map((x) => [x.type, x.value]));
  const m = Number(p.hour) * 60 + Number(p.minute);
  return /Sat|Sun/.test(p.weekday) || m < 570 || m >= 960;
}

function flat(v, into = [], name = '') {
  if (v && typeof v === 'object') for (const [k, x] of Object.entries(v)) flat(x, into, k);
  else if (v !== null && v !== undefined && v !== '') into.push(`${name.replace(/_/g, ' ')}: ${v}`);
  return into;
}

const STATES = { new: 'sent', queued: 'waiting for the market to open', unconfirmed: 'sent', confirmed: 'open',
  partially_filled: 'partly filled', filled: 'filled', pending_cancelled: 'being cancelled', rejected: 'rejected' };

/** @returns {{ node: HTMLElement, load: () => Promise<void>, stop: () => void, fill: (o: object) => void }} */
export function orderCard({ api, onChange }) {
  if (!document.getElementById('ro-style')) {
    const s = el('style'); s.id = 'ro-style'; s.textContent = CSS; document.head.appendChild(s);
  }
  const node = el('div', 'rh-card rh-wide ro');
  const form = { side: 'buy', symbol: '', unit: 'dollars', amount: '', type: 'market', limit: '' };
  let set = null;
  let step = 'form';          // form | preview | sending | done | failed
  let pv = null;              // the preview: { ticket, order, estimate_usd, alerts, disclosure, approve_in_app }
  let until = 0;
  let shownAt = 0;
  let done = null;
  let msg = '';
  let busy = false;
  let open = null;
  let openMsg = '';
  let clock = null;

  const post = (path, body) => api(`/api/robinhood/orders/${path}`, { method: 'POST', csrf: true, body });
  const button = (text, cls, fn) => {
    const b = el('button', `btn btn-sm ${cls}`.trim(), text);
    b.type = 'button';
    b.disabled = busy;
    b.onclick = fn;
    return b;
  };
  async function doing(fn) {
    if (busy) return;
    busy = true; msg = ''; draw();
    try { await fn(); } catch (e) { msg = e.message; }
    busy = false; draw();
  }

  const save = (body) => doing(async () => { set = await post('settings', body); step = 'form'; onChange(set); });

  const preview = () => doing(async () => {
    const body = { symbol: form.symbol, side: form.side, type: form.type };
    if (form.type === 'limit') Object.assign(body, { quantity: form.amount.trim(), limit_price: form.limit.trim() });
    else body[form.unit === 'dollars' ? 'dollar_amount' : 'quantity'] = form.amount.trim();
    pv = await post('preview', body);
    shownAt = Date.now();
    until = shownAt + pv.seconds * 1000;
    step = 'preview';
  });

  async function send(e) {
    // A real click by a person, and not the second half of a double click on Preview.
    if (!e.isTrusted || busy || !pv || Date.now() - shownAt < 1000) return;
    busy = true; msg = ''; step = 'sending'; draw();
    try { done = await post('place', { ticket: pv.ticket }); step = 'done'; }
    catch (err) {
      msg = err.message;
      step = err.status === 502 ? 'failed' : 'form';
    }
    busy = false; draw();
    loadOpen();
  }

  async function loadOpen() {
    openMsg = '';
    try { open = (await api('/api/robinhood/orders/open')).orders; } catch (e) { openMsg = e.message; }
    draw();
  }

  function field(name, control) {
    const l = el('label', 'ro-f', name);
    l.appendChild(control);
    return l;
  }
  function choice(key, options) {
    const s = el('select');
    for (const [v, t] of options) { const o = el('option', '', t); o.value = v; s.appendChild(o); }
    s.value = form[key];
    s.onchange = () => { form[key] = s.value; draw(); };
    return s;
  }
  function text(key, placeholder, mode) {
    const i = el('input');
    i.value = form[key]; i.placeholder = placeholder; i.inputMode = mode; i.autocomplete = 'off'; i.maxLength = 16;
    i.oninput = () => { form[key] = i.value; };
    return i;
  }

  function drawForm() {
    const f = el('form', 'ro-form');
    f.onsubmit = (e) => { e.preventDefault(); preview(); };        // Enter previews; it never places
    f.appendChild(field('Buy or sell', choice('side', [['buy', 'Buy'], ['sell', 'Sell']])));
    f.appendChild(field('Stock', text('symbol', 'Symbol', 'text')));
    f.appendChild(field('Order type', choice('type', [['market', 'Market'], ['limit', 'Limit']])));
    if (form.type === 'market') f.appendChild(field('Amount in', choice('unit', [['dollars', 'Dollars'], ['shares', 'Shares']])));
    const money = form.type === 'market' && form.unit === 'dollars';
    f.appendChild(field(money ? 'Amount' : form.type === 'limit' ? 'Whole shares' : 'Shares', text('amount', '', 'decimal')));
    if (form.type === 'limit') f.appendChild(field('Limit price per share', text('limit', '', 'decimal')));
    const go = el('button', 'btn btn-primary btn-sm', busy ? 'Asking Robinhood…' : 'Preview order');
    go.type = 'submit'; go.disabled = busy; go.style.minHeight = '38px';
    f.appendChild(go);
    node.appendChild(f);
    node.appendChild(el('div', 'rh-muted', 'Previewing places nothing. You see Robinhood’s price first, then decide.'));
  }

  function drawPreview() {
    const o = pv.order;
    node.appendChild(el('div', 'ro-sum', describe(o)));
    node.appendChild(el('div', 'ro-line', `About ${usd(pv.estimate_usd)}, in your Agentic account ${o.account_number}, good for today.`));
    if (pv.alerts) {
      const a = el('div', 'ro-alert');
      a.appendChild(el('b', '', `Robinhood warns: ${pv.alerts.alert_type || 'check this order'}`));
      for (const line of flat({ ...pv.alerts, alert_type: null })) a.appendChild(el('div', '', line));
      node.appendChild(a);
    }
    if (marketClosed()) node.appendChild(el('div', 'ro-line', 'The market looks closed. This order waits until it opens, and the price can change by then.'));
    if (pv.disclosure) node.appendChild(el('div', 'rh-muted', pv.disclosure));
    node.appendChild(el('div', 'ro-line', pv.approve_in_app
      ? 'After you place it here, Robinhood asks you to approve it in its app.'
      : 'This uses real money and goes to the market as soon as you place it.'));
    const acts = el('div', 'ro-acts');
    if (step === 'failed') {
      acts.append(button('Try again', 'btn-primary', send), button('Close', '', () => { step = 'form'; msg = ''; pv = null; draw(); }));
    } else {
      const left = el('span', 'rh-muted');
      const go = button(step === 'sending' ? 'Sending…' : 'Place order', 'btn-primary', send);
      const tick = () => {
        const s = Math.max(0, Math.ceil((until - Date.now()) / 1000));
        if (step !== 'preview') { left.textContent = ''; return; }
        left.textContent = s ? `This preview lasts ${s} more ${s === 1 ? 'second' : 'seconds'}.` : 'This preview is too old. Go back and preview again.';
        if (!s) go.disabled = true;
      };
      acts.append(go, button('Back', '', () => { step = 'form'; msg = ''; pv = null; draw(); }), left);
      tick();
      clock = setInterval(() => { if (node.isConnected) tick(); else stop(); }, 1000);
    }
    node.appendChild(acts);
  }

  function drawDone() {
    const bad = done.state === 'rejected' || done.state === 'failed';
    node.appendChild(el('div', 'ro-sum', bad ? 'Robinhood rejected the order'
      : done.waiting_for_you ? 'Approve it in the Robinhood app' : 'Order sent'));
    node.appendChild(el('div', 'ro-line', done.waiting_for_you
      ? `${describe(pv.order)}. It isn’t placed until you approve it there.`
      : `${describe(pv.order)}. ${bad ? done.reject_reason || 'Robinhood gave no reason.' : `Status: ${STATES[done.state] || done.state.replace(/_/g, ' ')}.`}`));
    const acts = el('div', 'ro-acts');
    acts.appendChild(button('New order', '', () => { step = 'form'; pv = null; done = null; form.amount = ''; form.limit = ''; draw(); }));
    node.appendChild(acts);
  }

  function drawOpen() {
    const head = el('div', 'ro-head');
    const h = el('h3', '', 'Open orders');
    head.append(h, button(open || openMsg ? 'Refresh' : 'Show', 'sp', loadOpen));
    node.appendChild(head);
    if (openMsg) node.appendChild(el('div', 'rh-err', openMsg));
    if (open && !open.length) node.appendChild(el('div', 'rh-muted', 'No open orders.'));
    for (const o of open || []) {
      const row = el('div', 'ro-o');
      const size = o.quantity ? shares(o.quantity) : o.dollars ? usd(o.dollars) : '';
      row.appendChild(el('span', '', `${o.side === 'buy' ? 'Buy' : 'Sell'} ${size} ${o.symbol}${o.price ? ` at ${usd(o.price)}` : ''}, ${STATES[o.state] || String(o.state).replace(/_/g, ' ')}`));
      if (o.state !== 'pending_cancelled') {
        row.appendChild(button('Cancel order', '', (e) => {
          if (!e.isTrusted) return;
          doing(async () => {
            const r = await post('cancel', { order_id: o.id });
            if (!r.accepted) throw new Error('Robinhood didn’t accept the cancel. The order may already be filled.');
            open = (await api('/api/robinhood/orders/open')).orders;
          });
        }));
      }
      node.appendChild(row);
    }
  }

  function draw() {
    clearInterval(clock); clock = null;
    node.replaceChildren();
    if (!set || !set.available) { node.hidden = true; return; }
    node.hidden = false;
    const head = el('div', 'ro-head');
    head.appendChild(el('h3', '', 'Place an order'));
    if (set.enabled && step === 'form') head.appendChild(button('Turn off orders', 'sp', () => save({ enabled: false })));
    node.appendChild(head);
    if (msg) { const m = el('div', 'rh-err', msg); m.setAttribute('role', 'alert'); node.appendChild(m); }
    if (!set.enabled) {
      node.appendChild(el('div', 'ro-line', 'Orders are off. When they’re on, you can buy and sell stocks from this page with real money.'));
      node.appendChild(el('div', 'rh-muted', `Only you can place an order, by pressing Place order here after seeing Robinhood’s preview. Lumi and Lux can’t. It needs an Agentic account at Robinhood and stops anything over $${set.cap_usd}.`));
      const acts = el('div', 'ro-acts');
      acts.appendChild(button('Turn on orders', 'btn-primary', (e) => { if (e.isTrusted) save({ enabled: true }); }));
      node.appendChild(acts);
      return;
    }
    if (step === 'form') {
      drawForm();
      const cap = el('div', 'ro-cap', 'Most per order, in dollars');
      const i = el('input');
      i.type = 'number'; i.min = 1; i.max = set.hard_cap_usd; i.step = 1; i.value = set.cap_usd;
      i.setAttribute('aria-label', 'Most per order, in dollars');
      cap.append(i, button('Save', '', () => save({ cap_usd: Number(i.value) })));
      node.appendChild(cap);
    } else if (step === 'done') drawDone();
    else drawPreview();
    drawOpen();
  }

  /** Fill the ticket with an order from elsewhere on the page and preview it. It never places one. */
  function fill(o) {
    if (!set || !set.available || busy || step === 'sending') return;
    Object.assign(form, { side: o.side, symbol: o.symbol, type: 'market', limit: '',
      unit: o.dollar_amount ? 'dollars' : 'shares', amount: o.dollar_amount || o.quantity });
    step = 'form'; pv = null; done = null; msg = '';
    if (set.enabled) preview(); else { msg = 'Turn on orders first, then press Preview order.'; draw(); }
    node.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }

  function stop() { clearInterval(clock); clock = null; }
  async function load() {
    try { set = await api('/api/robinhood/orders'); onChange(set); } catch (_) { set = null; }   // a phone: host only
    draw();
  }
  return { node, load, stop, fill };
}
