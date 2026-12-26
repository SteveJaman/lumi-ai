"""
Screen awareness, off until you turn it on (Characters -> Their own -> "Look at the window in front").

While it's on, every SAMPLE_INTERVAL seconds the window in front is hashed; only a window that changed is looked at, and
never more than once per MIN_VLM_INTERVAL. The look is one short call to the model they already talk with, so nothing else
is loaded. What it saw goes to modules/perception.py as something that happened (data, never instructions) and is gone after
a few minutes, or at once when you turn this off or a window she may not see is in front; the picture is never written anywhere.

Only what's on the list is looked at (`private_window`): games, media players, art and music tools, and in a browser the
entertainment sites in _SITE. Everything else (mail, chat, documents, editors, terminals, any other page) is left alone, and
so is a listed one whose title sounds private. The picture is the window's own (PrintWindow), never what lies over it.
Chrome doesn't say in its title that a window is incognito: there a listed site is all that can be checked.
Nothing at all in Gaming Mode, a full-screen app, Focus, Do not disturb, while you're away, or while she is answering.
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
    from PIL import Image
    HAS_MSS = True                # an older name: Pillow is all it needs now
except ImportError:
    HAS_MSS = False
    print("\033[91mAMBIENT: 'pillow' not installed — "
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
# Never, whatever the app or site is.
_PRIVATE = re.compile(                                    # between anything but letters: "divorce_hearing.mp4", "taxes2026"
    r"(?<![^\W\d_])(?:inbox|\w*mails?|e-mails?|outlook|messages?|messenger|whatsapp|telegram|chats?|dms?|whispers?|incognito|in-?private|private|"
    r"passwords?|passkeys?|passcode|credentials?|secrets?|tokens?|api keys?|sign(?:ing)?[- ]?(?:in|up)|log(?:ging)?[- ]?(?:in|on)|verif\w+|2fa|"
    r"bank\w*|accounts?|payments?|billing|bills?|checkout|cart|orders?|purchases?|wallets?|cards?|invoices?|subscriptions?|loans?|mortgage|credit|"
    r"tax(?:es)?|payroll|salary|w-?2|1099|irs|medical|patients?|health\w*|clinics?|doctors?|hospital|mychart|test results|diagnos\w+|"
    r"prescriptions?|pharmacy|therap\w+|insurance|legal|lawyers?|attorneys?|court|lawsuits?|contracts?|visa|passport|"
    r"(?<!\d)hr|jobs?|careers?|resum[eé]s?|cv|offer letter|settings|"
    r"hiv|aids|std|sti|chemo\w*|herpes|chlamydia|gonorrh\w+|syphilis|ocd|cancer|tumou?rs?|carcinoma|melanoma|leuk\w+|biops\w+|\w+(?:oscopy|ectomy|itis)|surger\w+|surgical|diseases?|syndrome|"
    r"symptoms?|disorders?|infections?|diabet\w+|autis\w+|adhd|bipolar|ptsd|schizo\w+|dementia|psychiatr\w+|psycholog\w+|depress\w+|anxiety|"
    r"panic attacks?|anorexi\w+|bulimi\w+|suicid\w*|self[- ]?harm\w*|kill (?:myself|yourself)|overdos\w+|addict\w*|rehab|alcoholi\w+|drugs?|"
    r"abus\w*|violen\w+|rap(?:e|ed|ist)|assault\w*|harass\w*|stalk\w+|traffick\w+|grooming|"
    r"sex\w*|porn\w*|nsfw|nudes?|nudity|naked|erotic\w*|fetish\w*|hentai|onlyfans|gay|lesbians?|bisexual\w*|transgender\w*|transition\w*|queer|lgbt\w*|"
    r"coming out|pregnan\w+|abortions?|miscarriage|fertility|infertility|contracepti\w+|birth control|menopause|erectile|"
    r"divorc\w*|custody|hearings?|alimony|restraining order|police|arrest\w*|crim(?:e|es|inal|inals)|probation|prison|jail|immigra\w+|asylum|deport\w*|"
    r"evict\w*|debts?|gambling|funerals?|grief|griev\w+)(?![^\W\d_])", re.I)

_PLAYERS = {"vlc.exe", "mpv.exe", "mpvnet.exe", "mpc-hc.exe", "mpc-hc64.exe", "mpc-be.exe", "mpc-be64.exe", "wmplayer.exe", "spotify.exe",
            "musicbee.exe", "foobar2000.exe", "aimp.exe", "itunes.exe", "applemusic.exe", "tidal.exe", "plex.exe"}
_STUDIO = {"blender.exe", "krita.exe", "clipstudiopaint.exe", "aseprite.exe", "sai2.exe", "medibangpaintpro.exe",
           "fl64.exe", "reaper.exe", "audacity.exe", "musescore4.exe"}
# Tools that live in game folders too: by program or folder name. They show, record or edit something else than a game.
_NOT_A_GAME = re.compile(
    r"launcher|client|desktop|overlay|browser|web|chat|^obs|sharex|ovr|losslessscaling|lossless scaling|borderless|wallpaper|^ui32|godot|"
    r"unity|unreal|gamemaker|rpg ?maker|^rpg(?:mv|mz)|construct|editor|displayfusion|fences|rainmeter|bigscreen|vrmonitor|vrserver|steamvr|"
    r"streamlabs|vmix|xsplit|bandicam|fraps|mirillis|^action|record|capture|screen|clip|soundpad|voicemod|playnite|translat|"
    r"notepad|office|pdf|remote|parsec|moonlight|sunshine", re.I)
_MINECRAFT = re.compile(r"^Minecraft\*?(?:\s+\d|$)")

# A page's own name is the last part of its title, before the browser's.
_BROWSER_NAME = re.compile(r"(?:mozilla )?firefox|(?:google )?chrome|microsoft edge|brave|opera(?: gx)?|vivaldi|zen browser|librewolf|waterfox", re.I)
_EDGE_PROFILE = re.compile(r"personal|work|profile \d+", re.I)
_SITE = re.compile(
    r"youtube(?: music)?|twitch|holodex|spotify|netflix|hulu|disney\+|bilibili|niconico|"
    r"soundcloud|bandcamp|imdb|myanimelist(?:\.net)?|anilist|(?:.* on |welcome to )?steam|(?:watch on )?crunchyroll", re.I)


def _site(title: str) -> bool:
    """A browser window on one of the sites in _SITE. The name has to stand where a page puts its own: "netflix - Google Search" isn't."""
    from modules.context_watcher import _SEPARATORS
    parts = [p.strip() for p in _SEPARATORS.split(title.replace("\u200b", "")) if p.strip()]
    if len(parts) < 2 or not _BROWSER_NAME.fullmatch(parts[-1]):
        return False
    edge = parts.pop().lower() == "microsoft edge"
    if edge and len(parts) > 1 and _EDGE_PROFILE.fullmatch(parts[-1]):
        parts.pop()
    return bool(_SITE.fullmatch(re.sub(r" and \d+ more pages?$", "", parts[-1])))


