const tok = document.getElementById('tok');
const msg = document.getElementById('msg');
chrome.storage.local.get('token').then(({ token }) => { if (token) msg.textContent = 'Paired.'; });
document.getElementById('save').onclick = async () => {
  await chrome.storage.local.set({ token: tok.value.trim() });
  tok.value = '';
  msg.textContent = 'Saved.';
};
document.getElementById('test').onclick = async () => {
  const r = await chrome.runtime.sendMessage({ test: true });
  msg.textContent = r && r.ok ? 'Lumi got it: check the dashboard.' : `Failed: ${(r && r.error) || 'no answer'}`;
};
