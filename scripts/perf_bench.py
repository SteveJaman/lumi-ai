"""Measure Lumi: idle cost, start-up, reflexes, models, a graded question set and screen looks.

    python scripts/perf_bench.py idle  [--seconds 30]      the running Lumi, every child process and Ollama
    python scripts/perf_bench.py import                    import time and memory of main.py, and of a speech worker
    python scripts/perf_bench.py reflex                    direct commands, maths, routing: median and p95 in ms
    python scripts/perf_bench.py llm   --models a,b        load, first token, tokens/s, VRAM (cold and warm)
    python scripts/perf_bench.py iq    --models a,b[+think]  the graded set (tests/fixtures/perf_iq.json)
    python scripts/perf_bench.py vision                    capture, change check, encode
      --host http://127.0.0.1:11434   another Ollama       --label name   saves data/tasks/perf/<label>.json

Totals include Ollama and the Island: nothing expensive is left out. `rss` counts shared pages once per
process, so a tree's sum is an upper bound; `private` is what Windows has reserved for it. See docs/performance.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "data", "tasks", "perf")
IQ = os.path.join(ROOT, "tests", "fixtures", "perf_iq.json")


def stats(ms):
    ms = sorted(ms)
    return {"n": len(ms), "median": round(statistics.median(ms), 3), "p95": round(ms[min(len(ms) - 1, int(len(ms) * .95))], 3),
            "max": round(ms[-1], 3)}


# ── idle ──
def tree():
    """{group: [Process]}: Lumi's main.py with everything under it, and Ollama with its model runners."""
    import psutil
    groups = {"lumi": [], "island": [], "ollama": []}
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            name, cmd = (p.info["name"] or "").lower(), p.info["cmdline"] or []
            if name.startswith("python") and any(os.path.basename(c) == "main.py" for c in cmd[1:3]):
                groups["lumi"].append(p)
                for c in p.children(recursive=True):
                    kin = [c] + c.parents()
                    island = any("lumi-island" in k.name().lower() for k in kin)
                    groups["island" if island else "lumi"].append(c)
            elif name.startswith(("ollama", "llama-server")):
                groups["ollama"].append(p)
        except psutil.Error:
            continue
    return groups


def gpu_by_pid(seconds=3):
    """{pid: % of the busiest engine type} from Windows' own counters (nvidia-smi has no per-process figure here)."""
    if sys.platform != "win32":
        return {}
    ps = (r"$s=(Get-Counter '\GPU Engine(*)\Utilization Percentage' -SampleInterval %d -MaxSamples 1 -EA SilentlyContinue)"
          r".CounterSamples; $s | ? CookedValue -gt 0 | %% { $_.InstanceName+'='+$_.CookedValue.ToString([cultureinfo]::InvariantCulture) }" % seconds)
    out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout
    by = {}
    for pid, eng, v in re.findall(r"pid_(\d+)_.*?engtype_([^=\r\n]*)=([\d.]+)", out):
        by.setdefault(int(pid), {}).setdefault(eng, 0.0)
        by[int(pid)][eng] += float(v)
    return {p: max(e.values()) for p, e in by.items()}


def idle(seconds):
    import psutil
    g, n = tree(), psutil.cpu_count()
    procs = [(k, p) for k, ps in g.items() for p in ps]
    first = {p.pid: sum(p.cpu_times()[:2]) for _, p in procs}
    t = time.time()
    gpu = [gpu_by_pid(max(1, int(seconds / 3) - 1)) for _ in range(3)]
    left = seconds - (time.time() - t)
    if left > 0:
        time.sleep(left)
    span, res = time.time() - t, {}
    for k, p in procs:
        try:
            m = p.memory_info()
            r = res.setdefault(k, {"processes": 0, "cpu_pct": 0.0, "rss_mb": 0, "private_mb": 0, "gpu_pct": 0.0, "threads": 0})
            r["processes"] += 1
            r["threads"] += p.num_threads()
            r["cpu_pct"] += (sum(p.cpu_times()[:2]) - first[p.pid]) / span / n * 100
            r["rss_mb"] += m.rss / 1e6
            r["private_mb"] += getattr(m, "private", m.vms) / 1e6
            r["gpu_pct"] += statistics.mean(x.get(p.pid, 0.0) for x in gpu)
        except psutil.Error:
            continue
    tot = {f: sum(r[f] for r in res.values()) for f in ("processes", "threads", "cpu_pct", "rss_mb", "private_mb", "gpu_pct")}
    return {k: {f: round(v, 2) for f, v in r.items()} for k, r in {**res, "total": tot}.items()}


# ── start-up ──
_PROBE = ("import time,psutil,sys;p=psutil.Process();t=time.time();{0};m=p.memory_info();"
          "print('@@',time.time()-t,m.rss/1e6,getattr(m,'private',m.vms)/1e6,len(sys.modules))")


