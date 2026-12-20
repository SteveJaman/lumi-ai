"""
Left Alt + Right Alt together: start or end a voice conversation with Lumi (docs/voice-hotkey-mode.md).

ChordDetector is pure logic (testable without a keyboard): both Alt keys must go down within
CHORD_WINDOW_S of each other, with no other key pressed while they are held. It fires once per
press and re-arms only after both Alt keys are up, so holding them, or auto-repeat, never fires
it twice. Alt+Tab, Alt+Shift+C and any other combo never fire it, because another key is involved.

VoiceHotkey feeds real key events from pynput into the detector and calls on_chord on the
listener thread. The action itself is toggle_voice(): start a call, or end the call that is running.

Switch: LUMI_VOICE_HOTKEY=0 turns it off (tests run with it off). LUMI_CALL_MODE=0 also turns it off.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Callable, Optional

CHORD_WINDOW_S = 0.15      # the two Alt keys must go down within this many seconds of each other
LEFT_ALT, RIGHT_ALT = "alt_l", "alt_r"


def enabled() -> bool:
    """On by default on the desktop; LUMI_VOICE_HOTKEY=0 turns it off; so does LUMI_CALL_MODE=0."""
    from modules import call_mode
    if os.environ.get("LUMI_VOICE_HOTKEY", "1").strip().lower() in ("0", "off", "false", "no"):
        return False
    return call_mode.enabled()


class ChordDetector:
    """Feed key events in order; returns True on the event that completes the chord."""

    def __init__(self, window_s: float = CHORD_WINDOW_S, clock: Callable[[], float] = time.monotonic):
        self.window_s = window_s
        self._clock = clock
        self._down: dict = {}          # alt key -> time it went down
        self._armed = True             # false until both Alt keys are up again after a chord
        self._dirty = False            # another key was pressed while Alt was held

    def press(self, key: str, now: Optional[float] = None) -> bool:
        now = self._clock() if now is None else now
        if key not in (LEFT_ALT, RIGHT_ALT):
            # Any other key while Alt is held makes it an Alt combo, not our chord.
            if self._down:
                self._dirty = True
            return False
        if key in self._down:          # auto-repeat of a key already held
            return False
        self._down[key] = now
        if len(self._down) == 1:
            self._dirty = False        # a fresh Alt press starts a new candidate
            return False
        # both Alt keys are down now
        times = list(self._down.values())
        close = abs(times[0] - times[1]) <= self.window_s
        if self._armed and close and not self._dirty:
            self._armed = False
            return True
        return False

    def release(self, key: str, now: Optional[float] = None) -> None:
        self._down.pop(key, None)
        if not self._down:
            self._armed = True         # both up: the next chord may fire
            self._dirty = False


class VoiceHotkey:
    """Global listener. on_chord runs on the listener thread; keep it quick."""

    def __init__(self, on_chord: Callable[[], None], detector: Optional[ChordDetector] = None):
        self.on_chord = on_chord
        self.detector = detector or ChordDetector()
        self._listener = None
        self._lock = threading.Lock()

    # pynput calls these with its key objects; map them to our names
    @staticmethod
    def _name(key) -> str:
        n = getattr(key, "name", None) or str(key)
        if n in ("alt_l", "alt_r"):
            return n
        if n in ("alt", "alt_gr"):
            return "alt_r" if n == "alt_gr" else "alt_l"
        return "other"

    def handle_press(self, key) -> None:
        if self.detector.press(self._name(key)):
            self._fire()

    def handle_release(self, key) -> None:
        self.detector.release(self._name(key))

    def _fire(self) -> None:
        try:
            self.on_chord()
        except Exception as e:
            print(f"\033[91m[Voice hotkey] action failed: {e}\033[0m")

    def start(self) -> bool:
        with self._lock:
            if self._listener is not None:
                return True
            try:
                from pynput import keyboard
            except ImportError:
                print("[Voice hotkey] pynput isn't installed; Left+Right Alt is off.")
                return False
            try:
                self._listener = keyboard.Listener(on_press=self.handle_press, on_release=self.handle_release)
                self._listener.daemon = True
                self._listener.start()
            except Exception as e:
                print(f"\033[93m[Voice hotkey] couldn't listen for Alt keys: {e}\033[0m")
                self._listener = None
                return False
            print("[Voice hotkey] Left + Right Alt starts and ends voice mode.")
            return True

    def stop(self) -> None:
        with self._lock:
            if self._listener is not None:
                self._listener.stop()
                self._listener = None


def toggle_voice(signals=None) -> str:
    """The chord's action. While agent work runs it cancels that work; otherwise it starts or ends the call."""
    from modules import call_mode, voice_handoff
    if voice_handoff.agent_running():
        voice_handoff.request_cancel("the Alt keys")
        return "cancelled"
    session = call_mode.session()
    if session.state == "active":
        session.end("hang_up")
        return "ended"
    session.start(by="hotkey", source="hotkey")
    return "started"


