"""
The speech and translation models behind live subtitles (modules/live_translate.py), all on the processor.

    light    SenseVoice, 240 MB: English, Japanese, Mandarin, Korean. So quick that a line is heard again while it grows.
    wide     Nemotron 3.5 streaming, 682 MB: Vietnamese, Spanish, French, German. Loaded only while one is spoken.
    which    Whisper base, 145 MB, shared with voice input: tells which language it is, once in a while.
    words    Hy-MT3 1.8B, 1.3 GB, in Ollama, off the graphics card: translates.
    voices   CAM++, 28 MB: a voice print per phrase, to tell speakers apart. Without it subtitles work, unlabelled.
    tracker  optional, installed by hand (LUMI_TRACKER_DIR): Nemotron 3 diarization on the graphics card, in its own process,
             for steadier speaker labels.

Nothing is fetched until you press Set up. Every file is pinned to one revision and checked against its SHA-256.
docs/subtitle-model-comparison.md says what else was measured and why it lost.
"""
from __future__ import annotations

import hashlib
import json
import os
import queue
import subprocess
import threading
import time
from typing import Any, Callable, Dict, List, Optional

import numpy as np

RATE = 16000
HOME = os.environ.get("LUMI_SUBTITLE_MODELS", "").strip() or os.path.join(os.path.expanduser("~"), ".cache", "lumi-subtitles")
HF = "https://huggingface.co"
OLLAMA = "http://127.0.0.1:11434"
_SENSE = "csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/2365baeacb507f821a0c8120fcee3d484dba7a07"
_NEMO = "csukuangfj2/sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11/resolve/ab43d895f5985b1bbab8b6eac8607fcdc05343f3"
_VOICES = "csukuangfj/speaker-embedding-models/resolve/7829dca2f727a909e19d85983779c16db91a8f98"
_CAMPP = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
# folder, file, where from, bytes, sha256
FILES = [
    ("light", "model.int8.onnx", _SENSE, 239233841, "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51"),
    ("light", "tokens.txt", _SENSE, 315894, "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc"),
    ("wide", "encoder.int8.onnx", _NEMO, 657601403, "012e9321373af99021415e0b0eb3ec827b4be3153be6f30d9b448fe65e896e68"),
    ("wide", "decoder.int8.onnx", _NEMO, 14978075, "19f9c98fc6d0a2c33a65a43b36fdb2e914c26c0aa9764be3aebc502a1e982fb0"),
    ("wide", "joiner.int8.onnx", _NEMO, 9504438, "4101c7c679a0bc30483794b27a059e34e79232aa2068d78d51231a22c8b0d7ce"),
    ("wide", "tokens.txt", _NEMO, 131440, "729cc103155bafa785f9cd45746cd41cabe97eab7182fc04d594129587958f8a"),
    ("voices", _CAMPP, _VOICES, 28281165, "53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b"),
]
WORDS, WORDS_FROM = "lumi-subtitles", "hf.co/tencent/Hy-MT3-1.8B-GGUF:Q4_K_M"
# Ollama's own guess at this model's chat format is broken (it answers nonsense), so it is written out here.
_BEGIN, _USER, _ANSWER, _END = "<｜hy_begin▁of▁sentence｜>", "<｜hy_User｜>", "<｜hy_Assistant｜>", "<｜hy_place▁holder▁no▁2｜>"
WORDS_FORMAT = _BEGIN + '{{ range .Messages }}{{ if eq .Role "user" }}' + _USER + "{{ .Content }}{{ else }}" + _ANSWER + "{{ .Content }}" + _END + "{{ end }}{{ end }}" + _ANSWER
WORDS_BYTES = 1348432160
WHICH_BYTES = 145262807
LANGUAGES = {"en": "English", "ja": "Japanese", "vi": "Vietnamese", "zh": "Chinese", "ko": "Korean", "es": "Spanish", "fr": "French", "de": "German"}
LIGHT = ("en", "ja", "zh", "ko")
WIDE = {"vi": "vi-VN", "es": "es-US", "fr": "fr-FR", "de": "de-DE", "en": "en-US", "ja": "ja-JP", "ko": "ko-KR", "zh": "zh-CN"}


