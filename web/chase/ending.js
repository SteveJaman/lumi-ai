// How the wake-up screen ends. `x` is seconds since Lumi was up (or you pressed Skip): both drop off the
// bottom, their hands slap onto the screen's edge, they pull themselves up and squeeze against your screen
// together, three big heaves and three more with their faces on the glass. It cracks with every push, breaks,
// and they pop out in front of the app and tumble off the bottom.
// Lux's tablet comes too: Lumi throws it up to grab the edge, both hold on to it, and it falls with them.
// Nothing here is random: the same x always draws the same picture.
import { face, mood } from './face.js';

export const SLAM_S = 2.92, SHATTER_S = 3.7, END_S = 4.6;
const DROP_S = .5;

// Where each part is on climb.webp: x, y, width, height. A bust is 1254 units wide and starts 130 down.
const ART = {
  lux: [0, 0, 900, 745], lumi: [950, 0, 900, 745], haloLux: [0, 760, 388, 100], haloLumi: [400, 760, 388, 100],
  hand: [0, 880, 157, 172], cuffLux: [200, 880, 158, 103], cuffLumi: [500, 880, 208, 162],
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
const HEAVES = [1.76, 2.14, 2.52];                                       // when both push at once, cheek to cheek
export const PUSHES = [SLAM_S + .06, SLAM_S + .32, SLAM_S + .56];        // when they push with their faces on the glass

/** One sister at x: how far up she is (units of her picture showing), moved aside, tilted, squashed, and how near to you. */
function pose(x, who) {
  const late = who > 0 ? 0 : .1;
  let up = 865 * spring((x - .86 - late) / .95) + 300 * ease((x - 1.32 - late) / .34) + 40 * ease((x - 2.3) / .5);
  let aside = 0, tilt = who * .03 * sin(x * 9 + who) * (1 - ease((x - 1.6) / .2)), squash = .05 * bump(x, 1.5 + late, .16, .2), near = 1;
  HEAVES.forEach((at, i) => {
    // breathe in and sink a little, then push up and forward against each other and the screen; each time a bit closer
    const sink = bump(x, at - .1, .12, .1), push = bump(x, at + .06, .13, .24), stays = ease((x - at) / .12);
    up += 6 * push - 85 * sink; squash += .07 * sink - .035 * push;
    aside -= who * (34 * push + 13 * stays); tilt -= who * (.045 * push + (i ? 0 : .025) * stays); near += .035 * push + .03 * stays;
  });
  const strain = ease((x - 1.7) / .2) * (.4 + .6 * ease((x - 2.4) / .3));
  aside += strain * 7 * sin(x * 74 + who); tilt += strain * .009 * sin(x * 61);
  return { up, aside, tilt, squash, near, strain };
}

export function shake(x) {
  let s = 0;
  for (const [at] of SLAPS) if (x > at) s += 5 * exp(-(x - at) * 16);
  for (const at of HEAVES) if (x > at) s += 8 * exp(-(x - at) * 13);
  for (const at of [...PUSHES, SHATTER_S]) if (x > at) s += 20 * exp(-(x - at) * 10);
  return [s * sin(x * 91), s * cos(x * 77)];
}

function art(ctx, images, name, x, y, w, h) { const a = ART[name]; ctx.drawImage(images.climb, a[0], a[1], a[2], a[3], x, y, w, h); }

/** Lux's tablet, back to you like in Lumi's arms on lumi.webp (no picture shows it without hands on it), (0, 0) its middle, 250 x 320. */
export function tablet(ctx) {
  const box = (i, r) => { const w = 125 - i, h = 160 - i; ctx.beginPath(); ctx.moveTo(r - w, -h); for (const [ax, ay, bx, by] of [[w, -h, w, h], [w, h, -w, h], [-w, h, -w, -h], [-w, -h, w, -h]]) ctx.arcTo(ax, ay, bx, by, r); ctx.closePath(); };
  const paint = (list, fill) => { ctx.beginPath(); list.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)); ctx.closePath(); ctx.fillStyle = fill; ctx.fill(); };
  const dot = (r, fill, x = -78, y = -112) => { ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * PI); ctx.fillStyle = fill; ctx.fill(); };
  const red = ctx.createLinearGradient(-125, -160, 125, 160); red.addColorStop(0, '#e9635f'); red.addColorStop(.35, '#cf3b43'); red.addColorStop(1, '#a3262f');
  const back = ctx.createLinearGradient(-90, -160, 90, 160); back.addColorStop(0, '#3b3b40'); back.addColorStop(1, '#212125');
  box(0, 34); ctx.fillStyle = '#1b0e15'; ctx.fill();
  box(6, 29); ctx.fillStyle = red; ctx.fill();
  box(19, 19); ctx.fillStyle = '#1b0e15'; ctx.fill();
  box(22, 17); ctx.fillStyle = back; ctx.fill();
  dot(15, '#0c0c10'); dot(9, '#2a2a33'); dot(4, '#c9c9d6', -82, -116);
  const top = [16, -62], left = [-30, -8], right = [30, 10], low = [-16, 66], mid = [2, 2];      // the gem's facets
  paint([top, left, low, right], '#f07a86');
  paint([top, left, mid], '#f7b3b8'); paint([top, mid, right], '#c92b3f'); paint([left, mid, low], '#dc3f50'); paint([mid, right, low], '#8f1527');
}

