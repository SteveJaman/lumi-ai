# Lumi 1.12.4
December 31, 2026

An optional second opinion on who is speaking in collab subtitles.

## Live subtitles
- **Better speaker labels.** NVIDIA's Nemotron 3 diarization model can name up to eight voices, about a second after each line appears. It is off until you turn it on.
- **Stays out of the way.** It uses about 0.4 GB of graphics memory, and Lumi's own labels take over during games, on a full card or if it fails.

![Two labelled speakers in a collab, and the Better speaker labels switch in the subtitle settings](../../site/art/app/speakers-1200.webp)

## Known issues
- The model is installed by hand: the switch only shows once it is there, and Lumi downloads nothing. The steps are in `docs/subtitle-architecture.md`.
- Labels can still be wrong, and the words in the subtitles are no more accurate than before.
