"""The parts of Lumi's Discord presence that don't need a Discord connection.

modules/discordClient.py uses these; keeping them here lets them be tested without discord.py:

- mood_of / reaction_for: the mood tag of a reply ("[happy] ...") and the emoji she reacts with
- for_discord: the reply text as Discord shows it (mood tags removed; the reaction carries them)
- addressed_text: whether a message is for her (her channel, or an @mention elsewhere) and its
  text without the mention
- presence_for: her status line (in voice, listening to Spotify, thinking, or her mood)
- split_message: Discord's 2000-character limit, split on line breaks where possible
- photo_attachments: the photos on a message that she reads with the vision model
- thinking_reply: her answer to `!think` (only server managers may change the level)
"""

from __future__ import annotations

import hashlib
import os
import re
from typing import Iterable, List, Optional, Tuple

# The emoji she reacts with for each mood tag. Tags not listed get no reaction.
MOOD_EMOJI = {
    "happy": "😊", "delighted": "😄", "excited": "🤩", "satisfied": "😌", "grateful": "🥰",
    "proud": "😤", "confident": "😎", "hopeful": "🤞", "optimistic": "🌤️",
    "calm": "🍵", "relaxed": "😌", "soft tone": "🌙", "whispering": "🤫",
    "curious": "🧐", "surprised": "😮", "gasping": "😲", "confused": "😵‍💫",
    "uncertain": "🤔", "doubtful": "🤨",
    "sarcastic": "😏", "smug": "😏", "disdainful": "🙄", "contemptuous": "🙄", "indifferent": "😐",
    "sad": "🥺", "unhappy": "😞", "disappointed": "😞", "lonely": "🫂", "moved": "🥹",
    "crying loudly": "😭", "sobbing": "😭", "nostalgic": "🌅", "regretful": "😔",
    "angry": "😠", "upset": "😣", "frustrated": "😤", "annoyed": "😒",
    "nervous": "😬", "anxious": "😰", "worried": "😟", "scared": "😨", "embarrassed": "😳",
    "sympathetic": "🫶", "compassionate": "🫶", "empathetic": "🫶",
    "bored": "🥱", "sleepy": "😴", "yawning": "🥱", "sighing": "😮‍💨",
    "laughing": "😂", "chuckling": "😆", "determined": "💪", "shouting": "📢",
}

# Words for her status line ("Feeling curious").
_STATUS_WORD = {"smug": "smug", "sarcastic": "a bit smug", "bored": "bored", "sleepy": "sleepy",
                "yawning": "sleepy", "chuckling": "giggly", "laughing": "giggly"}

_STICKER_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "assets", "branding", "discord", "stickers")

_TAG = re.compile(r"\[([^\]\n]{1,40})\]")
_KNOWN = set(MOOD_EMOJI) | {"break", "long-break", "emphasis", "in a hurry tone", "screaming",
                             "panting", "groaning", "snoring", "clear throat", "guilty", "ashamed",
                             "jealous", "envious", "pessimistic", "resigned", "hysterical",
                             "depressed", "disgusted", "audience laughing", "background laughter"}

DISCORD_LIMIT = 2000


def mood_of(text: str) -> Optional[str]:
    """The first mood tag in a reply, lower-cased, or None."""
    for m in _TAG.finditer(text or ""):
        tag = m.group(1).strip().lower()
        if tag in _KNOWN:
            return tag
    return None


def reaction_for(tag: Optional[str]) -> Optional[str]:
    return MOOD_EMOJI.get((tag or "").lower())


# Lux's pictures (assets/branding/discord, "lux_<mood>"): the mood tags that have one.
_LUX_MOODS = {
    # The Alt Rig pack (docs/art-pack.md) first: a tag in two groups takes the first one.
    "angry": ("angry", "shouting", "screaming"),
    "sad": ("sad", "depressed", "lonely", "disappointed", "regretful", "sobbing", "unhappy"),
    "love": ("moved", "sympathetic", "compassionate", "empathetic"),
    "surprised": ("surprised", "gasping"),
    "confused": ("confused",),
    "neutral": ("calm", "indifferent"),
    # The older moods, kept so servers that already use those pictures still get them.
    "happy": ("happy", "delighted", "excited", "grateful", "hopeful", "optimistic"),
    "laughing": ("laughing", "chuckling"),
    "smug": ("confident", "proud", "sarcastic", "satisfied", "smug"),
    "curious": ("curious", "uncertain"),
    "thinking": ("doubtful", "determined"),
    "annoyed": ("frustrated", "upset", "disdainful", "contemptuous", "disgusted", "annoyed"),
    "sleepy": ("bored", "yawning", "snoring", "relaxed", "sleepy"),
    "flustered": ("embarrassed", "nervous", "ashamed"),
}


