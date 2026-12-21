"""Island presentation-state rules (island/src/island_state.js), run through node."""
import itertools
import json
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
MODULE = (Path(__file__).resolve().parent.parent / "island" / "src" / "island_state.js").as_posix()

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not on PATH")


def js(expr):
    code = f"const S=require({json.dumps(MODULE)});console.log(JSON.stringify({expr}))"
    out = subprocess.run([NODE, "-e", code], capture_output=True, text=True, timeout=30, check=True)
    return json.loads(out.stdout)


def nxt(state, event, **ctx):
    return js(f"S.next({json.dumps(state)},{json.dumps(event)},{json.dumps(ctx)})")


def test_rest_state_priority_all_combinations():
    for q, k, h in itertools.product([0, 2], [False, True], [False, True]):
        want = "approval" if q else "karaoke" if k else "peek" if h else "hidden"
        got = js(f"S.restState({{queueLength:{q},karaokeOn:{str(k).lower()},hovering:{str(h).lower()}}})")
        assert got == want, (q, k, h)


def test_rest_state_bubble_only_when_voice_and_minimized():
    assert js("S.restState({voiceActive:true,minimized:true})") == "bubble"
    assert js("S.restState({voiceActive:true,minimized:false})") == "hidden"
    assert js("S.restState({voiceActive:false,minimized:true})") == "hidden"
    assert js("S.restState({voiceActive:true,minimized:true,queueLength:1})") == "approval"


def test_approval_preempts_karaoke_and_peek():
    assert nxt("karaoke", "approval_arrive", queueLength=1) == "approval"
    assert nxt("peek", "approval_arrive", queueLength=1) == "approval"
    assert nxt("hidden", "approval_arrive", queueLength=1) == "approval"
    assert nxt("capture", "approval_arrive", queueLength=1) == "approval"  # renderApproval overrides capture
    assert nxt("hidden", "capture_start") == "capture"
    assert nxt("approval", "capture_start") == "approval"


def test_capture_restores_previous():
    assert nxt("capture", "capture_end", previous="open") == "open"
    assert nxt("capture", "capture_end", previous="peek") == "peek"
    assert nxt("capture", "capture_end", previous="hidden") == "hidden"
    assert nxt("capture", "capture_end", previous="hidden", hovering=True) == "peek"
    assert nxt("capture", "capture_end", previous="bubble") == "hidden"
    assert nxt("capture", "capture_end", previous="bubble", voiceActive=True) == "bubble"


def test_approval_answered():
    assert nxt("approval", "approval_answered", previous="open") == "open"
    assert nxt("approval", "approval_answered", previous="hidden", hovering=True) == "peek"
    assert nxt("approval", "approval_answered", previous="hidden") == "hidden"
    assert nxt("approval", "approval_answered", queueLength=1) == "approval"


def test_minimize_with_voice_gives_bubble():
    assert nxt("open", "minimize", voiceActive=True) == "bubble"
    assert nxt("open", "minimize", voiceActive=False) == "hidden"
    assert nxt("bubble", "expand") == "open"
    assert nxt("bubble", "expand", queueLength=1) == "approval"


def test_karaoke_hover_notice_flow():
    assert nxt("hidden", "hover_in") == "peek"
    assert nxt("peek", "hover_out") == "hidden"
    assert nxt("peek", "hover_out", karaokeOn=True) == "karaoke"
    assert nxt("peek", "karaoke_start") == "karaoke"
    assert nxt("karaoke", "karaoke_stop", hovering=True) == "peek"
    assert nxt("hidden", "notice") == "flash"
    assert nxt("flash", "notice_done") == "hidden"
    assert nxt("approval", "notice") == "approval"
    assert nxt("hidden", "open_app", queueLength=1) == "approval"
    assert nxt("open", "collapse", hovering=True) == "peek"


def test_inapplicable_event_returns_same_state():
    assert nxt("open", "hover_in") == "open"
    assert nxt("hidden", "karaoke_stop") == "hidden"
    assert nxt("hidden", "notice_done") == "hidden"
    assert nxt("hidden", "capture_end") == "hidden"
    assert nxt("peek", "expand") == "peek"
    assert nxt("hidden", "no_such_event") == "hidden"
    assert nxt("dormant", "no_such_event") == "hidden"
