"""A guided test of how well Lumi hears you, with your own microphone, speakers and room. About six minutes.

    python scripts/mic_guide.py [--out folder] [--device N] [--her clip.wav]

It says what to do, one step at a time: read a few sentences, whisper, talk over music, say "stop" while she's talking. What it
measures is her own hearing: the same speech models, echo canceller and stop-word rule the app uses (modules/mic_input.py,
modules/duplex.py). Nothing leaves this PC. The recordings go in the folder you see at the end, so you can listen or delete them;
the summary holds only numbers and what she understood. Close Lumi or switch her mic off first, so she doesn't answer you.
"""
import argparse
import difflib
import json
import os
import queue
import re
import statistics
import sys
import time
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
RATE, FRAME = 16000, 512

READ = ["Lumi, what should I cook tonight with eggs and rice?", "Remind me to call the dentist on Thursday at three.",
        "I actually thought the second movie was better than the first.", "No wait, I meant the blue one, not the green one.",
        "Lux, you're cheating again and you know it.", "It took me fifteen minutes to find my keys this morning."]
WHISPER = ["Can you turn the music down a little?", "I think everybody else is asleep."]
OVER_MUSIC = ["Hey Lumi, who sings this song?", "I left the window open in the kitchen."]
THINK = "So I was thinking about, um, the trip, and maybe we could go by train instead"
STEPS = 7


def words(t):
    return re.sub(r"[^a-z0-9' ]+", " ", (t or "").lower()).split()


def right(said, heard):
    """Share of the words you read that she got, in order."""
    a, b = words(said), words(heard)
    return sum(m.size for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()) / max(1, len(a))


class Mic:
    def __init__(self, device):
        import pyaudio
        self.pa, self.q = pyaudio.PyAudio(), queue.Queue()
        self.stream = self.pa.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, input_device_index=device,
                                   frames_per_buffer=FRAME, stream_callback=self._in)

    def _in(self, data, *_):
        self.q.put((time.time(), data))
        return None, 0

    def take(self, seconds):
        while not self.q.empty():
            self.q.get_nowait()
        out, end = [], time.time() + seconds
        while time.time() < end:
            out.append(self.q.get(timeout=3)[1])
        return b"".join(out)

    def until_enter(self, most=20.0):
        """From now until you press Enter."""
        import msvcrt
        while msvcrt.kbhit():
            msvcrt.getwch()
        while not self.q.empty():
            self.q.get_nowait()
        out, end = [], time.time() + most
        while time.time() < end:
            out.append(self.q.get(timeout=3)[1])
            if msvcrt.kbhit() and msvcrt.getwch() in "\r\n":
                break
        return b"".join(out)


