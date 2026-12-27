# Quality review, v1.10.2

What was checked for 1.10.2, what it showed, and what is still open. **Measured** means a script or test gave the result.
**Judged** means someone read and formed an opinion. **Not tested** means just that.

This version changes how Lumi and Lux think and talk. Nothing on the web page, the Island, the desktop pet, the avatars, PC
control, approvals or any connection was changed. How it works: [architecture](intelligence-architecture.md). How it was
measured, with every definition: [evaluation](history/intelligence-evaluation-1.10.2.md).

## The result

Judged blind on three sets nobody had tuned on, by two graders per set (their counts, grader 1 / 2):

| Failing | 1.10.2 | 1.10.1 |
|---|---|---|
| Lines when the sisters talk, 672 each | 71 / 69 (10% to 11%) | 403 / 404 (60%) |
| Memory questions, 180 each | 24 / 25 (13% to 14%) | 119 / 118 (66%) |
| of those, something false | 9 / 8 (4% to 5%) | 87 / 90 (48% to 50%) |
| Ordinary chat, 120 each | 15 / 15 (12.5%) | 72 / 74 (60% to 62%) |

**The targets of under 1% failing are not met.** The level stayed about the same over three fresh sets and two rounds of fixes.
Answers are slower: 2.0 s for ordinary chat (was 1.3 s) and 3.3 s for something about you (was 1.4 s), at the median.

Long talks of 5 minutes to 4 hours on a pretend clock never broke down, but the sisters forgot things you'd said a while before and once said good night for ten lines.
Stop left nothing behind in 39 of 39 tries. Both are in the evaluation.

## The test suite

**4,783 passed, 4 skipped, 0 failed.** 1.10.1 had 4,636 passed and the same 4 skipped (optional installs), so 147 more pass. A few old tests had their expected wording changed where the notes to the model changed.

## Bugs found on the way

| Bug | Since | Now |
|---|---|---|
| When Lux had the chat, "You are Lumi, … older sister" was in her instructions too | before 1.10.1 | gone, tested |
| A right answer about something you'd just said was called made up, and the second try denied it | 1.10.1 | gone, tested |
| What one sister said could count as something you had said | 1.10.1 | gone, tested |
| 22 of 30 hard questions were taken for web research and never worked out | before 1.10.1 | recognised in code |
| The first version of the memory look-up treated the world, the calendar and her own past as memories of you ("who was the first person on the moon?" would have got "I don't remember") | this version, found by reading the code before release | fixed, tested |
| After that fix she made up a basketball score once | this version | scores, news and weather are only told if they were looked up |

## What wasn't tested

- **People.** Every grade comes from a large cloud model that saw shuffled text without versions. Nobody outside the project has
  talked with this version yet.
- **A real voice.** Nothing in the microphone, the echo handling or the voices was changed, and none of it was tested again with
  a real room, speakers and a person. The voice results of [1.10.1](quality-review-1.10.1.md) stand, with their limits: synthetic voices only.
- **Four real hours.** The long talks ran on a pretend clock that skips the pauses.
- **A heavy game.** Only Master Duel was measured.
- **A Raspberry Pi.** This model needs about 8 GB of fast memory. A Pi keeps the small model of [Lite Mode](lite-mode.md).
- **Other graphics cards**, and macOS or Linux.
- Vision, web research and agent mode with the new chat model were covered by the test suite only.
