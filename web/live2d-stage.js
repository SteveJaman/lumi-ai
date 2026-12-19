/* ============================================================
   The Live2D avatar on the web client (Phase 3, Stage).
   Renders a Cubism model (.model3.json) with Pixi 7 and
   pixi-live2d-display-advanced, both from web/vendor. The model comes
   from the folder named in data/avatars/live2d.json (served by
   /api/avatar/live2d/file/...). Live2D's Cubism Core is not ours to
   ship: you download it from Live2D and put it at
   web/vendor/live2dcubismcore.min.js.

   The face moves with the same motion engine as the VTube Studio avatar:
   the server sends parameter frames ("avatar_frame", 20 a second) while
   this Stage is open. Without frames (server down, or not yet) a local
   idle keeps her moving. A click on the model is a "poke", a drag is a
   "drag" (sent as avatar_touch); the reply's flinch plays here as a
   decaying nudge on top of the frames.

   mount(host, { socket, who, scene }) -> a cleanup function, or null when
   there is no Live2D model configured (the caller then tries the VRM stage).
   With a model but no Cubism Core, the host says what to download.
   who: "lumi" (default) or "lux" (her own model, frames and touches).
   OBS overlay (v1.3, web/overlay/avatar.html): { base, frameEvent, passive: true } - the model
   is read from the overlay's own route, the frames come from the given event, and nothing is
   sent back (no touch, no avatar_stage_on): it only looks.
   scene: an element several models share (two-slot fallback). The Live2D
   plugin keeps one global shader set tied to the first WebGL context, so a
   second canvas can't draw: every model in a scene is drawn on that
   element's one canvas, each fitted to its own host's box.
   ============================================================ */

const VENDOR = '/web/vendor';
const CORE_SRC = `${VENDOR}/live2dcubismcore.min.js`;   // Live2D's own runtime: a classic script, loaded first
const FPS = 30;
const PHONE = window.matchMedia('(pointer: coarse)').matches;
const FRAME_STALE_MS = 1000;                             // no frame for this long: back to the local idle
const FLINCH_TAU_S = 0.35;
// What the reply's flinch channels move on the model (avatar_touch.py), and how far (degrees).
const FLINCH_PARAM = { head_tilt: 'ParamAngleZ', body_bounce: 'ParamBodyAngleY', lean: 'ParamBodyAngleX' };
const FLINCH_SCALE = 10;

