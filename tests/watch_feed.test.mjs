// The feed under an open video (web/watch_feed.js). Run by tests/test_watch.py, or: node tests/watch_feed.test.mjs
import assert from 'node:assert/strict';
import { endlessFeed } from '../web/watch_feed.js';

const v = (id) => ({ kind: 'yt', id });
const run = (sources, skip) => {
  const got = [];
  return { got, feed: endlessFeed({ sources, skip, onRows: (r) => got.push(...r.map((x) => x.id)), onState: () => {} }) };
};

// One source after another, page by page; what plays and what was shown are left out; then a clear end.
{
  const asked = [];
  const pages = (name, by) => async (page) => { asked.push(`${name}:${page}`); return by[page]; };
  const { got, feed } = run([pages('a', { '': { rows: [v('now'), v('1')], next: 'p2' }, p2: { rows: [v('2')], next: '' } }),
    pages('b', { '': { rows: [v('2'), v('3'), v('3')] } })], ['yt:now']);
  while (!feed.state.done) await feed.more();
  assert.deepEqual(got, ['1', '2', '3']);
  assert.deepEqual(asked, ['a:', 'a:p2', 'b:']);
  await feed.more();
  assert.equal(asked.length, 3);
}

// A failure is kept until asked again, and the same page is asked again.
{
  let calls = 0;
  const { got, feed } = run([async () => { calls += 1; if (calls === 1) throw new Error('No.'); return { rows: [v('1')] }; }]);
  await feed.more();
  assert.equal(feed.state.error, 'No.');
  await feed.more();
  assert.equal(calls, 1);
  await feed.retry();
  assert.deepEqual([got, feed.state.error, feed.state.done], [['1'], '', true]);
}

// Pages that keep bringing nothing new end, and one load at a time.
{
  let calls = 0;
  const { got, feed } = run([async () => ({ rows: [v('1')], next: String(calls += 1) })]);
  await Promise.all([feed.more(), feed.more()]);
  assert.equal(calls, 1);
  while (!feed.state.done) await feed.more();
  assert.deepEqual(got, ['1']);
  assert.equal(calls, 6);
}

// Stopped (another video, or the page left): nothing more is shown.
{
  const { got, feed } = run([async () => { feed.stop(); return { rows: [v('1')] }; }]);
  await feed.more();
  assert.deepEqual(got, []);
}
console.log('ok');