def imports():
    from modules import speech_workers
    out = {}
    for name, code in (("main", "import main"), ("speech worker", speech_workers.PROBE)):
        runs = []
        for _ in range(3):
            r = subprocess.run([sys.executable, "-c", _PROBE.format(code)], capture_output=True, text=True, cwd=ROOT)
            runs.append([float(x) for x in r.stdout.split("@@")[1].split()])
        out[name] = {"first_s": round(runs[0][0], 2), "warm_s": round(min(x[0] for x in runs[1:]), 2),
                     "rss_mb": round(runs[-1][1]), "private_mb": round(runs[-1][2]), "modules": int(runs[-1][3])}
    return out


# ── reflexes ──
def reflex():
    from modules import firefox_control, quick_math, router
    def run(fn, texts, n=200):
        ms = []
        for i in range(n):
            t = time.perf_counter()
            fn(texts[i % len(texts)])
            ms.append((time.perf_counter() - t) * 1000)
        return stats(ms)
    cmds = ["pause the video", "go back ten seconds", "scroll down", "next tab", "mute", "what do you think about cats?"]
    return {"direct command": run(lambda s: firefox_control.direct_command(s), cmds),
            "exact maths": run(quick_math.solve, ["what is 48 * 365?", "17% of 2340", "tell me a story", "sqrt(1764) + 12"]),
            "route by pattern": run(router.by_pattern, ["hey", "latest news on nvidia", "write a python function", "prove that 2 is prime"]),
            "is a game in front": run(lambda s: __import__("modules.automation_stop", fromlist=["x"]).fullscreen_foreground(), [""])}


# ── models ──
def _post(host, path, body, **kw):
    import requests
    r = requests.post(host + path, json=body, timeout=300, **kw)
    r.raise_for_status()
    return r


def ask(host, model, messages, think=False, options=None, tools=None, fmt=None, keep="2m"):
    """(text, tool calls, timings) with the first token timed by streaming."""
    body = {"model": model, "messages": messages, "stream": True, "keep_alive": keep,
            "options": {"num_ctx": 8192, "temperature": 0, "seed": 7, **(options or {})}}
    if think is not None:
        body["think"] = think
    if tools:
        body["tools"] = tools
    if fmt:
        body["format"] = fmt
    t, first, text, calls, last = time.perf_counter(), None, [], [], {}
    with _post(host, "/api/chat", body, stream=True) as r:
        for line in r.iter_lines():
            if not line:
                continue
            c = json.loads(line)
            m = c.get("message") or {}
            if first is None and (m.get("content") or m.get("tool_calls")):
                first = time.perf_counter() - t
            text.append(m.get("content") or "")
            calls += m.get("tool_calls") or []
            if c.get("done"):
                last = c
    ev = (last.get("eval_duration") or 1) / 1e9
    return "".join(text), calls, {"ttft_s": round(first or 0, 3), "total_s": round(time.perf_counter() - t, 3), "tokens": last.get("eval_count", 0),
                                  "tok_s": round(last.get("eval_count", 0) / ev, 1), "prompt_tokens": last.get("prompt_eval_count", 0),
                                  "load_s": round((last.get("load_duration") or 0) / 1e9, 2)}


def unload_all(host):
    import requests
    for m in requests.get(host + "/api/ps", timeout=5).json().get("models", []):
        _post(host, "/api/generate", {"model": m["name"], "keep_alive": 0})
    for _ in range(40):
        if not requests.get(host + "/api/ps", timeout=5).json().get("models"):
            return
        time.sleep(.25)


def llm(host, models, ctx):
    import requests
    system = "You are a helpful companion. " + " ".join(f"Rule {i}: stay kind, brief and honest about item {i}." for i in range(150))
    out = {}
    for model in models:
        unload_all(host)
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": "Tell me about the ocean in about 120 words."}]
        o = {"num_ctx": ctx, "num_predict": 160}
        think = False if any(k in model for k in ("qwen3",)) else None
        cold = ask(host, model, msgs, think, o)[2]
        ps = next((m for m in requests.get(host + "/api/ps", timeout=5).json()["models"] if m["name"].startswith(model)), {})
        warm = [ask(host, model, msgs[:1] + [{"role": "user", "content": q}], think, o)[2]
                for q in ("Tell me about mountains.", "Tell me about rivers.", "Tell me about deserts.")]
        out[model] = {"cold_ttft_s": cold["ttft_s"], "load_s": cold["load_s"], "warm_ttft_s": round(statistics.median(w["ttft_s"] for w in warm), 3),
                      "tok_s": round(statistics.median(w["tok_s"] for w in warm), 1), "prompt_tokens": cold["prompt_tokens"],
                      "size_gb": round(ps.get("size", 0) / 1e9, 2), "vram_gb": round(ps.get("size_vram", 0) / 1e9, 2)}
        print(model, out[model], flush=True)
    unload_all(host)
    return out


