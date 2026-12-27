"""Songs in her own voice: give her a voice sample once, then a song, and she gets a karaoke
track sung in that voice (docs/karaoke.md).

The models (Demucs, Seed-VC) live in their own environment under `LUMI_SINGING_DIR`
(default `~/lumi-singing`), so nothing here imports them. One song converts at a time on a
worker thread that runs `scripts/sing_convert.py`; the result lands in the karaoke folder.
Ollama's loaded models are released first to make room on the GPU. Not in Gaming Mode.
"""

from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple

from modules import karaoke

SUFFIX = " (Lumi voice)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "sing_convert.py")
OLLAMA = "http://127.0.0.1:11434"
TIMEOUT_S = 45 * 60
STAGES = {"queued": "waiting", "separating": "splitting vocals from the music",
          "converting": "singing it in your voice", "mixing": "mixing", "lyrics": "timing the lyrics",
          "done": "ready", "failed": "failed"}

_jobs: List[Dict[str, Any]] = []
_queue: "queue.Queue" = queue.Queue()
_lock = threading.Lock()
_worker: Dict[str, Optional[threading.Thread]] = {"t": None}


def home() -> str:
    return os.environ.get("LUMI_SINGING_DIR") or os.path.join(os.path.expanduser("~"), "lumi-singing")


def python_path() -> str:
    return os.path.join(home(), "venv", "Scripts" if os.name == "nt" else "bin",
                        "python.exe" if os.name == "nt" else "python")


def seedvc_dir() -> str:
    return os.path.join(home(), "seed-vc")


def voice_path(who: str = "lumi") -> str:
    """Her voice sample; Lux has her own, for duets."""
    return os.path.join(home(), "voice", "lux.wav" if who == "lux" else "sample.wav")


WAYS = ("duet", "harmony", "stems")


def ways_in(text: str):
    """"duet stems C:/song.mp3" -> (["duet", "stems"], "C:/song.mp3"). A file is never taken for a way."""
    ways, rest = [], (text or "").strip()
    while (head := rest.partition(" "))[0].lower() in WAYS and head[2].strip() and not os.path.isfile(rest.strip('"')):
        ways.append(head[0].lower())
        rest = head[2].strip()
    return ways, rest


def inbox() -> str:
    path = os.path.join(home(), "inbox")
    os.makedirs(path, exist_ok=True)
    return path


def installed() -> bool:
    return os.path.isfile(python_path()) and os.path.isfile(os.path.join(seedvc_dir(), "inference.py"))


def status() -> Dict[str, Any]:
    with _lock:
        jobs = [{"title": j["title"], "stage": j["stage"], "message": j["message"]} for j in _jobs[-5:]]
    return {"installed": installed(), "voice": os.path.isfile(voice_path()), "jobs": jobs[::-1]}


def _check_audio(path: str) -> str:
    path = os.path.abspath(os.path.expanduser((path or "").strip().strip('"')))
    if os.path.splitext(path)[1].lower() not in karaoke.AUDIO_EXT + (".m4a",):
        raise ValueError("Give me an audio file (.mp3, .wav, .flac, .ogg or .m4a).")
    if not os.path.isfile(path):
        raise ValueError("I can't find that file.")
    return path


def set_voice(source: str, who: str = "lumi") -> str:
    """Keep the first 25 seconds (all Seed-VC listens to) as mono 44.1 kHz."""
    source = _check_audio(source)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("ffmpeg isn't installed, so I can't read the sample.")
    os.makedirs(os.path.dirname(voice_path(who)), exist_ok=True)
    tmp = voice_path(who) + ".new.wav"
    proc = subprocess.run([ffmpeg, "-y", "-v", "error", "-i", source, "-t", "25", "-ac", "1",
                           "-ar", "44100", "-c:a", "pcm_s16le", tmp], capture_output=True, text=True)
    if proc.returncode or not os.path.isfile(tmp):
        raise ValueError("I couldn't read that audio file.")
    seconds = max(0.0, (os.path.getsize(tmp) - 44) / (44100 * 2))
    if seconds < 3:
        os.remove(tmp)
        raise ValueError("That sample is too short. Use 10 to 30 seconds of one voice.")
    os.replace(tmp, voice_path(who))
    return f"Got {'Lux' + chr(39) + 's' if who == 'lux' else 'the'} voice sample ({seconds:.0f} seconds)."


def clean_title(name: str) -> str:
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name or "").strip(" .")
    if title.endswith(SUFFIX):
        title = title[: -len(SUFFIX)]
    return " ".join(title.split())[:80] or "song"


