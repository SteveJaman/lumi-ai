/* The Robinhood page (nav "Robinhood"): each Lumi user connects their own Robinhood account and sees
 * what Robinhood's agent server lets Lumi read (modules/robinhood.py). Read only: there is no way to
 * place, change or cancel an order or move money from here. Server text is written with textContent.
 */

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

function pretty(text) {
  try { return JSON.stringify(JSON.parse(text), null, 2); } catch { return text; }
}

export async function renderRobinhoodPage(main, { api }) {
  injectStyle();
  main.innerHTML = '';
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  header.style.display = 'flex';
  const titles = el('div');
  titles.append(el('div', 'page-title', 'Robinhood'),
    el('div', 'page-sub', 'Your own Robinhood account, read only: accounts, positions, balances and orders.'));
  const tools = el('div');
  tools.style.cssText = 'display:flex;gap:8px;margin-left:auto;align-items:center';
  const refreshBtn = el('button', 'btn btn-primary btn-sm', 'Refresh');
  tools.append(el('span', 'rh-ro', 'READ ONLY'), refreshBtn);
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
      ? 'Connected for your Lumi login. Lumi can only read; trades happen in Robinhood itself.'
      : 'Sign in to your own Robinhood account. Lumi gets read access only and never places trades or moves money.'));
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

  function toolsCard() {
    const c = el('div', 'rh-card');
    c.appendChild(el('h3', '', 'More to look at'));
    const list = el('div', 'rh-tools');
    for (const t of (data && data.tools) || []) {
      const row = el('div', 'rh-tool');
      row.appendChild(el('div', 'n', t.title));
      if (t.description) row.appendChild(el('div', 'rh-muted', t.description));
      const inputs = {};
      for (const p of t.params || []) {
        const i = el('input');
        i.placeholder = p + ((t.required || []).includes(p) ? ' *' : '');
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
        try {
          const r = await api('/api/robinhood/call', { method: 'POST', csrf: true, body: { tool: t.name, arguments: args } });
          out.replaceChildren(el(r.ok ? 'pre' : 'div', r.ok ? '' : 'rh-err', r.ok ? pretty(r.text) : r.text));
        } catch (e) { out.replaceChildren(el('div', 'rh-err', e.message)); }
        go.disabled = false;
      };
      row.append(go, out);
      list.appendChild(row);
    }
    if (!list.children.length) list.appendChild(el('div', 'rh-muted', 'No read-only tools yet.'));
    c.appendChild(list);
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
    mainCol.appendChild(el('div', 'rh-muted', `Read ${new Date(data.at * 1000).toLocaleTimeString()}.`));
    for (const s of data.sections || []) {
      const c = el('div', 'rh-card');
      c.appendChild(el('h3', '', s.tool.replace(/_/g, ' ')));
      c.appendChild(el(s.ok ? 'pre' : 'div', s.ok ? '' : 'rh-err', s.ok ? pretty(s.text) : s.text));
      mainCol.appendChild(c);
    }
    if (!(data.sections || []).length) mainCol.appendChild(el('div', 'rh-muted', 'Nothing to show yet; try the list on the right.'));
    side.appendChild(toolsCard());
  }

  refreshBtn.onclick = async () => { refreshBtn.disabled = true; await load(true); refreshBtn.disabled = false; };
  draw();
  await load(false);
}
