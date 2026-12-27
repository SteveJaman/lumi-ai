# Lumi 1.0.1
December 14, 2026

This update closes a security hole in the Minecraft bot, fixes Discord voice and adds Lite Mode for smaller PCs.

## Security
- The Minecraft bot only accepts commands from Lumi.

## Chat
- Every message is kept, and **Load older messages** brings them back.
- Lumi reads the last 30 messages instead of 10.

## Voice
- A cough or short noise no longer cuts her off. She stops after 1.2 seconds of speech, or at once on "wait" or "stop".
- She starts speaking as soon as the first part of a sentence is ready.

## Avatar
- Her web avatar appears in the chat while VTube Studio is closed.

## Lite Mode
- One small model for everything, for graphics cards under 6 GB and the Raspberry Pi ([guide](../lite-mode.md)).

## Bug fixes
- Discord voice stopped hearing you after a reconnect.
- Lumi saved her own words as memories about you.
- Messages could appear twice in the web chat.

[Technical details](https://github.com/SteveJaman/lumi-ai/blob/v1.0.1/RELEASE_NOTES_v1.0.1.md)
