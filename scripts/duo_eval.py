"""Let Lumi and Lux talk with the real local model and measure how it went (docs/conversation-evaluation.md).

    python scripts/duo_eval.py --minutes 60 --out talk.json [--topic "..."] [--silent-room]

Runs the real Duo engine against Ollama in this process, beside nothing: no chat history, settings,
memories or voice of yours are read or written. A stand-in voice "plays" each sentence for as long as
it would take to say, so listening while thinking, cutting in and gaps are timed as they'd be heard.
Unless --silent-room, a stand-in host joins in, talks over them once in a while, and things happen on
a pretend screen. Everything pretend is marked in the output file.
"""
import argparse
import collections
import json
import os
import queue
import statistics
import sys
import tempfile
import threading
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

CHARS_PER_S = 15.0
HOST_SAYS = ["What are you two on about?", "I think Lux is right this time.", "Lumi, what would you do instead?",
             "Okay but which of you would survive a week without wifi?", "I just got back with noodles.",
             "Tell me something you both agree on.", "Lux, be nice.", "That's actually funny.",
             "What did I miss?", "Can we talk about music instead?"]
MOMENTS = [("game", "high", "Minecraft: the player fell into lava", .8), ("music", "track", "now playing: a slow city pop song", .5),
           ("screen", "changed", "a code editor: the tests all passed", .6), ("game", "normal", "Minecraft: found a diamond", .6),
           ("screen", "changed", "a web page about deep sea fish", .55), ("system", "job", "an agent job failed: sort the photos", .6)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=1.0)
    ap.add_argument("--topic", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("--out", default="duo_eval.json")
    ap.add_argument("--silent-room", action="store_true")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    os.chdir(ROOT)
    os.environ.update(LUMI_SHADOW="1", LUMI_DUO_STREAM="1", LUMI_TOM="1", LUMI_NEWS_BRIEFING="0")
    from modules import director, duo, duo_settings, gaming_mode, perception, persona_state, shadow
    from modules import room_manager as rm

    tmp = tempfile.mkdtemp(prefix="duo_eval_")               # nothing of yours is touched
    shadow.STATE_PATH = os.path.join(tmp, "shadow.json")
    shadow._hooks.update(push=None, vts=None)
    director.USED_PATH = os.path.join(tmp, "topics.json")
    duo_settings.PATH = os.path.join(tmp, "duo.json")
    persona_state.STATE_DIR = tmp
    director._from_notes = lambda pid: ""
    duo._recall = lambda *x, **k: ""
    gaming_mode.is_enabled = lambda: False
    shadow.set_mode("duo")
    if a.model:
        duo.talk_model = lambda fallback="": a.model

    t0 = time.time()
    now = lambda: round(time.time() - t0, 2)                 # noqa: E731
    log, calls = [], {"n": 0, "s": 0.0}
    from modules import llm_providers
    real = llm_providers.chat_sync

    def counted(*x, **k):
        s = time.time()
        try:
            return real(*x, **k)
        finally:
            calls["n"] += 1
            calls["s"] += time.time() - s
    llm_providers.chat_sync = counted

    sig = types.SimpleNamespace(history=[], tts_queue=queue.Queue(), AI_speaking=False, speech_epoch=0, terminate=False,
                                save_history=lambda: None, AI_thinking=False, human_speaking=False, tts_enabled=True)
    heard_at = []

    def voice():                                             # the stand-in voice
        while not sig.terminate:
            try:
                item = sig.tts_queue.get(timeout=0.1)
            except queue.Empty:
                sig.AI_speaking = False
                continue
            d, i, epoch = getattr(item, "delivery", None), getattr(item, "part", 0), sig.speech_epoch
            if d is not None and d.skip(i):
                d.dropped(i)
                continue
            sig.AI_speaking = True
            if d is not None:
                d.playing(i)
            start, end = now(), time.time() + max(0.5, len(str(item)) / CHARS_PER_S)
            while time.time() < end and sig.speech_epoch == epoch:
                time.sleep(0.03)
            whole = sig.speech_epoch == epoch
            if d is not None:
                (d.played if whole else d.dropped)(i)
            heard_at.append((start, now(), getattr(item, "speaker", "")))
            if sig.tts_queue.empty():
                sig.AI_speaking = False
    threading.Thread(target=voice, daemon=True).start()
    sig.tts_instance = types.SimpleNamespace(enabled=True, overlay=lambda s, speaker, volume=.5: log.append((now(), "sound", speaker, s)))

    note = director.Scene.note

    def noted(self, sp, text, kind="", topic=""):
        log.append((now(), "line", sp, text, kind, topic))
        return note(self, sp, text, kind, topic)
    director.Scene.note = noted

    def interrupt():                                         # what talking over them does (TTS.interrupt)
        from modules import heard
        sig.speech_epoch += 1
        while not sig.tts_queue.empty():
            sig.tts_queue.get_nowait()
        heard.cut_open(sig)

    model = duo.talk_model()
    duo.banter(sig, model, a.topic, minutes=max(1, a.minutes))
    end, host, moment = t0 + a.minutes * 60, 0, 0
    next_host, next_moment = t0 + 95, t0 + 50
    while time.time() < end:
        time.sleep(0.25)
        if duo.resume_due(sig) and director.SCENE.active():
            duo.resume(sig, model)
        if a.silent_room:
            continue
        if time.time() > next_moment:
            src, kind, text, sal = MOMENTS[moment % len(MOMENTS)]
            perception.note(src, kind, f"{text} ({moment + 1})", salience=sal)
            log.append((now(), "moment", src, text))
            moment, next_moment = moment + 1, time.time() + 170
        if time.time() > next_host:
            said = HOST_SAYS[host % len(HOST_SAYS)]
            if host % 2 and sig.AI_speaking:
                interrupt()
                log.append((now(), "cut", "host", ""))
            sig.history.append({"role": "user", "content": said, "from_host": True})
            duo.stop()
            rm.ROOM.note_line("user", said)
            director.SCENE.note("user", said)
            log.append((now(), "host", "host", said))
            first = duo.named(said) if hasattr(duo, "named") else ""
            who = first if first in ("lumi", "shadow") else ("lumi", "shadow")[host % 2]
            duo._spawn((sig, model, [director.Move(who, "answer", f"{duo._host()} just said: \"{said}\". Answer them.",
                        target="User", turn=rm.REPLY)], duo._start(), sig.speech_epoch, duo._users(sig), None), False)
            host, next_host = host + 1, time.time() + 210
    duo.stop(end_session=True)
    sig.terminate = True

    lines = [x for x in log if x[1] == "line" and x[2] in duo.NAMES]
    texts = [x[3] for x in lines]
    gaps = [b[0] - p[1] for p, b in zip(heard_at, heard_at[1:]) if b[2] != p[2]]
    who = [x[2] for x in lines]
    ws = [director.words(t) for t in texts]
    thirds = [ws[i * len(ws) // 3:(i + 1) * len(ws) // 3] for i in range(3)]
    grams = collections.Counter(g for w in ws for g in {tuple(w[i:i + 5]) for i in range(len(w) - 4)})
    result = {
        "model": model, "minutes": round((time.time() - t0) / 60, 1), "lines": len(lines),
        "by": dict(collections.Counter(duo.NAMES[w] for w in who)),
        "same_sister_again": sum(x == y for x, y in zip(who, who[1:])),
        "kinds": dict(collections.Counter(x[4] for x in lines).most_common()),
        "topics": [x[5] for x in lines if x[5]],
        "words_per_line": round(statistics.mean(map(len, ws)), 1) if ws else 0,
        "distinct_word_share_by_third": [round(len({x for w in t for x in w}) / max(1, sum(map(len, t))), 3) for t in thirds],
        "lines_with_a_repeated_5_word_run": sum(any(grams[tuple(w[i:i + 5])] > 1 for i in range(len(w) - 4)) for w in ws),
        "exact_repeats": len(texts) - len(set(texts)),
        "gap_between_sisters_s": {"median": round(statistics.median(gaps), 2), "p90": round(sorted(gaps)[int(len(gaps) * .9)], 2),
                                  "max": round(max(gaps), 2)} if gaps else {},
        "longest_silence_s": round(max((b[0] - p[1] for p, b in zip(heard_at, heard_at[1:])), default=0), 1),
        "model_calls": calls["n"], "model_seconds": round(calls["s"], 1), "log": log,
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in result.items() if k != "log"}, ensure_ascii=False, indent=1))
    for x in log if a.minutes <= 3 else []:
        print(x[0], *x[1:])


if __name__ == "__main__":
    main()
