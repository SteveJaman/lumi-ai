// Lumi's and Lux's squeezed-up faces for the end of the wake-up screen, drawn on their blank pictures in the finish of their
// own art (tapered brown lashes, hairline brows, thin mouth lines). Their wide eyes are painted: impact.webp.
// Moods: 'squeeze' (>w<), 'ouch' (the same eyes, wobbly mouth: gathering strength).
// (0, 0) is halfway between the eyes; units are those of the climbing pictures. who: Lumi 1, Lux -1.
const { sin, PI } = Math;
const LASH = '#25080f', LINE = '#4a1019', BROW = { 1: '#4d5384', '-1': '#5e1025' };
const APART = 130;

function path(ctx, d) { ctx.beginPath(); for (const [k, ...p] of d) ctx[k === 'M' ? 'moveTo' : k === 'L' ? 'lineTo' : k === 'Q' ? 'quadraticCurveTo' : 'bezierCurveTo'](...p); }
function shape(ctx, d, fill, line, width) { path(ctx, d); ctx.closePath(); if (fill) { ctx.fillStyle = fill; ctx.fill(); } if (width) { ctx.strokeStyle = line; ctx.lineWidth = width; ctx.stroke(); } }
function stroke(ctx, d, line, width) { path(ctx, d); ctx.strokeStyle = line; ctx.lineWidth = width; ctx.stroke(); }

/** One eye, outer corner towards +x. */
function eye(ctx, who) {
  shape(ctx, [['M', 84, -58], ['Q', 8, -34, -56, -2], ['Q', -64, 4, -55, 9], ['Q', 14, 28, 80, 58], ['Q', 26, 20, -22, 4], ['Q', 26, -20, 84, -58]], LASH, LASH, 1.5);
  shape(ctx, [['M', -40, -72], ['Q', 16, -78, 66, -58], ['Q', 14, -70, -40, -72]], BROW[who], BROW[who], 1.5);
}

function mouth(ctx, mood, open) {
  if (mood === 'ouch') { stroke(ctx, [['M', -42, 6], ['Q', -28, -14, -14, 4], ['Q', 0, 18, 14, 2], ['Q', 28, -14, 42, 6]], LINE, 5.5); return; }
  // a cat's w: two round scoops under the nose, the corners curling up
  const d = 15 * open;
  stroke(ctx, [['M', -43, -9], ['C', -41, d + 5, -5, d + 7, 0, -7], ['C', 5, d + 7, 41, d + 5, 43, -9]], LINE, 6);
}

export function face(ctx, who, mood, open = 1) {
  ctx.save(); ctx.lineJoin = ctx.lineCap = 'round';
  for (const side of [-1, 1]) {
    ctx.save(); ctx.translate(side * 160, 88); ctx.scale(1, .5);
    const b = ctx.createRadialGradient(0, 0, 4, 0, 0, 68); b.addColorStop(0, '#ff6f80b8'); b.addColorStop(1, '#ff7f8c00'); ctx.fillStyle = b; ctx.fillRect(-70, -70, 140, 140); ctx.restore();
    ctx.save(); ctx.translate(side * APART, 0); ctx.scale(side, 1); eye(ctx, who); ctx.restore();
  }
  ctx.fillStyle = LINE; ctx.beginPath(); ctx.ellipse(0, 68, 2, 3, 0, 0, 2 * PI); ctx.fill();
  ctx.save(); ctx.translate(0, who > 0 ? 126 : 134); if (who > 0) ctx.scale(.88, .84); mouth(ctx, mood, open); ctx.restore();
  ctx.restore();
}

/** How she looks at x seconds into the climb, and how deep her mouth is: squeezed up with the effort, never quite still. */
export function mood(x, who, heaves) {
  if (heaves.some((at) => x >= at - .16 && x < at - .01)) return ['ouch', 1];
  return ['squeeze', 1 + (x > 1.7 ? .3 : .14) * sin(x * (x > 1.7 ? 52 : 26) + who)];
}
