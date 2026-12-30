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
    _run(script)


def _run(script):
    source = (Path(__file__).resolve().parents[1] / "island" / "src" / "island.js").read_text(encoding="utf-8")
    handlers = source[source.index("  let duel = null,"):source.index("  $('duo-seg').addEventListener")]
    script = script.replace("(async () => {", handlers + "\n(async () => {")
    subprocess.run(["node", "-e", script], timeout=20, check=True, encoding="utf-8")


@pytest.mark.skipif(not shutil.which("node"), reason="node is not on PATH")
def test_typing_suggests_without_picking_and_the_open_guide_gives_the_question_its_context():
    _run(r"""
const assert = require('node:assert/strict');
const remote = null, conn = 'online';
const sent = [];
const elements = new Map();
const node = () => ({
  dataset: {}, children: [], value: '', classList: {contains: () => true},
  addEventListener(type, fn) { this[type] = fn; }, setAttribute(k, v) { this[k] = v; },
  replaceChildren(...all) { this.children = all; }, append(...all) { this.children.push(...all); }, focus() {}
});
const $ = id => { if (!elements.has(id)) elements.set(id, node()); return elements.get(id); };
const document = { createElement: node };
function Option(text, value) { return { text, value }; }
const openLink = () => {};
const card = (name, link = '') => ({id: name.toLowerCase(), name, label: '', link});
const guide = {deck: {name: 'White Forest'}, card: card('Alpha'), counters: [{id: 'counter:ash', card: card('Ash'),
  impact: 'High', label: ''}], chokepoints: [],
  combos: [{id: 'c1', title: 'Line', start: [card('Alpha', 'plus'), card('Beta')], required: [], end: [card('Gamma')],
    vs: [], warning: '', step_count: 2, alternatives: [],
    steps: [{number: 1, cards: [card('Alpha', 'arrow'), card('Beta')]}, {number: 2, cards: [card('Gamma')]}]}]};
let deck = '';
const summary = () => ({on: true, deck, saved: [], age: deck ? 'fetched today' : '', combos: [], counters: []});
const req = async (type, data) => {
  sent.push({type, ...data});
  if (data.deck && type === 'md_set') deck = data.deck;
  if (data.suggest) return {...summary(), suggestions: [
    {name: 'White Forest', variants: ['White Forest Azamina']}, {name: 'White Forest Azamina', variants: []}]};
  if (data.guide) return {...summary(), guide};
  if (data.card) return {...summary(), card: {name: data.card, found: true, picture: 'data:x', source: 's'}};
  return summary();
};
const tick = () => new Promise(r => setTimeout(r, 20));
const key = k => $('md-search').keydown({key: k, preventDefault() {}, stopPropagation() {}});
const text = e => [e.textContent || '', ...(e.children || []).map(text)].join(' ');
(async () => {
  await mdCommand();
  $('md-search').value = 'white';
  $('md-search').input();
  await new Promise(r => setTimeout(r, 250));
  assert.equal($('md-suggest').children.length, 2);
  assert.equal(sent.filter(s => s.type === 'md_set').length, 0);      // two variants: none is picked
  key('ArrowDown');
  assert.equal($('md-search')['aria-activedescendant'], 'mdc-opt-0');
  await $('md-form').submit({preventDefault() {}});
  await tick();
  assert.deepEqual(sent.find(s => s.type === 'md_set'), {type: 'md_set', deck: 'White Forest'});
  assert.equal($('md-title').textContent, 'Line');
  assert.match(text($('md-view')), /Alpha +\+ +Beta/);
  assert.match(text($('md-variants')), /White Forest Azamina/);
  await $('md-lux').click();
  assert.deepEqual(sent.at(-1), {type: 'md_ask', who: 'lux', deck: 'White Forest'});   // nothing picked yet
  $('md-next').click();
  assert.equal($('md-stepno').textContent, 'Step 1 of 2');
  await $('md-lumi').click();
  assert.deepEqual(sent.at(-1), {type: 'md_ask', who: 'lumi', deck: 'White Forest', combo: 'c1', step: 1});
  $('md-tab-counters').click();
  const tile = $('md-view').children[1].children[0];
  assert.match(text(tile), /Ash High impact/);
  tile.click();
  await tick();
  assert.match(text($('md-card')), /ash/);
  await $('md-lux').click();
  assert.deepEqual(sent.at(-1), {type: 'md_ask', who: 'lux', deck: 'White Forest', counter: 'counter:ash'});
  deck = 'Maliss';                                                     // picked on the web page
  await mdSync();
  assert.equal($('md-summary').textContent, 'Maliss');
  assert.equal($('md-card').hidden, true);
  assert.equal($('md-nav').hidden, true);                              // the old deck's guide is not shown
})().catch(err => { console.error(err); process.exitCode = 1; });
""")
