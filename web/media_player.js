/* The one player for YouTube, Twitch and Holodex's streams, and your own lists (modules/watch.py).
 *
 * There is one frame, the site's own player, on the body and never moved: moving a frame starts it again. Every size is
 * only another place for the same box, so changing it never reloads what plays:
 *   standard  exactly over the slot of its platform's page        theater  the same slot, with the rest of the page put away
 *             (it scrolls with the page, and goes on in the corner once it is out of sight)
 *   cinema    in the middle of the window, everything else dimmed  mini     in the corner, on any page
 *   full      the whole screen, by Lumi's button; the sites' own full-screen button shows their player alone, without subtitles
 * Standard, theater and cinema are remembered. Opening something replaces what was playing, here and in Lumi's other tabs.
 * The box is the picture, the subtitles (web/subtitles.js) above or below it, never on top (the sites forbid that), and one
 * control bar. YouTube takes play, volume and seeking through its player messages; Twitch and the picture quality have only
 * their own controls, inside the picture. No script of theirs runs in the page. */

import { subs } from './subtitles.js';

const CSS = `
.mp { position:fixed; z-index:90; display:flex; flex-direction:column; overflow:hidden; background:#07090d; color:#fff; border-radius:12px; }
.mp[hidden], .mp-dim[hidden] { display:none; }
.mp iframe { display:block; order:2; flex:1; width:100%; min-height:0; border:0; }
.mp .subs { order:3; flex:none; height:var(--mp-subs); } .mp.above .subs { order:1; } .mp .subs[hidden] { display:none; }
.mp-bar { order:5; flex:none; display:flex; align-items:center; gap:2px; height:48px; box-sizing:border-box; padding:0 6px; }
.mp-bar button { flex:none; display:inline-grid; grid-auto-flow:column; place-items:center; gap:7px; min-width:40px; height:40px; padding:0 9px; border:0; border-radius:9px; background:none; color:#fff; font:inherit; font-size:13.5px; font-weight:600; cursor:pointer; }
.mp-bar button[hidden], .mp-bar [hidden] { display:none; }
.mp-bar button:hover { background:rgba(255,255,255,.14); } .mp-bar button:focus-visible { outline:2px solid #fff; outline-offset:-2px; }
.mp-bar button[aria-pressed=true] { background:rgba(255,255,255,.92); color:#07090d; }
.mp-bar svg { width:20px; height:20px; fill:none; stroke:currentColor; stroke-width:1.9; stroke-linecap:round; stroke-linejoin:round; }
.mp-bar input[type=range] { flex:none; width:84px; accent-color:#fff; cursor:pointer; }
.mp-bar .mp-name { justify-content:start; grid-template-columns:max-content minmax(0, 1fr); min-width:0 !important; flex:1 1 auto !important; overflow:hidden; } .mp-name span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; text-align:left; }
.mp-bar .mp-name .mp-site { overflow:visible; padding:2px 7px; border-radius:6px; background:rgba(255,255,255,.16); font-size:12px; font-weight:650; }
.mp-bar .mp-lang { flex:0 1 auto; max-width:190px; grid-template-columns:auto minmax(0, auto); overflow:hidden; } .mp-lang span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-weight:500; }
.mp-gap { flex:1; } .mp-seek { order:4; flex:none; box-sizing:border-box; width:calc(100% - 24px); height:18px; margin:0 12px; accent-color:#fff; cursor:pointer; } .mp-seek[hidden] { display:none; } .mp-seek:focus-visible { outline:2px solid #fff; outline-offset:-1px; border-radius:6px; }
.mp-time { flex:none; padding:0 6px; font-size:13px; font-variant-numeric:tabular-nums; } .mp-time:empty { display:none; }
.mp-bar .mp-live svg { width:10px; height:10px; } .mp-bar .mp-live[aria-pressed=true] { background:none; color:#fff; } .mp-bar .mp-live[aria-pressed=true] svg { color:#ff4e45; }
.mp.mini { box-sizing:content-box; right:64px; bottom:16px; width:var(--mp-w); height:calc(var(--mp-h) + 48px + var(--mp-subs)); border:1px solid rgba(255,255,255,.22); box-shadow:0 10px 34px rgba(0,0,0,.45); }
.mp:not(.mini) .mp-name, .mp:not(.mini) .mp-back { display:none; } .mp.mini :is(.mp-play, .mp-mute, .mp-vol, .mp-lang, .mp-gap, .mp-seek, .mp-time, .mp-live, .mp-chat, .mp-save, .mp-out, .mp-theater, .mp-cinema, .mp-mini, .mp-full) { display:none; }
.mp.mini .subs { --subs-size:calc(var(--subs-base) * .8) !important; padding:6px 10px; }
/* The corner is small: the newest line only, and under it a bar with the title, subtitles, back and stop. */
.mp.mini .subs .subs-line:not(.subs-now) { display:none; } .mp.mini .subs .subs-main { -webkit-line-clamp:2; }
.mp.mini .mp-bar { overflow:hidden; border-top:1px solid rgba(255,255,255,.14); } .mp.mini .mp-site { display:none; }
.mp.mini .mp-name { grid-template-columns:minmax(0, 1fr); }
.mp.cinema, .mp:fullscreen { z-index:1200; } .mp:fullscreen { inset:0 !important; width:auto !important; height:auto !important; border-radius:0; }
.mp:is(.cinema, .theater, :fullscreen) .subs { --subs-size:calc(var(--subs-base) * 1.3) !important; }
.mp:fullscreen :is(.mp-chat, .mp-mini, .mp-theater, .mp-cinema) { display:none; } .mp.cinema .mp-chat { display:none; }
.mp-dim { position:fixed; inset:0; z-index:1199; background:rgba(3,4,7,.9); }
body.view-chat .mp.mini { bottom:calc(var(--chat-foot, 84px) + 10px); }
body.mp-mini #main-content :is(.page-scroll, .dashboard-page) { padding-bottom:calc(var(--mp-tall) + 28px) !important; }
body.mp-mini .dashboard-page .page-scroll { padding-bottom:24px !important; }
body.mp-mini .lumi-toasts { bottom:calc(var(--mp-tall) + 28px); }
body.nav-open .mp { visibility:hidden; } body:is(.mp-theater, .mp-cinema) .notices-toggle { display:none !important; }
@media (prefers-reduced-motion:no-preference) { .mp-dim:not([hidden]) { animation:mp-dim .22s ease-out; } @keyframes mp-dim { from { opacity:0; } } }
@media (max-width:1100px) { .mp-vol, .mp-lang span { display:none !important; } }
@media (max-width:760px) {
  .mp { border-radius:0; } .mp.mini { right:8px; left:8px; bottom:8px; width:auto; border-radius:12px; }
  .mp-bar button { min-width:44px; height:44px; padding:0 8px; } .mp-bar { overflow-x:auto; scrollbar-width:none; } .mp-theater, .mp-cinema { display:none !important; }
  html[data-ds] body.mp-mini .notices-toggle, body.mp-mini:not(.view-chat) .notices { bottom:calc(var(--mp-tall) + 16px); }
}
`;
const ICON = {
  live: '<circle cx="12" cy="12" r="9" fill="currentColor"/>',
  play: '<path d="M8 5.5l10.5 6.5L8 18.5z"/>', pause: '<path d="M8.5 6v12M15.5 6v12"/>',
  sound: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM15.5 9a4.2 4.2 0 010 6M18 6.5a8 8 0 010 11"/>', muted: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM16 9.5l5 5M21 9.5l-5 5"/>',
  subs: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M7 11h5M15 11h2M7 15h2M12 15h5"/>', gear: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  chat: '<path d="M4 5.5h16v10.5H11l-4.5 3.5V16H4z"/>', save: '<path d="M7 4.5h10v15l-5-4-5 4z"/>', out: '<path d="M13 5h6v6M19 5l-8.5 8.5M17 14v5H5V7h5"/>',
  theater: '<rect x="2.5" y="6" width="19" height="12" rx="2"/>', cinema: '<rect x="6.5" y="8" width="11" height="8" rx="1.5"/><path d="M3 4.5h.01M12 4h.01M21 4.5h.01M3 19.5h.01M12 20h.01M21 19.5h.01"/>',
  mini: '<rect x="3" y="5" width="18" height="14" rx="2"/><rect x="12" y="11.5" width="6.5" height="5" rx="1"/>', full: '<path d="M4 9V4.5h5M15 4.5h5V9M20 15v4.5h-5M9 19.5H4V15"/>',
  small: '<path d="M9 4.5V9H4M20 9h-5V4.5M15 19.5V15h5M4 15h5v4.5"/>', back: '<path d="M5 12h14M12 5l-7 7 7 7"/>', stop: '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
};
const RULE = { yt: /^[0-9A-Za-z_-]{11}$/, tw: /^[a-z0-9_]{1,25}$/, vod: /^\d{5,15}$/, clip: /^[0-9A-Za-z_-]{5,120}$/ };
const YT = 'https://www.youtube-nocookie.com';
const GONE = { 2: 'YouTube doesn’t know this video.', 5: 'YouTube’s player failed. Try it on YouTube.', 100: 'This video was removed or is private.' };
export const siteOf = (item) => (item.kind === 'yt' ? 'youtube' : 'twitch');
/** The Watch page it belongs to: a stream opened from Holodex plays in YouTube's player and stays Holodex's. */
export const platformOf = (item) => (item.page === 'holodex' || item.site === 'holodex' ? 'holodex' : siteOf(item));
const NAME = { youtube: 'YouTube', twitch: 'Twitch', holodex: 'Holodex' };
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

