// bubble.js — the minimized voice orb. Everything drawn comes from the real
// voice_state the island forwards (event "voice-state"): the speaker picks the
// palette, mic_level / playback_level set radius and glow. Nothing animates on its
// own: the orb redraws only when a state arrives (and eases toward it while the
// level is changing). Inactive and muted draw a still orb.
(() => {
  const cv = document.getElementById('orb');
  const ctx = cv.getContext('2d');
  const T = window.__TAURI__;
  const core = T && T.core;
  const ev = T && T.event;
  const reduce = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };

  const PALETTES = {
    lumi: { core: '#5ee6c4', glow: '#9ff3ff', halo: '#9ff3ff' },
    lux: { core: '#e0345a', glow: '#ff8fa8', halo: '#ff8fa8' },
  };
  let st = { state: 'inactive', speaker: '', mic_level: 0, playback_level: 0, muted: false };
  let shown = 0;       // eased level actually drawn
  let raf = 0;

  const clamp01 = (v) => (typeof v === 'number' && isFinite(v) ? Math.max(0, Math.min(1, v)) : 0);

  function targetLevel() {
    if (st.muted || st.state === 'muted' || st.state === 'inactive') return 0;
    if (st.state === 'assistant_speaking') return clamp01(st.playback_level);
    if (st.state === 'user_speaking' || st.state === 'listening') return clamp01(st.mic_level);
    return 0;
  }

  function draw() {
    raf = 0;
    const goal = targetLevel();
    shown = reduce.matches ? goal : shown + (goal - shown) * 0.35;   // ease only toward the real level
    const w = cv.width, c = w / 2;
    const pal = PALETTES[st.speaker] || PALETTES.lumi;
    const still = st.state === 'inactive' || st.state === 'muted' || st.muted || st.state === 'disconnected';
    ctx.clearRect(0, 0, w, w);
    const r = w * 0.22 * (1 + (reduce.matches ? 0 : shown * 0.45));
    const glow = still ? 0.15 : 0.3 + shown * 0.7;
    // glow
    const g = ctx.createRadialGradient(c, c, r * 0.6, c, c, r * 2.1);
    g.addColorStop(0, pal.glow + Math.round(glow * 255).toString(16).padStart(2, '0'));
    g.addColorStop(1, pal.glow + '00');
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(c, c, r * 2.1, 0, Math.PI * 2); ctx.fill();
    // halo ring for the speaker (dim while still)
    ctx.lineWidth = 3;
    ctx.strokeStyle = pal.halo;
    ctx.globalAlpha = still ? 0.3 : 0.55 + shown * 0.45;
    ctx.beginPath(); ctx.arc(c, c, r * 1.35, 0, Math.PI * 2); ctx.stroke();
    ctx.globalAlpha = 1;
    // orb
    const o = ctx.createRadialGradient(c - r * 0.3, c - r * 0.3, r * 0.1, c, c, r);
    o.addColorStop(0, '#ffffff');
    o.addColorStop(0.35, pal.core);
    o.addColorStop(1, pal.core + 'aa');
    ctx.globalAlpha = still ? 0.55 : 1;
    ctx.fillStyle = o;
    ctx.beginPath(); ctx.arc(c, c, r, 0, Math.PI * 2); ctx.fill();
    ctx.globalAlpha = 1;
    if (st.muted || st.state === 'muted') {          // a slash through a muted mic
      ctx.strokeStyle = '#ffffffcc'; ctx.lineWidth = 4; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(c - r * 0.5, c + r * 0.5); ctx.lineTo(c + r * 0.5, c - r * 0.5); ctx.stroke();
    }
    if (!reduce.matches && Math.abs(goal - shown) > 0.01) raf = requestAnimationFrame(draw);  // settle, then stop
  }
  function schedule() { if (!raf) raf = requestAnimationFrame(draw); }

  function onVoice(p) {
    if (!p || p.type !== 'voice_state') return;      // voice_state message from the backend
    st = { ...st, ...p };
    schedule();
  }
  if (ev) ev.listen('voice-state', (e) => onVoice(e.payload));

  // Click expands the island; past 4 px the window follows the cursor (bubble_drag_*).
  let press = null;
  cv.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    press = { x: e.screenX, y: e.screenY, dragging: false };
    cv.setPointerCapture(e.pointerId);
  });
  cv.addEventListener('pointermove', (e) => {
    if (!press || press.dragging) return;
    if (Math.hypot(e.screenX - press.x, e.screenY - press.y) < 4) return;
    press.dragging = true;
    if (core) core.invoke('bubble_drag_begin').catch(() => {});
  });
  cv.addEventListener('pointerup', () => {
    if (!press) return;
    if (press.dragging) { if (core) core.invoke('bubble_drag_end').catch(() => {}); }
    else if (core) core.invoke('bubble_expand').catch(() => {});
    press = null;
  });
  cv.addEventListener('pointercancel', () => { if (press && !press.dragging) press = null; });
  if (ev) ev.listen('bubble-dropped', () => { press = null; });
  reduce.addEventListener && reduce.addEventListener('change', schedule);
  schedule();
})();
