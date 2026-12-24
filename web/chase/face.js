// Lumi's and Lux's faces for the end of the wake-up screen, drawn on their blank pictures: chibi comedy expressions with
// the eyes of their own art (tapered brown lashes, glossy irises lit from below, hairline brows, thin mouth lines).
// Moods: 'shout' (furious), 'rage' (blank white eyes, bared teeth), 'ouch' (knocked), 'shock' (it cracked).
// (0, 0) is halfway between the eyes; units are those of the climbing pictures. who: Lumi 1, Lux -1.
const { sin, PI } = Math;
const LASH = '#25080f', CORNER = '#5c1420', LINE = '#4a1019', LOWER = '#8a2230';
const LOOK = {                                          // iris: top, middle, light at the bottom, rim, pupil
  1: { brow: '#4d5384', iris: [['#0b5478', '#1fb4c4', '#8ffbec', '#0c4a63', '#06293a'], ['#0b5478', '#1fb4c4', '#8ffbec', '#0c4a63', '#06293a']] },
  '-1': { brow: '#5e1025', iris: [['#7d0d2b', '#e0244a', '#ff8d85', '#6d0c26', '#3a0414'], ['#8a4a08', '#eba81c', '#fff08c', '#74400a', '#3d2102']] },
};
const APART = 130;

function path(ctx, d) { ctx.beginPath(); for (const [k, ...p] of d) ctx[k === 'M' ? 'moveTo' : k === 'L' ? 'lineTo' : k === 'Q' ? 'quadraticCurveTo' : 'bezierCurveTo'](...p); }
function shape(ctx, d, fill, line, width) { path(ctx, d); ctx.closePath(); if (fill) { ctx.fillStyle = fill; ctx.fill(); } if (width) { ctx.strokeStyle = line; ctx.lineWidth = width; ctx.stroke(); } }
function stroke(ctx, d, line, width) { path(ctx, d); ctx.strokeStyle = line; ctx.lineWidth = width; ctx.stroke(); }

/** A glossy iris: dark under the lid, glowing at the bottom, a slim pupil with the light on top of it. */
function iris(ctx, c, x, y, rx, ry, flip, pupil = 1) {
  const oval = (ox, oy, w, h, fill, turn = 0) => { ctx.beginPath(); ctx.ellipse(ox, oy, w, h, turn, 0, 2 * PI); ctx.fillStyle = fill; ctx.fill(); };
  const g = ctx.createLinearGradient(0, y - ry, 0, y + ry);
  g.addColorStop(0, c[0]); g.addColorStop(.34, c[0]); g.addColorStop(.62, c[1]); g.addColorStop(1, c[2]);
  oval(x, y, rx, ry, c[3]); oval(x, y, rx - 2.6, ry - 2.6, g);
  const low = ctx.createRadialGradient(x, y + ry * .72, 2, x, y + ry * .72, rx * .8); low.addColorStop(0, c[2]); low.addColorStop(1, c[2] + '00');
  ctx.save(); ctx.beginPath(); ctx.ellipse(x, y, rx - 3, ry - 3, 0, 0, 2 * PI); ctx.clip(); oval(x, y + ry * .72, rx * .8, ry * .5, low); ctx.restore();
  oval(x, y - ry * .08, rx * .27 * pupil, ry * .36 * pupil, c[4]);
  oval(x - 3 * flip, y - ry * .36, rx * .2, ry * .15, '#fff');
  oval(x + rx * .8, y + ry * .42, rx * .22, ry * .09, '#fff', -.35);
}

/** The white of an eye with the lid's soft shadow, whatever `inside` draws in it, then the lashes. */
function ball(ctx, white, shade, inside) {
  ctx.save(); path(ctx, white); ctx.closePath(); ctx.fillStyle = '#fdfbfd'; ctx.fill(); ctx.clip(); inside?.();
  ctx.save(); ctx.globalAlpha = .34; shape(ctx, shade, '#6d5a92'); ctx.restore(); ctx.restore();
}
function lash(ctx, d) {
  const g = ctx.createLinearGradient(-90, 0, 120, 0); g.addColorStop(0, LASH); g.addColorStop(.62, LASH); g.addColorStop(1, CORNER);
  shape(ctx, d, g);
}
const brow = (ctx, look, d) => shape(ctx, d, look.brow, look.brow, 1.5);

