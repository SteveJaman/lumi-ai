"""
Lumi makes finished songs, Suno-style: music_generate turns a style prompt and lyrics into a
rendered song (vocals and instruments, as audio) with ACE-Step 1.5, a local open model (MIT).

How it runs:
  * ACE-Step lives in its own folder and environment (ACESTEP_DIR in .env, a per-machine path).
    Each song is one process (scripts/acestep_generate.py run with ACE-Step's python), so its
    VRAM is all freed when the song is done; nothing stays loaded beside Lumi's chat model.
  * Before a song, Lumi asks Ollama to unload its models (keep_alive 0) so the 11 GB card has
    room; the next chat turn loads them again. The model is used with CPU offload.
  * The song is saved to Documents\\Lumi Songs under its title (never overwriting) and played
    in the default player unless play is false.

Lyrics use section tags, e.g. "[verse]\\n...\\n[chorus]\\n..."; no lyrics means instrumental.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from typing import Optional

AGENT = "operate"
CONFIRM_TOOLS: set = set()
TASKS = {"music_generate": "Making a song"}
RUNNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "acestep_generate.py")
TIMEOUT_S = 30 * 60                       # first run also downloads the models (~10 GB)
LANGS = {"en": "en", "english": "en", "ja": "ja", "japanese": "ja", "zh": "zh", "chinese": "zh",
         "es": "es", "spanish": "es", "fr": "fr", "french": "fr", "ko": "ko", "korean": "ko"}

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "music_generate",
        "description": "Make a finished song as audio (vocals and instruments) from a style prompt and lyrics, then play it.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string"},
            "prompt": {"type": "string", "description": "genre, mood, instruments, voice"},
            "lyrics": {"type": "string", "description": "[verse]/[chorus] tagged; empty = instrumental"},
            "seconds": {"type": "integer", "description": "10-480"},
            "bpm": {"type": "integer"},
            "key": {"type": "string", "description": "e.g. A minor"},
            "language": {"type": "string", "description": "en, ja, zh..."}},
            "required": ["prompt"]}}},
]


class GenerateError(ValueError):
    """Bad song request, said in words the model can fix."""


def acestep_dir() -> Optional[str]:
    path = os.environ.get("ACESTEP_DIR", "").strip().strip('"')
    return path if path and os.path.isdir(path) else None


def acestep_python(root: str) -> str:
    return os.path.join(root, ".venv", "Scripts", "python.exe")


def build_job(args: dict, save_dir: str) -> dict:
    """The runner's job from the tool arguments. Raises GenerateError."""
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        raise GenerateError("Describe the song in prompt (genre, mood, instruments, voice).")
    if len(prompt) > 500:
        raise GenerateError("Keep the prompt under 500 characters.")
    lyrics = str(args.get("lyrics") or "").strip()
    if len(lyrics) > 4000:
        raise GenerateError("Keep the lyrics under 4000 characters.")
    try:
        seconds = int(args.get("seconds") or 120)
        bpm = int(args["bpm"]) if args.get("bpm") not in (None, "") else None
    except (TypeError, ValueError):
        raise GenerateError("seconds and bpm must be whole numbers.")
    if not 10 <= seconds <= 480:
        raise GenerateError("seconds must be between 10 and 480 (8 minutes on this card).")
    if bpm is not None and not 30 <= bpm <= 300:
        raise GenerateError("bpm must be between 30 and 300.")
    lang = str(args.get("language") or "").strip().lower()
    if lang and lang not in LANGS:
        raise GenerateError(f"language must be one of {', '.join(sorted(set(LANGS.values())))}.")
    return {"prompt": prompt, "lyrics": lyrics or "[Instrumental]", "instrumental": not lyrics,
            "seconds": seconds, "bpm": bpm, "key": str(args.get("key") or "").strip(),
            "language": LANGS.get(lang, "unknown"), "seed": int(args.get("seed", -1) or -1),
            "format": "flac", "save_dir": save_dir}


def free_vram() -> list:
    """Ask Ollama to unload every loaded model (keep_alive 0). Returns the names it unloaded."""
    try:
        import requests
        from constants import LLM_ENDPOINT
        loaded = requests.get(f"{LLM_ENDPOINT}/api/ps", timeout=3).json().get("models", []) or []
        names = [m.get("name") or m.get("model") for m in loaded]
        for name in names:
            requests.post(f"{LLM_ENDPOINT}/api/generate", json={"model": name, "keep_alive": 0}, timeout=10)
        return names
    except Exception:
        return []


