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
# Push-to-talk: hold Ctrl+Alt+P. With LUMI_PUSH_TO_TALK=1 her PC mic hears you only while it's held
# (plus a short grace after release), so the video's own sound through speakers isn't taken as you.
PTT_RELEASE_GRACE_S = 1.5


# What the running listener was started with (Settings -> Hotkeys); None until it runs.
_ptt_on: Optional[bool] = None


def push_to_talk_only() -> bool:
    """The PC mic is heard only while the push-to-talk keys are held: the switch in Settings -> Hotkeys
    once the keys are listening, else LUMI_PUSH_TO_TALK. Off by default."""
    if _ptt_on is not None:
        return _ptt_on
    return os.environ.get("LUMI_PUSH_TO_TALK", "0").strip().lower() in ("1", "on", "true", "yes")


def ptt_press(signals=None) -> None:
    if signals is not None and not getattr(signals, "ptt_held", False):
        signals.ptt_held = True
        print("\033[90m[PTT] talking\033[0m")


def ptt_release(signals=None, now: Optional[float] = None) -> None:
    if signals is None or not getattr(signals, "ptt_held", False):
        return
    signals.ptt_held = False
    signals.ptt_until = (time.monotonic() if now is None else now) + PTT_RELEASE_GRACE_S
    print("\033[90m[PTT] released\033[0m")


def ptt_open(signals=None, now: Optional[float] = None) -> bool:
    """True while the push-to-talk keys are held, or within the grace after release."""
    if signals is None:
        return False
    if getattr(signals, "ptt_held", False):
        return True
    now = time.monotonic() if now is None else now
    return now < getattr(signals, "ptt_until", 0.0)


