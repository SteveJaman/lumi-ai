# Karaoke

`!karaoke <song>` makes Lumi sing a rendered song from `Documents\Lumi Songs`, with the words
lit up in time on Lumi Island.

```
!karaoke              list the songs
!karaoke build green  sing the closest match
!karaoke stop
```

The web app's **Stage** page lists your songs with a Sing button and shows the lyrics live
while she sings; on Lumi Island, Media → **Karaoke** lists them too.

## Songs

A song is an audio file (`.flac`, `.wav`, `.ogg`, `.mp3`), e.g. exported from Synthesizer V or
ACE-Step, with a lyric file of the same name beside it:

- `.lrc`: `[mm:ss.xx]` per line; enhanced LRC `<mm:ss.xx>` per word lights each word; several
  stamps on one line repeat it (choruses); `[offset:+ms]` shifts everything.
- `.json`: `{"lines": [{"t": 12.5, "text": "…", "words": [{"t": 12.5, "w": "…"}]}]}`.

Without a lyric file the song still plays and the Island shows the title. `.mid`, `.svp` and
`.flp` project files are ignored: Lumi plays audio, she doesn't render projects. The folder is
found under OneDrive too; `LUMI_SONGS_DIR` points elsewhere.

## How it plays

The song goes on her own voice queue, after whatever she's saying, so her mouth follows the
vocal, it plays in Discord when she's in a voice channel, and talking over her (or
`!karaoke stop`) stops it. The Island gets `karaoke_start` (title, lines, start time, length)
and `karaoke_stop`, rests in a lyrics strip while she sings, and times the highlight itself.
Approvals still take over the Island first. Code: `modules/karaoke.py`.
