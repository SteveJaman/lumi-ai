/* The live Lumi and Lux on the home page hero and the models page.
 *
 * Each still picture (an <img data-live="lumi|lux">) is a crop of the rig's own art, so the model is
 * drawn exactly over it and the picture fades out. If anything fails, or the visitor prefers less
 * motion or saves data, the pictures stay and nothing else changes.
 *
 * Both models share one canvas: the Live2D plugin can't draw in a second WebGL context.
 * Libraries: the page's import map (pinned). Cubism Core comes from Live2D's own CDN.
 *
 *   const stage = await mountStage(host);      // null when the pictures should stay
 *   stage.say('lux', 1800); stage.face('lux', 'smug', 2500);
 */

const CORE_SRC = 'https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js';
const MODELS = {
  lumi: { url: 'try/avatar/lumi/Lumi.model3.json', art: [148, 79, 1901] },     // left, top, right of the art
  lux: { url: 'try/avatar/lux/Lux.model3.json', art: [135, 86, 1911] },        // on the 2048 x 4096 canvas
};
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const ease = (a, b, k) => a + (b - a) * k;

export function wantsStage() {
  const saver = navigator.connection && (navigator.connection.saveData || /2g/.test(navigator.connection.effectiveType || ''));
  return !saver && matchMedia('(min-width: 941px)').matches && !matchMedia('(prefers-reduced-motion: reduce)').matches;
}

function loadCore() {
  return new Promise((resolve, reject) => {
    if (window.Live2DCubismCore) return resolve();
    const s = document.createElement('script');
    s.src = CORE_SRC; s.onload = () => resolve(); s.onerror = () => reject(new Error('Cubism Core did not load'));
    document.head.append(s);
  });
}

/** Moves one model: breathing, sway, blinks, eyes on the pointer, ears, wing and a talking mouth. */
function actor(who, img, model, phase) {
  const core = model.internalModel.coreModel;
  const set = (id, v) => core.setParameterValueById(id, v);
  const a = { who, img, model, look: { x: 0, y: 0 }, aim: { x: 0, y: 0 }, talkUntil: 0, timer: 0 };
  let blinkAt = performance.now() + 900 + phase * 700, blinkFrom = 0, flickAt = blinkAt + 1500, flick = 0;
  let mouth = 0, shape = 0, nextShape = 0, flutter = 0, last = performance.now();
  model.internalModel.eyeBlink = undefined;                  // blinks are done here

  // Set before expressions and physics run, so faces add to this and the hair follows the head.
  model.internalModel.on('afterMotionUpdate', () => {
    const now = performance.now(), s = now / 1000 + phase * 2.3;
    const k = 1 - Math.pow(0.0025, Math.min(0.1, (now - last) / 1000)); last = now;
    a.look.x = ease(a.look.x, a.aim.x, k * 0.8); a.look.y = ease(a.look.y, a.aim.y, k * 0.8);
    const talking = now < a.talkUntil;
    // The rig stretches the near half of the face as AngleX grows (7% at 23, under 2% at 6), so the head
    // turns 6 at most and the eyes, the tilt and the body do the following.
    set('ParamAngleX', a.look.x * 4.5 + 1.5 * Math.sin(s * 0.5));
    set('ParamAngleY', a.look.y * 14 + 2 * Math.sin(s * 0.7 + 2) + (talking ? 2.5 * Math.sin(s * 6) : 0));
    set('ParamAngleZ', a.look.x * -5 + 2.5 * Math.sin(s * 0.37));
    set('ParamBodyAngleX', a.look.x * 5 + 2 * Math.sin(s * 0.8));
    set('ParamBodyAngleZ', 1.4 * Math.sin(s * 0.45 + 1));
    set('ParamEyeBallX', a.look.x); set('ParamEyeBallY', a.look.y);
    set('ParamBreath', 0.5 + 0.5 * Math.sin(s * 1.7));

    let lid = 1;
    if (!blinkFrom && now > blinkAt) blinkFrom = now;
    if (blinkFrom) {
      const t = (now - blinkFrom) / 170;
      lid = Math.abs(1 - clamp(t, 0, 1) * 2);
      if (t >= 1) { blinkFrom = 0; blinkAt = now + (Math.random() < 0.15 ? 160 : 1800 + Math.random() * 3800); }
    }
    set('ParamEyeLOpen', lid); set('ParamEyeROpen', lid);

    if (now > flickAt) { flick = 1; flutter = 1; flickAt = now + 3500 + Math.random() * 5000; }
    flick = Math.max(0, flick - k * 0.22); flutter = Math.max(0, flutter - k * 0.1);
    set('ParamEarL', 0.15 * Math.sin(s * 0.9) + flick * Math.sin(s * 34) * 0.8);
    set('ParamEarR', 0.15 * Math.sin(s * 0.9 + 1) + (phase ? flick * Math.sin(s * 30) * 0.8 : 0));
    set('ParamWing', 0.35 * Math.sin(s * 1.3) + flutter * 0.6 * Math.sin(s * 15));

    if (talking && now > nextShape) { shape = [0, 0.5, 0.75, 0.6, 0.9][(Math.random() * 5) | 0]; nextShape = now + 90 + Math.random() * 80; }
    mouth = ease(mouth, talking ? shape : 0, k * 3 > 1 ? 1 : k * 3);
    set('ParamMouthOpenY', mouth < 0.08 ? 0 : mouth);
    set('ParamMouthForm', talking ? 0.8 : 0.35);
  });
  return a;
}

