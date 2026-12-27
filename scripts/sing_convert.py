"""Turn a song into a karaoke track sung in a sampled voice. Run by modules/singing.py with
the singing environment's Python (never Lumi's):

    python sing_convert.py --seedvc DIR --source song.mp3 --voice sample.wav
                           --out-audio "Song (Lumi voice).flac" [--out-lrc song.lrc] [--work DIR]

Demucs splits vocals from the backing, Seed-VC re-sings the vocals in the sample's voice
(keeping the melody and timing), the two are mixed back, and faster-whisper times the lyrics.
Progress is printed as `STAGE: name` lines.

--voice2 other.wav      a duet: the two voices take the lines in turn and share the lines that come back (the chorus)
--harmony               a second voice a third above on the lines that come back (two conversions, so it takes longer)
--stems DIR             every part as its own 24-bit WAV, all starting at zero, to drop into FL Studio or another DAW
"""

from __future__ import annotations

import argparse
import glob
import os
import subprocess
import sys

SR = 44100


def stage(name: str) -> None:
    print(f"STAGE: {name}", flush=True)


def run(cmd, cwd=None) -> None:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace")
    if proc.returncode:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-12:]
        raise SystemExit("\n".join(tail) or f"step failed with code {proc.returncode}")


def median_pitch(path: str) -> float:
    """Median sung/spoken pitch in Hz over the voiced parts (0.0 if none)."""
    import librosa
    import numpy as np
    wav, sr = librosa.load(path, sr=16000, mono=True)
    wav = wav[: sr * 120]
    f0, voiced, _ = librosa.pyin(wav, fmin=65, fmax=1100, sr=sr, frame_length=1024)
    hits = f0[voiced] if voiced is not None else []
    return float(np.median(hits)) if len(hits) else 0.0


def octave_shift(source_hz: float, voice_hz: float) -> int:
    """Whole octaves only, so the vocal stays in the backing track's key."""
    import math
    if source_hz <= 0 or voice_hz <= 0:
        return 0
    return max(-12, min(12, 12 * round(math.log2(voice_hz / source_hz))))


