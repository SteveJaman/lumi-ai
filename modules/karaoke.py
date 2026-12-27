"""Karaoke: `!karaoke <song>` plays a rendered song from Documents\\Lumi Songs and shows
its lyrics in sync on Lumi Island.

A song is an audio file (.flac, .wav, .ogg, .mp3; e.g. exported from Synthesizer V or
ACE-Step) plus, beside it with the same name, an `.lrc` (line stamps `[mm:ss.xx]`, and
per-word stamps `<mm:ss.xx>` when present) or a `.json` ({"lines": [{"t", "text",
"words": [{"t", "w"}]}]}). Without a lyric file it still plays and the Island shows the title.

Playback goes through her TTS queue, so her mouth moves with the vocal, it reaches
Discord when she's in voice, and talking over her (barge-in) or `!karaoke stop` stops it.
Island: `karaoke_start` {title, lines, at (epoch ms when it started), duration} and
`karaoke_stop`; the Island times the highlight locally. `LUMI_SONGS_DIR` overrides the folder.
"""

from __future__ import annotations

import difflib
import glob
import io
import json
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

AUDIO_EXT = (".flac", ".wav", ".ogg", ".mp3")
_STAMP = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]")
_WORD = re.compile(r"<(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)>")
_OFFSET = re.compile(r"^\[offset:\s*([+-]?\d+)\]", re.I | re.M)

_hooks: Dict[str, Any] = {"push": None}
_now: Dict[str, Any] = {"song": None, "epoch": None, "show": None}


def songs_dir() -> str:
    env = os.environ.get("LUMI_SONGS_DIR")
    if env:
        return env
    home = os.path.expanduser("~")
    for cand in [os.path.join(home, "Documents", "Lumi Songs")] + sorted(
            glob.glob(os.path.join(home, "OneDrive*", "Documents", "Lumi Songs"))):
        if os.path.isdir(cand):
            return cand
    return os.path.join(home, "Documents", "Lumi Songs")


# ---- lyrics ----
def _secs(m: str, s: str) -> float:
    return int(m) * 60 + float(s.replace(":", "."))


def parse_lrc(text: str) -> List[Dict[str, Any]]:
    """[{t, text, words: [{t, w}]}] sorted by time. Handles several stamps on one line,
    enhanced-LRC word stamps and the [offset:ms] tag (positive = lyrics earlier)."""
    off = _OFFSET.search(text or "")
    shift = -int(off.group(1)) / 1000 if off else 0.0
    lines: List[Dict[str, Any]] = []
    for raw in (text or "").splitlines():
        stamps = []
        rest = raw.strip()
        while True:
            m = _STAMP.match(rest)
            if not m:
                break
            stamps.append(_secs(m.group(1), m.group(2)))
            rest = rest[m.end():]
        if not stamps:
            continue
        words = []
        if _WORD.search(rest):
            parts = _WORD.split(rest)            # [lead, m, s, word, m, s, word, ...]
            lead = parts[0].strip()
            if lead:
                words.append({"t": None, "w": lead})
            for i in range(1, len(parts) - 2, 3):
                w = parts[i + 2].strip()
                if w:
                    words.append({"t": round(_secs(parts[i], parts[i + 1]) + shift, 3), "w": w})
            plain = " ".join(w["w"] for w in words)
        else:
            plain = " ".join(rest.split())
        for t in stamps:
            t0 = round(max(0.0, t + shift), 3)
            ws = [{"t": (w["t"] if w["t"] is not None else t0), "w": w["w"]} for w in words]
            lines.append({"t": t0, "text": plain, "words": ws})
    lines.sort(key=lambda l: l["t"])
    return lines


def parse_json(data: Any) -> List[Dict[str, Any]]:
    items = data.get("lines") if isinstance(data, dict) else data
    out = []
    for it in items or []:
        if not isinstance(it, dict) or "t" not in it:
            continue
        words = [{"t": float(w["t"]), "w": str(w["w"])} for w in it.get("words") or []
                 if isinstance(w, dict) and "t" in w and "w" in w]
        text = str(it.get("text") or " ".join(w["w"] for w in words))
        out.append({"t": float(it["t"]), "text": text, "words": words})
    out.sort(key=lambda l: l["t"])
    return out


def load_lyrics(audio_path: str) -> List[Dict[str, Any]]:
    stem = os.path.splitext(audio_path)[0]
    for ext, parse in ((".lrc", parse_lrc), (".json", None)):
        p = stem + ext
        if not os.path.isfile(p):
            continue
        try:
            with open(p, encoding="utf-8-sig") as f:
                return parse_lrc(f.read()) if parse else parse_json(json.load(f))
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"[Karaoke] couldn't read {os.path.basename(p)}: {e}")
    return []