/** Where the tablet is while they climb: thrown up from where Lumi fell, it lands on the edge between them and gets shoved. */
export function tossed(x) {
  const p = (x - .8) / .5;
  if (p <= 0) return null;
  if (p < 1) return { x: 250 * (1 - p), y: 260 - 385 * p - 900 * p * (1 - p) * 1.35, tilt: -.5 - 5.72 * (1 - p) + .44 * p, squash: 0 };
  let tilt = -.06 + .16 * exp(-(x - 1.3) * 9) * cos((x - 1.3) * 26), lift = 0;
  HEAVES.forEach((at, i) => { const push = bump(x, at + .06, .13, .24); tilt += (i % 2 ? -1 : 1) * .1 * push; lift += 26 * push; });
  return { x: 0, y: -125 - lift, tilt: tilt + .012 * sin(x * 67) * ease((x - 1.7) / .2), squash: .09 * exp(-(x - 1.3) * 16) };
}

/** One sister pressed against the glass, (0, 0) at the bottom middle of her picture, in its units: the same bust that climbed,
    then (`palms`) both hands flat on the screen. `look` is her face, or nothing for her own painted wide eyes (impact.webp). */
export function pressed(ctx, images, who, look, x, palms = false) {
  const lux = who < 0, [px, w, h] = lux ? [0, 269, 341] : [350, 275, 350];
  if (!palms) {
  art(ctx, images, lux ? 'haloLux' : 'haloLumi', -267, 60 - 1168 - (look ? 0 : 14), 540, 140);
  if (look) { art(ctx, images, lux ? 'lux' : 'lumi', -627, 130 - 1168, 1254, 1038); ctx.save(); ctx.translate(lux ? 7 : 10, 668 - 1168); face(ctx, who, ...look); ctx.restore(); }
  else ctx.drawImage(images.impact, lux ? 0 : 950, 0, 900, 745, -627, 130 - 1168, 1254, 1038);
  } else for (const side of [-1, 1]) {
    ctx.save(); ctx.translate(side * 372, -28); ctx.rotate(side * (.1 + .012 * sin(x * 67 + side))); ctx.scale(lux ? side : -side, 1);      // Lux's is painted as her right-hand one, Lumi's as her left
    ctx.drawImage(images.impact, px, 750, w, h, -w * .72, -h * 1.44, w * 1.44, h * 1.44); ctx.restore();
  }
}

