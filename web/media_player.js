/* The one player for YouTube and Twitch, and your own lists (modules/watch.py).
 *
 * There is one frame, the site's own player, on the body and never moved: moving a frame starts it again. On the
 * YouTube and Twitch pages it lies exactly over their slot; anywhere else it shrinks to the corner with a Stop
 * button. Opening something replaces what was playing, here and in Lumi's other tabs, so nothing plays twice.
 * English subtitles (web/subtitles.js) go under the picture, never over it, and follow it in every size.
 * YouTube tells the page where a video is through its player messages; no script of theirs runs in the page. */

import { subs } from './subtitles.js';

const CSS = `
.mp { position:fixed; z-index:90; display:flex; flex-direction:column; overflow:hidden; background:#07090d; color:#fff; }
.mp[hidden] { display:none; }
.mp iframe { display:block; flex:1; width:100%; min-height:0; border:0; }
.mp-bar { display:none; align-items:center; gap:4px; padding:4px 4px 4px 12px; }
.mp-bar button { flex:none; min-height:36px; padding:0 12px; border:0; border-radius:8px; background:none; color:#fff; font:inherit; font-size:13.5px; font-weight:600; cursor:pointer; }
.mp-bar .mp-name { flex:1; min-width:0; padding:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; text-align:left; }
.mp-bar button:hover { background:rgba(255,255,255,.14); } .mp-bar .mp-name:hover { background:none; text-decoration:underline; text-underline-offset:3px; }
.mp-bar button:focus-visible { outline:2px solid #fff; outline-offset:-2px; }
.mp.mini { box-sizing:content-box; right:64px; bottom:16px; width:var(--mp-w); height:calc(var(--mp-h) + 44px); border:1px solid rgba(255,255,255,.22); border-radius:12px; box-shadow:0 10px 34px rgba(0,0,0,.45); }
.mp.mini .mp-bar { display:flex; flex:none; min-height:44px; box-sizing:border-box; }
.mp .subs { flex:none; height:var(--mp-subs); } .mp .subs[hidden] { display:none; }
.mp.mini.has-subs { height:calc(var(--mp-h) + 44px + var(--mp-subs)); } .mp.mini .subs { --subs-size:15px; padding:6px 10px; }
.mp.large { inset:0; z-index:1200; width:auto; height:auto; } .mp.large .mp-bar { display:flex; order:-1; min-height:48px; padding-left:16px; } .mp.large .subs { --subs-size:clamp(20px, 2.4vw, 30px); padding-bottom:22px; }
.mp-bar button[aria-pressed=true] { background:#fff; color:#07090d; } .mp:not(.large) .mp-wide { display:none; }
body.view-chat .mp.mini { bottom:calc(var(--chat-foot, 84px) + 10px); }
body.mp-mini #main-content :is(.page-scroll, .dashboard-page) { padding-bottom:calc(var(--mp-tall) + 28px) !important; }
body.mp-mini .dashboard-page .page-scroll { padding-bottom:24px !important; }
body.mp-mini .lumi-toasts { bottom:calc(var(--mp-tall) + 28px); }
body.nav-open .mp { visibility:hidden; }
@media (max-width:760px) {
  .mp.mini { right:8px; left:8px; bottom:8px; width:auto; }
  .mp-bar button { min-height:44px; }
  body.mp-mini .notices-toggle, body.mp-mini:not(.view-chat) .notices { bottom:calc(var(--mp-tall) + 16px); }
}
`;
const RULE = { yt: /^[0-9A-Za-z_-]{11}$/, tw: /^[a-z0-9_]{1,25}$/, vod: /^\d{5,15}$/, clip: /^[0-9A-Za-z_-]{5,120}$/ };
const YT = 'https://www.youtube-nocookie.com';
const GONE = { 2: 'YouTube doesn’t know this video.', 5: 'YouTube’s player failed. Try it on YouTube.', 100: 'This video was removed or is private.' };
export const siteOf = (item) => (item.kind === 'yt' ? 'youtube' : 'twitch');
const isLive = (item) => !!item && (item.live || item.kind === 'tw');
export const same = (a, b) => !!a && !!b && a.kind === b.kind && a.id === b.id;
/** The item's own page on YouTube or Twitch. */
export function linkOf(item) {
  if (item.kind === 'yt') return `https://www.youtube.com/watch?v=${item.id}`;
  return item.kind === 'vod' ? `https://www.twitch.tv/videos/${item.id}` : item.kind === 'clip' ? `https://clips.twitch.tv/${item.id}` : `https://www.twitch.tv/${item.id}`;
}
function source(item, at) {
  const parent = `parent=${encodeURIComponent(location.hostname)}`;
  if (item.kind === 'yt') return `${YT}/embed/${item.id}?autoplay=1&playsinline=1&enablejsapi=1&origin=${encodeURIComponent(location.origin)}${at > 5 ? `&start=${Math.floor(at)}` : ''}`;
  if (item.kind === 'clip') return `https://clips.twitch.tv/embed?clip=${item.id}&autoplay=true&${parent}`;
  return `https://player.twitch.tv/?${item.kind === 'vod' ? `video=v${item.id}` : `channel=${item.id}`}&autoplay=true&${parent}`;
}

