"""Island Future Sight request ordering, with a controlled socket."""
from pathlib import Path
import re
import shutil
import subprocess

import pytest


def test_every_id_the_card_uses_is_in_the_page():
    src = Path(__file__).resolve().parents[1] / "island" / "src"
    used = set(re.findall(r"""['"#](md-[a-z-]+)""", (src / "island.js").read_text(encoding="utf-8")))
    have = set(re.findall(r'id="(md-[a-z-]+)"', (src / "index.html").read_text(encoding="utf-8")))
    assert used and used <= have, used - have


@pytest.mark.skipif(not shutil.which("node"), reason="node is not on PATH")
def test_search_shows_the_guide_and_a_late_answer_cannot_restore_a_disabled_card():
    js = Path(__file__).resolve().parents[1] / "island" / "src" / "island.js"
    # Run the actual request handlers with delayed replies. No browser required.
    script = r"""
const assert = require('node:assert/strict');
const remote = null, conn = 'online';
const pending = [], opened = [];
const elements = new Map();
const node = () => ({
  dataset: {}, children: [], addEventListener(type, fn) { this[type] = fn; }, setAttribute() {},
  replaceChildren(...all) { this.children = all; }, append() {}
});
const $ = id => {
  if (!elements.has(id)) elements.set(id, node());
  return elements.get(id);
};
const document = { createElement: node };
function Option(text, value) { return { text, value }; }
const openLink = url => opened.push(url);
const req = (type, data) => new Promise(resolve => pending.push({type, data, resolve}));
const reply = (type, data) => {
  const request = pending.shift();
  assert.equal(request.type, type);
  request.resolve(data);
  return request.data;
};
(async () => {
  const empty = {on:true, deck:'', saved:[], link:'https://example.test/guides'};
  const initial = mdCommand();
  reply('md_get', empty);
  await initial;
  assert.equal($('md-lumi').disabled, true);
  $('md-search').value = ' maliss ';
  const search = $('md-form').submit({preventDefault() {}});
  const state = {...empty, deck:'Maliss', saved:['Maliss'], combos:['Line one'], counters:['Droll (High)']};
  assert.deepEqual(reply('md_set', state), {search:'maliss'});
  await search;
  assert.equal($('md-lumi').disabled, false);
  assert.equal($('md-results').hidden, false);
  assert.deepEqual($('md-data').children.map(p => p.textContent), ['Combos', 'Line one', 'Counters', 'Droll (High)']);
  $('md-guide').click();
  assert.deepEqual(opened, ['https://example.test/guides']);
  const failed = $('md-deck').change({target:{value:'Artmage'}});
  reply('md_set', {...state, error:'The site could not be reached'});
  await failed;
  assert.equal($('md-error').textContent, 'The site could not be reached');
  assert.equal($('md-results').hidden, false);
  const ask = $('md-lumi').click();
  const off = $('md-toggle').click();
  const stale = pending.shift();
  assert.equal(stale.type, 'md_ask');
  assert.deepEqual(reply('md_set', {on:false, deck:'', saved:[], combos:[]}), {choice:'off'});
  await off;
  stale.resolve({...state, answer:'Old line'});
  await ask;
  assert.equal($('md-toggle').textContent, 'Enable');
  assert.equal($('md-results').hidden, true);
  assert.equal(pending.length, 0);
})().catch(err => { console.error(err); process.exitCode = 1; });
"""
    source = js.read_text(encoding="utf-8")
    handlers = source[source.index("  let duel = null,"):source.index("  $('duo-seg').addEventListener")]
    script = script.replace("(async () => {", handlers + "\n(async () => {")
    subprocess.run(["node", "-e", script], timeout=20, check=True)