function burst(ctx, x, y, size, age, color) {
  if (age < 0 || age > .26) return;
  const p = age / .26;
  ctx.save(); ctx.translate(x, y); ctx.globalAlpha *= 1 - p * p; ctx.strokeStyle = color; ctx.lineCap = 'round'; ctx.lineWidth = size * .09 * (1 - p * .7);
  ctx.beginPath();
  for (let i = 0; i < 9; i++) { const a = i / 9 * 2 * PI + .3, r = size * (.45 + p * .6), l = size * (.25 + .2 * noise(i)) * (1 - p); ctx.moveTo(cos(a) * r, sin(a) * r); ctx.lineTo(cos(a) * (r + l), sin(a) * (r + l)); }
  ctx.stroke(); ctx.restore();
}

/** Three drops flying off her head with a heave. */
function sweat(ctx, [x, y], who, age) {
  if (age < 0 || age > .32) return;
  const p = age / .32;
  ctx.save(); ctx.globalAlpha *= 1 - p * p; ctx.fillStyle = '#c9f6ff'; ctx.strokeStyle = '#3f86c4'; ctx.lineWidth = 5;
  for (let i = 0; i < 3; i++) {
    const a = -PI / 2 + who * (.35 + .5 * i), r = 60 + 190 * p;
    ctx.save(); ctx.translate(x + cos(a) * r, y + sin(a) * r + 90 * p * p); ctx.rotate(a + PI / 2); ctx.scale(1.25 - .2 * i, 1.25 - .2 * i);
    ctx.beginPath(); ctx.moveTo(0, 34); ctx.quadraticCurveTo(-24, -4, 0, -20); ctx.quadraticCurveTo(24, -4, 0, 34); ctx.closePath(); ctx.fill(); ctx.stroke(); ctx.restore();
  }
  ctx.restore();
}

const LIP = 88;                       // the screen's edge they hold on to, in units of their pictures

/** The bottom edge of the screen: a glass rim that comes into view as they fall past it. */
function rim(ctx, x, half) {
  const y = -LIP * ease((x - .4) / .16);
  const g = ctx.createLinearGradient(0, y, 0, 0);
  g.addColorStop(0, '#2c4f8f'); g.addColorStop(.3, '#12245a'); g.addColorStop(1, '#070f2c');
  ctx.fillStyle = g; ctx.fillRect(-half, y, 2 * half, LIP + 60);
  ctx.fillStyle = '#9ff3ff'; ctx.fillRect(-half, y - 3, 2 * half, 8);
  ctx.fillStyle = '#ffffff30'; ctx.fillRect(-half, y + 14, 2 * half, 7);
}

const CLOTH = { '-1': ['#43363f', '#2b222b', '#1b141c', '#160812'], 1: ['#fbf9ff', '#e9e5f6', '#c3bfe2', '#243060'] };   // light, middle, dark, line

/** Her arm, reaching from under her jacket to the hand on the edge. It is drawn behind her, so at rest her own painted
    sleeve and hair cover it and it only shows when she stretches; the rim hides it while her shoulders are still below. */
