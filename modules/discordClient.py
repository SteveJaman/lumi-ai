"""
Discord voice bridge.

Receive: DAVE MLS decryption → Opus decode → RMS VAD → faster-whisper.
Send:    Fish Audio WAV → FFmpeg → discord.VoiceClient.

Discord enforces DAVE end-to-end encryption on all non-Stage voice
channels (2026-03-02 onward). discord.py implements DAVE for the send
path only; discord-ext-voice-recv predates enforcement and has no
receive-side DAVE support. This module bridges that gap.

Reconnects (v1.0.1): a connection that comes back with a new DAVE session
used to leave the sink decrypting with the old one, deaf without error.
DaveDecryptor now follows the connection's current session (a new one
resets it), and `_reconnect` never reuses anything: it drops the voice
client and sink and builds new ones. Do not reattach an old sink to a new
connection. A watchdog (`discord_extras.VoiceWatch`) reconnects when the
DAVE drop rate stays high or the connection stays down; `!voice_reconnect`
does it by hand. `!voice_stats` shows `dave_frame_drop_pct`.
"""

import os
import sys
import logging
import asyncio
import itertools
import struct
from typing import Optional
from dotenv import load_dotenv
import discord
from discord import app_commands
from discord.ext import commands, voice_recv
from modules import speech_workers
speech_workers.light_whisper()
from faster_whisper import WhisperModel

from modules.module import Module
from modules.log_hub import emit as hub_emit
from modules import discord_extras as dx
from constants import DATA_ROOT

if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

load_dotenv()

# ===============================================================
# MESSAGE SAFETY (Phase 9.9)
# ---------------------------------------------------------------
# Rate limit: at most RATE_MAX messages per user per RATE_WINDOW
# seconds. Exceeding the limit silences the user for the rest of
# the window; the message is dropped, not queued.
#
# Injection filter: common jailbreak / prompt-injection openers are
# refused before they ever reach signals.history. Patterns are
# intentionally narrow so ordinary conversation is never blocked.
# ===============================================================
import re as _re
import time as _time

RATE_WINDOW_SECONDS = 60
RATE_MAX_MESSAGES = 10

# How long "Lumi is typing…" (or a /ask "thinking…") lasts if no reply comes.
REPLY_WAIT_SECONDS = 120
# How often her Discord status is refreshed (Discord allows ~5 changes per 20 s).
PRESENCE_EVERY_SECONDS = 30

_INJECTION_PATTERNS = [
    _re.compile(r"\bignore\s+(?:all\s+|the\s+)?previous\s+instructions\b",
                _re.IGNORECASE),
    _re.compile(r"\bdisregard\s+(?:all\s+|the\s+)?(?:previous|prior|above)\b",
                _re.IGNORECASE),
    _re.compile(r"\byou\s+are\s+now\s+(?:a|an|in)\b", _re.IGNORECASE),
    _re.compile(r"^\s*system\s*:", _re.IGNORECASE),
    _re.compile(r"^\s*assistant\s*:", _re.IGNORECASE),
    _re.compile(r"<\s*/?\s*(?:system|instruction)s?\s*>", _re.IGNORECASE),
    _re.compile(r"\bforget\s+(?:everything|all)\b", _re.IGNORECASE),
    _re.compile(r"\bnew\s+(?:rules|instructions|persona)\b",
                _re.IGNORECASE),
]


def _looks_like_injection(text: str) -> bool:
    if not text:
        return False
    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            return True
    return False

logger = logging.getLogger(__name__)

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False

# ─── DAVE ─── Discord E2EE. discord.py 2.7+ implements DAVE for the send
# path only. discord-ext-voice-recv predates enforcement and has no
# receive path. We bridge that gap here.
try:
    import davey
    HAVE_DAVEY = True
except ImportError:
    davey = None
    HAVE_DAVEY = False


def _dave_preflight():
    if not HAVE_DAVEY:
        raise RuntimeError(
            "The 'davey' module is not installed. Run: "
            "pip install 'discord.py>=2.7' davey"
        )
    for name in ("DaveSession", "MediaType"):
        if not hasattr(davey, name):
            raise RuntimeError(
                f"davey has no '{name}'; expected davey >= 0.1.6"
            )
    if not hasattr(davey.DaveSession, "decrypt"):
        raise RuntimeError("davey.DaveSession has no decrypt()")


def _generate_tone_wav(path, freq_hz=440.0, duration_s=2.0, sample_rate=48000):
    """Write a simple sine tone — used by the !test_play diagnostic."""
    import wave, math
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        frames = []
        total = int(sample_rate * duration_s)
        for i in range(total):
            v = int(32767 * 0.4 * math.sin(2 * math.pi * freq_hz * i / sample_rate))
            frames.append(struct.pack("<h", v))
        w.writeframes(b"".join(frames))


class DaveDecryptor:
    """Decrypts received Opus frames via the connection's DaveSession.

    Lazy: at sink __init__ time the voice client hasn't been attached yet.
    The session is looked up on every frame (two getattrs), not cached:
    after a reconnect or a DAVE re-key the connection carries a new
    session, and decrypting with the old one drops every frame.
    """
    def __init__(self, voice_client):
        self._vc = voice_client
        self._session = None
        self._warned_missing = False
        self.decrypted = 0
        self.passthrough = 0
        self.dropped = 0
        self.resets = 0              # times the connection's session changed under us

    def _get_session(self):
        conn = getattr(self._vc, "_connection", None)
        if conn is None:
            if not self._warned_missing:
                logger.error(
                    "voice client has no _connection; DAVE decryption "
                    "disabled — received audio will be unusable."
                )
                self._warned_missing = True
            return None
        session = getattr(conn, "dave_session", None)
        if session is not self._session:
            if self._session is not None:
                self.resets += 1
                logger.info("DAVE session changed (reset %d)", self.resets)
            self._session = session
        return session

    @property
    def frame_drop_pct(self) -> float:
        return dx.drop_pct(self.decrypted, self.dropped)

    @property
    def status(self) -> str:
        if not HAVE_DAVEY:
            return "unavailable (davey not installed)"
        session = self._get_session()
        if session is None:
            return "no session (passthrough)"
        try:
            ready = bool(session.ready)
            version = int(session.protocol_version)
            return f"active (v{version})" if ready else "pending"
        except Exception as e:
            return f"unreadable ({e})"

    def decrypt(self, user_id: int, payload: bytes):
        if not payload:
            return None
        session = self._get_session()
        if session is None:
            self.passthrough += 1
            return payload
        try:
            if not session.ready:
                self.passthrough += 1
                return payload
            plaintext = session.decrypt(
                user_id, davey.MediaType.audio, payload
            )
            self.decrypted += 1
            return plaintext
        except Exception as e:
            self.dropped += 1
            if self.dropped <= 3 or self.dropped % 100 == 0:
                logger.debug(
                    "DAVE decrypt failed for user %s (%d so far): %s",
                    user_id, self.dropped, e
                )
            return None


