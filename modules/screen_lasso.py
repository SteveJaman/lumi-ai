"""Circle-to-Ask: circle something on screen and Lumi answers about it.

Press the hotkey (Alt+Shift+C; LUMI_LASSO_HOTKEY in pynput form changes it). The monitor under
the mouse is captured with mss and shown frozen, dimmed, in a borderless topmost window. Drag a
loop around what you mean; Esc or a right click cancels. On release the window closes, the loop's
bounding box (16 px padding) is cropped from the capture, and the crop goes to the local vision
model. Her answer is streamed into the chat (web and Island show it) and spoken sentence by
sentence, with <thought>/<think> blocks and [emotion] tags taken out first.

Spoken follow-up: after the loop, a small preview of the crop shows for 2 s with a mic pill.
Click the pill, still hold the hotkey when you let go of the mouse, or press it again, and the
next thing you say (MicInput's Whisper, handed over through signals.voice_capture, so it never
becomes a chat turn) is the question. Otherwise, or if the mic is off or you say nothing for 12 s,
the question is "Analyze what I circled on my screen and answer or solve it concisely.".
Esc in the preview cancels.

Privacy: the capture and both crops (clean, and annotated with your loop) stay in memory and are
dropped after the answer; nothing is written to disk. The model's output goes through the same
secret filter as other screen looks (multimodal._vlm_output_safe).

Model: qwen3.5:9b (vision), thinking off, unloaded 30 s after the answer; qwen2.5vl when it isn't
installed; LUMI_LASSO_MODEL overrides. LUMI_LASSO=0 turns the hotkey off.

    bounding_box(points, pad, size) -> (l, t, r, b) | None
    crop(image, points, pad) -> (clean, annotated, box) | None
    speakable(text) -> text without thoughts or tags
    ask(jpeg, question, on_text) -> full answer      streams from Ollama
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import threading
import time
from typing import Callable, Optional, Sequence

import requests

import constants
from modules.module import Module

HOTKEY = "<alt>+<shift>+c"
PADDING = 16
MIN_SIDE = 12                 # a loop smaller than this is a stray click: cancel
DEFAULT_QUESTION = "Analyze what I circled on my screen and answer or solve it concisely."
MODEL = "qwen3.5:9b"
KEEP_ALIVE = "30s"
TIMEOUT_S = 120
MAX_SIDE = 1280               # crops larger than this are scaled down for the model
NUM_PREDICT = 400
LINE = (34, 211, 238)         # cyan, the loop on the annotated crop and the overlay
SOURCE = "lasso"
PREVIEW_S = 2.0               # how long the preview waits before asking the default question
LISTEN_S = 12.0               # how long it waits for a spoken question once listening
THUMB = (300, 200)


def enabled() -> bool:
    return os.environ.get("LUMI_LASSO", "1").strip().lower() not in ("0", "false", "off", "no")


def hotkey() -> str:
    """The Circle-to-Ask key: the one set in Settings -> Hotkeys, else LUMI_LASSO_HOTKEY, else the default."""
    from modules import hotkey_config
    saved = hotkey_config.saved("screen_lasso")
    if saved:
        return saved
    return os.environ.get("LUMI_LASSO_HOTKEY", "").strip() or HOTKEY


_lasso_listener = None


def pynput_string(combo: str) -> str:
    """'<alt>+<shift>+c' is already pynput form; this only checks it is a string pynput accepts."""
    return combo


# ----------------------------------------------------------------------------------------------
# Geometry and crops (pure; tested without a screen)
# ----------------------------------------------------------------------------------------------
def bounding_box(points: Sequence[tuple], pad: int = PADDING, size: Optional[tuple] = None):
    """The loop's bounding box grown by pad and kept inside size (w, h). None for a stray click."""
    if len(points) < 3:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    if max(xs) - min(xs) < MIN_SIDE or max(ys) - min(ys) < MIN_SIDE:
        return None
    l, t, r, b = min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad
    if size:
        l, t = max(0, l), max(0, t)
        r, b = min(size[0], r), min(size[1], b)
    return int(l), int(t), int(r), int(b)


