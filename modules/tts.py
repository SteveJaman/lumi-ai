import os
import re
import time
import queue
import io
import wave
import requests
import threading
import array  # fallback RMS computation when numpy is absent
from dotenv import load_dotenv

from collections import deque

import constants
from modules.subtitles import SubtitleWriter
from modules import audio_mixer
from modules import overlays
from modules.speech_filter import strip_slurs
from modules.duplex import PlaybackLevel
from modules import voices
from modules import heard
from modules import latency_probe
from modules import delivery as how_said

# Load environment variables from .env file
load_dotenv()

# One open connection for every line she speaks; a new one costs ~65 ms before the first sound (docs/performance.md).
VOICE_HTTP = requests.Session()

FISH_API_KEY = os.getenv("FISH_API_KEY")
FISH_REFERENCE_ID = os.getenv("FISH_REFERENCE_ID")

# Attempt to load routing configuration
try:
    from constants import OUTPUT_DEVICE_INDEX, AUDIO_OUTPUT_MODE, FISH_REFERENCE_IDS
except ImportError:
    OUTPUT_DEVICE_INDEX = None
    AUDIO_OUTPUT_MODE = "both"
    FISH_REFERENCE_IDS = {}

try:
    from constants import VOICE_ENGINE, LOCAL_VOICE
except ImportError:
    VOICE_ENGINE, LOCAL_VOICE = "fish", "af_heart"

# Attempt to load PyAudio for hardware output device routing support
try:
    import pyaudio
    HAS_PYAUDIO = True
except ImportError:
    HAS_PYAUDIO = False
    try:
        import simpleaudio as sa
    except ImportError:          # voice extra not installed: no local speaker output
        sa = None

# Numpy speeds up envelope computation by ~10x. Not required.
try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False


# ===============================================================
# LANGUAGE DETECTION
# ---------------------------------------------------------------
# Lightweight, character-range based. Not perfect, but for the
# handful of languages Lumi actually speaks, it's fast and reliable.
# Order matters: Japanese must come before Chinese-range checks
# because kanji shares codepoints with CJK unified ideographs.
# ===============================================================
_LANG_PATTERNS = [
    ("ja", re.compile(r"[\u3040-\u309F\u30A0-\u30FF]")),
    ("ko", re.compile(r"[\uAC00-\uD7AF]")),
    ("vi", re.compile(r"[ăâđêôơưĂÂĐÊÔƠƯ"
                      r"\u00C0-\u00FF\u0102\u0103\u0110\u0111\u0128\u0129"
                      r"\u0168\u0169\u01A0\u01A1\u01AF\u01B0\u1EA0-\u1EF9]")),
    ("es", re.compile(r"[ñÑ¿¡]")),
    ("ru", re.compile(r"[\u0400-\u04FF]")),
    ("zh", re.compile(r"[\u4E00-\u9FFF]")),
]


def _detect_language(text: str) -> str:
    """Return an ISO 639-1 code, defaulting to 'en'."""
    if not text:
        return "en"
    for code, pattern in _LANG_PATTERNS:
        if pattern.search(text):
            return code
    return "en"


class APIHandler:
    """Exposes status and control methods to main.py via tts.API"""
    def __init__(self, outer):
        self.outer = outer

    def set_TTS_status(self, status):
        self.outer.enabled = status
        if not status:
            self.outer.stop()
        self.outer.signals.sio_queue.put(('TTS_status', status))

    def abort_current(self):
        self.outer.interrupt(source="web")


# Added to history when the user cuts her off, so the next reply answers
# them instead of finishing the old thought. Hidden from the chat.
INTERRUPT_NOTE = ("[System Note: The user interrupted you mid-sentence. They are speaking "
                  "now. Listen and respond to their new input.]")


def insert_before_new_user(history, entries, keep=None):
    """Put entries before the user messages at the end of history, so a
    message that just arrived stays last and gets its turn (the prompter
    only replies when the newest entry is the user's). `keep` is a user
    entry that should stay before them: the one the turn was answering."""
    i = len(history)
    while i > 0 and history[i - 1].get("role") == "user" and history[i - 1] is not keep:
        i -= 1
    history[i:i] = entries


def _wav_duration(audio_bytes, text):
    """Seconds of audio, for pacing subtitles. Falls back to a
    speaking-rate estimate if the bytes aren't a readable WAV."""
    try:
        with wave.open(io.BytesIO(audio_bytes), 'rb') as wf:
            return wf.getnframes() / float(wf.getframerate())
    except Exception:
        return max(1.0, len(text or "") / 15.0)


def _scale_wav(audio_bytes, volume):
    """The same WAV at `volume` (0..1). 16-bit PCM only; anything else is
    returned unchanged."""
    try:
        with wave.open(io.BytesIO(audio_bytes), 'rb') as wf:
            params = wf.getparams()
            frames = wf.readframes(wf.getnframes())
        if params.sampwidth != 2:
            return audio_bytes
        if HAS_NUMPY:
            pcm = np.frombuffer(frames, dtype="<i2").astype(np.float32) * float(volume)
            frames = np.clip(pcm, -32768, 32767).astype("<i2").tobytes()
        else:
            samples = array.array('h')
            samples.frombytes(frames)
            frames = array.array('h', (max(-32768, min(32767, int(s * volume))) for s in samples)).tobytes()
        out = io.BytesIO()
        with wave.open(out, 'wb') as w:
            w.setparams(params)
            w.writeframes(frames)
        return out.getvalue()
    except Exception:
        return audio_bytes


