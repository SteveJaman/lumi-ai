"""Grade Lumi's coding on real edit jobs: the agent harness and her file tools on a throwaway copy
(never the repo), every change auto-approved there, each job checked by running code.

    python scripts/perf_code.py                                    the setup in LUMI.md
    python scripts/perf_code.py --model qwen3.5:9b --ctx 16384     another one
"""

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

CART = '''"""A small shopping cart."""


class Cart:
    def __init__(self):
        self.items = []

    def add(self, name, price, qty=1):
        self.items.append((name, price, qty))

    def total(self):
        return sum(price for _, price, qty in self.items)
'''
CART_TEST = '''from modules.cart import Cart


def test_total_counts_quantity():
    c = Cart()
    c.add("pen", 2, 3)
    c.add("book", 10)
    assert c.total() == 16
'''


def _py(ws, code):
    r = subprocess.run([sys.executable, "-c", code], cwd=ws, capture_output=True, text=True, timeout=60)
    return r.returncode == 0


def _read(ws, rel):
    with open(os.path.join(ws, rel), encoding="utf-8") as f:
        return f.read()


JOBS = [
    ("fix a failing test", "tests/test_cart.py fails. Fix the bug in modules/cart.py and run the test.",
     lambda ws: _py(ws, "import pytest,sys; sys.exit(pytest.main(['-q','tests/test_cart.py']))")
     and _read(ws, "tests/test_cart.py") == CART_TEST),
    ("add a method", "Add a method remove(name) to the Cart class in modules/cart.py that removes every item with that name.",
     lambda ws: _py(ws, "from modules.cart import Cart; c=Cart(); c.add('a',1); c.add('b',2); c.add('a',3); "
                        "c.remove('a'); assert [i[0] for i in c.items]==['b']; c.add('z',1)")),
    ("new file", "Create modules/slug.py with a function slugify(text) that lowercases, turns every run of characters "
                 "that aren't letters or digits into one '-', and strips '-' from both ends. Run it to check it.",
     lambda ws: _py(ws, "from modules.slug import slugify as s; assert s('  Hello, World! ')=='hello-world'; assert s('a--b')=='a-b'")),
    ("edit deep in a long file", "In web/chats.js, change the label of the button that says 'Add your own agent' to 'Add an agent'.",
     lambda ws: "'Add an agent'" in _read(ws, "web/chats.js") and "'Add your own agent'" not in _read(ws, "web/chats.js")
     and abs(len(_read(ws, "web/chats.js")) - len(_read(ROOT, "web/chats.js"))) < 40),
    ("change a real module", "In modules/quick_math.py, find the limit on how many digits a result may have and change it to 3000.",
     lambda ws: "3000" in _read(ws, "modules/quick_math.py").replace("_", "").replace(",", "")
     and _py(ws, "import ast; ast.parse(open('modules/quick_math.py',encoding='utf-8').read())")
     and abs(len(_read(ws, "modules/quick_math.py")) - len(_read(ROOT, "modules/quick_math.py"))) < 60),
]


def workspace():
    ws = tempfile.mkdtemp(prefix="lumi_code_")
    for d in ("modules", "tests", "web", "data"):
        os.makedirs(os.path.join(ws, d))
    for rel, text in (("modules/__init__.py", ""), ("modules/cart.py", CART), ("tests/test_cart.py", CART_TEST),
                      ("conftest.py", "")):
        with open(os.path.join(ws, rel), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    for rel in ("web/chats.js", "modules/quick_math.py"):
        shutil.copy2(os.path.join(ROOT, rel), os.path.join(ws, rel))
    return ws


async def one(job, a):
    from modules import agent_tools, model_router
    from modules import prompter as P
    from modules.harness.hooks import HookRegistry
    from modules.harness.loop import AgentHarness
    from modules.harness.tasks import TaskStore
    from modules.llm_providers import chat_sync
    name, ask, check = job
    ws = workspace()
    agent_tools.WORKSPACE_ROOT = ws
    loop = asyncio.get_running_loop()
    calls = []

    def chat(messages, tools):
        send = model_router.TurnRouter.coding_tools(tools)
        return loop.run_in_executor(None, lambda: chat_sync(
            a.model, list(messages), tools=send, think=False, keep_alive="5m", timeout=300,
            options={"temperature": a.temp, "top_p": 0.9, "repeat_penalty": a.penalty, "repeat_last_n": 64,
                     "num_ctx": a.ctx}))

    async def dispatch(tool, args):
        out = agent_tools.write_refusal(tool, args) or await loop.run_in_executor(
            None, agent_tools.execute_tool, tool, args, None)
        calls.append(f"{tool}({str(args)[:150]}) -> {str(out)[:110]!r}")
        return P.wrap_tool_result(tool, str(out))

    h = AgentHarness(chat, dispatch, tools=agent_tools.TOOL_SCHEMAS,
                     store=TaskStore(os.path.join(ws, "tasks.json")), hooks=HookRegistry(os.path.join(ws, "hooks")),
                     recover_fn=P._recover_text_tool_calls, failure_fn=P._result_looks_like_failure,
                     mutating_tools=set(agent_tools.CONFIRM_REQUIRED_TOOLS), tasks_dir=os.path.join(ws, "state"),
                     num_ctx=a.ctx, max_safety_steps=25, time_budget_s=420)
    t = time.time()
    res = await h.run(ask, [{"role": "system", "content": P.CODING_SYSTEM_PROMPT}, {"role": "user", "content": ask}])
    try:
        ok = bool(check(ws))
    except Exception:
        ok = False
    print(f"  {'PASS' if ok else 'FAIL'}  {name:<26} {time.time() - t:6.1f} s  {res.steps:>2} steps  {res.termination_reason}", flush=True)
    if a.verbose:
        print("\n".join("        " + c for c in calls) + f"\n        reply: {res.final_text[:200]!r}", flush=True)
    shutil.rmtree(ws, ignore_errors=True)
    return ok


def main():
    from modules.harness import config
    from modules import model_tiers
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="")
    ap.add_argument("--ctx", type=int, default=0)
    ap.add_argument("--penalty", type=float, default=1.0)
    ap.add_argument("--temp", type=float, default=0.2)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--jobs", default="", help="only these, by number: 1,2,4")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    a.model = a.model or model_tiers.first_installed(config.coding_models(), model_tiers.installed_names())
    a.ctx = a.ctx or config.tier_num_ctx("coding")
    print(f"{a.model}  ctx {a.ctx}  penalty {a.penalty}  temp {a.temp}")
    jobs = [JOBS[int(n) - 1] for n in a.jobs.split(",") if n] or JOBS
    good = sum(asyncio.run(one(j, a)) for _ in range(a.runs) for j in jobs)
    print(f"  {good} of {len(jobs) * a.runs}")


if __name__ == "__main__":
    main()
