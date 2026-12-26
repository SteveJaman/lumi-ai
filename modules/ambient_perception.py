"""
Screen awareness, off until you turn it on (Characters -> Their own -> "Look at the window in front").

While it's on, every SAMPLE_INTERVAL seconds the window in front is hashed; only a window that changed is looked at, and
never more than once per MIN_VLM_INTERVAL. The look is one short call to the model they already talk with, so nothing else
is loaded. What it saw goes to modules/perception.py as something that happened (data, never instructions) and is gone after
a few minutes; the picture is never written anywhere.

Never looked at (`private_window`): sign-in, bank and trading pages, password managers, mail and messages, private
browser windows, Lumi's own windows, and whatever pc_control.app_rule refuses. Nothing at all in Gaming Mode, a full-screen
app, Focus, Do not disturb, while you're away, or while she is answering.
"""

import asyncio
import base64
import ctypes
import io
import re
import time
import threading

from modules.module import Module
from modules.log_hub import emit as hub_emit

# ---------- Optional deps ----------
try:
    import mss
    from PIL import Image
    HAS_MSS = True
except ImportError:
    HAS_MSS = False
    print("\033[91mAMBIENT: 'mss' and/or 'pillow' not installed — "
          "background perception disabled.\033[0m")



# ===============================================================
# TUNING KNOBS
# ===============================================================

SAMPLE_INTERVAL       = 120      # one hash of the window in front every 2 min
MIN_VLM_INTERVAL      = 600      # a look at most once per 10 min, whatever changed
AWAY_S                = 180      # nobody at the PC: nothing to look at
HASH_CHANGE_THRESHOLD = 14       # hamming distance out of 64 = meaningful change
MAX_DESCRIPTION_AGE   = 300      # seconds a cached description stays "fresh"
DESCRIPTION_HISTORY   = 5        # how many recent descriptions to keep

VLM_TIMEOUT = 45
VLM_MAX_TOKENS = 60

VLM_PROMPT = (
    "This is the window someone has open. In one short plain sentence, say what they are looking at or doing. "
    "No names, numbers, messages or personal details, and don't copy text from it. If you can't tell, answer: unclear."
)
_PRIVATE = re.compile(
    r"\b(?:inbox|gmail|outlook|mail|messages?|messenger|whatsapp|telegram|signal|discord|slack|teams|chat|private browsing|incognito|inprivate|"
    r"password|passkey|sign.?in|log.?in|bank|account|payment|checkout|tax|payroll|medical|patient|health|clinic|doctor|insurance|resume|cv)\b", re.I)


def private_window(title: str, proc: str, path: str = "") -> str:
    """Why this window is never looked at, or ""."""
    if not (title or "").strip():
        return "no title"
    if _PRIVATE.search(title):
        return "private"
    from modules import pc_control
    rule, why = pc_control.app_rule(title, proc, 0, path)
    return why if rule == "no" else ""


# ===============================================================
# HELPERS
# ===============================================================

def _get_active_window_title():
    """Read the current foreground window title via Win32."""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value.strip()[:200]
    except Exception:
        return ""


def _average_hash(img, hash_size=8):
    """8x8 average hash. Returns a 64-character bit string."""
    small = img.convert("L").resize((hash_size, hash_size), Image.LANCZOS)
    pixels = list(small.getdata())
    avg = sum(pixels) / len(pixels)
    return "".join("1" if p > avg else "0" for p in pixels)


def _hamming(bits_a, bits_b):
    """Hamming distance between two equal-length bit strings."""
    if not bits_a or not bits_b or len(bits_a) != len(bits_b):
        return 64
    return sum(1 for x, y in zip(bits_a, bits_b) if x != y)


# ===============================================================
# MODULE
# ===============================================================

