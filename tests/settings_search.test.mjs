// The Settings search's matching (web/settings_search.js). Run by tests/test_settings_search.py, or: node tests/settings_search.test.mjs
import assert from 'node:assert/strict';
import { INDEX, search } from '../web/settings_search.js';

if (process.argv.includes('--index')) { console.log(JSON.stringify(INDEX)); process.exit(0); }
const names = (q, where) => search(q, where).map((e) => e.name), first = (q) => names(q)[0];
for (const [q, name] of [['dark mode', 'Light or dark'], ['Password', 'Change password'], ['how do I change the theme', 'Theme'],
  ['mic', 'Mic on or off'], ['log out', 'Sign out other sessions'], ['24 hour', 'Time format'], ['cyberpunk', 'Theme'],
  ['stop them talking', 'Talk to each other'], ['whos in the chat', 'Who’s in the chat'], ['tempreature', 'Temperature'], ['logut', 'Sign out other sessions']]) assert.equal(first(q), name, q);
assert.deepEqual(names('snow'), ['Falling snow']);                      // a typo match ("show") only when nothing fits as typed
for (const q of ['', '   ', '?!', 'xyzzy', 'theme xyzzy']) assert.deepEqual(names(q), [], q);
assert.ok(names('the').length === 0 || first('the'));                   // filler alone never throws
assert.ok(search('key').length <= 12);
assert.ok(!search('steam', (e) => (e.place === 'integrations' ? '' : e.place || 'Menu')).length);      // a page you can't open is left out
for (const e of INDEX) assert.ok(names(e.name).includes(e.name), e.name);      // each is found by its own name
console.log('settings search ok');