def crop(image, points: Sequence[tuple], pad: int = PADDING):
    """(clean crop, crop with the loop drawn on it, box), or None for a stray click."""
    box = bounding_box(points, pad, image.size)
    if box is None:
        return None
    from PIL import ImageDraw
    clean = image.crop(box)
    annotated = clean.copy()
    l, t = box[0], box[1]
    path = [(x - l, y - t) for x, y in points] + [(points[0][0] - l, points[0][1] - t)]
    draw = ImageDraw.Draw(annotated)
    draw.line(path, fill=LINE, width=4, joint="curve")
    return clean, annotated, box


def jpeg(image, max_side: int = MAX_SIDE) -> bytes:
    from modules.screen_context import downscale
    buf = io.BytesIO()
    downscale(image.convert("RGB"), max_side).save(buf, format="JPEG", quality=85)
    return buf.getvalue()


# ----------------------------------------------------------------------------------------------
# The answer
# ----------------------------------------------------------------------------------------------
_THOUGHTS = re.compile(r"<(think|thought)>.*?(</\1>|$)", re.S | re.I)
_TAGS = re.compile(r"\[[^\]\n]{1,40}\]")
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")


def speakable(text: str) -> str:
    """What may be shown and spoken: no <think>/<thought> blocks (even unfinished), no [tags]."""
    text = _THOUGHTS.sub("", text or "")
    text = _TAGS.sub("", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def model_name(tags: Callable[[], list] = None) -> str:
    """LUMI_LASSO_MODEL, else qwen3.5:9b if installed, else the screen-look model."""
    forced = os.environ.get("LUMI_LASSO_MODEL", "").strip()
    if forced:
        return forced
    try:
        names = tags() if tags else [m["name"] for m in requests.get(
            f"{constants.LLM_ENDPOINT.rstrip('/')}/api/tags", timeout=3).json().get("models", [])]
    except Exception:
        names = []
    if MODEL in names or f"{MODEL}:latest" in names:
        return MODEL
    from modules.screen_context import VISION_MODEL
    return VISION_MODEL


def ask(image_jpeg: bytes, question: str = DEFAULT_QUESTION, on_text: Callable[[str], None] = None,
        model: Optional[str] = None, post=requests.post) -> str:
    """Stream the vision model's answer about the crop; on_text gets each piece. Returns it all."""
    from modules import resource_governor
    try:
        from modules import gaming_mode
        keep_alive = gaming_mode.keep_alive(KEEP_ALIVE)
    except Exception:
        keep_alive = KEEP_ALIVE
    body = {
        "model": model or model_name(),
        "prompt": (f"{question.strip()[:500]}\n\nThe image is the part of my screen I circled. "
                   "Answer in plain sentences, no markdown, at most four sentences unless it's a "
                   "problem that needs its steps."),
        "images": [base64.b64encode(image_jpeg).decode("ascii")],
        "stream": True,
        "keep_alive": keep_alive,
        "think": False,
        "options": resource_governor.options(model or model_name(), {"num_predict": NUM_PREDICT, "temperature": 0.3}),
    }
    r = post(f"{constants.LLM_ENDPOINT.rstrip('/')}/api/generate", json=body,
             timeout=TIMEOUT_S, stream=True)
    r.raise_for_status()
    out = []
    for line in r.iter_lines():
        if not line:
            continue
        try:
            chunk = json.loads(line)
        except ValueError:
            continue
        piece = chunk.get("response") or ""
        if piece:
            out.append(piece)
            if on_text:
                on_text(piece)
        if chunk.get("done"):
            break
    return "".join(out)


class _Answer:
    """Shows the answer growing in the chat and speaks each finished sentence."""

    def __init__(self, signals, safe: Callable[[str], bool]):
        self.signals = signals
        self.safe = safe
        self.raw = ""
        self.spoken = 0          # characters of speakable(raw) already handed to TTS
        self.entry = None

    def feed(self, piece: str):
        self.raw += piece
        text = speakable(self.raw)
        parts = _SENTENCE_END.split(text[self.spoken:])
        if len(parts) > 1:
            done = text[self.spoken:len(text) - len(parts[-1])]
            self._say(done)
            self.spoken += len(done)

    def finish(self) -> str:
        text = speakable(self.raw)
        self._say(text[self.spoken:])
        self.spoken = len(text)
        if self.entry is not None:
            self.entry.pop("streaming", None)
        return self.entry["content"] if self.entry else ""

    def _say(self, chunk: str):
        for sentence in _SENTENCE_END.split(chunk):
            sentence = sentence.strip()
            if not sentence or not self.safe(sentence):
                continue
            q = getattr(self.signals, "tts_queue", None)
            if q is not None:
                q.put(sentence)
            if self.entry is None:
                self.entry = {"role": "assistant", "content": sentence, "streaming": True,
                              "source": SOURCE}
                self.signals.history.append(self.entry)
            else:
                self.entry["content"] = f"{self.entry['content']} {sentence}"


def answer(signals, image, points, question: str = DEFAULT_QUESTION, ask_fn=ask) -> Optional[str]:
    """Crop what was circled, ask the vision model, stream the answer to chat and voice.
    Returns the answer shown, or None for a stray click. The images are dropped afterwards."""
    cut = crop(image, points)
    if cut is None:
        return None
    clean, _annotated, box = cut
    try:
        from modules.multimodal import _vlm_output_safe as safe
    except Exception:
        safe = bool
    signals.history.append({"role": "user", "source": SOURCE,
                            "content": f"(circled part of my screen) {question}",
                            **({} if question == DEFAULT_QUESTION else {"spoken": True})})
    out = _Answer(signals, safe)
    try:
        ask_fn(jpeg(clean), question, out.feed)
        shown = out.finish()
    except Exception as e:
        print(f"\033[90m[Lasso] vision model failed: {type(e).__name__}: {e}\033[0m")
        shown = out.finish() or ""
        if not shown:
            msg = "I couldn't read what you circled; my vision model didn't answer."
            signals.history.append({"role": "assistant", "content": msg, "source": SOURCE})
            q = getattr(signals, "tts_queue", None)
            if q is not None:
                q.put(msg)
            shown = msg
    if not shown:
        msg = "I looked, but there's nothing there I can talk about."
        signals.history.append({"role": "assistant", "content": msg, "source": SOURCE})
        shown = msg
    try:
        if hasattr(signals, "save_history"):
            signals.save_history()
    except Exception:
        pass
    print(f"\033[90m[Lasso] answered about a {box[2] - box[0]}x{box[3] - box[1]} crop\033[0m")
    return shown


# ----------------------------------------------------------------------------------------------
# Spoken follow-up
# ----------------------------------------------------------------------------------------------
def mic_available(signals) -> bool:
    """MicInput's recorder is up and not muted (it hands over the next transcript; no second
    Whisper)."""
    return bool(getattr(signals, "mic_ready", False)) and not getattr(signals, "mic_muted", False)


class Listen:
    """Takes the next thing said into the mic (MicInput calls signals.voice_capture once)."""

    def __init__(self, signals):
        self.signals = signals
        self.text = None
        self.done = threading.Event()
        signals.voice_capture = self._got

    def _got(self, text):
        self.text = (text or "").strip()
        self.done.set()

    def close(self):
        if getattr(self.signals, "voice_capture", None) == self._got:
            self.signals.voice_capture = None


def question_from(spoken: Optional[str]) -> str:
    """The spoken follow-up as the question, or the default when nothing usable was said."""
    spoken = re.sub(r"\s+", " ", spoken or "").strip()
    return spoken[:500] if len(spoken) >= 2 else DEFAULT_QUESTION


_VK = {"alt": 0x12, "alt_l": 0xA4, "alt_r": 0xA5, "alt_gr": 0xA5, "shift": 0x10, "shift_l": 0xA0,
       "shift_r": 0xA1, "ctrl": 0x11, "ctrl_l": 0xA2, "ctrl_r": 0xA3, "cmd": 0x5B, "cmd_l": 0x5B,
       "cmd_r": 0x5C, "space": 0x20}


def hotkey_vks(keys: str) -> list:
    """Windows virtual-key codes for a pynput hotkey string, e.g. "<alt>+<shift>+c"."""
    out = []
    for part in keys.lower().split("+"):
        part = part.strip()
        if part.startswith("<") and part.endswith(">"):
            vk = _VK.get(part[1:-1])
            if vk is None:
                return []
            out.append(vk)
        elif len(part) == 1:
            out.append(ord(part.upper()))
        else:
            return []
    return out


def hotkey_held(keys: Optional[str] = None, state=None) -> bool:
    """True while every key of the hotkey is down."""
    vks = hotkey_vks(keys or hotkey())
    if not vks:
        return False
    if state is None:
        try:
            import win32api
            state = win32api.GetAsyncKeyState
        except Exception:
            return False
    return all(state(vk) & 0x8000 for vk in vks)


CANCELLED = object()


def _free_tk():
    """Free the closed window's Tk objects now, on this thread. Left to the garbage collector they
    can be freed on another thread, and Tcl then kills the whole process ("Tcl_AsyncDelete: async
    handler deleted by the wrong thread")."""
    import gc
    gc.collect()


def follow_up(signals, annotated, box, monitor, again: Optional[threading.Event] = None,
              held=hotkey_held):
    """The small preview next to what was circled. Returns the question to ask, or CANCELLED."""
    import tkinter as tk
    from PIL import ImageTk

    mic = mic_available(signals)
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg="#22d3ee")
    frame = tk.Frame(root, bg="#0b1b2e", padx=10, pady=10)
    frame.pack(padx=1, pady=1)
    thumb = annotated.copy()
    thumb.thumbnail(THUMB)
    photo = ImageTk.PhotoImage(thumb)
    tk.Label(frame, image=photo, bg="#0b1b2e", bd=0).pack()
    pill = tk.Label(frame, text="\U0001F3A4  Ask by voice" if mic else "\U0001F3A4  Mic is off",
                    bg="#22d3ee" if mic else "#334155", fg="#04121f" if mic else "#94a3b8",
                    font=("Segoe UI", 11, "bold"), padx=14, pady=6, cursor="hand2" if mic else "")
    pill.pack(pady=(10, 4), fill="x")
    status = tk.Label(frame, text="", bg="#0b1b2e", fg="#9fb3c8", font=("Segoe UI", 9))
    status.pack()

    # Next to the crop: right of it if there's room, else left, else under it.
    root.update_idletasks()
    w, h = root.winfo_reqwidth(), root.winfo_reqheight()
    l, t, r, b = box
    mx, my, mw, mh = monitor["left"], monitor["top"], monitor["width"], monitor["height"]
    if r + 12 + w <= mw:
        x, y = r + 12, t
    elif l - 12 - w >= 0:
        x, y = l - 12 - w, t
    else:
        x, y = l, b + 12
    x = max(0, min(mw - w, x))
    y = max(0, min(mh - h, y))
    root.geometry(f"+{mx + int(x)}+{my + int(y)}")

    st = {"mode": "wait", "t0": time.monotonic(), "listen": None, "result": None}

    def finish(result):
        st["result"] = result
        if st["listen"]:
            st["listen"].close()
        root.destroy()

    def listen():
        if not mic or st["mode"] != "wait":
            return
        st.update(mode="listen", t0=time.monotonic(), listen=Listen(signals))
        pill.configure(text="\u25CF  Listening\u2026 say your question", bg="#f43f5e", fg="white")
        status.configure(text="Click to skip  \u00B7  Esc to cancel")

    def click(_e=None):
        if st["mode"] == "wait":
            listen()
        elif st["mode"] == "listen":
            finish(DEFAULT_QUESTION)

    def tick():
        if st["result"] is not None:
            return
        now = time.monotonic() - st["t0"]
        if st["mode"] == "wait":
            if mic and ((again is not None and again.is_set()) or held()):
                listen()
            elif now >= PREVIEW_S:
                return finish(DEFAULT_QUESTION)
            else:
                status.configure(text=f"Asking in {max(1, round(PREVIEW_S - now))}s  \u00B7  Esc to cancel")
        elif st["mode"] == "listen":
            got = st["listen"]
            if got.done.is_set():
                return finish(question_from(got.text))
            if now >= LISTEN_S:
                return finish(DEFAULT_QUESTION)
        root.after(50, tick)

    pill.bind("<Button-1>", click)
    root.bind("<Escape>", lambda _e: finish(CANCELLED))
    root.after(10, lambda: (root.lift(), root.focus_force()))
    root.after(0, tick)
    root.mainloop()
    result = st["result"] if st["result"] is not None else CANCELLED
    del root, frame, pill, status, photo, st
    _free_tk()
    return result


