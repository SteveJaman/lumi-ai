/* The Robinhood page (nav "Robinhood"): each Lumi user connects their own Robinhood account and sees
 * what Robinhood's agent server lets Lumi read (modules/robinhood.py). Orders are the ticket in
 * robinhood_orders.js: off until you turn them on, and sent only by your click. Server text is written
 * with textContent. */

import { orderCard } from './robinhood_orders.js';
import { guideCard } from './stock_guide.js';

const CSS = `
.rh { display:grid; grid-template-columns:minmax(0,1fr) 300px; gap:14px; align-items:start; }
.rh-main, .rh-side { display:flex; flex-direction:column; gap:12px; min-width:0; }
.rh-card { border:1px solid var(--border); border-radius:12px; padding:12px 14px; background:var(--bg-elev); }
.rh-card h3 { margin:0 0 8px; font-size:13px; letter-spacing:.05em; text-transform:uppercase; color:var(--text-dim); }
.rh-muted { color:var(--text-dim); font-size:12px; }
.rh-err { color:#e5534b; font-size:12px; }
.rh-ro { font-size:11px; font-weight:700; border-radius:999px; padding:2px 8px; border:1px solid #3ddc84; color:#3ddc84; }
.rh pre { white-space:pre-wrap; word-break:break-word; font:12px/1.45 ui-monospace,Consolas,monospace; margin:0; padding:8px;
  border-radius:8px; background:var(--bg); border:1px solid var(--border); max-height:420px; overflow:auto; }
.rh-tools { display:flex; flex-direction:column; gap:6px; }
.rh-tool { border:1px solid var(--border); border-radius:8px; padding:6px 8px; }
.rh-tool .n { font-weight:600; font-size:13px; }
.rh-tool input { font:inherit; font-size:12px; color:var(--text); background:var(--bg); border:1px solid var(--border);
  border-radius:6px; padding:3px 6px; margin:4px 4px 0 0; width:130px; }
.rh-tool select { font:inherit; font-size:12px; color:var(--text); background:var(--bg); border:1px solid var(--border);
  border-radius:6px; padding:3px 6px; margin:4px 4px 0 0; }
.rh-tw { overflow:auto; max-height:460px; }
.rh-t { border-collapse:collapse; font-size:12px; width:100%; }
.rh-t th { text-align:left; font-weight:600; color:var(--text-dim); text-transform:capitalize; padding:4px 8px;
  border-bottom:1px solid var(--border); position:sticky; top:0; background:var(--bg-elev); white-space:nowrap; }
.rh-t td { padding:4px 8px; border-bottom:1px solid var(--border); white-space:nowrap; font-variant-numeric:tabular-nums; }
.rh-kv { display:grid; grid-template-columns:repeat(auto-fill, minmax(90px, max-content) minmax(70px, 1fr)); gap:3px 12px; font-size:13px; }
.rh-cards { display:grid; grid-template-columns:repeat(auto-fill, minmax(260px, 1fr)); grid-auto-flow:row dense; gap:10px; align-items:start; }
.rh-cards .rh-card { padding:10px 12px; }
.rh-cards .rh-wide { grid-column:1 / -1; }
.rh-find, .rh-pick { font:inherit; font-size:12px; color:var(--text); background:var(--bg); border:1px solid var(--border);
  border-radius:8px; padding:5px 8px; width:100%; box-sizing:border-box; margin-bottom:6px; }
.rh-clamp { display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; margin-bottom:4px; }
.rh-side { position:sticky; top:0; }
.rh-kv .k { color:var(--text-dim); text-transform:capitalize; }
.rh-sub { margin:10px 0 4px; font-size:12px; font-weight:700; color:var(--text-dim); text-transform:capitalize; }
@media (max-width: 980px) { .rh { grid-template-columns:1fr; } }
`;

function injectStyle() {
  if (document.getElementById('rh-style')) return;
  const s = document.createElement('style');
  s.id = 'rh-style';
  s.textContent = CSS;
  document.head.appendChild(s);
}

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

