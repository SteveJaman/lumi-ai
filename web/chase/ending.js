// How the wake-up screen ends. `x` is seconds since Lumi was up (or you pressed Skip): both drop off the
// bottom, their hands slap onto the screen's edge, they pull themselves up shoving each other,
// fall against the glass, it cracks, and the pieces fall away to show the app.
// Nothing here is random: the same x always draws the same picture.
export const SLAM_S = 2.92, SHATTER_S = 3.52, END_S = 4.3;
const DROP_S = .5;

// Where each part is on climb.webp: x, y, width, height. A bust is 1254 units wide and starts 130 down.
const ART = {
  lux: [0, 0, 900, 745], lumi: [950, 0, 900, 745], haloLux: [0, 760, 388, 100], haloLumi: [400, 760, 388, 100],
  palmLux: [420, 880, 274, 249], palmLumi: [720, 880, 278, 238],
};
const { sin, cos, PI, min, max, hypot, exp } = Math;
const clamp = (v) => min(1, max(0, v));
const ease = (v) => { v = clamp(v); return v * v * (3 - 2 * v); };
const spring = (v) => v <= 0 ? 0 : 1 - exp(-7 * v) * cos(11 * v);      // overshoots a little, then settles
const bump = (x, at, up, down) => x < at ? ease((x - at + up) / up) : 1 - ease((x - at) / down);
const noise = (n) => { const v = sin(n * 127.1 + 3.7) * 43758.5453; return v - Math.floor(v); };

/** How far the runners have dropped, as a share of the way off the screen: a hop, then down. */
export function drop(x, late) { const p = max(0, x - late) / (DROP_S - .06); return p * p * 1.7 - p * .6; }

const SLAPS = [[.62, 1, -1], [.7, -1, 1], [.75, 1, 1], [.85, -1, -1]];     // when, Lumi 1 or Lux -1, which hand
const SHOVES = [[1.78, -1], [2.12, 1], [2.5, -1], [2.56, 1]];             // when, who pushes

/** One sister at x: how far up she is (units of her picture showing), pushed aside, tilted, squashed. */
function pose(x, who) {
  const late = who > 0 ? 0 : .1;
  let up = 865 * spring((x - .9 - late) / .5) + 270 * ease((x - 1.32 - late) / .34) + 70 * ease((x - 2.3) / .5);
  let aside = 0, tilt = who * .03 * sin(x * 9 + who), squash = 0;
  const pull = bump(x, 1.5 + late, .16, .2);
  squash += .05 * pull;
  for (const [at, by] of SHOVES) {
    const last = at > 2.4;
    if (by === who) { aside -= who * (last ? 30 : 70) * bump(x, at, .12, last ? 1 : .24); tilt -= who * .1 * bump(x, at, .12, last ? 1 : .22); continue; }
    const hit = x < at ? 0 : exp(-(x - at) * (last ? 9 : 5.5)) * cos((x - at) * 9);
    aside += who * (last ? 40 : 170) * hit; tilt += who * (last ? .05 : .2) * hit; up -= (last ? 20 : 190) * hit; squash += .09 * hit;
  }
  const strain = ease((x - 2.4) / .4);
  aside += strain * 9 * sin(x * 74 + who); tilt += strain * .015 * sin(x * 61);
  return { up, aside, tilt, squash, strain };
}

export function shake(x) {
  let s = 0;
  for (const [at] of SLAPS) if (x > at) s += 5 * exp(-(x - at) * 16);
  for (const [at] of SHOVES) if (x > at) s += 9 * exp(-(x - at) * 13);
  if (x > SLAM_S) s += 26 * exp(-(x - SLAM_S) * 9);
  return [s * sin(x * 91), s * cos(x * 77)];
}

function art(ctx, images, name, x, y, w, h) { const a = ART[name]; ctx.drawImage(images.climb, a[0], a[1], a[2], a[3], x, y, w, h); }