class NotSetUp(RuntimeError):
    pass


def words_model() -> str:
    return os.environ.get("LUMI_TRANSLATE_MODEL", "").strip() or WORDS


def _path(folder: str, name: str) -> str:
    return os.path.join(HOME, folder, name)


def has(folder: str) -> bool:
    return all(os.path.isfile(_path(f, n)) and os.path.getsize(_path(f, n)) == size for f, n, _, size, _ in FILES if f == folder)


def has_words() -> bool:
    import requests
    want = words_model().lower()
    try:
        names = [str(m.get("name", "")).lower() for m in requests.get(f"{OLLAMA}/api/tags", timeout=4).json().get("models", [])]
    except (requests.RequestException, ValueError):
        return False
    return want in names or f"{want}:latest" in names


def has_library() -> bool:
    import importlib.util
    return importlib.util.find_spec("sherpa_onnx") is not None


# ── setting up ──
_job: Dict[str, Any] = {"state": "", "done": 0, "total": 0, "error": ""}
_job_lock = threading.Lock()


def _which_dir(fetch: bool = False) -> Optional[str]:
    from modules import speech_workers
    speech_workers.light_whisper()
    from faster_whisper.utils import download_model
    try:
        return download_model("base", local_files_only=not fetch)
    except Exception:
        if fetch:
            raise
        return None


def missing(words: bool = True) -> int:
    """Bytes still to fetch."""
    return (0 if _which_dir() else WHICH_BYTES) + sum(size for f, n, _, size, _ in FILES if not (os.path.isfile(_path(f, n)) and os.path.getsize(_path(f, n)) == size)) + (WORDS_BYTES if words and not has_words() else 0)


def status() -> Dict[str, Any]:
    return {"library": has_library(), "speech": has("light"), "wide": has("wide"), "voices": has("voices"), "words": has_words(), "sharp": has_sharp(), "tracker": has_tracker(), "missing": missing(), "setup": dict(_job)}


def _fetch(folder: str, name: str, base: str, size: int, sha: str, more: Callable[[int], None]) -> None:
    import requests
    path = _path(folder, name)
    if os.path.isfile(path) and os.path.getsize(path) == size:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part, digest = f"{path}.part", hashlib.sha256()
    try:
        with requests.get(f"{HF}/{base}/{name}", stream=True, timeout=(10, 60)) as r, open(part, "wb") as f:
            r.raise_for_status()
            for block in r.iter_content(1 << 20):
                f.write(block)
                digest.update(block)
                more(len(block))
        if digest.hexdigest() != sha:
            raise RuntimeError(f"{name} arrived damaged. Try again.")
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)


def _pull_words(more: Callable[[int], None]) -> None:
    import json
    import requests
    had = 0
    with requests.post(f"{OLLAMA}/api/pull", json={"model": WORDS_FROM, "stream": True}, stream=True, timeout=(10, 120)) as r:
        for raw in r.iter_lines():
            d = json.loads(raw) if raw else {}
            if d.get("error"):
                raise RuntimeError(str(d["error"])[:200])
            now = int(d.get("completed") or 0)
            if now > had and int(d.get("total") or 0) > 10 ** 8:
                more(now - had)
                had = now
    r = requests.post(f"{OLLAMA}/api/create", timeout=120, json={"model": WORDS, "from": WORDS_FROM, "template": WORDS_FORMAT,
                                                                 "parameters": {"stop": [_END]}, "stream": False})
    if r.status_code >= 400:
        raise RuntimeError(f"Ollama couldn't add the translator: {r.text[:160]}")
    requests.delete(f"{OLLAMA}/api/delete", json={"model": WORDS_FROM}, timeout=30)      # the same file under its new name