// ── turning Robinhood's JSON answers into tables ──
const HIDE = new Set(['guide', '_meta', 'instructions']);
const label = (k) => String(k).replace(/^get_/, '').replace(/_/g, ' ');
const MONEY = /(value|cash|price|power|funds|balance|deposits|amount|cost|equity|pnl)$/;
const isPrim = (v) => v === null || ['string', 'number', 'boolean'].includes(typeof v);

function mask(v) {
  const s = String(v ?? '');
  return s.length > 4 ? `••••${s.slice(-4)}` : s;
}

function fmt(key, v) {
  if (v === null || v === undefined || v === '') return '—';
  if (/account_number$/.test(key)) return mask(v);
  if (typeof v === 'boolean') return v ? 'yes' : 'no';
  const n = Number(v);
  if (MONEY.test(key) && v !== '' && Number.isFinite(n)) {
    return n.toLocaleString(undefined, { style: 'currency', currency: 'USD' });
  }
  if (typeof v === 'string' && /^-?\d+\.\d{5,}$/.test(v)) return String(+n.toFixed(6));   // 1.000000 -> 1
  return String(v);
}

function table(rows) {
  const cols = [];
  for (const r of rows.slice(0, 20)) {
    for (const [k, v] of Object.entries(r)) if (!HIDE.has(k) && isPrim(v) && !cols.includes(k)) cols.push(k);
  }
  const shown = cols.slice(0, 9);
  const wrap = el('div', 'rh-tw');
  const t = el('table', 'rh-t');
  const hr = el('tr');
  for (const c of shown) hr.appendChild(el('th', '', label(c)));
  t.appendChild(hr);
  for (const r of rows.slice(0, 200)) {
    const tr = el('tr');
    for (const c of shown) tr.appendChild(el('td', '', fmt(c, r[c])));
    t.appendChild(tr);
  }
  wrap.appendChild(t);
  if (rows.length > 200) wrap.appendChild(el('div', 'rh-muted', `${rows.length - 200} more not shown.`));
  if (cols.length > shown.length) wrap.appendChild(el('div', 'rh-muted', `Also: ${cols.slice(9).map(label).join(', ')}.`));
  return wrap;
}

function view(v, depth = 0) {
  if (isPrim(v)) return el('div', '', fmt('', v));
  if (Array.isArray(v)) {
    if (!v.length) return el('div', 'rh-muted', 'None.');
    if (v.every((x) => x && typeof x === 'object' && !Array.isArray(x))) return table(v);
    return el('div', '', v.map((x) => (isPrim(x) ? fmt('', x) : JSON.stringify(x))).join(', '));
  }
  const keys = Object.keys(v).filter((k) => !HIDE.has(k));
  if (keys.length === 1 && !isPrim(v[keys[0]])) return view(v[keys[0]], depth);
  const box = el('div');
  const grid = el('div', 'rh-kv');
  for (const k of keys) {
    if (!isPrim(v[k]) || isZero(v[k]) || v[k] === null) continue;      // zero balances: nothing to read
    grid.append(el('div', 'k', label(k)), el('div', '', fmt(k, v[k])));
  }
  if (grid.children.length) box.appendChild(grid);
  for (const k of keys) {
    if (isPrim(v[k]) || blank(v[k])) continue;
    if (depth >= 3) { box.appendChild(el('div', 'rh-muted', `${label(k)}: (more detail not shown)`)); continue; }
    box.append(el('div', 'rh-sub', label(k)), view(v[k], depth + 1));
  }
  return box;
}

function parsed(text) {
  try { const j = JSON.parse(text); return j && typeof j === 'object' && 'data' in j ? j.data : j; } catch { return undefined; }
}

function blank(v) {
  if (v === null || v === undefined || v === '') return true;
  if (Array.isArray(v)) return v.length === 0;
  if (typeof v === 'object') return Object.keys(v).filter((k) => !HIDE.has(k)).every((k) => blank(v[k]));
  return false;
}

