"""One question at a time to Lumi or Lux through the app's real chat reply, in any version of the code, so two versions
take exactly the same test (docs/history/intelligence-evaluation-1.10.2.md).

    python scripts/chat_compare.py --code <checkout> --rows rows.json --out new.json [--seed 1] [--models http://127.0.0.1:11500]

rows: [{"id", "persona": "lumi"|"lux", "facts": [what she remembers], "history": [{"who": "host"|"lumi"|"lux", "text"}], "ask",
        "must_any": [words, one has to be there], "must_not": [words]}]
Runs on a copy of the checkout's code: never its data, .env or memories. The words are a first look only; the answers are for reading.
"""
import argparse
import asyncio
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

LAYERS = lambda model: {"num_gpu": int(os.environ["LUMI_TEST_LAYERS"])} if os.environ.get("LUMI_TEST_LAYERS") and model.startswith("gemma4") else {}     # noqa: E731
HERE = os.path.dirname(os.path.abspath(__file__))


def grade(row, text):
    low = " ".join(re.sub(r"\[[^\]]*\]", " ", text or "").lower().replace("\u2019", "'").split())
    has = lambda w: bool(re.search(rf"(?<!\w){re.escape(str(w).lower())}(?!\w)", low))     # noqa: E731
    wrong = [f"said {w}" for w in row.get("must_not") or [] if has(w)]
    if row.get("must_any") and not any(has(w) for w in row["must_any"]):
        wrong.append("missing " + " / ".join(map(str, row["must_any"])))
    return wrong or ([] if low else ["empty"])


def duo_compare_own(row):
    """row["own"]: [{"who", "kind", "about", "text", "days"}] they already keep about themselves; an older version has nowhere for it."""
    with contextlib.suppress(ImportError):
        from modules import inner_life
        inner_life.clear()
        for x in row.get("own") or []:
            inner_life.add(x["who"], x["kind"], x["about"], x["text"], basis="played" if x["kind"] == "joke" else "meant", now=time.time() - 86400 * x.get("days", 1))


def ask_all(a):
    code = os.path.abspath(a.code)
    with open(a.rows, encoding="utf-8") as f:
        rows = json.load(f)
    sys.path[:] = [code] + [p for p in sys.path if os.path.abspath(p or ".") != HERE]
    os.chdir(code)
    if a.models:
        import importlib.util
        spec = importlib.util.spec_from_file_location("duo_compare_tools", os.path.join(HERE, "duo_compare.py"))
        tools = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tools)
        tools.second_server(a.models)
    import types
    import constants
    constants.HOST.name = a.host
    import signals as sig_mod
    from modules import claude_handoff, hybrid_mode, llm_providers, prompter, router, shadow
    claude_handoff.offer_reason = lambda *x, **k: None
    hybrid_mode.model_for = lambda tier, model: model
    calls, sent, drafts = [], [], []
    real = llm_providers.OllamaClient.chat

    def chat(self, *x, **k):
        k["options"] = {**(k.get("options") or {}), "seed": a.seed * 1000 + len(calls), **LAYERS(k.get("model", ""))}
        calls.append(k.get("model", ""))
        sent.append(k.get("messages") or (x[0] if x else []))
        r = real(self, *x, **k)
        drafts.append(getattr(r, "content", ""))
        return r
    llm_providers.OllamaClient.chat = chat
    router.route("hello there")
    out = []
    for row in rows:
        lux = row.get("persona", "lumi") in ("lux", "shadow")
        facts = row.get("facts") or []
        block = "\n".join([f"{'Lux' if lux else 'Lumi'} remembers these relevant details:"] + [f"- {f}" for f in facts] + ["End of memory recall."]) if facts else ""
        memory = types.SimpleNamespace(enabled=True, recall_block=lambda *x, _b=block, **k: _b, recall_memory=lambda *x, _f=facts, **k: [{"text": f} for f in _f],
                                       get_prompt_injection=lambda _b=block: types.SimpleNamespace(text=_b))
        sig = sig_mod.Signals()
        sig.memory = memory
        shadow.set_mode("shadow" if lux else "lumi")
        p = prompter.Prompter(sig, [memory])
        p._code_heavy_reason = lambda text: None
        p._turns_since_start = 99
        sig.history = []
        for m in row.get("history") or []:
            who = str(m.get("who") or m.get("role") or m.get("speaker") or "host").lower()
            text = m.get("text") or m.get("content") or ""
            sig.history.append({"role": "assistant", "content": text, **({"speaker": "shadow"} if who in ("lux", "shadow") else {})}
                               if who in ("lumi", "lux", "shadow", "assistant") else {"role": "user", "content": text, "from_host": True})
        sig.history.append({"role": "user", "content": row["ask"], "from_host": True})
        duo_compare_own(row)
        p._live_stream, p._reply_posted, n, t = None, False, len(calls), time.perf_counter()
        reply = asyncio.run(p.run_conversational(row["ask"]))
        took = time.perf_counter() - t
        if not p._reply_posted:
            prompter._settle_reply(sig.history, p._live_stream, prompter._reply_entry(prompter._strip_list_formatting(prompter._clean_reply(reply)) or "...", ""))
        said = [m for m in list(sig.history) if m.get("role") == "assistant"]
        text = str(said[-1]["content"]) if said else ""
        out.append({**row, "got": text, "wrong": grade(row, text), "s": round(took, 2), "models": calls[n:],
                    **({"sent": sent[n:], "drafts": drafts[n:]} if a.sent else {})})
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
    os._exit(0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--code", required=True)
    ap.add_argument("--rows", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--host", default="Sam")
    ap.add_argument("--models", default="")
    ap.add_argument("--sent", action="store_true", help="keep what the model was given and every draft")
    ap.add_argument("--anyway", action="store_true", help="also while something runs full screen")
    ap.add_argument("--inner", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    a.rows, a.out = os.path.abspath(a.rows), os.path.abspath(a.out)
    if a.inner:
        return ask_all(a)
    sys.path.insert(0, HERE)
    import duo_compare
    duo_compare.nobody_is_playing(a.anyway)
    tmp = tempfile.mkdtemp(prefix="chat_compare_")
    base = os.path.join(tmp, "code")
    duo_compare.copy_code(os.path.abspath(a.code), base)
    log = a.out + ".log"
    try:
        with open(log, "w", encoding="utf-8") as f:
            subprocess.run([sys.executable, os.path.abspath(__file__), "--inner", "--code", base, "--rows", a.rows, "--out", a.out, "--seed", str(a.seed),
                            "--host", a.host, "--models", a.models, *(["--sent"] if a.sent else [])], cwd=base, env=duo_compare.clean_env(a.models), stdout=f, stderr=subprocess.STDOUT)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if not os.path.exists(a.out):
        raise SystemExit(open(log, encoding="utf-8", errors="replace").read()[-3000:])
    with open(a.out, encoding="utf-8") as f:
        rows = json.load(f)
    with open(a.rows, encoding="utf-8") as f:
        asked = len(json.load(f))
    if len(rows) < asked:
        print(open(log, encoding="utf-8", errors="replace").read()[-1500:])
        raise SystemExit(f"stopped after {len(rows)} of {asked}")
    by = {}
    for r in rows:
        by.setdefault(r.get("category", ""), []).append(not r["wrong"])
    print(f"{sum(not r['wrong'] for r in rows)}/{len(rows)}", {k: f"{sum(v)}/{len(v)}" for k, v in by.items()}, "median s", sorted(r["s"] for r in rows)[len(rows) // 2])


if __name__ == "__main__":
    with contextlib.suppress(Exception):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