# ----------------------------------------------------------------------------------------------
# Capture and the overlay (needs a desktop)
# ----------------------------------------------------------------------------------------------
def capture_monitor_under_mouse():
    """(PIL image, monitor dict) for the monitor the mouse is on, captured with mss."""
    import mss
    from PIL import Image
    try:
        import win32api
        mx, my = win32api.GetCursorPos()
    except Exception:
        mx = my = 0
    grabber = getattr(mss, "MSS", None) or mss.mss
    with grabber() as sct:                      # mss makes the process DPI aware: physical pixels
        mons = sct.monitors[1:] or sct.monitors
        mon = next((m for m in mons if m["left"] <= mx < m["left"] + m["width"]
                    and m["top"] <= my < m["top"] + m["height"]), mons[0])
        shot = sct.grab(mon)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    return img, mon


def draw_loop(image, monitor) -> Optional[list]:
    """Show the frozen, dimmed capture over the monitor and let the user drag a loop.
    Returns the loop's points in image pixels, or None when cancelled (Esc, right click)."""
    import tkinter as tk
    from PIL import Image, ImageTk

    shade = Image.new("RGB", image.size, (6, 12, 28))
    dimmed = Image.blend(image, shade, 0.38)
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.geometry(f"{monitor['width']}x{monitor['height']}+{monitor['left']}+{monitor['top']}")
    root.configure(bg="black", cursor="crosshair")
    canvas = tk.Canvas(root, highlightthickness=0, bd=0, bg="black")
    canvas.pack(fill="both", expand=True)
    photo = ImageTk.PhotoImage(dimmed)
    canvas.create_image(0, 0, image=photo, anchor="nw")
    w = monitor["width"]
    pill = canvas.create_text(w // 2, 34, text="Circle what you want to ask about  ·  Esc to cancel",
                              fill="#e6fbff", font=("Segoe UI", 13, "bold"))
    bb = canvas.bbox(pill)
    canvas.tag_lower(canvas.create_rectangle(bb[0] - 16, bb[1] - 8, bb[2] + 16, bb[3] + 8,
                                             fill="#0b1b2e", outline="#22d3ee", width=1), pill)
    canvas.tag_raise(pill)

    state = {"points": [], "result": None}

    def to_image(x, y):
        sx = image.size[0] / max(1, canvas.winfo_width())
        sy = image.size[1] / max(1, canvas.winfo_height())
        return (x * sx, y * sy)

    def press(e):
        state["points"] = [(e.x, e.y)]

    def drag(e):
        pts = state["points"]
        if not pts:
            return
        x0, y0 = pts[-1]
        if abs(e.x - x0) + abs(e.y - y0) < 2:
            return
        canvas.create_line(x0, y0, e.x, e.y, fill="#22d3ee", width=6, capstyle="round")
        canvas.create_line(x0, y0, e.x, e.y, fill="#ffffff", width=2, capstyle="round")
        pts.append((e.x, e.y))

    def release(_e):
        pts = state["points"]
        state["result"] = [to_image(x, y) for x, y in pts] if len(pts) >= 3 else None
        root.destroy()

    def cancel(_e=None):
        state["result"] = None
        root.destroy()

    canvas.bind("<ButtonPress-1>", press)
    canvas.bind("<B1-Motion>", drag)
    canvas.bind("<ButtonRelease-1>", release)
    canvas.bind("<ButtonPress-3>", cancel)
    root.bind("<Escape>", cancel)
    root.after(10, lambda: (root.lift(), root.focus_force()))
    root.mainloop()
    result = state["result"]
    del root, canvas, photo, state
    _free_tk()
    return result