// A section with nothing in it ("no option positions") becomes one line under the cards.
function isEmpty(text) { const d = parsed(text); return d !== undefined && blank(d); }

// A table of several columns gets the full width; small key/value cards sit side by side.
function isWide(text) {
  const d = parsed(text);
  const find = (v) => (Array.isArray(v) ? v : v && typeof v === 'object' ? Object.values(v).find(Array.isArray) : null);
  const rows = find(d);
  return Array.isArray(rows) && rows.length > 0 && typeof rows[0] === 'object' && Object.keys(rows[0]).length > 3;
}

const isZero = (v) => typeof v !== 'boolean' && v !== '' && v !== null && Number(v) === 0;

function render(text, ok) {
  if (!ok) return el('div', 'rh-err', text);
  let j;
  try { j = JSON.parse(text); } catch { return el('pre', '', text); }
  return view(j && typeof j === 'object' && 'data' in j ? j.data : j);
}

export async function renderRobinhoodPage(main, { api }) {
  injectStyle();
  main.innerHTML = '';
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  header.style.display = 'flex';
  const titles = el('div');
  titles.append(el('div', 'page-title', 'Robinhood'),
    el('div', 'page-sub', 'Your own Robinhood account: balances, positions and orders.'));
  const tools = el('div');
  tools.style.cssText = 'display:flex;gap:8px;margin-left:auto;align-items:center';
  const refreshBtn = el('button', 'btn btn-primary btn-sm', 'Refresh');
  const badge = el('span', 'rh-ro', 'Read only');
  tools.append(badge, refreshBtn);
  header.append(titles, tools);
  const body = el('div', 'page-scroll');
  const grid = el('div', 'rh');
  const mainCol = el('div', 'rh-main');
  const side = el('div', 'rh-side');
  grid.append(mainCol, side);
  body.appendChild(grid);
  page.append(header, body);
  main.appendChild(page);

  let st = { connected: false };
  let data = null;
  let msg = '';
  const orders = orderCard({ api, onChange: (s) => {
    badge.textContent = s.enabled ? `Orders on, up to $${s.cap_usd}` : 'Read only';
    badge.style.cssText = s.enabled ? 'color:#d29922;border-color:#d29922' : '';
  } });

  const guide = guideCard({ api, onPick: orders.fill });

  async function load(refresh) {
    msg = '';
    try {
      st = await api('/api/robinhood');
      if (st.connected) data = await api(`/api/robinhood/overview${refresh ? '?refresh=1' : ''}`);
    } catch (e) { msg = e.message; }
    draw();
  }

  function accountCard() {
    const c = el('div', 'rh-card');
    c.appendChild(el('h3', '', 'Your Robinhood'));
    c.appendChild(el('div', 'rh-muted', st.connected
      ? 'Connected for your Lumi login. Lumi reads your account; only you can place an order, on this page.'
      : 'Sign in to your own Robinhood account. Lumi reads it. Orders stay off until you turn them on, and only you can place one.'));
    const b = el('button', 'btn btn-sm', st.connected ? 'Disconnect' : 'Connect Robinhood');
    b.style.marginTop = '8px';
    b.onclick = async () => {
      b.disabled = true;
      try {
        if (st.connected) {
          st = await api('/api/robinhood/connect', { method: 'POST', csrf: true, body: { action: 'disconnect' } });
          data = null; draw();
        } else {
          const r = await api('/api/robinhood/connect', { method: 'POST', csrf: true, body: { action: 'connect' } });
          if (typeof r.auth_url === 'string' && r.auth_url.startsWith('https://robinhood.com/')) {
            window.open(r.auth_url, '_blank', 'noopener');
            b.textContent = 'Finish signing in, then press Refresh';
          } else { msg = 'Robinhood sent an unexpected sign-in address.'; draw(); }
        }
      } catch (e) { msg = e.message; draw(); }
    };
    c.appendChild(b);
    return c;
  }

  // One picker instead of a list of 50 lookups: search, pick, fill its inputs, Show.
  let picked = '';
  function toolsCard() {
    const c = el('div', 'rh-card');
    c.appendChild(el('h3', '', 'Look something up'));
    const tools = (data && data.tools) || [];
    if (!tools.length) { c.appendChild(el('div', 'rh-muted', 'No read-only lookups yet.')); return c; }
    const find = el('input', 'rh-find');
    find.type = 'search';
    find.placeholder = `Search ${tools.length} lookups (quotes, orders, earnings…)`;
    const sel = el('select', 'rh-pick');
    const body = el('div', 'rh-tool');
    const fill = () => {
      const q = find.value.trim().toLowerCase();
      const shown = tools.filter((t) => !q || `${t.name} ${t.description}`.toLowerCase().includes(q));
      sel.replaceChildren(...shown.map((t) => { const o = el('option', '', String(t.title).replace(/^get /, '')); o.value = t.name; return o; }));
      if (shown.some((t) => t.name === picked)) sel.value = picked;
      pick(tools.find((t) => t.name === sel.value));
    };
    find.oninput = fill;
    sel.onchange = () => { picked = sel.value; pick(tools.find((t) => t.name === sel.value)); };
    function pick(t) {
      body.replaceChildren();
      if (!t) { body.appendChild(el('div', 'rh-muted', 'Nothing matches.')); return; }
      if (t.description) body.appendChild(el('div', 'rh-muted rh-clamp', t.description));
      toolForm(t, body);
    }
    c.append(find, sel, body);
    fill();
    return c;
  }

  function toolForm(t, row) {
      const inputs = {};
      const accounts = (data && data.accounts) || [];
      for (const p of t.params || []) {
        let i;
        if (/account_number$/.test(p) && accounts.length) {
          i = el('select');                          // your accounts, shown masked
          for (const a of accounts) {
            const o = el('option', '', a.label);
            o.value = (p === 'rhs_account_number' ? a.rhs_account_number : a.account_number) || a.account_number;
            i.appendChild(o);
          }
        } else {
          i = el('input');
          i.placeholder = label(p) + ((t.required || []).includes(p) ? ' *' : '');
        }
        inputs[p] = i;
        row.appendChild(i);
      }
      const go = el('button', 'btn btn-sm', 'Show');
      go.style.marginTop = '4px';
      const out = el('div');
      go.onclick = async () => {
        go.disabled = true;
        const args = {};
        for (const [k, i] of Object.entries(inputs)) if (i.value.trim()) args[k] = i.value.trim();
        for (const [k, type] of Object.entries(t.types || {})) {     // list inputs: "AAPL, MSFT"
          if (typeof args[k] !== 'string') continue;
          if (type === 'array') args[k] = args[k].split(',').map((s) => s.trim()).filter(Boolean);
          else if (type === 'integer' || type === 'number') args[k] = Number(args[k]);
          else if (type === 'boolean') args[k] = /^(true|yes|1)$/i.test(args[k]);
        }
        try {
          const r = await api('/api/robinhood/call', { method: 'POST', csrf: true, body: { tool: t.name, arguments: args } });
          out.replaceChildren(render(r.text, r.ok));
        } catch (e) { out.replaceChildren(el('div', 'rh-err', e.message)); }
        go.disabled = false;
      };
      row.append(go, out);
  }

  // Signals (modules/trading_scanner.py): a preview-only scan; matches are PREVIEWED, never ordered.
  let sig = null;
  let sigMsg = '';
  async function loadSignals() {
    try { sig = (await api('/api/robinhood/signals')).log; } catch (e) { sigMsg = e.message; }
  }
  function signalsCard() {
    const c = el('div', 'rh-card rh-wide');
    const head = el('div');
    head.style.cssText = 'display:flex;align-items:center;gap:8px;margin-bottom:6px';
    const h = el('h3', '', 'Signals (preview only)');
    h.style.margin = '0';
    const go = el('button', 'btn btn-sm', 'Scan now');
    go.style.marginLeft = 'auto';
    go.onclick = async () => {
      go.disabled = true; go.textContent = 'Scanning…'; sigMsg = '';
      try { sig = (await api('/api/robinhood/signals', { method: 'POST', csrf: true, body: {} })).log; }
      catch (e) { sigMsg = e.message; }
      draw();
    };
    head.append(h, go);
    c.appendChild(head);
    if (sigMsg) c.appendChild(el('div', 'rh-err', sigMsg));
    if (!sig) {
      c.appendChild(el('div', 'rh-muted', 'EMA20 / VWAP / RSI14 on 15-minute and daily bars. Nothing is ever ordered; press Scan now.'));
      return c;
    }
    const plan = sig.normalized_execution_plan || {};
    c.appendChild(el('div', 'rh-muted',
      `${new Date(sig.timestamp_utc).toLocaleString()} · ${plan.mode || ''} · ${sig.account_verified || 'no agentic account'}` +
      ` · buying power $${sig.buying_power_usd ?? '—'}` + (sig.halted ? ` · ${sig.halted}` : '')));
    const tw = el('div', 'rh-tw');
    const t = el('table', 'rh-t');
    const cols = ['ticker', 'side', 'status', 'limit_price', 'notional_usd', 'take_profit_target', 'stop_loss_trigger'];
    const hr = el('tr');
    for (const k of cols) hr.appendChild(el('th', '', label(k).replace(/ usd$| target$| trigger$/, '')));
    t.appendChild(hr);
    for (const r of sig.executions || []) {
      const tr = el('tr');
      tr.title = r.reason || '';
      for (const k of cols) {
        const td = el('td', '', r[k] ?? '—');
        if (k === 'status' && r.status === 'PREVIEWED') td.style.cssText = 'color:#3ddc84;font-weight:700';
        tr.appendChild(td);
      }
      t.appendChild(tr);
    }
    tw.appendChild(t);
    c.appendChild(tw);
    const d = el('details');
    d.appendChild(el('summary', 'rh-muted', 'JSON log (hover a row for its reason)'));
    d.appendChild(el('pre', '', JSON.stringify(sig, null, 2)));
    c.appendChild(d);
    return c;
  }

  function draw() {
    mainCol.replaceChildren();
    side.replaceChildren(accountCard());
    if (msg) mainCol.appendChild(el('div', 'rh-err', msg));
    if (!st.connected) {
      const c = el('div', 'rh-card');
      c.appendChild(el('h3', '', 'Not connected'));
      c.appendChild(el('div', 'rh-muted', 'Press Connect Robinhood and sign in on robinhood.com. Each person who uses Lumi connects their own account.'));
      mainCol.appendChild(c);
      return;
    }
    if (!data) { mainCol.appendChild(el('div', 'rh-muted', 'Loading…')); return; }
    const title = (s) => (s.label || label(s.tool)).replace(/^get /, '');
    const empty = [];
    const wide = el('div', 'rh-cards');
    wide.append(guide.node, orders.node, signalsCard());
    for (const s of data.sections || []) {
      if (s.ok && isEmpty(s.text)) { empty.push(title(s)); continue; }
      const c = el('div', 'rh-card');
      if (isWide(s.text)) c.classList.add('rh-wide');
      c.appendChild(el('h3', '', title(s)));
      c.appendChild(render(s.text, s.ok));
      wide.appendChild(c);
    }
    mainCol.appendChild(wide);
    const foot = `Read ${new Date(data.at * 1000).toLocaleTimeString()}.` + (empty.length ? ` Nothing in: ${empty.join(', ')}.` : '');
    mainCol.appendChild(el('div', 'rh-muted', foot));
    if (!(data.sections || []).length) mainCol.appendChild(el('div', 'rh-muted', 'Nothing to show yet; try Look something up.'));
    side.appendChild(toolsCard());
  }

  refreshBtn.onclick = async () => { refreshBtn.disabled = true; await load(true); refreshBtn.disabled = false; };
  draw();
  await Promise.all([loadSignals(), orders.load(), guide.load()]);
  await load(false);
}
