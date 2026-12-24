"""No module uses a name that nothing defines. v1.9.0 deleted a module whose class main.py still created,
and no test starts main.py, so Lumi crashed on start."""
import builtins
import glob
import os
import symtable

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = [os.path.join(ROOT, f) for f in ("main.py", "constants.py", "signals.py")]
for d in ("modules", "scripts", "sdk", "lumi_platform"):
    FILES += [f for f in glob.glob(os.path.join(ROOT, d, "**", "*.py"), recursive=True) if "node_modules" not in f]
KNOWN = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__path__", "__package__", "__spec__", "__class__", "WindowsError"}


def undefined(src: str, name: str = "x.py") -> set:
    top = symtable.symtable(src, name, "exec")
    defined, used = set(), set()

    def walk(t):
        for s in t.get_symbols():
            here = s.is_assigned() or s.is_imported() or s.is_namespace()
            if here and (t is top or s.is_declared_global()):
                defined.add(s.get_name())
            elif s.is_referenced() and (s.is_global() or t is top):
                used.add(s.get_name())
        for c in t.get_children():
            walk(c)
    walk(top)
    return used - defined - KNOWN


def test_the_check_itself():
    assert undefined("def main():\n    LocalInput()\n") == {"LocalInput"}
    assert undefined("import os\nx = [os.path for y in range(3)]\ndef f(a):\n    return a, x, y2\ny2 = 1\n") == set()


@pytest.mark.parametrize("path", FILES, ids=lambda p: os.path.relpath(p, ROOT).replace("\\", "/"))
def test_every_name_is_defined(path):
    src = open(path, encoding="utf-8-sig").read()
    if "import *" in src:
        pytest.skip("star import")
    assert not undefined(src, path)
