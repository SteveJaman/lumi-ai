/* Pixel: an 8-bit starfield scrolling sideways in three layers, square stars snapped
   to a pixel grid, a few blinking in yellow and green, and now and then a shooting star. */
LumiThemes.registerBackground('pixel', (canvas, ctx, { palette, surface }) => {
  const P = palette;
  const small = surface === 'island';
  const rnd = (a, b) => a + Math.random() * (b - a);
  const layers = [0.006, 0.014, 0.03].map((v, i) => ({
    v, size: i + 1,
    stars: Array.from({ length: small ? 8 + i * 3 : 30 + i * 12 }, () => ({
      x: Math.random(), y: Math.random(), blink: Math.random() < 0.15, ph: rnd(0, 6.283),
      c: Math.random() < 0.15 ? P.secondary : (Math.random() < 0.15 ? P.primary : '#F4F1FF'),
    })),
  }));
  let shoot = null, next = rnd(4, 10);
  return {
    frame(t, dt, W, H) {
      ctx.clearRect(0, 0, W, H);
      const px = Math.max(2, Math.round(W / 640));          // one "pixel" of the grid
      const snap = (v) => Math.round(v / px) * px;
      ctx.globalAlpha = 1;
      layers.forEach((L, li) => {
        for (const s of L.stars) {
          s.x -= L.v * dt; if (s.x < 0) { s.x += 1; s.y = Math.random(); }
          if (s.blink && Math.sin(t * 2 + s.ph) < 0) continue;
          ctx.globalAlpha = 0.45 + li * 0.2;
          ctx.fillStyle = s.c;
          ctx.fillRect(snap(s.x * W), snap(s.y * H), px * L.size, px * L.size);
        }
      });
      // a shooting star: a short stepped trail
      next -= dt;
      if (!shoot && next <= 0) shoot = { x: rnd(0.3, 1), y: rnd(0, 0.4), age: 0 };
      if (shoot) {
        shoot.age += dt;
        for (let i = 0; i < 8; i++) {
          ctx.globalAlpha = 0.6 * (1 - i / 8) * (1 - shoot.age);
          ctx.fillStyle = P.secondary;
          ctx.fillRect(snap((shoot.x - shoot.age * 0.35) * W + i * px * 2), snap((shoot.y + shoot.age * 0.2) * H - i * px), px * 2, px * 2);
        }
        if (shoot.age >= 1) { shoot = null; next = rnd(6, 14); }
      }
      ctx.globalAlpha = 1;
    },
  };
});