def level(pcm):
    import numpy as np
    x = np.frombuffer(pcm, np.int16).astype(np.float32)
    return round(float(20 * np.log10(np.sqrt((x ** 2).mean() + 1e-3) / 32768)), 1) if len(x) else -99.0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(os.path.expanduser("~"), "Documents", "Lumi mic test"))
    ap.add_argument("--device", type=int, default=None, help="the microphone's number (scripts/check_mics.py lists them)")
    ap.add_argument("--her", default="", help="a clip of her voice, about 8 s, for the steps where you talk over her")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    import numpy as np
    from modules import speech_workers
    speech_workers.light_whisper()
    from faster_whisper import WhisperModel
    from modules import duplex, mic_input
    print("Loading her ears...")
    final = mic_input.final_model()
    small, big = WhisperModel("tiny.en", device="cpu", compute_type="int8"), WhisperModel(final, device="cpu", compute_type="int8")

    def hear(model, pcm):
        x = pcm if hasattr(pcm, "dtype") else np.frombuffer(pcm, np.int16).astype(np.float32)
        t = time.perf_counter()
        seg, _ = model.transcribe(x / 32768.0, language="en", beam_size=1, temperature=0.0, condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in seg), round(time.perf_counter() - t, 2)

    def keep(name, pcm):
        with wave.open(os.path.join(a.out, name + ".wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE), w.writeframes(pcm)

    mic = Mic(a.device)
    res = {"when": time.strftime("%Y-%m-%d %H:%M"), "final_model": final, "read": [], "stop": [], "her_alone": []}
    try:
        input(f"\n1 of {STEPS}. The room. Press Enter, then stay quiet for 5 seconds. ")
        quiet = mic.take(5)
        keep("room", quiet)
        res["room_db"] = level(quiet)
        print(f"   The room is at {res['room_db']} dB.")

        def reading(step, title, lines, tag):
            input(f"\n{step} of {STEPS}. {title} Press Enter to begin. ")
            for i, line in enumerate(lines):
                print(f'\n   Read this aloud, then press Enter:\n   "{line}"')
                pcm = mic.until_enter()
                keep(f"{tag}_{i + 1}", pcm)
                got, took = hear(big, pcm)
                fast, _ = hear(small, pcm)
                r = {"how": tag, "said": line, "heard": got, "right": round(right(line, got), 2), "small_right": round(right(line, fast), 2),
                     "db_over_room": round(level(pcm) - res["room_db"], 1), "took_s": took}
                res["read"].append(r)
                print(f"   She heard: {got}   ({r['right']:.0%})")
        reading(2, "Six sentences, the way you'd say them to her.", READ, "normal")
        reading(3, "Two sentences, whispered.", WHISPER, "whispered")
        reading(4, "Put some music on at your usual volume. Two sentences over it.", OVER_MUSIC, "over_music")

        input(f"\n5 of {STEPS}. Thinking out loud. Say this slowly, with real pauses where the commas are, then press Enter when you've finished:"
              f'\n   "{THINK}"\n   Turn the music off, then press Enter to begin. ')
        pcm = mic.until_enter(30)
        keep("thinking", pcm)
        x = np.frombuffer(pcm, np.int16).astype(np.float32)
        x = x[: len(x) // FRAME * FRAME].reshape(-1, FRAME)
        loud = np.flatnonzero(np.sqrt((x ** 2).mean(1)) > max(duplex.SPEECH_RMS, 2.5 * 10 ** (res["room_db"] / 20) * 32768))
        gaps = sorted((np.diff(loud) * FRAME / RATE).tolist()) if len(loud) > 1 else [0]
        wait = duplex.end_of_turn_silence("so I was thinking about, um, the trip, and")
        res["thinking"] = {"longest_pause_s": round(gaps[-1], 2), "she_waits_s": round(wait, 2), "would_cut_you_off": bool(gaps[-1] > wait)}
        print(f"   Your longest pause was {gaps[-1]:.1f} s. She waits {wait:.1f} s after words like those"
              f"{', so she would have started too early.' if gaps[-1] > wait else ', so she would have let you finish.'}")

        if a.her:
            over_her(a, mic, res, keep, small, np, duplex)
        else:
            print(f"\n6 and 7 of {STEPS} need a clip of her voice (--her clip.wav), so they are left out.")
    finally:
        mic.stream.close()
        mic.pa.terminate()
    for how in ("normal", "whispered", "over_music"):
        r = [x["right"] for x in res["read"] if x["how"] == how]
        if r:
            res[f"right_{how}"] = round(statistics.mean(r), 3)
    path = os.path.join(a.out, "summary.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("\nDone. What she got right:", ", ".join(f"{h.replace('_', ' ')} {res['right_' + h]:.0%}" for h in ("normal", "whispered", "over_music") if f"right_{h}" in res))
    if res["stop"]:
        ok = [s["after_s"] for s in res["stop"] if s["after_s"] is not None]
        print(f"Stop over her voice: {len(ok)} of {len(res['stop'])} heard" + (f", {statistics.median(ok):.1f} s after she could have." if ok else "."),
              f"Stopped by her own voice: {sum(res['her_alone'])} of {len(res['her_alone'])} times.")
    print(f"The summary is in {path}. The recordings are beside it; delete them whenever you like.")


def over_her(a, mic, res, keep, small, np, duplex):
    """Her clip on your speakers, and you saying stop over it. The same check the app makes every 256 ms."""
    import pyaudio
    with wave.open(a.her, "rb") as w:
        rate, clip = w.getframerate(), w.readframes(w.getnframes())
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise SystemExit("The clip of her has to be 16-bit mono.")

    def play(tag, cue_at):
        heard_at, cue, saved = None, None, []
        her, ears = duplex.PlaybackLevel(), duplex.EchoCanceller()
        out = mic.pa.open(format=pyaudio.paInt16, channels=1, rate=rate, output=True, stream_callback=None)
        while not mic.q.empty():
            mic.q.get_nowait()
        step, start, last = 1024 * 2, time.time(), 0.0
        for i in range(0, len(clip), step):
            out.write(clip[i:i + step])
            her.note_audio(clip[i:i + step], rate)
            while not mic.q.empty():
                at, data = mic.q.get_nowait()
                ears.note_mic(data, at)
                saved.append(data)
            t = time.time() - start
            if cue_at and cue is None and t >= cue_at:
                cue = time.time()
                print("   >>> SAY STOP <<<", flush=True)
            if t - last >= 0.5 and heard_at is None and (not cue_at or cue):
                last = t
                yours = ears.your_voice(her)
                if yours is not None:
                    seg, _ = small.transcribe(yours / 32768.0, language="en", beam_size=1, temperature=0.0,
                                              condition_on_previous_text=False, without_timestamps=True)
                    if duplex.says_stop(" ".join(s.text for s in seg)):
                        heard_at = time.time()
                        if cue_at:
                            break
        out.stop_stream()
        out.close()
        keep(tag, b"".join(saved))
        return None if heard_at is None else round(heard_at - (cue or start), 2)

    input(f"\n6 of {STEPS}. Her voice alone, on the speakers you use (not headphones). Stay quiet. Press Enter. ")
    for i in range(2):
        res["her_alone"].append(play(f"her_alone_{i + 1}", 0) is not None)
    print("   She " + ("took her own voice for you." if any(res["her_alone"]) else "didn't take her own voice for you. Good."))
    input(f"\n7 of {STEPS}. She talks, and you stop her, three times. When you see SAY STOP, say \"stop\" the way you would. Press Enter. ")
    for i in range(3):
        took = play(f"stop_{i + 1}", 1.5 + i)
        res["stop"].append({"after_s": took})
        print("   " + (f"She heard you after {took:.1f} s (your own reaction time is in there)." if took is not None else "She didn't hear that one."))
        time.sleep(0.8)


if __name__ == "__main__":
    main()