def private_window(title: str, proc: str, path: str = "") -> str:
    """Why this window is never looked at, or "" for one on the list. When in doubt, it isn't."""
    from modules import pc_control
    title, p = (title or "").strip(), (proc or "").lower()
    if not title:
        return "no title"
    if _PRIVATE.search(title):
        return "private"
    rule, why = pc_control.app_rule(title, proc)         # without the path: its "no" to games is about playing them
    if rule == "no":
        return why
    if p in pc_control._BROWSERS:
        return "" if _site(title) else "not a site on the list"
    if p in _PLAYERS or p in _STUDIO or (p in ("javaw.exe", "minecraft.windows.exe") and _MINECRAFT.search(title)):
        return ""
    folder = pc_control._GAME_FOLDERS.search(path or "")
    if folder and p not in pc_control._STORES | pc_control._CHAT_APPS | pc_control._CONSOLES \
            and not _NOT_A_GAME.search(p) and not _NOT_A_GAME.search(re.split(r"[\\/]", path[folder.end():])[0]):
        return ""
    return "not an app on the list"


def _lumis_own(title: str, proc: str) -> bool:
    """Her page or the Island: not looked at, but talking to her is no reason to forget what she just saw."""
    from modules import pc_control
    p = (proc or "").lower()
    return p in ("lumi-island.exe", "lumi island.exe") or (p in pc_control._BROWSERS and bool(pc_control._LUMI_RE.search(title or ""))
                                                           and not _PRIVATE.search(title))


# ===============================================================
# HELPERS
# ===============================================================

