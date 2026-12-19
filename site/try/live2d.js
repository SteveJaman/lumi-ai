/* Lumi's live Live2D avatar for the browser demo (AIRI-style: everything runs in the page).
 *
 * Libraries: Pixi 7 and pixi-live2d-display-advanced from jsDelivr (pinned; the import map
 * in index.html). Cubism Core is Live2D's own runtime, loaded from Live2D's CDN, not copied
 * into this site. The model is avatar/lumi, the Alt Rig
 * (built by scripts/build_model_packs.py).
 *
 * The model has no motion files, so she is moved here: breathing, a slow sway, blinks, eyes
 * and head that follow the pointer, a mouth that moves while she talks, and a face per mood
 * (smile, heart eyes, dizzy eyes, shadow face).
 *
 *   const av = await mountAvatar(host)   // null if WebGL or a download fails: keep the picture
 *   av.setMood('happy'); av.speaking(true|false); av.pulse(ms); av.word(); av.destroy();
 */

const CORE_SRC = 'https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js';
const MODEL_URL = new URL('avatar/lumi/Lumi.model3.json', import.meta.url).href;
const FPS = 30;
// Mouth openings to hop between while talking (0 = a closed beat between syllables).
const SYLLABLES = [0, 0.5, 0.6, 0.75, 0.5, 0.65];

// Mood -> mouth shape (ParamMouthForm, -1 frown .. 1 smile), head tilt, and an expression.
const FACE = {
  calm: { form: 0.2, tilt: 0 },
  happy: { form: 1, tilt: 4 },
  excited: { form: 1, tilt: 6, exp: 'exp_heart_eyes' },
  sad: { form: -0.8, tilt: -3, droop: 0.25 },
  annoyed: { form: -0.6, tilt: -2, exp: 'exp_shadow_face' },
  smug: { form: 0.7, tilt: 7 },
  curious: { form: 0.1, tilt: 9 },
  surprised: { form: 0, tilt: 0, open: 0.55, exp: 'surprised' },
  sleepy: { form: 0, tilt: -5, droop: 0.45 },
};

function loadScript(src) {
  return new Promise((resolve, reject) => {
    if (window.Live2DCubismCore) return resolve();
    const s = document.createElement('script');
    s.src = src;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error(`couldn't load ${src}`));
    document.head.append(s);
  });
}

function webglOk() {
  try { return !!document.createElement('canvas').getContext('webgl2'); } catch (_) { return false; }
}