function burst(ctx, x, y, size, age, color) {
  if (age < 0 || age > .26) return;
  const p = age / .26;
  ctx.save(); ctx.translate(x, y); ctx.globalAlpha *= 1 - p * p; ctx.strokeStyle = color; ctx.lineCap = 'round'; ctx.lineWidth = size * .09 * (1 - p * .7);
  ctx.beginPath();
  for (let i = 0; i < 9; i++) { const a = i / 9 * 2 * PI + .3, r = size * (.45 + p * .6), l = size * (.25 + .2 * noise(i)) * (1 - p); ctx.moveTo(cos(a) * r, sin(a) * r); ctx.lineTo(cos(a) * (r + l), sin(a) * (r + l)); }
  ctx.stroke(); ctx.restore();
}

const LIP = 88;                       // the screen's edge they hold on to, in units of their pictures

const SLEEVE = { '-1': { light: '#4a3a4c', mid: '#2b2230', dark: '#17111c', line: '#1a0b16', cuff: ['#e32c55', '#2b2230'] },
                 1: { light: '#ffffff', mid: '#eceeff', dark: '#b9bfe8', line: '#2f3a72', cuff: ['#5fd6cb', '#f4f6ff'] } };

/** The bottom edge of the screen: a glass rim that comes into view as they fall past it. */
function rim(ctx, x, half) {
  const y = -LIP * ease((x - .4) / .16);
  const g = ctx.createLinearGradient(0, y, 0, 0);
  g.addColorStop(0, '#2c4f8f'); g.addColorStop(.3, '#12245a'); g.addColorStop(1, '#070f2c');
  ctx.fillStyle = g; ctx.fillRect(-half, y, 2 * half, LIP + 60);
  ctx.fillStyle = '#9ff3ff'; ctx.fillRect(-half, y - 3, 2 * half, 8);
  ctx.fillStyle = '#ffffff30'; ctx.fillRect(-half, y + 14, 2 * half, 7);
}

/** Her bent arm: from the jacket, elbow up and out to the side, forearm down to the wrist on the edge. The rim
    hides whatever is still below it. A loose sleeve: wide at the elbow, folds where it bends, a cuff at the hand. */
function reach(ctx, who, side, shoulder, wrist, lift) {
  const c = SLEEVE[who], sx = shoulder[0], sy = shoulder[1], wx = wrist[0], wy = wrist[1];
  const ex = wx + side * 74, ey = wy + 230 - 385 * lift;                       // the elbow
  ctx.save(); ctx.lineJoin = ctx.lineCap = 'round';
  ctx.beginPath();
  ctx.moveTo(sx - side * 46, sy + 70);                                         // out of the jacket, behind the rim
  ctx.bezierCurveTo(sx - side * 20, sy - 40, ex - side * 84, ey - 44, ex - side * 6, ey - 40);     // over the upper arm
  ctx.quadraticCurveTo(ex + side * 60, ey - 36, ex + side * 48, ey + 40);                 // round the elbow
  ctx.quadraticCurveTo(wx + side * 88, wy - 50, wx + side * 62, wy + 6);                  // down the forearm
  ctx.lineTo(wx - side * 62, wy + 6);
  ctx.quadraticCurveTo(wx - side * 58, wy - 60, (wx + ex) / 2 - side * 66, ey + 74);      // the crook of the arm
  ctx.lineTo(sx, sy + 130);
  ctx.closePath();
  const g = ctx.createLinearGradient(0, ey - 50, 0, wy + 10);
  g.addColorStop(0, c.light); g.addColorStop(.4, c.mid); g.addColorStop(1, c.dark);
  ctx.fillStyle = g; ctx.fill(); ctx.strokeStyle = c.line; ctx.lineWidth = 7; ctx.stroke();
  ctx.save(); ctx.clip();
  ctx.lineWidth = 5; ctx.globalAlpha = .5; ctx.beginPath();
  ctx.moveTo(ex - side * 74, ey + 66); ctx.quadraticCurveTo(ex - side * 20, ey + 40, ex + side * 4, ey + 12);
  ctx.moveTo(ex - side * 66, ey + 84); ctx.quadraticCurveTo(ex - side * 14, ey + 74, ex + side * 18, ey + 48); ctx.stroke();
  ctx.restore();
  // the cuff, just above the hand
  for (let i = 0; i < 4; i++) { ctx.fillStyle = c.cuff[i % 2]; ctx.fillRect(wx - 68, wy - 40 + i * 13, 136, 13.5); }
  ctx.beginPath(); ctx.moveTo(wx - 68, wy - 40); ctx.lineTo(wx + 68, wy - 40); ctx.lineTo(wx + 68, wy + 12); ctx.lineTo(wx - 68, wy + 12); ctx.closePath();
  ctx.lineWidth = 6; ctx.stroke(); ctx.restore();
}

