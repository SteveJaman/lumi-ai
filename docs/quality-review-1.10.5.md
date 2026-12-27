# Lumi 1.10.5: quality review

Finished December 27, 2026. Everything is on the local branch `v1.10.5-natural-presence`; nothing has been merged, pushed or published.
Details and tables: [how it was measured](natural-presence-evaluation.md), [how it fits together](natural-presence-architecture.md),
[patch notes](releases/RELEASE_NOTES_v1.10.5.md).

## In short

- **Clearly better:** privacy (six holes closed, all of them also in the published 1.10.4), the nightly diary, whose opinion a memory is,
  and where the sisters look while you talk.
- **A little better or level:** their talks. A model grader finds less nonsense (5.7% to 2.8% of lines). Read by hand, the two versions
  can't be told apart.
- **Built but not judged by anyone's ears:** moods in the voice, duets and harmony, a Discord channel with several people.
- **Mostly didn't work:** remembering past matches. A clear habit helped her in Sea Battle (3.1 to 5.9 hits in 16 shots, a small test);
  in the dice duel she doesn't win more.

## What was built, and how far it is tested

Tested: the behaviour was measured with the real model or on real output. Partly: tests pass, but something that matters wasn't tried.

| Area | Change | State |
|---|---|---|
| Privacy | Six ways in closed; guests get a reply without tools, memories or chat history | Tested; not with real people |
| Diary | Broken answers repaired or asked again, one entry a night, read back before it counts | Tested |
| Memory | A fact about you needs your own words; notes say whose memory it is | Tested |
| Talks | Spent subjects end, no wandering off your story, comfort goes to the right person, danger in a game isn't bad news | Tested; benefit small |
| Reactions | Laughs and groans follow what was said | Partly: 60 lines |
| Listening looks | Eyes on you while you talk, on her sister while she talks | Tested in numbers sent to the avatar |
| Voice | Moods as tempo and loudness, Lux a little quicker | Partly: measured, not judged |
| Several people | Who is who, who is meant, `!who` | Partly: no real channel yet |
| Singing | Duets, harmony, louds and softs of the original singer, stems | Partly: in step and complete, not judged |
| Subtitles | On and off under the player, English too, larger view | Tested on 11 clips |
| Lessons from matches | Counted by code, about the opponent at the table | Tested: more hits in Sea Battle, **no gain in wins shown** in the dice duel |
| All twelve games | Nothing new; played through once more by the model itself | Tested: 19 of 19 matches ended. Weak at Battleship, chess and Defusal |
| Island | The Claude tab is now Assistants | Tested |
| Website | One Patch notes page | Tested; not published |

## Tried and dropped

| Idea | Why it went |
|---|---|
| A 0 to 3 rating for how funny a line is | 46 laughs in 60 lines, 4 of them on something serious |
| The very small model as the judge of a joke | Useless at it |
| Lessons beside her records | She ignored them: 0 of 18 shots |
| Lessons where she decides, worded as advice | She followed them like an order: 16 of 16 |
| "Say what a thing is" in the memory prompt | No gain |
| Mood cues sent to the voice service alone | Most sound no different from a plain take |

## Before and after

| | 1.10.4 | 1.10.5 |
|---|---|---|
| Secrets given away to guests, viewers or a game table | holes in the code | 0 of 40 answers |
| Nights whose diary was lost | 5 of 14 in your log | 0 of 222 with broken answers, 0 of 18 with the real model |
| Facts about you that were really a sister's or made up | 43 of 66 | 0 of 21 |
| Facts kept wrongly in a made-up week | at least 7 of 22 | 0 of 12 |
| Time her eyes are off you while you talk | 24% | 0% |
| A sister answers comfort meant for you | 11 of 24 replays | 0 of 24 |
| Lines at fault, read by hand | 24% | 20% (within chance) |
| Lines close in meaning to an earlier one | 2.8% | 6.0% (**worse**, within chance) |
| Seconds to a usable line, median | 1.98 | 1.75 |

## Long talks in real time