export async function mountAvatar(host) {
  if (!host || !webglOk()) return null;
  let PIXI, Live2DModel;
  try {
    await loadScript(CORE_SRC);
    [PIXI, { Live2DModel }] = await Promise.all([import('pixi.js'), import('pixi-live2d-display-advanced/cubism4')]);
  } catch (e) {
    console.warn('Live2D avatar unavailable:', e);
    return null;
  }

  const canvas = document.createElement('canvas');
  canvas.className = 'live2d';
  canvas.setAttribute('aria-hidden', 'true');
  host.append(canvas);
  const app = new PIXI.Application({
    view: canvas, backgroundAlpha: 0, antialias: true, autoDensity: true,
    resolution: Math.min(window.devicePixelRatio || 1, 2), resizeTo: host,
  });
  app.ticker.maxFPS = FPS;
  PIXI.Ticker.shared.maxFPS = FPS;

  // No mipmaps. The textures are atlases and she is drawn far below their size, so the small
  // mip levels blend neighbouring parts together: the mouth's inside and teeth smeared into
  // the closed mouth as a blob with streaks under it. Plain linear filtering keeps lines clean.
  PIXI.BaseTexture.defaultOptions.mipmap = PIXI.MIPMAP_MODES.OFF;

  let model;
  try {
    model = await Live2DModel.from(MODEL_URL, { ticker: PIXI.Ticker.shared, autoHitTest: false, autoFocus: false });
    // Newer Cubism Cores keep the draw order on the model; the plugin reads it from drawables.
    const cm = model.internalModel.coreModel._model;
    if (cm && cm.drawables && !cm.drawables.renderOrders) cm.drawables.renderOrders = cm.renderOrders;
  } catch (e) {
    console.warn('Live2D model failed to load:', e);
    app.destroy(true);
    canvas.remove();
    return null;
  }
  app.stage.addChild(model);

  // Waist up: fit the width of her upper body to the stage and let the legs fall off the bottom.
  // Measured from the host itself: Pixi's own resize can run after this one.
  const fit = () => {
    const w = host.clientWidth, h = host.clientHeight;
    if (!w || !h) return;
    app.renderer.resize(w, h);
    const bw = model.internalModel.originalWidth, bh = model.internalModel.originalHeight;
    const scale = Math.min(w / bw * 1.5, h / bh * 1.9);
    model.scale.set(scale);
    model.x = (w - bw * scale) / 2;
    model.y = h * 0.04;
  };
  fit();
  const ro = new ResizeObserver(fit);
  ro.observe(host);

  const core = model.internalModel.coreModel;
  const set = (id, v) => core.setParameterValueById(id, v);
  const t0 = performance.now();
  let face = FACE.calm, form = 0.2, tilt = 0, droop = 0, extraOpen = 0;
  let talking = false, talkSince = 0, talkUntil = 0, kick = 0, mouth = 0, sylOpen = 0, nextSyl = 0;
  let blinkAt = t0 + 1500, blinkT = -1;
  let look = { x: 0, y: 0 }, lookT = { x: 0, y: 0 };

  model.internalModel.on('beforeModelUpdate', () => {
    const now = performance.now();
    const s = (now - t0) / 1000;
    const ease = (a, b, k) => a + (b - a) * k;

    // Mood eases in.
    form = ease(form, face.form, 0.08);
    tilt = ease(tilt, face.tilt, 0.05);
    droop = ease(droop, face.droop || 0, 0.05);
    extraOpen = ease(extraOpen, face.open || 0, 0.1);

    // Pointer, eased: head turns a little, eyes more.
    look.x = ease(look.x, lookT.x, 0.08);
    look.y = ease(look.y, lookT.y, 0.08);
    // At most 6: the rig stretches the near half of the face beyond that (see ../stage.js).
    set('ParamAngleX', look.x * 4.5 + 1.5 * Math.sin(s * 0.5));
    set('ParamAngleY', look.y * 16 + 2 * Math.sin(s * 0.7 + 2));
    set('ParamAngleZ', tilt - look.x * 5 + 1.5 * Math.sin(s * 0.37));
    set('ParamBodyAngleX', look.x * 6 + 1.2 * Math.sin(s * 1.3));
    set('ParamBodyAngleY', look.y * 3);
    set('ParamEyeBallX', look.x);
    set('ParamEyeBallY', look.y);
    set('ParamBreath', 0.5 + 0.5 * Math.sin(s * 1.6));

    // Blinks every 2-6 s (a double blink now and then), lids lower when sad or sleepy.
    if (blinkT < 0 && now >= blinkAt) blinkT = 0;
    let lid = 1 - droop;
    if (blinkT >= 0) {
      blinkT += 1000 / FPS;
      const k = blinkT / 160;
      lid *= k < 0.5 ? 1 - k * 2 : Math.min(1, (k - 0.5) * 2);
      if (k >= 1) { blinkT = -1; blinkAt = now + (Math.random() < 0.15 ? 180 : 2000 + Math.random() * 4000); }
    }
    set('ParamEyeLOpen', lid);
    set('ParamEyeROpen', lid);

    // Mouth. This model's 0.1-0.4 openings are two lip outlines with nothing between them (a
    // pursed look), so talking hops between real shapes instead of sliding through that range:
    // closed, half and open, a new one every syllable or so, wide on each word.
    // Chrome sometimes never fires an utterance's end event: stop when the voice has stopped.
    if (talking && window.speechSynthesis && !speechSynthesis.speaking && now - talkSince > 400) talking = false;
    const active = talking || now < talkUntil;
    if (active && now >= nextSyl) {
      sylOpen = kick > 0.2 ? 0.85 : SYLLABLES[(Math.random() * SYLLABLES.length) | 0];
      kick = 0;
      nextSyl = now + 90 + Math.random() * 90;
    }
    const target = active ? sylOpen : 0;
    mouth = ease(mouth, target, 0.55);
    const open = Math.min(1, mouth + extraOpen);
    set('ParamMouthOpenY', open < 0.08 ? 0 : open);
    // An open mouth reads best as a smile here, except in sad or annoyed moods.
    set('ParamMouthForm', form < 0 ? form : ease(form, Math.max(form, 0.7), Math.min(1, open * 2)));
  });

  // Eyes and head follow the pointer anywhere on the page.
  const onMove = (e) => {
    const r = canvas.getBoundingClientRect();
    const cx = r.left + r.width / 2, cy = r.top + r.height * 0.28;
    lookT = {
      x: Math.max(-1, Math.min(1, (e.clientX - cx) / (window.innerWidth / 2))),
      y: Math.max(-1, Math.min(1, -(e.clientY - cy) / (window.innerHeight / 2))),
    };
  };
  const onLeave = () => { lookT = { x: 0, y: 0 }; };
  window.addEventListener('pointermove', onMove, { passive: true });
  document.addEventListener('pointerleave', onLeave);
  const onVis = () => { for (const t of [app.ticker, PIXI.Ticker.shared]) { if (document.hidden) t.stop(); else t.start(); } };
  document.addEventListener('visibilitychange', onVis);

  // A tap on her: a little surprised hop.
  canvas.addEventListener('pointerdown', () => { kick = 0.4; api.setMood('surprised'); setTimeout(() => api.setMood('calm'), 1400); });

  let currentExp = null;
  const api = {
    setMood(name) {
      face = FACE[name] || FACE.calm;
      const want = face.exp || null;
      if (want === currentExp) return;
      try {
        const em = model.internalModel.motionManager.expressionManager;
        if (want) model.expression(want); else em && em.resetExpression();
      } catch (_) {}
      currentExp = want;
    },
    speaking(on) { talking = !!on; if (on) { talkSince = performance.now(); kick = 0.3; } },
    pulse(ms = 160) { talkUntil = Math.max(talkUntil, performance.now() + ms); },
    word() { kick = 0.35; },
    destroy() {
      window.removeEventListener('pointermove', onMove);
      document.removeEventListener('pointerleave', onLeave);
      document.removeEventListener('visibilitychange', onVis);
      ro.disconnect();
      app.destroy(true, { children: true });
    },
  };
  return api;
}
