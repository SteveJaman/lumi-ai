/* Sakura: petals tumbling down past soft blush bokeh. Light theme: the canvas stays
   transparent over the warm white, and everything on it is pale. */
LumiThemes.registerBackground('sakura', (canvas, ctx, { palette, options, surface }) => {
  const P = palette;
  const small = surface === 'island';
  const rgba = (hex, a) => {
    const n = parseInt(String(hex || '#F9A8C3').slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  };
  const rnd = (a, b) => a + Math.random() * (b - a);
  // positions in 0..1 units, so a resize (Island animating open) never makes them jump
  const petal = (top) => ({ x: Math.random(), y: top ? rnd(-0.15, 0) : Math.random(), s: rnd(5, 11),
                            vy: rnd(0.025, 0.05), vx: rnd(-0.012, 0.008), rot: rnd(0, 6.28), spin: rnd(-1.6, 1.6),
                            sway: rnd(0, 6.28), col: Math.random() < 0.7 ? (P.petal || P.secondary) : P.secondary,
                            a: rnd(0.55, 0.9) });
  const petals = Array.from({ length: small ? 12 : (options.petals || 34) }, () => petal(false));
  const bokeh = Array.from({ length: small ? 3 : (options.bokeh || 9) }, (_, i) => ({
    x: Math.random(), y: Math.random(), r: rnd(40, 120), vx: rnd(-0.004, 0.004), vy: rnd(-0.003, 0.003),
    c: [P.secondary, P.glow || P.secondary, P.primary][i % 3], ph: rnd(0, 6.28) }));
  return {
    frame(t, dt, W, H) {
      ctx.clearRect(0, 0, W, H);
      const sc = Math.max(0.6, W / 1400);
      for (const b of bokeh) {
        b.x = (b.x + b.vx * dt + 1) % 1; b.y = (b.y + b.vy * dt + 1) % 1;
        const x = b.x * W, y = b.y * H, r = b.r * sc;
        const g = ctx.createRadialGradient(x, y, 0, x, y, r);
        g.addColorStop(0, rgba(b.c, 0.2 + 0.06 * Math.sin(t * 0.7 + b.ph))); g.addColorStop(1, rgba(b.c, 0));
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r, 0, 6.283); ctx.fill();
      }
      for (const p of petals) {
        p.sway += dt * 1.3;
        p.x += (p.vx + Math.sin(p.sway) * 0.012) * dt; p.y += p.vy * dt; p.rot += p.spin * dt;
        if (p.y > 1.05 || p.x < -0.05 || p.x > 1.05) Object.assign(p, petal(true));
        const s = p.s * sc;
        ctx.save();
        ctx.translate(p.x * W, p.y * H); ctx.rotate(p.rot); ctx.scale(1, 0.55 + 0.45 * Math.abs(Math.sin(p.sway)));
        ctx.fillStyle = rgba(p.col, p.a);
        ctx.beginPath();
        ctx.moveTo(0, -s);
        ctx.bezierCurveTo(s * 0.9, -s * 0.8, s * 0.8, s * 0.6, 0, s);
        ctx.bezierCurveTo(-s * 0.8, s * 0.6, -s * 0.9, -s * 0.8, 0, -s);
        ctx.fill();
        ctx.restore();
      }
    },
  };
});
