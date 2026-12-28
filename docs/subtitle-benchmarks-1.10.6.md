# Subtitle measurements (v1.10.6)

Measured December 27, 2026 on an i7-10700K (8 cores, 16 threads), 32 GB of memory and an RTX 2080 Ti (11 GB), with Lumi and Gemma 4 12B
loaded. `scripts/subtitle_bench.py` plays recorded clips into the real engine at real speed. The clips are Google's FLEURS recordings
(read sentences) and a public set of Japanese anime speech. Everything here uses clips that were never used for tuning.
Errors are word errors for English, Vietnamese, Spanish, French and German, character errors for Japanese, Chinese and Korean.

**The timings are on the slow side.** Other work ran on the PC during many runs, and the runs that felt it are not left out.

## The targets

| Target | Measured | Met |
|---|---|---|
| No graphics card | 0% and 0 GB, unless you turn on Hear more exactly | Yes |
| Under 500 MB more memory | Speech 450 MB (Japanese, English, Chinese, Korean) or 1,020 MB (the others), **plus 1.8 to 2 GB for the translator** | **No** |
| Under 5% of the processor, average | Hearing 2.5 to 3.2% (first four languages) or 9 to 10% (the others); translating 4.5 to 11% more while somebody talks | **No**, while translating |
| Close to nothing when idle | 0% with music or noise and no speech; 0.9% waiting on a language you understand | Yes |
| First words within 1 s | Median 0.6 s English, Japanese and Korean; 1.0 s Chinese; 1.4 s the others. The slowest tenth take 1.5 to 6 s | Partly |
| Finished translation within 2 s | Median 2.5 to 2.7 s for Japanese, Chinese and Korean, 3.4 s Vietnamese, 4.3 s European | **No** |
| Under 1% fewer frames in a game | 1.1% fewer on average, 6.2% lower 1% lows, in a test scene. Within the noise of that test | Not shown |
| Four hours without trouble | 4 h 02 min, 2,434 lines, no crash or restart | Yes, for stability |

Why the misses: a translator small enough for the rest (about 1.3 GB of weights) is what makes eight languages readable at all, and a
sentence can only be translated properly once it is over. The word order of Japanese and Korean leaves no way round that.

## The whole engine, language by language

Six clips each (two each in the mixed runs), run together without pauses, as a video would.

| Sound | Error | Language right | First words, median / slowest tenth | Translated, median | Processor: hearing + translating |
|---|---|---|---|---|---|
| English, not translated | 12.9% | 9 of 9 lines | 0.60 / 3.8 s | – | 2.9 + 0% |
| Japanese | 22.0% | 8 of 8 | 0.58 / 3.6 s | 2.5 s | 2.5 + 5.8% |
| Chinese | 12.2% | 12 of 12 | 1.05 / 1.5 s | 2.5 s | 2.5 + 6.6% |
| Korean | 14.0% | 14 of 14 | 0.59 / 1.6 s | 2.7 s | 2.7 + 8.2% |
| Vietnamese | 22.8% | 22 of 22 | 1.39 / 3.4 s | 3.4 s | 9.3 + 9.0% |
| Spanish, French, German mixed | 5.8, 0, 20.7% | 9 of 9 | 1.39 / 6.0 s | 4.3 s | 9.9 + 4.5% |
| Anime | 10.2% | 22 of 22 | 0.56 / 1.3 s | 2.6 s | 3.2 + 11.0% |
| Five languages, changing every few seconds | ja 19.8, en 15.4, vi 19.5, ko 4.7 to 51.8, zh 31.0% | 19 of 20, 20 of 20 | 2.0 / 5.5 s | 3.5 s | 6.5 + 4.7% |
| Japanese and Vietnamese over game noise (8 dB) | 33.1, 29.2% | 15 of 16 | 1.4 / 3.6 s | 2.1 s | 6.7 + 6.6% |
| Light, as in a game: Japanese and Korean | 19.4, 14.8% | 10 of 10 | whole lines only | 3.7 s | 0.9% + not measured |

These errors are higher than in the [model comparison](subtitle-model-comparison.md), where each clip was given whole. Here the engine has to find
the sentences itself, and a clip cut in the middle costs words. One Korean line taken for another language in the second of two runs explains the wide range.

## Hear more exactly

| | Without | With |
|---|---|---|
| Japanese error | 22.0% | **10.8%** |
| Vietnamese error | 22.8% | **18.7%** |
| Translated, median | 2.5 s / 3.4 s | 4.5 s / 5.2 s |
| Speech memory | 450 / 1,017 MB | 1,011 / 1,569 MB, and 1.6 GB on the graphics card |

## Beside Lumi and beside a game

| | Off | On |
|---|---|---|
| Gemma's first word (3 rounds of 6 questions) | 211 ms | 250 ms (**+19%**) |
| Gemma's words per second | 16.9 | 14.9 tokens (**-12%**) |
| Frames per second | 185.4 | 183.3 (-1.1%) |
| 1% lows | 106 | 100 (-6.2%) |
| Slowest 1% of frames | 8.0 ms | 8.7 ms |

The game was a drawn test scene that keeps the graphics card busy, not a real game. Single rounds differ more from each other (1% lows
from 82 to 113) than on and off do, so this shows no big loss and doesn't prove a small one.

## Four hours

One run of 4 hours 2 minutes on six languages (Japanese, English, Vietnamese, Korean, Chinese, Spanish), in the mixed order a
stream would give, at real speed. Accuracy was not scored in this run, so the error figures above stay the measure of quality.

| | Result |
|---|---|
| Lines heard | 2,434; 2,079 translated (the rest were English, not translated) |
| First word, median / slowest tenth | 1.3 s / 4.7 s |
| Translation finished, median / slowest tenth | 3.7 s / 6.2 s |
| Hearing, average share of the processor | 5.7% |
| Translating, average share of the processor | 3.8% |
| Memory, hearing | 373 MB at start, about 660 MB from the first hour on; spikes to about 1.2 GB three times |
| Memory, translator (Ollama) | about 2.1 GB |

Nothing crashed, leaked or stopped, and memory held steady after the first hour. The spikes were not traced to a cause. The
targets for processor and translation time are missed here too (see the table above).

## Examples

| Heard | Shown |
|---|---|
| これは一部の同した目的語を区別する上で重要な方法です。 | This is an important method for distinguishing some similar objects. |
| それだと甘やかせないからダメね。 | If that's the case, we can't spoil them; that won't work. |
| 同じように支援源ビザさえ取得すれば… (**misheard**: Schengen visa) | Similarly, if one even obtains a **support source** visa… |
| スンだルバンスは… (**misheard**: Sundarbans) | **Sundarulbans** is the world's largest coastal mangrove area… |
| Vương Quốc Ma Róc đã xây dựng lại thành phố này giống như | The Kingdom of **Ma Roc** has rebuilt this city just like |

Names are the weak spot: a wrongly heard name is translated as if it were right. Lines the engine is unsure of are marked.

## Not measured

- A real game, a real stream with several people talking at once, a call on Discord, real microphones or speakers.
- A Raspberry Pi. Nothing here says it would keep up.
- Speakers told apart: subtitles don't try to.
- Slang, honorifics and Vietnamese pronouns with a score. The engine gives earlier lines to the translator, and examples were read, not graded
  by a native speaker.
