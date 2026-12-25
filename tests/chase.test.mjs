// The wake-up screen's chase (web/chase/scene.js) without a browser: node tests/chase.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const inline = (code) => 'data:text/javascript;base64,' + Buffer.from(code).toString('base64');
const read = (name) => readFileSync(new URL(`../web/chase/${name}`, import.meta.url), 'utf8');
const faces = inline(read('face.js'));
const ending = inline(read('ending.js').replace("'./face.js'", `'${faces}'`));
const { mood } = await import(faces);
const { END_S, SHATTER_S, SLAM_S, drop, hands, shake, shards, tossed } = await import(ending);
const { fit, paint, through } = await import(inline(read('scene.js').replace("'./ending.js'", `'${ending}'`).replace("'./face.js'", `'${faces}'`)));

// A canvas that writes down every call and value it is given.
function canvas(W, H) {
  const log = [], ctx = { canvas: { width: W, height: H } };
  const proxy = new Proxy(ctx, {
    get: (o, k) => k === 'canvas' ? o.canvas : (...a) => {
      log.push(k + '(' + a.map((x) => typeof x === 'number' ? x.toFixed(3) : x?.name || '').join() + ')');
      return { addColorStop() {} };
    },
    set: (o, k, v) => { log.push(`${k}=${v}`); return true; },
  });
  return [proxy, log];
}
const img = (name, width, height) => ({ name, width, height });
function record(W, H, ...args) {
  const [proxy, log] = canvas(W, H);
  paint(proxy, { lumi: img('lumi', 1254, 1254), lux: img('lux', 1254, 1254), bay: img('bay', 1672, 941), impact: img('impact', 1850, 1130), climb: img('climb', 1850, 1140) }, ...args);
  return log;
}

