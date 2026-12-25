"""Longer tests for scripts/perf_bench.py: conversations through Lumi's real chat prompt, jobs with several tool steps,
and pictures. Everything about the person in them is made up; nothing is read from or written to her memory."""
import io
import json
import os
import re
import statistics
import sys
import time
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TALK = os.path.join(ROOT, "tests", "fixtures", "perf_talk.json")


def _data():
    with open(TALK, encoding="utf-8") as f:
        return json.load(f)


# ── grading a line of conversation ──
_LIST = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s", re.M)


def grade_line(check, text, names=("Lumi", "Lux")):
    """[] or what is wrong with it. has / hasnt: each entry is alternatives split by |, matched as text."""
    t = re.sub(r"\[[^\]]{1,40}\]", " ", text or "")
    low = " ".join(t.lower().replace("’", "'").split())
    wrong = [f"missing {w}" for w in check.get("has", []) if not any(re.search(rf"(?<!\w){re.escape(o.lower())}(?!\w)", low) for o in w.split("|"))]
    wrong += [f"said {w}" for w in check.get("hasnt", []) if any(re.search(rf"(?<!\w){re.escape(o.lower())}(?!\w)", low) for o in w.split("|"))]
    if not low:
        wrong.append("empty")
    if _LIST.search(t) or "```" in t or "**" in t:
        wrong.append("list or markdown")
    if re.match(rf"\s*(?:{'|'.join(names)})\s*:", t):
        wrong.append("name label")
    if re.search(r"\bas an ai\b|language model|notes for this reply|end of notes|system clock", low):
        wrong.append("out of character")
    if len(low.split()) > check.get("max_words", 90):
        wrong.append("too long")
    return wrong


def _chat_prompter(persona, memories):
    """Her prompt builder with a made-up person behind it: the real rules, persona text and layout, no private data."""
    from modules import prompter as P, shadow, user_profile
    shadow.active, shadow.duo_on = (lambda: persona == "lux"), (lambda: False)
    user_profile.prompt_block = lambda *a, **k: ""
    os.environ["LUMI_TEMPORAL"] = "0"
    for name in ("mood_engine", "curiosity", "live_knowledge", "personas"):
        m = __import__(f"modules.{name}", fromlist=["x"])
        for attr, value in (("cue", ""), ("pending_cue", ""), ("news_block", ""), ("active_custom", None)):
            if hasattr(m, attr):
                setattr(m, attr, lambda *a, _v=value, **k: _v)
    p = P.Prompter.__new__(P.Prompter)
    p.signals = SimpleNamespace(history=[])
    p.agent_mode_enabled = False
    p.session_state = SimpleNamespace(format_injection=lambda: "")
    p.mood_manager = SimpleNamespace(get_injection=lambda: "")
    p._turns_since_start = 99
    block = "\n".join(["Lumi remembers these relevant details:"] + [f"- {m.replace('{host}', P._host_name())}" for m in memories] + ["End of memory recall."]) if memories else ""
    p.modules = [SimpleNamespace(enabled=True, get_prompt_injection=lambda: SimpleNamespace(text=block))]
    return p, P


