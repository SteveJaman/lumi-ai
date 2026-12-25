# Quality review, v1.10.2

What was checked for 1.10.2, what it showed, and what is still open. **Measured** means a script or test gave the result.
**Judged** means someone read and formed an opinion. **Not tested** means just that.

This version changes how Lumi and Lux think and talk. Nothing on the web page, the Island, the desktop pet, the avatars, PC
control, approvals or any connection was changed. How it works: [architecture](intelligence-architecture.md). How it was
measured, with every definition: [evaluation](intelligence-evaluation-1.10.2.md).

@@RESULT@@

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
- **Four real hours.** The long talks run on a pretend clock (below).
- **A heavy game.** Only Master Duel was measured.
- **A Raspberry Pi.** This model needs about 8 GB of fast memory. A Pi keeps the small model of [Lite Mode](lite-mode.md).
- **Other graphics cards**, and macOS or Linux.
- Vision, web research and agent mode with the new chat model were covered by the test suite only.
