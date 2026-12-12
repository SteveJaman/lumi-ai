/* Arena: two slow neon light beams sweeping across black glass, a faint perspective
   grid on the floor, and embers drifting up. */
LumiThemes.registerBackground('arena', (canvas, ctx, { palette, surface }) => {
  const P = palette;
  const small = surface === 'island';
  const rgba = (hex, a) => {
    const n = parseInt(String(hex || '#FF2E5B').slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  };
  const rnd = (a, b) => a + Math.random() * (b - a);
  const ember = (anyY) => ({ x: Math.random(), y: anyY ? Math.random() : 1.05, v: rnd(0.02, 0.06),
                             r: rnd(0.8, 2), ph: rnd(0, 6.283), c: Math.random() < 0.7 ? P.primary : P.secondary });
  const embers = Array.from({ length: small ? 10 : 36 }, () => ember(true));
  return {
    frame(t, dt, W, H) {
      ctx.clearRect(0, 0, W, H);
      const s = Math.max(0.7, W / 1600);
      // beams: wide diagonal bands sweeping back and forth
      [[P.primary, 37, 0], [P.secondary, 53, 2.4]].forEach(([c, per, off]) => {
        const cx = W * (0.5 + 0.55 * Math.sin((t / per) * 6.283 + off));
        ctx.save(); ctx.translate(cx, H * 0.5); ctx.rotate(-0.5);
        const w = Math.max(W, H) * 0.16;
        const g = ctx.createLinearGradient(-w, 0, w, 0);
        g.addColorStop(0, rgba(c, 0)); g.addColorStop(0.5, rgba(c, 0.15)); g.addColorStop(1, rgba(c, 0));
        ctx.fillStyle = g; ctx.fillRect(-w, -H * 1.5, w * 2, H * 3);
        ctx.restore();
      });
      // floor grid: lines rushing toward the viewer
      const hz = H * 0.72, vx = W / 2;
      ctx.strokeStyle = rgba(P.primary, 0.13); ctx.lineWidth = 1;
      ctx.beginPath();
      for (let i = -10; i <= 10; i++) { ctx.moveTo(vx + i * W * 0.02, hz); ctx.lineTo(vx + i * W * 0.16, H); }
      const scroll = (t * 0.25) % 1;
      for (let j = 0; j < 7; j++) {
        const k = (j + scroll) / 7, y = hz + (H - hz) * k * k;
        ctx.moveTo(0, y); ctx.lineTo(W, y);
      }
      ctx.stroke();
      // embers
      for (const e of embers) {
        e.y -= e.v * dt;
        if (e.y < -0.05) Object.assign(e, ember(false));
        const a = 0.4 + 0.45 * (0.5 + 0.5 * Math.sin(t * 3 + e.ph));
        ctx.fillStyle = rgba(e.c, a);
        ctx.beginPath(); ctx.arc((e.x + 0.01 * Math.sin(t + e.ph)) * W, e.y * H, e.r * s, 0, 6.283); ctx.fill();
      }
    },
  };
});