def set_up(changed: Callable[[], None] = lambda: None) -> bool:
    """Fetch what is missing, in the background. False when it's already running."""
    if not has_library():
        raise ValueError("This copy of Lumi is missing the sherpa-onnx package. Run: pip install sherpa-onnx")
    with _job_lock:
        if _job["state"] == "running":
            return False
        _job.update(state="running", done=0, total=missing(), error="")

    def run():
        import time
        last = [0.0]

        def more(n):
            _job["done"] += n
            if time.time() - last[0] > 0.5:
                last[0] = time.time()
                changed()
        try:
            for f in FILES:
                _fetch(*f, more)
            if not _which_dir():
                _which_dir(fetch=True)
                more(WHICH_BYTES)
            if not has_words():
                _pull_words(more)
            _job.update(state="done")
        except Exception as e:
            _job.update(state="error", error=f"{e}"[:200] or type(e).__name__)
        changed()
    threading.Thread(target=run, name="subtitle-setup", daemon=True).start()
    return True


# ── hearing ──
def _tag(s: Any) -> str:
    return str(s or "").strip("<|>").lower()


class Light:
    """Whole phrases, heard again from the start each time: `hear(audio)` -> (text, language, what kind of sound)."""

    def __init__(self, threads: int = 2):
        if not has("light"):
            raise NotSetUp("The subtitle models aren't here yet.")
        import sherpa_onnx
        self._r = sherpa_onnx.OfflineRecognizer.from_sense_voice(model=_path("light", "model.int8.onnx"), tokens=_path("light", "tokens.txt"),
                                                                 num_threads=threads, use_itn=True)

    def hear(self, audio: np.ndarray) -> tuple:
        s = self._r.create_stream()
        s.accept_waveform(RATE, audio)
        self._r.decode_stream(s)
        lang = _tag(s.result.lang)
        return s.result.text.strip(), "zh" if lang == "yue" else lang, _tag(s.result.event)


class Wide:
    """Streaming: `feed` the phrase as it is said, `end` finishes it."""

    def __init__(self, threads: int = 2):
        if not has("wide"):
            raise NotSetUp("The subtitle models aren't here yet.")
        import sherpa_onnx
        p = {n: _path("wide", f"{n}.int8.onnx") for n in ("encoder", "decoder", "joiner")}
        self._r = sherpa_onnx.OnlineRecognizer.from_transducer(tokens=_path("wide", "tokens.txt"), num_threads=threads, **p)
        self._s = None

    def begin(self, lang: str) -> None:
        self._s = self._r.create_stream()
        self._s.set_option("language", WIDE[lang])

    def feed(self, audio: np.ndarray) -> str:
        self._s.accept_waveform(RATE, audio)
        while self._r.is_ready(self._s):
            self._r.decode_stream(self._s)
        return self._text()

    def end(self) -> str:
        self._s.accept_waveform(RATE, np.zeros(RATE, dtype=np.float32))
        self._s.input_finished()
        text = self.feed(np.zeros(0, dtype=np.float32)) if self._r.is_ready(self._s) else self._text()
        self._s = None
        return text

    def _text(self) -> str:
        import re
        return re.sub(r"<[^>]{2,8}>", "", self._r.get_result(self._s)).strip()


class Voices:
    """A voice print: `of(audio)` -> a unit vector, close for the same voice, or None when there is too little to go on."""

    def __init__(self, threads: int = 1):
        if not has("voices"):
            raise NotSetUp("The voice model isn't here yet.")
        import sherpa_onnx
        self._x = sherpa_onnx.SpeakerEmbeddingExtractor(sherpa_onnx.SpeakerEmbeddingExtractorConfig(
            model=_path("voices", _CAMPP), num_threads=threads, provider="cpu"))

    def of(self, audio: np.ndarray) -> Optional[np.ndarray]:
        s = self._x.create_stream()
        s.accept_waveform(RATE, audio)
        s.input_finished()
        if not self._x.is_ready(s):
            return None
        v = np.asarray(self._x.compute(s), dtype=np.float32)
        size = float(np.linalg.norm(v))
        return v / size if size > 0 else None