/** A hand hooked over the edge: its back on top, four fingers bent down over the front. (0, 0) is the edge. */
function grip(ctx, side) {
  ctx.save(); ctx.scale(side, 1); ctx.lineJoin = 'round';
  const skin = '#ffeae2', shade = '#f7c8bd', line = '#6f2f33';
  ctx.beginPath(); ctx.moveTo(-92, 14); ctx.bezierCurveTo(-100, -44, -62, -70, -8, -70); ctx.bezierCurveTo(56, -70, 98, -44, 92, 14); ctx.closePath();
  ctx.fillStyle = skin; ctx.fill(); ctx.strokeStyle = line; ctx.lineWidth = 7; ctx.stroke();
  const fingers = [[-68, 62], [-23, 74], [22, 72], [66, 56]];
  for (const [fx, long] of fingers) {
    ctx.beginPath(); ctx.moveTo(fx - 23, -8); ctx.lineTo(fx - 22, long - 20); ctx.quadraticCurveTo(fx - 20, long + 2, fx, long + 2); ctx.quadraticCurveTo(fx + 20, long + 2, fx + 22, long - 20); ctx.lineTo(fx + 23, -8);
    ctx.quadraticCurveTo(fx, -34, fx - 23, -8); ctx.closePath();
    ctx.fillStyle = skin; ctx.fill();
    ctx.save(); ctx.clip(); ctx.fillStyle = shade; ctx.fillRect(fx + 9, -4, 16, long); ctx.fillRect(fx - 24, long - 12, 48, 16); ctx.restore();
    ctx.strokeStyle = line; ctx.lineWidth = 6; ctx.stroke();
    ctx.beginPath(); ctx.moveTo(fx - 11, 16); ctx.quadraticCurveTo(fx, 21, fx + 11, 16); ctx.lineWidth = 3.5; ctx.strokeStyle = '#c98078'; ctx.stroke();
  }
  // no outline where the fingers join the back of the hand
  ctx.fillStyle = skin; for (const [fx] of fingers) ctx.fillRect(fx - 18, -30, 36, 24);
  ctx.fillStyle = '#ffffffb0'; ctx.beginPath(); ctx.ellipse(-30, -46, 30, 8, -.12, 0, 2 * PI); ctx.fill();
  ctx.restore();
}

/** Which hands hold the edge at x: how firmly each has landed (0 to 1) and how far it is lifted off to push. */
export function hands(x) {
  const out = { '-1': 0, 1: 0 };
  for (const [at, by] of SHOVES) out[by] = max(out[by], bump(x, at, .13, at > 2.4 ? 9 : .3));
  return SLAPS.filter(([at]) => x > at - .1).map(([at, who, side]) => ({ at, who, side, lands: ease((x - at + .1) / .1), off: side === -who ? out[who] : 0 }));
}

