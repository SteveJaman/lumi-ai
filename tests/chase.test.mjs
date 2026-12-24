// The wake-up screen's chase (web/chase/scene.js) without a browser: node tests/chase.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const inline = (code) => 'data:text/javascript;base64,' + Buffer.from(code).toString('base64');
const read = (name) => readFileSync(new URL(`../web/chase/${name}`, import.meta.url), 'utf8');
const faces = inline(read('face.js'));
const ending = inline(read('ending.js').replace("'./face.js'", `'${faces}'`));
const { mood } = await import(faces);
const { END_S, SHATTER_S, SLAM_S, drop, hands, shake, shards } = await import(ending);
const { fit, paint } = await import(inline(read('scene.js').replace("'./ending.js'", `'${ending}'`).replace("'./face.js'", `'${faces}'`)));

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
  paint(proxy, { lumi: img('lumi', 1254, 1254), lux: img('lux', 1254, 1254), bay: img('bay', 1672, 941), impact: img('impact', 1774, 887), climb: img('climb', 1850, 1140) }, ...args);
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
  assert.ok(names(SLAM_S + .3).includes('impact') && !names(SLAM_S + .3).includes('climb'));
}
// all four hands take the edge before anyone pulls, and never let go: they shove with their shoulders
const holding = (x) => hands(x).filter((h) => h.lands === 1).length;
assert.equal(holding(.6), 0);
for (const x of [1, 1.3, 1.78, 2.12, 2.36, 2.75]) assert.equal(holding(x), 4, `four hands at ${x}`);
// tall screens stack the sisters: the sheet is drawn twice
assert.equal(drawn(390, 844, 3.2).filter((c) => c[0] === 'impact').length, 2);
assert.equal(drawn(1600, 900, 3.2).filter((c) => c[0] === 'impact').length, 1);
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
// Faces: furious at first, a squeezed-shut wince for whoever is rammed, bared teeth for the last shove.
const rams = [[1.7, -1], [2.05, 1], [2.5, -1]];
assert.equal(mood(1.3, 1, rams)[0], 'shout'); assert.equal(mood(1.3, -1, rams)[0], 'shout');
assert.equal(mood(1.78, 1, rams)[0], 'ouch'); assert.equal(mood(1.78, -1, rams)[0], 'shout');
assert.equal(mood(2.12, -1, rams)[0], 'ouch'); assert.equal(mood(2.6, 1, rams)[0], 'rage');

console.log('chase ok');
