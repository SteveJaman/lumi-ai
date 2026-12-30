"""Measure Future Sight (modules/master_duel, modules/master_duel_app.py) against its targets.

    python scripts/future_sight_bench.py [--runs 30] [--json out.json]

Synthetic data only: drawn pictures, made-up card names, boards built here from the built-in rule data.
No game, no window search, no screen capture, no model, no network, no graphics card. Your data/ files are
not read or changed: everything goes to a temporary folder. Frame rate loss is not measured (it needs the
game). See docs/future-sight/PERFORMANCE_REPORT.md.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
MADE_UP_CARDS = 13000       # about the size of a full card database
PRINTS = 200                # art fingerprints in one zone

# name, target, unit
TARGETS = {"ram": ("RAM added", 250, "MB"), "workers": ("Workers when off", 0, ""),
           "cached": ("Cached lookup", 10, "ms"), "recognition": ("Recognition per changed region", 200, "ms"),
           "state": ("State update", 50, "ms"), "replan": ("Replan P95", 500, "ms"),
           "deadline": ("Hard deadline (slowest answer)", 2000, "ms"),
           "cached_full": ("Cached combo, 13,000-card database", 10, "ms"),
           "card_name": ("Cached card name, 13,000 cards", 10, "ms"),
           "first_look": ("First look (starts OCR)", 200, "ms")}

WORDS = ("amber basil cedar delta ember flint grove harbor iris juniper kestrel lumen marsh nettle onyx "
         "pewter quill raven sable thistle umber violet willow yarrow zephyr").split()

DECK_MAIN = {"maliss_march_hare": 3, "backup_ignister": 3, "cynet_mining": 3, "maliss_white_rabbit": 1,
             "maliss_dormouse": 1, "maliss_chessy_cat": 1, "wizard_ignister": 1, "achichi_ignister": 1,
             "bystial_magnamhut": 1, "bystial_druiswurm": 1, "gold_sarcophagus": 1, "maliss_underground": 1,
             "maliss_gwc_06": 1, "maliss_mtp_07": 1, "maliss_tb_11": 1, "code_of_soul": 1, "ash_blossom": 3,
             "droll_and_lock_bird": 2, "infinite_impermanence": 3, "dominus_impulse": 3,
             "mulcharmy_fuwalos": 3, "cyberse_code_magician": 3}
DECK_EXTRA = ("maliss_hearts_crypter", "maliss_white_binder", "allied_code_talker", "cyberse_wicckid",
              "splash_mage", "link_decoder", "haggard_lizardose", "transcode_talker", "linguriboh",
              "sp_little_knight", "accesscode_talker", "firewall_dragon", "link_spider",
              "salamangreat_almiraj", "heatsoul")


def stats(ms):
    ms = sorted(ms)
    return {"n": len(ms), "median": round(statistics.median(ms), 2),
            "p95": round(ms[min(len(ms) - 1, int(len(ms) * .95))], 2), "max": round(ms[-1], 2)}


def timed(fn, *args, **kwargs):
    began = time.perf_counter()
    out = fn(*args, **kwargs)
    return (time.perf_counter() - began) * 1000, out


def made_up_cards(n=MADE_UP_CARDS):
    rng = random.Random(1)
    return {f"made_up_{i}": {"id": f"made_up_{i}", "kind": "monster",
                             "name": f"{rng.choice(WORDS)} {rng.choice(WORDS)} {i}".title()} for i in range(n)}


# ── synthetic pictures ──
def art(seed, size=(200, 200)):
    from PIL import Image
    rng = random.Random(seed)
    small = Image.frombytes("RGB", (8, 8), bytes(rng.randrange(256) for _ in range(192)))
    return small.resize(size, Image.Resampling.BILINEAR)


def words(text, region):
    """Drawn at the region's own size, so the letters are not squashed."""
    from PIL import Image, ImageDraw, ImageFont

    from modules.master_duel.perception import regions
    _, _, w, h = regions.DEFAULTS[region]
    size = round(w * 1280), round(h * 720)
    if region.startswith("lp:"):
        image = Image.new("RGB", size, (110, 110, 110))
        ImageDraw.Draw(image).text((3, size[1] // 2), text, anchor="lm",
                                   font=ImageFont.truetype("arialbd.ttf", 32), fill="white", stroke_width=1)
        return image
    image = Image.new("RGB", size, (20, 20, 30))
    ImageDraw.Draw(image).text((6, size[1] // 2), text, anchor="lm",
                               font=ImageFont.load_default(size=round(size[1] * 0.65)), fill=(240, 240, 240))
    return image


class Screen:
    """Stands in for the window: a picture drawn here."""

    def __init__(self):
        from PIL import Image
        self.frame = Image.new("RGB", (1280, 720), (10, 40, 20))

    def grab(self):
        return self.frame.copy()

    def paste(self, name, image):
        from modules.master_duel.perception import regions
        left, top, width, height = regions.picture(*self.frame.size)
        x, y, w, h = regions.DEFAULTS[name]
        at = (left + round(x * width), top + round(y * height))
        self.frame.paste(image.resize((round((x + w) * width) - round(x * width),
                                       round((y + h) * height) - round(y * height))), at)


# ── memory, in a process of its own ──
def ram_child():
    """Printed as JSON. The baseline is Python with what Lumi has loaded anyway."""
    import psutil

    from modules import company, optional_apps  # noqa: F401  (Lumi has these already)
    me = psutil.Process()

    def mb():
        info = me.memory_info()
        return info.rss / 2**20, getattr(info, "peak_wset", info.rss) / 2**20

    base = mb()[0]
    threads = threading.active_count()
    from modules import master_duel_app as M
    from modules.master_duel import solver
    from modules.master_duel.perception import ocr, recognize, regions
    from modules.master_duel.perception.watcher import Watcher
    out = {"threads_after_import": threading.active_count() - threads, "children_after_import": len(me.children()),
           "import_mb": mb()[0] - base}
    cards = M.maliss.CARDS
    reader = ocr.WindowsOcr() if sys.platform == "win32" else None
    screen = Screen()
    prints = recognize.Fingerprints(None)
    for i in range(PRINTS):
        prints.learn("monster:0:0", art(i), f"made_up_{i}")
    watcher = Watcher({**made_up_cards(), **cards}, enabled=True, capture=screen, ocr=reader, prints=prints,
                      regions=dict(regions.DEFAULTS))
    for name, image in (("detail_name", words("Amber Raven 5", "detail_name")), ("lp:0", words("8000", "lp:0")),
                        ("monster:0:0", art(3))):
        screen.paste(name, image)
    screen.paste("lp:1", words("8000", "lp:1"))
    watcher.step()
    seen = watcher.step()
    if not seen.board or (reader and not reader.running):
        watcher.disable()
        raise RuntimeError("The memory fixture did not start the reader.")
    out["watching_mb"] = mb()[0] - base
    state = M.GameState(deck_known=True)
    for cid in ("maliss_white_rabbit", "maliss_march_hare", "backup_ignister", "cynet_mining", "ash_blossom"):
        state.add(cid, "hand")
    for cid, n in DECK_MAIN.items():
        for _ in range(n):
            state.add(cid, "deck")
    for cid in DECK_EXTRA:
        state.add(cid, "extra")
    solver.solve(cards, state, M.maliss.GOALS)
    out["peak_mb"] = max(mb()[1] - base, out["watching_mb"])
    worker = 0.0
    for child in me.children(recursive=True):
        try:
            worker += child.memory_info().rss / 2**20
        except psutil.Error:
            pass
    out["ocr_worker_mb"] = worker
    watcher.disable()
    print(json.dumps(out))


def ram():
    run = subprocess.run([sys.executable, os.path.abspath(__file__), "--ram-child"], capture_output=True,
                         text=True, check=True, cwd=ROOT, timeout=180)
    out = json.loads(run.stdout.strip().splitlines()[-1])
    out["total_mb"] = out["peak_mb"] + out["ocr_worker_mb"]
    return {k: round(v, 1) for k, v in out.items()}


# ── the helper, pointed at a temporary folder ──
class Idle:
    def step(self):
        return None

    def disable(self):
        pass


def sandbox(folder):
    os.environ.pop("LUMI_OPTIONAL_APPS", None)
    from modules import master_duel_app as M
    from modules import optional_apps as O
    O.STATE = os.path.join(folder, "apps.json")
    M.SETTINGS = os.path.join(folder, "md.json")
    M.knowledge.DEFAULT_PATH = Path(folder) / "none.db"
    M._make_watcher = Idle
    return M


def workers(M):
    import psutil

    def threads():
        return sum(t.name == "master-duel" and t.is_alive() for t in threading.enumerate())

    children = len(psutil.Process().children(recursive=True))
    query = "what's my line with this hand?"
    M.turn_note(query, [{"role": "user", "content": query, "from_host": True}])
    never_on = threads() + len(psutil.Process().children(recursive=True)) - children
    M.set_enabled(True)
    on_no_mode = threads()
    M.set_mode("practice")
    watching = threads()
    worker = M._now.thread
    began = time.perf_counter()
    M.set_enabled(False)
    worker.join(10)
    return {"never_switched_on": never_on, "on_without_mode": on_no_mode, "watching": watching,
            "after_off": threads() + len(psutil.Process().children(recursive=True)) - children, "stop_ms": round((time.perf_counter() - began) * 1000, 1)}


def recognition(M, runs):
    if sys.platform != "win32":
        return {"error": "OCR needs Windows"}
    from modules.master_duel.perception import ocr, recognize, regions
    from modules.master_duel.perception.watcher import Watcher
    cards = {**made_up_cards(), **M.maliss.CARDS}
    screen, prints = Screen(), recognize.Fingerprints(None)
    for i in range(PRINTS):
        prints.learn("monster:0:0", art(i), f"made_up_{i}")
    watcher = Watcher(cards, enabled=True, capture=screen, ocr=ocr.WindowsOcr(), prints=prints,
                      regions=dict(regions.DEFAULTS))

    def change(name, image):
        """The time of the look that reads it: every region hashed, the changed one read."""
        screen.paste(name, image)
        watcher.step()
        return timed(watcher.step)

    try:
        screen.paste("lp:1", words("8000", "lp:1"))
        cold, first = change("lp:0", words("8000", "lp:0"))
        if not first.board or not watcher._ocr.running:
            raise RuntimeError("The recognition fixture did not start the reader.")     # starts the OCR worker, reads every region
        rng = random.Random(2)
        out = {"first_look_ms": round(cold, 1)}
        ms, right = {k: [] for k in ("name", "lp", "phase", "zone_art")}, {k: 0 for k in ("name", "lp", "phase", "zone_art")}
        for i in range(runs):
            cid = f"made_up_{rng.randrange(MADE_UP_CARDS)}"
            took, seen = change("detail_name", words(cards[cid]["name"], "detail_name"))
            ms["name"].append(took)
            right["name"] += bool(seen.inspected and seen.inspected[0] == cid)
            value = 7900 - 100 * i
            took, seen = change("lp:0", words(str(value), "lp:0"))
            ms["lp"].append(took)
            right["lp"] += seen.lp.get(0) == value
            label = ("DP", "BP")[i % 2]                 # the short label: the region is narrow
            took, seen = change("phase", words(label, "phase"))
            ms["phase"].append(took)
            right["phase"] += seen.phase == ("draw", "battle")[i % 2]
            card = rng.randrange(PRINTS)
            screen.paste("monster:0:0", art(10_000 + i))    # something else first, so it is a change
            watcher.step()
            watcher.step()
            took, seen = change("monster:0:0", art(card))
            ms["zone_art"].append(took)
            found = seen.zones.get("monster:0:0")
            right["zone_art"] += bool(found and found[0] == f"made_up_{card}")
        out.update({k: {**stats(v), "recognised": right[k]} for k, v in ms.items()})
    finally:
        watcher.disable()
    return out


def helper_board(M):
    """The helper as it is while watching: a deck, a hand, and a board read from the screen."""
    M._now.forget()
    cards = M.maliss.CARDS
    text = "\n".join(f"{n} {cards[c]['name']}" for c, n in DECK_MAIN.items())
    M.set_deck(text + "\n" + "\n".join(f"1 {cards[c]['name']}" for c in DECK_EXTRA))
    M._now.hand = ["maliss_white_rabbit", "maliss_march_hare", "backup_ignister", "cynet_mining", "ash_blossom"]
    M._now.seen_at = time.time()
    M._now.board = True


def state_update(M, runs):
    from modules.master_duel.perception.watcher import Observation
    helper_board(M)
    apply_ms, total_ms = [], []
    zones = [f"{z}:{p}:{s}" for z in ("monster", "spell") for p in (0, 1) for s in range(5)]
    for i in range(runs * 4):
        ids = ("maliss_dormouse", "maliss_chessy_cat") if i % 2 else ("maliss_chessy_cat", "")
        seen = Observation(lp={0: 8000 - i, 1: 8000}, phase="main1",
                           zones={name: (ids[n % 2], 1.0) for n, name in enumerate(zones)})
        a, _ = timed(M._now.reconciler.apply, seen)
        b, _ = timed(lambda: M._board().key())
        apply_ms.append(a)
        total_ms.append(a + b)
    return {"apply_20_zones_ms": stats(apply_ms), "apply_and_rebuild_ms": stats(total_ms)}


def cached_lookup(M, runs, folder):
    helper_board(M)
    M.analyse()
    out = {"built_in_ms": stats([timed(M.analyse)[0] for _ in range(runs)])}
    path = Path(folder) / "big.db"
    db = M.knowledge.KnowledgeDB(path)
    db.import_json({"source": "made up", "retrieved": "2026-01-01", "cards": list(made_up_cards().values())})
    db.close()
    M.knowledge.DEFAULT_PATH = path
    M._now.cache = (None, None)
    M.analyse()
    name = made_up_cards()["made_up_0"]["name"]
    M.lookup(name)
    out["card_name_ms"] = stats([timed(M.lookup, name)[0] for _ in range(runs)])
    out["full_database_ms"] = stats([timed(M.analyse)[0] for _ in range(min(runs, 10))])
    M.knowledge.DEFAULT_PATH = Path(folder) / "none.db"
    return out


def positions(cards, n):
    """Seeded boards: a five-card hand, a few legal plays, then a reported interruption."""
    from modules.master_duel import rules
    from modules.master_duel.state import GameState
    main = [c for c, k in DECK_MAIN.items() for _ in range(k)]
    starters = ("maliss_white_rabbit", "maliss_dormouse", "maliss_underground", "gold_sarcophagus", "cynet_mining")
    for seed in range(n):
        rng = random.Random(seed)
        deck = list(main)
        hand = [starters[seed % len(starters)]]
        deck.remove(hand[0])
        rng.shuffle(deck)
        hand, deck = hand + deck[:4], deck[4:]
        state = GameState(deck_known=True)
        for zone, ids in (("hand", hand), ("deck", deck), ("extra", DECK_EXTRA)):
            for cid in ids:
                state.add(cid, zone)
        for _ in range(1 + seed % 6):
            actions = rules.legal_actions(cards, state)
            if not actions:
                break
            state = rules.perform(cards, state, rng.choice(actions))
            if state.chain and not rules.pending_mandatory(cards, state):
                state = rules.resolve_chain(cards, state)
        monsters = [c.uid for c in state.monsters() if c.position == "faceup"]
        kind = "negate_monster" if monsters and seed % 2 else "droll"
        if not rules.pending_mandatory(cards, state):
            state = rules.interrupt(cards, state, kind, uid=monsters[-1] if kind == "negate_monster" else None)
        yield state


def replan(M, runs):
    from modules.master_duel import solver
    cards, goals = M.maliss.CARDS, M.maliss.GOALS
    full, short, same, stopped, lines = [], [], 0, {}, 0
    for state in positions(cards, runs):
        took, result = timed(solver.solve, cards, state, goals)
        quick, early = timed(solver.solve, cards, state, goals, deadline_s=0.5)
        full.append(took)
        short.append(quick)
        stopped[result["stopped"]] = stopped.get(result["stopped"], 0) + 1
        lines += bool(result["lines"])
        best = [r["lines"][0].score if r["lines"] else None for r in (result, early)]
        same += best[0] == best[1]
    return {"solve_ms": stats(full), "stopped": stopped, "positions_with_a_line": lines,
            "with_0.5s_deadline_ms": stats(short), "same_best_score_at_0.5s": f"{same}/{len(full)}"}


def answer(M, runs):
    """A question with nothing cached, as turn_note asks it: the lines, then the retry with one negated."""
    helper_board(M)
    cards = M.maliss.CARDS
    took = []
    hands = [[c.card_id for c in s.at("hand") if c.card_id] for s in positions(cards, runs)]
    big = [list(DECK_MAIN)[:10]]                    # ten different cards: many choices at once
    for hand in big + hands:
        M._now.hand, M._now.cache = hand, (None, None)
        took.append(timed(M.analyse)[0])
    return stats(took)


def measure(runs):
    with tempfile.TemporaryDirectory() as folder:
        M = sandbox(folder)
        out = {"ram": ram(), "workers": workers(M)}
        M.set_enabled(True)
        out["recognition"] = recognition(M, runs)
        out["state"] = state_update(M, runs)
        out["cached"] = cached_lookup(M, runs, folder)
        out["replan"] = replan(M, runs)
        out["answer_ms"] = answer(M, min(runs, 20))
        M.stop()
    return out


def verdicts(out):
    """(metric, measured value) for each target; None when it could not be measured."""
    rec = out["recognition"]
    kinds = [rec[k]["p95"] for k in ("name", "lp", "phase", "zone_art") if k in rec]
    w = out["workers"]
    return {"ram": out["ram"]["total_mb"],
            "workers": w["never_switched_on"] + w["after_off"],
            "cached": out["cached"]["built_in_ms"]["p95"],
            "recognition": max(kinds) if kinds else None,
            "state": out["state"]["apply_and_rebuild_ms"]["p95"],
            "replan": out["replan"]["solve_ms"]["p95"],
            "deadline": max(out["replan"]["solve_ms"]["max"], out["answer_ms"]["max"]),
            "cached_full": out["cached"]["full_database_ms"]["p95"],
            "card_name": out["cached"]["card_name_ms"]["p95"],
            "first_look": rec.get("first_look_ms")}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=int, default=30, help="samples per measurement")
    ap.add_argument("--json", help="also write every number here")
    ap.add_argument("--ram-child", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.ram_child:
        return ram_child()
    if args.runs < 1:
        ap.error("--runs must be at least 1")
    out = measure(args.runs)
    out["machine"] = {"python": platform.python_version(), "system": platform.platform(),
                      "processor": platform.processor(), "runs": args.runs}
    print(json.dumps(out, indent=2))
    print(f"\n{'Metric':<36}{'Measured':>12}{'Target':>12}  Result   (times are P95, deadline is the slowest)")
    for key, value in verdicts(out).items():
        label, target, unit = TARGETS[key]
        result = "not run" if value is None else "met" if value <= target else "MISSED"
        shown = "-" if value is None else f"{value:g} {unit}".strip()
        print(f"{label:<36}{shown:>12}{f'{target} {unit}'.strip():>12}  {result}")
    print(f"{'Frame rate loss':<36}{'-':>12}{'-':>12}  not measured")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2)


if __name__ == "__main__":
    main()
