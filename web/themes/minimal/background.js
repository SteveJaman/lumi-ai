/* Clean: three wide, faint colour clouds drifting slowly behind the page. Light or dark:
   the canvas stays transparent, so the theme's own background shows through. */
LumiThemes.registerBackground('minimal', (canvas, ctx, { palette }) => {
  const P = palette;
  const dark = () => document.documentElement.getAttribute('data-theme') === 'dark';
  const rgba = (hex, a) => {
    const n = parseInt(String(hex || '#0F766E').slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  };
  // each cloud loops on its own slow path (periods in seconds)
  const clouds = [
    { c: P.primary, r: 0.55, ax: 0.32, ay: 0.22, px: 61, py: 43, ox: 0.0, oy: 1.7 },
    { c: P.secondary, r: 0.48, ax: 0.36, ay: 0.28, px: 47, py: 71, ox: 2.1, oy: 0.4 },
    { c: P.primary, r: 0.36, ax: 0.26, ay: 0.34, px: 83, py: 53, ox: 4.0, oy: 3.1 },
  ];
  return {
    frame(t, dt, W, H) {
      ctx.clearRect(0, 0, W, H);
      const m = Math.max(W, H), a = dark() ? 0.2 : 0.16;
      for (const k of clouds) {
        const x = W * (0.5 + k.ax * Math.sin((t / k.px) * 6.283 + k.ox));
        const y = H * (0.5 + k.ay * Math.sin((t / k.py) * 6.283 + k.oy));
        const g = ctx.createRadialGradient(x, y, 0, x, y, k.r * m);
        g.addColorStop(0, rgba(k.c, a)); g.addColorStop(1, rgba(k.c, 0));
        ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      }
    },
  };
});