/** A sleeve from her shoulder to a flat hand on her sister's cheek. */
function arm(ctx, images, who, from, to, scale) {
  const lux = who < 0, dx = to[0] - from[0], dy = to[1] - from[1], len = max(1, hypot(dx, dy)), a = Math.atan2(dy, dx);
  ctx.save(); ctx.translate(from[0], from[1]); ctx.rotate(a);
  ctx.lineJoin = 'round';
  const sleeve = max(40, len - 130);
  ctx.beginPath(); ctx.moveTo(-10, -92); ctx.quadraticCurveTo(sleeve * .5, -108, sleeve, -70); ctx.lineTo(sleeve, 70); ctx.quadraticCurveTo(sleeve * .5, 104, -10, 92); ctx.bezierCurveTo(-110, 88, -110, -88, -10, -92); ctx.closePath();
  const g = ctx.createLinearGradient(0, -95, 0, 95);
  for (const [at, c] of lux ? [[0, '#4a3a4c'], [.45, '#2b2230'], [1, '#17111c']] : [[0, '#ffffff'], [.5, '#eceeff'], [1, '#b9bfe8']]) g.addColorStop(at, c);
  ctx.fillStyle = g; ctx.fill(); ctx.strokeStyle = lux ? '#1a0b16' : '#2f3a72'; ctx.lineWidth = 7; ctx.stroke();
  ctx.save(); ctx.translate(len, 0); ctx.rotate(PI / 2); ctx.scale(scale, scale);
  const n = lux ? 'palmLux' : 'palmLumi', w = lux ? 305 : 309, h = lux ? 277 : 265;
  art(ctx, images, n, -w * (lux ? .47 : .55), -h * .55, w, h);
  ctx.restore();
  for (let i = 0; i < 4; i++) { ctx.fillStyle = lux ? (i % 2 ? '#2b2230' : '#e32c55') : (i % 2 ? '#f4f6ff' : '#5fd6cb'); ctx.fillRect(sleeve - 6 + i * 13, -76, 13.5, 152); }
  ctx.strokeRect(sleeve - 6, -76, 52, 152);
  ctx.restore();
}