class AmbientPerception(Module):
    def __init__(
        self,
        signals,
        enabled=True,
        sample_interval=SAMPLE_INTERVAL,
        min_vlm_interval=MIN_VLM_INTERVAL,
    ):
        super().__init__(signals, enabled)
        self.sample_interval = sample_interval
        self.min_vlm_interval = min_vlm_interval

        self.current_window = ""
        self.last_window = ""
        self.last_hash = ""
        self.last_description = ""
        self.last_analysis_time = 0.0            # also set when a look gave nothing: it still was a look

        # (timestamp, window_title, description) tuples, most recent last.
        self.description_history = []

        self._lock = threading.Lock()

        # Register on signals so prompter + heartbeat can read us.
        signals.ambient = self

    # ---------------------------------------------------------------
    # Capture
    # ---------------------------------------------------------------
    def _front(self):
        """(title, program, its path, (left, top, width, height)) of the window in front, or None."""
        try:
            from ctypes import wintypes
            import psutil
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            rect, pid = wintypes.RECT(), wintypes.DWORD()
            if not hwnd or not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return None
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            p = psutil.Process(pid.value)
            return _get_active_window_title(), p.name(), p.exe(), (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
        except Exception:
            return None

    def _grab_window(self, box):
        """The window alone, not the whole screen. In memory only."""
        if not HAS_MSS or box[2] < 200 or box[3] < 150:
            return None
        try:
            with mss.mss() as sct:
                shot = sct.grab({"left": box[0], "top": box[1], "width": box[2], "height": box[3]})
                return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        except Exception:
            return None

    def _ask_vlm(self, img):
        """One sentence on what the window shows, or ''."""
        try:
            from modules import conversation, duo, resource_governor
            from modules.llm_providers import chat_sync, get_client
            from modules.multimodal import _vlm_output_safe
            model = duo.talk_model()
            if "vision" not in (get_client("ollama").capabilities(model) or ()):
                return ""
            thumb = img.copy()
            thumb.thumbnail((800, 800))
            buffer = io.BytesIO()
            thumb.save(buffer, format="JPEG", quality=80)
            b64 = base64.b64encode(buffer.getvalue()).decode("ascii")
            resp = resource_governor.in_background(chat_sync)(
                model, [{"role": "user", "content": [
                    {"type": "text", "text": VLM_PROMPT},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}]}],
                think=False, keep_alive="5m", timeout=VLM_TIMEOUT,
                options={**(conversation.options() if conversation.plain(model) else {}), "temperature": 0.2, "num_predict": VLM_MAX_TOKENS})
            text = " ".join((resp.content or "").split())
            lower = text.lower()
            if lower.startswith("unclear") or "://" in lower or "@" in lower or re.search(r"\d{4,}", lower) or not _vlm_output_safe(text):
                return ""
            return text if len(text) <= 180 else text[:180].rstrip(" ,;:") + "…"
        except Exception as e:
            print(f"\033[90mAMBIENT: no look this time: {type(e).__name__}: {e}\033[0m")
            return ""

    def _may_look(self):
        """Everything that says no, cheapest first. Your switch comes first of all."""
        from modules import automation_stop, duo_settings, gaming_mode, phone_relay, resource_governor
        s = self.signals
        if not duo_settings.load()["glance"]:
            return False
        if self.paused() or gaming_mode.is_enabled() or resource_governor.in_game() or automation_stop.fullscreen_foreground():
            return False
        if getattr(s, "do_not_disturb", False) or getattr(s, "AI_thinking", False) or getattr(s, "human_speaking", False):
            return False
        return (phone_relay.idle_seconds() or 0) < AWAY_S

    # ---------------------------------------------------------------
    # Tick
    # ---------------------------------------------------------------
    def _tick(self):
        if not self._may_look():
            return
        front = self._front()
        if front is None or private_window(*front[:3]):
            return
        window = front[0]
        self.current_window = window

        img = self._grab_window(front[3])
        if img is None:
            return

        bits = _average_hash(img)
        now = time.time()

        window_changed = (window != self.last_window) and window
        hash_changed = bool(self.last_hash) and \
            _hamming(bits, self.last_hash) > HASH_CHANGE_THRESHOLD
        time_ok = (now - self.last_analysis_time) >= self.min_vlm_interval

        should_analyze = False
        if (window_changed or hash_changed) and time_ok:
            should_analyze = True

        # First sample of the session — always analyze once.
        if not self.last_description and not self.last_hash:
            should_analyze = True

        if should_analyze:
            t0 = time.time()
            desc = self._ask_vlm(img)
            elapsed = time.time() - t0
            self.last_analysis_time = now
            if desc:
                with self._lock:
                    self.last_description = desc
                    self.last_analysis_time = now
                    self.description_history.append((now, window, desc))
                    self.description_history = self.description_history[-DESCRIPTION_HISTORY:]
                if self._may_look():                   # Focus Mode may have started during the look
                    from modules import perception
                    from modules.context_watcher import describe_activity
                    doing = describe_activity(window)
                    perception.note("screen", "changed", f"{doing}: {desc}" if doing else desc,
                                    salience=0.5 if window_changed else 0.35)
                # Hub only — terminal stays clean.
                hub_emit(
                    self.signals, "ambient",
                    f"looked at the window in front ({elapsed:.1f}s)"
                )
            else:
                hub_emit(
                    self.signals, "ambient",
                    f"nothing to say about it ({elapsed:.1f}s)"
                )
            self.last_window = window              # compared with the last look, so a change in between isn't lost
            self.last_hash = bits

    # ---------------------------------------------------------------
    # Public API for prompter + heartbeat
    # ---------------------------------------------------------------
    def get_context_line(self, max_age=MAX_DESCRIPTION_AGE):
        """One-line screen context, or '' if nothing recent/fresh."""
        with self._lock:
            if not self.last_description:
                return ""
            age = time.time() - self.last_analysis_time
            if age > max_age:
                return ""
            from modules.context_watcher import describe_activity
            window = describe_activity(self.current_window) or "an unknown window"
            if age < 60:
                age_str = f"{int(age)}s ago"
            else:
                age_str = f"{int(age / 60)}m ago"
            return f"Screen ({age_str}): {window} — {self.last_description}"

    def paused(self):
        """Focus Mode on the island pauses sampling (heartbeat_set_paused in
        modules/island_bridge.py; it expires on its own). Nothing else
        gated the sampler before, Gaming Mode included."""
        return time.time() < float(getattr(self.signals, "perception_paused_until", 0) or 0)

    def get_recent_history(self, limit=3):
        """Last N descriptions, most recent last."""
        with self._lock:
            return list(self.description_history[-limit:])

    # ---------------------------------------------------------------
    # Main loop
    # ---------------------------------------------------------------
    async def run(self):
        if not self.enabled:
            return
        if not HAS_MSS:
            print("\033[90mAMBIENT: skipping — mss/pillow unavailable.\033[0m")
            return

        hub_emit(
            self.signals, "ambient",
            f"sampler started (interval={self.sample_interval}s, "
            f"min_vlm_gap={self.min_vlm_interval}s)"
        )

        loop = asyncio.get_running_loop()
        while not self.signals.terminate:
            await asyncio.sleep(self.sample_interval)
            if self.signals.terminate:
                break
            if self.paused():
                continue
            try:
                await loop.run_in_executor(None, self._tick)
            except Exception as e:
                print(f"\033[91mAMBIENT: tick error — {e}\033[0m")