"""
Live subtitles, measured: plays recorded clips into the real engine at real speed (nothing comes out of the speakers) and
reports what a viewer would see and what it cost.

    python scripts/subtitle_bench.py <folder> [--set tune|held] [--mix ja,vi] [--clips 6] [--mode bilingual] [--minutes 0] [--noise wav --snr 10] [--game]

<folder> holds fleurs/<language>/index.json as scripts/subtitle_bench.py --help-data describes (Google FLEURS, CC BY 4.0): clips
with a file name, a sentence id and the written sentence. `tune` is each language's first 20 sentences, `held` the rest: change
settings against the first, report the second.
"""
import argparse
import json
import os
import sys
import threading
import time

import numpy as np
import psutil

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
CODES = {"en": "en_us", "ja": "ja_jp", "vi": "vi_vn", "zh": "cmn_hans_cn", "ko": "ko_kr", "es": "es_419", "fr": "fr_fr", "de": "de_de"}
RATE = 16000


def clips(folder, lang, part, n):
    import soundfile as sf
    d, seen, out = os.path.join(folder, "fleurs", CODES[lang]), set(), []
    for c in json.load(open(os.path.join(d, "index.json"), encoding="utf-8"))["clips"]:
        if c["id"] not in seen:
            seen.add(c["id"])
            out.append(c)
    for c in (out[:20] if part == "tune" else out[20:])[:n]:
        audio, rate = sf.read(os.path.join(d, c["file"]), dtype="float32")
        assert rate == RATE
        yield c, audio / max(0.05, float(np.abs(audio).max())) * 0.6


class Played:
    """Stands in for the sound card: 0.2 s of the recording every 0.2 s."""
    own_voice_left_out = True

    def __init__(self, audio):
        self.audio, self.at, self.start = audio, 0, time.perf_counter()

    def read(self, wait=0.2):
        n = int(RATE * wait)
        time.sleep(max(0.0, self.start + (self.at + n) / RATE - time.perf_counter()))
        out, self.at = self.audio[self.at:self.at + n], self.at + n
        return out if len(out) else np.zeros(n, dtype=np.float32)

    def close(self):
        pass


def ollama():
    out = []
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() in ("llama-server.exe", "ollama_llama_server.exe", "ollama.exe", "llama-server"):
            out.append(p)
    return out


def used(procs):
    t = m = 0
    for p in procs:
        try:
            c = p.cpu_times()
            t += c.user + c.system
            m += p.memory_info().rss
        except psutil.Error:
            pass
    return t, m / 1e6


