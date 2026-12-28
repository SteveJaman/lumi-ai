/* Lo-fi Café: warm afternoon light slanting in from the top left, dust motes turning in
   it, and soft steam curling up from below. Barely there, like paper texture. */
LumiThemes.registerBackground('cafe', (canvas, ctx, { palette, surface }) => {
  const P = palette;
  const small = surface === 'island';
  const night = () => surface !== 'island' && document.documentElement.dataset.theme === 'dark';
  const rgba = (hex, a) => {
    const n = parseInt(String(hex || '#7A4A26').slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  };
  const rnd = (a, b) => a + Math.random() * (b - a);
  const motes = Array.from({ length: small ? 10 : 40 }, () => ({ x: Math.random(), y: Math.random(),
                            vx: rnd(-0.006, 0.006), vy: rnd(-0.004, 0.006), r: rnd(1.2, 2.6), ph: rnd(0, 6.283) }));
  const wisp = () => ({ x: rnd(0.1, 0.9), age: 0, life: rnd(9, 15), w: rnd(30, 70), ph: rnd(0, 6.283) });
  const wisps = Array.from({ length: small ? 2 : 5 }, () => Object.assign(wisp(), { age: rnd(0, 9) }));
  return {
    frame(t, dt, W, H) {
      ctx.clearRect(0, 0, W, H);
      const s = Math.max(0.7, W / 1600);
      // the light shaft
      const a0 = 0.14 + 0.04 * Math.sin((t / 23) * 6.283);
      ctx.save(); ctx.translate(W * 0.15, -H * 0.1); ctx.rotate(0.55);
      const sw = Math.max(W, H) * 0.35;
      const g = ctx.createLinearGradient(-sw / 2, 0, sw / 2, 0);
      g.addColorStop(0, rgba(P.secondary, 0)); g.addColorStop(0.5, rgba(P.secondary, a0)); g.addColorStop(1, rgba(P.secondary, 0));
      ctx.fillStyle = g; ctx.fillRect(-sw / 2, 0, sw, Math.max(W, H) * 1.6);
      ctx.restore();
      // dust motes
      for (const m of motes) {
        m.x += m.vx * dt; m.y += m.vy * dt;
        if (m.x < 0) m.x += 1; if (m.x > 1) m.x -= 1; if (m.y < 0) m.y += 1; if (m.y > 1) m.y -= 1;
        ctx.fillStyle = rgba(P.secondary, 0.45 + 0.2 * Math.sin(t * 0.8 + m.ph));
        ctx.beginPath(); ctx.arc(m.x * W, m.y * H, m.r * s, 0, 6.283); ctx.fill();
      }
      // steam: a curling stroke that rises and fades
      ctx.lineCap = 'round';
      for (const w of wisps) {
        w.age += dt;
        if (w.age > w.life) Object.assign(w, wisp());
        const k = w.age / w.life, a = 0.17 * Math.sin(k * Math.PI);
        ctx.strokeStyle = rgba(night() ? P.secondary : P.primary, a); ctx.lineWidth = 10 * s;
        ctx.beginPath();
        const x0 = w.x * W, y0 = H * (1.05 - 0.6 * k);
        for (let i = 0; i <= 12; i++) {
          const y = y0 - i * 14 * s, x = x0 + Math.sin(i * 0.6 + t * 0.7 + w.ph) * w.w * s * (i / 12);
          i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
        }
        ctx.stroke();
      }
    },
  };
});
