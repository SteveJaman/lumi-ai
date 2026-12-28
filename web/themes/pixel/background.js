/* Pixel: blocky clouds crossing the little screen, three sizes, each moving one whole pixel at a time. */
LumiThemes.registerBackground('pixel', (canvas, ctx, { palette, surface }) => {
  const small = surface === 'island';
  const night = () => surface !== 'island' && document.documentElement.dataset.theme === 'dark';
  const CLOUD = ['    ####      ', '  ########    ', ' ###########  ', '##############'];
  const clouds = Array.from({ length: small ? 3 : 9 }, (_, i) => ({ x: (i * 0.37) % 1.2, y: (i * 0.29 + 0.06) % 0.96, k: 1 + (i % 3), v: 0.004 + 0.003 * (i % 3) }));
  return {
    frame(t, dt, W, H) {
      ctx.clearRect(0, 0, W, H);
      const px = Math.max(3, Math.round(W / 420));
      ctx.fillStyle = night() ? '#2E3F20' : palette.glow || '#E3EBC6'; ctx.globalAlpha = small ? 0.12 : 0.5;
      for (const c of clouds) {
        const w = px * c.k, x0 = Math.round(((((c.x + t * c.v) % 1.3) - 0.15) * W) / w) * w, y0 = Math.round((c.y * H) / px) * px;
        CLOUD.forEach((row, j) => { for (let i = 0; i < row.length; i++) if (row[i] === '#') ctx.fillRect(x0 + i * w, y0 + j * w, w, w); });
      }
      ctx.globalAlpha = 1;
    },
  };
});
