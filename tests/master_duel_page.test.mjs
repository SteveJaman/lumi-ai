// Future Sight page: the pure decisions behind it (web/master_duel_view.js). Run by tests/test_master_duel_page.py.
import assert from 'node:assert/strict';
import { askBody, branchesAt, counted, counterGroups, enterPick, filterBody, hasFilters, listedCombos, matchNote,
  noFilters, oldKept, safeLink, sheetRows, stepText, submissionsWith } from '../web/master_duel_view.js';

const card = (id, link = '') => ({ id, name: id.toUpperCase(), label: '', link });

assert.equal(stepText([card('a', 'arrow'), card('b')]), 'A → B');
assert.equal(stepText([card('a'), card('b')]), 'A, B');
assert.deepEqual(counted([card('a'), card('b'), card('a')]).map(c => [c.id, c.count]), [['a', 2], ['b', 1]]);

const combo = { steps: [{}, {}], alternatives: [{ id: 'x', after: 0 }, { id: 'y', after: 2 }] };
assert.deepEqual(branchesAt(combo, 2).map(b => b.id), ['y']);

// Filters: nothing picked asks the server for nothing; picked cards go by id.
const filters = noFilters();
assert.equal(hasFilters(filters), false);
filters.start.push({ id: 'a', name: 'A', image: 'x' });
assert.equal(hasFilters(filters), true);
assert.deepEqual(filterBody(filters).start, ['a']);

const combos = [{ id: '1' }, { id: '2' }, { id: '3' }];
const found = [{ id: '2', match: 'exact', have: 1, missing: [] }, { id: '1', match: 'partial', have: 1, missing: ['B'] }];
assert.deepEqual(listedCombos(combos, null).map(r => r.combo.id), ['1', '2', '3']);
assert.deepEqual(listedCombos(combos, found).map(r => r.combo.id), ['2', '1']);
assert.deepEqual(listedCombos(combos, found, true).map(r => r.combo.id), ['2']);
assert.match(matchNote(found[1]), /B/);

const counters = [{ impact: 'Low', card: card('low') }, { impact: 'High', card: card('high') }, { impact: '', card: card('none') }];
assert.equal(counterGroups(counters)[0][0], 'High');
assert.deepEqual(counterGroups(counters, ['Low']).map(([, rows]) => rows.length), [1]);
assert.equal(counterGroups(counters, [], 'zzz').length, 0);
assert.equal(submissionsWith([{ counters: [card('a')], targets: [] }, { counters: [], targets: [card('b')] }], 'b').length, 1);

const rows = [['Card', 'Note'], ['Ash', 'stop'], ['Nib', 'ash later']];
assert.deepEqual(sheetRows(rows, 'ash').rows.length, 2);
assert.deepEqual(sheetRows(rows, 'ash', 0).rows, [['Ash', 'stop']]);
assert.equal(sheetRows(rows, '', -1, false).head, null);

// Enter takes a suggestion only when it cannot mean another one.
assert.equal(enterPick([{ name: 'a', match: 'prefix' }, { name: 'b', match: 'prefix' }]), null);
assert.equal(enterPick([{ name: 'a', match: 'exact' }, { name: 'b', match: 'prefix' }]).name, 'a');
assert.equal(enterPick([{ name: 'a', match: 'fuzzy' }]).name, 'a');

// Ask carries only what is on screen.
const at = { deck: 'White Forest', tab: 'counters', combo: 'c', step: 2, counter: 'k' };
assert.deepEqual(askBody('lux', at, '  '), { ask: 'lux', deck: 'White Forest', counter: 'k' });
assert.deepEqual(askBody('lumi', { ...at, tab: 'combos' }, ' why '),
  { ask: 'lumi', deck: 'White Forest', combo: 'c', step: 2, question: 'why' });

// The old page's browser-only lists are offered to the server once.
const storage = values => ({ getItem: key => values[key] ?? null });
assert.deepEqual(oldKept(storage({ 'fs-bookmarks': '["A"]' })), { bookmarks: ['A'], recent: [] });
assert.equal(oldKept(storage({ 'fs-bookmarks': '["A"]', 'fs-migrated': '1' })), null);
assert.equal(oldKept(storage({ 'fs-recent': 'not json' })), null);

assert.equal(safeLink('https://example.com/x'), 'https://example.com/x');
assert.equal(safeLink('javascript:alert(1)'), '');
console.log('ok');