/** Everything from the hands on the edge to the last shove. */
export function climb(ctx, images, x, W, H) {
  if (x < .4 || x > SLAM_S + .1) return;
  const k = min(W / (W < H ? 1290 : 1800), H / 1230), apart = W < H ? 330 : 440;
  const poses = { '-1': pose(x, -1), 1: pose(x, 1) };
  const near = 25 * ease((x - 2.4) / .4);
  ctx.save(); ctx.translate(W / 2, H); ctx.scale(k, k);
  const place = (who, px, py) => {                      // a point on her picture, on the screen
    const p = poses[who], c = cos(p.tilt), s = sin(p.tilt), ux = (px - 627) * (1 + p.squash), uy = (py - 1168) * (1 - p.squash);
    return [who * (apart - near) + p.aside + ux * c - uy * s, 1168 - p.up + ux * s + uy * c];
  };
  const held = hands(x), half = W / k;
  const spot = (h) => {                                 // where a hand is: up and over the edge, then it stays put
    const dip = x > h.at ? exp(-(x - h.at) * 14) : 0;
    return [h.who * apart + h.side * (W < H ? (h.side === -h.who ? 200 : 260) : (h.side === -h.who ? 285 : 350)), -LIP + 250 * (1 - h.lands) * (1 - h.lands) - 110 * sin(h.lands * PI) + 10 * dip - h.off * 300];
  };
  const first = x < 2.0 ? 1 : -1;                         // whoever was just shoved is behind
  for (const who of [first, -first]) {
    const p = poses[who], n = who > 0 ? 'Lumi' : 'Lux';
    if (p.up > 0) {
    ctx.save(); ctx.translate(who * (apart - near) + p.aside, 1168 - p.up); ctx.rotate(p.tilt); ctx.scale(1 + p.squash, 1 - p.squash);
    // her halo trails half a beat behind
    const back = pose(x - .05, who); ctx.save(); ctx.translate((back.aside - p.aside) * .7, (p.up - back.up) * .35); ctx.rotate((back.tilt - p.tilt) * .8);
    art(ctx, images, 'halo' + n, -267, 60 - 1168, 540, 140); ctx.restore();
    art(ctx, images, who > 0 ? 'lumi' : 'lux', -627, 130 - 1168, 1254, 1038);
    ctx.restore();
    }
    for (const h of held) if (h.who === who && h.off < .15) {
      const [hx, hy] = spot(h); reach(ctx, who, h.side, place(who, 627 + h.side * 235, 1085), [hx, hy - 66], ease((p.up - 870) / 280));
    }
    if (x > 1.12) {                                      // laughing and fuming
      const [mx, my] = place(who, who > 0 ? 1105 : 150, 330), beat = 1 + .16 * sin(x * 26);
      ctx.save(); ctx.translate(mx, my); ctx.scale(beat, beat); ctx.globalAlpha = ease((x - 1.12) / .12); ctx.lineCap = 'round';
      for (const [c, w] of [['#fff', 34], [who > 0 ? '#3fd9cc' : '#e8294f', 17]]) {
        ctx.strokeStyle = c; ctx.lineWidth = w; ctx.beginPath();
        if (who > 0) for (const a of [-.9, -.35, .2]) { ctx.moveTo(cos(a) * 42, sin(a) * 42); ctx.lineTo(cos(a) * 88, sin(a) * 88); }
        else for (let i = 0; i < 4; i++) { const a = i * PI / 2 + PI / 4; ctx.moveTo(cos(a - .55) * 66, sin(a - .55) * 66); ctx.quadraticCurveTo(cos(a) * 14, sin(a) * 14, cos(a + .55) * 66, sin(a + .55) * 66); }
        ctx.stroke();
      }
      ctx.restore();
    }
  }
  // a push: the arm shoots out, stays on the cheek, comes back
  for (const who of [-1, 1]) {
    const out = { [who]: held.find((h) => h.who === who && h.side === -who)?.off || 0 };
    if (out[who] < .15) continue;
    const from = place(who, 627 - who * 235, 1050), cheek = place(-who, 627 + who * 215, who > 0 ? 850 : 700);
    from[1] = min(from[1], -LIP - 40); cheek[1] = min(cheek[1], -LIP - 170);
    const o = out[who]; arm(ctx, images, who, from, [from[0] + (cheek[0] - from[0]) * o, from[1] + (cheek[1] - from[1]) * o], .92);
  }
  rim(ctx, x, half);
  for (const [at, by] of SHOVES) { const [bx, by_] = place(-by, 627 + by * 230, 760); burst(ctx, bx, by_, 300, x - at, '#fff6c9'); }
  // hands over the edge of your screen
  for (const h of held) {
    if (h.off >= .15) continue;                           // that hand is in her sister's face
    const [hx, hy] = spot(h), dip = 1 + .14 * (x > h.at ? exp(-(x - h.at) * 14) : 0), pull = 1 + .04 * poses[h.who].strain * sin(x * 70 + h.side);
    ctx.save(); ctx.translate(hx, hy); ctx.scale(dip * 1.12, 1.12 * pull / dip); grip(ctx, h.side); ctx.restore();
    burst(ctx, hx, -LIP - 30, 230, x - h.at, h.who > 0 ? '#bffff8' : '#ffc2d0');
  }
  ctx.restore();
}

// ── the glass ──
const SPOKES = 15, RINGS = [0, .07, .17, .31, .5, .74, 1.12];
let mesh = null;
function glass(W, H) {
  if (mesh && mesh.W === W && mesh.H === H) return mesh;
  const cx = W * .5, cy = H * .53, far = hypot(W, H) * .56;
  const at = (r, s) => { s %= SPOKES; if (!r) return [cx, cy]; const n = r * 31 + s, a = (s + .5 * noise(s) + .34 * (noise(n) - .5)) / SPOKES * 2 * PI, d = far * RINGS[r] * (r === RINGS.length - 1 ? 1.1 : .84 + .34 * noise(n + 7)); return [cx + cos(a) * d, cy + sin(a) * d]; };
  const pieces = [];
  for (let r = 0; r < RINGS.length - 1; r++) for (let s = 0; s < SPOKES; s++) {
    const p = r ? [at(r, s), at(r + 1, s), at(r + 1, s + 1), at(r, s + 1)] : [at(0, 0), at(1, s), at(1, s + 1)];
    const xs = p.map((q) => q[0]), ys = p.map((q) => q[1]), x0 = max(0, Math.floor(min(...xs)) - 1), y0 = max(0, Math.floor(min(...ys)) - 1), x1 = min(W, Math.ceil(max(...xs)) + 1), y1 = min(H, Math.ceil(max(...ys)) + 1);
    if (x1 - x0 < 2 || y1 - y0 < 2) continue;
    pieces.push({ p, x0, y0, w: x1 - x0, h: y1 - y0, mx: (x0 + x1) / 2, my: (y0 + y1) / 2, r, n: r * 40 + s,
      cut: p.some((q) => q[0] < 0 || q[1] < 0 || q[0] > W || q[1] > H) });      // reaches past the screen: no outline out there
  }
  return mesh = { W, H, cx, cy, far, at, pieces };
}

