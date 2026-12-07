"""Where Lumi's voice goes, and whether the PC mic listens, in PC + Discord ("both") mode.

When you (the bot's owner) are in the Discord voice channel she's in, you already hear her
and she already hears you through Discord. Playing her on the PC speakers as well would
echo, and the PC mic would pick your voice up a second time. So while you're in her voice
channel she speaks only in Discord and the PC mic pauses; when you leave, both come back.

Your Discord id comes from DISCORD_OWNER_ID, else the bot application's owner
(modules/discordClient.py sets signals.discord_owner_id when the bot starts).
"""

from __future__ import annotations


def owner_in_voice(signals) -> bool:
    """True when the owner is a member of the voice channel Lumi is in."""
    owner = str(getattr(signals, "discord_owner_id", "") or "")
    vc = getattr(signals, "voice_context", None) or {}
    if not owner or not vc.get("active"):
        return False
    return any(str(m.get("id")) == owner for m in vc.get("roster") or ())


def speech_route(mode: str, signals) -> str:
    """The audio mode for the next clip: 'both' narrows to 'discord' while you're in her VC."""
    if mode == "both" and owner_in_voice(signals):
        return "discord"
    return mode


def pc_mic_paused(signals) -> bool:
    """The PC mic pauses in 'both' mode while you're in her voice channel (Discord hears you)."""
    return getattr(signals, "audio_mode", "local") == "both" and owner_in_voice(signals)