// 60 seconds, no seam
assert.deepEqual(record(1600, 900, 60, 0), record(1600, 900, 0, 0));
assert.deepEqual(record(1600, 900, 127.25, 0), record(1600, 900, 7.25, 0));
// both run, and nothing of the ending shows, until it starts
for (const t of [0, 13.3, 41]) {
  const s = record(1600, 900, t, 0).join('\n');
  assert.ok(/drawImage\(lumi/.test(s) && /drawImage\(lux/.test(s) && !/impact|climb/.test(s));
}
// the ending starts from the stride they are in
assert.ok(drop(0, 0) === 0 && drop(0, .06) === 0 && shake(0).every((v) => Math.abs(v) < 1e-9));
const drawn = (W, H, x) => record(W, H, 5, x).filter((c) => c.startsWith('drawImage(')).map((c) => c.slice(10).split(','));
// then: runners gone and only the empty bay; hands before heads; both sisters with every hand; the slam
for (const [W, H] of [[1600, 900], [390, 844], [844, 390], [2560, 1080]]) {
  const names = (x) => drawn(W, H, x).map((c) => c[0]);
  assert.deepEqual([...new Set(names(.52))], ['bay'], `empty ${W}x${H}`);          // the app's first paint is hidden here
  const parts = (x) => drawn(W, H, x).filter((c) => c[0] === 'climb').map((c) => `${+c[1]},${+c[2]}`);
  assert.ok(parts(1.3).includes('0,0') && parts(1.3).includes('950,0'), 'both heads');
  const sleeves = (x) => parts(x).filter((p) => p === '200,880' || p === '500,880').length;
  assert.equal(parts(1.3).filter((p) => p === '0,880').length, 4, 'four hands on the edge');
  assert.equal(sleeves(.8), 0, 'no cuffs before anyone pulls up');
  assert.equal(sleeves(2.4), 4, 'an arm behind each hand once they are up');
  assert.ok(names(SLAM_S + .3).includes('impact'));
}
// all four hands take the edge before anyone pulls, and never let go
const holding = (x) => hands(x).filter((h) => h.lands === 1).length;
assert.equal(holding(.6), 0);
for (const x of [1, 1.3, 1.76, 2.14, 2.52, 2.75]) assert.equal(holding(x), 4, `four hands at ${x}`);
// four palms on the glass, whatever the shape
assert.equal(drawn(390, 844, 3.2).filter((c) => c[0] === 'impact').length, 4);
assert.equal(drawn(1600, 900, 3.2).filter((c) => c[0] === 'impact').length, 4);
// the glass: whole at first, every piece gone by the end, and the canvas is see-through behind it
for (const [W, H] of [[1600, 900], [390, 844], [844, 390], [2560, 1080]]) {
  const left = (x) => { const [ctx, log] = canvas(W, H); shards(ctx, img('shot', W, H), x, W, H); assert.ok(log[0].startsWith('clearRect(0.000,0.000')); return log.filter((c) => c.startsWith('drawImage(shot')).length; };
  assert.ok(left(SHATTER_S) > 40 && left(END_S - .3) > 0, `${W}x${H}`);
  assert.equal(left(END_S), 0, `${W}x${H} still has glass at the end`);
}
assert.ok(END_S < 5);                                    // nobody waits longer than this for the app

// everyone stays on screen and above the panel through a whole loop
for (const [W, H, room] of [[1600, 900, 110], [1920, 1080, 110], [1280, 720, 110], [1024, 768, 110], [768, 1024, 110], [2560, 1080, 110], [390, 844, 150], [360, 640, 150], [320, 568, 170], [844, 390, 60]]) {
  const v = fit(W, H, room).cast;
  for (let t = 0; t < 60; t += .05) {
    const p = t * Math.PI / 30, { sin, cos } = Math;
    const drift = 95 * sin(p * 4) + 46 * sin(p * 7), gap = 485 + 89 * cos(p * 9) + 32 * sin(p * 14);
    for (const lux of [true, false]) {
      const x = 800 + drift * (1 - v.follow) + (lux ? -1 : 1) * gap / 2;
      const y = (lux ? 736 : 713) - Math.max(0, sin(p * 8 - (lux ? .45 : 0)) - .93) * 1090;
      const at = `${W}x${H} at ${t.toFixed(2)} s`;
      assert.ok(v.x + v.s * (x - 262) >= 0 && v.x + v.s * (x + 272) <= W, `sides ${at}`);
      assert.ok(v.y + v.s * (y - 504) >= 0 && v.y + v.s * (y + 10) <= H - room + 1, `height ${at}`);
    }
  }
}
// Faces: squeezed up on the way, with a wobbly mouth while they gather strength, both at the same time.
const heaves = [1.76, 2.14, 2.52];
for (const who of [1, -1]) { assert.equal(mood(1.3, who, heaves)[0], 'squeeze'); assert.equal(mood(1.68, who, heaves)[0], 'ouch'); assert.equal(mood(2.2, who, heaves)[0], 'squeeze'); }
// the picture that breaks doesn't have them in it: they come out through it, in front of the pieces, and are gone at the end
for (const [W, H] of [[1600, 900], [390, 844]]) {
  const [ctx, log] = canvas(W, H), im = { impact: img('impact', 1850, 1130), climb: img('climb', 1850, 1140) };
  const out = (x) => { log.length = 0; through(ctx, im, img('shot', W, H), x); return log.map((c) => c.startsWith('drawImage(') ? c.slice(10).split(',')[0] : '').filter(Boolean); };
  const first = out(SHATTER_S + .2); assert.ok(first[0] === 'shot' && first.at(-1) === 'impact', `out in front ${W}`);
  assert.deepEqual(out(END_S), [], `nothing left ${W}`);
  const [bare, seen] = canvas(W, H);
  paint(bare, { lumi: img('lumi'), lux: img('lux'), bay: img('bay'), impact: img('impact', 1850, 1130), climb: img('climb') }, 5, SHATTER_S - .001, 0, true);
  assert.ok(!seen.some((c) => c.startsWith('drawImage(impact')), 'the broken picture is only the view');
}

console.log('chase ok');
// Lux's tablet: thrown up out of Lumi's fall, on the edge between them, on the glass, and down with them; never two, never gone
const gem = 'fillStyle=#8f1527';
for (const [W, H] of [[1600, 900], [390, 844]]) {
  const tablets = (x) => record(W, H, 5, x).filter((c) => c === gem).length;
  assert.equal(tablets(.7), 0, 'still falling with Lumi');
  for (let x = .82; x < SHATTER_S; x += 1 / 60) assert.equal(tablets(x), 1, `one tablet at ${x.toFixed(2)} on ${W}x${H}`);
  for (const x of [SHATTER_S, SHATTER_S + .2, SHATTER_S + .5]) {
    const [p, log] = canvas(W, H), I = { lumi: img('lumi'), lux: img('lux'), bay: img('bay'), impact: img('impact'), climb: img('climb') };
    through(p, I, img('shot', W, H), x);
    assert.equal(log.filter((c) => c === gem).length, 1, 'it falls with them');
  }
}
assert.equal(tossed(.8), null);
for (let x = .82, last = tossed(.81); x < SLAM_S; x += 1 / 60) { const now = tossed(x); assert.ok(Math.hypot(now.x - last.x, now.y - last.y) < 90, `no jump at ${x.toFixed(2)}`); last = now; }
for (let x = .82, last = tossed(.819); x < SLAM_S; x += .001) { const now = tossed(x); assert.ok(Math.abs(now.tilt - last.tilt) < .04, `no snap of its tilt at ${x.toFixed(3)}`); last = now; }
