from modules.module import Module
import time
import os
import threading
import warnings

# Suppress noisy Hugging Face & PyTorch warnings before importing libraries
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning)

try:
    import keyboard          # desktop extra; the mute hotkey is off without it
except ImportError:
    keyboard = None
from modules import speech_workers
AudioToTextRecorder = speech_workers.recorder_class()
import constants
from modules.log_hub import emit as hub_emit
from modules.backchannel import Backchannel
from modules.speculative import SpeculativeTurn
from modules import duplex
from modules import turn_log
from modules import voice_cleanup
from modules import wake_word

# A partial transcript is "stable" (speculative turn) once it has
# SPECULATIVE_MIN_WORDS words and the last re-decode changed at most this many.
STABLE_MAX_WORD_DELTA = 1
BACKLOG_CHUNKS = 600            # 19 s of sound may wait while the processor is busy; the library threw your words away after 3
STOP_CHECK_CHUNKS = 8           # mic chunks (32 ms) between looks for a stop word under her voice


# The model for your finished sentence (LUMI_STT_MODEL); live partials and stop words stay tiny.en.
# Measured on synthetic voices, CPU, 2-5 s of speech: tiny.en ~0.4 s, 2.7% of words wrong over clean, noisy, quiet and
# fast speech; base.en ~0.8 s, 0.4%; small ~1.9 s, much better with a strong accent or a far, quiet voice.
STT_MODELS = ("tiny.en", "base.en", "small.en", "small")
DEFAULT_STT_MODEL = "tiny.en"
BETTER_STT_MODEL = "base.en"


def _have_model(name: str) -> bool:
    """Is this Whisper model on the PC already? Never downloads."""
    try:
        from huggingface_hub import try_to_load_from_cache
        return isinstance(try_to_load_from_cache(f"Systran/faster-whisper-{name}", "model.bin"), str)
    except Exception:                                   # noqa: BLE001 - then the small one
        return False


def final_model() -> str:
    """LUMI_STT_MODEL if it's on the list (the only place it's read). Not set: base.en when it's here already, else tiny.en."""
    wanted = os.environ.get("LUMI_STT_MODEL", "").strip().lower()
    if not wanted:
        return BETTER_STT_MODEL if _have_model(BETTER_STT_MODEL) else DEFAULT_STT_MODEL
    if wanted not in STT_MODELS:
        print(f"\033[93mMic Input: LUMI_STT_MODEL={wanted!r} isn't one of {', '.join(STT_MODELS)}; "
              f"using {DEFAULT_STT_MODEL}.\033[0m")
        return DEFAULT_STT_MODEL
    return wanted


EARLY_S, QUIET_END_S = 0.2, 0.5


def early_transcript_s() -> float:
    """Your sentence is written out this long after you go quiet, while she's still waiting to see whether you're done
    (talk on, and it's thrown away and done again). LUMI_EARLY_TRANSCRIPT=0: only once the wait is over."""
    return 0 if os.environ.get("LUMI_EARLY_TRANSCRIPT", "1") == "0" else EARLY_S


class _QuietEnd:
    """The way to the speech model, with a little silence after every clip: one that stops right behind the last word
    came back with that word twice ("a little? little?")."""

    def __init__(self, pipe):
        self._pipe = pipe

    def send(self, message):
        import numpy as np
        audio, language = message
        self._pipe.send((np.concatenate([audio, np.zeros(int(16000 * QUIET_END_S), np.float32)]), language))

    def __getattr__(self, name):
        return getattr(self._pipe, name)


def mic_device(devices=None):
    """The mic to listen on: LUMI_MIC_DEVICE (its number, or part of its name), else None: the system's default mic."""
    wanted = os.environ.get("LUMI_MIC_DEVICE", "").strip()
    if not wanted:
        return None
    if wanted.isdigit():
        return int(wanted)
    if devices is None:
        try:
            import pyaudio
            audio = pyaudio.PyAudio()
            try:
                devices = [audio.get_device_info_by_index(i) for i in range(audio.get_device_count())]
            finally:
                audio.terminate()
        except Exception:
            return None
    return next((d["index"] for d in devices if d.get("maxInputChannels") and wanted.lower() in d["name"].lower()), None)


