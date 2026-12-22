/* Midnight: a crescent moon in the right margin with its own light on the black, and slow stars.
   Transparent canvas over the theme's black. */
LumiThemes.registerBackground('midnight', (canvas, ctx, { palette, surface }) => {
  const small = surface === 'island';
  const rgba = (hex, a) => {
    const n = parseInt(String(hex || '#A6B8FF').slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  };
  const rnd = (a, b) => a + Math.random() * (b - a);
  // stars in 0..1 units, so a resize never moves them
  const stars = Array.from({ length: small ? 18 : 90 }, () => ({
    x: Math.random(), y: Math.random(), r: rnd(0.4, 1.3), ph: rnd(0, 6.283), sp: rnd(0.15, 0.5),
  }));
  return {
    frame(t, dt, W, H) {
      ctx.clearRect(0, 0, W, H);
      const s = Math.max(1, W / 1600);
      for (const st of stars) {
        const a = 0.2 + 0.5 * (0.5 + 0.5 * Math.sin(t * st.sp + st.ph));
        ctx.fillStyle = `rgba(222, 230, 255, ${a})`;
        ctx.beginPath(); ctx.arc(st.x * W, st.y * H, st.r * s, 0, 6.283); ctx.fill();
      }
      // the moon keeps to the margin right of the page; its light breathes
      const r = Math.min(W, H) * 0.04;
      const x = small ? W * 0.85 : W - r * 1.25, y = H * (small ? 0 : 0.56);
      const R = Math.max(W, H) * 0.42;
      const g = ctx.createRadialGradient(x, y, r * 0.6, x, y, R);
      g.addColorStop(0, rgba(palette.primary, 0.17 + 0.03 * Math.sin(t / 9 * 6.283)));
      g.addColorStop(0.35, rgba(palette.primary, 0.05)); g.addColorStop(1, rgba(palette.primary, 0));
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      if (small || W < 1200) return;                 // no margin to put it in: only its light
      // a crescent: the outer edge, then the inner one back
      ctx.fillStyle = rgba(palette.secondary, 0.75);
      ctx.beginPath();
      ctx.arc(x, y, r, -Math.PI * 0.42, Math.PI * 0.62, false);
      ctx.arc(x - r * 0.42, y - r * 0.14, r * 0.86, Math.PI * 0.55, -Math.PI * 0.35, true);
      ctx.closePath(); ctx.fill();
    },
  };
});