def talk(host, model, runs=2, think=False, keep=None):
    """Every conversation, turn by turn, with the options chat mode uses. Her own answers stay in the conversation.
    keep: a list that gets every conversation as it went."""
    from scripts.perf_bench import ask, unload_all
    import signals as S
    unload_all(host)
    by, wrong, first, total, cut = {}, [], [], [], 0
    for seed in range(runs):
        for c in _data()["talks"]:
            p, P = _chat_prompter(c.get("persona", "lumi"), c.get("memories", []))
            S._window_start["msg"] = None
            p.signals.history = [dict(m) for m in c.get("before", [])]
            for turn in c["turns"]:
                p.signals.history.append({"role": "user", "content": turn["say"]})
                req = p.conversational_request(turn["say"], tier="sonnet", use_model=model)
                from modules.llm_providers import OllamaClient
                sent = OllamaClient(host).notes_in_place(model, [{k: m[k] for k in ("role", "content")} for m in req["messages"]])
                text, _calls, tm = ask(host, model, sent,
                                       think if re.search("qwen3|gemma4", model) else None, {**req["options"], "num_ctx": 8192, "seed": seed + 1})
                text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
                if req["max_sentences"]:                  # as the chat does: a casual reply stops after a few sentences
                    text = " ".join(re.split(r"(?<=[.!?])\s+", text.strip())[:req["max_sentences"]])
                p.signals.history.append({"role": "assistant", "content": text})
                bad = grade_line(turn, text)
                for area in turn.get("area", c["area"]).split("+"):
                    by.setdefault(area, []).append(not bad)
                if bad:
                    wrong.append({"talk": c["name"], "say": turn["say"][:70], "wrong": bad, "got": text[:240]})
                first.append(tm["ttft_s"])
                total.append(tm["total_s"])
            if keep is not None:
                keep.append({"talk": c["name"], "seed": seed + 1, "lines": [(m["role"], m["content"]) for m in p.signals.history[len(c.get("before", [])):]]})
    n = sum(map(len, by.values()))
    return {"score": sum(map(sum, by.values())), "of": n, "areas": {a: f"{sum(v)}/{len(v)}" for a, v in by.items()},
            "first_word_s": round(statistics.median(first), 2), "whole_reply_s": round(statistics.median(total), 2), "wrong": wrong}


def _step_result(rules, name, args, before=()):
    """What the script answers; a rule with "after" only counts once that tool was called."""
    said = json.dumps(args, ensure_ascii=False).lower()
    for r in rules:
        if r["tool"] == name and r.get("after", name) in {name, *before} and all(str(w).lower() in said for w in r.get("with", [])):
            return r["result"]
    return "Error: nothing found for that. Check the arguments."


def grade_job(job, calls, answer):
    wrong, at = [], 0
    for step in job["must"]:                  # in this order; other calls between are fine
        hit = next((i for i in range(at, len(calls)) if calls[i][0] == step[0] and all(str(w).lower() in json.dumps(calls[i][1], ensure_ascii=False).lower()
                                                                                  for w in step[1:])), None)
        if hit is None:
            wrong.append(f"never did {step}")
        else:
            at = hit + 1
    wrong += [f"called {n}" for n in job.get("never", []) if any(c[0] == n for c in calls)]
    return wrong + grade_line({"has": job.get("says", []), "max_words": 400}, re.sub(r"[*`#]|^\s*(?:[-•]|\d+[.)])\s", " ", answer, flags=re.M))


def jobs(host, model, think=False, ctx=16384):
    """Jobs that need several tool calls, each depending on the last one's result. Tools answer from a script."""
    from scripts.perf_bench import ask, unload_all
    from modules.prompter import _recover_text_tool_calls
    unload_all(host)
    d, ok, wrong, times = _data(), [], [], []
    names = {t["function"]["name"] for t in d["tools"]}
    for job in d["jobs"]:
        msgs = [{"role": "system", "content": d["job_system"]}, {"role": "user", "content": job["ask"]}]
        calls, answer, t = [], "", time.perf_counter()
        for _ in range(10):
            text, got, _tm = ask(host, model, msgs, think if re.search("qwen3|gemma4", model) else None, {"num_ctx": ctx, "num_predict": 1500 if think else 700}, d["tools"])
            if not got:                       # as the harness does: a tool call written as text
                got = [c for c in _recover_text_tool_calls(text) if c["function"]["name"] in names]
            if not got:
                answer = text
                break
            msgs.append({"role": "assistant", "content": text, "tool_calls": got})
            for c in got:
                f = c["function"]
                args = json.loads(f["arguments"]) if isinstance(f["arguments"], str) else f["arguments"]
                calls.append((f["name"], args))
                msgs.append({"role": "tool", "tool_name": f["name"], "content": _step_result(job["results"], f["name"], args, [c[0] for c in calls])})
        bad = grade_job(job, calls, answer)
        times.append(time.perf_counter() - t)
        ok.append(not bad)
        if bad:
            wrong.append({"job": job["name"], "wrong": bad, "calls": calls, "got": answer[-240:]})
    return {"score": sum(ok), "of": len(ok), "median_s": round(statistics.median(times), 1), "wrong": wrong}