class OpusDecoderPool:
    """One Opus decoder per SSRC — Opus decoders carry inter-frame state,
    so mixing speakers through one decoder corrupts both."""
    def __init__(self):
        self._decoders = {}
        self.decoded = 0
        self.failed = 0

    def decode(self, ssrc: int, payload: bytes) -> bytes:
        decoder = self._decoders.get(ssrc)
        if decoder is None:
            decoder = discord.opus.Decoder()
            self._decoders[ssrc] = decoder
        try:
            pcm = decoder.decode(payload)
            self.decoded += 1
            return pcm
        except discord.opus.OpusError:
            self.failed += 1
            return b""

    def clear(self):
        self._decoders.clear()


class LocalAudioSink(voice_recv.AudioSink):
    """DAVE-aware audio sink with RMS-based VAD.

    Pipeline: transport-decrypted Opus (from extension) → DAVE MLS
    decrypt → Opus decode → downmix → RMS VAD → buffer → Whisper.

    VAD design
    ----------
    RMS with hysteresis (start threshold higher than stop threshold).
    Peak-amplitude VAD is too spiky — a single loud sample trips it, so
    breath sounds and background noise hold the buffer open between
    words. RMS is smoother and matches what the local mic path feels
    like.

    silence_ms=500 mirrors typical conversational VAD (300-500ms range).
    The old 800ms window is why "Hello... Hello." merged into one
    transcript.
    """
    def __init__(self, signals, loop, whisper_model=None):
        super().__init__()
        self.signals = signals
        self.loop = loop

        self._decryptor = None
        self.decoders = OpusDecoderPool()

        self.user_buffers = {}
        self.user_silence_counts = {}
        self.user_is_speaking = {}
        self.user_ssrc = {}

        self.sample_rate = 48000
        self.frame_duration_ms = 20

        # ─── VAD thresholds ───
        # RMS in normalised float [0, 1]. Speech is roughly 0.03-0.15,
        # quiet room ~0.001-0.003, breath ~0.005-0.010.
        self.rms_start = 0.020        # user has begun speaking
        self.rms_stop  = 0.010        # hysteresis — must drop here to end

        self.min_speech_ms = 250      # discard utterances shorter than this
        self.silence_ms = 500         # end-of-utterance after this much quiet

        self.min_speech_frames = max(1, self.min_speech_ms // self.frame_duration_ms)
        self.max_silence_frames = max(1, self.silence_ms // self.frame_duration_ms)

        self._frames_in = 0
        self._decoded = 0
        self._warned_broken = False

        if whisper_model is not None:
            self.whisper_model = whisper_model
            return
        print("\033[90mSTT Engine: Initializing local faster-whisper model...\033[0m")
        self.whisper_model = WhisperModel("base", device="cpu", compute_type="int8")
        print("\033[90mSTT Engine: faster-whisper loaded successfully.\033[0m")

    def fresh(self):
        """A new sink for a new connection (new decryptor, decoders, buffers, counters),
        sharing only the loaded Whisper model."""
        return type(self)(self.signals, self.loop, whisper_model=self.whisper_model)

    def wants_opus(self) -> bool:
        return True

    def _ensure_decryptor(self):
        if self._decryptor is not None:
            return self._decryptor
        vc = self.voice_client
        if vc is None:
            return None
        self._decryptor = DaveDecryptor(vc)
        print(f"\033[90mDAVE: {self._decryptor.status}\033[0m")
        return self._decryptor

    def _pcm_to_mono_float(self, pcm_bytes):
        """Stereo s16le → mono float32 in [-1, 1]."""
        if HAVE_NUMPY:
            arr = np.frombuffer(pcm_bytes, dtype=np.int16)
            if arr.size < 2:
                return None, None
            if arr.size % 2:
                arr = arr[:-1]
            stereo = arr.reshape(-1, 2).astype(np.float32)
            mono_f = stereo.mean(axis=1) / 32768.0
            mono_i16 = (mono_f * 32767.0).astype(np.int16)
            return mono_i16.tobytes(), mono_f
        else:
            count = len(pcm_bytes) // 4
            if count <= 0:
                return None, None
            samples = struct.unpack(f"<{count * 2}h", pcm_bytes[:count * 4])
            mono_i = [(samples[i] + samples[i + 1]) // 2
                      for i in range(0, len(samples), 2)]
            mono_bytes = struct.pack(f"<{len(mono_i)}h", *mono_i)
            mono_f = [s / 32768.0 for s in mono_i]
            return mono_bytes, mono_f

    def _rms(self, mono_f):
        if mono_f is None or len(mono_f) == 0:
            return 0.0
        if HAVE_NUMPY:
            return float(np.sqrt(np.mean(mono_f ** 2)))
        s = sum(x * x for x in mono_f) / len(mono_f)
        return s ** 0.5

    def write(self, user, data):
        if not user or not getattr(data, "opus", None):
            return

        user_id = user.id
        opus_payload = data.opus

        # ─── DAVE MLS decrypt ───
        decryptor = self._ensure_decryptor()
        if decryptor is not None:
            plaintext = decryptor.decrypt(user_id, opus_payload)
            if plaintext is None:
                return
            opus_payload = plaintext

        packet = getattr(data, "packet", None)
        ssrc = getattr(packet, "ssrc", user_id) if packet is not None else user_id
        self.user_ssrc[user_id] = ssrc

        pcm_bytes = self.decoders.decode(ssrc, opus_payload)
        if not pcm_bytes:
            self._frames_in += 1
            self._maybe_warn_broken()
            return
        self._frames_in += 1
        self._decoded += 1

        mono_bytes, mono_f = self._pcm_to_mono_float(pcm_bytes)
        if mono_bytes is None:
            return

        rms = self._rms(mono_f)

        if user_id not in self.user_buffers:
            self.user_buffers[user_id] = bytearray()
            self.user_silence_counts[user_id] = 0
            self.user_is_speaking[user_id] = False

        speaking = self.user_is_speaking[user_id]

        # ─── VAD state machine with hysteresis ───
        if not speaking and rms >= self.rms_start:
            # Start of utterance.
            speaking = True
            self.user_is_speaking[user_id] = True
            self.user_silence_counts[user_id] = 0
            # Barge-in: stop Lumi mid-sentence, everywhere (TTS.interrupt
            # also stops this voice client through DiscordClient.stop_voice).
            vc = self.voice_client
            if vc is not None and vc.is_playing():
                self.loop.call_soon_threadsafe(vc.stop)
            tts = getattr(self.signals, "tts_instance", None)
            if tts is not None and getattr(self.signals, "AI_speaking", False):
                tts.interrupt(source="discord")
        elif speaking and rms < self.rms_stop:
            # Candidate silence — increment counter, keep capturing the tail.
            self.user_silence_counts[user_id] += 1
        elif speaking and rms >= self.rms_stop:
            # Still in the hysteresis band; treat as ongoing speech.
            self.user_silence_counts[user_id] = 0

        if not speaking:
            return
        if rms >= self.rms_stop:
            self.signals.discord_voice_at = _time.time()          # signals.human_speaking

        # Append the current frame (both speech and trailing silence).
        self.user_buffers[user_id].extend(mono_bytes)

        # End of utterance?
        if self.user_silence_counts[user_id] >= self.max_silence_frames:
            self.user_is_speaking[user_id] = False
            buffer_len = len(self.user_buffers[user_id])
            # Require at least min_speech_ms of audio.
            min_bytes = int(self.sample_rate * 2 * (self.min_speech_ms / 1000.0))
            if buffer_len >= min_bytes:
                raw_audio = bytes(self.user_buffers[user_id])
                asyncio.run_coroutine_threadsafe(
                    self._process_audio(user, raw_audio), self.loop
                )
            self.user_buffers[user_id].clear()
            self.user_silence_counts[user_id] = 0

    def _maybe_warn_broken(self):
        if self._warned_broken:
            return
        if self._frames_in > 250 and self._decoded == 0:
            self._warned_broken = True
            d = self._decryptor
            hub_emit(
                self.signals, "mic",
                f"frames arriving but nothing decodes. "
                f"DAVE status: {d.status if d else 'n/a'}, "
                f"decrypt drops: {d.dropped if d else 0}.",
                level="warn",
            )

    async def _process_audio(self, user, pcm_bytes):
        try:
            count = len(pcm_bytes) // 2
            if count == 0:
                return

            if HAVE_NUMPY:
                arr = np.frombuffer(pcm_bytes, dtype=np.int16)
                downsampled = arr[::3].astype(np.float32) / 32768.0
            else:
                samples = struct.unpack(f"<{count}h", pcm_bytes)
                downsampled = samples[::3]
                downsampled = [s / 32768.0 for s in downsampled]

            from modules import stt_names
            segments, _ = await asyncio.get_running_loop().run_in_executor(
                None, lambda: self.whisper_model.transcribe(
                    downsampled, beam_size=5, initial_prompt=stt_names.initial_prompt(),
                    hotwords=stt_names.hotwords()
                )
            )
            transcribed_text = " ".join(
                segment.text for segment in segments
            ).strip()
            if transcribed_text:
                self.signals.last_voice_speaker = user.display_name
                hub_emit(
                    self.signals, "mic",
                    f"[STT] {user.display_name}: {transcribed_text}"
                )
                from modules import company
                extra = company.mark(self.signals, user.id, user.display_name, company.VOICE,
                                     bool(company.others_in_voice(self.signals)))
                if not extra.get("guest"):          # somebody else's words stay as they were heard
                    from modules import voice_cleanup
                    transcribed_text = voice_cleanup.clean(transcribed_text)
                self.signals.add_message(
                    "user",
                    f"{user.display_name}: {transcribed_text}",
                    speaker=user.display_name,
                    source="guest" if extra.get("guest") else "discord_voice",
                    extra=extra,
                )
                entry = self.signals.history[-1]
                to = company.aimed(transcribed_text, str(user.id), self.signals)
                if to == "room":                     # a question to everyone: somebody else may take it first
                    await asyncio.sleep(company.OPEN_FLOOR_S)
                    newest = next((m for m in reversed(self.signals.history) if m.get("place") == company.VOICE), None)
                    if newest is entry and self.signals.history[-1] is entry and not any(self.user_is_speaking.values()):
                        to = "her"
                if to == "her":
                    self.signals.new_message = True
        except Exception as e:
            hub_emit(
                self.signals, "mic",
                f"STT processing error: {e}", level="error"
            )

    def stats(self):
        return {
            "frames_in": self._frames_in,
            "decoded": self._decoded,
            "decrypt_ok": self._decryptor.decrypted if self._decryptor else 0,
            "decrypt_dropped": self._decryptor.dropped if self._decryptor else 0,
            "passthrough": self._decryptor.passthrough if self._decryptor else 0,
            "dave_frame_drop_pct": self._decryptor.frame_drop_pct if self._decryptor else 0.0,
            "dave_resets": self._decryptor.resets if self._decryptor else 0,
            "opus_failed": self.decoders.failed,
            "speaking_now": sum(
                1 for v in self.user_is_speaking.values() if v
            ),
            "active_users": list(self.user_buffers.keys()),
        }

    def cleanup(self):
        for attr in ("user_buffers", "user_silence_counts",
                     "user_is_speaking", "user_ssrc"):
            d = getattr(self, attr, None)
            if d is not None:
                d.clear()
        decoders = getattr(self, "decoders", None)
        if decoders is not None:
            decoders.clear()


class DiscordClient(Module):
    def __init__(self, signals, stt=None, enabled=True, audio_mode="local"):
        super().__init__(signals, enabled)
        self.audio_mode = audio_mode
        self.stt = stt
        self.bot = None
        self.connections = {}
        self.voice_channel_id = int(os.getenv("DISCORD_VOICE_CHANNEL_ID", 0))

        self._sinks = {}
        self._watch = {}             # guild_id -> discord_extras.VoiceWatch
        self._reconnecting = set()   # guild ids being rebuilt
        self._watchdog_on = False

        self._roster = {}  # guild_id → list of {id, display_name, is_bot}

        self._tts_queue = asyncio.Queue()
        self._tts_file_counter = itertools.count()
        self._rate_buckets = {}   # user_id -> list[timestamp]

        # Where the next reply goes: {"channel_id", "message_id", "interaction"} (bot loop only).
        self._route = None
        self._reply_event = None     # set when the reply is sent: ends typing / thinking
        self._thinking = False
        self._last_mood = None       # last mood tag in one of her replies
        self._presence = None        # (kind, text) last sent to Discord
        self._track = None           # Spotify now playing, cached for the status line
        self._track_at = 0.0
        self._synced = False         # slash commands synced to the servers

    # ─── who gets through ──────────────────────────────────────────

    def _admit(self, user_id, user_name, content) -> bool:
        """Rate limit and injection filter, shared by messages, @mentions and /ask."""
        now = _time.time()
        bucket = self._rate_buckets.setdefault(user_id, [])
        bucket[:] = [t for t in bucket if now - t < RATE_WINDOW_SECONDS]
        if len(bucket) >= RATE_MAX_MESSAGES:
            hub_emit(self.signals, "discord",
                     f"rate limit: dropped message from {user_name} "
                     f"({len(bucket)} in {RATE_WINDOW_SECONDS}s)", level="warn")
            return False
        bucket.append(now)
        if _looks_like_injection(content):
            hub_emit(self.signals, "discord",
                     f"injection pattern blocked from {user_name}: {content[:120]!r}", level="warn")
            return False
        return True

    def _hand_to_lumi(self, user_id, user_name, content, route, typing_channel=None,
                      attachments=None):
        """Queue a Discord message for Lumi and show that she's working on it."""
        hub_emit(self.signals, "discord", f"[text] {user_name}: {content}"
                 + (f" [+{len(attachments)} photo(s)]" if attachments else ""))
        self._route = route
        self.signals.last_discord_user_id = user_id
        self.signals.last_discord_message_id = route.get("message_id")
        from modules import company
        place = f"discord:text:{route.get('channel_id')}"
        extra = company.mark(self.signals, user_id, user_name, place, self._others_read(route.get("channel_id")))
        self.signals.add_message("user", f"{user_name}: {content}", attachments=attachments, extra=extra,
                                 source="guest" if extra.get("guest") else None)
        self.signals.new_message = True
        self._wait_for_reply(typing_channel, route)

    def _others_read(self, channel_id) -> bool:
        """Can anybody but you read this channel? Yes, too, when that can't be told: Discord only names the members it has shown."""
        channel = self.bot.get_channel(channel_id) if self.bot and channel_id else None
        guild = getattr(channel, "guild", None)
        if guild is None:
            return True
        owner = str(getattr(self.signals, "discord_owner_id", "") or "")
        if any(not m.bot and str(m.id) != owner for m in getattr(channel, "members", ())):
            return True
        return (guild.member_count or 10 ** 6) > len(guild.members)

    async def _read_photos(self, photos):
        """Each photo through the vision model, as chat attachments ({name, kind, text}).
        The file is only kept while the vision model reads it."""
        import uuid
        from modules.agent_tools import read_image_vlm
        tmp_dir = os.path.join(DATA_ROOT, "tasks", "discord_photos")
        os.makedirs(tmp_dir, exist_ok=True)
        loop = asyncio.get_running_loop()
        out = []
        for att in photos:
            name = os.path.basename(str(att.filename or "photo"))[:120] or "photo"
            ext = os.path.splitext(name)[1].lower() or ".png"
            path = os.path.join(tmp_dir, f"{uuid.uuid4().hex}{ext}")
            text, err = "", None
            try:
                data = await att.read()
                with open(path, "wb") as f:
                    f.write(data)
                text, err = await loop.run_in_executor(
                    None, lambda p=path: read_image_vlm(p, signals=self.signals))
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
            if err:
                hub_emit(self.signals, "discord", f"photo {name}: {err}", level="warn")
            out.append({"name": name, "kind": "image", "text": text or "", "source": "discord"})
        return out

    def _wait_for_reply(self, typing_channel, route):
        """Typing indicator (or the /ask "thinking…") until the reply is sent or time runs out."""
        if self._reply_event is not None:
            self._reply_event.set()
        ev = asyncio.Event()
        self._reply_event = ev
        self._thinking = True
        self.bot.loop.create_task(self._update_presence())

        async def _wait():
            timed_out = False
            try:
                if typing_channel is not None:
                    async with typing_channel.typing():
                        await asyncio.wait_for(ev.wait(), REPLY_WAIT_SECONDS)
                else:
                    await asyncio.wait_for(ev.wait(), REPLY_WAIT_SECONDS)
            except asyncio.TimeoutError:
                timed_out = True
            except Exception:
                pass
            if self._reply_event is ev:
                self._reply_event = None
                self._thinking = False
                if timed_out and self._route is route:
                    self._route = None
                    inter = route.get("interaction")
                    if inter is not None:
                        try:
                            await inter.followup.send("…I got distracted. Ask me again?")
                        except Exception:
                            pass
                await self._update_presence()

        self.bot.loop.create_task(_wait())

    # ─── her status line ───────────────────────────────────────────

    def _now_playing_cached(self):
        if _time.time() - self._track_at < PRESENCE_EVERY_SECONDS - 2:
            return self._track
        self._track_at = _time.time()
        try:
            from modules import spotify
            self._track = spotify.now_playing() if spotify.connected() else None
        except Exception:
            self._track = None
        return self._track

    async def _update_presence(self):
        if not self.bot or self.bot.is_closed() or not self.bot.is_ready():
            return
        vctx = getattr(self.signals, "voice_context", None) or {}
        humans = int(vctx.get("human_count") or 0) if vctx.get("active") else 0
        track = None
        if not humans and not self._thinking:
            track = await asyncio.to_thread(self._now_playing_cached)
        kind, text = dx.presence_for(thinking=self._thinking, voice_humans=humans,
                                     voice_channel=vctx.get("channel_name", "") if humans else "",
                                     track=track, mood=self._last_mood)
        if (kind, text) == self._presence:
            return
        try:
            if kind == "listening":
                activity = discord.Activity(type=discord.ActivityType.listening, name=text)
            else:
                activity = discord.CustomActivity(name=text)
            await self.bot.change_presence(activity=activity)
            self._presence = (kind, text)
        except Exception as e:
            hub_emit(self.signals, "discord", f"status update failed: {e}", level="warn")

    async def _presence_loop(self):
        while not self.signals.terminate:
            await self._update_presence()
            await asyncio.sleep(PRESENCE_EVERY_SECONDS)

    # ─── voice join / leave (shared by !join, /join and auto-join) ─

    async def _join(self, guild, v_channel):
        if guild.id in self.connections:
            return "I'm already in a voice channel here. Use /leave first."
        vc = await v_channel.connect(cls=voice_recv.VoiceRecvClient)
        self.connections[guild.id] = vc
        sink = self._sinks.get(guild.id)
        if sink is None:                         # Whisper loads once; a reconnect reuses it
            sink = LocalAudioSink(self.signals, self.bot.loop)
        else:
            sink = sink.fresh()
        vc.listen(sink)
        self._sinks[guild.id] = sink
        self._watch.setdefault(guild.id, dx.VoiceWatch()).reset()
        await asyncio.sleep(0.5)                 # let the voice state settle first
        await self._clear_server_voice_flags(vc, tag="join")
        self._refresh_roster(vc)
        self.bot.loop.create_task(self._update_presence())
        return f"Joined {v_channel.name} and listening!"

    AUTO_JOIN_WAITS = (0, 10, 30, 90)

    async def _auto_join(self):
        """Into your voice channel at start-up. Discord's handshake sometimes times out: try again a few times."""
        if self.__dict__.get("_auto_joining"):          # on_ready repeats after a gateway reconnect
            return
        self._auto_joining = True
        try:
            for i, wait in enumerate(self.AUTO_JOIN_WAITS):
                await asyncio.sleep(wait)
                if getattr(self.signals, "terminate", False):
                    return
                try:
                    channel = self.bot.get_channel(self.voice_channel_id) or await self.bot.fetch_channel(self.voice_channel_id)
                    if not isinstance(channel, discord.VoiceChannel) or channel.guild.id in self.connections:
                        return
                    left = getattr(channel.guild, "voice_client", None)
                    if left is not None:                # what a timed-out try leaves behind blocks the next one
                        await left.disconnect(force=True)
                    await self._join(channel.guild, channel)
                    hub_emit(self.signals, "discord", f"auto-connected to '{channel.name}'")
                    return
                except Exception as e:
                    last = i + 1 == len(self.AUTO_JOIN_WAITS)
                    hub_emit(self.signals, "discord",
                             f"auto-voice connection error: {type(e).__name__}{f': {e}' if str(e) else ''}"
                             + ("; giving up, use /join" if last else f"; trying again in {self.AUTO_JOIN_WAITS[i + 1]} s"),
                             level="error" if last else "warn")
        finally:
            self._auto_joining = False

    async def _leave(self, guild):
        vc = self.connections.get(guild.id)
        if vc is None:
            return "I'm not in a voice channel in this server."
        await vc.disconnect()
        del self.connections[guild.id]
        self._sinks.pop(guild.id, None)
        self._watch.pop(guild.id, None)
        self._clear_voice_context()
        self.bot.loop.create_task(self._update_presence())
        return "Left the voice channel. Bye~"

    async def _reconnect(self, guild, why="manual"):
        """Rebuild this server's voice connection from nothing: stop listening, disconnect,
        then join the same channel with a new voice client and a new sink (new DAVE
        decryptor, decoders and buffers; the loaded Whisper model is kept)."""
        if guild.id in self._reconnecting:
            return "Already reconnecting."
        vc = self.connections.get(guild.id)
        if vc is None:
            return "I'm not in a voice channel in this server."
        channel = vc.channel
        self._reconnecting.add(guild.id)
        hub_emit(self.signals, "discord", f"voice reconnect ({why}) in {channel}", level="warn")
        try:
            try:
                if hasattr(vc, "stop_listening"):
                    vc.stop_listening()
            except Exception:
                pass
            try:
                await vc.disconnect(force=True)
            except Exception as e:
                hub_emit(self.signals, "discord", f"disconnect before reconnect: {e}", level="warn")
            self.connections.pop(guild.id, None)
            await asyncio.sleep(1.0)
            try:
                await self._join(guild, channel)
            except Exception as e:
                hub_emit(self.signals, "discord", f"voice reconnect failed: {e}", level="error")
                return f"Couldn't rejoin {channel}: {e}"
            return f"Reconnected to {channel} with a fresh DAVE session."
        finally:
            self._reconnecting.discard(guild.id)

    async def _voice_watchdog(self):
        """Every VoiceWatch.CHECK_EVERY_S: reconnect a server's voice when she's gone deaf
        (DAVE drops) or the connection has stayed down."""
        import time as _t
        while not self.signals.terminate:
            await asyncio.sleep(dx.VoiceWatch.CHECK_EVERY_S)
            for gid, vc in list(self.connections.items()):
                if gid in self._reconnecting:
                    continue
                watch = self._watch.setdefault(gid, dx.VoiceWatch())
                sink = self._sinks.get(gid)
                s = sink.stats() if sink is not None else {}
                verdict = watch.check(vc.is_connected(), s.get("decrypt_ok", 0),
                                      s.get("decrypt_dropped", 0), _t.time())
                line = dx.drop_log_line(watch.window_pct, watch.window_frames,
                                        str(getattr(vc, "channel", "")), s.get("dave_resets", 0))
                if line:
                    hub_emit(self.signals, "discord", line[1], level=line[0])
                if verdict == "gave_up":
                    hub_emit(self.signals, "discord",
                             f"voice keeps failing in {vc.channel}; not reconnecting again this "
                             f"hour. Try !voice_reconnect or restart.", level="error")
                elif verdict:
                    detail = (f"DAVE drops {watch.window_pct}%" if verdict == "deaf"
                              else f"down {dx.VoiceWatch.DOWN_S:.0f} s")
                    self.bot.loop.create_task(self._reconnect(vc.guild, why=detail))

    async def _clear_server_voice_flags(self, vc, tag=""):
        """Clear server-mute and server-deafen that would silently drop
        outgoing audio."""
        try:
            guild = vc.guild
            me = guild.me
            if me is None:
                try:
                    me = await guild.fetch_member(self.bot.user.id)
                except Exception as e:
                    hub_emit(self.signals, "discord",
                             f"couldn't fetch own member ({tag}): {e}",
                             level="warn")
                    return
            state = me.voice
            if state is None:
                return
            if state.mute or state.deaf:
                hub_emit(
                    self.signals, "discord",
                    f"bot was server-"
                    f"{'muted' if state.mute else 'deafened'} ({tag}); "
                    f"clearing...", level="warn"
                )
                try:
                    await me.edit(mute=False, deafen=False)
                    hub_emit(self.signals, "discord",
                             "cleared server mute/deafen")
                except Exception as e:
                    hub_emit(self.signals, "discord",
                             f"failed to clear mute/deafen: {e}",
                             level="error")
        except Exception as e:
            hub_emit(self.signals, "discord",
                     f"voice flag check failed ({tag}): {e}", level="warn")

    def _dump_voice_state(self, vc, tag=""):
        """Return a multiline string of the bot's current voice state."""
        try:
            guild = vc.guild
            me = guild.me
            vstate = me.voice if me else None
            ssrc = getattr(vc, "ssrc", None)
            conn = getattr(vc, "_connection", None)
            lines = [
                f"─── voice state ({tag}) ───",
                f"  channel:     {vc.channel}",
                f"  connected:   {vc.is_connected()}",
                f"  playing:     {vc.is_playing()}",
                f"  paused:      {vc.is_paused()}",
                f"  ssrc:        {ssrc}",
            ]
            if vstate is not None:
                lines += [
                    f"  self_mute:   {vstate.self_mute}",
                    f"  self_deaf:   {vstate.self_deaf}",
                    f"  server_mute: {vstate.mute}",
                    f"  server_deaf: {vstate.deaf}",
                    f"  suppress:    {vstate.suppress}",
                ]
            dave_status = "n/a"
            if conn is not None:
                sess = getattr(conn, "dave_session", None)
                if sess is not None:
                    try:
                        dave_status = (
                            f"ready={sess.ready} v{sess.protocol_version}"
                        )
                    except Exception as e:
                        dave_status = f"unreadable ({e})"
            lines.append(f"  dave:        {dave_status}")
            return "\n".join(lines)
        except Exception as e:
            return f"[voice_debug] dump failed: {e}"

    def _refresh_roster(self, vc):
        """Rebuild the roster for the given voice client and push it to
        signals.voice_context. Called on connect and on every
        voice_state_update event."""
        try:
            members = []
            for m in vc.channel.members:
                members.append({
                    "id": str(m.id),
                    "display_name": m.display_name,
                    "is_bot": bool(m.bot),
                })
            members.sort(key=lambda x: (x["is_bot"], x["display_name"].lower()))
            self._roster[vc.guild.id] = members
            self._push_voice_context(vc)
        except Exception as e:
            hub_emit(self.signals, "discord",
                     f"roster refresh failed: {e}", level="warn")

    def _push_voice_context(self, vc):
        """Write the current voice context to signals. Always assigns a
        fresh dict — never mutates in place — so the prompter thread
        reads a consistent snapshot."""
        try:
            members = self._roster.get(vc.guild.id, [])
            humans = [m for m in members if not m["is_bot"]]
            from modules import company
            alone = not company.others_in_voice(self.signals)
            self.signals.voice_context = {
                "active": True,
                "guild_name": vc.guild.name,
                "guild_id": str(vc.guild.id),
                "channel_name": vc.channel.name,
                "roster": members,
                "human_count": len(humans),
                "mode": "group" if len(humans) > 1 else "solo",
            }
            if alone and company.others_in_voice(self.signals):      # somebody joined: what you two talked about stays with you
                from modules import director, duo
                duo.stop(end_session=True)
                director.SCENE.reset()
            names = ", ".join(m["display_name"] for m in members) or "(nobody)"
            hub_emit(self.signals, "discord",
                     f"voice roster: {len(humans)} human(s) — {names}")
        except Exception as e:
            hub_emit(self.signals, "discord",
                     f"voice context push failed: {e}", level="warn")

    def _clear_voice_context(self):
        self.signals.voice_context = None
        self.signals.last_voice_speaker = None

    async def run(self):
        logging.getLogger("discord.gateway").setLevel(logging.CRITICAL)
        logging.getLogger("discord.player").setLevel(logging.CRITICAL)
        logging.getLogger("discord.client").setLevel(logging.CRITICAL)
        logging.getLogger("discord.voice_client").setLevel(logging.CRITICAL)
        logging.getLogger("discord.http").setLevel(logging.WARNING)
        logging.getLogger("discord.ext.voice_recv").setLevel(logging.CRITICAL)

        if self.audio_mode not in ("discord", "both"):
            print("\033[90mDISCORD: Skipped (Local PC Only mode selected)\033[0m")
            while not self.signals.terminate:
                await asyncio.sleep(1.0)
            return

        try:
            _dave_preflight()
            hub_emit(self.signals, "discord",
                     "preflight OK — receive path is wired")
        except RuntimeError as e:
            hub_emit(self.signals, "discord",
                     f"PREFLIGHT FAILED: {e}", level="error")
            print(f"\033[91mDAVE PREFLIGHT FAILED: {e}\033[0m")

        intents = discord.Intents.default()
        intents.message_content = True
        intents.voice_states = True
        intents.guilds = True

        self.bot = commands.Bot(command_prefix="!", intents=intents)

        @self.bot.event
        async def on_ready():
            print(f"\033[92mDISCORD: {self.bot.user} is online and ready.\033[0m")
            hub_emit(self.signals, "discord",
                     f"{self.bot.user} is online and ready")
            
            self.signals.discord_ready = True
            self.signals.discord_state, self.signals.discord_detail = "ready", ""

            # Who "you" are, so PC + Discord mode can tell when you're in her voice channel.
            owner = os.getenv("DISCORD_OWNER_ID", "").strip()
            if not owner:
                try:
                    app = await self.bot.application_info()
                    owner = str(app.team.owner_id if app.team else app.owner.id)
                except Exception:
                    owner = ""
            self.signals.discord_owner_id = owner

            # Approve / Deny / Cancel buttons for Lumi's approval cards, DM to the owner only
            # (modules/discord_approval_bridge.py; LUMI_DISCORD_APPROVALS=0 turns it off)
            if getattr(self, "_approval_bridge", None) is None:
                try:
                    from modules import discord_approval_bridge
                    self._approval_bridge = discord_approval_bridge.attach(self.bot, owner) or False
                except Exception as e:
                    self._approval_bridge = False
                    print(f"DISCORD: approval buttons not attached: {e}")

            self.bot.loop.create_task(self._tts_playback_loop())
            self.bot.loop.create_task(self._tts_listener_loop())
            self.bot.loop.create_task(self._shutdown_watchdog())
            self.bot.loop.create_task(self._presence_loop())
            if not self._watchdog_on:             # on_ready repeats after a gateway reconnect
                self._watchdog_on = True
                self.bot.loop.create_task(self._voice_watchdog())

            if not self._synced:
                # Per-server sync shows the slash commands at once (a global sync takes up to an hour).
                self._synced = True
                for g in self.bot.guilds:
                    try:
                        self.bot.tree.copy_global_to(guild=g)
                        await self.bot.tree.sync(guild=g)
                    except Exception as e:
                        hub_emit(self.signals, "discord",
                                 f"slash command sync failed in {g.name}: {e}", level="warn")
                hub_emit(self.signals, "discord",
                         f"slash commands ready in {len(self.bot.guilds)} server(s)")

            if self.voice_channel_id:
                self.bot.loop.create_task(self._auto_join())

        @self.bot.event
        async def on_message(message):
            if message.author.bot:          # herself and other bots: never a loop
                return

            if message.content.startswith(self.bot.command_prefix):
                await self.bot.process_commands(message)
                return

            photos = dx.photo_attachments(message.attachments)
            raw_text = message.content or ""
            if photos and not _re.sub(r"<@!?\d+>", "", raw_text).strip():
                raw_text = f"{raw_text} {dx.PHOTO_ONLY_TEXT}".strip()     # a photo with no words
            content = dx.addressed_text(
                raw_text,
                channel_id=message.channel.id,
                home_channel_id=int(os.getenv("DISCORD_CHANNEL_ID", 0) or 0),
                bot_id=self.bot.user.id,
                mentioned_ids=[u.id for u in message.mentions],
                is_dm=message.guild is None,
            )
            if content is None:
                return

            user_name = message.author.display_name
            if not self._admit(message.author.id, user_name, content):
                return
            attachments = None
            if photos:
                async with message.channel.typing():
                    attachments = await self._read_photos(photos)
            self._hand_to_lumi(message.author.id, user_name, content,
                               {"channel_id": message.channel.id, "message_id": message.id,
                                "interaction": None},
                               typing_channel=message.channel, attachments=attachments)

        @self.bot.event
        async def on_voice_state_update(member, before, after):
            # Refresh rosters when anyone joins/leaves/moves in a guild
            # we're actively connected to.
            for vc in list(self.connections.values()):
                if not vc.is_connected():
                    continue
                if member.guild.id != vc.guild.id:
                    continue
                self._refresh_roster(vc)
                self.bot.loop.create_task(self._update_presence())

        # ─── Voice commands ────────────────────────────────────────

        @self.bot.command(name="join")
        async def join(ctx):
            if not ctx.author.voice:
                return await ctx.send("You're not in a voice channel right now.")
            await ctx.send(await self._join(ctx.guild, ctx.author.voice.channel))

        @self.bot.command(name="leave")
        async def leave(ctx):
            await ctx.send(await self._leave(ctx.guild))

        @self.bot.command(name="voice_reconnect")
        async def voice_reconnect(ctx):
            if ctx.guild is None:
                return await ctx.send("Use this in a server.")
            import time as _t
            self._watch.setdefault(ctx.guild.id, dx.VoiceWatch()).manual(_t.time())
            await ctx.send(await self._reconnect(ctx.guild, why=f"!voice_reconnect by {ctx.author.display_name}"))

        # ─── Slash commands ────────────────────────────────────────

        tree = self.bot.tree

        @tree.command(name="join", description="Lumi joins your voice channel and listens")
        async def slash_join(inter: discord.Interaction):
            voice = getattr(inter.user, "voice", None)
            if inter.guild is None or not voice or not voice.channel:
                return await inter.response.send_message("Hop into a voice channel first!", ephemeral=True)
            await inter.response.defer(thinking=True)
            await inter.followup.send(await self._join(inter.guild, voice.channel))

        @tree.command(name="leave", description="Lumi leaves the voice channel")
        async def slash_leave(inter: discord.Interaction):
            if inter.guild is None:
                return await inter.response.send_message("That only works in a server.", ephemeral=True)
            await inter.response.defer(thinking=True)
            await inter.followup.send(await self._leave(inter.guild))

        @tree.command(name="ask", description="Ask Lumi something")
        @discord.app_commands.describe(question="What do you want to ask her?")
        async def slash_ask(inter: discord.Interaction, question: str):
            question = (question or "").strip()[:1500]
            name = getattr(inter.user, "display_name", inter.user.name)
            if inter.guild is None:
                return await inter.response.send_message("Ask me in a server channel~", ephemeral=True)
            if not question or not self._admit(inter.user.id, name, question):
                return await inter.response.send_message("Not right now. Try again in a minute.", ephemeral=True)
            await inter.response.defer(thinking=True)     # "Lumi is thinking…"
            self._hand_to_lumi(inter.user.id, name, question,
                               {"channel_id": inter.channel_id, "message_id": None,
                                "interaction": inter, "question": question, "asker": name})

        @tree.command(name="mood", description="How is Lumi feeling?")
        async def slash_mood(inter: discord.Interaction):
            try:
                from modules import mood_engine
                snap = mood_engine.shared().snapshot()
            except Exception:
                snap = {}
            tag = self._last_mood
            emb = discord.Embed(
                title=f"{dx.reaction_for(tag) or '✨'} Lumi is feeling {tag or 'fine'}",
                colour=discord.Colour.from_str("#5CF2D2"))
            for key, label in (("energy", "Energy"), ("curiosity", "Curiosity"),
                               ("smugness", "Smugness"), ("annoyance", "Annoyance")):
                if key in snap:
                    v = max(0, min(100, int(round(float(snap[key])))))
                    bar = "█" * (v // 10) + "░" * (10 - v // 10)
                    emb.add_field(name=label, value=f"`{bar}` {v}", inline=False)
            await inter.response.send_message(embed=emb)

        @tree.command(name="think", description="How hard Lumi thinks: low (fast), medium or high (deep)")
        @app_commands.choices(level=[app_commands.Choice(name=n, value=n)
                                     for n in ("low", "medium", "high")])
        async def slash_think(inter: discord.Interaction,
                              level: Optional[app_commands.Choice[str]] = None):
            perms = getattr(inter.user, "guild_permissions", None)
            reply = dx.thinking_reply(level.value if level else "",
                                      can_change=bool(perms and perms.manage_guild))
            await inter.response.send_message(reply, ephemeral=level is None)

        @tree.command(name="nowplaying", description="What's playing on Lumi's Spotify")
        async def slash_nowplaying(inter: discord.Interaction):
            await inter.response.defer(thinking=True)
            self._track_at = 0.0
            t = await asyncio.to_thread(self._now_playing_cached)
            if not t or not t.get("title"):
                return await inter.followup.send("Nothing's playing right now 🎧")
            emb = discord.Embed(title=t["title"], url=t.get("url") or None,
                                description=t.get("artists") or "",
                                colour=discord.Colour.from_str("#1DB954"))
            if t.get("album"):
                emb.add_field(name="Album", value=t["album"], inline=True)
            emb.add_field(name="Status", value="▶ playing" if t.get("playing") else "⏸ paused", inline=True)
            if t.get("art"):
                emb.set_thumbnail(url=t["art"])
            emb.set_footer(text="🎧 on Lumi's Spotify")
            await inter.followup.send(embed=emb)

        # ─── Diagnostics ───────────────────────────────────────────

        @self.bot.command(name="ping")
        async def ping(ctx):
            await ctx.send(f"Pong! {round(self.bot.latency * 1000)}ms")

        @self.bot.command(name="think")
        async def think(ctx, *, level: str = ""):
            perms = getattr(ctx.author, "guild_permissions", None)
            await ctx.send(dx.thinking_reply(level, can_change=bool(perms and perms.manage_guild)))

        @self.bot.command(name="voice_debug")
        async def voice_debug(ctx):
            if ctx.guild.id not in self.connections:
                return await ctx.send("Not connected to a voice channel.")
            vc = self.connections[ctx.guild.id]
            state_dump = self._dump_voice_state(vc, tag="!voice_debug")

            me = ctx.guild.me
            st = me.voice
            lines = [
                f"ssrc={getattr(vc, 'ssrc', None)} playing={vc.is_playing()}",
                f"self_mute={st.self_mute} self_deaf={st.self_deaf}",
                f"server_mute={st.mute} server_deaf={st.deaf} suppress={st.suppress}",
            ]
            sink = self._sinks.get(ctx.guild.id)
            if sink is not None:
                s = sink.stats()
                lines.append(
                    f"frames_in={s['frames_in']} decoded={s['decoded']} "
                    f"dave_ok={s['decrypt_ok']} dave_dropped={s['decrypt_dropped']} "
                    f"dave_frame_drop_pct={s['dave_frame_drop_pct']} dave_resets={s['dave_resets']} "
                    f"passthrough={s['passthrough']} opus_failed={s['opus_failed']}"
                )
                lines.append(
                    f"speaking_now={s['speaking_now']} "
                    f"users={len(s['active_users'])}"
                )
            await ctx.send("```" + "\n".join(lines) + "```")

        @self.bot.command(name="voice_stats")
        async def voice_stats(ctx):
            sink = self._sinks.get(ctx.guild.id)
            if sink is None:
                return await ctx.send("No sink attached.")
            s = sink.stats()
            text = (
                f"frames_in={s['frames_in']}  decoded={s['decoded']}  "
                f"dave_ok={s['decrypt_ok']}  dave_drop={s['decrypt_dropped']}  "
                f"dave_frame_drop_pct={s['dave_frame_drop_pct']}  "
                f"opus_fail={s['opus_failed']}  speaking={s['speaking_now']}"
            )
            await ctx.send(f"```{text}```")

        @self.bot.command(name="test_play")
        async def test_play(ctx):
            if ctx.guild.id not in self.connections:
                return await ctx.send("Use !join first.")
            vc = self.connections[ctx.guild.id]
            if not vc.is_connected():
                return await ctx.send("Not connected.")

            # Write the test tone into data/ so it doesn't clutter the
            # repo root, and so it's covered by the data/* gitignore.
            path = os.path.join(DATA_ROOT, "test_tone.wav")
            _generate_tone_wav(path, freq_hz=440.0, duration_s=2.0)

            if vc.is_playing():
                vc.stop()

            finished = asyncio.Event()

            def _after(error):
                if error:
                    hub_emit(self.signals, "discord",
                             f"test_play error: {error}", level="error")
                self.bot.loop.call_soon_threadsafe(finished.set)

            vc.play(discord.FFmpegPCMAudio(path), after=_after)
            await ctx.send("Playing test tone. Hear it?")
            await finished.wait()

        token = (os.getenv('DISCORD_BOT_TOKEN') or os.getenv('DISCORD_TOKEN') or "").strip()
        if not token:
            self._start_failed("no DISCORD_BOT_TOKEN in .env, so she can't join Discord.")
            return
        self.signals.discord_configured = True      # what /api/status and Connections show
        try:
            await self.bot.start(token)
        except discord.LoginFailure:
            self._start_failed(
                "Discord rejected the bot token (401). Open the Developer Portal > your app > Bot, "
                "press Reset Token and put the new one in .env as DISCORD_BOT_TOKEN, then restart.")
        except discord.PrivilegedIntentsRequired:
            self._start_failed(
                "the bot needs the Message Content and Server Members intents. Turn them on in the "
                "Developer Portal > your app > Bot > Privileged Gateway Intents, then restart.")
        except RuntimeError as e:
            if "Session is closed" not in str(e):
                print(f"\033[91mDISCORD: {e}\033[0m")
        except Exception as e:
            self._start_failed(f"couldn't start: {type(e).__name__}: {e}")

    def _start_failed(self, msg):
        print(f"\033[91mDISCORD: {msg}\033[0m")
        self.signals.discord_state, self.signals.discord_detail = "error", msg
        try:
            hub_emit(self.signals, "discord", msg, level="error")
        except Exception:
            pass

    async def _shutdown_watchdog(self):
        while not getattr(self.signals, 'terminate', False):
            await asyncio.sleep(0.1)

        if self.connections:
            hub_emit(self.signals, "discord",
                     "terminate signal — disconnecting from voice")
            for vc in list(self.connections.values()):
                if vc and vc.is_connected():
                    try:
                        await vc.disconnect()
                    except Exception:
                        pass
            self.connections.clear()
            self._sinks.clear()
            self._watch.clear()
            self._clear_voice_context()

        if self.bot and not self.bot.is_closed():
            await self.bot.close()

    def send_to_discord(self, text, user_id=None, speaker=None):
        """Send her reply where the message came from: a reply to it (with a mood reaction),
        or the /ask follow-up. Mood tags come off the text; the reaction carries the mood.
        speaker "shadow" is Lux: her server emoji (lux_<mood>) if it has them, and now and then her sticker."""
        if not self.bot or not text:
            return
        payload_text = str(text)

        async def _send():
            route = self._route or {}
            self._route = None
            mood = dx.mood_of(payload_text)
            if mood:
                self._last_mood = mood
            chunks = dx.split_message(dx.for_discord(payload_text))
            emoji = dx.reaction_for(mood)
            lux = speaker == "shadow"
            sticker = dx.lux_sticker_file(mood, payload_text) if lux else None
            try:
                inter = route.get("interaction")
                if inter is not None:
                    head = f"> **{route.get('asker', 'someone')}** asked: {route.get('question', '')[:300]}\n"
                    for i, chunk in enumerate(chunks):
                        body = (head + (f"{emoji} " if emoji else "") + chunk) if i == 0 else chunk
                        await inter.followup.send(body[:dx.DISCORD_LIMIT])
                    return

                channel_id = route.get("channel_id") or int(os.getenv("DISCORD_CHANNEL_ID", 0) or 0)
                if not channel_id:
                    return
                channel = self.bot.get_channel(channel_id) or await self.bot.fetch_channel(channel_id)
                if not channel:
                    return
                original = None
                message_id = route.get("message_id")
                if message_id:
                    try:
                        original = await channel.fetch_message(message_id)
                    except Exception:
                        original = None
                if lux:                              # her own emoji, once uploaded to the server
                    emojis = getattr(getattr(channel, "guild", None), "emojis", None) or ()
                    own = next((e for e in emojis if e.name == dx.lux_art(mood)), None)
                    emoji = own or emoji
                for i, chunk in enumerate(chunks):
                    if i == 0 and original is not None:
                        await original.reply(chunk)
                    elif i == 0 and user_id:
                        await channel.send(f"<@{user_id}> {chunk}")
                    else:
                        await channel.send(chunk)
                if sticker:
                    try:
                        await channel.send(file=discord.File(sticker))
                    except Exception:                # no permission to attach files
                        pass
                if emoji and original is not None:
                    try:
                        await original.add_reaction(emoji)
                    except Exception:
                        pass
            except Exception as e:
                hub_emit(self.signals, "discord", f"send error: {e}", level="error")
            finally:
                if self._reply_event is not None:
                    self._reply_event.set()

        if self.bot and self.bot.loop:
            asyncio.run_coroutine_threadsafe(_send(), self.bot.loop)

    def stop_voice(self):
        """Barge-in: drop queued voice clips and stop the one playing."""
        if not self.bot:
            return

        async def _stop():
            while not self._tts_queue.empty():
                try:
                    self._tts_queue.get_nowait()
                except Exception:
                    break
            for vc in list(self.connections.values()):
                if vc and vc.is_playing():
                    vc.stop()

        try:
            asyncio.run_coroutine_threadsafe(_stop(), self.bot.loop)
        except Exception:
            pass

    def play_audio_in_voice(self, audio_bytes):
        if not self.bot:
            return

        async def _enqueue():
            await self._tts_queue.put(audio_bytes)

        try:
            asyncio.run_coroutine_threadsafe(_enqueue(), self.bot.loop)
        except Exception as e:
            hub_emit(self.signals, "discord",
                     f"enqueue failed: {type(e).__name__}: {e}",
                     level="error")

    async def _tts_listener_loop(self):
        while not self.signals.terminate:
            if getattr(self.signals, 'discord_tts_ready', False):
                audio_bytes = getattr(self.signals, 'discord_tts_bytes', None)
                if audio_bytes:
                    self.play_audio_in_voice(audio_bytes)
                self.signals.discord_tts_ready = False
            await asyncio.sleep(0.1)

    async def _tts_playback_loop(self):
        while not self.signals.terminate:
            try:
                audio_bytes = await self._tts_queue.get()
            except Exception:
                continue

            if not self.connections:
                continue

            vc = list(self.connections.values())[0]
            if not vc or not vc.is_connected():
                continue

            if vc.is_playing():
                vc.stop()

            idx = next(self._tts_file_counter) % 2
            # Temp playback files go under data/ so they're gitignored
            # along with everything else the app writes at runtime.
            filename = os.path.join(DATA_ROOT, f"temp_discord_audio_{idx}.wav")

            def _write(path=filename, data=audio_bytes):
                with open(path, "wb") as f:
                    f.write(data)
            try:
                # Off Discord's loop, so a long clip doesn't delay its heartbeat.
                await asyncio.get_running_loop().run_in_executor(None, _write)
            except Exception as e:
                hub_emit(self.signals, "discord",
                         f"file write failed: {e}", level="error")
                continue

            finished = asyncio.Event()

            def _after(error, _finished=finished):
                if error:
                    hub_emit(self.signals, "discord",
                             f"playback error: {error}", level="error")
                self.bot.loop.call_soon_threadsafe(_finished.set)

            try:
                vc.play(discord.FFmpegPCMAudio(filename), after=_after)
            except Exception as e:
                hub_emit(self.signals, "discord",
                         f"vc.play() raised: {type(e).__name__}: {e}",
                         level="error")
                continue

            await finished.wait()