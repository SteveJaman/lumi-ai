// Lumi's and Lux's faces for the end of the wake-up screen, drawn on their blank pictures as chibi comedy: big slanted
// eyes under a heavy lid, thin brows right on top of them, a dot of a nose, a simple mouth, soft blush.
// Moods: 'shout' (furious), 'rage' (blank white eyes, bared teeth), 'ouch' (knocked), 'shock' (it cracked).
// (0, 0) is halfway between the eyes; units are those of the climbing pictures. who: Lumi 1, Lux -1.
const { sin, PI } = Math;
const LOOK = {
  1: { line: '#232452', brow: '#3b4680', iris: [['#0d5f8a', '#3fe0dc', '#06304d'], ['#0d5f8a', '#3fe0dc', '#06304d']] },
  '-1': { line: '#380a1e', brow: '#8d1236', iris: [['#8c0c33', '#ff4f68', '#40041a'], ['#a45c06', '#ffd640', '#4f2b00']] },
};
const APART = 124;

function path(ctx, d) { ctx.beginPath(); for (const [k, ...p] of d) ctx[k === 'M' ? 'moveTo' : k === 'L' ? 'lineTo' : k === 'Q' ? 'quadraticCurveTo' : 'bezierCurveTo'](...p); }
function shape(ctx, d, fill, line, width) { path(ctx, d); ctx.closePath(); if (fill) { ctx.fillStyle = fill; ctx.fill(); } if (width) { ctx.strokeStyle = line; ctx.lineWidth = width; ctx.stroke(); } }
function stroke(ctx, d, line, width) { path(ctx, d); ctx.strokeStyle = line; ctx.lineWidth = width; ctx.stroke(); }

/** One eye, outer corner towards +x. `flip` is -1 for the one on the left, so the light still falls from one side. */
function eye(ctx, look, iris, mood, flip) {
  const { line, brow } = look;
  if (mood === 'ouch') { stroke(ctx, [['M', 62, -44], ['L', -48, 4], ['L', 62, 46]], line, 15); return; }
  if (mood === 'shock') {
    ctx.beginPath(); ctx.ellipse(0, 0, 66, 72, 0, 0, 2 * PI); ctx.fillStyle = '#fff'; ctx.fill(); ctx.strokeStyle = line; ctx.lineWidth = 10; ctx.stroke();
    ctx.beginPath(); ctx.ellipse(-4, 2, 15, 18, 0, 0, 2 * PI); ctx.fillStyle = iris[0]; ctx.fill();
    ctx.beginPath(); ctx.arc(-4 - 5 * flip, -4, 5, 0, 2 * PI); ctx.fillStyle = '#fff'; ctx.fill();
    shape(ctx, [['M', -44, -112], ['Q', 10, -134, 60, -108], ['Q', 8, -122, -44, -112]], brow, brow, 5); return;
  }
  if (mood === 'rage') {
    shape(ctx, [['M', -74, -2], ['L', 80, -66], ['C', 104, -8, 70, 46, 24, 50], ['Q', -34, 52, -74, -2]], '#fff', line, 11);
    shape(ctx, [['M', -86, 0], ['L', 94, -80], ['L', 92, -56], ['L', -76, 14]], line, line, 4);
    shape(ctx, [['M', -78, -34], ['Q', -6, -66, 78, -122], ['Q', 4, -48, -72, -16]], brow, brow, 4);
    stroke(ctx, [['M', -20, 70], ['L', 44, 68]], line, 4.5); return;
  }
  const white = [['M', -66, 6], ['Q', 0, -34, 72, -58], ['C', 90, -8, 78, 46, 38, 66], ['Q', 2, 80, -34, 60], ['Q', -64, 42, -66, 6]];
  ctx.save(); path(ctx, white); ctx.closePath(); ctx.fillStyle = '#fff'; ctx.fill(); ctx.clip();
  const g = ctx.createLinearGradient(0, -34, 0, 64); g.addColorStop(0, iris[0]); g.addColorStop(.42, iris[0]); g.addColorStop(.62, iris[1]); g.addColorStop(1, iris[1]);
  ctx.beginPath(); ctx.ellipse(-2, 16, 42, 53, 0, 0, 2 * PI); ctx.fillStyle = g; ctx.fill(); ctx.strokeStyle = line; ctx.lineWidth = 7; ctx.stroke();
  ctx.beginPath(); ctx.ellipse(-2, 14, 17, 26, 0, 0, 2 * PI); ctx.fillStyle = iris[2]; ctx.fill();
  shape(ctx, [['M', -80, 8], ['Q', 0, -36, 84, -70], ['L', 90, -40], ['Q', 4, -10, -74, 26]], '#4a3a7a3a');          // the lid's shadow
  ctx.beginPath(); ctx.ellipse(-2 - 17 * flip, -6, 12, 15, 0, 0, 2 * PI); ctx.fillStyle = '#fff'; ctx.fill();
  ctx.beginPath(); ctx.arc(-2 + 15 * flip, 42, 6, 0, 2 * PI); ctx.fillStyle = '#ffffffc8'; ctx.fill();
  ctx.restore();
  shape(ctx, [['M', -80, 12], ['Q', -4, -44, 78, -70], ['L', 106, -84], ['Q', 98, -62, 88, -50], ['L', 104, -46], ['Q', 92, -32, 80, -30], ['Q', 78, -38, 72, -46], ['Q', 0, -20, -72, 16]], line, line, 4);
  stroke(ctx, [['M', 80, 14], ['Q', 72, 48, 40, 66], ['Q', 22, 74, 4, 73]], line, 5.5);
  shape(ctx, [['M', -76, -26], ['Q', -8, -64, 76, -116], ['Q', 2, -48, -70, -10]], brow, brow, 3);
}