def main():
    import faulthandler
    if os.environ.get("BENCH_DUMP"):
        faulthandler.dump_traceback_later(int(os.environ["BENCH_DUMP"]))
    a = argparse.ArgumentParser()
    a.add_argument("folder")
    a.add_argument("--set", default="tune")
    a.add_argument("--mix", default="ja")
    a.add_argument("--clips", type=int, default=6)
    a.add_argument("--mode", default="bilingual")
    a.add_argument("--understand", default="")
    a.add_argument("--to", default="en")
    a.add_argument("--minutes", type=float, default=0)
    a.add_argument("--noise")
    a.add_argument("--snr", type=float, default=10)
    a.add_argument("--game", action="store_true")
    a.add_argument("--show", type=int, default=6)
    a.add_argument("--json")
    o = a.parse_args()
    from modules import app_audio, live_translate as lt, subtitle_models as models
    langs = o.mix.split(",")
    rows = [list(clips(o.folder, l, o.set, o.clips)) if l != "-" else [] for l in langs]
    order = [(l, *c) for l, r in zip(langs, rows) for c in r] if len(langs) < 3 else [(l, *r[i]) for i in range(o.clips) for l, r in zip(langs, rows) if i < len(r)]
    parts, spans, t = [np.zeros(RATE)], [], 1.0
    for lang, c, audio in order:
        spans.append((t, t + len(audio) / RATE, lang, c))
        parts += [audio, np.zeros(int(0.8 * RATE))]
        t += len(audio) / RATE + 0.8
    audio = np.concatenate(parts + [np.zeros(2 * RATE)]).astype(np.float32)
    if o.noise:
        import soundfile as sf
        n, r = sf.read(o.noise, dtype="float32", always_2d=True)
        n = np.interp(np.arange(0, len(n) / r, 1 / RATE), np.arange(len(n)) / r, n.mean(1)).astype(np.float32)
        n = np.resize(n, len(audio) if order else 60 * RATE)
        if order:
            loud = lambda x: float(np.sqrt((x[np.abs(x) > 0.01] ** 2).mean()))
            audio = audio + n * loud(audio) / loud(n) * 10 ** (-o.snr / 20)
        else:
            audio = n
    if o.minutes:
        audio = np.tile(audio, int(np.ceil(o.minutes * 60 * RATE / len(audio))))[:int(o.minutes * 60 * RATE)]
    lt.STATE = os.path.join(os.environ.get("TEMP", "."), f"subtitle_bench_{os.getpid()}.json")
    if o.game:
        lt.playing = lambda s=None: True
    me = psutil.Process()
    before = me.memory_info().rss / 1e6
    done, first, seen, events = [], {}, set(), [0]

    def emit(event, p):
        events[0] += 1
        if event != "translate_line" or p.get("gone"):
            return
        now = time.perf_counter()
        if p["id"] not in seen:
            seen.add(p["id"])
            first[p["id"]] = now
        if p["done"]:
            done.append((now, p))
    tr = lt.Translator(None, emit)
    tr.set = lt._clean({"mode": o.mode, "understand": [x for x in o.understand.split(",") if x], "to": o.to})
    if o.mode != "original":
        models.translate("Hello.", "vi", [])                                 # loaded now, not on the first line
    source = Played(audio)
    app_audio.open_source = lambda *x: source
    t0 = time.perf_counter()
    tr.start()
    while tr.state == "loading":
        time.sleep(0.02)
    load = time.perf_counter() - t0
    source.start = began = time.perf_counter()
    cpu, seconds = used([me])[0], len(audio) / RATE
    wcpu = used(ollama())[0]
    most, samples, stop = 0.0, [], threading.Event()
    while time.perf_counter() - began < seconds + 4:
        rss = me.memory_info().rss / 1e6
        most = max(most, rss)
        samples.append((round(time.perf_counter() - began), round(rss - before)))
        if tr.state != "on":
            print("stopped:", tr.state, tr.error)
            break
        time.sleep(0.5 if seconds < 600 else 10)
    wall = time.perf_counter() - began
    mine, words = used([me])[0] - cpu, used(ollama())[0] - wcpu
    words_mb = used(ollama())[1]
    tr.stop()
    from rapidfuzz.distance import Levenshtein
    import re
    import unicodedata

    def norm(s, l):
        s = "".join(c if unicodedata.category(c)[0] in "LNM" else " " for c in unicodedata.normalize("NFKC", s).lower())
        return list("".join(s.split())) if l in ("ja", "zh", "ko") else s.split()
    score, said = {}, {}
    if not o.minutes:
        for now, p in done:                                                  # each line belongs to the sentence it was said in
            at = now - began - p["ms"] / 1000 - 0.2
            best = min(range(len(spans)), key=lambda i: 0 if spans[i][0] <= at <= spans[i][1] + 0.3 else min(abs(at - spans[i][0]), abs(at - spans[i][1])), default=None)
            if best is not None:
                said.setdefault(best, []).append(p)
        for i, (s, e, lang, c) in enumerate(spans):
            ps = said.get(i, [])
            r, h = norm(c.get("raw") or c.get("text"), lang), norm(" ".join(p["text"] for p in ps), lang)
            d = score.setdefault(lang, [0, 0, 0, 0])
            d[0] += Levenshtein.distance(r, h)
            d[1] += len(r)
            d[2] += sum(p["lang"] == lang for p in ps)
            d[3] += len(ps)
    mid = lambda v: sorted(v)[len(v) // 2] if v else None
    high = lambda v: sorted(v)[int(len(v) * 0.9)] if v else None
    firsts = [ms for k, ms in tr.took if k == "first"]
    outs = [ms for k, ms in tr.took if k == "translated"]
    whole = [p["ms"] for _, p in done if p["out"]]
    heard = [p["ms"] for _, p in done if not p["out"]]
    cores = psutil.cpu_count()
    out = {"mix": o.mix, "set": o.set, "mode": o.mode, "game": o.game, "seconds": round(seconds), "load_s": round(load, 1), "lines": len(done), "translated": len(whole),
           "error_%": {l: round(100 * d[0] / max(1, d[1]), 1) for l, d in score.items()}, "language": {l: f"{d[2]}/{d[3]}" for l, d in score.items()},
           "first_words_ms": [mid(firsts), high(firsts)], "translation_starts_ms": [mid(outs), high(outs)], "translated_ms": [mid(whole), high(whole)], "original_ms": [mid(heard), high(heard)],
           "cpu_%_of_pc": {"speech": round(100 * mine / wall / cores, 2), "translator": round(100 * words / wall / cores, 2)},
           "ram_mb": {"speech": round(me.memory_info().rss / 1e6 - before), "peak": round(most - before), "ollama_total": round(words_mb)}, "messages": events[0]}
    if o.minutes:
        out["ram_over_time"] = samples[::max(1, len(samples) // 12)]
    print(json.dumps(out, ensure_ascii=False))
    for _, p in done[:o.show]:
        print(f"  [{p['lang']}] {p['text']}\n       {p['out']}" + ("   (unsure)" if p["unsure"] else ""))
    if o.json:
        json.dump({**out, "rows": [p for _, p in done]}, open(o.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    try:
        os.remove(lt.STATE)
    except OSError:
        pass
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