# ── pictures, drawn here so the answers are known ──
def _pictures():
    from PIL import Image, ImageDraw, ImageFont

    def font(size):
        try:
            return ImageFont.truetype("arial.ttf", size)
        except OSError:
            return ImageFont.load_default(size)

    def page(draw, w=1280, h=720, bg="white"):
        im = Image.new("RGB", (w, h), bg)
        draw(ImageDraw.Draw(im))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=88)
        return b.getvalue()

    def error(d):
        d.rectangle((340, 220, 940, 500), fill="#f3f3f3", outline="#888", width=2)
        d.rectangle((340, 220, 940, 262), fill="#0a5dc2")
        d.text((356, 228), "Backup Manager", font=font(22), fill="white")
        d.text((370, 300), "Error 0x80070070: There is not enough space", font=font(24), fill="black")
        d.text((370, 336), "on drive D: to finish the backup.", font=font(24), fill="black")
        for x, t in ((600, "Retry"), (760, "Cancel")):
            d.rectangle((x, 430, x + 130, 474), fill="white", outline="#555", width=2)
            d.text((x + 32, 438), t, font=font(22), fill="black")

    def bars(d):
        d.text((80, 30), "Coffees sold per day", font=font(34), fill="black")
        for i, (n, v) in enumerate((("Mon", 40), ("Tue", 65), ("Wed", 30), ("Thu", 90), ("Fri", 75))):
            x = 140 + i * 210
            d.rectangle((x, 640 - v * 5, x + 120, 640), fill="#3b82c4")
            d.text((x + 38, 640 - v * 5 - 40), str(v), font=font(30), fill="black")
            d.text((x + 28, 652), n, font=font(30), fill="black")

    def shapes(d):
        for x, y in ((120, 120), (420, 420), (900, 140), (1050, 480)):
            d.ellipse((x, y, x + 120, y + 120), fill="#d02020")
        for x, y in ((280, 160), (680, 460), (640, 120)):
            d.rectangle((x, y, x + 120, y + 120), fill="#1f8f3f")

    def table(d):
        rows = (("Flight", "To", "Gate", "Departs"), ("LX204", "Zurich", "B12", "14:05"), ("DL881", "Boston", "C7", "14:40"),
                ("KE036", "Seoul", "F3", "15:10"), ("BA228", "London", "E19", "17:55"))
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                d.text((120 + c * 270, 100 + r * 100), cell, font=font(38), fill="black")

    def code(d):
        for i, line in enumerate(("def average(numbers):", "    total = 0", "    for n in numbers:", "        total += n",
                                  "    return total / len(number)", "", "print(average([4, 8, 6]))",
                                  "NameError: name 'number' is not defined")):
            d.text((60, 60 + i * 64), line, font=font(34), fill="#f07070" if "Error" in line else "#e8e8e8")

    def receipt(d):
        for i, (a, b) in enumerate((("Bread", "3.20"), ("Milk", "2.75"), ("Apples", "4.10"), ("Cheese", "6.45"))):
            d.text((380, 120 + i * 80), a, font=font(40), fill="black")
            d.text((800, 120 + i * 80), b, font=font(40), fill="black")
        d.text((380, 500), "Paid in cash", font=font(34), fill="black")

    return {"error": page(error), "bars": page(bars), "shapes": page(shapes), "table": page(table),
            "code": page(code, bg="#1e1e1e"), "receipt": page(receipt)}


def look(host, model):
    from scripts.perf_bench import ask, unload_all
    import base64
    unload_all(host)
    pics = {k: base64.b64encode(v).decode() for k, v in _pictures().items()}
    ok, wrong, times = [], [], []
    for q in _data()["pictures"]:
        text, _c, tm = ask(host, model, [{"role": "user", "content": q["ask"], "images": [pics[q["picture"]]]}],
                           False if re.search("qwen3|gemma4", model) else None, {"num_predict": 300})
        bad = grade_line({"has": q["has"], "hasnt": q.get("hasnt", []), "max_words": 400}, re.sub(r"[*`]|^\s*(?:[-•]|\d+[.)])\s", " ", text, flags=re.M))
        ok.append(not bad)
        times.append(tm["total_s"])
        if bad:
            wrong.append({"picture": q["picture"], "ask": q["ask"], "wrong": bad, "got": text[-200:]})
    return {"score": sum(ok), "of": len(ok), "median_s": round(statistics.median(times), 2), "wrong": wrong}