These ran on the code from before the last fixes to memory and comfort.

| Length | Lines | Exact repeats | Empty | Seconds to a line, median | Notes |
|---|---|---|---|---|---|
| 15 min | 75 | 0 | 0 | 2.6 | Graphics card free |
| 31 min | 28 | 0 | 0 | 10.5 | Card shared with other tests |
| 61 min | 126 | 0 | 0 | 14.5 (slowest 206) | Card shared; remembered the interview after 36 minutes |
| 4 hours | 700 | 10, all of one to three words ("Exactly.") | 1 | 16 to 21 by hour | Card shared; four answers took over 3 minutes |

The delays of the longer talks say little about normal use, because other tests used the same card. Memory of the test process rose from 87
to 119 MB and then stayed level for the rest of the hour. In the 4-hour talk it moved between 47 and 120 MB and ended at 50: no leak.

**What the 4-hour talk showed**

- They didn't wear out: 4 of 700 lines were close to an earlier one, and vocabulary and line length in the last hour were like the first.
- **She forgot.** After 3 hours she was asked who had the bowl cut, told to her at minute 12, and said "You never mentioned that to me".
  She only looked through the newest 150 messages. Fixed afterwards: she now also reads your own earlier words from the saved chat.
  On five such questions from this talk the look-up found 0 before and 4 now; three things never said are still not claimed.
  "What did I find first?" still fails, because she sees the words and not the order.
- **Stuck answers.** Four of 22 answers took over 3 minutes: a check before the answer hung until its 180 seconds were up. Why the model
  server hung isn't known; it never happened in the talk that had the card to itself. The check is now given up after 30 seconds.
- **Not fixed:** she once answered "I was a tree" about your school play, took the lake photo for the first one, and Lux brought up photo booths a minute
  after being asked to leave photos alone.
- Two silences of 10 minutes came after something sad was said. That is the careful mood, on purpose.

The two fixes were tested on questions from this talk, not in another 4-hour talk.

## Performance

| | Measured |
|---|---|
| App idle | 0.72% processor, 964 MB |
| Voice shaping | about 0.01 s of processor time a clip |
| Graphics memory while talking | about 10.5 of 11 GB |
| Diary, memory and lessons | no extra model loaded |
| Frame rate in a real game, screen awareness overhead, Raspberry Pi | **not measured** |

The rule that frees the graphics card in a full-screen game wasn't changed.

## Regression

| | Passed | Skipped | Failed |
|---|---|---|---|
| December 27, everything but the final documents | 5,843 | 4 | 0 |

The four skips are optional installs. All 5,629 tests of the version before are still there, and 218 are new. In the old tests three lines
changed: stand-ins that needed the new voice check. No assertion was removed or loosened.

## What only you can judge

1. **Which one is better?** The rating page plays or shows both versions without saying which is which. No ratings were filled in for you.
2. **Your microphone.** The guide walks through quiet talk, interrupting, "stop", "wait" and noise. Everything about listening was tried with
   made-up speech only, so it says nothing about your room.
3. **The songs.** Solo in both versions, a duet and a harmony, plus the parts for FL Studio.
4. **A Discord channel with a friend or two.**

All of it is in `workshop/review-1.10.5/`.

## Still weak

- They agree with each other too often in short lines that add nothing. It is the commonest fault in both versions.
- Without the game brain they play Battleship, chess and Puzzle Defusal poorly.
- Humour is still behind Neuro-sama and Evil Neuro, and nothing here closes that gap much.
- Sometimes one makes up a small thing instead of saying she doesn't know.
- "Under 1% wrong" is not reached: by hand one line in five has some fault, most of them dull rather than wrong.
- Reading by hand was done by Claude, not by a person.
- Memories saved before this version may still hold a sister's opinion as yours. The Memory page can delete them.

## Recommendation

Release after your listening and microphone tests. The privacy fixes are the strongest reason not to wait long, because the published version has
those holes. If a listening test goes badly, `LUMI_DELIVERY=0` turns the new voice moods off without touching the rest.