const VIEW = 'lumi-watch-view', VIEWS = ['standard', 'theater', 'cinema'];
let api = null, navigate = () => {}, box, dim, text, ui = {}, frame = null, slot = null, scroller = null, away = false, watcher = null, now = null, state = {}, view = 'standard', mini = false, volume = 100, over = false, back = null, beat = 0, hello = 0, others = null;
try { const v = localStorage.getItem(VIEW); if (VIEWS.includes(v)) view = v; } catch { /* the usual size */ }
/* Volume and mute on YouTube's player, kept by this browser. Twitch keeps its own inside its frame, which Lumi can't read. */
const SOUND = 'lumi-watch-sound';
let saved = null;
try { const s = JSON.parse(localStorage.getItem(SOUND)); if (s?.v >= 0 && s.v <= 100) saved = s; } catch { /* YouTube's own */ }
if (saved) volume = saved.v;
function keepSound() {
  saved = { v: volume, m: !!state.muted };
  if (state.reported) state.given ||= Date.now();      // the player that is here has them: go on listening to it
  try { localStorage.setItem(SOUND, JSON.stringify(saved)); } catch { /* fine */ }
}
/* A new player is told them once, when it is ready. Until it has had time to answer, what it says is its old setting. */
function giveSound() {
  if (!saved || state.given) return;
  state.given = Date.now() + 1500;
  say('setVolume', [saved.v]);
  say(saved.m ? 'mute' : 'unMute');
}
const listeners = new Set();
const tell =() => { for (const fn of [...listeners]) fn(); };

