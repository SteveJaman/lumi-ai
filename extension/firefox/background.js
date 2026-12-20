// Lumi browser control: long-polls Lumi's local Event API for commands and runs them in this Firefox.
// The pairing token lives only in browser.storage.local and is never logged.
const BASE = 'http://127.0.0.1:5057/browser';
const LOAD_CAP_MS = 15000;
const BACKOFF_MS = 5000;

let status = 'unpaired'; // unpaired | connected | failed | offline
let generation = 0;      // bumped to stop an old loop when the token changes
let loopRunning = false;
let lastTabId = null;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const errText = (e) => String((e && e.message) || e || 'unknown error');

// Remember the last tab the user (or Lumi) used.
try {
  browser.tabs.onActivated.addListener((i) => { lastTabId = i.tabId; });
  browser.tabs.onCreated.addListener((t) => { if (t.active) lastTabId = t.id; });
  browser.tabs.onRemoved.addListener((id) => { if (id === lastTabId) lastTabId = null; });
} catch (e) { /* keep going */ }

async function getToken() {
  try { const { token } = await browser.storage.local.get('token'); return token || ''; }
  catch (e) { return ''; }
}

function setStatus(s) { status = s; }

function waitForLoad(tabId) {
  return new Promise((resolve) => {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      try { browser.tabs.onUpdated.removeListener(onUpd); } catch (e) {}
      clearTimeout(timer);
      resolve();
    };
    const onUpd = (id, info) => { if (id === tabId && info.status === 'complete') finish(); };
    const timer = setTimeout(finish, LOAD_CAP_MS);
    try { browser.tabs.onUpdated.addListener(onUpd); } catch (e) { finish(); return; }
    browser.tabs.get(tabId).then((t) => { if (t && t.status === 'complete' && t.url !== 'about:blank') finish(); }, finish);
  });
}

async function tabInfo(tabId) {
  const t = await browser.tabs.get(tabId);
  return { ok: true, title: t.title || '', url: t.url || '', text: '', elements: [] };
}

async function activeTabId() {
  if (lastTabId !== null) {
    try { const t = await browser.tabs.get(lastTabId); if (t) return t.id; } catch (e) { lastTabId = null; }
  }
  let tabs = [];
  try { tabs = await browser.tabs.query({ active: true, lastFocusedWindow: true }); } catch (e) {}
  if (!tabs.length) { try { tabs = await browser.tabs.query({ active: true }); } catch (e) {} }
  if (!tabs.length) { try { tabs = await browser.tabs.query({}); } catch (e) {} }
  if (!tabs.length) throw new Error('No open tab to use.');
  return tabs[0].id;
}

async function openUrl(url) {
  let u;
  try { u = new URL(String(url)); } catch (e) { throw new Error('Not a valid URL.'); }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') throw new Error('Only http and https pages can be opened.');
  const tab = await browser.tabs.create({ url: u.href, active: true });
  lastTabId = tab.id;
  await waitForLoad(tab.id);
  return tabInfo(tab.id);
}

async function toContent(action, args) {
  const tabId = await activeTabId();
  let res;
  try {
    res = await browser.tabs.sendMessage(tabId, { type: 'lumi', action, args: args || {} });
  } catch (e) {
    throw new Error("Can't use this page (it may be a browser page or still loading).");
  }
  if (!res || typeof res !== 'object') throw new Error('The page did not answer.');
  if (!res.title || !res.url) {
    try { const t = await browser.tabs.get(tabId); res.title = res.title || t.title || ''; res.url = res.url || t.url || ''; } catch (e) {}
  }
  return res;
}

async function runCommand(cmd) {
  const a = cmd.args || {};
  switch (cmd.action) {
    case 'open': return openUrl(a.url);
    case 'search': return openUrl('https://duckduckgo.com/html/?q=' + encodeURIComponent(String(a.query || '')));
    case 'read': return toContent('read', {});
    case 'scroll': return toContent('scroll', { direction: a.direction, amount: a.amount });
    case 'click': return toContent('click', { n: a.n });
    case 'type': return toContent('type', { n: a.n, text: a.text });
    case 'back': {
      const tabId = await activeTabId();
      await browser.tabs.goBack(tabId);
      await sleep(150);
      await waitForLoad(tabId);
      return tabInfo(tabId);
    }
    default: throw new Error('Unknown action: ' + String(cmd.action));
  }
}

function shape(id, r, error) {
  const out = {
    id,
    ok: !error && r && r.ok !== false,
    title: (r && r.title) || '',
    url: (r && r.url) || '',
    text: (r && r.text) || '',
    elements: Array.isArray(r && r.elements) ? r.elements : []
  };
  const err = error || (r && r.ok === false ? (r.error || 'Failed') : '');
  if (err) { out.ok = false; out.error = err; }
  return out;
}

async function postResult(token, body) {
  try {
    await fetch(BASE + '/result', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Lumi-Token': token },
      body: JSON.stringify(body)
    });
  } catch (e) { /* Lumi will time out on its own side */ }
}

async function loop() {
  if (loopRunning) return;
  loopRunning = true;
  const myGen = generation;
  try {
    while (myGen === generation) {
      const token = await getToken();
      if (!token) { setStatus('unpaired'); break; }
      let resp;
      const ctl = new AbortController();
      const killer = setTimeout(() => ctl.abort(), 35000);
      try {
        resp = await fetch(BASE + '/next?wait=25', { headers: { 'X-Lumi-Token': token }, signal: ctl.signal });
      } catch (e) {
        clearTimeout(killer);
        if (myGen !== generation) break;
        setStatus('offline');
        await sleep(BACKOFF_MS);
        continue;
      }
      clearTimeout(killer);
      if (myGen !== generation) break;
      if (resp.status === 403) { setStatus('failed'); break; }
      if (resp.status === 204) { setStatus('connected'); continue; }
      if (resp.status !== 200) { setStatus('offline'); await sleep(BACKOFF_MS); continue; }
      setStatus('connected');
      let cmd;
      try { cmd = await resp.json(); } catch (e) { await sleep(500); continue; }
      let body;
      try { body = shape(cmd.id, await runCommand(cmd), ''); }
      catch (e) { body = shape(cmd.id, null, errText(e)); }
      await postResult(token, body); // single flight: next poll only after this
    }
  } finally {
    loopRunning = false;
  }
  // A token change during the loop's last moments: start again if needed.
  if (myGen !== generation) loop();
}

browser.runtime.onMessage.addListener((msg) => {
  if (!msg || typeof msg !== 'object') return;
  if (msg.type === 'status') {
    return getToken().then((t) => ({ status: t ? status : 'unpaired', last4: t ? t.slice(-4) : '' }));
  }
  if (msg.type === 'save') {
    const t = String(msg.token || '').trim();
    if (!t) return Promise.resolve({ ok: false });
    return browser.storage.local.set({ token: t }).then(() => {
      generation++; setStatus('offline'); loop();
      return { ok: true, last4: t.slice(-4) };
    }, () => ({ ok: false }));
  }
  if (msg.type === 'clear') {
    return browser.storage.local.remove('token').then(() => {
      generation++; setStatus('unpaired'); return { ok: true };
    }, () => ({ ok: false }));
  }
});

loop();