# ── the graded set ──
def grade(item, text, calls):
    kind, want = item["check"], item["want"]
    low = re.sub(r"[*_`]", "", text).strip()
    if kind == "number":                       # the last number in the answer
        got = re.findall(r"-?\d[\d,]*(?:\.\d+)?", low)
        return bool(got) and abs(float(got[-1].replace(",", "")) - want) < 1e-6
    if kind == "word":                         # any of these, as a whole word, in the last line
        last = (low.splitlines() or [""])[-1].lower()
        return any(re.search(rf"\b{re.escape(w.lower())}\b", last) for w in want)
    if kind == "has":
        return all(any(o.lower() in low.lower() for o in w.split("|")) for w in want)
    if kind == "exact":
        return low.rstrip(".!").lower() == want.lower()
    if kind == "json":
        try:
            m = re.search(r"\{.*\}", low, re.S)
            return json.loads(m.group(0)) == want
        except (AttributeError, ValueError):
            return False
    if kind == "tool":
        fns = [c["function"] for c in calls]
        return bool(fns) and fns[0]["name"] == want[0] and all(str(v).lower() in json.dumps(fns[0]["arguments"]).lower() for v in want[1:])
    if kind == "no_tool":
        return not calls and bool(low)
    if kind == "python":                       # the item's own asserts, in a separate interpreter
        m = re.search(r"```(?:python)?\s*(.*?)```", text, re.S)
        try:
            r = subprocess.run([sys.executable, "-I", "-c", (m.group(1) if m else text) + "\n" + want], capture_output=True, timeout=10)
            return r.returncode == 0
        except subprocess.TimeoutExpired:
            return False
    raise ValueError(kind)


def iq(host, models):
    with open(IQ, encoding="utf-8") as f:
        data = json.load(f)
    out = {}
    for spec in models:
        model, _, mode = spec.partition("+")
        think = True if mode == "think" else (False if any(k in model for k in ("qwen3",)) else None)
        unload_all(host)
        by, wrong, times = {}, [], []
        ask(host, model, [{"role": "user", "content": "hi"}], think, {"num_predict": 1})
        for it in data["items"]:
            msgs = [{"role": "system", "content": data["system"]}, {"role": "user", "content": it["q"]}]
            tools = data["tools"] if it["check"] in ("tool", "no_tool") else None
            try:
                text, calls, tm = ask(host, model, msgs, think, {"num_predict": 3000 if think else 600}, tools)
                ok = grade(it, text, calls)
            except Exception as e:             # noqa: BLE001 - a model that can't do it scores 0 there
                text, ok, tm = f"{type(e).__name__}: {e}", False, {"total_s": 0}
            by.setdefault(it["area"], []).append(ok)
            times.append(tm["total_s"])
            if not ok:
                wrong.append({"q": it["q"][:80], "got": text[-160:], "calls": [c["function"] for c in calls] if "calls" in dir() and calls else []})
        n = sum(map(len, by.values()))
        out[spec] = {"score": sum(map(sum, by.values())), "of": n, "areas": {a: f"{sum(v)}/{len(v)}" for a, v in by.items()},
                     "median_s": round(statistics.median(times), 2), "total_s": round(sum(times), 1), "wrong": wrong}
        print(spec, {k: v for k, v in out[spec].items() if k != "wrong"}, flush=True)
    unload_all(host)
    return out


# ── vision ──
def vision():
    from modules import screen_context
    cap = []
    for _ in range(12):
        t = time.perf_counter()
        jpg = screen_context.grab_jpeg()
        cap.append((time.perf_counter() - t) * 1000)
    return {"capture + resize + jpeg": stats(cap), "jpeg_kb": round(len(jpg) / 1e3)}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["idle", "import", "reflex", "llm", "iq", "vision"])
    a.add_argument("--seconds", type=int, default=30)
    a.add_argument("--models", default="")
    a.add_argument("--host", default="http://127.0.0.1:11434")
    a.add_argument("--ctx", type=int, default=8192)
    a.add_argument("--label", default="")
    v = a.parse_args()
    models = [m for m in v.models.split(",") if m]
    run = {"idle": lambda m: idle(v.seconds), "import": lambda m: imports(), "reflex": lambda m: reflex(), "vision": lambda m: vision(),
           "llm": lambda m: llm(v.host, m, v.ctx), "iq": lambda m: iq(v.host, m)}[v.what]
    failed = 0
    for part in ([[m] for m in models] or [[]]):        # one model at a time, saved as it finishes
        try:
            r = run(part)
        except Exception as e:                          # noqa: BLE001 - the other models still get measured
            print(f"{part or v.what}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            failed = 1
            continue
        print(json.dumps(r, indent=1, ensure_ascii=False), flush=True)
        save(v.label, v.what, r)
    sys.exit(failed)


def save(label, what, r):
    if label:
        os.makedirs(OUT, exist_ok=True)
        p = os.path.join(OUT, label + ".json")
        old = {}
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                old = json.load(f)
        old.setdefault(what, {}).update(r)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(old, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
