const LABELS = {
  unpaired: ['Not paired', ''],
  connected: ['Connected to Lumi', 'ok'],
  failed: ['Pairing failed', 'bad'],
  offline: ['Lumi is not running', 'bad']
};
const statusEl = document.getElementById('status');
const tokenEl = document.getElementById('token');

function show(text, cls) {
  statusEl.classList.add('fade');
  setTimeout(() => {
    statusEl.textContent = text;
    statusEl.className = cls || '';
  }, 120);
}

async function refresh(extra) {
  let r;
  try { r = await browser.runtime.sendMessage({ type: 'status' }); } catch (e) { r = null; }
  const [text, cls] = LABELS[(r && r.status) || 'offline'] || LABELS.offline;
  const tail = extra ? ' · ' + extra : (r && r.last4 ? ' · token ending ' + r.last4 : '');
  show(text + tail, cls);
}

document.getElementById('form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const t = tokenEl.value.trim();
  if (!t) { show('Paste the token first', 'bad'); tokenEl.focus(); return; }
  let r;
  try { r = await browser.runtime.sendMessage({ type: 'save', token: t }); } catch (err) { r = null; }
  tokenEl.value = '';
  if (!r || !r.ok) { show('Could not save the token', 'bad'); return; }
  show('Saved · ending ' + r.last4);
  setTimeout(refresh, 1500);
  setTimeout(refresh, 4000);
});

document.getElementById('clear').addEventListener('click', async () => {
  try { await browser.runtime.sendMessage({ type: 'clear' }); } catch (e) {}
  tokenEl.value = '';
  refresh();
});

refresh();