/** One eye, outer corner towards +x. `flip` is -1 for the one on the left, so the light still falls from one side. */
function eye(ctx, look, c, mood, flip) {
  if (mood === 'ouch') {
    shape(ctx, [['M', 74, -52], ['Q', 8, -30, -52, 0], ['Q', -58, 4, -50, 8], ['Q', 12, 26, 70, 52], ['Q', 22, 18, -22, 4], ['Q', 22, -18, 74, -52]], LASH, LASH, 3.5);
    brow(ctx, look, [['M', -46, -46], ['Q', 14, -56, 72, -92], ['Q', 14, -64, -46, -46]]); return;
  }
  if (mood === 'shock') {
    ball(ctx, [['M', -62, -4], ['C', -58, -66, 58, -74, 74, -8], ['C', 74, 48, 34, 70, 4, 70], ['C', -34, 70, -62, 44, -62, -4]],
      [['M', -80, -80], ['L', 90, -80], ['L', 90, -8], ['Q', 10, -66, -80, -8]], () => iris(ctx, c, -2, 4, 25, 28, flip, .8));
    lash(ctx, [['M', -72, 8], ['C', -66, -78, 56, -92, 82, -26], ['L', 116, -44], ['L', 98, -18], ['L', 114, -12], ['Q', 92, 0, 80, 26], ['Q', 80, -14, 66, -34], ['C', 40, -72, -44, -68, -72, 8]]);
    shape(ctx, [['M', 24, 68], ['Q', 48, 62, 62, 46], ['L', 68, 58], ['L', 56, 57], ['L', 55, 70], ['L', 42, 65], ['Q', 34, 70, 24, 68]], LOWER);
    brow(ctx, look, [['M', -44, -112], ['Q', 12, -134, 62, -106], ['Q', 10, -126, -44, -112]]); return;
  }
  const rage = mood === 'rage';
  const white = rage ? [['M', -68, 8], ['Q', 0, -22, 82, -52], ['C', 92, -4, 66, 42, 22, 46], ['Q', -36, 48, -68, 8]]
    : [['M', -66, 12], ['Q', 0, -22, 82, -52], ['C', 94, -4, 72, 48, 38, 60], ['Q', 0, 70, -34, 60], ['Q', -62, 46, -66, 12]];
  ball(ctx, white, [['M', -90, -40], ['L', 100, -90], ['L', 92, -26], ['Q', 4, 6, -78, 34]], rage ? null : () => iris(ctx, c, -4, 14, 48, 54, flip));
  lash(ctx, [['M', -98, 26], ['Q', -34, -26, 48, -58], ['Q', 58, -72, 58, -86], ['Q', 72, -78, 74, -68], ['Q', 104, -80, 130, -104], ['Q', 122, -76, 104, -58],
    ['Q', 116, -58, 128, -64], ['Q', 114, -40, 96, -34], ['Q', 96, 2, 80, 30], ['Q', 86, -8, 76, -38], ['Q', 4, -8, -58, 14], ['Q', -78, 18, -98, 26]]);
  const low = rage ? 0 : 1;                                    // the lower lid: a thin red-brown line with a few lashes at the outer end
  shape(ctx, low ? [['M', -26, 63], ['Q', 14, 70, 42, 59], ['Q', 64, 48, 74, 30], ['L', 84, 38], ['L', 71, 42], ['L', 75, 54], ['L', 58, 53], ['L', 54, 66], ['L', 42, 63], ['Q', 14, 74, -26, 63]]
    : [['M', -60, 16], ['Q', -34, 48, 22, 45], ['Q', 58, 42, 76, 18], ['L', 84, 28], ['L', 70, 31], ['L', 70, 43], ['L', 54, 41], ['Q', 30, 51, 6, 50], ['Q', -44, 48, -60, 16]], LOWER);
  stroke(ctx, [['M', -52, -22], ['Q', 0, -50, 46, -70]], '#a8505a', 2.2);
  brow(ctx, look, [['M', -70, -34], ['Q', 8, -78, 86, -136], ['Q', 14, -72, -52, -30], ['Q', -72, -20, -84, -20], ['Q', -80, -30, -70, -34]]);
}

