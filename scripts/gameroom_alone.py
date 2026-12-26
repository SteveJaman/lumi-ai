"""What the sisters do in the Game Room when nobody asks them, with the real model (docs/game-room-evaluation.md).

    python scripts/gameroom_alone.py --out E:/somewhere --minutes 30          matches they start themselves
    python scripts/gameroom_alone.py --out E:/somewhere --night trivia,wordle  a Game Night of these games

The waits between two matches of their own (20 to 50 minutes) are skipped with a pretend clock; everything else is the real thing.
Records go to a file in --out, never to Lumi's own. Afterwards the switch is turned off and nothing may start any more.
"""

import argparse
import json
import os
import sys
import time
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--minutes", type=float, default=30)
    p.add_argument("--night", default="", help="games of a Game Night, instead of matches of their own")
    p.add_argument("--players", default="lumi,lux,medium")
    a = p.parse_args()
    from modules import duo_settings, gaming_mode, resource_governor
    from modules.gameroom import auto, mind, night, room, settings, store
    os.makedirs(a.out, exist_ok=True)
    store.PATH, settings.PATH = os.path.join(a.out, "matches.db"), os.path.join(a.out, "settings.json")
    settings.save({"commentary": "some", "voice": False, "autonomous": not a.night, "invites": False})
    room.speed, night.BREAK_S = 0.15, 4.0
    gaming_mode.is_enabled, duo_settings.talking, resource_governor.mode = lambda: False, lambda: True, lambda: "normal"
    asked, real = [], mind.ask

    def ask(messages, tokens, temperature=0.7, think=False):
        got = real(messages, tokens, temperature, think)
        text = messages[-1]["content"] if isinstance(messages[-1]["content"], str) else "(picture)"
        if "GAME:" in text or "YES or NO" in text:
            asked.append({"asked": text[-900:], "got": got})
        return got
    mind.ask = ask
    r = room.Room(signals=SimpleNamespace(last_message_time=0, history=[], tts_queue=None))
    began, skipped, seen = time.time(), 0.0, []
    if a.night:
        n = night.shared(r)
        n.start({"games": a.night.split(","), "players": [{"who": w} if w in ("lumi", "lux") else {"who": "bot", "level": w} for w in a.players.split(",")], "how": "rounds"},
                {"pid": "test", "name": "Sam"})
        while n.data["status"] != "over" and time.time() - began < a.minutes * 60:
            time.sleep(1)
        print(json.dumps({k: n.data[k] for k in ("status", "score", "champion", "results")}), flush=True)
    else:
        h = auto.Host(r, clock=lambda: time.time() + skipped)
        while time.time() - began < a.minutes * 60:
            if not r.playing():
                skipped += 60
            did = h.tick()
            if did:
                print(f"{(time.time() - began) / 60:.1f} min: {did}", flush=True)
            time.sleep(0.5)
        settings.save({"autonomous": False})
        for m in r.live():
            if m.looping:
                m.pause("the test's time was up")
        count = len(r.matches)
        for _ in range(200):
            skipped += 600
            h.tick()
        print(f"switched off: {len(r.matches) - count} matches started in {200 * 600 / 3600:.0f} pretend hours", flush=True)
    with open(os.path.join(a.out, "talk.txt"), "w", encoding="utf-8") as f:
        for m in sorted(r.matches.values(), key=lambda m: m.created):
            moves = [q for q in store.moves(m.id) if q["how"] in ("own", "helped", "fumble", "lent")]
            row = {"game": m.game.id, "players": m.names(), "status": m.status, "again": m.stats.get("again", 0), "ending": m.ending() if m.status == "over" else m.pause_why,
                   "her_moves": len(moves), "random": sum(q["how"] in ("fumble", "lent") for q in moves), "refused": m.stats.get("illegal", 0)}
            seen.append(row)
            print(json.dumps(row), flush=True)
            f.write(f"\n==== {m.game.name}: {', '.join(m.names())}\n")
            f.writelines(f"{q['name']}: {q['text']}\n" if q["kind"] == "talk" else f"    {q['text']}\n" for q in m.lines)
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"matches": seen, "decisions": asked}, f, indent=1)
    r.close()


if __name__ == "__main__":
    main()