let api = null, navigate = () => {}, box, name, text, subBtn, jaBtn, sizeBtn, frame = null, slot = null, watcher = null, now = null, state = {}, large = false, back = null, beat = 0, hello = 0, others = null;
const listeners = new Set();
const tell = () => { for (const fn of [...listeners]) fn(); };

/* ── your lists ── one copy for every page; a failed change says why and leaves them as they were */
const NONE = { topics: [], cats: [], pins: [], mutes: [], queue: [], saved: [], seen: [], groups: {}, history: false };
let mine = NONE, asked = null;
export const lists = {
  get: () => mine,
  load(again) {
    if (!asked || again) asked = api('/api/watch').then((d) => { mine = { ...NONE, ...d }; tell(); }).catch(() => { asked = null; });
    return asked;
  },
  async change(what, body) {
    mine = { ...NONE, ...(await api('/api/watch', { method: 'POST', csrf: true, body: { do: what, ...body } })) };
    tell();
  },
};
const keep = ({ kind, id, title, who, cid, secs, embed }) => ({ kind, id, title, who, cid, secs, embed });
export const kept = (list, item) => mine[list].some((x) => same(x, item));
/** Up next and Saved: on puts it there, off takes it out. */
export const setKept = (what, item, on) => lists.change(what, { item: keep(item), on });