function reach(ctx, images, who, side, shoulder, wrist, lift) {
  if (lift < .02) return;
  const lux = who < 0, c = CLOTH[who], [w, h] = lux ? [138, 90] : [146, 114], wy = wrist[1] + 200 * (1 - lift);
  const dx = wrist[0] - shoulder[0], dy = wy - shoulder[1], far = max(1, hypot(dx, dy)), a = Math.atan2(dy, dx), under = dx < 0 ? -1 : 1;
  ctx.save(); ctx.translate(wrist[0], wy); ctx.rotate(a); ctx.lineJoin = 'round';                                   // x runs along the arm, 0 is the wrist
  const end = -h + 16, back = min(-far, end - 40), mid = (end + back) / 2;
  ctx.beginPath(); ctx.moveTo(back, -78 * under); ctx.quadraticCurveTo(mid, -92 * under, end, -60 * under); ctx.lineTo(end, 60 * under); ctx.quadraticCurveTo(mid, 84 * under, back, 88 * under); ctx.closePath();
  const g = ctx.createLinearGradient(0, -85 * under, 0, 85 * under); g.addColorStop(0, c[0]); g.addColorStop(.45, c[1]); g.addColorStop(1, c[2]);
  ctx.fillStyle = g; ctx.fill(); ctx.strokeStyle = c[3]; ctx.lineWidth = 6; ctx.stroke();
  ctx.save(); ctx.clip(); ctx.fillStyle = c[2]; ctx.globalAlpha = .7;                                               // cloth gathers above the cuff
  for (const [y, l] of [[-34, 70], [4, 96], [38, 60]]) { ctx.beginPath(); ctx.moveTo(end, (y - 11) * under); ctx.quadraticCurveTo(end - l * .5, (y - 4) * under, end - l, (y - 12) * under); ctx.quadraticCurveTo(end - l * .4, (y + 8) * under, end, (y + 11) * under); ctx.closePath(); ctx.fill(); }
  ctx.restore();
  ctx.rotate(-PI / 2); ctx.scale(-side, 1); art(ctx, images, lux ? 'cuffLux' : 'cuffLumi', -w / 2 + (lux ? 0 : -6), -h, w, h);
  ctx.restore();
}

/** Which hands hold the edge at x, and how firmly each has landed (0 to 1). They hold on the whole time. */
export function hands(x) {
  return SLAPS.filter(([at]) => x > at - .1).map(([at, who, side]) => ({ at, who, side, lands: ease((x - at + .1) / .1) }));
}

