#!/usr/bin/env python
"""How long you wait after a sentence until the first piece of her answer goes to the voice: a made-up talk of 24 turns with the real
model, in a copy of the code (your chats, memories and settings are never touched, nothing is played or sent anywhere).

    python scripts/voice_delay.py --code . --out delays.json          about a minute

Seconds from "the message is in the chat" to the first word and to the first piece for the voice. What a real turn adds around it is in
data/tasks/latency.jsonl (python -m modules.latency_probe model): your transcript before, the voice service's first sound after.
"""
import argparse
import asyncio
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SAID = ["hey, you around?", "I just got back from the gym", "my legs are done", "what should I eat after that?", "I have rice and eggs",
        "okay, fried rice it is", "do you like cooking?", "what did I say I did today?", "right. my brother is visiting on Saturday",
        "he hates mushrooms", "what could I cook for him?", "that sounds good actually", "did you watch anything lately?", "I started a show about chefs",
        "it's stressful", "why does everybody yell in kitchens?", "fair", "I might take a nap", "wake me if the house burns down",
        "what's 18 percent of 45?", "thanks", "when is my brother coming again?", "I think I'll clean first", "okay, talk later"]


def talk(a):
    sys.path[:] = [os.getcwd()] + [p for p in sys.path if os.path.abspath(p or ".") != HERE]
    import types
    import constants
    constants.HOST.name = "Sam"
    import signals as sig_mod
    from modules import claude_handoff, get_ready, hybrid_mode, prompter, router, shadow
    claude_handoff.offer_reason = lambda *x, **k: None
    hybrid_mode.model_for = lambda tier, model: model
    sig = sig_mod.Signals()
    empty = types.SimpleNamespace(enabled=True, recall_block=lambda *x, **k: "", recall_memory=lambda *x, **k: [], get_prompt_injection=lambda: types.SimpleNamespace(text=""))
    sig.memory = empty
    shadow.set_mode("lumi")
    p = prompter.Prompter(sig, [empty])
    p._turns_since_start = 99
    p._code_heavy_reason = lambda text: None
    router.route("hello there")
    at = {}
    feed, push = prompter._SpokenStream.feed, p._push_to_tts

    def first_word(self, piece):
        at.setdefault("word", time.perf_counter())
        return feed(self, piece)

    def first_piece(text):
        if text.strip():
            at.setdefault("voice", time.perf_counter())
        return push(text)
    prompter._SpokenStream.feed, p._push_to_tts = first_word, first_piece
    sig.history, rows = [], []
    for said in SAID:
        get_ready._lock.acquire()
        get_ready._read(p)                      # she reads the talk while you say your sentence, as with the real mic
        sig.history.append({"role": "user", "content": said, "from_host": True})
        p._live_stream, p._reply_posted = None, False
        at.clear()
        start = time.perf_counter()
        reply = asyncio.run(p.run_conversational(said))
        done = time.perf_counter()
        if not p._reply_posted:
            prompter._settle_reply(sig.history, p._live_stream, prompter._reply_entry(prompter._clean_reply(reply) or "...", ""))
        rows.append({"said": said, "got": reply, "word": round(at.get("word", done) - start, 3), "voice": round(at.get("voice", done) - start, 3), "all": round(done - start, 3)})
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    os._exit(0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--code", default=".")
    ap.add_argument("--out", required=True)
    ap.add_argument("--anyway", action="store_true", help="also while something runs full screen")
    ap.add_argument("--inner", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    a.out = os.path.abspath(a.out)
    if a.inner:
        return talk(a)
    sys.path.insert(0, HERE)
    import duo_compare
    duo_compare.nobody_is_playing(a.anyway)
    tmp = tempfile.mkdtemp(prefix="voice_delay_")
    try:
        duo_compare.copy_code(os.path.abspath(a.code), os.path.join(tmp, "code"))
        with open(a.out + ".log", "w", encoding="utf-8") as f:
            subprocess.run([sys.executable, os.path.abspath(__file__), "--inner", "--out", a.out], cwd=os.path.join(tmp, "code"),
                           env=duo_compare.clean_env(), stdout=f, stderr=subprocess.STDOUT)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    with open(a.out, encoding="utf-8") as f:
        rows = json.load(f)
    for k in ("word", "voice", "all"):
        v = sorted(r[k] for r in rows)
        print(f"{k:6s} median {statistics.median(v):.2f} s   95% {v[int(round(.95 * (len(v) - 1)))]:.2f} s   ({len(v)} turns)")


if __name__ == "__main__":
    main()
