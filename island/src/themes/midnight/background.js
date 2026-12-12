/* Midnight: a faint teal aurora breathing along the top and a few dim stars that
   twinkle slowly. Transparent canvas over the theme's near-black. */
LumiThemes.registerBackground('midnight', (canvas, ctx, { palette, surface }) => {
  const P = palette;
  const small = surface === 'island';
  const rgba = (hex, a) => {
    const n = parseInt(String(hex || '#2DD4BF').slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  };
  const rnd = (a, b) => a + Math.random() * (b - a);
  // stars in 0..1 units, so a resize never moves them
  const stars = Array.from({ length: small ? 18 : 70 }, () => ({
    x: Math.random(), y: Math.random(), r: rnd(0.5, 1.4), ph: rnd(0, 6.283), sp: rnd(0.25, 0.7),
  }));
  return {
    frame(t, dt, W, H) {
      ctx.clearRect(0, 0, W, H);
      const s = Math.max(1, W / 1600);
      // the aurora: three wide bands that sway and breathe
      for (let i = 0; i < 3; i++) {
        const y = H * (0.12 + 0.07 * i + 0.04 * Math.sin(t / (19 + i * 7) * 6.283 + i));
        const x = W * (0.5 + 0.3 * Math.sin(t / (41 + i * 13) * 6.283 + i * 2));
        const r = Math.max(W, H) * (0.45 - i * 0.08);
        const g = ctx.createRadialGradient(x, y, 0, x, y, r);
        const a = 0.15 + 0.05 * Math.sin(t / (11 + i * 3) * 6.283);
        g.addColorStop(0, rgba(i === 1 ? P.secondary : P.primary, a)); g.addColorStop(1, rgba(P.primary, 0));
        ctx.save(); ctx.translate(x, y); ctx.scale(1.8, 0.45); ctx.translate(-x, -y);
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r, 0, 6.283); ctx.fill();
        ctx.restore();
      }
      for (const st of stars) {
        const a = 0.3 + 0.4 * (0.5 + 0.5 * Math.sin(t * st.sp + st.ph));
        ctx.fillStyle = `rgba(220, 245, 240, ${a})`;
        ctx.beginPath(); ctx.arc(st.x * W, st.y * H, st.r * s, 0, 6.283); ctx.fill();
      }
    },
  };
});
