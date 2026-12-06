// Forwards chat-tab states to Lumi's local Event API with the pairing token.
const URL = 'http://127.0.0.1:5057/browser';

async function send(body) {
  const { token } = await chrome.storage.local.get('token');
  if (!token) return { ok: false, error: 'Not paired: paste the token from Lumi\'s dashboard.' };
  try {
    const r = await fetch(URL, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Lumi-Token': token },
                                 body: JSON.stringify(body) });
    const data = await r.json().catch(() => ({}));
    return r.ok ? { ok: true } : { ok: false, error: data.error || `HTTP ${r.status}` };
  } catch (e) {
    return { ok: false, error: 'Lumi isn\'t running (127.0.0.1:5057).' };
  }
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg && msg.test) { send({ site: 'test', state: 'done', title: 'Extension connected' }).then(reply); return true; }
  if (!msg || !msg.site) return false;
  send({ site: msg.site, state: msg.state, title: msg.title, tab: String(sender.tab ? sender.tab.id : '') });
  return false;
});