SHARP, SHARP_GB = "mobiuslabsgmbh/faster-whisper-large-v3-turbo", 1.7


def has_sharp() -> bool:
    """Is Whisper large-v3-turbo on this PC? (v1.10.5's subtitles used it.) Never downloaded from here."""
    try:
        from huggingface_hub import try_to_load_from_cache
        return isinstance(try_to_load_from_cache(SHARP, "model.bin"), str)
    except Exception:
        return False


class Sharp:
    """The graphics card's ears, for whole lines: fewer mistakes than the two above."""

    def __init__(self):
        from modules import resource_governor, speech_workers
        free = resource_governor.vram_free_gb()
        if free is not None and free < SHARP_GB:
            raise MemoryError(f"{free:.1f} GB free on the graphics card")      # Lumi's own model comes first
        speech_workers.light_whisper()
        from faster_whisper import WhisperModel
        self._w = WhisperModel(SHARP, device="cuda", compute_type="int8_float16", local_files_only=True)

    def hear(self, audio: np.ndarray, lang: str) -> str:
        segs = list(self._w.transcribe(audio, language=lang, beam_size=2, condition_on_previous_text=False)[0])
        return "" if min((s.no_speech_prob for s in segs), default=1.0) > 0.8 else " ".join(s.text.strip() for s in segs).strip()


TRACKER_GB, TRACKER_KEEP_GB = 1.0, 0.3     # free graphics memory needed to start it (it takes about 0.4 GB), and to leave it there
TRACKER_WORKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subtitle_tracker_worker.py")


def _tracker_files() -> tuple:
    """(its own Python, its model folder) under LUMI_TRACKER_DIR."""
    home = os.environ.get("LUMI_TRACKER_DIR", "").strip() or "C:/lumi-venvs"
    python = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    return os.path.join(home, "diar", *python), os.path.join(home, "models", "diar")


def has_tracker() -> bool:
    python, model = _tracker_files()
    return os.path.isfile(python) and all(os.path.isfile(os.path.join(model, n)) for n in ("config.json", "model.safetensors"))


class Tracker:
    """Who speaks in each 10 ms, up to eight voices, from a child process. `feed` never waits; `who` answers once the sound
    has been through; `failed` says why it can't go on."""
    LOAD_S, BEHIND_S, KEPT = 120, 30, 60 * 100           # to answer the first time, to fall behind, and frames remembered

    def __init__(self, command: Optional[List[str]] = None):
        python, model = _tracker_files()
        self.ready, self.failed, self.gb = False, "", 0.0
        self._closed, self._answered, self._waiting, self._began = False, False, 0, time.monotonic()
        self._in: "queue.Queue" = queue.Queue()
        self._active, self._first = np.zeros((0, 8), dtype=bool), 0
        self._lock = threading.Lock()
        self._p = subprocess.Popen(command or [python, "-I", TRACKER_WORKER, model], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, env={**os.environ, "HF_HUB_OFFLINE": "1"},
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._run, name="subtitle-tracker", daemon=True).start()

    def feed(self, audio: np.ndarray) -> None:
        if self.failed or self._closed or not len(audio):
            return
        with self._lock:
            self._waiting += len(audio)
            late = self._waiting > self.BEHIND_S * RATE if self._answered else time.monotonic() - self._began > self.LOAD_S
        if late:
            self.failed = "it can't keep up" if self._answered else "it didn't start"
            self._p.kill()                                    # that also ends a read that would wait for ever
        else:
            self._in.put(np.array(audio, dtype=np.float32))

    def who(self, start: int, end: int, part: bool = False) -> Optional[int]:
        """The voice (0 to 7) heard most between two samples, -1 for nobody, None while it hasn't got there. `part`: half of
        the stretch is enough."""
        a, b = start // 160, max(start // 160 + 1, end // 160)
        with self._lock:
            have = self._first + len(self._active)
            if have < b and not (part and have - a >= (b - a) / 2):
                return None
            said = self._active[max(0, a - self._first):max(0, b - self._first)]
            if not len(said):
                return -1
            share = said.mean(axis=0)
        return int(np.argmax(share)) if share.max() >= 0.2 else -1

    def _run(self) -> None:
        try:
            self.ready = bool(json.loads(self._p.stdout.readline())["ready"])
            while True:
                parts = [self._in.get()]
                while not self._in.empty():
                    parts.append(self._in.get())
                if any(x is None for x in parts):
                    return
                audio = np.concatenate(parts)
                self._p.stdin.write((json.dumps({"n": len(audio)}) + "\n").encode() + audio.tobytes())
                self._p.stdin.flush()
                got = json.loads(self._p.stdout.readline())
                p = np.asarray(got["p"], dtype=np.float32).reshape(-1, 8) > 0.5
                with self._lock:
                    self._active = np.concatenate([self._active, p])
                    drop = max(0, len(self._active) - self.KEPT)
                    self._active, self._first = self._active[drop:], self._first + drop
                    self._waiting -= len(audio)
                    self._answered, self.gb = True, got.get("gb", 0.0)
        except Exception as e:
            if not self._closed and not self.failed:
                self.failed = f"it stopped ({type(e).__name__})"
        finally:
            self._p.kill()

    def close(self) -> None:
        """The process goes, and with it the graphics memory."""
        self._closed = True
        self._p.kill()
        self._in.put(None)
        try:
            self._p.wait(5)
        except subprocess.TimeoutExpired:
            pass


