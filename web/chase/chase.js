/* The wake-up screen's picture (scene.js) on its canvas: one clock, one frame loop.
   index.html loads this on its own so it starts while the app is still loading; app.js imports the
   same module and calls crash() once Lumi is up or you skip. Without art, a canvas or motion the screen keeps
   its plain backdrop (or one still picture) and crash() resolves at once: it never holds up starting. */
import { paint, through } from './scene.js';
import { END_S, SHATTER_S } from './ending.js';

const NAMES = ['lumi', 'lux', 'bay', 'impact', 'climb'];
const ART_WAIT_MS = 700;             // Lumi is up and the art isn't here yet: go in without the ending
const REVEAL_S = 0.52;               // both are out of sight: the app's first, slow paint goes here
const SLOW_S = 0.05;                 // the app painting can hold up a frame: the ending waits instead of skipping
const STILL_S = 0.1;                 // reduced motion: both on the ground, the tablet in plain view
const FRAME_MS = 13;                 // about 60 a second on 60, 120 and 240 Hz screens alike
const MAX_PIXELS = 1920 * 1080;      // the art is 1600 wide; more canvas only costs time

const root = document.querySelector('.lumi-boot');
const canvas = root?.querySelector('.lumi-boot__scene');
const panel = root?.querySelector('.lumi-boot__panel');
const off = document.documentElement.hasAttribute('data-no-intro');      // Settings, Appearance: no scene, so its pictures aren't fetched
const ctx = off ? null : canvas?.getContext?.('2d');
const still = !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
const images = {}, coming = {};
let ready = false, failed = !ctx;
let clock = 0, last = 0;             // seconds run so far; the last frame's timestamp
let paused = false, room = 0, frame = 0;
let exitAt = 0, exit = 0, onReveal = null, onDone = null, shot = null;

const loaded = failed ? Promise.resolve(false) : Promise.all(NAMES.map(async (name) => {
  if (still && (name === 'impact' || name === 'climb')) return;
  const img = coming[name] = new Image();
  img.decoding = 'async';
  img.src = new URL(`./${name}.webp`, import.meta.url).href;
  await img.decode();
  images[name] = window.createImageBitmap ? await createImageBitmap(img) : img;   // stays decoded for every frame
})).then(begin, (e) => plain(e));

function begin() {
  if (failed || !root.isConnected) return false;
  ready = true;
  if (still) {
    new ResizeObserver(drawStill).observe(root);
    new ResizeObserver(drawStill).observe(panel);
    drawStill();
  } else {
    size();
    NAMES.forEach((n) => ctx.drawImage(images[n], 0, 0, 1, 1));       // onto the graphics card now, not mid-crash
    frame = requestAnimationFrame(tick);
  }
  return ready;
}

/** No picture: the backdrop in style.css stays, and everything else on the screen still works. */
function plain(why) {
  if (!failed && why) console.info('[boot] no chase:', why.message || why);
  failed = true; ready = false;
  cancelAnimationFrame(frame);
  if (canvas) canvas.hidden = true;
  finish(false);
  return false;
}

/** The cracked picture without the two of them, kept to break into pieces. */
function takeShot() {
  draw(clock, SHATTER_S - 0.001, true);
  shot = document.createElement('canvas');
  shot.width = canvas.width; shot.height = canvas.height;
  shot.getContext('2d').drawImage(canvas, 0, 0);
}

function finish(played) { const f = onDone; onDone = null; if (f) { f(played); setTimeout(release, 1000); } }

/** The app is open: nothing here draws again, so the pictures (tens of MB once decoded) are let go. */
function release() {
  failed = true;
  cancelAnimationFrame(frame);
  for (const name of Object.keys(images)) { images[name].close?.(); delete images[name]; }
  shot = null;
}

/** Match the canvas to the screen; returns its pixels per CSS pixel. */
function size() {
  const w = root.clientWidth, h = root.clientHeight;
  const k = Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(MAX_PIXELS / Math.max(1, w * h)));
  const W = Math.max(1, Math.round(w * k)), H = Math.max(1, Math.round(h * k));
  if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
  return k;
}
let panelRoom = 0;                   // read when the panel changes, not every frame
const measure = () => { panelRoom = panel ? root.clientHeight - panel.offsetTop : 0; };
if (panel && window.ResizeObserver) { const o = new ResizeObserver(measure); o.observe(panel); o.observe(root); }

function draw(seconds, exit, bare = false) {
  const k = size();
  try { paint(ctx, images, seconds, exit, room * k, bare); } catch (e) { plain(e); return; }
  canvas.classList.add('is-on');
}

function drawStill() { if (failed || !root.isConnected) return; measure(); room = panelRoom; draw(STILL_S, 0); }

function tick(now) {
  if (failed || !root.isConnected) return;
  if (last && now - last < FRAME_MS && !(onDone && !exitAt)) { frame = requestAnimationFrame(tick); return; }
  const dt = last ? Math.max(0, (now - last) / 1000) : 0;
  last = now;
  if (!paused || exitAt) clock += dt;
  if (onDone && !exitAt) exitAt = now;                    // the ending starts from this very stride
  else if (exitAt) exit += Math.min(dt, SLOW_S);
  // The panel grew or shrank: they step aside instead of jumping. During the ending they stay put.
  if (!exitAt) room = room && dt < 1 ? room + (panelRoom - room) * Math.min(1, dt * 7) : panelRoom;
  if (exit >= SHATTER_S) {
    if (!shot) takeShot();
    try { through(ctx, images, shot, exit); } catch (e) { plain(e); return; }
    root.classList.add('is-open');                        // nothing behind the pieces but the app
  } else if (!paused || exitAt || !canvas.classList.contains('is-on') || Math.abs(panelRoom - room) > 0.5 || sized()) draw(clock, exit);
  if (exitAt && exit >= REVEAL_S && onReveal) { onReveal(); onReveal = null; }
  if (exit >= END_S) { finish(true); return; }
  frame = requestAnimationFrame(tick);
}
let seenW = 0, seenH = 0;
function sized() { const c = seenW !== root.clientWidth || seenH !== root.clientHeight; seenW = root.clientWidth; seenH = root.clientHeight; return c; }

export function pause() { paused = true; }
export function resume() { paused = false; }

/** Straight in: the rest of the ending isn't played. */
export function hurry() { finish(false); }

/** Play the ending. Resolves true once the last piece is gone and only the app shows, false when there
    was nothing to play or it was cut short. */
export async function crash(reveal) {
  if (still || failed || document.hidden) return false;
  if (!ready) await Promise.race([loaded, new Promise((r) => setTimeout(r, ART_WAIT_MS))]);
  if (!ready) { stop(); return false; }
  onReveal = reveal || null;
  return new Promise((resolve) => {
    onDone = resolve;
    // A tab put in the background gets no frames: go in anyway.
    setTimeout(() => finish(false), END_S * 1000 + 2500);
    document.addEventListener('visibilitychange', () => { if (document.hidden) finish(false); }, { once: true });
  });
}

/** Give up on art that is still on its way. */
function stop() {
  failed = true;
  cancelAnimationFrame(frame);
  Object.values(coming).forEach((i) => { if (!i.complete) i.src = ''; });
}
