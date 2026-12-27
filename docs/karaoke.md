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

## Her own voice: re-sing a song from a voice sample

Give her a voice sample once, then any song with vocals, and she gets a karaoke track sung in
that voice: Demucs splits the vocals from the music, [Seed-VC](https://github.com/Plachtaa/seed-vc)
re-sings them in the sample's voice (same melody and timing, shifted by whole octaves if the
ranges differ), the two are mixed, and faster-whisper times the lyrics. The result is saved as
`<song> (Lumi voice).flac` + `.lrc` in the songs folder.

- **Stage page → Karaoke → Teach her a song:** *Add voice sample*, then *Add a song*. Progress shows there.
- **Chat (host only):** `!karaoke voice <audio file>`, `!karaoke add <audio file>`.
- **Sample:** 10 to 30 seconds of one voice with no music or effects (singing works best; the
  first 25 seconds are used). Use your own voice or one you have permission to use.
- **Lyrics:** an `.lrc`/`.json` beside the source file is used as is; otherwise the words are
  transcribed from the original singer and may be wrong in places. Edit the `.lrc` to fix them.
- **GPU:** Ollama's loaded models are released first (they reload on your next message), and
  nothing converts in Gaming Mode. One song at a time, a few minutes each.

### Duets, harmony and stems (v1.10.5)

```
!karaoke voice lux <audio file>          Lux's own sample, once
!karaoke add duet <audio file>           the two take the lines in turn and sing the chorus together
!karaoke add harmony <audio file>        a second voice a third above in the chorus, in the song's key
!karaoke add duet harmony stems <file>   all of it, and every part as a 24-bit WAV
```

- Lines that come back count as the chorus. Without one there is no harmony, unless you run `scripts/sing_convert.py` yourself with
  `--harmony --harmony-at 28.9-48` (seconds).
- The stems all start at zero: drag them into FL Studio at bar 1 and they line up. They are in `<song> (Lumi voice) stems`.
- Every song now follows the original singer's louds and softs, which the conversion used to flatten.
- A duet converts the vocals twice and a harmony twice more, so it takes that much longer.
- `scripts/sing_convert.py` is the whole pipeline; no new model and nothing trained.

### Installing the singing tools (once, about 5.5 GB)

They live outside Lumi's environment, in `~/lumi-singing` (`LUMI_SINGING_DIR`):

```powershell
git clone https://github.com/Plachtaa/seed-vc.git $HOME\lumi-singing\seed-vc
```

```powershell
py -3.10 -m venv $HOME\lumi-singing\venv
```

```powershell
& "$HOME\lumi-singing\venv\Scripts\python.exe" -m pip install torch==2.4.0 torchaudio==2.4.0 torchvision==0.19.0 --index-url https://download.pytorch.org/whl/cu121
```

```powershell
& "$HOME\lumi-singing\venv\Scripts\python.exe" -m pip install demucs==4.0.1 scipy==1.13.1 librosa==0.10.2 "huggingface-hub>=0.28.1,<1" munch==4.0.0 einops==0.8.0 descript-audio-codec==1.0.0 transformers==4.46.3 soundfile==0.12.1 numpy==1.26.4 hydra-core==1.3.2 pyyaml pydub==0.25.1 python-dotenv accelerate faster-whisper
```

The models download from Hugging Face on the first song. Seed-VC is GPL-3.0 and was archived
in April 2025, so it gets no more fixes. Code: `modules/singing.py`, `scripts/sing_convert.py`.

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