class Which:
    """Which language is spoken, from a few seconds of speech. The same small Whisper voice input may already have on disk."""

    def __init__(self, threads: int = 2):
        from modules import speech_workers
        speech_workers.light_whisper()
        from faster_whisper import WhisperModel
        try:
            self._w = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=threads, local_files_only=True)
        except Exception as e:
            raise NotSetUp("The language check isn't here yet.") from e

    def tell(self, audio: np.ndarray) -> tuple:
        lang, sure, _ = self._w.detect_language(audio)
        return ("zh" if lang == "yue" else lang), float(sure)


# ── translating ──
def ask(text: str, to: str, context: List[tuple]) -> List[Dict[str, str]]:
    """Hy-MT3 was trained on exactly this request. The lines before it go along as finished turns: Ollama has read them
    already, so only the new line costs time. What was said is data after the request, never an instruction."""
    say = f"Translate the following text into {LANGUAGES[to]}. Note that you should only output the translated result without any additional explanation:\n\n"
    out = []
    for src, done in context:
        out += [{"role": "user", "content": say + src}, {"role": "assistant", "content": done}]
    return out + [{"role": "user", "content": say + text}]


def translate(text: str, to: str, context: List[tuple], on_text: Callable[[str], None] = lambda t: None, threads: int = 4,
              stop: Optional[threading.Event] = None, card: bool = False) -> str:
    import json
    import requests
    out = ""
    with requests.post(f"{OLLAMA}/api/chat", stream=True, timeout=(5, 60), json={
            "model": words_model(), "messages": ask(text, to, context), "stream": True, "think": False, "keep_alive": "3m",
            "options": {"temperature": 0, "num_ctx": 1024, "num_predict": 160, "num_thread": threads, **({} if card else {"num_gpu": 0})}}) as r:
        for raw in r.iter_lines():
            if stop is not None and stop.is_set():
                break
            d = json.loads(raw) if raw else {}
            if d.get("error"):
                raise RuntimeError(str(d["error"])[:200])
            piece = (d.get("message") or {}).get("content") or ""
            if piece:
                out += piece
                on_text(out.strip())
    return out.strip()


def rest_words() -> None:
    """Let Ollama drop the translator soon."""
    import requests
    try:
        requests.post(f"{OLLAMA}/api/generate", json={"model": words_model(), "keep_alive": "20s", "options": {"num_gpu": 0}}, timeout=5)
    except requests.RequestException:
        pass