/* ── your lists ── one copy for every page; a failed change says why and leaves them as they were */
const NONE = { topics: [], cats: [], pins: [], mutes: [], queue: [], saved: [], seen: [], groups: {}, history: false };
let mine = NONE, asked = null;
export const lists = {
  get: () => mine,
  load(again) {
    if (!api) return Promise.resolve();                      // a page opened while the app was still starting
    if (!asked || again) asked = api('/api/watch').then((d) => { mine = { ...NONE, ...d }; tell(); }).catch(() => { asked = null; });
    return asked;
  },
  async change(what, body) {
    mine = { ...NONE, ...(await api('/api/watch', { method: 'POST', csrf: true, body: { do: what, ...body } })) };
    tell();
  },
};
const keep = (x) => ({ kind: x.kind, id: x.id, title: x.title, who: x.who, cid: x.cid, secs: x.secs, embed: x.embed, ...(platformOf(x) === 'holodex' ? { page: 'holodex' } : {}) });
export const kept = (list, item) => mine[list].some((x) => same(x, item));
/** Up next and Saved: on puts it there, off takes it out. */
export const setKept = (what, item, on) => lists.change(what, { item: keep(item), on });

/* ── the player ── */
const phone = () => innerWidth <= 760;
/* Twitch wants 400 by 300 at least, YouTube 200 by 200. */
const small = () => (siteOf(now) === 'youtube' ? (phone() ? [innerWidth - 16, Math.max(200, Math.round((innerWidth - 16) * 9 / 16))] : [360, 203]) : [400, 300]);
export const BAR = 48;
const SEEK = 18;                                           // the line above the buttons, where a video can be moved
const bars = (at) => BAR + (at !== 'mini' && canSeek() ? SEEK : 0);
const full = () => !!document.fullscreenElement && document.fullscreenElement === box;
/** Where it is now: standard, theater, cinema, mini or full. Scrolled out of sight on its page, it goes on in the corner. */
const size = () => (phone() ? 'standard' : view);
const where = () => (full() ? 'full' : mini || !slot?.isConnected || (away && size() === 'standard') ? 'mini' : size());
/* The page scrolls: the box goes with its slot. A phone is too narrow for Twitch's small player, so there it only scrolls away. */
function follow() {
  if (!now || !slot?.isConnected) return;
  const r = slot.getBoundingClientRect(), seen = (r.bottom - scroller.getBoundingClientRect().top) / (r.height || 1), was = away;
  away = r.height > 0 && !(phone() && siteOf(now) === 'twitch') && seen < (was ? 0.4 : 0.2);
  if (was !== away) { place(); drawBar(); } else if (where() === 'standard') place();
}
const MORE = { theater: 1.3, cinema: 1.3, full: 1.3, mini: 0.5 };       // the corner shows one line, not two
function place() {
  if (!now) { document.body.classList.remove('mp-theater', 'mp-cinema'); return; }
  const at = where(), has = subs.shows(), extra = has ? subs.tall(MORE[at] || 1) : 0, look = subs.look();
  for (const c of ['mini', 'theater', 'cinema']) box.classList.toggle(c, at === c);
  box.classList.toggle('above', look.place === 'above');
  document.body.classList.toggle('mp-mini', at === 'mini');
  document.body.classList.toggle('mp-theater', at === 'theater');
  document.body.classList.toggle('mp-cinema', at === 'cinema');
  dim.hidden = at !== 'cinema';
  text.hidden = !has;
  box.style.setProperty('--mp-subs', `${extra}px`);
  const size = { s: 15, m: 18, l: 24, xl: 32 }[look.size];
  box.style.setProperty('--subs-base', `${size}px`);
  box.style.setProperty('--subs-size', `${size}px`);
  box.style.clipPath = '';
  const to = (l, t, w, h) => Object.assign(box.style, { left: l, top: t, width: w, height: h });
  if (at === 'cinema') {
    const h = Math.min(innerHeight * 0.96 - bars(at) - extra, innerWidth * 0.94 * 9 / 16), w = h * 16 / 9, all = h + bars(at) + extra;
    to(`${Math.round((innerWidth - w) / 2)}px`, `${Math.round((innerHeight - all) / 2)}px`, `${Math.round(w)}px`, `${Math.round(all)}px`);
  } else if (at === 'mini') {
    const [w, h] = small();
    to('', '', '', '');
    box.style.setProperty('--mp-w', `${w}px`);
    box.style.setProperty('--mp-h', `${h}px`);
    document.body.style.setProperty('--mp-tall', `${h + BAR + extra}px`);
  } else if (at !== 'full') {
    const r = slot.getBoundingClientRect();
    to(`${r.left}px`, `${r.top}px`, `${r.width}px`, `${r.height}px`);
    const over = at === 'standard' && scroller ? scroller.getBoundingClientRect().top - r.top : 0;      // never over what is above the page
    if (over > 0) box.style.clipPath = `inset(${Math.ceil(over)}px 0 0 0)`;
  }
}
/* The control bar says what is true now. The page is told only when subtitles start, stop or change height. */
let had = '';
const icon = (b, name) => {
  if (b.dataset.icon === name) return;
  b.dataset.icon = name;
  const s = document.importNode(new DOMParser().parseFromString(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" aria-hidden="true">${ICON[name]}</svg>`, 'image/svg+xml').documentElement, true), had = b.querySelector('svg');
  if (had) had.replaceWith(s); else b.prepend(s);
};
function drawBar() {
  if (!box || !now) return;
  const at = where(), yt = now.kind === 'yt', b = (n, label, key) => { ui[n].setAttribute('aria-label', label); ui[n].title = key ? `${label} (${key})` : label; };
  const paused = state.play === 2, press = (n, v) => ui[n].setAttribute('aria-pressed', String(v)), saved = kept('saved', now);
  ui.play.hidden = ui.mute.hidden = ui.vol.hidden = !yt;
  icon(ui.play, paused ? 'play' : 'pause'); b('play', paused ? 'Play' : 'Pause', 'K');
  icon(ui.mute, state.muted ? 'muted' : 'sound'); b('mute', state.muted ? 'Sound on' : 'Mute', 'M');
  if (document.activeElement !== ui.vol) ui.vol.value = state.muted ? 0 : volume;
  press('subs', subs.isOn()); b('subs', subs.isOn() ? 'Subtitles off' : 'Subtitles on', 'C');
  const said = subs.status(); ui.lang.querySelector('span').textContent = said; b('lang', `Subtitle settings${said ? `. ${said}` : ''}`);
  const chat = state.chat; ui.chat.hidden = !chat; if (chat) { press('chat', chat.open); b('chat', chat.open ? `Hide ${chat.what}` : `Show ${chat.what}`, 'H'); }
  press('save', saved); b('save', saved ? 'Remove from saved' : now.live || now.kind === 'tw' ? 'Save' : 'Watch later');
  b('out', `Open on ${NAME[siteOf(now)]}`);
  for (const [n, label, key] of [['theater', 'Theater', 'T'], ['cinema', 'Cinema', 'D']]) { press(n, at === n); b(n, at === n ? 'Standard size' : label, key); }
  b('mini', 'Mini player', 'I');
  icon(ui.full, at === 'full' ? 'small' : 'full'); b('full', at === 'full' ? 'Leave full screen' : 'Full screen', 'F');
  ui.name.querySelector('span:last-child').textContent = now.title || now.id;
  ui.name.querySelector('.mp-site').textContent = NAME[platformOf(now)];
  b('name', `Back to the ${NAME[platformOf(now)]} page: ${now.title || now.id}`);
  b('back', 'Bigger', 'I'); b('stop', 'Stop');
  ui.live.querySelector('span').textContent = 'Live'; b('live', 'Go to live');
  drawTime();
}
function drawSubs() {
  if (!box) return;
  subs.draw(text);
  drawBar();
  const key = `${subs.isOn()}${subs.shows()}${subs.tall()}${subs.look().place}${subs.look().size}`;
  if (key !== had) { had = key; place(); if (now) tell(); }
}
const canSeek = () => now?.kind === 'yt' && state.to > state.from && state.seek !== false;
const clockOf = (s) => { const v = Math.max(0, Math.floor(s)), h = Math.floor(v / 3600), m = Math.floor(v / 60) % 60, x = String(v % 60).padStart(2, '0'); return h ? `${h}:${String(m).padStart(2, '0')}:${x}` : `${m}:${x}`; };
/* YouTube says how far back a video or a live stream goes. Twitch's own controls, in its picture, do this for past broadcasts. */
let hadSeek = false;
function drawTime() {
  const on = canSeek(), live = !!now?.live, at = state.drag ?? state.pos ?? 0, late = (state.to || 0) - at;
  ui.seek.hidden = ui.time.hidden = !on;
  ui.live.hidden = !on || !live;
  if (on !== hadSeek) { hadSeek = on; place(); tell(); }      // the page keeps room for one line more
  if (!on) return;
  ui.seek.min = Math.floor(state.from); ui.seek.max = Math.ceil(state.to);
  if (state.drag == null) ui.seek.value = at;
  const text = live ? (late < 20 ? '' : `-${clockOf(late)}`) : `${clockOf(at)} / ${clockOf(state.to)}`;
  if (ui.time.textContent !== text) ui.time.textContent = text;
  ui.seek.setAttribute('aria-valuetext', live ? (late < 20 ? 'Live' : `${clockOf(late)} behind live`) : `${clockOf(at)} of ${clockOf(state.to)}`);
  ui.live.setAttribute('aria-pressed', String(late < 20));
}
const say = (func, args = []) => frame?.contentWindow?.postMessage(JSON.stringify({ event: 'command', func, args, id: 'lumi', channel: 'widget' }), YT);
function onMessage(e) {
  if (e.origin !== YT || !frame || e.source !== frame.contentWindow || typeof e.data !== 'string') return;
  let d;
  try { d = JSON.parse(e.data); } catch { return; }
  clearInterval(hello);
  if (d.event === 'onError') { state.error = GONE[d.info] || 'The owner doesn’t allow this video outside YouTube.'; tell(); return; }
  const i = d.info;
  if (d.event === 'onReady' || i?.playerState === 1) giveSound();
  if (!i || typeof i !== 'object') return;
  if (Number.isFinite(i.currentTime)) state.pos = i.currentTime;
  const p = i.progressState;                                  // how far back it goes, live too
  if (p && Number.isFinite(p.seekableEnd)) Object.assign(state, { from: p.seekableStart || 0, to: p.seekableEnd, seek: p.allowSeeking !== false, head: !!p.isAtLiveHead });
  if (i.duration > 0 && !now.live) now.secs = Math.round(i.duration);
  if (!saved || (state.given && Date.now() >= state.given)) {
    const v = Number.isFinite(i.volume) ? i.volume : volume, m = typeof i.muted === 'boolean' ? i.muted : state.muted;
    const changed = state.reported && (v !== volume || !!m !== !!state.muted);        // the first report is only where it starts
    state.reported ||= Number.isFinite(i.volume) || typeof i.muted === 'boolean';
    volume = v; state.muted = m;
    if (changed) keepSound();                          // changed with YouTube's own controls, in the picture
  }
  if (Number.isFinite(i.playerState)) state.play = i.playerState;
  drawBar();
  if (i.playerState === 0 && !state.ended) { state.ended = true; note(); if (!next()) tell(); }
}
/* Continue watching: only while you keep it on. */
function note() {
  if (!now || !mine.history || state.error || !api) return;
  lists.change('seen', { item: keep(now), pos: now.live ? 0 : Math.round(state.pos || 0) }).catch(() => {});
}
function next() {
  const n = mine.queue.find((x) => now && platformOf(x) === platformOf(now)) || mine.queue[0];
  if (n) player.open(n);
}
/* Single letters, only while something plays, nobody is typing and no dialog is open. */
function onKey(e) {
  if (!now || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
  const at = where(), t = e.target;
  if (t.closest?.('input:not([type=range]), textarea, select, [contenteditable=true], [role=menu], [popover], dialog') || document.querySelector('dialog[open], [popover]:popover-open')) return;
  if (e.key === 'Escape') { if (at === 'cinema') player.view('cinema'); else if (at === 'theater') player.view('theater'); return; }
  if (at === 'mini' && !box.contains(t)) return;                // on another page the letters are that page's
  const yt = now.kind === 'yt', step = { j: -10, l: 10 }[e.key.toLowerCase()];
  const fn = { k: yt && player.toggle, m: yt && player.mute, c: () => player.subtitles(!subs.isOn()), t: () => player.view('theater'), d: () => player.view('cinema'), i: () => player.mini(at !== 'mini'), f: () => player.full(), h: state.chat && state.chat.toggle,
    ...(yt && step && canSeek() ? { [e.key.toLowerCase()]: () => player.seek((state.pos || 0) + step) } : {}) }[e.key.toLowerCase()];
  if (fn) { e.preventDefault(); fn(); }
}
function make() {
  const s = document.createElement('style'), bar = document.createElement('div');
  s.textContent = CSS;
  document.head.append(s);
  box = document.createElement('section');
  box.className = 'mp';
  box.hidden = true;
  box.setAttribute('aria-label', 'Player');
  bar.className = 'mp-bar';
  const button = (n, first, fn, words) => {
    const b = ui[n] = document.createElement('button');
    b.type = 'button';
    b.className = `mp-${n}`;
    icon(b, first);
    if (words) b.append(document.createElement('span'));
    b.addEventListener('click', fn);
    return b;
  };
  const gap = document.createElement('span'), site = document.createElement('span'), vol = ui.vol = document.createElement('input');
  gap.className = 'mp-gap';
  const seek = ui.seek = document.createElement('input'), time = ui.time = document.createElement('span');
  Object.assign(seek, { type: 'range', step: 1, className: 'mp-seek' });
  seek.setAttribute('aria-label', 'Position');
  seek.addEventListener('input', () => { state.drag = Number(seek.value); drawTime(); });
  seek.addEventListener('change', () => { const to = Number(seek.value); state.drag = null; player.seek(to); });
  time.className = 'mp-time';
  Object.assign(vol, { type: 'range', min: 0, max: 100, className: 'mp-vol' });
  vol.setAttribute('aria-label', 'Volume');
  vol.addEventListener('input', () => player.volume(Number(vol.value)));
  site.className = 'mp-site';
  bar.append(
    button('name', 'back', () => navigate(platformOf(now)), true),
    button('play', 'pause', () => player.toggle()), button('mute', 'sound', () => player.mute()), vol,
    button('subs', 'subs', () => player.subtitles(!subs.isOn())), button('lang', 'gear', () => subs.settings(ui.lang), true), gap, time, button('live', 'live', () => player.seek(state.to), true),
    button('chat', 'chat', () => state.chat?.toggle()), button('save', 'save', () => setKept('save', now, !kept('saved', now)).catch(() => {})),
    button('out', 'out', () => openOutside(linkOf(now))),
    button('theater', 'theater', () => player.view('theater')), button('cinema', 'cinema', () => player.view('cinema')),
    button('mini', 'mini', () => player.mini(true)), button('full', 'full', () => player.full()),
    button('back', 'mini', () => player.mini(false)), button('stop', 'stop', () => player.stop()));
  ui.name.prepend(site);
  ui.name.querySelector('svg').remove();
  dim = document.createElement('div');
  dim.className = 'mp-dim';
  dim.hidden = true;
  dim.addEventListener('click', () => player.view('cinema'));
  text = document.createElement('div');
  text.className = 'subs';
  text.setAttribute('aria-live', 'polite');
  box.append(text, seek, bar);
  subs.on(drawSubs);
  addEventListener('keydown', onKey);
  document.addEventListener('fullscreenchange', () => { place(); drawBar(); tell(); });
  document.body.append(dim, box);
  subs.wanted = () => !!now;
  watcher = new ResizeObserver(place);
  addEventListener('resize', () => { place(); follow(); });
  addEventListener('message', onMessage);
  addEventListener('pagehide', note);
  others = new BroadcastChannel('lumi-player');                // Lumi's other tabs: one plays at a time
  others.onmessage = (e) => player.stop(e.data === 'subs');
}

export const player = {
  now: () => now,
  error: () => (now && state.error) || '',
  subtitles: (v) => subs.set(v),
  /** Another size, remembered; the one it has goes back to standard. The frame stays where it is on the page, so it plays on. */
  view(v) {
    if (!now) return;
    if (full()) document.exitFullscreen();
    mini = false;
    const from = where();
    away = false;
    view = from === v ? 'standard' : v;
    try { localStorage.setItem(VIEW, view); } catch { /* fine */ }
    if (view === 'cinema') back = document.activeElement;
    place(); drawBar(); tell();
    if (view === 'cinema') ui.cinema.focus(); else if (from === 'cinema' && back?.isConnected) back.focus();
  },
  where: () => (now ? where() : ''),
  /** You put it in the corner yourself, so its own page leaves no room for it. */
  corner: () => mini,
  /** Into the corner and back; back from another page means its own page. */
  mini(v) {
    if (!now) return;
    if (full()) document.exitFullscreen();
    mini = v;
    if (!v && !slot) { navigate(platformOf(now)); return; }
    if (!v && away) { scroller.scrollTop = 0; follow(); }
    place(); drawBar(); tell();
  },
  /** Lumi's own full screen keeps the subtitles and the bar. */
  full() {
    if (!now) return;
    if (full()) document.exitFullscreen(); else box.requestFullscreen?.().catch(() => {});
  },
  toggle() { if (now?.kind !== 'yt') return; say(state.play === 2 ? 'playVideo' : 'pauseVideo'); state.play = state.play === 2 ? 1 : 2; drawBar(); },
  /** YouTube's own speeds; a new video starts at the usual one. */
  speed(v) { if (now?.kind !== 'yt') return; say('setPlaybackRate', [v]); state.speed = v; },
  pace: () => state.speed || 1,
  mute() { if (now?.kind !== 'yt') return; say(state.muted ? 'unMute' : 'mute'); state.muted = !state.muted; keepSound(); drawBar(); },
  volume(v) { volume = v; if (state.muted && v) { say('unMute'); state.muted = false; } say('setVolume', [v]); keepSound(); drawBar(); },
  position: () => state.pos || 0,
  seek(v) { if (!canSeek()) return; state.pos = Math.max(state.from, Math.min(state.to, v)); say('seekTo', [state.pos, true]); drawBar(); },
  /** What played last ran to its end. */
  ended: () => (now ? !!state.ended : over),
  /** What the page has beside the player: { what, open, toggle } or null. */
  side(x) { state.chat = x; drawBar(); },
  /** The room under or above the picture that the page keeps free. */
  extra() { const at = mini || !slot ? 'mini' : full() ? 'full' : size(); return bars(at) + (subs.shows() ? subs.tall(MORE[at] || 1) : 0); },
  /** fn runs when what plays, or your lists, change; returns how to stop that. */
  on(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  open(item, at = 0) {
    if (!RULE[item.kind]?.test(item.id)) return;
    if (item.embed === false) { openOutside(linkOf(item)); return; }
    if (!box) make();
    const wish = !!item.subs || subs.always();                 // asked for with this one, or any mode but Off
    if (same(now, item) && !state.error && !state.ended) { now.page = item.page || now.page; if (item.subs) subs.set(true); tell(); return; }
    note();
    now = { ...item };
    state = { pos: at, chat: state.chat, muted: saved?.m };
    mini = false;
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
    box.hidden = false;
    others.postMessage(wish ? 'subs' : 'play');
    subs.clear();
    subs.set(wish);
    clearInterval(beat);
    beat = setInterval(note, 20000);
    if (kept('queue', item)) setKept('queue', item, false).catch(() => {});
    place();
    drawBar();
    tell();
  },
  /** keepSubs: another tab plays now and wants them on. */
  stop(keepSubs = false) {
    if (!now) return;
    over = !!state.ended;
    note();
    if (full()) document.exitFullscreen();
    mini = false;
    dim.hidden = true;
    clearInterval(beat);
    clearInterval(hello);
    frame.remove();
    frame = null;
    now = null;
    box.hidden = true;
    document.body.classList.remove('mp-mini', 'mp-theater', 'mp-cinema');
    if (!keepSubs) { subs.clear(); subs.set(false); }
    tell();
  },
  next,
  place,
  /** The page's place for the player; null when the page goes. A phone is too narrow for Twitch's small player. */
  slot(el, page = null) {
    if (watcher && slot) watcher.unobserve(slot);
    if (scroller !== page) { scroller?.removeEventListener('scroll', follow); page?.addEventListener('scroll', follow, { passive: true }); scroller = page; }
    slot = el;
    away = false;
    if (!el && now && phone() && siteOf(now) === 'twitch') { player.stop(); return; }
    if (el && watcher) watcher.observe(el);
    place();
    follow();
    drawBar();
  },
};
export function setupPlayer(deps) {
  ({ api, navigate } = deps);
  subs.setup(deps);
  if (box) return;
  make();
  lists.load();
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
  const page = platformOf(item);
  player.open({ ...item, page }, at);
  if (item.embed !== false) navigate(page);
}