/** Everything from the hands on the edge to the last heave. */
export function climb(ctx, images, x, W, H) {
  if (x < .4 || x > SLAM_S) return;              // from there on they are on the glass (scene.js)
  const k = min(W / (W < H ? 1290 : 1800), H / 1230), apart = W < H ? 330 : 440;
  const poses = { '-1': pose(x, -1), 1: pose(x, 1) };
  if (W < H) for (const p of Object.values(poses)) { p.aside *= .1; p.near = 1 + (p.near - 1) * .35; }      // no room to lean in: they are side by side already
  const near = 25 * ease((x - 2.4) / .4);
  ctx.save(); ctx.translate(W / 2, H); ctx.scale(k, k);
  const place = (who, px, py) => {                      // a point on her picture, on the screen
    const p = poses[who], c = cos(p.tilt), s = sin(p.tilt), ux = (px - 627) * (1 + p.squash) * p.near, uy = (py - 1168) * (1 - p.squash) * p.near;
    return [who * (apart - near) + p.aside + ux * c - uy * s, 1168 - p.up + ux * s + uy * c];
  };
  const held = hands(x), half = W / k;
  const spot = (h) => {                                 // where a hand is: up and over the edge, then it stays put
    const dip = x > h.at ? exp(-(x - h.at) * 14) : 0;
    return [h.who * apart + h.side * (W < H ? (h.side === -h.who ? 200 : 260) : (h.side === -h.who ? 285 : 350)), -LIP + 250 * (1 - h.lands) * (1 - h.lands) - 110 * sin(h.lands * PI) + 10 * dip];
  };
  for (const who of [-1, 1]) {
    const p = poses[who], n = who > 0 ? 'Lumi' : 'Lux';
    for (const h of held) if (h.who === who) {
      const [hx, hy] = spot(h); reach(ctx, images, who, h.side, place(who, 627 + h.side * 205, 1030), [hx - h.side * 34, hy - 44], ease((p.up - 900) / 200));
    }
    if (p.up > 0) {
    ctx.save(); ctx.translate(who * (apart - near) + p.aside, 1168 - p.up); ctx.rotate(p.tilt); ctx.scale((1 + p.squash) * p.near, (1 - p.squash) * p.near);
    // her halo trails half a beat behind
    const back = pose(x - .05, who); ctx.save(); ctx.translate((back.aside - p.aside) * .7, (p.up - back.up) * .35); ctx.rotate((back.tilt - p.tilt) * .8);
    art(ctx, images, 'halo' + n, -267, 60 - 1168, 540, 140); ctx.restore();
    art(ctx, images, who > 0 ? 'lumi' : 'lux', -627, 130 - 1168, 1254, 1038);
    ctx.translate(who > 0 ? 10 : 7, 668 - 1168); face(ctx, who, ...mood(x, who, HEAVES));
    ctx.restore();
    }
  }
  rim(ctx, x, half);
  for (const at of HEAVES) for (const who of [-1, 1]) sweat(ctx, place(who, 627 + who * 330, 330), who, x - at);
  const it = tossed(x);
  if (it) { ctx.save(); ctx.translate(it.x, it.y); ctx.rotate(it.tilt); ctx.scale(1 + it.squash, 1 - it.squash); tablet(ctx); ctx.restore(); }
  // hands over the edge of your screen
  for (const h of held) {
    const [hx, hy] = spot(h), dip = 1 + .14 * (x > h.at ? exp(-(x - h.at) * 14) : 0), pull = 1 + .04 * poses[h.who].strain * sin(x * 70 + h.side);
    ctx.save(); ctx.translate(hx, hy); ctx.scale(-h.side * dip, pull / dip); art(ctx, images, 'hand', -80, -74, 157, 172); ctx.restore();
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

/** Cracks running out from where they press: hairlines while they heave, then further with every push. */
export function cracks(ctx, x, W, H) {
  const early = H > W * 1.6 ? 0 : .06 * ease((x - HEAVES[1] - .04) / .06) + .06 * ease((x - HEAVES[2] - .04) / .06);     // on a tall screen they are still below it
  const reach = early + [.16, .34, .7].reduce((r, far, i) => r + far * ease((x - PUSHES[i]) / .06), 0);
  if (!reach) return;
  const g = glass(W, H);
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

/** The last picture (`shot`) in pieces, falling off a see-through canvas. Without a picture: the outer pieces as clear glass,
    flying past in front of whoever comes through. */
export function shards(ctx, shot, x, W, H) {
  const g = glass(W, H), t = max(0, x - SHATTER_S), unit = max(1, min(W, H) / 900);
  if (shot) ctx.clearRect(0, 0, W, H);
  for (let i = g.pieces.length - 1; i >= 0; i--) {
    const q = g.pieces[i]; if (!shot && (q.r < 2 || noise(q.n + 9) > .62)) continue;
    const a = max(0, t - .035 * q.r - .05 * noise(q.n)), away = hypot(q.mx - g.cx, q.my - g.cy) || 1;
    const vx = (q.mx - g.cx) / away * W * (.1 + .22 * noise(q.n + 1)), vy = (q.my - g.cy) / away * H * .2 - H * (.1 + .35 * noise(q.n + 2));
    const x1 = q.mx + vx * a, y1 = q.my + vy * a + H * 6.2 * a * a, big = 1 + a * (.2 + .5 * noise(q.n + 4));
    if (y1 - q.h * big > H * 1.25) continue;
    ctx.save(); ctx.translate(x1, y1); ctx.rotate((noise(q.n + 5) - .5) * 5 * a); ctx.scale(big * max(.12, cos(a * 5 * noise(q.n + 6))), big); ctx.translate(-q.mx, -q.my);
    ctx.beginPath(); q.p.forEach((p, j) => j ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])); ctx.closePath();
    if (!shot) { ctx.fillStyle = noise(q.n + 8) > .5 ? '#e6fbff4d' : '#a9e6ff38'; ctx.fill(); ctx.strokeStyle = '#ffffffe0'; ctx.lineWidth = 3 * unit; ctx.stroke(); ctx.restore(); continue; }
    ctx.save(); ctx.clip(); ctx.drawImage(shot, q.x0, q.y0, q.w, q.h, q.x0, q.y0, q.w, q.h); ctx.restore();
    ctx.strokeStyle = '#d9fbffcc'; ctx.lineWidth = 2 * unit; if (!q.cut) ctx.stroke(); ctx.restore();
  }
}
