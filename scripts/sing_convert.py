"""Turn a song into a karaoke track sung in a sampled voice. Run by modules/singing.py with
the singing environment's Python (never Lumi's):

    python sing_convert.py --seedvc DIR --source song.mp3 --voice sample.wav
                           --out-audio "Song (Lumi voice).flac" [--out-lrc song.lrc] [--work DIR]

Demucs splits vocals from the backing, Seed-VC re-sings the vocals in the sample's voice
(keeping the melody and timing), the two are mixed back, and faster-whisper times the lyrics.
Progress is printed as `STAGE: name` lines.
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


def mix(backing_path: str, original_path: str, converted_path: str, out_path: str) -> None:
    import librosa
    import numpy as np
    import soundfile as sf
    backing = librosa.load(backing_path, sr=SR, mono=False)[0]
    backing = np.atleast_2d(backing)
    original = librosa.load(original_path, sr=SR, mono=True)[0]
    vocal = librosa.load(converted_path, sr=SR, mono=True)[0]
    rms = lambda x: float(np.sqrt(np.mean(np.square(x))) + 1e-9)
    vocal = vocal * min(4.0, rms(original) / rms(vocal))     # as loud as the singer it replaces
    n = backing.shape[1]
    vocal = np.pad(vocal[:n], (0, max(0, n - len(vocal))))
    out = backing + vocal[None, :]
    peak = float(np.max(np.abs(out))) or 1.0
    if peak > 0.98:
        out = out * (0.98 / peak)
    sf.write(out_path, out.T, SR, format="FLAC", subtype="PCM_16")


def stamp(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    return f"{cs // 6000:02d}:{(cs % 6000) / 100:05.2f}"


def transcribe(vocals_path: str, out_lrc: str, size: str) -> int:
    """Enhanced LRC (a stamp per word) from the original singer's vocals."""
    from faster_whisper import WhisperModel
    model = WhisperModel(size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(vocals_path, word_timestamps=True, condition_on_previous_text=False)
    lines = []
    for seg in segments:
        words = [w for w in (seg.words or []) if w.word.strip()]
        if words:
            lines.append(f"[{stamp(words[0].start)}]" +
                         " ".join(f"<{stamp(w.start)}>{w.word.strip()}" for w in words))
    if lines:
        with open(out_lrc, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return len(lines)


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
    a = ap.parse_args()
    source, voice, work = (os.path.abspath(p) for p in (a.source, a.voice, a.work))

    stage("separating")
    run([sys.executable, "-m", "demucs", "-n", "htdemucs", "--two-stems", "vocals",
         "-o", os.path.join(work, "split"), "--filename", "{stem}.{ext}", source])
    vocals = os.path.join(work, "split", "htdemucs", "vocals.wav")
    backing = os.path.join(work, "split", "htdemucs", "no_vocals.wav")

    stage("converting")
    shift = a.semitones if a.semitones is not None else octave_shift(median_pitch(vocals), median_pitch(voice))
    print(f"pitch shift: {shift} semitones", flush=True)
    out_dir = os.path.join(work, "vc")
    run([sys.executable, "inference.py", "--source", vocals, "--target", voice, "--output", out_dir,
         "--f0-condition", "True", "--auto-f0-adjust", "False", "--semi-tone-shift", str(shift),
         "--diffusion-steps", str(a.steps), "--fp16", "True"], cwd=a.seedvc)
    converted = glob.glob(os.path.join(out_dir, "*.wav"))
    if not converted:
        raise SystemExit("Seed-VC produced no audio.")

    stage("mixing")
    mix(backing, vocals, converted[0], a.out_audio)

    if a.out_lrc:
        stage("lyrics")
        try:
            print(f"lyric lines: {transcribe(vocals, a.out_lrc, a.whisper)}", flush=True)
        except Exception as e:                                    # the song still plays without words
            print(f"lyrics failed: {type(e).__name__}: {e}", flush=True)
    stage("done")


if __name__ == "__main__":
    main()