def add(source: str, title: str = "", remove_source: bool = False, ways=()) -> str:
    """ways: any of WAYS (Lux takes half the lines; a third above in the chorus; every part as its own file)."""
    source = _check_audio(source)
    if not installed():
        raise ValueError(f"The singing tools aren't installed in {home()} (see docs/karaoke.md).")
    if not os.path.isfile(voice_path()):
        raise ValueError("Give me a voice sample first.")
    if "duet" in ways and not os.path.isfile(voice_path("lux")):
        raise ValueError("For a duet Lux needs a voice sample too: !karaoke voice lux <audio file>.")
    title = clean_title(title or os.path.splitext(os.path.basename(source))[0])
    job = {"title": title, "source": source, "remove": remove_source, "ways": [w for w in WAYS if w in ways], "stage": "queued",
           "message": STAGES["queued"], "created": time.time()}
    with _lock:
        if any(j["title"] == title and j["stage"] not in ("done", "failed") for j in _jobs):
            raise ValueError(f"I'm already working on {title}.")
        _jobs.append(job)
        del _jobs[:-20]
        _queue.put(job)
        if _worker["t"] is None or not _worker["t"].is_alive():
            _worker["t"] = threading.Thread(target=_work, name="singing", daemon=True)
            _worker["t"].start()
    return f"Learning {title}. It takes a few minutes; it'll show up in the song list."


def _work() -> None:
    while True:
        try:
            job = _queue.get(timeout=30)
        except queue.Empty:
            return
        try:
            convert(job)
        except Exception as e:
            _set(job, "failed", f"{type(e).__name__}: {e}"[:300])
        finally:
            if job.get("remove"):
                try:
                    os.remove(job["source"])
                except OSError:
                    pass


def _set(job: Dict[str, Any], stage: str, message: str = "") -> None:
    with _lock:
        job["stage"], job["message"] = stage, message or STAGES.get(stage, stage)
    print(f"[Singing] {job['title']}: {job['message']}")


def free_gpu(opener: Callable = urllib.request.urlopen) -> None:
    """Ask Ollama to unload its models; they reload on the next message."""
    try:
        with opener(OLLAMA + "/api/ps", timeout=5) as r:
            loaded = [m.get("name") for m in json.load(r).get("models", [])]
        for name in loaded:
            req = urllib.request.Request(OLLAMA + "/api/generate", method="POST",
                                         data=json.dumps({"model": name, "keep_alive": 0}).encode(),
                                         headers={"Content-Type": "application/json"})
            opener(req, timeout=30).close()
    except (OSError, ValueError):
        pass


def _friendly(output: str) -> str:
    if "out of memory" in output.lower():
        return "The graphics card ran out of memory. Close games or other heavy apps and try again."
    lines = [l for l in output.strip().splitlines() if l.strip() and not l.startswith("STAGE:")]
    return (lines[-1] if lines else "The conversion failed.")[:300]


def convert(job: Dict[str, Any], popen: Callable = subprocess.Popen) -> None:
    from modules import gaming_mode
    if gaming_mode.is_enabled():
        _set(job, "failed", "Gaming Mode is on. Turn it off and add the song again.")
        return
    free_gpu()
    folder = karaoke.songs_dir()
    os.makedirs(folder, exist_ok=True)
    base = os.path.join(folder, job["title"] + SUFFIX)
    with tempfile.TemporaryDirectory(dir=inbox()) as work:
        audio, lrc = os.path.join(work, "out.flac"), os.path.join(work, "out.lrc")
        stem = os.path.splitext(job["source"])[0]
        given = next((stem + e for e in (".lrc", ".json") if os.path.isfile(stem + e)), None)
        cmd = [python_path(), "-u", SCRIPT, "--seedvc", seedvc_dir(), "--source", job["source"],
               "--voice", voice_path(), "--out-audio", audio, "--work", work]
        if not given:
            cmd += ["--out-lrc", lrc]
        ways, stems = job.get("ways") or [], os.path.join(work, "stems")
        cmd += (["--voice2", voice_path("lux")] if "duet" in ways else []) + (["--harmony"] if "harmony" in ways else []) + \
               (["--stems", stems] if "stems" in ways else [])
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        flags = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        proc = popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                     encoding="utf-8", errors="replace", env=env, creationflags=flags)
        killer = threading.Timer(TIMEOUT_S, proc.kill)
        killer.start()
        output = []
        try:
            for line in proc.stdout:
                output.append(line)
                del output[:-200]
                if line.startswith("STAGE:") and line.split(":", 1)[1].strip() != "done":
                    _set(job, line.split(":", 1)[1].strip())
            code = proc.wait()
        finally:
            killer.cancel()
        if code or not os.path.isfile(audio):
            _set(job, "failed", _friendly("".join(output)))
            return
        shutil.move(audio, base + ".flac")
        if os.path.isdir(stems):                         # the parts, for FL Studio: over an earlier take's, nothing else touched
            os.makedirs(base + " stems", exist_ok=True)
            for name in os.listdir(stems):
                shutil.move(os.path.join(stems, name), os.path.join(base + " stems", name))
        for ext in (".lrc", ".json"):                    # drop words left from an earlier take
            if os.path.isfile(base + ext):
                os.remove(base + ext)
        if given:
            shutil.copyfile(given, base + os.path.splitext(given)[1])
        elif os.path.isfile(lrc):
            shutil.move(lrc, base + ".lrc")
    _set(job, "done", f"ready: {job['title']}{SUFFIX}")
