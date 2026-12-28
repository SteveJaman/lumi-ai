/* Midnight: slow stars and the light the moon throws on the sky. The moon itself is the page's art
   (style.css), so the canvas only draws around it. Transparent over the theme's black. */
LumiThemes.registerBackground('midnight', (canvas, ctx, { surface }) => {
  const small = surface === 'island';
  const day = () => surface !== 'island' && document.documentElement.dataset.theme === 'light';
  const rnd = (a, b) => a + Math.random() * (b - a);
  // stars in 0..1 units, so a resize never moves them
  const stars = Array.from({ length: small ? 18 : 130 }, () => ({
    x: Math.random(), y: Math.random(), r: rnd(0.4, 1.4), ph: rnd(0, 6.283), sp: rnd(0.15, 0.5),
  }));
  return {
    frame(t, dt, W, H) {
      ctx.clearRect(0, 0, W, H);
      const s = Math.max(1, W / 1600);
      const light = day(), star = light ? '88, 72, 160' : '255, 246, 226', glow = light ? '255, 190, 150' : '243, 230, 196';
      for (const st of stars) {
        ctx.fillStyle = `rgba(${star}, ${0.18 + 0.5 * (0.5 + 0.5 * Math.sin(t * st.sp + st.ph))})`;
        ctx.beginPath(); ctx.arc(st.x * W, st.y * H, st.r * s, 0, 6.283); ctx.fill();
      }
      const x = W * (small ? 0.85 : 0.59), R = Math.max(W, H) * 0.4;
      const g = ctx.createRadialGradient(x, 0, 0, x, 0, R);
      g.addColorStop(0, `rgba(${glow}, ${(light ? 0.34 : 0.1) + 0.02 * Math.sin(t / 9 * 6.283)})`); g.addColorStop(1, `rgba(${glow}, 0)`);
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    },
  };
});
