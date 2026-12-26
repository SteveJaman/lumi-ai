"""The same few days with Lumi and Lux on two versions of the code: you talk with both, a day passes, you start a new chat.

    python scripts/days_compare.py --code <checkout> --stories sessions.json --out new.json [--seed 1] [--only name] [--between 3]

stories: [{"name", "days": [{"talk": [{"who": "host", "text"}]}, ...]}]
Each of your messages is answered through the app's real chat reply, then they go on between themselves for a few lines. Between
days the clock moves on 20 hours and the chat is a new one, as when you press New chat; what they keep about themselves (from
v1.10.3) is written by the app's own look-back over that day's talk. Runs on a copy of the code: never its data, .env or memories.
"""
import argparse
import asyncio
import contextlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def tools():
    import importlib.util
    spec = importlib.util.spec_from_file_location("duo_compare_tools", os.path.join(HERE, "duo_compare.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def story(a) -> None:
    code, dc = os.path.abspath(a.code), tools()
    with open(a.stories, encoding="utf-8") as f:
        st = json.load(f)
    sys.path[:] = [code] + [p for p in sys.path if os.path.abspath(p or ".") != HERE]
    os.chdir(code)
    clock = dc.Clock()
    time.time, time.sleep = clock.time, clock.sleep
    import types
    import constants
    constants.HOST.name = a.host
    import signals as sig_mod
    from modules import claude_handoff, director, duo, hybrid_mode, llm_providers, prompter, router, shadow
    director._from_notes = lambda pid: ""
    claude_handoff.offer_reason = lambda *x, **k: None
    hybrid_mode.model_for = lambda tier, model: model
    try:
        from modules import inner_life
    except ImportError:
        inner_life = None
    calls = []
    real = llm_providers.OllamaClient.chat

    def chat(self, *x, **k):
        k["options"] = {**(k.get("options") or {}), "seed": a.seed * 1000 + len(calls)}
        if os.environ.get("LUMI_TEST_LAYERS") and str(k.get("model", "")).startswith("gemma4"):
            k["options"]["num_gpu"] = int(os.environ["LUMI_TEST_LAYERS"])
        calls.append(k.get("model", ""))
        if os.environ.get("LUMI_TEST_SENT"):
            print("SENT", json.dumps((k.get("messages") or (x[0] if x else []))[-2:], ensure_ascii=False)[-3500:], flush=True)
        return real(self, *x, **k)
    llm_providers.OllamaClient.chat = chat
    memory = types.SimpleNamespace(enabled=True, recall_block=lambda *x, **k: "", recall_memory=lambda *x, **k: [],
                                   get_prompt_injection=lambda: types.SimpleNamespace(text=""))
    sig = sig_mod.Signals()
    sig.memory = memory
    p = prompter.Prompter(sig, [memory])
    p._code_heavy_reason = lambda text: None
    p._turns_since_start = 99
    shadow.set_mode("duo")
    router.route("hello there")
    random.seed(f"{a.seed}:{st['name']}")
    out = {"name": st["name"], "seed": a.seed, "days": []}
    lines = lambda: sum(m.get("role") == "assistant" for m in list(sig.history))     # noqa: E731
    stop_at, real_note = [10 ** 9], director.Scene.note

    def note(self, speaker, *x, **k):
        real_note(self, speaker, *x, **k)
        if lines() >= stop_at[0] and threading.current_thread().name.startswith("duo"):
            duo.stop()
    director.Scene.note = note
    model = duo.talk_model()

    def quiet(limit=60.0):
        t = time.perf_counter()
        while time.perf_counter() - t < limit and (duo.running() or any(x.name.startswith("duo") for x in threading.enumerate())):
            clock.sleep_real(0.05)

    for n, day in enumerate(st["days"]):
        sig.history = []
        director.SCENE.__init__()
        for turn in day["talk"]:
            if turn.get("who", "host") != "host":
                continue
            text = turn["text"]
            sig.history.append({"role": "user", "content": text, "from_host": True})
            p._live_stream, p._reply_posted = None, False
            reply = asyncio.run(p.run_conversational(text))
            if not p._reply_posted:
                prompter._settle_reply(sig.history, p._live_stream, prompter._reply_entry(
                    prompter._strip_list_formatting(prompter._clean_reply(reply)) or "...", ""))
            quiet()
            stop_at[0] = lines() + a.between
            for _ in range(2):
                if lines() >= stop_at[0]:
                    break
                with clock.lock:
                    clock.ahead += 5
                duo.resume(sig, model)
                quiet()
            duo.stop()
            quiet()
        talk = [m for m in list(sig.history) if m.get("role") in ("user", "assistant") and str(m.get("content") or "").strip() not in ("", "...")]
        got = {"lines": [{"who": "host" if m["role"] == "user" else "Lux" if m.get("speaker") == "shadow" else "Lumi", "text": m["content"]} for m in talk]}
        if inner_life and inner_life.enabled():
            t = time.perf_counter()
            inner_life.look_back(talk, a.host)
            got["look_back_s"] = round(time.perf_counter() - t, 1)
            got["kept"] = [{k: x[k] for k in ("who", "kind", "about", "text", "basis", "quote", "before", "times")} for x in inner_life.items()]
        out["days"].append(got)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        with clock.lock:
            clock.ahead += 20 * 3600
    os._exit(0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--code", required=True)
    ap.add_argument("--stories", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--host", default="Sam")
    ap.add_argument("--only", default="")
    ap.add_argument("--between", type=int, default=3, help="lines between themselves after each of your messages")
    ap.add_argument("--inner", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.inner:
        return story(a)
    dc = tools()
    with open(a.stories, encoding="utf-8") as f:
        todo = json.load(f)
    todo = todo.get("stories", todo) if isinstance(todo, dict) else todo
    done = []
    for st in todo:
        if a.only and st["name"] not in a.only.split(","):
            continue
        tmp = tempfile.mkdtemp(prefix="days_compare_")
        try:
            base, spec, part = os.path.join(tmp, "code"), os.path.join(tmp, "story.json"), os.path.join(tmp, "out.json")
            made = dc.copy_code(os.path.abspath(a.code), base)
            with open(spec, "w", encoding="utf-8") as f:
                json.dump(st, f)
            with open(a.out + ".log", "a", encoding="utf-8") as log:
                subprocess.run([sys.executable, os.path.abspath(__file__), "--inner", "--code", base, "--stories", spec, "--out", part, "--seed", str(a.seed),
                                "--host", a.host, "--between", str(a.between)], cwd=base, env=dc.clean_env(), stdout=log, stderr=subprocess.STDOUT)
            with open(part, encoding="utf-8") as f:
                done.append({**json.load(f), "code": made["code"], "commit": made["commit"]})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(done, f, ensure_ascii=False, indent=1)
        print(st["name"], [len(d["lines"]) for d in done[-1]["days"]], flush=True)


if __name__ == "__main__":
    with contextlib.suppress(Exception):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
