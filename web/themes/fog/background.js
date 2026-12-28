/* Fog: four long banks of mist sliding past each other at walking pace. The canvas stays transparent over the
   theme's own grey. */
LumiThemes.registerBackground('fog', (canvas, ctx, { surface }) => {
  const small = surface === 'island';
  const night = () => surface !== 'island' && document.documentElement.dataset.theme === 'dark';
  // each bank: height on the page, thickness, speed (page widths a second), strength
  const banks = [[0.16, 0.20, 0.006, 0.5], [0.42, 0.26, -0.004, 0.42], [0.68, 0.24, 0.005, 0.55], [0.94, 0.30, -0.007, 0.6]];
  return {
    frame(t, dt, W, H) {
      ctx.clearRect(0, 0, W, H);
      const dark = night(), mist = dark ? '150, 172, 198' : '255, 255, 255', k = dark ? 0.34 : 1;
      banks.slice(small ? 2 : 0).forEach(([y, h, v, a], n) => {
        for (let i = 0; i < 4; i++) {
          const x = ((((i + n * 0.37) / 3 + t * v) % 1.34) + 1.34) % 1.34 - 0.17;
          const r = H * h * (1 + 0.12 * Math.sin(t * 0.05 + i * 2 + n));
          ctx.save();
          ctx.translate(x * W, (y + 0.02 * Math.sin(t * 0.04 + i + n)) * H); ctx.scale(W * 0.32 / r, 1);
          const g = ctx.createRadialGradient(0, 0, 0, 0, 0, r);
          g.addColorStop(0, `rgba(${mist}, ${a * k})`); g.addColorStop(1, `rgba(${mist}, 0)`);
          ctx.fillStyle = g; ctx.fillRect(-r, -r, r * 2, r * 2);
          ctx.restore();
        }
      });
    },
  };
});