function mouth(ctx, look, mood, open) {
  const { line } = look;
  if (mood === 'ouch') { stroke(ctx, [['M', -46, 6], ['Q', -30, -18, -14, 4], ['Q', 0, 20, 14, 2], ['Q', 30, -18, 46, 6]], line, 9); return; }
  if (mood === 'rage') {
    const teeth = [['M', -74, -12], ['Q', 0, -44, 74, -12], ['C', 92, 12, 84, 46, 60, 42], ['Q', 0, 18, -60, 42], ['C', -84, 46, -92, 12, -74, -12]];
    shape(ctx, teeth, '#fff'); ctx.save(); path(ctx, teeth); ctx.closePath(); ctx.clip();
    stroke(ctx, [['M', -90, 16], ['L', -56, 6], ['L', -44, 14], ['L', -20, 0], ['L', -6, 8], ['L', 20, -2], ['L', 34, 9], ['L', 58, 6], ['L', 92, 18]], line, 5.5);
    for (const t of [-48, -16, 16, 48]) stroke(ctx, [['M', t, -44], ['L', t * 1.04, 48]], line, 4);
    ctx.restore(); shape(ctx, teeth, null, line, 9); return;
  }
  const h = open, m = mood === 'shock'
    ? [['M', -40, -30], ['Q', 0, -48, 40, -30], ['Q', 62, 10, 44, 48 * h], ['Q', 22, 38 * h, 0, 50 * h], ['Q', -22, 38 * h, -44, 48 * h], ['Q', -62, 10, -40, -30]]
    : [['M', -46, -36], ['Q', 0, -56, 46, -36], ['C', 60, -10, 74, 34 * h, 58, 50 * h], ['Q', 0, 66 * h, -58, 50 * h], ['C', -74, 34 * h, -60, -10, -46, -36]];
  ctx.save(); path(ctx, m); ctx.closePath(); ctx.fillStyle = '#7d1d33'; ctx.fill(); ctx.clip();
  ctx.beginPath(); ctx.ellipse(0, 60 * h, 48, 36 * h, 0, 0, 2 * PI); ctx.fillStyle = '#ff8f98'; ctx.fill();
  if (mood !== 'shock') shape(ctx, [['M', -70, -60], ['L', 70, -60], ['L', 54, -22], ['L', 44, -2], ['L', 32, -25], ['L', -32, -25], ['L', -44, -2], ['L', -54, -22]], '#fff', line, 4);
  ctx.restore(); shape(ctx, m, null, line, 9);
}

export function face(ctx, who, mood, open = 1) {
  const look = LOOK[who];
  ctx.save(); ctx.lineJoin = ctx.lineCap = 'round';
  for (const side of [-1, 1]) {
    ctx.save(); ctx.translate(side * 168, 84); ctx.scale(1, .56);
    const b = ctx.createRadialGradient(0, 0, 6, 0, 0, 66); b.addColorStop(0, '#ff6f7cb0'); b.addColorStop(1, '#ff6f7c00'); ctx.fillStyle = b; ctx.fillRect(-70, -70, 140, 140); ctx.restore();
    ctx.save(); ctx.translate(side * APART, 0); ctx.scale(side, 1); eye(ctx, look, look.iris[side < 0 ? 0 : 1], mood, side); ctx.restore();
  }
  ctx.fillStyle = look.line; ctx.beginPath(); ctx.ellipse(0, 64, 3.6, 4.6, 0, 0, 2 * PI); ctx.fill();
  ctx.save(); ctx.translate(0, 134); mouth(ctx, look, mood, open); ctx.restore();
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