def lux_art(tag: Optional[str]) -> Optional[str]:
    """The name of Lux's picture for a mood tag ("lux_smug"), or None."""
    for name, tags in _LUX_MOODS.items():
        if (tag or "").lower() in tags:
            return f"lux_{name}"
    return None


def lux_sticker_file(tag: Optional[str], reply: str) -> Optional[str]:
    """The sticker picture to send with one of her replies: about one tagged reply in three,
    chosen by the text itself (as the web chat does)."""
    name = lux_art(tag)
    if not name or hashlib.sha1((reply or "").encode("utf-8")).digest()[0] % 3:
        return None
    path = os.path.join(_STICKER_DIR, f"{name}.png")
    return path if os.path.isfile(path) else None


def for_discord(text: str) -> str:
    """The reply without its mood and voice tags, tidied; the original text if nothing is left."""
    out = _TAG.sub(lambda m: "" if m.group(1).strip().lower() in _KNOWN else m.group(0), text or "")
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r" +([,.!?…])", r"\1", out)
    out = "\n".join(line.strip() for line in out.splitlines())
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out or (text or "").strip()


def addressed_text(content: str, *, channel_id: int, home_channel_id: int, bot_id: int,
                   mentioned_ids: Iterable[int], is_dm: bool = False) -> Optional[str]:
    """The message's text if it's for her, else None.

    For her: anything in her home channel, or an @mention of her in any other channel of a
    server she's in. Direct messages are not answered. The mention itself is taken out."""
    if is_dm:
        return None
    mentioned = bot_id in set(mentioned_ids or ())
    if not (home_channel_id and channel_id == home_channel_id) and not mentioned:
        return None
    text = re.sub(rf"<@!?{int(bot_id)}>", "", content or "").strip() if bot_id else (content or "").strip()
    return text or None


PHOTO_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".heic")
PHOTO_MAX_BYTES = 12 * 1024 * 1024
PHOTO_MAX_COUNT = 3
PHOTO_ONLY_TEXT = "(sent a photo)"


def photo_attachments(attachments) -> list:
    """The attachments of a Discord message that are photos she should look at: images by
    type or extension, at most PHOTO_MAX_BYTES each and PHOTO_MAX_COUNT in all."""
    out = []
    for a in attachments or ():
        ctype = str(getattr(a, "content_type", "") or "").lower()
        name = str(getattr(a, "filename", "") or "").lower()
        size = int(getattr(a, "size", 0) or 0)
        if not (ctype.startswith("image/") or name.endswith(PHOTO_EXTS)):
            continue
        if size <= 0 or size > PHOTO_MAX_BYTES:
            continue
        out.append(a)
        if len(out) >= PHOTO_MAX_COUNT:
            break
    return out


def presence_for(*, thinking: bool = False, voice_humans: int = 0, voice_channel: str = "",
                 track: Optional[dict] = None, mood: Optional[str] = None) -> Tuple[str, str]:
    """(kind, text) for her Discord status. kind is one of: playing, listening, custom.

    Priority: thinking, in voice, Spotify playing, her mood, idle."""
    if thinking:
        return "custom", "💭 thinking…"
    if voice_humans > 0:
        who = "1 person" if voice_humans == 1 else f"{voice_humans} people"
        where = f" in #{voice_channel}" if voice_channel else ""
        return "custom", f"🎙️ in voice with {who}{where}"[:128]
    if track and track.get("playing") and track.get("title"):
        artists = track.get("artists") or ""
        return "listening", (f"{track['title']} — {artists}" if artists else track["title"])[:128]
    if mood:
        word = _STATUS_WORD.get(mood, mood)
        emoji = reaction_for(mood) or "✨"
        return "custom", f"{emoji} feeling {word}"[:128]
    return "custom", "✨ hanging out"


def split_message(text: str, limit: int = DISCORD_LIMIT - 100) -> List[str]:
    """Split text into chunks under the limit, preferring line breaks, then spaces."""
    text = (text or "").strip()
    chunks: List[str] = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 3:
            cut = text.rfind(" ", 0, limit)
        if cut < limit // 3:
            cut = limit
        chunks.append(text[:cut].rstrip())
        text = text[cut:].strip()
    if text:
        chunks.append(text)
    return chunks


