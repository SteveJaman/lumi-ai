"""The Future Sight web page's pure helpers, run in Node (tests/master_duel_page.test.mjs)."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not shutil.which("node"), reason="Node is not installed")
def test_master_duel_page_helpers():
    out = subprocess.run(["node", str(ROOT / "tests" / "master_duel_page.test.mjs")],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
