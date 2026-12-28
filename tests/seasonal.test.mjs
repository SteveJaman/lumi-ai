// The seasonal calendar's rules (web/seasonal.js), with injected dates. Run by tests/test_seasonal.py, or: node tests/seasonal.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { busy, celebrationTime, claimMidnight } from '../web/new_year.js';
import * as S from '../web/seasonal.js';

const file = (p) => JSON.parse(readFileSync(new URL(`../web/art/seasonal/${p}`, import.meta.url), 'utf8'));
const calendar = file('calendar.json'), themes = S.readCalendar(calendar), lunar = S.readLunar(file('lunar-new-year.json'));
const shipped = { themes, lunar, available: S.readRegistry(file('registry.json'), themes) };
const every = { themes, lunar, available: themes.map((t) => t.id) };
const D = S.dayOf, prefs = (p = {}) => S.readPrefs({ ...S.DEFAULT_PREFS, ...p });
const on = (y, m, d, p = {}, data = every) => S.resolve(D(y, m, d), prefs(p), data).id;
const tests = {
  'New Year repeats on local dates with an independent celebration preference'() {
    for (const tz of ['America/New_York', 'Pacific/Kiritimati', 'Asia/Ho_Chi_Minh', 'Pacific/Pago_Pago']) {
      process.env.TZ = tz;
      for (const year of [2026, 2027, 2032]) {
        assert.equal(on(year, 12, 30, {}, shipped), 'christmas');
        assert.equal(on(year, 12, 31, {}, shipped), 'new-year');
        assert.equal(on(year + 1, 1, 2, {}, shipped), 'new-year');
        assert.equal(on(year + 1, 1, 3, {}, shipped), 'default');
        assert.deepEqual(celebrationTime(new Date(year, 11, 31, 23, 59, 59)), { year: year + 1, remaining: 1000 });
        assert.deepEqual(celebrationTime(new Date(year + 1, 0, 1)), { year: year + 1, remaining: 0 });
      }
    }
    assert.equal(prefs().celebration, false);
    assert.equal(prefs({ celebration: true }).celebration, true);
    assert.equal(on(2026, 12, 31, { mode: 'manual', manualId: 'christmas' }, shipped), 'christmas');
    assert.equal(on(2027, 1, 1, { enabled: false }, shipped), 'default');
  },
  'Christmas and New Year: Dec 15 to 30, both days included'() {
    assert.deepEqual([14, 15, 30, 31].map((d) => on(2026, 12, d, {}, shipped)), ['default', 'christmas', 'christmas', 'new-year']);
  },
  'priorities around the holidays'() {
    assert.deepEqual([[2026, 12, 14], [2026, 12, 15], [2026, 12, 26], [2026, 12, 27], [2026, 12, 31], [2027, 1, 2], [2027, 1, 3]].map((x) => on(...x)),
      ['winter', 'christmas', 'christmas', 'christmas', 'new-year', 'new-year', 'winter']);
    assert.equal(S.eventOn(D(2027, 1, 2), prefs(), every).key, 'new-year:2026');      // one occurrence across the year
  },
  'winter keeps leap day'() {
    assert.equal(on(2028, 2, 29), 'winter'); assert.equal(on(2028, 3, 1), 'spring');
    assert.equal(on(2027, 2, 28), 'winter'); assert.equal(on(2027, 3, 1), 'spring');
  },
  'US Thanksgiving week, only for that region'() {
    const us = { regionIds: ['US'] };
    assert.deepEqual([22, 23, 26, 29, 30].map((d) => on(2026, 11, d, us)), ['default', 'thanksgiving', 'thanksgiving', 'thanksgiving', 'default']);
    assert.equal(on(2026, 11, 26), 'default');
    for (const [y, d] of [[2027, 25], [2028, 23], [2029, 22], [2030, 28]]) assert.equal(on(y, 11, d, us), 'thanksgiving');
    assert.equal(on(2028, 11, 20, us), 'thanksgiving'); assert.equal(on(2028, 11, 19, us), 'default');
  },
  'Tết and Chinese New Year are kept apart'() {
    const o = (r) => S.occurrences(themes.find((t) => t.id === 'lunar-new-year'), 2030, prefs({ regionIds: r }), lunar);
    const w = themes.find((t) => t.id === 'lunar-new-year').window;
    assert.equal(o(['VN'])[0].start + w.before, D(2030, 2, 2));
    assert.equal(o(['CN'])[0].start + w.before, D(2030, 2, 3));
    assert.equal(o(['VN', 'CN']).length, 2);
    assert.equal(on(2027, 2, 6, { regionIds: ['VN'] }), 'lunar-new-year'); assert.equal(on(2027, 2, 6), 'winter');
    assert.equal(on(2060, 2, 2, { regionIds: ['VN'] }), 'winter');                    // no date for that year: skipped
  },
  'at least ten years of dates for both regions'() {
    for (const r of ['VN', 'CN']) for (let y = 2026; y <= 2036; y++) assert.match(lunar[r][y], /^0[12]-\d\d$/);
  },
  'birthdays: opt in, Feb 29, and one during Christmas'() {
    assert.equal(on(2026, 12, 20, { birthdayMD: '12-20' }), 'birthday');
    assert.equal(on(2027, 2, 28, { birthdayMD: '02-29' }), 'birthday'); assert.equal(on(2027, 3, 1, { birthdayMD: '02-29' }), 'spring');
    assert.equal(on(2028, 2, 29, { birthdayMD: '02-29' }), 'birthday'); assert.equal(on(2028, 2, 28, { birthdayMD: '02-29' }), 'winter');
    assert.equal(on(2026, 12, 20, { birthdayMD: '12-20' }, shipped), 'christmas');
  },
  'anniversary, and the project override'() {
    assert.equal(on(2026, 9, 19), 'anniversary'); assert.equal(on(2026, 9, 20), 'default');
    const t = S.readCalendar({ ...calendar, anniversaryOverride: '09-21' });
    assert.equal(on(2026, 9, 21, {}, { ...every, themes: t }), 'anniversary'); assert.equal(on(2026, 9, 19, {}, { ...every, themes: t }), 'default');
  },
  'ties go to the first id'() {
    const pair = { ...every, themes: ['bbb', 'aaa', 'default'].map((id) => ({ ...themes[1], id, priority: 5, window: id === 'default' ? null : ['06-01', '06-02'] })), available: ['aaa', 'bbb'] };
    assert.equal(S.eventOn(D(2026, 6, 1), prefs(), pair).id, 'aaa');
  },
  'off, preview, manual, calendar, in that order'() {
    const xmas = D(2026, 12, 20), june = D(2026, 6, 20), r = (d, p, pre) => S.resolve(d, prefs(p), shipped, pre);
    assert.equal(r(xmas, { enabled: false, mode: 'manual', manualId: 'christmas' }, 'christmas').id, 'default');
    assert.equal(r(june, { mode: 'manual', manualId: 'default' }, 'christmas').source, 'preview');
    assert.equal(r(june, { mode: 'manual', manualId: 'christmas' }).id, 'christmas');
    assert.equal(r(xmas, { mode: 'manual', manualId: 'default' }).id, 'default');
    assert.equal(r(xmas, { mode: 'manual', manualId: 'halloween' }).id, 'default');   // not shipped
    assert.equal(r(june, {}, 'halloween').id, 'default');
  },
  'usual art lasts for this occurrence only; an opt-out lasts'() {
    assert.equal(on(2026, 12, 20, { suppressed: 'christmas:2026' }, shipped), 'default');
    assert.equal(on(2027, 12, 20, { suppressed: 'christmas:2026' }, shipped), 'christmas');
    assert.equal(on(2027, 12, 20, { excludedIds: ['christmas'] }, shipped), 'default');
  },
  'your own dates, also across the year'() {
    const p = { ranges: { christmas: ['12-20', '01-03'] } };
    assert.deepEqual([[2026, 12, 19], [2026, 12, 20], [2027, 1, 3], [2027, 1, 4]].map((x) => on(...x, p, shipped)), ['default', 'christmas', 'christmas', 'default']);
  },
  'what comes next: covered days, hidden ones, the next year'() {
    const next = (y, m, d, p = {}, data = shipped) => { const n = S.nextEvent(D(y, m, d), prefs(p), data); return n && [n.id, S.partsOf(n.day).y, S.partsOf(n.day).m, S.partsOf(n.day).d]; };
    assert.deepEqual(next(2026, 12, 1), ['christmas', 2026, 12, 15]);
    assert.deepEqual(next(2026, 12, 20), ['new-year', 2026, 12, 31]);
    assert.deepEqual(next(2026, 12, 1, { excludedIds: ['christmas'] }), ['new-year', 2026, 12, 31]);
    assert.deepEqual(next(2026, 12, 20, {}, every), ['new-year', 2026, 12, 31]);
    assert.deepEqual(next(2026, 12, 31, {}, every), ['winter', 2027, 1, 3]);          // it began on Dec 1, hidden until the 3rd
    assert.deepEqual(next(2026, 12, 14, {}, every), ['christmas', 2026, 12, 15]);
  },
  'clock changes and time zones: a day is a date'() {
    for (const tz of ['America/New_York', 'Asia/Ho_Chi_Minh', 'Pacific/Kiritimati', 'Pacific/Pago_Pago']) {
      process.env.TZ = tz;
      for (const [y, m, d] of [[2026, 3, 8], [2026, 11, 1], [2026, 12, 15]]) {
        assert.equal(S.dayFromDate(new Date(y, m - 1, d, 0, 0, 1)), D(y, m, d)); assert.equal(S.dayFromDate(new Date(y, m - 1, d, 23, 59, 59)), D(y, m, d));
        assert.equal(S.localDate(D(y, m, d)).getDate(), d);
      }
    }
    const instant = new Date(Date.UTC(2026, 11, 14, 18));                             // travelling: the 15th in Hanoi, the 14th in New York
    process.env.TZ = 'Asia/Ho_Chi_Minh'; assert.equal(S.resolve(S.dayFromDate(instant), prefs(), shipped).id, 'christmas');
    process.env.TZ = 'America/New_York'; assert.equal(S.resolve(S.dayFromDate(new Date(+instant)), prefs(), shipped).id, 'default');
  },
  'damaged settings fall back to safe ones'() {
    for (const bad of [null, 7, 'x', [], { version: 2, enabled: false }]) assert.deepEqual(S.readPrefs(bad), S.freshPrefs());
    const p = S.readPrefs({ version: 1, enabled: 'no', mode: 'x', manualId: '../x', regionIds: ['US', 'XX'], ranges: { christmas: ['13-01', '12-01'], ok: ['12-01', '12-02'] },
      birthdayMD: '02-30', excludedIds: ['christmas', 3, '<b>'], suppressed: 'x', characterArt: false });
    assert.deepEqual(p, { ...S.freshPrefs(), regionIds: ['US'], ranges: { ok: ['12-01', '12-02'] }, excludedIds: ['christmas'], characterArt: false });
  },
  'bundles: only our own files and plain colours'() {
    const raw = file('christmas/theme.json'), ok = S.readManifest(raw, 'christmas');
    assert.deepEqual([ok.scenes, ok.island, ok.pet], [{}, {}, {}]);                 // Christmas keeps the usual scenes, Island and pet
    const ny = S.readManifest(file('new-year/theme.json'), 'new-year');
    assert.equal(ny.scenes['hero-duo.webp'], '/web/art/seasonal/new-year/scenes/hero-duo.webp'); assert.equal(ny.island['lux-gaming'], '/web/art/seasonal/new-year/island/lux-gaming.png');
    assert.deepEqual(S.PAGE_SCENES.filter((k) => !ny.scenes[k]), []); assert.equal(S.PAGE_SCENES.length, 22);
    const odd = S.readManifest({ ...raw, scenes: { '../x.webp': 'a.webp', 'a.webp': 'https://x/y.webp', 'b.webp': '../b.webp', 'c.webp': 'c.webp' }, pet: { 'A b': 'a.webp', 'lumi-idle': 'shared/a.webp', 'lux-idle': '../a.png' } }, 'christmas');
    assert.deepEqual([Object.keys(odd.scenes), Object.keys(odd.pet)], [['c.webp'], []]);
    assert.equal(ok.assets.homeDuo, '/web/art/holiday-duo.webp'); assert.equal(Object.keys(ok.assets).length, S.ROLES.length);
    for (const bad of ['https://x.test/a.webp', '//x/a.webp', '../a.webp', 'a/../../b.webp', '/etc/a.webp', 'a.gif', 'a.webp?x', 'shared/other.webp', 'data:image/svg+xml,x'])
      assert.equal(S.readManifest({ ...raw, assets: { lumi: bad } }, 'christmas').assets.lumi, undefined, bad);
    for (const bad of [{ version: 2 }, { id: 'x' }, { dark: null }, { light: { ...raw.light, accent: 'red;}' } }, { dark: { ...raw.dark, shadow: 'url(x)' } }])
      assert.throws(() => S.readManifest({ ...raw, ...bad }, 'christmas'));
  },
  'every page has its banner, and parts of a page can have their own'() {
    assert.deepEqual(['chat', 'memory', 'pipeline', 'voice', 'twitch', 'nowhere', 'constructor'].map((v) => S.pageScene(v)), ['chat-empty', 'memory', 'office', 'characters', 'watch', '', '']);
    assert.deepEqual([S.pageScene('chat', 'duo'), S.pageScene('memory', 'diary'), S.pageScene('memory', 'fact')], ['chat-duo', 'diary', 'memory']);
  },
  'what an Island is told has nothing about you'() {
    const p = prefs({ birthdayMD: '05-05', regionIds: ['VN'], ranges: { birthday: ['05-04', '05-06'], christmas: ['12-10', '12-30'] }, mode: 'manual', manualId: 'new-year' }), out = S.sharedPrefs(p);
    assert.ok(!/birthday|VN|05-0/.test(JSON.stringify(out))); assert.deepEqual(out.ranges, { christmas: ['12-10', '12-30'] });
    assert.equal(S.resolve(D(2026, 7, 1), S.readPrefs(out), shipped).id, 'new-year');
  },
  'calendars: unknown versions, repeated ids and bad dates are refused'() {
    const t = calendar.themes, c = t.find((x) => x.id === 'christmas');
    for (const bad of [{ version: 2 }, { themes: [...t, c] }, { themes: [...t.filter((x) => x !== c), { ...c, window: ['12-32', '12-26'] }] }, { anniversaryOverride: '9-1' }, { themes: [c] }])
      assert.throws(() => S.readCalendar({ ...calendar, ...bad }));
    assert.deepEqual(S.readRegistry({ version: 1, bundles: ['christmas', 'nope', 'default', 'christmas'] }, themes), ['christmas']);
  },
  'a greeting only on the date, when that is what shows'() {
    const g = (y, m, d, p = {}, data = shipped, pre = null) => S.greetable(D(y, m, d), prefs(p), data, pre);
    assert.equal(g(2026, 12, 20), 'christmas');
    assert.equal(g(2026, 6, 20, { mode: 'manual', manualId: 'christmas' }), '');
    assert.equal(g(2026, 12, 20, { mode: 'manual', manualId: 'christmas' }), 'christmas');
    assert.equal(g(2026, 12, 20, {}, shipped, 'christmas'), ''); assert.equal(g(2026, 12, 20, { enabled: false }), '');
    assert.equal(g(2026, 12, 20, { suppressed: 'christmas:2026' }), ''); assert.equal(g(2026, 5, 5, { birthdayMD: '05-05' }, every), '');
  },
  'only something visible or playing keeps the celebration away'() {
    const doc = (media, boxes) => ({ querySelectorAll: (q) => (q.startsWith('video') ? media : boxes) });
    const box = (n) => ({ getClientRects: () => Array(n) });
    assert.equal(busy(doc([{ paused: true, ended: false }], [box(0), box(0)])), false);     // the call panel, hidden, is always on the page
    assert.equal(busy(doc([], [box(0), box(1)])), true); assert.equal(busy(doc([{ paused: false, ended: false }], [])), true);
  },
};
let bad = 0;
for (const [name, fn] of Object.entries(tests)) { try { fn(); console.log('ok   ' + name); } catch (e) { bad++; console.log(`FAIL ${name}\n     ${e.message}`); } }
console.log(`${Object.keys(tests).length - bad} passed, ${bad} failed`);
process.exit(bad ? 1 : 0);