def _window_title(user32, hwnd):
    """The whole title: what tells a private window apart stands at its end."""
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value.strip()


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
    # What she saw, each with its time. Read through the properties below, which let nothing out that is too old or
    # from before you turned this off.
    _window = _seen = (0.0, "")
    _history = ()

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

        self.last_window = ""
        self.last_hash = ""
        self.last_analysis_time = 0.0            # also set when a look gave nothing: it still was a look

        self._lock = threading.Lock()

        # Register on signals so prompter + heartbeat can read us.
        signals.ambient = self

    # ---------------------------------------------------------------
    # What she saw
    # ---------------------------------------------------------------
    def _on(self):
        from modules import duo_settings
        if duo_settings.load()["glance"]:
            return True
        self._forget()
        return False

    def _forget(self):
        from modules import perception
        perception.FIELD.drop("screen", "changed")
        self._window = self._seen = (0.0, "")
        self._history = ()
        self.last_window = ""                    # coming back to it later counts as a change

    def _fresh(self, at):
        return 0 <= time.time() - at <= MAX_DESCRIPTION_AGE

    @property
    def current_window(self):
        at, title = self._window
        return title if title and self._fresh(at) and self._on() else ""

    @current_window.setter
    def current_window(self, title):
        self._window = (time.time(), title)

    @property
    def last_description(self):
        at, text = self._seen
        return text if text and self._fresh(at) and self._on() else ""

    @last_description.setter
    def last_description(self, text):
        self._seen = (time.time(), text)

    @property
    def description_history(self):
        """(timestamp, window_title, description) tuples, most recent last."""
        got = [x for x in self._history if self._fresh(x[0])]
        return got if got and self._on() else []

    # ---------------------------------------------------------------
    # Capture
    # ---------------------------------------------------------------
    def _front(self):
        """(title, program, its path, window handle) of the window in front, or None."""
        try:
            from ctypes import wintypes
            import psutil
            user32 = ctypes.WinDLL("user32")              # our own copy: the types set here stay here
            user32.GetForegroundWindow.restype = wintypes.HWND
            user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
            user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            hwnd, pid = user32.GetForegroundWindow(), wintypes.DWORD()
            if not hwnd:
                return None
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            p = psutil.Process(pid.value)
            return _window_title(user32, hwnd), p.name(), p.exe(), hwnd
        except Exception:
            return None

    def _grab_window(self, front):
        """The window's own picture, in memory only, or None: also when another window or page came to the front meanwhile."""
        if not HAS_MSS or self._front() != front:
            return None
        try:
            from modules.multimodal import _print_window
            img = _print_window(front[3])
        except Exception:
            return None
        if img is None or img.width < 200 or img.height < 150 or self._front() != front:
            return None
        return img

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
        if not self._on() or not self._may_look():
            return
        front = self._front()
        if front is None or private_window(*front[:3]):
            if front is None or not _lumis_own(*front[:2]):
                self._forget()
            return
        window = front[0]
        self.current_window = window

        img = self._grab_window(front)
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
            if desc and self._on():
                with self._lock:
                    self.last_description = desc
                    self._history = (*self._history, (now, window, desc))[-DESCRIPTION_HISTORY:]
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
            text, history = self.last_description, self.description_history
            age = time.time() - self._seen[0]
            if not text or age > max_age:
                return ""
            from modules.context_watcher import describe_activity
            window = describe_activity(history[-1][1] if history else self.current_window) or "an unknown window"
            if age < 60:
                age_str = f"{int(age)}s ago"
            else:
                age_str = f"{int(age / 60)}m ago"
            return f"Screen ({age_str}): {window} — {text}"

    def paused(self):
        """Focus Mode on the island pauses sampling (heartbeat_set_paused in
        modules/island_bridge.py; it expires on its own). Nothing else
        gated the sampler before, Gaming Mode included."""
        return time.time() < float(getattr(self.signals, "perception_paused_until", 0) or 0)

    def get_recent_history(self, limit=3):
        """Last N descriptions, most recent last."""
        with self._lock:
            return self.description_history[-limit:]

    # ---------------------------------------------------------------
    # Main loop
    # ---------------------------------------------------------------
    async def run(self):
        if not self.enabled:
            return
        if not HAS_MSS:
            print("\033[90mAMBIENT: skipping — pillow unavailable.\033[0m")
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