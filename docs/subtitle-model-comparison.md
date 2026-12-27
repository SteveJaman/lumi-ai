# Subtitle models: what was compared (v1.10.6)

Measured on this PC (i7-10700K, 32 GB RAM, RTX 2080 Ti) on Google's FLEURS recordings (one read sentence a clip) and, for the
finalists, on Japanese anime speech. Error is word error rate, or character error rate for Japanese, Chinese and Korean. Lower is better.

## Speech recognition

| Model | en | ja | vi | zh | ko | es | fr | de | Speed¹ | Memory | Where |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Whisper large-v3-turbo (v1.10.5) | 5.2 | 7.2 | 7.8 | 7.9 | 2.7 | 1.7 | 10.5 | 2.4 | 0.077 | 671 MB + the card | graphics card |
| **SenseVoice small, INT8** | 7.3 | 7.1 | – | 7.5 | 9.5 | – | – | – | 0.067 | 321 MB | processor, 2 threads |
| **Nemotron 3.5 streaming 0.6B, INT8** | – | – | 7.1 | 19.9 | – | 4.8 | 13.7 | 3.5 | 0.22 | 722 MB | processor, 4 threads |
| Qwen3-ASR 0.6B, INT8 | – | – | 4.7–7.3 | – | – | 5.8 | 24.8 | – | 0.30 | 2,362 MB | processor |
| Whisper small, INT8 | 7.3 | 16.6 | 18.0 | – | – | – | – | – | – | – | processor |

¹ Seconds of work for one second of sound. Ten clips per language for Whisper turbo, 20 for SenseVoice, 5 to 8 for the others: enough to choose
between models, not to rank them to a tenth of a percent. "–": not measured, or the model doesn't know the language.

**Chosen: SenseVoice and Nemotron, one at a time.** SenseVoice is as good as v1.10.5's Whisper in Japanese and Chinese, a little worse in
English and clearly worse in Korean, with under 1% of this PC's processor while somebody talks and no graphics card. It doesn't know
Vietnamese or the European languages; Nemotron does, and it is a streaming model, so each piece of sound is computed once.

**Rejected**
- *Whisper turbo on the processor*: slower than the speech itself. On the graphics card it needs memory that Gemma 4 12B uses.
- *Whisper small on the processor*: twice the errors in Japanese and Vietnamese.
- *Qwen3-ASR*: the best Vietnamese, but 2.4 GB of memory and nothing to read until the sentence is over.
- *Parakeet v3*: European languages only.
- *Nemotron for everything*: 19.9% errors in Chinese.
- *One integrated speech translation model* (not measured): Whisper's own translation goes into English only, and SeamlessM4T's licence is
  non-commercial. Two steps also give you the original to read, and let either half be replaced.

FLEURS is part of what Nemotron was trained on, so its numbers here may flatter it.

## Which language

Whisper base (already on this PC for Lumi's ears): 56 of 56 clips right with 4 s of speech; 48 of 56 with 2 s, and only once wrong while sure.

## Translation

chrF against FLEURS' own translations, higher is better, on the processor.

| Model | Mean | ja | vi | zh | ko | es | fr | de | Speed |
|---|---|---|---|---|---|---|---|---|---|
| qwen3:8b (v1.10.5) | 58.8 | 55.9 | 62.2 | 68.3 | 55.6 | 46.6 | 64.3 | 59.0 | 5.1 tokens/s |
| **Hy-MT3 1.8B, Q4** | 61.4 | 56.1 | 67.3 | 65.5 | 60.2 | 50.4 | 63.9 | 66.6 | 17 tokens/s |

Three or four sentences per language, so a few points either way mean nothing; the speed difference does. Giving it the earlier lines
as finished turns raised 15 ja/vi/zh sentences from 61.8 to 63.5 and costs 0.3 s until the first word. chrF compares letters, not meaning:
read the examples in the benchmarks too. NLLB was ruled out by its non-commercial licence.

## Licences

| Model | Licence |
|---|---|
| Nemotron 3.5 streaming | OpenMDW-1.1 |
| SenseVoice small | FunASR model licence (attribution; not an open-source licence in the strict sense) |
| Hy-MT3 1.8B, Qwen3-ASR, sherpa-onnx | Apache-2.0 |
| Silero VAD, Whisper | MIT |

Lumi ships none of the weights; you download them from their makers' pages when you set subtitles up.

## Training a model of our own

Not needed. The remaining errors are names, slang and mishearing in noise, which larger ready-made models solve better than a small one
trained at home. If it ever comes up again, it needs your approval first.