def thinking_reply(arg: str, *, can_change: bool) -> str:
    """Her answer to `!think [low|medium|high]` or `/think` on Discord. Anyone may ask the
    level; only people who can manage the server may change it (it applies to everyone)."""
    from modules import thinking_level
    arg = (arg or "").strip()
    if arg and not can_change:
        return thinking_level.describe() + ". Only people who can manage this server can change it."
    return thinking_level.command(arg)


# ─── voice health (v1.0.1) ────────────────────────────────────────
# DAVE drop rate over a window, and when a voice connection should be rebuilt. Pure logic: the
# Discord client feeds it the sink's counters and the connection state every CHECK_EVERY_S.

def drop_pct(ok: int, dropped: int) -> float:
    """Share of DAVE frames that failed to decrypt, 0-100 (0 with no frames)."""
    total = max(0, ok) + max(0, dropped)
    return round(100.0 * max(0, dropped) / total, 1) if total else 0.0


LOG_DROP_PCT = 5.0       # a window with at least this many drops is logged...
WARN_DROP_PCT = 15.0     # ...as a warning from here


def drop_log_line(window_pct: float, frames: int, channel: str, resets: int = 0) -> Optional[Tuple[str, str]]:
    """(level, structured line) for the log when a window's DAVE drops are worth seeing, else None."""
    if frames <= 0 or window_pct < LOG_DROP_PCT:
        return None
    level = "warn" if window_pct >= WARN_DROP_PCT else "info"
    return level, (f"dave_frame_drop_pct={window_pct} window_frames={frames} "
                   f"dave_resets={resets} channel={channel!r}")


class VoiceWatch:
    """Says when to rebuild a voice connection: its DAVE drop rate stayed at or above
    DROP_PCT over BAD_WINDOWS windows of at least MIN_FRAMES frames each (she's deaf), or it
    has been disconnected for DOWN_S. At most MAX_PER_HOUR automatic reconnects an hour,
    COOLDOWN_S apart; then it gives up (says so once) until a manual !voice_reconnect."""

    CHECK_EVERY_S = 5.0
    MIN_FRAMES = 150          # 3 s of someone talking
    DROP_PCT = 80.0
    BAD_WINDOWS = 2
    DOWN_S = 15.0
    COOLDOWN_S = 60.0
    MAX_PER_HOUR = 3

    def __init__(self):
        self._last = (0, 0)
        self._bad = 0
        self._down_since: Optional[float] = None
        self._recent: List[float] = []
        self.gave_up = False
        self.window_pct = 0.0
        self.window_frames = 0       # frames in the window this check measured (0: none)

    def reset(self, ok: int = 0, dropped: int = 0) -> None:
        """A fresh connection: counters start over (the sink is new)."""
        self._last = (ok, dropped)
        self._bad = 0
        self._down_since = None
        self.window_pct = 0.0

    def manual(self, now: float) -> None:
        """!voice_reconnect: counts toward the hour, clears a give-up."""
        self._recent.append(now)
        self.gave_up = False

    def check(self, connected: bool, ok: int, dropped: int, now: float) -> Optional[str]:
        """'deaf' or 'down' when it's time to reconnect, 'gave_up' once when the hour's budget
        is spent, else None."""
        reason = None
        self.window_frames = 0
        if not connected:
            if self._down_since is None:
                self._down_since = now
            if now - self._down_since >= self.DOWN_S:
                reason = "down"
        else:
            self._down_since = None
            d_ok, d_drop = ok - self._last[0], dropped - self._last[1]
            if d_ok < 0 or d_drop < 0:            # counters went back: a new sink
                d_ok, d_drop = ok, dropped
            self._last = (ok, dropped)
            if d_ok + d_drop >= self.MIN_FRAMES:
                self.window_frames = d_ok + d_drop
                self.window_pct = drop_pct(d_ok, d_drop)
                self._bad = self._bad + 1 if self.window_pct >= self.DROP_PCT else 0
                if self._bad >= self.BAD_WINDOWS:
                    reason = "deaf"
        if reason is None:
            return None
        self._recent = [t for t in self._recent if now - t < 3600]
        if self._recent and now - self._recent[-1] < self.COOLDOWN_S:
            return None
        if len(self._recent) >= self.MAX_PER_HOUR:
            if self.gave_up:
                return None
            self.gave_up = True
            return "gave_up"
        self._recent.append(now)
        self._bad = 0
        self._down_since = None
        return reason