/** Cracks running out from where they hit, in three jerks. */
export function cracks(ctx, x, W, H) {
  if (x < SLAM_S + .06) return;
  const g = glass(W, H), t = x - SLAM_S - .06, reach = .2 * ease(t / .05) + .36 * ease((t - .15) / .06) + .7 * ease((t - .32) / .08);
  const unit = max(1, min(W, H) / 900);
  ctx.save(); ctx.beginPath(); ctx.arc(g.cx, g.cy, g.far * reach, 0, 2 * PI); ctx.clip();
  const trace = () => {
    ctx.beginPath();
    for (let s = 0; s < SPOKES; s++) for (let r = 0; r < RINGS.length - 1; r++) {
      const a = g.at(r, s), b = g.at(r + 1, s); ctx.moveTo(a[0], a[1]); ctx.lineTo((a[0] + b[0]) / 2 + (noise(r * 9 + s) - .5) * 9 * unit, (a[1] + b[1]) / 2 + (noise(r * 5 + s) - .5) * 9 * unit); ctx.lineTo(b[0], b[1]);
      if (r) { const c = g.at(r, s + 1); ctx.moveTo(a[0], a[1]); ctx.lineTo(c[0], c[1]); }
    }
  };
  for (const [c, w, o] of [['#0a1636b0', 7, 2.5], ['#bff4ff', 3.4, 0], ['#ffffff', 1.5, -.8]]) { ctx.save(); ctx.translate(o * unit, o * unit); trace(); ctx.strokeStyle = c; ctx.lineWidth = w * unit; ctx.stroke(); ctx.restore(); }
  for (const p of g.pieces) if (noise(p.n + 3) > .72) { ctx.beginPath(); p.p.forEach((q, i) => i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1])); ctx.closePath(); ctx.fillStyle = '#ffffff24'; ctx.fill(); }
  ctx.restore();
}

/** The last picture (`shot`) in pieces, falling off a see-through canvas. */
export function shards(ctx, shot, x, W, H) {
  const g = glass(W, H), t = max(0, x - SHATTER_S), unit = max(1, min(W, H) / 900);
  ctx.clearRect(0, 0, W, H);
  for (let i = g.pieces.length - 1; i >= 0; i--) {
    const q = g.pieces[i], a = max(0, t - .035 * q.r - .05 * noise(q.n)), away = hypot(q.mx - g.cx, q.my - g.cy) || 1;
    const vx = (q.mx - g.cx) / away * W * (.1 + .22 * noise(q.n + 1)), vy = (q.my - g.cy) / away * H * .2 - H * (.1 + .35 * noise(q.n + 2));
    const x1 = q.mx + vx * a, y1 = q.my + vy * a + H * 6.2 * a * a, big = 1 + a * (.2 + .5 * noise(q.n + 4));
    if (y1 - q.h * big > H * 1.25) continue;
    ctx.save(); ctx.translate(x1, y1); ctx.rotate((noise(q.n + 5) - .5) * 5 * a); ctx.scale(big * max(.12, cos(a * 5 * noise(q.n + 6))), big); ctx.translate(-q.mx, -q.my);
    ctx.beginPath(); q.p.forEach((p, j) => j ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])); ctx.closePath();
    ctx.save(); ctx.clip(); ctx.drawImage(shot, q.x0, q.y0, q.w, q.h, q.x0, q.y0, q.w, q.h); ctx.restore();
    ctx.strokeStyle = '#d9fbffcc'; ctx.lineWidth = 2 * unit; if (!q.cut) ctx.stroke(); ctx.restore();
  }
}
