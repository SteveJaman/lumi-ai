"""Island Future Sight request ordering, with a controlled clock and socket."""
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="node is not on PATH")
def test_mode_read_finishes_and_late_analysis_cannot_restore_disabled_duel():
    js = Path(__file__).resolve().parents[1] / "island" / "src" / "island.js"
    # Run the actual request handlers with delayed replies. No game or browser required.
    script = r"""
const assert = require('node:assert/strict');
const remote = null, conn = 'online';
const ticks = [], pending = [];
const setTimeout = f => ticks.push(f);
const elements = new Map();
const $ = id => {
  if (!elements.has(id)) elements.set(id, {
    dataset: {}, addEventListener(type, fn) { this[type] = fn; },
    setAttribute() {}, replaceChildren() {}, append() {}
  });
  return elements.get(id);
};
const req = (type, data) => new Promise(resolve => pending.push({type, data, resolve}));
const reply = (type, data) => {
  const request = pending.shift();
  assert.equal(request.type, type);
  request.resolve(data);
};
(async () => {
  const initial = mdCommand();
  reply('md_get', {on:true, mode:'', diagnostics:{}});
  await initial;
  const mode = $('md-mode').change({target:{value:'practice'}});
  const state = {on:true, mode:'practice', diagnostics:{busy:'reading'}};
  reply('md_set', state);
  await mode;
  assert.equal($('md-lumi').disabled, true);
  const poll = ticks.shift()();
  reply('md_get', {...state, diagnostics:{}});
  await poll;
  assert.equal($('md-lumi').disabled, false);
  const ask = $('md-lumi').click();
  const off = $('md-toggle').click();
  const stale = pending.shift();
  assert.equal(stale.type, 'md_ask');
  reply('md_set', {on:false, mode:'', diagnostics:{}});
  await off;
  stale.resolve({...state, answer:'Old route'});
  await ask;
  for (const tick of ticks) await tick();
  assert.equal($('md-toggle').textContent, 'Enable');
  assert.equal($('md-results').hidden, true);
  assert.equal(pending.length, 0);
})().catch(err => { console.error(err); process.exitCode = 1; });
"""
    source = js.read_text(encoding="utf-8")
    handlers = source[source.index("  let duel = null,"):source.index("  $('duo-seg').addEventListener")]
    script = script.replace("(async () => {", handlers + "\n(async () => {")
    subprocess.run(["node", "-e", script], timeout=10, check=True)
