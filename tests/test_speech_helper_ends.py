"""The speech helper processes end when Lumi does, also when she is closed by force (modules/speech_workers.py)."""

import os
import subprocess
import sys
import time

import psutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LUMI = """
import sys, time, types
sys.path.insert(0, {root!r})
from modules import speech_workers as w
if __name__ == "__main__":
    p = w._process(target=types.SimpleNamespace(__name__="_nothing_to_do"), args=())
    p.start()
    print(p.pid, flush=True)
    time.sleep(60)
"""


def test_a_helper_does_not_outlive_a_killed_lumi(tmp_path):
    # The real start and the real _child; only the recorder's own work is replaced by waiting.
    (tmp_path / "lumi.py").write_text(LUMI.format(root=ROOT), encoding="utf-8")
    (tmp_path / "sitecustomize.py").write_text(
        "import sys, types, time\n"
        "class R:\n    AudioToTextRecorder = types.SimpleNamespace(_nothing_to_do=lambda: time.sleep(60))\n"
        f"sys.path.insert(0, {ROOT!r})\n"
        "from modules import speech_workers as w\n"
        "w._child_imports = lambda kind: R\n", encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(tmp_path)}
    lumi = subprocess.Popen([sys.executable, str(tmp_path / "lumi.py")], stdout=subprocess.PIPE, text=True, env=env)
    helper = None
    try:
        helper = psutil.Process(int(lumi.stdout.readline()))
        time.sleep(1.5)
        assert helper.is_running()
        lumi.kill()
        helper.wait(timeout=10)                 # raises when it is still there
    finally:
        lumi.kill()
        if helper is not None and helper.is_running():
            helper.kill()
