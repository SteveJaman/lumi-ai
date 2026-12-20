// Lumi browser control: long-polls Lumi's local Event API for commands and runs them in this Firefox.
// The pairing token lives only in browser.storage.local and is never logged.
// Manifest 2 on purpose: Firefox stops idle Manifest 3 background pages, which would end the long poll.
const BASE = 'http://127.0.0.1:5057/browser';
const LOAD_CAP_MS = 15000;
const BACKOFF_MS = 5000;
const MAX_BODY = 15500;

let status = 'unpaired'; // unpaired | connected | failed | offline
let generation = 0;      // bumped to stop an old loop when the token changes
let loopRunning = false;
let readTabId = null;    // the tab the current item numbers belong to
let polling = null;      // AbortController of the waiting poll

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const errText = (e) => String((e && e.message) || e || 'unknown error');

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
    const onUpd = (id, info) => { if (id === tabId && info.status === 'complete') check(); };
    // A new tab first reports its empty about:blank as complete.
    const check = () => browser.tabs.get(tabId).then((t) => { if (t.status === 'complete' && t.url !== 'about:blank') finish(); }, finish);
    const timer = setTimeout(finish, LOAD_CAP_MS);
    try { browser.tabs.onUpdated.addListener(onUpd); } catch (e) { finish(); return; }
    check();
  });
}

async function tabInfo(tabId) {
  const t = await browser.tabs.get(tabId);
  return { ok: true, title: t.title || '', url: t.url || '', text: '', elements: [] };
}

async function activeTabId() {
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
  await waitForLoad(tab.id);
  return tabInfo(tab.id);
}

async function toContent(action, args) {
  const tabId = await activeTabId();
  // Numbers only mean something in the tab they were read from: never click another tab's item 3.
  if ((action === 'click' || action === 'type') && tabId !== readTabId) {
    throw new Error('You switched tabs. Ask Lumi to read this page first.');
  }
  let res;
  try {
    res = await browser.tabs.sendMessage(tabId, { type: 'lumi', action, args: args || {} });
  } catch (e) {
    throw new Error("Can't use this page (it may be a browser page or still loading).");
  }
  if (!res || typeof res !== 'object') throw new Error('The page did not answer.');
  if (action === 'read') readTabId = tabId;
  if (!res.title || !res.url) {
    try { const t = await browser.tabs.get(tabId); res.title = res.title || t.title || ''; res.url = res.url || t.url || ''; } catch (e) {}
  }
  return res;
}

let windowBefore = 'normal'; // how the window was before full screen

async function video(a) {
  if (a.op === 'transcript') return toContent('transcript', {});
  if (a.op !== 'fullscreen' && a.op !== 'exit_fullscreen') return toContent('video', { op: a.op, value: a.value });
  // Pages may only go full screen on the user's own click, so Lumi makes the Firefox window full screen instead.
  const full = a.op === 'fullscreen';
  const res = await toContent('video', { op: full ? 'theater' : 'leave_full' });
  if (res.ok === false) return res;
  const win = await browser.windows.get((await browser.tabs.get(await activeTabId())).windowId);
  if (full && win.state !== 'fullscreen') { windowBefore = win.state; await browser.windows.update(win.id, { state: 'fullscreen' }); }
  if (!full && win.state === 'fullscreen') await browser.windows.update(win.id, { state: windowBefore === 'maximized' ? 'maximized' : 'normal' });
  res.note = (full ? 'Firefox is full screen. ' : 'Left full screen. ') + (res.note || '');
  return res;
}

// Tabs of this window. Numbers come from the last "list", so a closed or moved tab is never guessed.
let tabListIds = [];

async function tabOp(a) {
  const op = String(a.op || '');
  if (op === 'list') {
    const tabs = await browser.tabs.query({ currentWindow: true });
    tabListIds = tabs.map((t) => t.id);
    const text = tabs.map((t, i) => (i + 1) + '. ' + String(t.title || '').slice(0, 120) + (t.active ? ' (current)' : '')).join('\n');
    return { ok: true, title: '', url: '', text, note: tabs.length + ' tabs open.' };
  }
  if (op === 'reload' || op === 'forward') {
    const tabId = await activeTabId();
    if (op === 'reload') await browser.tabs.reload(tabId); else await browser.tabs.goForward(tabId);
    await sleep(150);
    await waitForLoad(tabId);
    return tabInfo(tabId);
  }
  const n = Number(a.n);
  if (!Number.isInteger(n) || n < 1 || n > tabListIds.length) {
    throw new Error('Ask Lumi to list the tabs first, then pick a number from that list.');
  }
  const tabId = tabListIds[n - 1];
  if (op === 'switch') { await browser.tabs.update(tabId, { active: true }); return tabInfo(tabId); }
  if (op === 'close') {
    await browser.tabs.remove(tabId);
    tabListIds = tabListIds.filter((x) => x !== tabId);
    return { ok: true, note: 'Closed tab ' + n + '.' };
  }
  throw new Error('Unknown tab action.');
}

async function runCommand(cmd) {
  const a = cmd.args || {};
  switch (cmd.action) {
    case 'tab': return tabOp(a);
    case 'open': return openUrl(a.url);
    case 'search': return openUrl('https://duckduckgo.com/html/?q=' + encodeURIComponent(String(a.query || '')));
    case 'read': return toContent('read', {});
    case 'scroll': return toContent('scroll', { direction: a.direction, amount: a.amount });
    case 'click': return toContent('click', { n: a.n });
    case 'type': return toContent('type', { n: a.n, text: a.text });
    case 'video': return video(a);
    case 'like': return toContent('like', { url: a.url });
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
    note: (r && r.note) || '',
    elements: Array.isArray(r && r.elements) ? r.elements : []
  };
  // Video transcript data (chapters, caption address) and the playback position, for the Python side.
  if (r && Array.isArray(r.chapters)) out.chapters = r.chapters.slice(0, 60);
  if (r && typeof r.caption_url === 'string') out.caption_url = r.caption_url.slice(0, 1000);
  if (r && typeof r.position === 'number') out.position = r.position;
  const err = error || (r && r.ok === false ? (r.error || 'Failed') : '');
  if (err) { out.ok = false; out.error = err; }
  // Lumi takes at most 16 KB, and pages can have hundreds of links: keep the first ones that fit.
  while (out.elements.length && new TextEncoder().encode(JSON.stringify(out)).length > MAX_BODY) out.elements.pop();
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
      const ctl = polling = new AbortController();
      const killer = setTimeout(() => ctl.abort(), 35000);
      try {
        resp = await fetch(BASE + '/next?wait=' + (status === 'connected' ? 25 : 0), { headers: { 'X-Lumi-Token': token }, signal: ctl.signal });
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
      generation++; setStatus('offline'); if (polling) polling.abort(); loop();
      return { ok: true, last4: t.slice(-4) };
    }, () => ({ ok: false }));
  }
  if (msg.type === 'clear') {
    return browser.storage.local.remove('token').then(() => {
      generation++; setStatus('unpaired'); if (polling) polling.abort(); return { ok: true };
    }, () => ({ ok: false }));
  }
});

loop();
