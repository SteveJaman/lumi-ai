/* Snowy Christmas: snow falling in three depths over hills of pines. The hills are drawn once per size and mode onto
   their own canvas, so a frame only moves the flakes. Follows the light/dark button at once, also with reduced motion
   (one still picture), and the "Falling snow" switch in Settings, Appearance (localStorage 'lumi-snow'). */
LumiThemes.registerBackground('christmas', (canvas, ctx, { options, surface }) => {
  const island = surface === 'island';
  const root = document.documentElement;
  const dark = () => island || root.dataset.theme !== 'light';
  const snowing = () => { try { return localStorage.getItem('lumi-snow') !== '0'; } catch (_) { return true; } };
  const rnd = (a, b) => a + Math.random() * (b - a);
  // Always the same forest: a repaint (resize, light/dark) must not move the trees.
  const seeded = (n) => () => { n = (n * 16807) % 2147483647; return n / 2147483647; };

  // positions in 0..1 units, so a resize never makes them jump; z is how near a flake is
  const flakes = Array.from({ length: island ? 26 : (options.flakes || 170) }, (_, i) => {
    const z = i % 10 === 0 ? rnd(0.8, 1) : i % 2 === 0 ? rnd(0.45, 0.75) : rnd(0.12, 0.4);
    return { x: Math.random(), y: Math.random(), z, sway: rnd(0, 6.28), rate: rnd(0.5, 1.1), drift: rnd(-0.004, 0.009), rot: rnd(0, 6.28), crystal: z > 0.8 && !island };
  });

  let scene = null, sceneKey = '', dot = null, star = null, flakeKey = '';
  const layer = (w, h) => { const c = document.createElement('canvas'); c.width = Math.max(1, w); c.height = Math.max(1, h); return c; };

  function makeFlakes(isDark) {
    dot = layer(32, 32);
    let g = dot.getContext('2d');
    const r = g.createRadialGradient(16, 16, 0, 16, 16, 16);
    r.addColorStop(0, 'rgba(255,255,255,1)'); r.addColorStop(0.45, 'rgba(255,255,255,.92)'); r.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = r; g.fillRect(0, 0, 32, 32);
    star = layer(48, 48);
    g = star.getContext('2d');
    g.translate(24, 24); g.lineCap = 'round';
    for (const [colour, width] of isDark ? [['#F4F9FB', 2.6]] : [['#A9C5D3', 5], ['#FFFFFF', 3]]) {
      g.strokeStyle = colour; g.lineWidth = width;
      for (let k = 0; k < 6; k++) {
        g.save(); g.rotate(k * Math.PI / 3); g.beginPath();
        g.moveTo(0, 0); g.lineTo(0, -20); g.moveTo(-5, -15); g.lineTo(0, -10); g.lineTo(5, -15);
        g.stroke(); g.restore();
      }
    }
  }

  function pine(g, x, y, h, leaf, snow, lights, rand) {
    const w = h * 0.4;
    for (let i = 0; i < 4; i++) {
      const top = y - h + i * h * 0.2, bottom = top + h * 0.4, half = w * (0.36 + i * 0.21);
      g.fillStyle = leaf; g.beginPath(); g.moveTo(x, top); g.lineTo(x + half, bottom); g.quadraticCurveTo(x, bottom - h * 0.05, x - half, bottom); g.fill();
      g.fillStyle = snow; g.beginPath(); g.moveTo(x, top); g.lineTo(x + half * 0.55, top + h * 0.22); g.quadraticCurveTo(x + half * 0.2, top + h * 0.13, x - half * 0.1, top + h * 0.2);
      g.quadraticCurveTo(x - half * 0.26, top + h * 0.13, x - half * 0.42, top + h * 0.17); g.fill();
    }
    if (!lights) return;
    for (let i = 0; i < 9; i++) {
      const f = 0.24 + rand() * 0.7, lx = x + (rand() - 0.5) * w * f * 1.3, ly = y - h + f * h, r = Math.max(1.4, h * 0.013);
      const glow = g.createRadialGradient(lx, ly, 0, lx, ly, r * 5);
      const c = i % 3 === 0 ? '255,125,120' : '255,214,130';
      glow.addColorStop(0, `rgba(${c},.75)`); glow.addColorStop(1, `rgba(${c},0)`);
      g.fillStyle = glow; g.fillRect(lx - r * 5, ly - r * 5, r * 10, r * 10);
      g.fillStyle = `rgb(${c})`; g.beginPath(); g.arc(lx, ly, r, 0, 6.283); g.fill();
    }
  }

  function makeScene(W, H, isDark) {
    scene = layer(W, H);
    const g = scene.getContext('2d'), rand = seeded(1225), u = Math.min(H, W * 1.5);
    const sky = g.createLinearGradient(0, 0, 0, H);
    for (const [at, c] of isDark ? [[0, '#061319'], [0.6, '#0C2830'], [1, '#17404A']] : [[0, '#B3CEDC'], [0.55, '#C6DAE5'], [1, '#DDE9EE']]) sky.addColorStop(at, c);
    g.fillStyle = sky; g.fillRect(0, 0, W, H);
    if (isDark) {
      for (let i = 0; i < 80; i++) { g.fillStyle = `rgba(230,242,245,${0.15 + rand() * 0.45})`; g.fillRect(rand() * W, rand() * H * 0.6, 1.6, 1.6); }
    }
    const hills = isDark
      ? [['#14353D', '#102C33', '#2A4C54'], ['#1D4650', '#0B252B', '#48707A'], ['#2A5963', '#071B20', '#7FA2AB']]
      : [['#DCE8EE', '#A9C3C6', '#D3E1E6'], ['#E8F0F4', '#6F9A92', '#EAF2F5'], ['#F7FAFB', '#3B7060', '#FFFFFF']];
    hills.forEach(([ground, leaf, snow], n) => {
      const base = H - u * (0.2 - n * 0.065), swell = u * (0.03 - n * 0.006), ph = 1.3 + n * 2.1;
      const y = (x) => base + Math.sin(x / W * (4 + n) + ph) * swell + Math.sin(x / W * 11 + ph) * swell * 0.3;
      const h = u * (0.075 + n * 0.055), step = h * (0.55 + n * 0.5);
      for (let x = -step * rand(); x < W + step; x += step * (0.6 + rand() * 0.9)) {
        if (n === 2 && rand() < 0.35) continue;
        pine(g, x, y(x) + h * 0.06, h * (0.7 + rand() * 0.5), leaf, snow, isDark && n === 2, rand);
      }
      g.fillStyle = ground; g.beginPath(); g.moveTo(0, H);
      for (let x = 0; x <= W + 12; x += 12) g.lineTo(x, y(x));
      g.lineTo(W + 12, H); g.fill();
    });
  }

  let drawn = '';
  function paint(dt, W, H) {
    const isDark = dark(), on = snowing(), mode = isDark ? 'dark' : 'light', key = `${W}x${H}:${mode}`;
    if (!on && drawn === key) return;                 // the snow is off: nothing moves
    if (flakeKey !== mode) { makeFlakes(isDark); flakeKey = mode; }
    if (!island && sceneKey !== key) { makeScene(W, H, isDark); sceneKey = key; }
    if (island) ctx.clearRect(0, 0, W, H); else ctx.drawImage(scene, 0, 0);
    drawn = on ? '' : key;
    if (!on) return;
    const px = island ? 1 : Math.max(0.8, Math.min(1.5, H / 850));
    for (const f of flakes) {
      f.sway += dt * f.rate; f.rot += dt * 0.35 * f.rate;
      f.y += dt * (0.025 + f.z * 0.07); f.x += dt * (f.drift + Math.sin(f.sway) * 0.008 * (0.4 + f.z));
      if (f.y > 1.03) { f.y = -0.03; f.x = Math.random(); }
      if (f.x < -0.03) f.x = 1.03; else if (f.x > 1.03) f.x = -0.03;
      const x = f.x * W, y = f.y * H;
      ctx.globalAlpha = (isDark ? 0.42 : 0.75) + f.z * (isDark ? 0.45 : 0.25);
      if (f.crystal) {
        const s = (13 + f.z * 9) * px;
        ctx.save(); ctx.translate(x, y); ctx.rotate(f.rot); ctx.drawImage(star, -s / 2, -s / 2, s, s); ctx.restore();
      } else {
        const s = (3.4 + f.z * 10.5) * px;
        ctx.drawImage(dot, x - s / 2, y - s / 2, s, s);
      }
    }
    ctx.globalAlpha = 1;
  }

  const again = () => { if (canvas.width > 1) paint(0, canvas.width, canvas.height); };
  const mo = new MutationObserver(again);
  mo.observe(root, { attributes: true, attributeFilter: ['data-theme'] });
  window.addEventListener('lumi-snow', again);
  return {
    frame(t, dt, W, H) { paint(dt, W, H); },
    destroy() { mo.disconnect(); window.removeEventListener('lumi-snow', again); },
  };
});
