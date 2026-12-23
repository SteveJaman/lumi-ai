"""The Island's chat tab keeps asking for the messages until Lumi answers (island/src/island.js loadChat)."""
import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")

HARNESS = """
const box = { n: 0, get childElementCount() { return this.n; }, append() { this.n++; shown.push('loading'); } };
const shown = [], timers = [];
const $ = () => box, el = () => ({});
const setTimeout = (f) => { timers.push(f); return timers.length; }, clearTimeout = () => {};
let ready = true, msgs = [], older = [], answers = [];
const req = () => { const a = answers.shift(); return a instanceof Error ? Promise.reject(a) : Promise.resolve(a); };
const drawMsgs = () => shown.push('drew ' + msgs.length), loadChats = () => {};
%s
(async () => { %s; console.log(JSON.stringify({ shown, timers: timers.length })); })();
"""


def run(script):
    with open(os.path.join(ROOT, "island", "src", "island.js"), encoding="utf-8") as f:
        src = f.read().replace("\r\n", "\n")
    m = re.search(r"  const CHAT_RETRY_MS.*?\n  async function loadChat\(\) \{.*?\n  \}\n", src, re.S)
    assert m, "loadChat moved"
    r = subprocess.run([NODE, "-e", HARNESS % (m.group(0), script)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(NODE is None, reason="node isn't installed")
@pytest.mark.parametrize("script, want", [
    # no answer in time: says it's loading, asks again, then shows the messages
    ("answers = [new Error('timeout'), { messages: [1, 2] }]; await loadChat(); await timers[0]()",
     {"shown": ["loading", "drew 2"], "timers": 1}),
    # the connection dropped: the reconnect asks, not a timer
    ("answers = [new Error('offline')]; ready = false; await loadChat()", {"shown": ["loading"], "timers": 0}),
    # an older request that answers late doesn't draw over the newer one
    ("let go; answers = [new Promise((r) => { go = r; }), { messages: [1] }]; const a = loadChat(); await loadChat();"
     " go({ messages: [1, 2, 3] }); await a", {"shown": ["loading", "drew 1"], "timers": 0}),
])
def test_chat_loading(script, want):
    assert run(script) == want