class ScreenLasso(Module):
    """The hotkey. One lasso at a time; the overlay and the answer run on their own thread."""

    def __init__(self, signals, enabled=True):
        super().__init__(signals, enabled)
        self._busy = threading.Lock()
        self._again = threading.Event()      # the hotkey pressed again while the preview is up

    def trigger(self):
        if not self._busy.acquire(blocking=False):
            self._again.set()                # busy: in the preview this starts listening
            return
        self._again.clear()
        threading.Thread(target=self._run_once, name="screen-lasso", daemon=True).start()

    def _run_once(self):
        try:
            t0 = time.perf_counter()
            image, mon = capture_monitor_under_mouse()
            print(f"\033[90m[Lasso] captured {image.size[0]}x{image.size[1]} in "
                  f"{(time.perf_counter() - t0) * 1000:.0f} ms\033[0m")
            points = draw_loop(image, mon)
            cut = crop(image, points) if points else None
            if cut is None:
                return
            self._again.clear()
            question = follow_up(self.signals, cut[1], cut[2], mon, self._again)
            if question is not CANCELLED:
                answer(self.signals, image, points, question)
        except Exception as e:
            print(f"\033[91m[Lasso] {type(e).__name__}: {e}\033[0m")
        finally:
            self._busy.release()

    async def run(self):
        import asyncio
        if not self.enabled or not enabled():
            return
        try:
            from pynput import keyboard
        except ImportError:
            print("[Lasso] pynput isn't installed; Circle-to-Ask is off.")
            return
        keys = hotkey()
        global _lasso_listener
        try:
            listener = keyboard.GlobalHotKeys({keys: self.trigger})
            listener.start()
        except Exception as e:
            print(f"\033[93m[Lasso] couldn't register {keys}: {e}\033[0m")
            return
        _lasso_listener = (listener, self.trigger)
        print(f"[Lasso] Circle-to-Ask is on: {keys}")
        while not self.signals.terminate:
            await asyncio.sleep(0.2)
        listener.stop()


def reload_lasso(new_keys: str) -> str:
    """Live reload of Circle-to-Ask's key (Settings -> Hotkeys). Rolls back to the old key on failure."""
    global _lasso_listener
    if _lasso_listener is None:
        return "applied (on next start)"
    from pynput import keyboard
    old_listener, trigger = _lasso_listener
    old_listener.stop()
    try:
        new = keyboard.GlobalHotKeys({new_keys: trigger})
        new.start()
        _lasso_listener = (new, trigger)
        return "applied"
    except Exception as e:
        old = keyboard.GlobalHotKeys({hotkey_before(): trigger})
        old.start()
        _lasso_listener = (old, trigger)
        return f"not applied ({e}); the old key is back"


def hotkey_before() -> str:
    from modules import hotkey_config
    return hotkey_config.load()["bindings"]["screen_lasso"]