def mute_and_stop(signals=None) -> str:
    """Cut her off mid-sentence (same as you talking over her) and toggle the mic."""
    from modules import automation_stop
    stopped = automation_stop.halt("Ctrl+Alt+M", signals)     # cancels a run, stops speech (Phase 1 kill switch)
    tts = getattr(signals, "tts_instance", None)
    if not stopped and tts is not None and hasattr(tts, "interrupt"):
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

    def __init__(self, signals=None, bindings=None):
        self.signals = signals
        self._listener = None
        self._hotkeys = []
        self._bindings = bindings

    def _ptt_keys(self) -> frozenset:
        from modules import hotkey_config
        return pynput_keys((self._bindings or hotkey_config.load())["bindings"]["push_to_talk"])

    @staticmethod
    def combos(signals=None, bindings=None):
        """[(key set, action)] from the hotkey config (pynput objects; built only when pynput is there).
        Push-to-talk is left out when it is turned off in Settings -> Hotkeys."""
        from pynput.keyboard import HotKey
        from modules import hotkey_config
        b = bindings or hotkey_config.load()
        eff = b["bindings"]
        table = [
            ("mute_and_stop", lambda: mute_and_stop(signals)),
            ("swap_persona", lambda: swap_persona(signals)),
            ("push_to_talk", lambda: ptt_press(signals)),
        ]
        specs = []
        for action, fn in table:
            if action == "push_to_talk" and not b["enabled"].get("push_to_talk", push_to_talk_only()):
                continue
            specs.append((pynput_keys(eff[action]), fn))
        return specs, HotKey

    def stop_listener(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    def start(self) -> bool:
        try:
            from pynput import keyboard
        except ImportError:
            return False
        try:
            specs, HotKey = self.combos(self.signals, self._bindings)
            ptt_keys = self._ptt_keys()
            self._hotkeys = [HotKey(keys, action) for keys, action in specs]

            from modules import automation_stop
            esc = automation_stop.EscWatch()

            def on_press(key):
                ck = self._listener.canonical(key)
                for hk in self._hotkeys:
                    hk.press(ck)
                # double Esc halts automation while it runs (docs/voice-hotkey-mode.md)
                # `key`, not `ck`: canonical() turns Esc into a raw key code, which never equals Key.esc
                if key == keyboard.Key.esc and not automation_stop.her_esc() and esc.press() \
                        and automation_stop.automation_active(self.signals):
                    automation_stop.halt("double Esc", self.signals)

            def on_release(key):
                ck = self._listener.canonical(key)
                for hk in self._hotkeys:
                    hk.release(ck)
                # letting go of any of its keys ends a push-to-talk hold
                if ck in ptt_keys:
                    ptt_release(self.signals)

            self._listener = keyboard.Listener(on_press=on_press, on_release=on_release)
            self._listener.daemon = True
            self._listener.start()
        except Exception as e:
            print(f"\033[93m[Hotkey] couldn't register Ctrl+Alt keys: {e}\033[0m")
            self._listener = None
            return False
        from modules import hotkey_config
        b = self._bindings or hotkey_config.load()
        show = lambda a: hotkey_config.pretty(b["bindings"][a])
        global _ptt_on
        ptt_on = _ptt_on = bool(b["enabled"].get("push_to_talk", push_to_talk_only()))
        print(f"[Hotkey] {show('mute_and_stop')} stops her and toggles the mic; {show('swap_persona')} swaps Lux "
              f"on/off" + (f"; hold {show('push_to_talk')} to talk" if ptt_on else "; push to talk is off") + ".")
        return True

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None


_hotkey: Optional[VoiceHotkey] = None
_ctrl_alt: Optional[CtrlAltHotkeys] = None
_signals_ref = None


def pynput_keys(combo: str) -> frozenset:
    """'<ctrl>+<alt>+m' -> pynput key set, in the canonical form the listener reports. Named keys
    (F1-F12, Space, Esc) arrive canonicalised as raw key codes (F8 is <119>), not Key.f8, so they
    are passed through the same canonical() here or they would never match."""
    from pynput import keyboard
    from pynput.keyboard import Key, KeyCode
    canon = keyboard.Listener().canonical       # never started: only its key mapping is used
    mods = {"ctrl": Key.ctrl, "alt": Key.alt, "shift": Key.shift}
    parts = [p.strip("<>") for p in combo.split("+")]
    keys = [mods[p] for p in parts[:-1]]
    key = parts[-1]
    if key.startswith("f") and key[1:].isdigit():
        keys.append(canon(getattr(Key, key)))
    elif key == "space":
        keys.append(canon(Key.space))
    elif key == "esc":
        keys.append(canon(Key.esc))
    else:
        keys.append(KeyCode.from_char(key))
    return frozenset(keys)


def reload_ctrl_alt() -> str:
    """Live reload of the Ctrl+Alt keys from Settings -> Hotkeys. Builds the new listener first; if
    that fails, the previous working listener is restarted and the error is returned."""
    global _ctrl_alt
    from modules import hotkey_config
    new_bindings = hotkey_config.load()
    old = _ctrl_alt
    try:
        candidate = CtrlAltHotkeys(_signals_ref, bindings=new_bindings)
        candidate.combos(_signals_ref, new_bindings)          # validates the keys build
    except Exception as e:
        return f"not applied (keys didn't build: {e})"
    if old is not None:
        old.stop_listener()
    if candidate.start():
        _ctrl_alt = candidate
        return "applied"
    # roll back to the previous working set
    if old is not None:
        if old.start():
            _ctrl_alt = old
    return "not applied (the new keys didn't register; the old ones are back)"


def install(signals=None) -> Optional[VoiceHotkey]:
    """Start the listener at boot if it's switched on. Safe to call more than once."""
    global _hotkey
    if _hotkey is not None:
        return _hotkey
    if not enabled():
        return None
    _hotkey = VoiceHotkey(lambda: toggle_voice(signals))
    global _ctrl_alt
    global _signals_ref
    _signals_ref = signals
    _ctrl_alt = CtrlAltHotkeys(signals)
    _ctrl_alt.start()
    return _hotkey if _hotkey.start() else None