def duplex_rms(data):
    """RMS of a 16-bit mono mic chunk (a sample of it: this runs per chunk)."""
    import array as _array
    n = len(data) // 2
    if n == 0:
        return 0.0
    samples = _array.array("h")
    samples.frombytes(data[:n * 2])
    picked = samples[::max(1, n // 256)]
    return (sum(v * v for v in picked) / len(picked)) ** 0.5


class MicInput(Module):
    def __init__(self, signals, enabled=True):
        super().__init__(signals, enabled)
        self.recorder = None
        self.is_listening = True
        self.prompt_injection.text = ""
        signals.mic_input = self        # call mode (modules/call_mode.py) opens, mutes and restores the mic through this

        # --- Hotkey debounce state ---
        self._toggle_lock = threading.Lock()
        self._last_toggle_time = 0.0
        self._toggle_cooldown = 0.4  # seconds

        # --- Barge-in debounce state ---
        self._last_interrupt_time = 0.0
        self._interrupt_cooldown = 1.0  # don't re-trigger for 1s after an interrupt

        # --- Shutdown watchdog ---
        # RealtimeSTT's text() call blocks indefinitely. Without a way to
        # unblock it, the process gets killed mid-read at shutdown and its
        # worker threads raise BrokenPipeError on the way out. The watchdog
        # watches signals.terminate and calls recorder.shutdown() to unblock.
        self._watchdog_thread = None

        # --- Backchannels and speculative turns ---
        # Both ride this recorder's callbacks: no second mic stream.
        self.backchannel = Backchannel(signals)
        self.speculative = SpeculativeTurn(signals)
        self._recording = False
        self._last_partial = ""
        self._stable_sent = ""

        # --- Full-duplex turn taking (modules/duplex.py) ---
        self.barge = duplex.BargeIn()
        self.echo = duplex.EchoGuard()
        self.canceller = duplex.EchoCanceller()     # finds "wait" under her voice
        self._stop_check = threading.Event()
        # Split speech: finals that belong to one turn (duplex.TurnHold).
        self.turns = duplex.TurnHold()
        self._final_kind = ""          # "continue": the last final finished your previous thought
        # Wake word gate (modules/wake_word.py): inert unless LUMI_WAKE_WORD=1.
        self.wake = wake_word.attach(signals)

    def _wants_partials(self):
        return bool(getattr(constants, "BACKCHANNEL_ENABLED", True)
                    or getattr(constants, "SPECULATIVE_TURN_ENABLED", False)
                    or getattr(constants, "SMART_TURN_ENABLED", False)
                    or getattr(constants, "BARGE_IN_CONFIRM_MS", 0) > 0)

    def _wake_gate(self):
        """The wake word gate while LUMI_WAKE_WORD=1, else None (and everything below is the old behaviour)."""
        if not wake_word.enabled():
            return None
        if getattr(self.signals, "call_active", False):    # in a call (modules/call_mode.py) the mic is open: no wake word
            return None
        gate = self.__dict__.get("wake")
        if gate is None:
            gate = self.wake = wake_word.attach(self.signals)
        return gate

    def _unarmed_speech(self, text):
        """Wake word on, not armed, and this transcript doesn't start with the wake phrase:
        it will be dropped, so it must not cut her off either."""
        if not self._wake_blocks():
            return False
        try:
            return wake_word.match_phrase(text) is None
        except Exception:
            return True

    def _wake_blocks(self):
        """Not armed: this speech is dropped, so it starts no draft, backchannel or barge-in."""
        gate = self._wake_gate()
        return bool(gate is not None and gate.blocking())

    def _wake_chunk(self, gate, data):
        """Feed the wake word engine one mic chunk. While she plays, a hit counts only if the
        mic is louder than her echo (duplex.EchoGuard); it arms and never interrupts her."""
        try:
            speaking = bool(getattr(self.signals, 'AI_speaking', False))
            user_voice = True
            if speaking:
                echo = getattr(self, "echo", None)
                tts = getattr(self.signals, 'tts_instance', None)
                if echo is not None:
                    user_voice = echo.is_user_voice(duplex_rms(data), self._her_level(),
                                                    getattr(tts, "playback_level", None))
            gate.on_audio(data, user_voice=user_voice, speaking=speaking)
        except Exception as e:
            hub_emit(self.signals, "mic", f"wake word chunk failed: {e}", level="warn")

    def _her_level(self):
        tts = getattr(self.signals, 'tts_instance', None)
        level = getattr(tts, "playback_level", None)
        return level.current() if level is not None else 0.0

    def _hearing(self):
        """Listening, and not paused because you're in her Discord voice channel
        (PC + Discord mode: Discord already hears you, so the PC mic would double you)."""
        if not self.is_listening:
            return False
        from modules import voice_hotkey
        if voice_hotkey.push_to_talk_only() and not voice_hotkey.ptt_open(self.signals):
            return False                # push-to-talk: only while Ctrl+Alt+P is held (docs/voice-hotkey-mode.md)
        if getattr(self.signals, "call_muted", False):
            return False                # muted in a call: nothing is heard or delivered
        from modules import audio_route
        paused = audio_route.pc_mic_paused(self.signals)
        if paused != getattr(self, "_paused_for_discord", False):
            self._paused_for_discord = paused
            print("\033[90mMIC: paused, you're in Lumi's Discord voice channel\033[0m" if paused
                  else "\033[90mMIC: back on (you left Lumi's voice channel)\033[0m")
        return not paused

    def _on_chunk(self, data):
        """Every mic chunk (RealtimeSTT on_recorded_chunk). Runs in the
        recorder's worker, so it stays cheap."""
        if not self._hearing():
            return
        try:
            from modules import voice_session
            voice_session.get_session().set_mic_level(duplex_rms(data))
        except Exception:
            pass
        gate = self._wake_gate()
        if gate is not None:
            self._wake_chunk(gate, data)
        barge = getattr(self, "barge", None)
        echo = getattr(self, "echo", None)
        if gate is not None and gate.blocking():
            barge = None        # not armed: background talk never cuts her off (wake word)
        if barge is not None and echo is not None:
            try:
                rms = duplex_rms(data)
                play = self._her_level()
                echo.note_mic(rms)
                # Learn how loud her echo is while nobody talks over her.
                echo.observe(rms, play, user_active=barge.pending)
                self._look_for_stop(data)
                tts = getattr(self.signals, 'tts_instance', None)
                ref = getattr(tts, "playback_level", None)          # her playback reference
                if self._recording and barge.on_chunk(echo.is_user_voice(rms, play, ref),
                                                      len(data) / 2 / 16000 * 1000):
                    turn_log.log("barge_confirm", self.signals, by="voice", voiced_ms=barge.voiced_ms)
                    self._fire_barge_in("you kept talking")
            except Exception:
                pass
        if not self._recording:
            return
        try:
            self.backchannel.on_chunk(data)
        except Exception:
            pass

    def _look_for_stop(self, data):
        """While she plays through speakers: have the last moments checked for a "wait" she drowned out."""
        after = self.__dict__.get("_stop_sound")
        if after and self._recording and len(after) < 1000:         # stopped: keep the rest of what you say
            import numpy as np
            after.append(np.frombuffer(data, np.int16).astype(np.float32))
        canceller = self.__dict__.get("canceller")
        if (canceller is None or not duplex.echo_cancel_on() or getattr(constants, "BARGE_IN_CONFIRM_MS", 0) <= 0):
            return
        canceller.note_mic(data)
        self._since_check = getattr(self, "_since_check", 0) + 1
        if self._since_check < STOP_CHECK_CHUNKS or not self._her_level() or self.echo.silent():
            return
        self._since_check = 0
        if self.__dict__.get("_stop_thread") is None:
            self._stop_thread = threading.Thread(target=self._stop_listener, daemon=True, name="MicInputStopWord")
            self._stop_thread.start()
        self._stop_check.set()

    def _stop_listener(self):
        while not getattr(self.signals, 'terminate', False):
            if not self._stop_check.wait(1.0):
                continue
            self._stop_check.clear()
            try:
                self._check_for_stop()
            except Exception as e:
                hub_emit(self.signals, "mic", f"stop word check failed: {e}", level="warn")

    def _check_for_stop(self):
        """Stop her if a stop word is left in the mic once her own voice is taken out. True if it was."""
        level = getattr(getattr(self.signals, 'tts_instance', None), "playback_level", None)
        if level is None or not getattr(self.signals, 'AI_speaking', False):
            return False
        yours = self.canceller.your_voice(level)
        text = self._quick_words(yours) if yours is not None else ""
        if (not duplex.says_stop(text, self._recent_spoken()) or not getattr(self.signals, 'AI_speaking', False)
                or not self._hearing() or self._wake_blocks()):
            return False
        turn_log.log("barge_confirm", self.signals, by="stop_word", text=text)
        self.barge.confirm()
        if self._recording:
            self._stop_sound = [yours]      # your turn starts here: the recording itself is mostly her
        self._fire_barge_in(f"heard under her voice: {text[:40]}")
        return True

    def _words_from_stop(self):
        """After a stop word under her voice: what you said from that word on, without her. "" otherwise."""
        sound, self._stop_sound = self.__dict__.get("_stop_sound"), None
        if not sound:
            return ""
        import numpy as np
        return duplex.from_stop_word(self._quick_words(np.concatenate(sound)))

    def _quick_words(self, sound):
        """The recorder's own small model on a second of sound."""
        model = getattr(self.recorder, "realtime_model_type", None)
        if not hasattr(model, "transcribe"):
            return ""
        segments, _ = model.transcribe(sound / 32768.0, language="en", beam_size=1, temperature=0.0,
                                       condition_on_previous_text=False, without_timestamps=True)
        return " ".join(s.text.strip() for s in segments)

    def _on_partial_update(self, text):
        """Every realtime transcript update: the end-of-turn silence for what
        you've said so far, and whether a pending barge-in is real words or
        just a backchannel."""
        text = (text or "").strip()
        if self._wake_blocks():
            return
        if getattr(constants, "SMART_TURN_ENABLED", False) and self.recorder is not None:
            self.recorder.post_speech_silence_duration = duplex.end_of_turn_silence(text)
        barge = getattr(self, "barge", None)
        echo = getattr(self, "echo", None)
        recent = self._recent_spoken() if barge is not None and barge.pending and not (echo and echo.silent()) else []
        if getattr(self, "_recording", False) and not (recent and duplex.only_her(text, recent)):
            self.signals.human_speaking = True           # words, and not hers coming back through the mic
        if barge is not None and barge.on_partial(duplex.without_her(text, recent) if recent else text,
                                                  bool(recent) and duplex.only_her(text, recent)):
            turn_log.log("barge_confirm", self.signals, by="partial", voiced_ms=barge.voiced_ms, text=text)
            self._fire_barge_in(f"heard: {text[:40]}")

    def _on_recording_stop(self):
        self._recording = False
        self.signals.human_speaking = False
        try:
            from modules import voice_session
            voice_session.get_session().note_user_speaking(False)
        except Exception:
            pass
        self._turnhold().end(self._clock())
        turn_log.log("utterance_end", self.signals)
        from modules import latency_probe, runtime_state
        latency_probe.speech_end()
        runtime_state.stage("transcribing")
        self.backchannel.on_utterance_end()

    def _on_partial(self, text):
        """Stabilized realtime transcript: the backchannel's venting check,
        and a stable_partial for the speculative turn."""
        text = (text or "").strip()
        if self._wake_blocks():
            return          # not armed: no backchannel, no speculative draft from background talk
        self.backchannel.on_partial(text)
        self._on_partial_update(text)
        words = text.split()
        prev = self._last_partial.split()
        self._last_partial = text
        if len(words) < getattr(constants, "SPECULATIVE_MIN_WORDS", 6):
            return
        common = sum(1 for a, b in zip(prev, words) if a.lower() == b.lower())
        delta = max(len(prev), len(words)) - common
        if delta <= STABLE_MAX_WORD_DELTA and text != self._stable_sent:
            self._stable_sent = text
            self._emit_stable_partial(text)

    def _emit_stable_partial(self, text):
        hub_emit(self.signals, "mic", f"stable_partial: {len(text.split())} words")
        try:
            self.speculative.on_stable_partial(voice_cleanup.clean(text))     # as the final will be
        except Exception as e:
            hub_emit(self.signals, "mic", f"speculative turn failed: {e}", level="warn")

    def _register_mute_hotkey(self) -> bool:
        """The \\ mute toggle, where this device has global hotkeys (lumi_platform)."""
        import lumi_platform
        if keyboard is None or not lumi_platform.feature_available("global_hotkeys"):
            reason = (lumi_platform.unavailable_reason("global_hotkeys")
                      or 'Global hotkeys: install the desktop extra (pip install -e ".[desktop]")')
            print(f"\033[90mMic mute hotkey off. {reason}; mute from the web app instead.\033[0m")
            return False
        try:
            from modules import hotkey_config
            key = hotkey_config.load()["bindings"]["mic_toggle"]
            self._mic_hotkey = keyboard.add_hotkey(self._listener_key(key), self.toggle_mic)
            self._mic_key = key
            return True
        except Exception as e:
            print(f"\033[93mWarning: Could not register global hotkey: {e}\033[0m")
            return False

    @staticmethod
    def _listener_key(key: str) -> str:
        """Saved keys are written "<ctrl>+<alt>+k"; the keyboard module wants "ctrl+alt+k"."""
        return key.replace("<", "").replace(">", "")

    def reload_mute_key(self, new_key: str) -> str:
        """Live reload of the mic toggle key. Keeps the old key when the new one won't register."""
        if keyboard is None:
            return "not applied (no keyboard hooks)"
        old_key = getattr(self, "_mic_key", None)
        old_handle = getattr(self, "_mic_hotkey", None)
        try:
            if old_handle is not None:
                keyboard.remove_hotkey(old_handle)
            self._mic_hotkey = keyboard.add_hotkey(self._listener_key(new_key), self.toggle_mic)
            self._mic_key = new_key
            return "applied"
        except Exception as e:
            try:
                if old_key:
                    self._mic_hotkey = keyboard.add_hotkey(self._listener_key(old_key), self.toggle_mic)
            except Exception:
                pass
            return f"not applied ({e}); the old key is back"

    def toggle_mic(self):
        """Toggles the microphone listening state when '\\' is pressed (debounced)."""
        now = time.time()
        with self._toggle_lock:
            if now - self._last_toggle_time < self._toggle_cooldown:
                return
            self._last_toggle_time = now
        self.set_listening(not self.is_listening)
        from modules import audio_mixer
        audio_mixer.changed(self.signals)               # the web mic button follows the hotkey

    def set_listening(self, on):
        """The one switch behind the mic hotkey and the web mic button."""
        self.is_listening = bool(on)
        self.signals.mic_muted = not self.is_listening      # read by the screen lasso's follow-up
        state = "unmuted" if self.is_listening else "muted"
        hub_emit(self.signals, "mic", f"Microphone {state}")

    def _on_vad_start(self):
        """Fires when RealtimeSTT's VAD starts a recording, before any
        transcription. If she's talking (or writing a reply), this arms the
        barge-in: it's confirmed by what you say next (modules/duplex.py), so
        a "yeah" or "mm-hm" doesn't stop her. BARGE_IN_CONFIRM_MS = 0 stops
        her right here, like before."""
        if not self._hearing():
            return
        try:
            from modules import voice_session
            voice_session.get_session().note_user_speaking(True)
        except Exception:
            pass
        gate = self._wake_gate()
        if gate is not None:
            if gate.blocking():
                return      # not armed: not a turn, and never a barge-in
            gate.note_speech()
        self._recording = True
        # "You're talking": her face listens, and nobody starts a line, a sound or a game remark over you. While she
        # talks it may be her own voice in the mic, so then it takes words that aren't hers (_on_partial_update).
        self.signals.human_speaking = not getattr(self.signals, "AI_speaking", False)
        from modules import runtime_state
        runtime_state.begin("voice")
        runtime_state.stage("listening")
        self._last_partial = self._stable_sent = ""
        self._stop_sound = None
        continuing = self._turnhold().start(self._clock())
        self._talk_from = time.monotonic()
        turn_log.log("utterance_start", self.signals, continuing=continuing,
                     speaking=bool(getattr(self.signals, 'AI_speaking', False)),
                     generating=bool(getattr(self.signals, 'AI_thinking', False)))
        try:
            from modules import duo
            duo.user_activity()             # Duo: no new line from them while you talk
        except Exception:
            pass
        from modules import get_ready
        get_ready.nudge(self.signals)       # her model reads the conversation while you say your sentence
        channel = getattr(self, "backchannel", None)
        if channel is not None:
            channel.on_utterance_start()
        if getattr(constants, "SMART_TURN_ENABLED", False) and getattr(self, "recorder", None) is not None:
            self.recorder.post_speech_silence_duration = duplex.end_of_turn_silence("")

        speaking = getattr(self.signals, 'AI_speaking', False)
        # Also while she's writing a reply (before any audio): the same
        # interrupt cancels the generation (speech_epoch), drops speech queued
        # from it, and records that she was cut off (interrupt_pending).
        generating = getattr(self.signals, 'AI_thinking', False)
        if not speaking and not generating:
            return  # she's not talking, nothing to interrupt

        barge = getattr(self, "barge", None)
        if barge is not None and getattr(constants, "BARGE_IN_CONFIRM_MS", 0) > 0:
            # Within the continuation window it's the rest of your thought:
            # only "wait" / "stop" / "hold on" / "actually" stop her.
            barge.arm("speaking" if speaking else "generating", continuation=continuing)
            turn_log.log("barge_arm", self.signals, mode=barge.mode, continuation=continuing)
            return
        if not continuing:
            self._fire_barge_in("you started talking")

    def _fire_barge_in(self, why=""):
        """Stop her: playback, queued speech and the reply being written."""
        from modules import mood_engine
        mood_engine.record("barge_in")
        now = time.time()
        try:
            from modules import voice_session
            voice_session.get_session().note_interrupt()
        except Exception:
            pass
        if now - self._last_interrupt_time < self._interrupt_cooldown:
            turn_log.log("barge_fire", self.signals, why=why, suppressed="cooldown")
            return
        self._last_interrupt_time = now
        if self.__dict__.get("canceller") is not None:
            self.canceller.clear()          # the same "wait" mustn't stop her next line too
        turn_log.log("barge_fire", self.signals, why=why)
        speaking = getattr(self.signals, 'AI_speaking', False)
        tts = getattr(self.signals, 'tts_instance', None)
        if tts:
            from modules import latency_probe
            if speaking or not getattr(self.signals, 'AI_thinking', False):
                print(f"\n\033[93m[Mic Input] Interrupting — {why or 'you started talking'}\033[0m")
                tts.interrupt(source="mic")
                latency_probe.interrupted(self.__dict__.get("_talk_from") or time.monotonic())
            else:
                tts.interrupt(source="mic, during generation")
                print("\033[93m[Mic Input] barge-in during generation: cancelled\033[0m")

    def _recent_spoken(self):
        return list(getattr(getattr(self.signals, 'tts_instance', None), "recent_spoken", []) or [])

    def _your_words(self, text):
        """You talked over her and the mic heard both (speakers, no headphones): only your part. The
        transcript stays as it is when it doesn't start with her words or what's left is too little to be you."""
        try:
            said = self._words_from_stop()
        except Exception:
            said = ""
        if said:
            return said
        barge = getattr(self, "barge", None)
        echo = getattr(self, "echo", None)
        if barge is None or not barge.pending or (echo is not None and echo.silent()):
            return text
        recent = self._recent_spoken()
        rest = duplex.without_her(text, recent)
        n = len(rest.split())
        yours = (n >= 2 or duplex.has_interrupt_word(rest)) if barge.confirmed else (
            n >= 3 and barge.voiced_ms >= 300 or n <= 2 and duplex.has_strong_interrupt(rest))
        if barge.confirmed and n == 1 and duplex.new_word(rest, recent) and text[:-len(rest)].rstrip()[-1:] in tuple(".!?…"):             # "...in the rain. Why?"
            yours = True
        if rest == text or not yours:
            return text
        turn_log.log("her_part_removed", self.signals, text=rest)
        return rest

    def _screen_transcript(self, text):
        """Before a transcript becomes a message: her own echo is dropped,
        and so is a backchannel ("yeah") said over her, which she talks
        through. Returns True if the transcript should be dropped."""
        tts = getattr(self.signals, 'tts_instance', None)
        recent = list(getattr(tts, "recent_spoken", []) or [])
        barge = getattr(self, "barge", None)
        self._final_kind = ""
        try:
            from modules import call_mode
            if duplex.is_echo(text, recent):                      # first: her own voice can't hang up
                turn_log.log("final", self.signals, text=text, outcome="echo")
                print(f"\033[90m[Mic Input] ignored her own voice: {text[:60]}\033[0m")
                hub_emit(self.signals, "mic", f"echo dropped: {len(text.split())} words")
                return True
            if call_mode.hang_up_phrase(text, self.signals):      # in a call, "hang up" ends it
                turn_log.log("final", self.signals, text=text, outcome="hang_up")
                return True
            outcome = barge.resolve_final(text) if barge is not None else None
            turn_log.log("final", self.signals, text=text, outcome=outcome or "turn",
                         pending=bool(barge is not None and barge.pending),
                         speaking=bool(getattr(self.signals, 'AI_speaking', False)),
                         generating=bool(getattr(self.signals, 'AI_thinking', False)))
            if outcome == "drop":
                print(f"\033[90m[Mic Input] '{text}' while she talks: she keeps going\033[0m")
                hub_emit(self.signals, "mic", f"user backchannel, not a turn: {len(text.split())} words")
                return True
            if outcome == "interrupt" and not self._unarmed_speech(text):
                self._fire_barge_in("you said something")
            elif outcome == "continue":
                self._final_kind = "continue"
            return False
        finally:
            if barge is not None:
                barge.reset()

    # Split-speech state, made on first use (tests build MicInput without __init__).
    _clock = staticmethod(time.monotonic)
    _final_kind = ""

    def _turnhold(self):
        t = self.__dict__.get("turns")
        if t is None:
            t = self.turns = duplex.TurnHold()
        return t

    def _postlock(self):
        lock = self.__dict__.get("_post_lock")
        if lock is None:
            lock = self._post_lock = threading.Lock()
        return lock

    def _deliver(self, text):
        """A final transcript becomes your turn, unless it's part of one.
        The rest of a thought (said within the continuation window) makes her
        finish her sentence and yield, then joins the turn. A turn that trails
        off is held, with no message and so no model call, until the hold ends
        (_release_held); speech in the meantime joins it."""
        if getattr(self.signals, "call_muted", False) or getattr(self.signals, "mic_muted", False) is True:
            return False                # muted mid-sentence: the final that lands afterwards isn't sent
        from modules import voice_handoff
        if voice_handoff.agent_running() and voice_handoff.is_stop_phrase(text):
            # "stop" during agent work: cancel it now, before the turn waits behind it (docs/voice-hotkey-mode.md)
            voice_handoff.request_cancel("you said stop")
            self._final_kind = ""
            return False
        now = self._clock()
        kind, self._final_kind = self._final_kind, ""
        merged = self._turnhold().final(text, now)
        if kind == "continue":
            tts = getattr(self.signals, "tts_instance", None)
            yielded = bool(tts is not None and hasattr(tts, "yield_turn")
                           and tts.yield_turn("you're still talking"))
            turn_log.log("continuation", self.signals, yielded=yielded, text=text)
        if duplex.hold_reply_s() > 0 and duplex.trails_off(merged):
            self._turnhold().hold(merged, now)
            turn_log.log("hold", self.signals, seconds=duplex.hold_reply_s(), text=merged)
            return False
        self._post_turn(merged)
        return True

    def _post_turn(self, text):
        """Send your turn to the chat: the prompter's model call starts from this."""
        with self._postlock():
            said = voice_cleanup.clean(text)            # for the chat; a command is taken word for word
            # Speculative turn: accept or reject the run started
            # from the partial (no-op unless the flag is on).
            self.speculative.on_final(said)
            hook = getattr(self.signals, "instant_hook", None)
            if hook is not None:
                try:
                    taken = bool(hook(text))
                except Exception:
                    taken = False
                if taken:               # a clear command: run now, never queued behind her reply
                    self.signals.add_message("user", text, from_host=True, voice=True)
                    turn_log.log("turn_posted", self.signals, text=text, instant=True)
                    return
            while getattr(self.signals, 'AI_thinking', False) and not getattr(self.signals, 'terminate', False):
                time.sleep(0.1)
            # The local mic is the host: spoken Minecraft
            # orders go through the same gate as typed ones.
            self.signals.add_message("user", said, from_host=True, voice=True)
            self.signals.new_message = True
            turn_log.log("turn_posted", self.signals, text=said)

    def _release_held(self, now=None):
        """Post a held turn once its hold is over and you're quiet. True if posted."""
        text = self._turnhold().due(self._clock() if now is None else now)
        if not text:
            return False
        turn_log.log("hold_released", self.signals, text=text)
        self._post_turn(text)
        return True

    def _hold_watcher(self):
        while not getattr(self.signals, 'terminate', False):
            try:
                gate = self._wake_gate()
                if gate is not None:
                    gate.publish()          # the arm window runs out on the clock
                self._release_held()
            except Exception as e:
                print(f"\033[91m[Mic Input] held turn failed: {e}\033[0m")
            time.sleep(0.05)

    def _hand_to_capture(self, text):
        """A one-shot listener (signals.voice_capture, e.g. the screen lasso's spoken
        follow-up) takes the next thing you say instead of the chat. True if it took it."""
        grab = getattr(self.signals, "voice_capture", None)
        if not callable(grab):
            return False
        self.signals.voice_capture = None
        try:
            if grab(text) is False:             # not for it (the PC control bar): it keeps listening, this goes on as chat
                if self.signals.voice_capture is None:
                    self.signals.voice_capture = grab
                return False
        except Exception as e:
            print(f"\033[91m[Mic Input] voice capture failed: {e}\033[0m")
        return True

    def _shutdown_watchdog(self):
        """Watches signals.terminate and shuts down the recorder to unblock
        the blocking recorder.text() call. Without this, the main loop can't
        exit cleanly and the process gets killed mid-read, causing
        BrokenPipeError from RealtimeSTT's worker threads."""
        while not getattr(self.signals, 'terminate', False):
            time.sleep(0.2)

        # Terminate was set — unblock the recorder so text() returns.
        if self.recorder:
            try:
                self.recorder.shutdown()
            except Exception:
                pass

    def init_event_loop(self):
        """Background thread loop that listens to the microphone continuously."""
        if not self.enabled:
            return

        print("\033[90mMic Input: Initializing local Whisper speech-to-text recorder...\033[0m")

        try:
            from modules import stt_names
            self.recorder = AudioToTextRecorder(
                model=final_model(),
                language="en",
                initial_prompt=stt_names.initial_prompt(),   # "Lumi, Lux, ..." heard as names
                spinner=False,
                device="cpu",
                compute_type="int8",
                allowed_latency_limit=BACKLOG_CHUNKS,
                input_device_index=mic_device(),
                # Smart end of turn (SMART_TURN_ENABLED) changes this per utterance.
                post_speech_silence_duration=(duplex.end_of_turn_silence("")
                                              if getattr(constants, "SMART_TURN_ENABLED", False) else 2.2),
                min_length_of_recording=1.0,
                early_transcription_on_silence=early_transcript_s(),
                # Speech actually starting a recording. (on_vad_detect_start
                # fires when the recorder starts *waiting* for speech, right
                # after the last transcription, which cut her off late.)
                on_recording_start=self._on_vad_start,
                on_recording_stop=self._on_recording_stop,
                # Backchannels watch the same audio (no second stream).
                on_recorded_chunk=self._on_chunk,
                # Partial transcripts (RealtimeSTT's rolling re-decode) for
                # the venting check and the speculative turn.
                **({"enable_realtime_transcription": True,
                    "realtime_model_type": "tiny.en",
                    "on_realtime_transcription_stabilized": self._on_partial,
                    "on_realtime_transcription_update": self._on_partial_update}
                   if self._wants_partials() else {}),
            )
            self.recorder.parent_transcription_pipe = _QuietEnd(self.recorder.parent_transcription_pipe)
            self.backchannel.expect_partials = self._wants_partials()
            if getattr(constants, "BACKCHANNEL_ENABLED", True):
                self.backchannel.warm_up_async()
            # The terminal already announces mic status in the startup
            # banner (main.py). Route the detailed line to the hub so it
            # doesn't land between the "Anthony:" prompt and your input.
            hub_emit(self.signals, "mic",
                     "Microphone active — press \\ to toggle mute/unmute")
            
            self.signals.mic_ready = True

        except Exception as e:
            self.signals.mic_ready = False
            self.signals.mic_detail = "it couldn't start"
            print(f"\033[91mMic Input Error: Failed to initialize microphone: {e}\033[0m")
            return

        # Start the shutdown watchdog thread. It will call recorder.shutdown()
        # the moment signals.terminate flips, which unblocks text() below.
        self._watchdog_thread = threading.Thread(
            target=self._shutdown_watchdog,
            daemon=True,
            name="MicInputShutdownWatchdog",
        )
        self._watchdog_thread.start()
        threading.Thread(target=self._hold_watcher, daemon=True, name="MicInputHeldTurn").start()

        self._register_mute_hotkey()

        # Main listening loop
        try:
            while not getattr(self.signals, 'terminate', False):
                try:
                    if not self._hearing():
                        time.sleep(0.2)
                        continue

                    # text() blocks until speech is transcribed OR the
                    # recorder is shut down by the watchdog. If shutdown
                    # happened, it raises — we catch that below.
                    spoken_text = self.recorder.text()
                    from modules import latency_probe
                    latency_probe.mark("stt_done")

                    if not self._hearing():
                        continue

                    if spoken_text and spoken_text.strip():
                        cleaned_text = self._your_words(spoken_text.strip())
                        if self._screen_transcript(cleaned_text):
                            continue
                        if self._hand_to_capture(cleaned_text):
                            print(f"\n\033[90m[Mic Input] follow-up question: {cleaned_text}\033[0m")
                            continue
                        gate = self._wake_gate()
                        if gate is not None:
                            tts_i = getattr(self.signals, 'tts_instance', None)
                            ok, body, who = gate.admit(
                                cleaned_text, speaking=bool(getattr(self.signals, 'AI_speaking', False)),
                                recent=list(getattr(tts_i, "recent_spoken", []) or []))
                            if not ok:
                                hub_emit(self.signals, "mic", "wake word: " + (
                                    "armed, waiting for your request" if who else "not armed, speech dropped"))
                                from modules import runtime_state
                                runtime_state.finish("cancelled", "wake word not heard")
                                continue
                            cleaned_text = wake_word.route_text(wake_word.resolve_persona(who), body)
                        print(f"\nAnthony (Voice): {cleaned_text}")

                        # --- INSTANT STOP INTERCEPTOR ---
                        lowered_speech = cleaned_text.lower()
                        stop_phrases = ["stop", "shut up", "halt", "quiet", "enough"]

                        # Check if the user said just "stop" or requested an immediate halt
                        if any(phrase == lowered_speech or lowered_speech.startswith(phrase + " ") for phrase in stop_phrases):
                            print("\n\033[93m[Mic Input] Intercepted stop command — halting Lumi\033[0m")

                            # 1. Kill active TTS audio immediately
                            tts = getattr(self.signals, 'tts_instance', None)
                            if tts:
                                tts.stop()

                            # 2. Clear any pending LLM thoughts or generation flags
                            self.signals.AI_thinking = False
                            self.signals.AI_speaking = False

                            # 3. Force a quick "Ok" response straight to TTS without hitting the LLM
                            print("\n\033[1m\033[95mLumi Voidwright:\033[0m Ok")
                            if tts and hasattr(tts, 'fetch_audio'):
                                # Push a quick pre-fetched "Ok" or emotional acknowledgement
                                ok_audio = tts.fetch_audio("[sigh] Ok.")
                                if ok_audio:
                                    tts.audio_queue.put(("[sigh] Ok.", ok_audio))

                            # Save the exchange to history cleanly
                            self.signals.add_message("user", cleaned_text)
                            self.signals.add_message("assistant", "[sigh] Ok.")
                            continue
                        # --------------------------------

                        self._deliver(cleaned_text)
                    else:
                        from modules import runtime_state
                        runtime_state.finish("cancelled", "no speech recognised")

                except Exception as e:
                    # If terminate is set, the watchdog shut the recorder down.
                    # That's the clean-exit path — break without printing.
                    if getattr(self.signals, 'terminate', False):
                        break
                    print(f"\033[91mMic Input Loop Error: {e}\033[0m")
                    time.sleep(1)
        finally:
            # Ensure the recorder is shut down no matter how we exit.
            if self.recorder:
                try:
                    self.recorder.shutdown()
                except Exception:
                    pass

    def run(self):
        pass