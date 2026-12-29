"""Joining your voice channel at start-up: a handshake that times out is tried again, a few times."""

import asyncio
from types import SimpleNamespace as NS

import pytest

discord = pytest.importorskip("discord")
from modules import discordClient as dc


class Channel(discord.VoiceChannel):
    def __init__(self):
        pass
    id, name = 5, "Lounge"
    guild = NS(id=9, voice_client=None)


def client(monkeypatch, fails):
    c = dc.DiscordClient.__new__(dc.DiscordClient)
    c.signals, c.voice_channel_id, c.connections, c.AUTO_JOIN_WAITS = NS(terminate=False), 5, {}, (0, 0, 0)
    c.bot, c.tries, said = NS(get_channel=lambda i: Channel()), [], []
    async def join(guild, channel):
        c.tries.append(channel.name)
        if len(c.tries) <= fails:
            raise asyncio.TimeoutError()
        c.connections[guild.id] = True
    c._join = join
    monkeypatch.setattr(dc, "hub_emit", lambda s, src, msg, level="info": said.append((level, msg)))
    return c, said


def test_a_timeout_is_tried_again(monkeypatch):
    c, said = client(monkeypatch, fails=1)
    asyncio.run(c._auto_join())
    assert len(c.tries) == 2 and said[0][0] == "warn" and "auto-connected" in said[-1][1]


def test_it_gives_up_and_says_how_to_join(monkeypatch):
    c, said = client(monkeypatch, fails=9)
    asyncio.run(c._auto_join())
    assert len(c.tries) == 3 and said[-1][0] == "error" and "/join" in said[-1][1]


def test_already_there_is_left_alone(monkeypatch):
    c, said = client(monkeypatch, fails=0)
    c.connections[9] = True
    asyncio.run(c._auto_join())
    assert c.tries == [] and said == []