function loadScript(src) {
  return new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[data-src="${src}"]`);
    if (existing) {
      if (existing.dataset.ok) return resolve();
      existing.addEventListener('load', () => resolve());
      existing.addEventListener('error', () => reject(new Error(src)));
      return;
    }
    const s = document.createElement('script');
    s.src = src;
    s.dataset.src = src;
    s.onload = () => { s.dataset.ok = '1'; resolve(); };
    s.onerror = () => reject(new Error(src));
    document.head.append(s);
  });
}

function note(host, text) {
  const p = document.createElement('p');
  p.className = 'stage-note';
  p.textContent = text;
  host.replaceChildren(p);
  return () => {};
}

// Cubism Core first (a classic script), then the Pixi 7 and Live2D modules, which the
// import map in index.html points at web/vendor. Pixi and the plugin share one copy.
let libsReady = null;
function loadLibs() {
  if (!libsReady) {
    libsReady = loadScript(CORE_SRC).then(() =>
      Promise.all([import('pixi.js'), import('pixi-live2d-display-advanced/cubism4')])
        .then(([PIXI, L2D]) => ({ PIXI, Live2DModel: L2D.Live2DModel })));
  }
  return libsReady;
}

// ---- one Pixi canvas per scene element; each model draws in its own host's box ----
const scenes = new Map();       // scene element -> Scene

class Scene {
  constructor(el, PIXI) {
    this.el = el;
    this.models = new Set();     // {model, host}
    this.canvas = document.createElement('canvas');
    this.canvas.className = 'live2d-scene';
    this.canvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;';
    if (getComputedStyle(el).position === 'static') el.style.position = 'relative';
    el.append(this.canvas);
    this.app = new PIXI.Application({
      view: this.canvas,
      backgroundAlpha: 0,
      antialias: !PHONE,                                 // phones: battery first
      autoDensity: true,
      resolution: Math.min(window.devicePixelRatio || 1, PHONE ? 1.25 : 1.5),
      resizeTo: el,
    });
    this.app.ticker.maxFPS = FPS;
    // The plugin finds a clock only through window.PIXI, which a module import doesn't set. Without
    // this the models draw but never move.
    this.app.ticker.add(() => { for (const { model } of this.models) model.update(this.app.ticker.deltaMS); });
    // resizeTo only follows the window; the panel also grows when a second sister's slot opens.
    this.ro = new ResizeObserver(() => { this.app.resize(); this.fitAll(); });
    this.ro.observe(el);
    // Draw only while it can be seen: not in a hidden tab, not scrolled off screen.
    this.onScreen = true;
    this.onVis = () => { if (document.hidden || !this.onScreen) this.app.ticker.stop(); else this.app.ticker.start(); };
    document.addEventListener('visibilitychange', this.onVis);
    this.io = 'IntersectionObserver' in window
      ? new IntersectionObserver(([e]) => { this.onScreen = e.isIntersecting; this.onVis(); })
      : null;
    this.io?.observe(el);
  }

  // The model's natural size fitted into its host's box, in this canvas's coordinates. Measured
  // from originalWidth, not model.width: that already includes the last scale.
  fit(entry) {
    const { model, host } = entry;
    const box = host.getBoundingClientRect(), root = this.el.getBoundingClientRect();
    const x0 = box.left - root.left, y0 = box.top - root.top;
    const bw = model.internalModel.originalWidth, bh = model.internalModel.originalHeight;
    const scale = Math.min(box.width / bw, box.height / bh) * 0.95;
    if (!(scale > 0)) return;
    model.scale.set(scale);
    model.x = x0 + (box.width - bw * scale) / 2;
    model.y = y0 + (box.height - bh * scale) / 2;
  }

  fitAll() { for (const entry of this.models) this.fit(entry); }

  add(entry) {
    this.models.add(entry);
    this.app.stage.addChild(entry.model);
    this.ro.observe(entry.host);
    this.fit(entry);
  }

  remove(entry) {
    this.models.delete(entry);
    this.ro.unobserve(entry.host);
    this.app.stage.removeChild(entry.model);
    entry.model.destroy({ children: true });
    if (!this.models.size) this.destroy();
    else this.fitAll();
  }

  destroy() {
    scenes.delete(this.el);
    this.io?.disconnect();
    this.ro.disconnect();
    document.removeEventListener('visibilitychange', this.onVis);
    this.app.destroy(true, { children: true });
  }
}

function sceneFor(el, PIXI) {
  let scene = scenes.get(el);
  if (!scene) { scene = new Scene(el, PIXI); scenes.set(el, scene); }
  return scene;
}

function setNote(host, text) {
  let p = host.querySelector(':scope > .stage-note');
  if (!p) { p = Object.assign(document.createElement('p'), { className: 'stage-note' }); host.append(p); }
  p.textContent = text;
  return p;
}

export async function mount(host, opts = {}) {
  if (!host) return null;
  const socket = opts.socket || null;
  // Whose face: Lumi's (the default, unchanged routes and events) or Lux's own (two-slot fallback).
  const who = opts.who === 'lux' ? 'lux' : 'lumi';
  const base = opts.base || (who === 'lumi' ? '/api/avatar/live2d' : `/api/avatar/live2d/${who}`);
  const frameEvent = opts.frameEvent || (who === 'lumi' ? 'avatar_frame' : `avatar_frame_${who}`);
  const passive = !!opts.passive;
  let st;
  try {
    const r = await fetch(`${base}/status`, { credentials: 'same-origin', cache: 'no-store' });
    if (!r.ok) return null;
    st = await r.json();
  } catch (_) {
    return null;
  }
  if (!st.model) return null;                          // no Live2D model configured
  if (!st.core) {
    return note(host, 'The Live2D model is set up, but its Cubism Core file is missing. Download "Cubism SDK for Web" from live2d.com and put live2dcubismcore.min.js in web\\vendor on this PC, then reload.');
  }

  const loading = setNote(host, 'Loading the avatar…');
  let PIXI, Live2DModel;
  try {
    ({ PIXI, Live2DModel } = await loadLibs());
  } catch (_) {
    return note(host, 'The avatar libraries are missing. Run npm install in web\\vendor on this PC.');
  }

  let model;
  try {
    model = await Live2DModel.from(`${base}/file/${encodeURIComponent(st.entry)}`, { autoUpdate: false });
    // Cubism Core 6 keeps the draw order on the model; the plugin (built for Cubism 4) reads it
    // from drawables. Copy it across, or every frame crashes on the first drawable.
    const cm = model.internalModel.coreModel._model;
    if (cm && cm.drawables && !cm.drawables.renderOrders) cm.drawables.renderOrders = cm.renderOrders;
  } catch (_) {
    return note(host, 'The Live2D model couldn’t be loaded. Check the model folder in data/avatars/live2d.json.');
  }
  if (!host.isConnected) { model.destroy({ children: true }); return () => {}; }
  loading.remove();
  const scene = sceneFor(opts.scene || host, PIXI);
  const entry = { model, host };
  scene.add(entry);

  // ---- the face: server frames, else the local idle ----
  const core = model.internalModel.coreModel;
  let frame = null, frameAt = 0;
  const impulses = [];                                  // flinches: {param, amount, start}
  const t0 = performance.now();

  const onFrame = (msg) => {
    if (msg && msg.p) { frame = msg.p; frameAt = performance.now(); }
  };
  const onReaction = (r) => {
    if (!r || !r.flinch || (r.who || 'lumi') !== who) return;
    const now = performance.now();
    for (const [k, v] of Object.entries(r.flinch)) {
      const param = FLINCH_PARAM[k];
      if (param) impulses.push({ param, amount: v * FLINCH_SCALE, start: now });
    }
  };

  model.internalModel.on('beforeModelUpdate', () => {
    const now = performance.now();
    if (frame && now - frameAt < FRAME_STALE_MS) {
      for (const [id, v] of Object.entries(frame)) core.setParameterValueById(id, v);
    } else {
      const s = (now - t0) / 1000;                      // local idle: slow sway and breathing
      core.setParameterValueById('ParamAngleX', 4 * Math.sin(s * 0.5) + 1.5 * Math.sin(s * 1.7 + 1));
      core.setParameterValueById('ParamAngleY', 2 * Math.sin(s * 0.7 + 2));
      core.setParameterValueById('ParamAngleZ', 1.5 * Math.sin(s * 0.37));
      core.setParameterValueById('ParamBodyAngleX', 1.2 * Math.sin(s * 1.3));
    }
    for (let i = impulses.length - 1; i >= 0; i--) {
      const im = impulses[i];
      const v = im.amount * Math.exp(-((now - im.start) / 1000) / FLINCH_TAU_S);
      if (v < 0.05) { impulses.splice(i, 1); continue; }
      core.setParameterValueById(im.param, core.getParameterValueById(im.param) + v);
    }
  });

  // ---- touch, on her own box (the shared canvas lets pointers through): a click is a poke,
  // a drag is a drag; the zone is from where the press began ----
  let press = null;
  const onDown = (e) => {
    const b = model.getBounds();
    const y = e.clientY - scene.el.getBoundingClientRect().top;
    const rel = b.height ? (y - b.y) / b.height : 0.5;
    press = { x: e.clientX, y: e.clientY, moved: false, zone: rel < 0.28 ? 'head' : rel < 0.7 ? 'body' : null };
  };
  const onUp = () => {
    if (!press) return;
    const p = press;
    press = null;
    if (p.zone && socket) socket.emit('avatar_touch', { zone: p.zone, action: p.moved ? 'drag' : 'poke', who });
  };
  // Eyes and head follow the pointer while it's over her box.
  const onMove = (e) => {
    if (press && !press.moved && Math.hypot(e.clientX - press.x, e.clientY - press.y) > 8) press.moved = true;
    model.focus(e.clientX, e.clientY);
  };
  const onLeave = () => { press = null; };
  if (!passive) {
    host.style.touchAction = 'none';
    host.addEventListener('pointerdown', onDown);
    host.addEventListener('pointermove', onMove);
    host.addEventListener('pointerup', onUp);
    host.addEventListener('pointerleave', onLeave);
  }

  if (socket) {
    socket.on(frameEvent, onFrame);
    if (!passive) {
      socket.on('avatar_reaction', onReaction);
      socket.emit('avatar_stage_on', { who });
    }
  }

  return () => {
    host.removeEventListener('pointerdown', onDown);
    host.removeEventListener('pointermove', onMove);
    host.removeEventListener('pointerup', onUp);
    host.removeEventListener('pointerleave', onLeave);
    if (socket) {
      if (!passive) socket.emit('avatar_stage_off', { who });
      socket.off(frameEvent, onFrame);
      socket.off('avatar_reaction', onReaction);
    }
    scene.remove(entry);
  };
}
