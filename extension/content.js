// Watches one AI chat tab for "answering" (a Stop button is showing) and tells the background
// worker when that starts and stops. Reads no messages; sends only the site, state and tab title.
(() => {
  const host = location.hostname;
  const site = host.includes('chatgpt') ? 'chatgpt' : host.includes('claude') ? 'claude'
    : host.includes('gemini') ? 'gemini' : host.includes('deepseek') ? 'deepseek'
    : host.includes('perplexity') ? 'perplexity' : host.includes('copilot') ? 'copilot' : null;
  if (!site) return;
  const STOP = /\b(stop (generating|response|streaming|answering)|stop)\b/i;
  const generating = () => [...document.querySelectorAll('button')].some((b) => {
    const label = (b.getAttribute('aria-label') || b.getAttribute('data-testid') || '').trim();
    return STOP.test(label) || /stop-button/i.test(label);
  });
  let busy = false;
  let timer = null;
  const check = () => {
    timer = null;
    const now = generating();
    if (now === busy) return;
    busy = now;
    chrome.runtime.sendMessage({ site, state: now ? 'running' : 'done', title: document.title.slice(0, 100) });
  };
  new MutationObserver(() => { if (!timer) timer = setTimeout(check, 700); })
    .observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['aria-label'] });
})();