function mouth(ctx, mood, open) {
  if (mood === 'ouch') { stroke(ctx, [['M', -42, 6], ['Q', -28, -14, -14, 4], ['Q', 0, 18, 14, 2], ['Q', 28, -14, 42, 6]], LINE, 5.5); return; }
  if (mood === 'rage') {
    const teeth = [['M', -72, -12], ['Q', 0, -42, 72, -12], ['C', 88, 12, 80, 42, 58, 39], ['Q', 0, 17, -58, 39], ['C', -80, 42, -88, 12, -72, -12]];
    shape(ctx, teeth, '#fffdfb'); ctx.save(); path(ctx, teeth); ctx.closePath(); ctx.clip();
    stroke(ctx, [['M', -90, 16], ['L', -56, 6], ['L', -44, 13], ['L', -20, 0], ['L', -6, 7], ['L', 20, -2], ['L', 34, 8], ['L', 58, 6], ['L', 92, 18]], LINE, 3.4);
    for (const t of [-48, -16, 16, 48]) stroke(ctx, [['M', t, -44], ['L', t * 1.04, 48]], '#8d5560', 2.4);
    ctx.restore(); shape(ctx, teeth, null, LINE, 5.5); return;
  }
  const h = open, m = mood === 'shock'
    ? [['M', -30, -34], ['Q', 0, -52, 30, -34], ['C', 52, -8, 54, 50 * h, 26, 58 * h], ['Q', 0, 64 * h, -26, 58 * h], ['C', -54, 50 * h, -52, -8, -30, -34]]
    : [['M', -40, -38], ['Q', 0, -50, 40, -38], ['C', 54, -10, 68, 34 * h, 54, 50 * h], ['Q', 0, 62 * h, -54, 50 * h], ['C', -68, 34 * h, -54, -10, -40, -38]];
  const g = ctx.createLinearGradient(0, -46, 0, 20); g.addColorStop(0, '#8c2f40'); g.addColorStop(1, '#b84c58');
  ctx.save(); path(ctx, m); ctx.closePath(); ctx.fillStyle = g; ctx.fill(); ctx.clip();
  ctx.beginPath(); ctx.ellipse(0, 50 * h, 60, 48 * h, 0, 0, 2 * PI); ctx.fillStyle = '#f7919a'; ctx.fill();
  if (mood !== 'shock') for (const t of [-1, 1]) shape(ctx, [['M', t * 46, -44], ['L', t * 20, -48], ['Q', t * 28, -30, t * 32, -16], ['Q', t * 42, -28, t * 46, -44]], '#fff', LINE, 2);
  ctx.restore(); shape(ctx, m, null, LINE, 5);
}

export function face(ctx, who, mood, open = 1) {
  const look = LOOK[who];
  ctx.save(); ctx.lineJoin = ctx.lineCap = 'round';
  for (const side of [-1, 1]) {
    ctx.save(); ctx.translate(side * 160, 88); ctx.scale(1, .5);
    const b = ctx.createRadialGradient(0, 0, 4, 0, 0, 68); b.addColorStop(0, '#ff7f8c78'); b.addColorStop(1, '#ff7f8c00'); ctx.fillStyle = b; ctx.fillRect(-70, -70, 140, 140); ctx.restore();
    ctx.save(); ctx.translate(side * APART, 0); ctx.scale(side, 1); eye(ctx, look, look.iris[side < 0 ? 0 : 1], mood, side); ctx.restore();
  }
  ctx.fillStyle = LINE; ctx.beginPath(); ctx.ellipse(0, 68, 2, 3, 0, 0, 2 * PI); ctx.fill();
  ctx.save(); ctx.translate(0, who > 0 ? 126 : 134); if (who > 0) ctx.scale(.88, .84); mouth(ctx, mood, open); ctx.restore();
  ctx.restore();
}

/** Both faces on impact.webp, for a picture whose top left corner is at (x, y) and that is drawn `scale` times its size. */
export function glassFaces(ctx, x, y, scale, who = 0) {
  for (const [w, mood, px, py, tilt, big] of [[-1, 'shock', 508, 424, 0, .97], [1, 'shout', 1311, 442, -.075, .97]]) {
    if (who && who !== w) continue;
    ctx.save(); ctx.translate(x + px * scale, y + py * scale); ctx.rotate(tilt); ctx.scale(scale * big, scale * big); face(ctx, w, mood, 1.05); ctx.restore();
  }
}

/** How she looks at x seconds into the ending, and how wide her mouth is: always yelling, never still. */
export function mood(x, who, shoves) {
  for (const [at, by] of shoves) if (by !== who && at < 2.4 && x >= at - .02 && x < at + .2) return ['ouch', 1];
  if (x > 2.44) return ['rage', 1];
  return ['shout', .92 + .16 * sin(x * 34 + who)];
}