async def run_job(root: str, job: dict, timeout: float = TIMEOUT_S) -> dict:
    """Run scripts/acestep_generate.py with ACE-Step's python; return its LUMI_RESULT."""
    proc = await asyncio.create_subprocess_exec(
        acestep_python(root), RUNNER, cwd=root,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(json.dumps(job).encode("utf-8")), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return {"ok": False, "error": f"ACE-Step didn't finish within {timeout / 60:.0f} minutes."}
    for line in out.decode("utf-8", "replace").splitlines():
        if line.startswith("LUMI_RESULT "):
            return json.loads(line[len("LUMI_RESULT "):])
    tail = err.decode("utf-8", "replace").strip().splitlines()[-3:]
    return {"ok": False, "error": "ACE-Step stopped without a result: " + " | ".join(tail)[:300]}


def available(ctx) -> bool:
    root = acestep_dir()
    return bool(root and os.path.isfile(acestep_python(root)))


def _play(path: str) -> None:
    try:
        os.startfile(path)                                 # the default audio player (Windows)
    except Exception:
        pass


def wav_bytes(path: str) -> bytes:
    """The song as 16-bit WAV bytes, which Lumi's voice output plays."""
    import io
    import soundfile as sf
    data, rate = sf.read(path, dtype="int16", always_2d=True)
    buf = io.BytesIO()
    sf.write(buf, data, rate, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def perform(ctx, path: str, caption: str) -> bool:
    """Lumi sings it herself: the song goes on her own voice queue (speakers / Discord per her audio
    mode, the browser, subtitles, her avatar's mouth), after anything she is already saying.
    Talking over her stops it like her speech (barge-in). False when her voice isn't running."""
    signals = getattr(ctx, "signals", None)
    tts = getattr(signals, "tts_instance", None)
    if tts is None or not hasattr(tts, "audio_queue"):
        return False
    tts.audio_queue.put((caption, wav_bytes(path), getattr(signals, "speech_epoch", 0)))
    return True


def lyrics_seconds(lyrics: str) -> int:
    """A length that fits the lyrics: about 4 s a sung line, plus an intro and an ending."""
    lines = [l for l in (lyrics or "").splitlines() if l.strip() and not l.strip().startswith("[")]
    return max(20, min(240, 12 + 4 * len(lines)))


async def sing(args: dict, ctx) -> str:
    """sing_song's "lumi" mode: Lumi sings the lyrics herself, no editor needed."""
    lyrics = str(args.get("lyrics") or "").strip()
    if not lyrics:
        return "Error: give the lyrics to sing (use [verse] / [chorus] lines)."
    import constants
    style = str(args.get("style") or getattr(constants, "LUMI_SINGING_STYLE", "")
                or "bright pop, clear female vocals, warm and expressive").strip()
    return await run_tool("music_generate", {
        "title": args.get("title"), "prompt": style, "lyrics": lyrics,
        "seconds": args.get("seconds") or lyrics_seconds(lyrics), "bpm": args.get("bpm"),
        "key": args.get("key"), "language": args.get("lang") or args.get("language"),
        "play": args.get("play", True)}, ctx)


async def run_tool(name: str, args, ctx) -> str:
    if name != "music_generate":
        return f"Error: unknown song tool {name}."
    args = args if isinstance(args, dict) else {}
    from modules.vocaloid_tools import song_dir, _safe_title, _new_path
    root = acestep_dir()
    if not root or not os.path.isfile(acestep_python(root)):
        return "Error: ACE-Step isn't installed (set ACESTEP_DIR in .env to its folder)."
    folder = song_dir()
    work = os.path.join(folder, ".acestep")
    try:
        job = build_job(args, work)
    except GenerateError as e:
        return f"Error: {e}"
    os.makedirs(work, exist_ok=True)
    loop = asyncio.get_running_loop()
    unloaded = await loop.run_in_executor(None, free_vram)
    result = await run_job(root, job)
    if not result.get("ok"):
        return f"Error: {result.get('error', 'ACE-Step failed')}"
    title = _safe_title(str(args.get("title") or ""))
    ext = os.path.splitext(result["path"])[1] or ".flac"
    path = _new_path(folder, title, ext)
    shutil.move(result["path"], path)
    played = ""
    if args.get("play", True):
        if perform(ctx, path, f"♪ {title}"):
            played = " and singing it now through Lumi's own voice output"
        else:
            _play(path)
            played = " and playing it"
    kind = "instrumental" if job["instrumental"] else "song with vocals"
    note = f" (unloaded {', '.join(unloaded)} first to free the GPU)" if unloaded else ""
    return (f"Made {title}{ext}: a {job['seconds']} s {kind} in {result.get('seconds', '?')} s{note}. "
            f"Saved to {path}{played}.")
