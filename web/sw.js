/* Lumi's service worker: makes the web app installable (Home Screen, full screen) and
   shows a plain page when Lumi's PC can't be reached. Lumi runs on the PC, so nothing
   works offline beyond that page: pages and files always come from the network first and
   the cache is only a fallback. API calls, sign-in and the live socket are never touched.
   Served at /sw.js (modules/socketIO.py) so its scope is the whole app. */
const VERSION = 'lumi-1.0.0';
const SHELL = ['/web/manifest.json', '/web/icons/icon-192.png', '/web/icons/icon-512.png'];
const NEVER = /^\/(api|auth|socket\.io|login|register|setup|setup-status|logout|healthz|ide|event)(\/|$)/;

const OFFLINE = `<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lumi</title>
<style>body{font:16px system-ui,sans-serif;margin:0;display:grid;place-items:center;min-height:100vh;
background:#F4F9F9;color:#173b3b}main{max-width:22rem;padding:2rem;text-align:center}
button{font:inherit;min-height:44px;padding:0 1.25rem;border:0;border-radius:999px;background:#2f7f78;color:#fff}</style>
<main><h1>Can't reach Lumi</h1><p>Lumi runs on your PC. Check that it's on and that this phone
is on Tailscale or the same network, then try again.</p>
<button onclick="location.reload()">Try again</button></main>`;

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

function keep(req, res) {
  // Only plain same-origin successes: never a redirect to sign-in or an error page.
  if (res && res.ok && res.type === 'basic' && !res.redirected) {
    const copy = res.clone();
    caches.open(VERSION).then((c) => c.put(req, copy));
  }
  return res;
}

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin || NEVER.test(url.pathname)) return;

  if (req.mode === 'navigate') {
    e.respondWith(fetch(req).then((res) => keep(req, res)).catch(() =>
      caches.match(req).then((hit) => hit || new Response(OFFLINE, {
        status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } }))));
    return;
  }
  if (url.pathname.startsWith('/web/')) {
    e.respondWith(fetch(req).then((res) => keep(req, res))
      .catch(() => caches.match(req).then((hit) => hit || Response.error())));
  }
});
