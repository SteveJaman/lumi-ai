"""Real Game Room matches with the real model, for judging how the sisters play and talk (docs/game-room-evaluation.md).

    python scripts/gameroom_play.py --out E:/somewhere chess:lumi,lux ultimate:lumi,easy*3 trivia:lumi,lux,hard?questions=5

A match is game:players[?option=value&...][*times]; players are lumi, lux, lumi+ (assisted), lumi! (game brain), easy, medium, hard. The matches go
one after another; each is written as <game>-<n>.json (moves, how each was decided, times, everything said) and .txt (to read).
Records go to a file in --out, never to Lumi's own. What is counted: legal at first try, tries, random moves, seconds per
decision, lines said, and the card's memory. A match stopped by --minutes is marked unfinished and never counted as played.
"""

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
os.chdir(ROOT)


def vram():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout
        return [int(x) for x in out.split(",")]
    except Exception:
        return [0, 0]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("matches", nargs="+")
    p.add_argument("--out", required=True)
    p.add_argument("--minutes", type=float, default=30)
    p.add_argument("--talk", default="some", choices=("quiet", "some", "lots"))
    p.add_argument("--watch", default="", help="lumi, lux: comments without playing")
    a = p.parse_args()
    import psutil
    from modules.gameroom import core, mind, room, settings, store
    os.makedirs(a.out, exist_ok=True)
    store.PATH, settings.PATH = os.path.join(a.out, "matches.db"), os.path.join(a.out, "settings.json")
    settings.save({"commentary": a.talk, "voice": False})
    room.speed = 0.15
    calls, real = [], mind.ask

    def ask(messages, tokens, temperature=0.7, think=False):
        t = time.perf_counter()
        got = real(messages, tokens, temperature, think)
        calls.append({"s": round(time.perf_counter() - t, 2), "in": sum(len(m["content"]) if isinstance(m["content"], str) else sum(len(c.get("text", "")) for c in m["content"])
                                                                          for m in messages), "out": len(got), "asked": messages[-1]["content"] if isinstance(messages[-1]["content"], str) else "(with a picture) " + messages[-1]["content"][-1]["text"], "got": got})
        return got
    mind.ask = ask
    r, total, me = room.Room(), [], psutil.Process()
    for spec in a.matches:
        m = re.fullmatch(r"(\w+):([\w+!,]+)(?:\?([^*]*))?(?:\*(\d+))?", spec)
        g = core.game(m[1])
        seats = [{"who": w.rstrip("+!"), "mode": "assist" if w.endswith("+") else "pro" if w.endswith("!") else "own"} if w.rstrip("+!") in ("lumi", "lux") else {"who": "bot", "level": w} for w in m[2].split(",")]
        opts = {}
        for k, v in (x.split("=") for x in (m[3] or "").split("&") if x):
            o = next(o for o in g.options if o.key == k)
            opts[k] = next(c[0] for c in o.choices if str(c[0]) == v)
        for n in range(int(m[4] or 1)):
            calls.clear()
            t, cpu, peak = time.time(), me.cpu_times(), 0
            x = r.start(g.id, seats, None, opts, watching=[w for w in a.watch.split(",") if w], by="test", shuffle=not g.needs_teams and not g.coop and n % 2 == 1)
            while x.looping and time.time() - t < a.minutes * 60:
                time.sleep(0.5)
                peak = max(peak, vram()[0]) if int(time.time()) % 3 == 0 else peak
                if x.status == "paused":
                    break
            finished = x.status == "over"
            if not finished and x.status == "playing":
                x.pause("the test's time was up")
            used = me.cpu_times()
            moves = store.moves(x.id)
            own = [q for q in moves if q["how"] in ("own", "helped", "fumble", "lent")]
            times = x.stats.get("times", [])
            row = {"game": g.id, "players": [f"{s['name']}{' (assisted)' if s.get('mode') == 'assist' else ''}" for s in x.seats], "finished": finished, "why": x.pause_why, "result": x.result,
                   "ending": x.ending() if finished else "unfinished", "minutes": round((time.time() - t) / 60, 1), "moves": len(moves), "her_moves": len(own),
                   "random": sum(q["how"] in ("fumble", "lent") for q in own), "refused": x.stats.get("illegal", 0), "median_s": round(statistics.median(times), 2) if times else None,
                   "worst_s": max(times, default=None), "said": sum(q["kind"] == "talk" for q in x.lines), "calls": len(calls), "vram_mb": peak,
                   "ram_mb": round(me.memory_info().rss / 2 ** 20), "cpu_s": round(used.user + used.system - cpu.user - cpu.system, 1)}
            total.append(row)
            name = f"{g.id}-{sum(q['game'] == g.id for q in total)}"
            with open(os.path.join(a.out, name + ".json"), "w", encoding="utf-8") as f:
                json.dump({**row, "lines": x.lines, "actions": moves, "calls": calls}, f, indent=1)
            with open(os.path.join(a.out, name + ".txt"), "w", encoding="utf-8") as f:
                f.write(f"{g.name}: {', '.join(row['players'])}\n{row['ending']}\n\n")
                f.writelines(f"{q['name']}: {q['text']}\n" if q["kind"] == "talk" else f"    {q['text']}\n" for q in x.lines)
            print(json.dumps({k: v for k, v in row.items() if k not in ("result", "why")}), flush=True)
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(total, f, indent=1)
    r.close()


if __name__ == "__main__":
    main()
