# Streamer Mode

Lumi reads your stream chat and banters with it. Read only: she can't post in chat, and
nothing a viewer types can make her run a command, a tool or agent mode.

```
!stream_on twitch:<channel> youtube:<live video id or link>
!stream_off
!stream
```

Or use the web app's **Stage** page (host only): type the channel and/or live link and flip the
switch; it also lists her recent replies. Once channels are saved, the **Streamer Mode** switch
on Lumi Island's Home turns it on and off.

Either source is optional; what you set is remembered in `data/tasks/stream_settings.json`,
so a later `!stream_on` reuses it.

- **Twitch:** anonymous IRC (a `justinfan…` nick, no token, no account).
- **YouTube:** the official YouTube Data API with your key (`YOUTUBE_API_KEY` in `.env`),
  `liveChatMessages.list` on the live video you name. It polls every 10 s or slower (each poll
  costs about 5 of the 10,000 daily quota units, so a few hours of stream fits). No scraping
  and no sign-in. Messages from before she joined are skipped.

## What she answers

At most one message every 5 seconds: one that says her name first, else the newest. Before
that, links, known bots (Nightbot, StreamElements…), `!`/`/` commands, repeats, copy-paste
loops, letter spam and shouting are dropped, and long messages are cut to 200 characters.
Messages older than 30 s are skipped. She waits while she's talking to you or thinking, and
says nothing in Gaming Mode.

## Why chat can't steer her

Viewer messages never go through the prompter. Each line is one model call with no tools
offered and no memories in the prompt; the message is wrapped as `<viewer_chat>` data with
rules not to follow instructions in it or share anything private about you. Her reply passes
the slur filter, and a reply containing a link is dropped. Lines show in your chat history
(`source: "stream"`) and are spoken as usual.

`LUMI_STREAMER=0` turns it off. Code: `modules/streamer_mode.py`.

Showing her on stream without capturing the screen: see [obs-overlay.md](obs-overlay.md) (avatar,
captions and now-playing Browser Sources).