# ---------- Ctrl+Alt keys (docs/voice-hotkey-mode.md) ----------
# Ctrl+Alt+M: stop her right now and toggle the mic. Ctrl+Alt+S: switch Lux on or off (the Lumi /
# Lux swap). Both reuse what the web app already does; no new model or tool.
MUTE_KEYS = "<ctrl>+<alt>+m"
SWAP_KEYS = "<ctrl>+<alt>+s"


def mute_and_stop(signals=None) -> str:
    """Cut her off mid-sentence (same as you talking over her) and toggle the mic."""
    tts = getattr(signals, "tts_instance", None)
    stopped = False
    if tts is not None and hasattr(tts, "interrupt"):
        try:
            stopped = bool(tts.interrupt(source="hotkey"))
        except Exception as e:
            print(f"\033[91m[Hotkey] stop failed: {e}\033[0m")
    mic = getattr(signals, "mic_input", None)
    if mic is not None and hasattr(mic, "toggle_mic"):
        mic.toggle_mic()
    return "stopped" if stopped else "mic toggled"


def swap_persona(signals=None) -> str:
    """Ctrl+Alt+S: Lux on or off. Lumi's own chat is the default; Lux takes the chat when this is on."""
    from modules import shadow
    shadow.set_active(not shadow.active())
    return "lux on" if shadow.active() else "lux off"


class CtrlAltHotkeys:
    """Ctrl+Alt+letter keys on their own listener thread. Built from explicit pynput HotKey objects:
    the string form ("<ctrl>+<alt>+s", GlobalHotKeys) did not fire on Windows in a live test, because
    the letter arrives without its character while Ctrl is held. Keys are matched after canonicalising,
    as pynput's own listener does."""

    def __init__(self, signals=None):
        self.signals = signals
        self._listener = None
        self._hotkeys = []

    @staticmethod
    def combos(signals=None):
        """[(key set, action)] for the Ctrl+Alt keys (pynput objects; built only when pynput is there)."""
        from pynput.keyboard import HotKey, Key, KeyCode
        return [
            (frozenset([Key.ctrl, Key.alt, KeyCode.from_char("m")]), lambda: mute_and_stop(signals)),
            (frozenset([Key.ctrl, Key.alt, KeyCode.from_char("s")]), lambda: swap_persona(signals)),
        ], HotKey

    def start(self) -> bool:
        try:
            from pynput import keyboard
        except ImportError:
            return False
        try:
            specs, HotKey = self.combos(self.signals)
            self._hotkeys = [HotKey(keys, action) for keys, action in specs]

            def on_press(key):
                for hk in self._hotkeys:
                    hk.press(self._listener.canonical(key))

            def on_release(key):
                for hk in self._hotkeys:
                    hk.release(self._listener.canonical(key))

            self._listener = keyboard.Listener(on_press=on_press, on_release=on_release)
            self._listener.daemon = True
            self._listener.start()
        except Exception as e:
            print(f"\033[93m[Hotkey] couldn't register Ctrl+Alt keys: {e}\033[0m")
            self._listener = None
            return False
        print("[Hotkey] Ctrl+Alt+M stops her and toggles the mic; Ctrl+Alt+S swaps Lux on/off.")
        return True

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None


_hotkey: Optional[VoiceHotkey] = None
_ctrl_alt: Optional[CtrlAltHotkeys] = None


def install(signals=None) -> Optional[VoiceHotkey]:
    """Start the listener at boot if it's switched on. Safe to call more than once."""
    global _hotkey
    if _hotkey is not None:
        return _hotkey
    if not enabled():
        return None
    _hotkey = VoiceHotkey(lambda: toggle_voice(signals))
    global _ctrl_alt
    _ctrl_alt = CtrlAltHotkeys(signals)
    _ctrl_alt.start()
    return _hotkey if _hotkey.start() else None