def _pcm_rms(data):
    """RMS of 16-bit little-endian PCM bytes (0 for empty)."""
    n = len(data) // 2
    if n == 0:
        return 0.0
    if HAS_NUMPY:
        x = np.frombuffer(data[:n * 2], dtype="<i2").astype(np.float32)
        return float(np.sqrt(np.mean(x * x)))
    s = array.array('h')
    s.frombytes(data[:n * 2])
    step = max(1, n // 256)
    picked = s[::step]
    return (sum(v * v for v in picked) / len(picked)) ** 0.5


def _pcm_to_wav(pcm, rate, channels=1, width=2):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(bytes(pcm))
    return buf.getvalue()


class StreamingAudio:
    """One sentence of Fish Audio PCM arriving over HTTP. The download thread
    pump()s it into a buffer; the playback thread reads it as it grows."""

    def __init__(self, response, rate, channels=1, width=2, started=None):
        self._resp = response
        self.rate, self.channels, self.width = rate, channels, width
        self.buf = bytearray()
        self.cond = threading.Condition()
        self.done = False
        self.cancelled = False
        self.error = None
        self.started = started or time.time()       # when the line was asked for
        self.first_byte_at = None
        self.shaper = None                          # tempo and loudness for her mood (modules/delivery.py)

    def pump(self):
        try:
            for piece in self._resp.iter_content(4096):
                if self.cancelled:
                    break
                if piece:
                    with self.cond:
                        if self.first_byte_at is None:
                            self.first_byte_at = time.time()
                            latency_probe.mark("tts_first_audio")
                        self.buf.extend(piece if self.shaper is None else self.shaper.feed(piece))
                        self.cond.notify_all()
        except Exception as e:
            self.error = e
        finally:
            with self.cond:
                if self.shaper is not None and not self.cancelled:
                    self.buf.extend(self.shaper.flush())
                self.done = True
                self.cond.notify_all()
            try:
                self._resp.close()
            except Exception:
                pass

    def cancel(self):
        self.cancelled = True
        try:
            self._resp.close()
        except Exception:
            pass
        with self.cond:
            self.done = True
            self.cond.notify_all()

    def wait_for(self, nbytes, timeout=5.0):
        """Block until nbytes are buffered or the download ends."""
        deadline = time.time() + timeout
        with self.cond:
            while len(self.buf) < nbytes and not self.done:
                left = deadline - time.time()
                if left <= 0:
                    break
                self.cond.wait(left)
            return len(self.buf)

    def read(self, pos, nbytes, timeout=2.0):
        """Up to nbytes starting at pos (frame-aligned); b"" once it's all played."""
        self.wait_for(pos + nbytes, timeout)
        with self.cond:
            end = min(len(self.buf), pos + nbytes)
            frame = self.channels * self.width
            end -= (end - pos) % frame
            return bytes(self.buf[pos:end]) if end > pos else b""

    def finished_at(self, pos):
        with self.cond:
            return self.done and pos >= len(self.buf) - (len(self.buf) % (self.channels * self.width))

    def wav_bytes(self):
        with self.cond:
            return _pcm_to_wav(self.buf, self.rate, self.channels, self.width)


CUT_AFTER_S = 0.8                  # nobody is talked over before she has said something
CUT_TAIL_S = 0.45                  # talked over: she trails off for this long under her sister's first words


class _Tail:
    """The end of a line that goes on under the next one. `left` is None until it's handed over."""

    def __init__(self):
        self.left, self.fade, self.stopped, self.played = None, False, False, 0.0
        self.over = threading.Event()


def overlap_on() -> bool:
    """LUMI_OVERLAP=0: one voice at a time, as before v1.11."""
    return os.environ.get("LUMI_OVERLAP", "1") != "0"


def _faded(chunk, start, end):
    """16-bit sound going from one loudness to another (1.0 is as it was)."""
    if not HAS_NUMPY:
        return chunk if start > 0.5 else bytes(len(chunk))
    x = np.frombuffer(chunk, dtype="<i2").astype(np.float32)
    return (x * np.linspace(max(0.0, start), max(0.0, end), len(x), dtype=np.float32)).astype("<i2").tobytes()


class TTS:
    def __init__(self, signals, enabled=True, modules=None, audio_mode="both"):
        self.signals = signals
        self.enabled = enabled
        self.modules = modules if modules is not None else []
        self.audio_mode = audio_mode
        self.is_playing = False
        self._current_sa_obj = None
        self._fetching = False
        self.last_audio_end = 0.0
        # Full-duplex helpers (modules/duplex.py): how loud she is right now
        # (echo guard) and what she said lately (her own words picked up by
        # the mic aren't a user turn).
        self.playback_level = PlaybackLevel()
        self.recent_spoken = deque(maxlen=16)
        self._streams = set()
        self._tails = set()                     # lines still sounding under the one that took over
        self._streams_lock = threading.Lock()
        # Barge-in: bumped by interrupt(). Audio fetched or queued under an
        # older value is dropped, and the prompter stops a reply whose turn
        # started under one (signals.speech_epoch).
        signals.speech_epoch = getattr(signals, "speech_epoch", 0)

        # DOUBLE BUFFERING QUEUE
        self.audio_queue = queue.Queue()

        # Attach the API helper for external control calls
        self.API = APIHandler(self)

        self.signals.tts_instance = self

        obs = next((m for m in self.modules
                    if m.__class__.__name__ == "OBSControl"), None)
        self.subtitles = SubtitleWriter(obs=obs)

        if self.enabled:
            self.init_engine()

    def init_engine(self):
        """Validates API environment variables and marks TTS as ready."""
        try:
            if VOICE_ENGINE == "piper" and not FISH_API_KEY:     # Lite Mode's own voice needs no key
                self.signals.tts_ready = True
            elif not FISH_API_KEY or not voices.active_id():
                self._no_voice("no Fish Audio key yet" if not FISH_API_KEY else "no voice picked yet")
                print("\033[91mTTS Error: Missing FISH_API_KEY or "
                      "FISH_REFERENCE_ID in .env file!\033[0m")
            else:
                self.signals.tts_ready = True
                configured = [
                    code for code, ref in (FISH_REFERENCE_IDS or {}).items()
                    if ref
                ]
                if configured:
                    print(f"\033[90mTTS: Fish Audio ready "
                          f"(multi-language: {', '.join(configured)}).\033[0m")
                else:
                    print(f"\033[90mTTS: Fish Audio ready "
                          f"(single reference).\033[0m")
        except Exception as e:
            self._no_voice("it couldn't start")
            print(f"\033[91mTTS Load Error: {e}\033[0m")

    def _no_voice(self, why):
        """Say so, or the wake-up screen waits for a voice that isn't coming."""
        self.signals.tts_ready = False
        self.signals.tts_detail = why

    def _reference_for(self, text: str) -> str:
        """Pick the reference_id best matching the text's language.
        Falls back to the active voice (modules/voices.py: the web Voice page, !voice),
        read per sentence so a switch is heard on her next line."""
        override = getattr(self, "_voice_override", "")
        if override:                               # a line with its own voice (Lux)
            return override
        try:
            from modules import shadow
            if shadow.active() and shadow.voice_id():
                return shadow.voice_id()
            from modules import personas
            if personas.voice_for_active():              # one of your personas, with her own voice
                return personas.voice_for_active()
        except Exception:
            pass
        lang = _detect_language(text)
        ref = (FISH_REFERENCE_IDS or {}).get(lang)
        return ref or voices.active_id() or FISH_REFERENCE_ID

    def fetch_audio(self, message, voice=""):
        """voice: a Fish Audio voice for this clip only (overlay). WAV bytes for one sentence: from the local engine when
        VOICE_ENGINE is "local_fast" and one is installed, else Fish Audio."""
        clean_message = re.sub(r'\*.*?\*', '', message).strip()
        if not clean_message:
            return None
        if VOICE_ENGINE == "local_fast":
            audio = self._fetch_local_fast(clean_message)
            if audio:
                return audio
        if VOICE_ENGINE == "piper":                       # Lite Mode (modules/lite_mode.py)
            audio = self._fetch_piper(clean_message)
            if audio:
                return audio
            if not FISH_API_KEY:
                return None

        reference_id = voice or self._reference_for(clean_message)

        try:
            response = VOICE_HTTP.post(
                "https://api.fish.audio/v1/tts",
                headers={
                    "Authorization": f"Bearer {FISH_API_KEY}",
                    "Content-Type": "application/json",
                    "model": "s2.1-pro-free",
                },
                json={
                    "text": clean_message,
                    "reference_id": reference_id,
                    "format": "wav",
                    "prosody": {
                        "speed": 1.0,
                        "temperature": 0.7
                    }
                },
                timeout=30
            )
            response.raise_for_status()
            return response.content
        except Exception as e:
            print(f"\033[91mTTS API Download Error: {e}\033[0m")
            return None

    # ---------------------------------------------------------------
    # Streaming (TTS_STREAMING): play Fish Audio while it downloads
    # ---------------------------------------------------------------
    def _can_stream(self):
        """Stream only when it's local speakers alone: Discord voice needs
        whole clips, and Kokoro (local_fast) isn't a stream."""
        if not getattr(constants, "TTS_STREAMING", False) or not HAS_PYAUDIO:
            return False
        if VOICE_ENGINE in ("local_fast", "piper") or not FISH_API_KEY:
            return False
        if self.audio_mode not in ("local", "both"):
            return False
        vc = getattr(self.signals, "voice_context", None)
        if self.audio_mode == "both" and vc and vc.get("active"):
            return False                    # she's in a Discord voice channel
        return True

    def _open_stream(self, message):
        """Start a streamed Fish Audio request (raw 16-bit mono PCM), or None
        if it can't start (then the caller fetches a whole clip instead)."""
        clean_message = re.sub(r'\*.*?\*', '', message).strip()
        if not clean_message:
            return None
        rate = int(getattr(constants, "TTS_STREAM_SAMPLE_RATE", 44100))
        asked = time.time()
        try:
            response = VOICE_HTTP.post(
                "https://api.fish.audio/v1/tts",
                headers={
                    "Authorization": f"Bearer {FISH_API_KEY}",
                    "Content-Type": "application/json",
                    "model": "s2.1-pro-free",
                },
                json={
                    "text": clean_message,
                    "reference_id": self._reference_for(clean_message),
                    "format": "pcm",
                    "sample_rate": rate,
                    "latency": "balanced",
                    "prosody": {"speed": 1.0, "temperature": 0.7},
                },
                stream=True,
                timeout=(10, 30),
            )
            response.raise_for_status()
        except Exception as e:
            print(f"\033[93mTTS: streaming request failed ({e}); fetching the whole clip\033[0m")
            return None
        stream = StreamingAudio(response, rate, started=asked)
        tempo, db = how_said.shape_for(message, getattr(message, "speaker", "") or "lumi", self.signals)
        if (tempo, db) != (1.0, 0.0):
            stream.shaper = how_said.Shaper(rate, tempo, db)
        with self._streams_lock:
            self._streams.add(stream)
        return stream

    def _remember_spoken(self, message):
        """What she said, for the echo guard's transcript check."""
        recent = getattr(self, "recent_spoken", None)
        if recent is not None:
            recent.append((time.time(), message))

    def _note_level(self, chunk, rate=0):
        """Her output for the echo guard and the echo canceller (modules/duplex.py)."""
        try:
            self.playback_level.note(_pcm_rms(chunk))
            if rate:
                self.playback_level.note_audio(chunk, rate)
        except Exception:
            pass
        try:
            from modules import voice_session
            voice_session.get_session().set_playback_level(_pcm_rms(chunk))
        except Exception:
            pass

    def _fetch_local_fast(self, text):
        """WAV bytes from Kokoro, a local TTS model, or None. Not installed
        by default: `pip install kokoro soundfile` (the model is ~330 MB,
        fetched on first use). Without it, Fish Audio speaks and this says
        so once."""
        if getattr(self, "_local_engine", None) is None:
            try:
                from kokoro import KPipeline
                self._local_engine = KPipeline(lang_code="a")
                print("\033[90mTTS: local_fast voice engine (Kokoro) ready.\033[0m")
            except Exception as e:
                self._local_engine = False
                print(f"\033[93mTTS: VOICE_ENGINE is local_fast but no local engine is "
                      f"installed ({e.__class__.__name__}); using Fish Audio.\033[0m")
        if not self._local_engine:
            return None
        try:
            import numpy as _np
            chunks = [audio for _, _, audio in self._local_engine(text, voice=LOCAL_VOICE)]
            if not chunks:
                return None
            pcm = (_np.clip(_np.concatenate([_np.asarray(c) for c in chunks]), -1, 1) * 32767).astype("<i2")
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(24000)
                w.writeframes(pcm.tobytes())
            return buf.getvalue()
        except Exception as e:
            print(f"\033[91mTTS local_fast error: {e}; using Fish Audio\033[0m")
            return None

    def _fetch_piper(self, text):
        """WAV bytes from Piper (local, CPU; Lite Mode), or None. The voice model is the one
        lite_mode found (LUMI_PIPER_VOICE or data/voices/piper/*.onnx)."""
        if getattr(self, "_piper", None) is None:
            try:
                from piper import PiperVoice
                import constants as _c
                path = _c.LUMI_PROFILE.piper_voice
                self._piper = PiperVoice.load(path)
                print(f"\033[90mTTS: Piper voice ready ({os.path.basename(path)}).\033[0m")
            except Exception as e:
                self._piper = False
                print(f"\033[93mTTS: Piper couldn't start ({e.__class__.__name__}: {e}); "
                      f"{'using Fish Audio' if FISH_API_KEY else 'no voice'}.\033[0m")
        if not self._piper:
            return None
        try:
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                if hasattr(self._piper, "synthesize_wav"):      # piper-tts 1.3+
                    self._piper.synthesize_wav(text, w)
                else:                                           # piper-tts 1.2
                    self._piper.synthesize(text, w)
            return buf.getvalue()
        except Exception as e:
            print(f"\033[91mTTS Piper error: {e}\033[0m")
            return None

    # ---------------------------------------------------------------
    # VTS integration helpers
    # ---------------------------------------------------------------
    def _find_vts(self):
        """The VtubeStudio controller for whoever says this line (_speaking_as):
        Lux's avatar for her lines, Lumi's otherwise, and Lumi's when Lux's isn't
        running. Called once per playback turn, not per audio chunk."""
        from modules.vtubeStudio import pick
        return pick(self.modules, getattr(self, "_speaking_as", "") or "lumi")

    def _audio_to_mouth_envelope(self, audio_bytes, samples_per_chunk=1024):
        """Decode WAV bytes and return one (mouth_open, mouth_form) pair per
        playback chunk, aligned 1:1 with the device_worker chunk loop.

        mouth_open (0..1) follows loudness, scaled by the vowel; mouth_form
        (-1..1) is the vowel's lip shape, found by formant analysis
        (modules/vts_motion.analyze_visemes): E/I pull the lips wide, O/U
        round them. Without numpy, form stays 0 (volume-only lip-sync).

        If decoding fails or the format isn't 16-bit PCM, returns an empty
        list and the caller skips lip-sync for this utterance.
        """
        try:
            wf = wave.open(io.BytesIO(audio_bytes), 'rb')
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            n_frames = wf.getnframes()
            rate = wf.getframerate()
            raw = wf.readframes(n_frames)
            wf.close()

            if sampwidth != 2:
                # Only handle 16-bit PCM. Fish Audio returns 16-bit,
                # so this is a defensive branch that shouldn't fire.
                return []

            # Convert to mono float samples
            if HAS_NUMPY:
                samples = np.frombuffer(raw, dtype=np.int16)
                if n_channels == 2:
                    samples = samples.reshape(-1, 2).mean(axis=1)
                samples = samples.astype(np.float32)
            else:
                samples = array.array('h')
                samples.frombytes(raw)
                if n_channels == 2:
                    # Manual stereo → mono downmix
                    samples = array.array(
                        'f',
                        [(samples[i] + samples[i + 1]) * 0.5
                         for i in range(0, len(samples) - 1, 2)]
                    )
                else:
                    samples = array.array('f', [float(s) for s in samples])

            from modules.vts_motion import analyze_visemes
            return analyze_visemes(samples, rate, samples_per_chunk)
        except Exception as e:
            print(f"\033[90mTTS: envelope decode failed — {e}\033[0m")
            return []

    # ---------------------------------------------------------------
    # Playback
    # ---------------------------------------------------------------
    def play_audio(self, message, audio_bytes, volume=1.0, backchannel=False):
        """Physically plays the bytes and routes to Discord.

        backchannel=True (modules/backchannel.py): a short "mm-hm" while the
        user is talking. Local speakers only, at `volume`; no subtitles,
        Discord or browser copy, and it doesn't count as her speaking
        (AI_speaking / is_playing stay as they are), so barge-in's stop()
        doesn't cut it and it doesn't arm barge-in."""
        if volume != 1.0:
            audio_bytes = _scale_wav(audio_bytes, volume)
        if not backchannel:
            self._remember_spoken(message)
            self._pet_speaker(message)
            self.signals.sio_queue.put(("current_message", message))
            self.subtitles.show(message, _wav_duration(audio_bytes, message))
            overlays.line_started(self.signals, message, _wav_duration(audio_bytes, message))   # OBS captions overlay

            try:
                broadcast = getattr(self.signals, "broadcast_tts_audio", None)
                if broadcast is not None:
                    broadcast(audio_bytes)
            except Exception as e:
                print(f"\033[90mTTS: browser broadcast failed — {e}\033[0m")

        # PC + Discord: while you're in her voice channel she speaks only there (no echo).
        from modules import audio_route
        route = audio_route.speech_route(self.audio_mode, self.signals)
        from modules import company
        if route != "local" and not company.may_hear(self.signals, message):
            route = "local"                          # others are in the channel, and this wasn't said to them

        if not backchannel:
            # Discord Routing
            if route in ["discord", "both"]:
                for module in self.modules:
                    if module.__class__.__name__ == "DiscordClient":
                        module.play_audio_in_voice(audio_bytes)
            if route == "discord":
                self._line_played(message)        # no local playback to wait for

        # Local Playback
        if route in ["local", "both"]:
            channel = audio_mixer.channel_of(message, getattr(self, "_speaking_as", ""))
            if not backchannel:
                self.is_playing = True
                self.audio_started()

            try:
                if HAS_PYAUDIO:
                    wf = wave.open(io.BytesIO(audio_bytes), 'rb')
                    p = pyaudio.PyAudio()

                    device_indices = []
                    if OUTPUT_DEVICE_INDEX is not None:
                        if isinstance(OUTPUT_DEVICE_INDEX, (list, tuple)):
                            device_indices = OUTPUT_DEVICE_INDEX
                        else:
                            device_indices = [OUTPUT_DEVICE_INDEX]
                    else:
                        device_indices = [None]

                    format_val = p.get_format_from_width(wf.getsampwidth())
                    channels_val = wf.getnchannels()
                    rate_val = wf.getframerate()

                    all_data = wf.readframes(wf.getnframes())
                    wf.close()

                    width = wf.getsampwidth()
                    bytes_per_chunk = 1024 * channels_val * width

                    vts = self._find_vts()
                    envelope = self._audio_to_mouth_envelope(audio_bytes) if vts else []
                    mouth_driver_idx = device_indices[0] if device_indices else None

                    threads = []

                    def device_worker(dev_idx):
                        try:
                            kwargs = {}
                            if dev_idx is not None:
                                kwargs['output_device_index'] = dev_idx

                            st = p.open(
                                format=format_val,
                                channels=channels_val,
                                rate=rate_val,
                                output=True,
                                **kwargs
                            )

                            is_mouth_driver = (
                                vts is not None
                                and envelope
                                and dev_idx == mouth_driver_idx
                            )
                            mouth_tick = 0

                            notes_level = (not backchannel and channels_val == 1
                                           and wf.getsampwidth() == 2 and dev_idx == mouth_driver_idx)
                            for i in range(0, len(all_data), bytes_per_chunk):
                                if not self.is_playing and not backchannel:
                                    break
                                chunk = audio_mixer.scale(all_data[i:i + bytes_per_chunk], channel, width)
                                st.write(chunk)
                                if notes_level:
                                    self._note_level(chunk, rate_val)

                                if is_mouth_driver and mouth_tick < len(envelope):
                                    try:
                                        open_, form = envelope[mouth_tick]
                                        shape = getattr(vts.API, "set_mouth_shape", None)
                                        if shape is not None:
                                            shape(open_, form)
                                        else:
                                            vts.API.set_mouth_open(open_)
                                    except Exception:
                                        pass
                                    mouth_tick += 1

                            st.stop_stream()
                            st.close()
                        except Exception as e:
                            print(f"\033[91mTTS PyAudio Device "
                                  f"{dev_idx} Error: {e}\033[0m")

                    for dev_idx in device_indices:
                        t = threading.Thread(target=device_worker, args=(dev_idx,))
                        threads.append(t)
                        t.start()

                    for t in threads:
                        t.join()

                    p.terminate()

                elif sa is None:
                    if not getattr(self, "_no_player_said", False):
                        self._no_player_said = True
                        print('\033[90mTTS: no audio player here, so nothing plays on this PC '
                              '(pip install -e ".[voice]").\033[0m')
                elif backchannel:
                    sa.WaveObject.from_wave_file(
                        io.BytesIO(_scale_wav(audio_bytes, audio_mixer.gain(channel)))).play().wait_done()
                else:
                    wave_obj = sa.WaveObject.from_wave_file(
                        io.BytesIO(_scale_wav(audio_bytes, audio_mixer.gain(channel))))
                    self._current_sa_obj = wave_obj.play()
                    while self._current_sa_obj.is_playing() and self.is_playing:
                        time.sleep(0.05)
                    if not self.is_playing:
                        self._current_sa_obj.stop()
                    self._current_sa_obj = None

            except Exception as e:
                print(f"\033[91mTTS Playback Error: {e}\033[0m")
            finally:
                if not backchannel:
                    if self.is_playing:                # played to the end, not cut off
                        self._line_played(message)
                    self.is_playing = False
                    self.audio_ended()
        elif not backchannel:
            self.audio_ended()

    def _line_played(self, message):
        """A sentence was heard to the end: her reply (heard.LOG) or a Duo line's own log."""
        heard.LOG.played(message)
        heard.report(message, "played")

    def overlay(self, text, speaker="lumi", volume=0.5):
        """A short sound from one sister while the other is talking ("pfft", "mm"): mixed over the
        line that's playing, local speakers only. Blocking; call it from its own thread."""
        from modules import shadow, voices
        if self.audio_mode not in ("local", "both"):
            return False
        voice = shadow.voice_id() if speaker == "shadow" else voices.active_id()
        from modules.backchannel import clip_path
        path = clip_path(text, re.sub(r"[^A-Za-z0-9_-]", "_", f"duo-{voice or 'default'}")[:64])
        data = None
        if os.path.exists(path):
            with open(path, "rb") as f:
                data = f.read()
        if not data:
            data = self.fetch_audio(text, voice=voice or "")
            if not data:
                return False
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "wb") as f:
                f.write(data)
            os.replace(path + ".tmp", path)
        if not self.is_playing:                    # her sister finished meanwhile: too late to react
            return False
        self._remember_spoken(text)                # the mic mustn't take it for you
        self.play_audio(text, data, volume=volume, backchannel=True)
        return True

    def _next_up(self):
        """The next line that will really be said: (message, sound), or None."""
        with self.audio_queue.mutex:
            waiting = list(self.audio_queue.queue)
        for item in waiting:
            if item[0] and not heard.skipped(item[0]) and (len(item) < 3 or item[2] == self.signals.speech_epoch):
                return item[0], item[1]
        return None

    def _handover(self, message, stream, pos):
        """(seconds this line goes on, fading?) when the other one starts now, else None."""
        nxt = self._next_up()
        if nxt is None or not isinstance(nxt[1], StreamingAudio) or not overlap_on():
            return None
        line, sound = nxt
        beat = getattr(line, "beat", None)
        if beat is None or getattr(line, "speaker", "") == getattr(message, "speaker", ""):
            return None
        need = int(sound.rate * sound.channels * sound.width * getattr(constants, "TTS_PREBUFFER_MS", 250) / 1000)
        if len(sound.buf) < need and not sound.done:
            return None                         # her first word isn't here yet
        left = (len(stream.buf) - pos) / float(stream.rate * stream.channels * stream.width)
        if getattr(line, "cut_in", False) and (left > CUT_TAIL_S or not stream.done):
            said = pos / float(stream.rate * stream.channels * stream.width)
            return (CUT_TAIL_S, True) if said >= CUT_AFTER_S else None
        if beat < 0 and stream.done and left <= -beat:
            return max(0.0, left) + 0.05, False
        return None

    def _beat(self, message, epoch):
        """The pause this line asked for since the last one ended. Nothing when it comes in early."""
        end = self.last_audio_end + min(5.0, max(0.0, getattr(message, "beat", None) or 0.0))
        while time.time() < end and epoch == self.signals.speech_epoch and not getattr(self.signals, "terminate", False):
            time.sleep(0.02)

    def play_stream(self, message, stream):
        """Play a StreamingAudio while it downloads: the same devices, lip-sync
        and echo-guard level as play_audio, starting after TTS_PREBUFFER_MS.
        Browser tabs get the whole clip once it has downloaded (download
        loop); this path isn't used while she's in Discord voice."""
        self._remember_spoken(message)
        self._pet_speaker(message)
        self.signals.sio_queue.put(("current_message", message))
        self.subtitles.show(message, max(1.0, len(message or "") / 15.0))
        overlays.line_started(self.signals, message, max(1.0, len(message or "") / 15.0))   # OBS captions overlay

        frame = stream.channels * stream.width
        prebuffer = int(stream.rate * frame * getattr(constants, "TTS_PREBUFFER_MS", 250) / 1000)
        stream.wait_for(prebuffer, timeout=10.0)
        if stream.cancelled or (stream.done and not stream.buf):
            if stream.error:
                print(f"\033[91mTTS stream error: {stream.error}\033[0m")
            return

        self.is_playing = True
        self.audio_started()
        try:
            p = pyaudio.PyAudio()
            if OUTPUT_DEVICE_INDEX is None:
                device_indices = [None]
            elif isinstance(OUTPUT_DEVICE_INDEX, (list, tuple)):
                device_indices = list(OUTPUT_DEVICE_INDEX)
            else:
                device_indices = [OUTPUT_DEVICE_INDEX]
            mouth_driver_idx = device_indices[0]
            bytes_per_chunk = 1024 * frame
            vts = self._find_vts()
            channel = audio_mixer.channel_of(message, getattr(self, "_speaking_as", ""))
            tail = _Tail()

            def going():
                return not tail.stopped if tail.left is not None else self.is_playing

            def device_worker(dev_idx):
                try:
                    kwargs = {} if dev_idx is None else {"output_device_index": dev_idx}
                    st = p.open(format=p.get_format_from_width(stream.width), channels=stream.channels,
                                rate=stream.rate, output=True, **kwargs)
                    driver = dev_idx == mouth_driver_idx
                    peak = 1.0
                    pos, ends = 0, None
                    second = float(stream.rate * frame)
                    while going() and not stream.cancelled:
                        if tail.left is not None and ends is None:
                            ends = pos + int(tail.left * stream.rate) * frame
                        if ends is not None and pos >= ends:
                            break
                        chunk = stream.read(pos, bytes_per_chunk, timeout=2.0)
                        if not chunk:
                            if stream.finished_at(pos):
                                break
                            continue                     # the network is behind: wait for more
                        pos += len(chunk)
                        heard_chunk = audio_mixer.scale(chunk, channel, stream.width)
                        if ends is not None and tail.fade:
                            whole = max(1.0, tail.left * second)
                            heard_chunk = _faded(heard_chunk, (ends - pos + len(chunk)) / whole, (ends - pos) / whole)
                        st.write(heard_chunk)
                        if driver and ends is not None:
                            self._note_level(heard_chunk)         # the echo reference and the mouth are the other one's now
                        elif driver:
                            self._note_level(heard_chunk, stream.rate if frame == 2 else 0)
                            how = self._handover(message, stream, pos)
                            if how is not None:
                                tail.played = pos / max(second, float(len(stream.buf)) if stream.done else
                                                        max(len(stream.buf), len(message) / 15.0 * second))
                                tail.fade = how[1]
                                self._tails.add(tail)
                                tail.left = how[0]
                                tail.over.set()
                            if vts is not None:
                                peak = self._stream_mouth(vts, chunk, stream.rate, peak)
                    st.stop_stream()
                    st.close()
                except Exception as e:
                    print(f"\033[91mTTS PyAudio Device {dev_idx} Error: {e}\033[0m")

            threads = [threading.Thread(target=device_worker, args=(d,)) for d in device_indices]
            for t in threads:
                t.start()

            def finish():
                for t in threads:
                    t.join()
                p.terminate()
                self._tails.discard(tail)

            while any(t.is_alive() for t in threads) and not tail.over.wait(0.02):
                pass
            if tail.over.is_set():                         # the rest of it sounds under the next line
                threading.Thread(target=finish, name="tts-tail", daemon=True).start()
                if tail.fade:
                    heard.cut_short(self.signals, message, tail.played)
            else:
                finish()
        except Exception as e:
            print(f"\033[91mTTS Playback Error: {e}\033[0m")
        finally:
            if self.is_playing and not stream.cancelled:   # played to the end, not cut off
                self._line_played(message)
            self.is_playing = False
            self.audio_ended()

    def _stream_mouth(self, vts, chunk, rate, peak):
        """Lip-sync for one streamed chunk. The whole clip isn't known yet, so
        loudness is scaled by a running peak instead of the clip's peak."""
        try:
            rms = _pcm_rms(chunk)
            peak = max(peak * 0.995, rms, 1.0)
            open_ = min(1.0, (rms / peak) ** 0.6)
            form = 0.0
            if HAS_NUMPY and rms > 0.18 * peak:
                from modules.vts_motion import analyze_visemes
                vis = analyze_visemes(np.frombuffer(chunk, dtype="<i2").astype(np.float32), rate, len(chunk) // 2)
                if vis:
                    form = vis[0][1]
            shape = getattr(vts.API, "set_mouth_shape", None)
            if shape is not None:
                shape(open_, form)
            else:
                vts.API.set_mouth_open(open_)
        except Exception:
            pass
        return peak

    def interrupt(self, source="voice"):
        """Barge-in: the user started talking, so she stops now. Playback
        stops and both queues are cleared (stop()), a Fish Audio request
        still in flight is discarded when it answers, Discord and browser
        playback stop, and the reply being written stops too (the prompter
        watches signals.speech_epoch). If she was speaking, a hidden note
        goes into history so her next reply answers the new input instead
        of finishing the old thought. Returns True if she was speaking."""
        tq = getattr(self.signals, "tts_queue", None)
        was_speaking = bool(
            getattr(self.signals, "AI_speaking", False) or self.is_playing or self._fetching
            or not self.audio_queue.empty() or (tq is not None and not tq.empty())
            or getattr(self.signals, "AI_thinking", False))
        self.signals.speech_epoch = getattr(self.signals, "speech_epoch", 0) + 1
        heard.cut_open(self.signals)               # Duo lines keep only what you heard
        self.stop()
        for module in self.modules:
            if module.__class__.__name__ == "DiscordClient" and hasattr(module, "stop_voice"):
                try:
                    module.stop_voice()
                except Exception:
                    pass
        stop_browser = getattr(self.signals, "broadcast_tts_stop", None)
        if stop_browser is not None:
            try:
                stop_browser()
            except Exception:
                pass
        if was_speaking:
            print(f"\033[93m[TTS] Interrupted ({source})\033[0m")
            if getattr(self.signals, "AI_thinking", False):
                # Mid-turn: the prompter adds the note after her cut-off reply.
                self.signals.interrupt_pending = True
            else:
                # Her reply is already in history: keep only the sentences you heard.
                cut = heard.LOG.cut_attached()
                if cut is not None:
                    print(f"\033[90m[TTS] Kept what you heard: {cut['content'][:120]}\033[0m")
                # Before what they just said, if it's already in history.
                insert_before_new_user(self.signals.history, [
                    {"role": "system", "content": INTERRUPT_NOTE, "hidden": True, "source": "interrupt"}])
        return was_speaking

    def yield_turn(self, source="continuation"):
        """You're still finishing your thought: she says the line she's on, then
        stops. The reply being written stops (speech_epoch), queued lines go
        stale and are skipped; the line playing now isn't cut. Returns True if
        she was speaking or writing."""
        tq = getattr(self.signals, "tts_queue", None)
        thinking = bool(getattr(self.signals, "AI_thinking", False))
        was = bool(getattr(self.signals, "AI_speaking", False) or self.is_playing or thinking
                   or not self.audio_queue.empty() or (tq is not None and not tq.empty()))
        self.signals.speech_epoch = getattr(self.signals, "speech_epoch", 0) + 1
        heard.cut_open(self.signals, keep_playing=True)
        if tq is not None:
            with tq.mutex:
                tq.queue.clear()
        if was:
            print(f"\033[93m[TTS] Finishing this sentence, then yielding ({source})\033[0m")
            if thinking:
                self.signals.interrupt_pending = True
            else:
                cut = heard.LOG.cut_attached()
                if cut is not None:
                    print(f"\033[90m[TTS] Kept what you heard: {cut['content'][:120]}\033[0m")
                insert_before_new_user(self.signals.history, [
                    {"role": "system", "content": INTERRUPT_NOTE, "hidden": True, "source": "interrupt"}])
        return was

    def stop(self):
        """Aborts playback and completely clears all queued speech."""
        self.is_playing = False
        for tail in list(getattr(self, "_tails", ())):
            tail.stopped = True

        if hasattr(self.signals, 'tts_queue'):
            with self.signals.tts_queue.mutex:
                self.signals.tts_queue.queue.clear()

        with self.audio_queue.mutex:
            for item in self.audio_queue.queue:
                if len(item) > 1 and isinstance(item[1], StreamingAudio):
                    item[1].cancel()
            self.audio_queue.queue.clear()
        lock = getattr(self, "_streams_lock", None)
        if lock is not None:
            with lock:
                streams, self._streams = list(self._streams), set()
            for s in streams:                   # downloads still running
                s.cancel()

        if not HAS_PYAUDIO and self._current_sa_obj:
            try:
                self._current_sa_obj.stop()
            except Exception:
                pass

        self.signals.AI_speaking = False
        try:
            from modules import voice_session
            voice_session.get_session().note_assistant(False)
        except Exception:
            pass
        self.subtitles.clear()
        overlays.line_ended()

        # Close the mouth so a barge-in doesn't leave the avatar
        # frozen mid-syllable.
        vts = self._find_vts()
        if vts:
            try:
                vts.API.set_mouth_open(0.0)
            except Exception:
                pass

    def audio_started(self):
        latency_probe.heard()
        if not getattr(self.signals, "AI_speaking", False):
            from modules import turn_log
            turn_log.log("speech_start", self.signals)
        self.signals.AI_speaking = True
        try:
            from modules import voice_session
            voice_session.get_session().note_assistant(
                True, getattr(self.signals, "speaking_as", None) or "lumi")
        except Exception:
            pass

    def _pet_speaker(self, message):
        """The floating pet shows who is saying this line (Duo: Lumi or Lux)."""
        try:
            from modules import desktop_pet, shadow
            who = getattr(message, "speaker", "") or ("shadow" if shadow.active() else "lumi")
            self._speaking_as = who
            sig = getattr(self, "signals", None)
            if sig is not None:
                sig.speaking_as = who               # each avatar's talking motion follows its own sister
            desktop_pet.speaker(who, done=False)
        except Exception:
            pass

    def audio_ended(self):
        try:
            who = getattr(self, "_speaking_as", "")
            if who:
                from modules import desktop_pet
                desktop_pet.speaker(who, done=True)   # Duo: the pet turns to the other one
        except Exception:
            pass
        overlays.line_ended()                   # OBS captions overlay: the line is over
        self.last_audio_end = time.time()       # backchannels keep their distance from her speech
        self.signals.last_message_time = time.time()
        self.signals.AI_speaking = False
        try:
            from modules import voice_session
            voice_session.get_session().note_assistant(False)
        except Exception:
            pass

        # Smoothly close the mouth. The VTS loop will decay the target
        # to zero over the next few frames.
        vts = self._find_vts()
        if vts:
            try:
                vts.API.set_mouth_open(0.0)
            except Exception:
                pass

    def _stream_sentence(self, message, epoch):
        """Download loop: queue this sentence as a stream (playback starts as
        soon as audio arrives) and download it to the end, so sentences stay
        in order. False if streaming isn't possible; the caller then fetches
        a whole clip."""
        if not self._can_stream():
            return False
        stream = self._open_stream(message)
        if stream is None:
            return False
        if epoch != self.signals.speech_epoch:
            stream.cancel()
            return True
        self.audio_queue.put((message, stream, epoch))
        try:
            stream.pump()                      # returns when it's all here (or cancelled)
        finally:
            with self._streams_lock:
                self._streams.discard(stream)
        if stream.first_byte_at:
            try:
                from modules.log_hub import emit as hub_emit
                hub_emit(self.signals, "tts", f"streamed: first audio after "
                         f"{stream.first_byte_at - stream.started:.2f}s ({len(stream.buf)} bytes)")
            except Exception:
                pass
        if not stream.cancelled and stream.buf and epoch == self.signals.speech_epoch:
            try:
                broadcast = getattr(self.signals, "broadcast_tts_audio", None)
                if broadcast is not None:
                    broadcast(stream.wav_bytes())     # browser tabs: the whole clip
            except Exception as e:
                print(f"\033[90mTTS: browser broadcast failed — {e}\033[0m")
        return True

    def audio_playback_loop(self):
        """BACKGROUND WORKER 2: Continuously plays ready-to-go audio files."""
        while not getattr(self.signals, 'terminate', False):
            try:
                item = self.audio_queue.get(timeout=0.05)
                message, audio_bytes = item[0], item[1]
                epoch = item[2] if len(item) > 2 else self.signals.speech_epoch
                stale = epoch != self.signals.speech_epoch      # from before a barge-in
                if heard.skipped(message):         # her sister cut in: the rest isn't said
                    stale = True
                if not stale and getattr(message, "beat", None):
                    self._beat(message, epoch)
                    stale = epoch != self.signals.speech_epoch
                heard.report(message, "dropped" if stale else "playing")
                if isinstance(audio_bytes, StreamingAudio):
                    if stale:
                        audio_bytes.cancel()
                    elif message and not getattr(self.signals, 'terminate', False):
                        self.play_stream(message, audio_bytes)
                elif message and audio_bytes and not stale and not getattr(self.signals, 'terminate', False):
                    self.play_audio(message, audio_bytes)
                self.audio_queue.task_done()
            except queue.Empty:
                pass
            except Exception as e:
                print(f"\033[91mTTS Playback Loop Error: {e}\033[0m")

    def init_event_loop(self):
        """BACKGROUND WORKER 1: Consumes text and downloads audio
        sequentially to preserve order."""
        if not self.enabled:
            return

        threading.Thread(target=self.audio_playback_loop, daemon=True).start()

        while not getattr(self.signals, 'terminate', False):
            try:
                if hasattr(self.signals, 'tts_queue'):
                    message = self.signals.tts_queue.get(timeout=0.05)
                    # A line can carry its own voice (modules/shadow.py VoiceLine); the
                    # downloads run one at a time on this thread, so a plain attribute will do.
                    self._voice_override = getattr(message, "reference_id", "") or ""
                    speaker = getattr(message, "speaker", "") or ""
                    delivery, part = getattr(message, "delivery", None), getattr(message, "part", 0)
                    beat, cut_in = getattr(message, "beat", None), getattr(message, "cut_in", False)
                    if heard.skipped(message):
                        self.signals.tts_queue.task_done()
                        continue
                    # Last gate for everything she says: replies, the
                    # heartbeat, game reactions (modules/speech_filter.py).
                    message = strip_slurs(message) if message else message
                    if message and speaker:                 # still Lux's line (the floating pet follows it)
                        from modules.shadow import voice_line
                        message = voice_line(message, self._voice_override, speaker, delivery, part, beat, cut_in)
                    elif delivery is not None:
                        delivery.dropped(part)              # nothing left to say after the filter
                    if message:
                        # A barge-in during the request makes its answer
                        # stale: dropped instead of played.
                        epoch = self.signals.speech_epoch
                        self._fetching = True
                        try:
                            if self._stream_sentence(message, epoch):
                                audio_bytes = None          # already queued and playing
                            else:
                                audio_bytes = self.fetch_audio(message)
                                if audio_bytes:
                                    audio_bytes = how_said.shape_wav(audio_bytes, *how_said.shape_for(message, speaker or "lumi", self.signals))
                        finally:
                            self._fetching = False
                            if not audio_bytes:
                                heard.report(message, "dropped")   # no voice for it: don't wait for it
                        if audio_bytes and epoch == self.signals.speech_epoch:
                            self.audio_queue.put((message, audio_bytes, epoch))

                    self.signals.tts_queue.task_done()
            except queue.Empty:
                pass
            except Exception as e:
                print(f"\033[91mTTS Download Loop Error: {e}\033[0m")