/* ── the player ── */
const phone = () => innerWidth <= 760;
/* Twitch wants 400 by 300 at least, YouTube 200 by 200. */
const small = () => (siteOf(now) === 'youtube' ? (phone() ? [innerWidth - 16, Math.max(200, Math.round((innerWidth - 16) * 9 / 16))] : [360, 203]) : [400, 300]);
function place() {
  if (!now) return;
  const has = subs.shows(), extra = has ? (large ? 150 : SUBS) : 0;
  box.classList.toggle('has-subs', has);
  box.classList.toggle('large', large);
  text.hidden = !has;
  box.style.setProperty('--mp-subs', `${extra}px`);
  if (large) {
    box.classList.remove('mini');
    Object.assign(box.style, { left: '', top: '', width: '', height: '' });
    return;
  }
  const full = !!slot && slot.isConnected;
  box.classList.toggle('mini', !full);
  document.body.classList.toggle('mp-mini', !full);
  if (full) {
    const r = slot.getBoundingClientRect();
    Object.assign(box.style, { left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px` });
    return;
  }
  const [w, h] = small();
  Object.assign(box.style, { left: '', top: '', width: '', height: '' });
  box.style.setProperty('--mp-w', `${w}px`);
  box.style.setProperty('--mp-h', `${h}px`);
  document.body.style.setProperty('--mp-tall', `${h + 44 + extra}px`);
}
/* Subtitles as they come: the lines, and the buttons that turn them on. The page is told only when they start or stop. */
let had = false;
function drawSubs() {
  if (!box) return;
  subs.draw(text);
  subBtn.setAttribute('aria-pressed', String(subs.isOn()));
  jaBtn.setAttribute('aria-pressed', String(subs.ja()));
  jaBtn.hidden = !subs.isOn();
  const key = `${subs.isOn()}${subs.shows()}${subs.ja()}`;
  if (key !== had) { had = key; place(); if (now) tell(); }
}
export const SUBS_TIP = 'Live English subtitles for Japanese or English speech, made on this PC. The graphics card does the work, so games may slow down.';
export const SUBS = 92;                                        // the strip under the picture; the picture keeps its size
const say = (func, args = []) => frame?.contentWindow?.postMessage(JSON.stringify({ event: 'command', func, args, id: 'lumi', channel: 'widget' }), YT);
function onMessage(e) {
  if (e.origin !== YT || !frame || e.source !== frame.contentWindow || typeof e.data !== 'string') return;
  let d;
  try { d = JSON.parse(e.data); } catch { return; }
  clearInterval(hello);
  if (d.event === 'onError') { state.error = GONE[d.info] || 'The owner doesn’t allow this video outside YouTube.'; tell(); return; }
  const i = d.info;
  if (!i || typeof i !== 'object') return;
  if (Number.isFinite(i.currentTime)) state.pos = i.currentTime;
  if (i.duration > 0 && !now.live) now.secs = Math.round(i.duration);
  if (i.playerState === 0 && !state.ended) { state.ended = true; note(); next(); }
}
/* Continue watching: only while you keep it on. */
function note() {
  if (!now || !mine.history || state.error || !api) return;
  lists.change('seen', { item: keep(now), pos: Math.round(state.pos || 0) }).catch(() => {});
}
function next() {
  const n = mine.queue[0];
  if (n) player.open(n);
}
function make() {
  const s = document.createElement('style'), bar = document.createElement('div'), stop = document.createElement('button');
  s.textContent = CSS;
  document.head.append(s);
  box = document.createElement('section');
  box.className = 'mp';
  box.hidden = true;
  box.setAttribute('aria-label', 'Player');
  bar.className = 'mp-bar';
  name = document.createElement('button');
  name.type = stop.type = 'button';
  name.className = 'mp-name';
  name.title = 'Back to the player';
  name.addEventListener('click', () => navigate(now.page || siteOf(now)));
  stop.textContent = 'Stop';
  stop.addEventListener('click', () => player.stop());
  const button = (label, fn, cls = '') => { const b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.className = cls; b.addEventListener('click', fn); return b; };
  subBtn = button('Subtitles', () => player.subtitles(!subs.isOn()));
  subBtn.title = SUBS_TIP;
  jaBtn = button('Japanese text', () => subs.setJa(!subs.ja()), 'mp-wide');
  sizeBtn = button('Smaller', () => player.large(false), 'mp-wide');
  text = document.createElement('div');
  text.className = 'subs';
  text.setAttribute('aria-live', 'polite');
  bar.append(name, subBtn, jaBtn, sizeBtn, stop);
  box.append(text, bar);
  subs.on(drawSubs);
  addEventListener('keydown', (e) => { if (e.key === 'Escape' && large) player.large(false); });
  document.body.append(box);
  watcher = new ResizeObserver(place);
  addEventListener('resize', place);
  addEventListener('message', onMessage);
  addEventListener('pagehide', note);
  others = new BroadcastChannel('lumi-player');                // Lumi's other tabs: one plays at a time
  others.onmessage = (e) => player.stop(e.data === 'subs');
}

export const player = {
  now: () => now,
  error: () => (now && state.error) || '',
  /** On or off for what plays; with a livestream that's also your choice for the next ones. */
  subtitles(v) { if (isLive(now)) subs.remember(v); return subs.set(v); },
  /** Fill the window (Escape or Smaller goes back). The frame stays where it is on the page, so it plays on. */
  large(v) {
    if (!now || v === large) return;
    large = v;
    if (v) back = document.activeElement;
    place();
    if (v) sizeBtn.focus(); else if (back?.isConnected) back.focus();
  },
  /** fn runs when what plays, or your lists, change; returns how to stop that. */
  on(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  open(item, at = 0) {
    if (!RULE[item.kind]?.test(item.id)) return;
    if (item.embed === false) { openOutside(linkOf(item)); return; }
    if (!box) make();
    const wish = !!(item.subs || (isLive(item) && subs.always()));         // asked for with this one, or your choice for livestreams
    if (same(now, item) && !state.error && !state.ended) { now.page = item.page || now.page; if (item.subs) subs.set(true); tell(); return; }
    note();
    now = { ...item };
    state = { pos: at };
    if (frame) frame.remove();
    frame = document.createElement('iframe');
    frame.title = item.title || item.id;
    frame.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
    frame.allowFullscreen = true;
    frame.referrerPolicy = 'strict-origin-when-cross-origin';
    frame.src = source(item, at);
    clearInterval(hello);
    if (item.kind === 'yt') {
      let tries = 0;
      hello = setInterval(() => {
        frame?.contentWindow?.postMessage(JSON.stringify({ event: 'listening', id: 'lumi', channel: 'widget' }), YT);
        say('addEventListener', ['onError']);
        if (++tries > 40) clearInterval(hello);
      }, 500);
    }
    box.prepend(frame);
    name.textContent = item.title || item.id;
    box.hidden = false;
    others.postMessage(wish ? 'subs' : 'play');
    subs.clear();
    subs.set(wish);
    clearInterval(beat);
    beat = setInterval(note, 20000);
    if (kept('queue', item)) setKept('queue', item, false).catch(() => {});
    place();
    tell();
  },
  /** keepSubs: another tab plays now and wants them on. */
  stop(keepSubs = false) {
    if (!now) return;
    note();
    large = false;
    clearInterval(beat);
    clearInterval(hello);
    frame.remove();
    frame = null;
    now = null;
    box.hidden = true;
    document.body.classList.remove('mp-mini');
    if (!keepSubs) { subs.clear(); subs.set(false); }
    tell();
  },
  next,
  place,
  /** The page's place for the player; null when the page goes. A phone is too narrow for Twitch's small player. */
  slot(el) {
    if (watcher && slot) watcher.unobserve(slot);
    slot = el;
    if (!el && now && phone() && siteOf(now) === 'twitch') { player.stop(); return; }
    if (el && watcher) watcher.observe(el);
    place();
  },
};
export function setupPlayer(deps) {
  ({ api, navigate } = deps);
  subs.setup(deps);
  if (box) return;
  make();
  document.addEventListener('click', (e) => {
    const a = e.target.closest?.('a[target="_blank"]');
    if (a && !e.defaultPrevented && OUTSIDE.test(a.href)) { e.preventDefault(); openOutside(a.href); }
  });
}

const OUTSIDE = /^https:\/\/(www\.youtube\.com|(www|clips|dev)\.twitch\.tv)\//;
/** A YouTube or Twitch page in your own Firefox (modules/firefox_links.py), else in a new tab here. */
export async function openOutside(url) {
  let done = false;
  try { done = !!api && (await api('/api/watch', { method: 'POST', csrf: true, body: { do: 'open', url } })).opened; } catch (_) { /* an older Lumi, or another device */ }
  if (!done) window.open(url, '_blank', 'noopener');
}

/** Play it on its site's page: one click from Home or a notification. */
export function watch(item, at = 0) {
  const page = item.site === 'holodex' ? 'holodex' : siteOf(item);
  player.open({ ...item, page }, at);
  if (item.embed !== false) navigate(page);
}