def follow(vocal, original, sr: int = SR, window_s: float = 0.35, most_db: float = 6.0):
    """The converted voice with the singer's own louds and softs: the conversion evens them out, and a held-back verse then
    sounds as hard as the chorus. Smooth, and never more than most_db off the overall level."""
    import numpy as np
    from scipy.ndimage import uniform_filter1d
    n = min(len(vocal), len(original))
    vocal, original = vocal[:n].astype(np.float64), original[:n].astype(np.float64)
    if not n:
        return vocal.astype(np.float32)
    rms = lambda x: float(np.sqrt(np.mean(np.square(x))) + 1e-9)     # noqa: E731
    vocal = vocal * min(4.0, rms(original) / rms(vocal))     # as loud as the singer it replaces
    hop = max(1, sr // 100)
    size = max(3, int(window_s * 100))
    power = lambda x: uniform_filter1d(np.square(x[: n // hop * hop]).reshape(-1, hop).mean(axis=1), size, mode="nearest")   # noqa: E731
    if n < hop * size:
        return vocal.astype(np.float32)
    a, b = power(original), power(vocal)
    floor = max(a.max(), b.max()) * 1e-4                      # silence is left alone
    db = np.where((a > floor) & (b > floor), 10 * np.log10((a + 1e-12) / (b + 1e-12)), 0.0)
    db = uniform_filter1d(np.clip(db, -most_db, most_db), size, mode="nearest")
    gain = np.interp(np.arange(n), (np.arange(len(db)) + 0.5) * hop, 10 ** (db / 20))
    return (vocal * gain).astype(np.float32)


def fit(x, n: int):
    import numpy as np
    return np.pad(x[:n], (0, max(0, n - len(x))))


def pan(x, where: float):
    """Mono to stereo, -1 left to 1 right, equal power."""
    import math
    import numpy as np
    a = (where + 1) * math.pi / 4
    return np.stack([x * math.cos(a) * math.sqrt(2), x * math.sin(a) * math.sqrt(2)])


def gate(spans, n: int, sr: int = SR, edge_s: float = 0.03):
    """1 inside the spans (seconds), 0 outside, with soft edges."""
    import numpy as np
    g = np.zeros(n, np.float32)
    for a, b in spans:
        g[max(0, int(a * sr)):max(0, int(b * sr))] = 1.0
    k = max(1, int(edge_s * sr))
    c = np.cumsum(np.concatenate([np.zeros(k, np.float32), g, np.zeros(k, np.float32)]), dtype=np.float64)
    return ((c[k:] - c[:-k])[k // 2:][:n] / k).astype(np.float32)


# ---- who sings what ----
def said(text: str) -> str:
    import re
    return re.sub(r"[^\w ]+", "", text.lower()).strip()


def parts(lines, total: float):
    """(first voice's spans, second voice's, spans both sing) for a duet. lines: [(start, end, words)]. A line that comes back
    is the chorus: both sing it. The others go back and forth, two at a time. The gaps belong to the line before them, so no
    breath or tail is cut."""
    count = {}
    for _, _, w in lines:
        count[said(w)] = count.get(said(w), 0) + 1
    one, two, both, k = [], [], [], 0
    for i, (start, _, w) in enumerate(lines):
        a = 0.0 if i == 0 else start - 0.05
        b = lines[i + 1][0] - 0.05 if i + 1 < len(lines) else total
        if count[said(w)] > 1 and said(w):
            both.append((a, b))
        else:
            (two if k // 2 % 2 else one).append((a, b))
            k += 1
    return one, two, both


MAJOR = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)      # Krumhansl and Kessler's key profiles
MINOR = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)


def stretches(text: str):
    """"28.9-48, 60-72" as [(28.9, 48.0), (60.0, 72.0)]: where the harmony sings when you say so yourself."""
    out = []
    for piece in filter(str.strip, text.split(",")):
        a, _, b = piece.partition("-")
        a, b = float(a), float(b)
        if not 0 <= a < b:
            raise ValueError(f"not a stretch of the song: {piece.strip()}")
        out.append((a, b))
    return out


def key_of(chroma):
    """(tonic 0-11, "major" or "minor") that fits how much of each note there is."""
    import numpy as np
    x = np.asarray(chroma, float)
    best = max(((float(np.corrcoef(x, np.roll(p, t))[0, 1]), t, name) for t in range(12)
                for name, p in (("major", MAJOR), ("minor", MINOR))), key=lambda r: r[0])
    return best[1], best[2]


def third_above(midi: float, tonic: int, mode: str) -> int:
    """3 or 4 semitones: the third that stays in the song's key."""
    scale = (0, 2, 4, 5, 7, 9, 11) if mode == "major" else (0, 2, 3, 5, 7, 8, 10)
    step = (int(round(midi)) - tonic) % 12
    near = min(scale, key=lambda s: min((step - s) % 12, (s - step) % 12))
    i = scale.index(near)
    up = (scale[(i + 2) % 7] - near) % 12
    return 4 if up == 4 else 3


def third_plan(f0, voiced, hop_s: float, tonic: int, mode: str):
    """[(seconds, 3 or 4)]: which third the harmony sings from when on. Changes only between notes, never on a slide."""
    import numpy as np
    from scipy.ndimage import median_filter
    midi = np.where(np.asarray(voiced, bool) & (np.asarray(f0) > 0), 69 + 12 * np.log2(np.maximum(np.nan_to_num(f0), 1e-6) / 440.0), np.nan)
    ok = ~np.isnan(midi)
    if not ok.any():
        return [(0.0, 4)]
    idx = np.arange(len(midi))
    whole = np.round(median_filter(np.interp(idx, idx[ok], midi[ok]), size=max(3, int(0.12 / hop_s) | 1)))
    plan, i = [], 0
    while i < len(whole):
        j = i
        while j < len(whole) and whole[j] == whole[i]:
            j += 1
        if (j - i) * hop_s >= 0.09 or not plan:
            t = third_above(whole[i], tonic, mode)
            if not plan or plan[-1][1] != t:
                plan.append((0.0 if not plan else i * hop_s, t))
        i = j
    return plan


def weave(minor, major, plan, sr: int = SR):
    """One harmony line out of the two conversions, each note from the one that fits the key."""
    n = min(len(minor), len(major))
    spans = [(t, plan[i + 1][0] if i + 1 < len(plan) else n / sr) for i, (t, x) in enumerate(plan) if x == 4]
    g = gate(spans, n, sr, 0.02)
    return minor[:n] * (1 - g) + major[:n] * g


def mix(backing_path: str, original_path: str, converted_path: str, out_path: str, second_path: str = "", harmony=None,
        spans=None, stems: str = "") -> None:
    """The song again. spans: parts() of a duet, or for a harmony the lines it joins in on."""
    import librosa
    import numpy as np
    import soundfile as sf
    backing = librosa.load(backing_path, sr=SR, mono=False)[0]
    backing = np.atleast_2d(backing)
    n = backing.shape[1]
    original = librosa.load(original_path, sr=SR, mono=True)[0]
    vocal = fit(follow(librosa.load(converted_path, sr=SR, mono=True)[0], original), n)
    tracks = {"backing": backing}
    if second_path:
        one, two, both = spans
        second = fit(follow(librosa.load(second_path, sr=SR, mono=True)[0], original), n)
        together = 0.72                                      # two voices on one line are as loud as one
        b = gate(both, n)
        tracks["voice 1"] = pan(vocal * (gate(one, n) * (1 - b) + together * b), -0.18)
        tracks["voice 2"] = pan(second * (gate(two, n) * (1 - b) + together * b), 0.18)
    else:
        tracks["voice"] = vocal[None, :]
    if harmony is not None:
        tracks["harmony"] = pan(fit(follow(harmony, original), n) * gate(spans[2] if second_path else spans, n) * 0.45, 0.35)
    out = sum((x if x.shape[0] == max(t.shape[0] for t in tracks.values()) else np.repeat(x, 2, axis=0)) for x in tracks.values())
    if stems:
        os.makedirs(stems, exist_ok=True)
        for name, x in tracks.items():
            sf.write(os.path.join(stems, name + ".wav"), x.T, SR, format="WAV", subtype="PCM_24")
    peak = float(np.max(np.abs(out))) or 1.0
    if peak > 0.98:
        out = out * (0.98 / peak)
    sf.write(out_path, out.T, SR, format="FLAC", subtype="PCM_16")


def stamp(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    return f"{cs // 6000:02d}:{(cs % 6000) / 100:05.2f}"


def transcribe(vocals_path: str, out_lrc: str, size: str) -> list:
    """Enhanced LRC (a stamp per word) from the original singer's vocals."""
    from faster_whisper import WhisperModel
    model = WhisperModel(size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(vocals_path, word_timestamps=True, condition_on_previous_text=False)
    lines, said_when = [], []
    for seg in segments:
        words = [w for w in (seg.words or []) if w.word.strip()]
        if words:
            said_when.append((words[0].start, words[-1].end, " ".join(w.word.strip() for w in words)))
            lines.append(f"[{stamp(words[0].start)}]" +
                         " ".join(f"<{stamp(w.start)}>{w.word.strip()}" for w in words))
    if lines and out_lrc:
        with open(out_lrc, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return said_when


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seedvc", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--voice", required=True)
    ap.add_argument("--out-audio", required=True)
    ap.add_argument("--out-lrc", default="")
    ap.add_argument("--work", required=True)
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--semitones", type=int, default=None)
    ap.add_argument("--whisper", default="small")
    ap.add_argument("--voice2", default="")
    ap.add_argument("--harmony", action="store_true")
    ap.add_argument("--harmony-at", type=stretches, default=[], help="seconds, e.g. 28.9-48: for a song without a repeated line")
    ap.add_argument("--stems", default="")
    a = ap.parse_args()
    source, voice, work = (os.path.abspath(p) for p in (a.source, a.voice, a.work))

    stage("separating")
    run([sys.executable, "-m", "demucs", "-n", "htdemucs", "--two-stems", "vocals",
         "-o", os.path.join(work, "split"), "--filename", "{stem}.{ext}", source])
    vocals = os.path.join(work, "split", "htdemucs", "vocals.wav")
    backing = os.path.join(work, "split", "htdemucs", "no_vocals.wav")

    sung = []
    if a.out_lrc or a.voice2 or a.harmony:
        stage("lyrics")
        try:
            sung = transcribe(vocals, a.out_lrc, a.whisper)
            print(f"lyric lines: {len(sung)}", flush=True)
        except Exception as e:                                    # the song still plays without words
            print(f"lyrics failed: {type(e).__name__}: {e}", flush=True)

    stage("converting")
    hz = median_pitch(vocals)

    def sing(target: str, name: str, up: int = 0) -> str:
        shift = (a.semitones if a.semitones is not None else octave_shift(hz, median_pitch(target))) + up
        print(f"{name}: pitch shift {shift} semitones", flush=True)
        out_dir = os.path.join(work, "vc", name)
        run([sys.executable, "inference.py", "--source", vocals, "--target", target, "--output", out_dir,
             "--f0-condition", "True", "--auto-f0-adjust", "False", "--semi-tone-shift", str(shift),
             "--diffusion-steps", str(a.steps), "--fp16", "True"], cwd=a.seedvc)
        made = glob.glob(os.path.join(out_dir, "*.wav"))
        if not made:
            raise SystemExit("Seed-VC produced no audio.")
        return made[0]

    first = sing(voice, "voice")
    second = sing(os.path.abspath(a.voice2), "second") if a.voice2 and len(sung) >= 2 else ""
    spans, harmony = None, None
    if second:
        import soundfile as sf
        spans = parts(sung, sf.info(vocals).duration)
        if not spans[1] and not spans[2]:
            second = ""
    chorus = a.harmony_at or (spans[2] if second else parts(sung, sung[-1][1] + 1.0)[2] if sung else [])
    if a.harmony and chorus:
        import librosa
        target = os.path.abspath(a.voice2) if second else voice
        low, high = sing(target, "third3", 3), sing(target, "third4", 4)
        y = librosa.load(vocals, sr=16000, mono=True)[0]
        f0, voiced, _ = librosa.pyin(y, fmin=65, fmax=1100, sr=16000, frame_length=1024, hop_length=256)
        whole = librosa.load(source, sr=22050, mono=True)[0]
        tonic, mode = key_of(librosa.feature.chroma_cqt(y=whole, sr=22050).mean(axis=1))
        print(f"key: {'C C# D Eb E F F# G Ab A Bb B'.split()[tonic]} {mode}", flush=True)
        harmony = weave(librosa.load(low, sr=SR, mono=True)[0], librosa.load(high, sr=SR, mono=True)[0],
                        third_plan(f0, voiced, 256 / 16000, tonic, mode))
        spans = (spans[0], spans[1], chorus) if second else chorus
    elif a.harmony:
        print("no harmony: no line comes back, so there's no chorus to sing it on", flush=True)

    stage("mixing")
    mix(backing, vocals, first, a.out_audio, second, harmony, spans, a.stems)
    stage("done")


if __name__ == "__main__":
    main()