export async function mountStage(host) {
  const pics = [...host.querySelectorAll('img[data-live]')];
  if (!pics.length || !wantsStage()) return null;
  let PIXI, app, canvas;
  try {
    if (!document.createElement('canvas').getContext('webgl2')) return null;
    await loadCore();
    let Live2DModel;
    [PIXI, { Live2DModel }] = await Promise.all([import('pixi.js'), import('pixi-live2d-display-advanced/cubism4')]);
    PIXI.BaseTexture.defaultOptions.mipmap = PIXI.MIPMAP_MODES.OFF;      // atlas parts bleed into each other in mip levels
    canvas = document.createElement('canvas');
    canvas.className = 'stage'; canvas.setAttribute('aria-hidden', 'true');
    app = new PIXI.Application({ view: canvas, backgroundAlpha: 0, antialias: true, autoDensity: true, autoStart: false,
      resolution: Math.min(window.devicePixelRatio || 1, 1.75), width: host.clientWidth, height: host.clientHeight });
    const base = new URL('.', import.meta.url);
    const actors = await Promise.all(pics.map(async (img, i) => {
      const who = img.dataset.live;
      const model = await Live2DModel.from(new URL(MODELS[who].url, base).href, { autoUpdate: false, autoHitTest: false, autoFocus: false });
      const cm = model.internalModel.coreModel._model;       // newer Cores keep the draw order on the model
      if (cm && cm.drawables && !cm.drawables.renderOrders) cm.drawables.renderOrders = cm.renderOrders;
      return actor(who, img, model, i);
    }));
    actors.forEach((a) => app.stage.addChild(a.model));

    const fit = () => {
      const h = host.getBoundingClientRect();
      if (!h.width) return;
      app.renderer.resize(h.width, h.height);
      for (const a of actors) {
        const x = a.img.offsetLeft, y = a.img.offsetTop, w = a.img.offsetWidth;   // untouched by entrance transforms
        const [l, t, r] = MODELS[a.who].art, [pl, pt, pr] = a.img.dataset.art.split(',').map(Number);
        const px = w / Number(a.img.getAttribute('width')), im = a.model.internalModel;
        const unit = ((pr - pl) * px) / (r - l);                                  // page pixels per art pixel
        a.model.scale.set(unit * 2048 / im.originalWidth);
        a.model.position.set(x + pl * px - l * unit, y + pt * px - t * unit);
      }
    };
    fit();
    new ResizeObserver(() => { fit(); app.render(); }).observe(host);

    // Draw only while she can be seen.
    let seen = true, prev = performance.now();
    const tick = () => {
      const now = performance.now(), dt = Math.min(100, now - prev); prev = now;
      for (const a of actors) a.model.update(dt);
    };
    app.ticker.add(tick, null, PIXI.UPDATE_PRIORITY.HIGH);
    app.ticker.maxFPS = 60;
    const sync = () => { if (seen && !document.hidden) { prev = performance.now(); app.ticker.start(); } else app.ticker.stop(); };
    new IntersectionObserver(([e]) => { seen = e.isIntersecting; sync(); }).observe(host);
    document.addEventListener('visibilitychange', sync);

    addEventListener('pointermove', (e) => {
      for (const a of actors) {
        const r = a.img.getBoundingClientRect();
        a.aim.x = clamp((e.clientX - (r.left + r.width / 2)) / (innerWidth * 0.45), -1, 1);
        a.aim.y = clamp(-(e.clientY - (r.top + r.height * 0.14)) / (innerHeight * 0.5), -1, 1);
      }
    }, { passive: true });
    document.documentElement.addEventListener('pointerleave', () => actors.forEach((a) => { a.aim.x = a.aim.y = 0; }));

    for (let i = 0; i < 3; i++) { tick(); app.render(); }
    host.append(canvas);
    sync();
    requestAnimationFrame(() => requestAnimationFrame(() => host.classList.add('live')));

    const of = (who) => actors.find((a) => a.who === who);
    return {
      say(who, ms) { const a = of(who); if (a) a.talkUntil = performance.now() + ms; },
      face(who, name, ms) {
        const a = of(who); if (!a) return;
        clearTimeout(a.timer);
        const reset = () => { const em = a.model.internalModel.motionManager.expressionManager; if (em) em.resetExpression(); };
        if (!name) return reset();
        a.model.expression(name);
        if (ms) a.timer = setTimeout(reset, ms);
      },
    };
  } catch (e) {
    console.warn('The live models are unavailable, keeping the pictures:', e);
    if (app) app.destroy(true);
    if (canvas) canvas.remove();
    return null;
  }
}
