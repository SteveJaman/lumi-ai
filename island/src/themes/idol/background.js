/* Idol Stage: pastel bubbles rising like a concert crowd's light sticks seen out of
   focus, and four-point star sparkles winking in sky blue and stage pink. */
LumiThemes.registerBackground('idol', (canvas, ctx, { palette, surface }) => {
  const P = palette;
  const small = surface === 'island';
  const rgba = (hex, a) => {
    const n = parseInt(String(hex || '#FF7EB6').slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  };
  const rnd = (a, b) => a + Math.random() * (b - a);
  const cols = [P.secondary, P.glow || '#BDE6FA', P.primary];
  const bubble = (anyY) => ({ x: Math.random(), y: anyY ? Math.random() : 1.1, r: rnd(10, 46),
                              v: rnd(0.012, 0.03), sw: rnd(0, 6.283), c: cols[(Math.random() * 3) | 0] });
  const bubbles = Array.from({ length: small ? 7 : 22 }, () => bubble(true));
  const stars = Array.from({ length: small ? 5 : 16 }, () => ({ x: Math.random(), y: Math.random(),
                            s: rnd(4, 9), ph: rnd(0, 6.283), sp: rnd(0.5, 1.2), c: Math.random() < 0.5 ? P.secondary : P.primary }));
  function star(x, y, s, a, c) {
    ctx.fillStyle = rgba(c, a);
    ctx.beginPath();
    ctx.moveTo(x, y - s); ctx.quadraticCurveTo(x, y, x + s, y); ctx.quadraticCurveTo(x, y, x, y + s);
    ctx.quadraticCurveTo(x, y, x - s, y); ctx.quadraticCurveTo(x, y, x, y - s); ctx.fill();
  }
  return {
    frame(t, dt, W, H) {
      ctx.clearRect(0, 0, W, H);
      const s = Math.max(0.6, W / 1600);
      for (const b of bubbles) {
        b.y -= b.v * dt; b.sw += dt * 0.6;
        if (b.y < -0.1) Object.assign(b, bubble(false));
        const x = (b.x + 0.015 * Math.sin(b.sw)) * W, y = b.y * H, r = b.r * s;
        const g = ctx.createRadialGradient(x - r * 0.3, y - r * 0.3, 0, x, y, r);
        g.addColorStop(0, rgba(b.c, 0.34)); g.addColorStop(1, rgba(b.c, 0.1));
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r, 0, 6.283); ctx.fill();
        ctx.strokeStyle = rgba(b.c, 0.38); ctx.lineWidth = 1; ctx.stroke();
      }
      for (const st of stars) {
        const k = Math.max(0, Math.sin(t * st.sp + st.ph));
        if (k > 0.05) star(st.x * W, st.y * H, st.s * s * (0.6 + 0.4 * k), 0.8 * k, st.c);
      }
    },
  };
});