# ---- the library ----
def list_songs(folder: Optional[str] = None) -> List[Dict[str, Any]]:
    folder = folder or songs_dir()
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    out = []
    for n in names:
        stem, ext = os.path.splitext(n)
        if ext.lower() in AUDIO_EXT:
            base = os.path.join(folder, stem)
            out.append({"title": stem, "path": os.path.join(folder, n),
                        "lyrics": os.path.isfile(base + ".lrc") or os.path.isfile(base + ".json")})
    return out


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def find(name: str, songs: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    want = _norm(name)
    if not want or not songs:
        return None
    for s in songs:
        if _norm(s["title"]) == want:
            return s
    hits = [s for s in songs if want in _norm(s["title"])]
    if hits:
        return min(hits, key=lambda s: len(s["title"]))
    best = difflib.get_close_matches(want, [_norm(s["title"]) for s in songs], n=1, cutoff=0.6)
    return next((s for s in songs if _norm(s["title"]) == best[0]), None) if best else None


def to_wav(path: str):
    """(16-bit WAV bytes, seconds)."""
    import soundfile as sf
    data, rate = sf.read(path, dtype="int16", always_2d=True)
    buf = io.BytesIO()
    sf.write(buf, data, rate, format="WAV", subtype="PCM_16")
    return buf.getvalue(), len(data) / float(rate)


# ---- playing ----
def _push(msg: Dict[str, Any]) -> None:
    push = _hooks.get("push")
    if push:
        try:
            push(msg)
        except Exception:
            pass


def _tts(modules):
    return next((m for m in modules or () if m.__class__.__name__ == "TTS"), None)


def play(signals, modules, song: Dict[str, Any], decode: Callable = to_wav,
         clock: Callable[[], float] = time.time, wait_s: float = 20.0) -> None:
    """Decode, queue on her voice, tell the Island when it starts and when it ends."""
    tts = _tts(modules)
    wav, duration = decode(song["path"])
    lines = load_lyrics(song["path"])
    epoch = getattr(signals, "speech_epoch", 0)
    _now.update(song=song["title"], epoch=epoch)
    tts.audio_queue.put((f"♪ {song['title']}", wav, epoch))
    deadline = clock() + wait_s
    while not getattr(signals, "AI_speaking", False):          # it starts after what she's saying now
        if clock() > deadline or getattr(signals, "speech_epoch", 0) != epoch:
            _now.update(song=None, show=None)
            return
        time.sleep(0.05)
    show = {"type": "karaoke_start", "title": song["title"], "lines": lines,
            "at": int(clock() * 1000), "duration": round(duration, 2)}
    _now["show"] = show                      # the web Stage page reads it (modules/stage.py)
    _push(show)
    from modules import perception
    perception.note("music", "karaoke", f"Lumi is singing {song['title']}", silent=True)
    while getattr(signals, "AI_speaking", False) and getattr(signals, "speech_epoch", 0) == epoch:
        time.sleep(0.1)
    _now.update(song=None, show=None)
    _push({"type": "karaoke_stop"})


def stop(signals, modules) -> bool:
    if not _now.get("song"):
        return False
    tts = _tts(modules)
    if tts is not None:
        tts.interrupt("karaoke")
    _now.update(song=None, show=None)
    _push({"type": "karaoke_stop"})
    return True


def command(arg: str, signals, modules) -> str:
    """!karaoke (list), <song>, stop, voice [lux] <audio file>, add [duet] [harmony] [stems] <audio file>."""
    arg = (arg or "").strip()
    head, _, rest = arg.partition(" ")
    if head.lower() in ("add", "voice") and rest.strip():
        from modules import singing
        try:
            if head.lower() == "add":
                ways, path = singing.ways_in(rest)
                return singing.add(path, ways=ways)
            who, _, path = rest.strip().partition(" ")
            return singing.set_voice(path, "lux") if who.lower() == "lux" and path.strip() else singing.set_voice(rest)
        except ValueError as e:
            return str(e)
    songs = list_songs()
    if arg.lower() in ("stop", "off"):
        return "Stopped. Hold your applause." if stop(signals, modules) else "I'm not singing anything."
    if not arg:
        if not songs:
            return f"No songs yet. Put an audio file (and an .lrc beside it) in {songs_dir()}."
        listing = ", ".join(s["title"] + ("" if s["lyrics"] else " (no lyrics)") for s in songs[:12])
        return f"Songs I know: {listing}. !karaoke <name> to sing one."
    if _now.get("song"):
        return f"I'm already singing {_now['song']}. !karaoke stop first."
    song = find(arg, songs)
    if song is None:
        return f"I don't have a song called \"{arg[:60]}\". !karaoke lists them."
    if _tts(modules) is None:
        return "My voice isn't running, so I can't sing."

    def run():
        try:
            play(signals, modules, song)
        except Exception as e:
            _now.update(song=None, show=None)
            print(f"[Karaoke] couldn't play {song['title']}: {type(e).__name__}: {e}")
    threading.Thread(target=run, name="karaoke", daemon=True).start()
    extra = "" if song["lyrics"] else " No lyric file for this one, so no words on the Island."
    return f"Singing {song['title']}.{extra}"


def install(push) -> None:
    _hooks["push"] = push
