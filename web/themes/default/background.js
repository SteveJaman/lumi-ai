/* Lumi: her night over the city, indigo up high and a teal glow at the horizon,
   with a quiet field of slowly breathing stars, faint mint/ice/lilac aurora ribbons, a
   few motes of light rising and, rarely, one of her white lilies drifting by. It is an
   atmosphere, not a scene: low contrast, slow, and veiled again behind the pages by the
   theme's style.css, so it never competes with text. The halo motif lives in the UI now
   (options.halos defaults to 0). In the web app's light mode it draws a pale-ice version. */
LumiThemes.registerBackground('default', (canvas, ctx, { palette, options, surface }) => {
  const P = palette;
  const small = surface === 'island';
  const rnd = (a, b) => a + Math.random() * (b - a);
  let W = 1, H = 1, light = false, sky = null;
  let motes = [], halos = [], lilies = [], stars = [];

  const isLight = () => document.documentElement.getAttribute('data-theme') === 'light';
  const hexA = (hex, a) => {
    const n = parseInt(hex.slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  };

  // Everything lives in fractions of the canvas (x, y in 0..1), so a resize only stretches the
  // scene. Island animates its window size while it opens and collapses; re-rolling the scene on
  // every size change made the sky jump about each frame. Sizes scale with the width, smoothly.
  const scale = () => W / 1600;
  function mote(anywhere) {
    return { x: Math.random(), y: anywhere ? Math.random() : 1 + rnd(0, 0.05), r: rnd(1.2, 3.2),
             vy: rnd(-5, -12), sway: rnd(0, 6.28), c: Math.random() < 0.6 ? P.ice : (Math.random() < 0.7 ? P.mint : P.peach),
             tw: rnd(0, 6.28) };
  }
  function halo() {
    return { x: Math.random(), y: rnd(0.1, 0.8), r: rnd(26, 60), vx: rnd(-6, 6), vy: rnd(-4, 2), tilt: rnd(0.18, 0.32),
             ph: rnd(0, 6.28) };
  }
  function lily(start) {
    return { x: start ? Math.random() : -0.05, y: rnd(0.15, 0.85), s: rnd(6, 10), vx: rnd(5, 10), rot: rnd(0, 6.28),
             spin: rnd(-0.15, 0.15), bob: rnd(0, 6.28), wait: start ? rnd(6, 20) : rnd(25, 60) };
  }
  function star() {
    return { x: Math.random(), y: Math.pow(Math.random(), 1.6) * 0.7, r: rnd(0.4, 1.2), ph: rnd(0, 6.28), sp: rnd(0.15, 0.5),
             c: Math.random() < 0.8 ? '#E7EEFF' : (Math.random() < 0.5 ? P.ice : P.peach) };
  }
  // how many stars this size wants; the list only grows, so stars never re-roll
  const starCount = () => (light ? 0 : Math.round((small ? 0.5 : 1) * Math.min(120, W * H / 12000)));

  function paintSky() {
    sky = ctx.createLinearGradient(0, 0, 0, H);
    if (light) {
      sky.addColorStop(0, '#F4FBFC'); sky.addColorStop(0.6, '#E8F6F7'); sky.addColorStop(1, '#F7EFEC');
    } else {
      sky.addColorStop(0, '#0B1030'); sky.addColorStop(0.3, '#080C22'); sky.addColorStop(0.6, P.bg || '#060A15');
      sky.addColorStop(0.85, '#060D17'); sky.addColorStop(1, '#081A22');
    }
  }

  function resize(w, h) {
    W = w; H = h;
    light = isLight();
    paintSky();
    if (!motes.length) {                              // the scene is made once
      motes = Array.from({ length: small ? 18 : (options.motes ?? 24) }, () => mote(true));
      halos = Array.from({ length: small ? 1 : (options.halos ?? 0) }, halo);
      lilies = Array.from({ length: small ? 1 : (options.lilies ?? 1) }, (_, i) => lily(i === 0));
    }
    while (stars.length < starCount()) stars.push(star());
  }

  function aurora(t) {
    const bands = [
      { c: '#A78BFF', y: 0.18, amp: 0.05, f: 0.6, sp: -0.008, a: light ? 0.05 : 0.11 },
      { c: P.mint, y: 0.30, amp: 0.06, f: 0.9, sp: 0.02, a: light ? 0.09 : 0.18 },
      { c: P.ice, y: 0.42, amp: 0.04, f: 1.4, sp: -0.014, a: light ? 0.07 : 0.13 },
      { c: P.peach, y: 0.58, amp: 0.03, f: 0.7, sp: 0.01, a: light ? 0.06 : 0.06 },
    ];
    for (const b of bands) {
      const g = ctx.createLinearGradient(0, H * (b.y - 0.12), 0, H * (b.y + 0.14));
      g.addColorStop(0, hexA(b.c, 0)); g.addColorStop(0.5, hexA(b.c, b.a)); g.addColorStop(1, hexA(b.c, 0));
      ctx.fillStyle = g;
      ctx.beginPath();
      const step = Math.max(8, W / 60);
      ctx.moveTo(0, H);
      for (let x = 0; x <= W + step; x += step) {
        const u = x / W;
        const y = H * (b.y + b.amp * Math.sin(u * 6.28 * b.f + t * b.sp * 6.28) + 0.015 * Math.sin(u * 17 + t * 0.15));
        ctx.lineTo(x, y);
      }
      ctx.lineTo(W, H);
      ctx.closePath();
      ctx.fill();
    }
  }

  function drawLily(l, k) {
    const s = l.s * (k + 0.6);
    ctx.save();
    ctx.translate(l.x * W, l.y * H + Math.sin(l.bob) * 6);
    ctx.rotate(l.rot);
    ctx.globalAlpha = light ? 0.55 : 0.4;
    ctx.fillStyle = light ? '#FFFFFF' : P.lily;
    for (let k = 0; k < 6; k++) {                    // six petals: Allium triquetrum
      ctx.rotate(Math.PI / 3);
      ctx.beginPath();
      ctx.ellipse(0, -s * 0.75, s * 0.32, s * 0.75, 0, 0, 6.283);
      ctx.fill();
    }
    ctx.fillStyle = '#E8F27A';
    ctx.beginPath(); ctx.arc(0, 0, s * 0.22, 0, 6.283); ctx.fill();
    ctx.restore();
    ctx.globalAlpha = 1;
  }

  return {
    resize,
    frame(t, dt, w, h) {
      if (w !== W || h !== H || !sky || isLight() !== light) resize(w, h);
      ctx.fillStyle = sky; ctx.fillRect(0, 0, W, H);
      aurora(t);

      const k = scale();
      const shown = starCount();
      for (let i = 0; i < shown && i < stars.length; i++) {
        const s = stars[i];
        ctx.fillStyle = hexA(s.c, 0.2 + 0.35 * (0.5 + 0.5 * Math.sin(s.ph + t * s.sp)));
        ctx.fillRect(s.x * W, s.y * H, s.r * 1.6, s.r * 1.6);
      }

      // halos: thin tilted rings with a soft glow
      for (const o of halos) {
        const r = o.r * (k + 0.5);
        o.x += (o.vx * dt * 0.5) / W; o.y += (o.vy * dt * 0.5) / H; o.ph += dt * 0.4;
        const mx = (r * 2) / W, my = (r * 2) / H;
        if (o.x < -mx) o.x = 1 + mx / 2; if (o.x > 1 + mx) o.x = -mx / 2;
        if (o.y < -my) o.y = 1 + my / 2; if (o.y > 1 + my) o.y = -my / 2;
        const a = (light ? 0.22 : 0.2) + 0.06 * Math.sin(o.ph);
        ctx.strokeStyle = hexA(P.mint, a);
        ctx.lineWidth = Math.max(1.5, r * 0.09);
        ctx.shadowColor = hexA(P.ice, a); ctx.shadowBlur = r * 0.5;
        ctx.beginPath(); ctx.ellipse(o.x * W, o.y * H, r, r * o.tilt, 0, 0, 6.283); ctx.stroke();
        ctx.shadowBlur = 0;
      }

      // motes of light rising and twinkling
      ctx.globalCompositeOperation = light ? 'source-over' : 'lighter';
      for (const m of motes) {
        m.y += (m.vy * dt) / H; m.sway += dt * 0.5; m.tw += dt * 0.9;
        m.x += (Math.sin(m.sway) * 3 * dt) / W;
        if (m.y < -10 / H) Object.assign(m, mote(false));
        const mr = m.r * (k + 0.6), mx = m.x * W, my = m.y * H;
        const a = (light ? 0.3 : 0.34) * (0.6 + 0.4 * Math.sin(m.tw));
        ctx.fillStyle = hexA(m.c, a);
        ctx.beginPath(); ctx.arc(mx, my, mr, 0, 6.283); ctx.fill();
        ctx.fillStyle = hexA(m.c, a * 0.12);
        ctx.beginPath(); ctx.arc(mx, my, mr * 2.6, 0, 6.283); ctx.fill();
      }
      ctx.globalCompositeOperation = 'source-over';

      // a lily now and then, drifting across
      for (const l of lilies) {
        if (l.wait > 0) { l.wait -= dt; continue; }
        l.x += (l.vx * dt) / W; l.rot += l.spin * dt; l.bob += dt * 0.5;
        if (l.x > 1 + 40 / W) Object.assign(l, lily(false));
        drawLily(l, k);
      }
    },
  };
});
