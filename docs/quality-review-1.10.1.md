# Quality review, v1.10.1

What was checked for 1.10.1, what it showed, and what is still open. **Measured** means a script or test gave the result.
**Judged** means someone looked and formed an opinion. No area is scored 10/10: a perfect score would need testing that
wasn't done, such as real phones, real screen readers and other people using it.

## Final targeted pass, 25 December 2026

Only the defects the live validation below had left open. "Before" is commit `97caf6d`.

### Why the talk went wrong

All 171 lines of the half-hour talk below were read again by one careful reader: 91 were fine, 80 weren't (35 nonsense,
19 answering beside the point, 17 invented, 11 going over the same thing; a line can have more than one). What caused them:

| Cause | Lines | What happened to it |
|---|---|---|
| A line sent back for shared wording came back worse | 19 | Tried: say the best draft, not the last. Taken out again (below) |
| A metaphor stretched line after line | 13 | Tried: a plan with things to say for each subject. Taken out again |
| An old note or callback dropped in from nowhere | 9 | **Changed:** an old joke comes back only when it touches the last few lines, and once |
| The made-up check turned down good lines, or let bad ones by | 7 | **Changed:** a check that knows who did what (below) |
| Half a line kept after its bad half was cut | 7 | Partly: only the sentence that is made up goes |
| Asked for a move that didn't fit the moment | 6 | Not changed |
| The small model itself | 5 | Not fixable here |
| "You" meaning the wrong person, an event misread | 8 | Not changed |
| Your line left unanswered, or a question sent to the wrong sister | 6 | **Changed:** what you say holds the floor for their next four lines |

Of 93 lines that were rewritten, the one said was worse than the best one turned down 38 times and better 15 times.

### The same nine conversations, before and after

Two rounds of nine talks each, 252 lines a version, graded one line at a time by a different model that wasn't told which
version a line came from. "Worse" and "slower" mark differences larger than chance.

| Measure | Before | Bigger fix, taken out | Shipped |
|---|---|---|---|
| Makes sense, 0 to 2 | 1.68 | 1.60 | 1.69 |
| Nonsense | 11% | 13% | 11% |
| Talks past the line before | 27% | 35% | 26% |
| Only restates an earlier line | 5% | 11% (worse) | 5% |
| Close in meaning to an earlier line | 25% | 31% | 27% |
| Five words in a row again | 2% | 13% (worse) | 3% |
| Word for word again | 1 line | 2 lines | none |
| Made-up memory or fact, by the judge | 16% | 16% | 13% |
| Sounds like her sister | 5% | 4% | 5% |
| Any of nonsense, restating, made up, wrong voice | 29% | 39% (worse) | 28% |
| Tries that gave no line | 13% | 5% | 18% |
| Time to a line, median and nine in ten | 1.8 s, 3.9 s | 2.5 s, 4.7 s (slower) | 1.9 s, 4.1 s |

**Between the sisters, the shipped version is not measurably better than before.** Every difference is within chance except
that it drops a few more weak tries. The bigger fix (a plan for each subject, saying the best draft instead of the last,
a "does it follow" score) read better to the person who wrote it and lost the blind comparison, so it was removed. About a
quarter of the lines still have something wrong with them, by this judge. Of the lines it called made up, about half really were when checked by
hand.

### Real memories and made-up ones

`modules/provenance.py` sorts a sentence into something they were told, something happening now, a story, a joke, an opinion,
or a claim nothing supports. Only the last is sent back. On sentences it had never seen, 70% of what it flagged was wrong to
say and it found 78% of what should be flagged (the old check: 56% and 56%). It takes about 0.2 ms a line.

- **An answer to you** in short chat is checked too, sentence by sentence. A made-up opening is asked again; a later one is left out.
- **Asked about something you never told her** ("what did I tell you about my grandmother?"), she used to invent an answer
  every time in the test. If her second try invents one too, code answers for her: "I don't remember that." In the last four
  test questions she owned up all four times. The rule was written while looking at these questions.
- Vague claims still slip through, and an invented line in the chat can be taken as true later.

### "Wait" and "stop" over loud speakers

Her own playback is now subtracted from the microphone before looking for a stop word. A simulated room, computer voices,
20 tries at each level; no real speaker, microphone or person.

| Her echo, against your voice | Heard before | Heard now | Typical time to stop now (longest) |
|---|---|---|---|
| 12% | 9 of 17 | 17 of 20 | 1.2 s (2.1 s) |
| 25% | 7 of 14 | 18 of 20 | 1.1 s (2.4 s) |
| 40% | 4 of 12 | 20 of 20 | 1.2 s (2.2 s) |
| 60% | 7 of 14 | 20 of 20 | 1.1 s (2.6 s) |

"Before" leaves out 23 of 80 tries where her echo had already stopped her. False stops with nobody talking: 17 in 8.7 minutes
before, 5 in 9.4 minutes now. "Hold on" is the weakest (15 of 20). Coughs and loud background noise weren't tried.

### PC control

| What | Before | After |
|---|---|---|
| Approval card after a stop | Stayed on screen | Gone in 0.06 s, 3 of 3; a "yes" at the same moment loses to the stop |
| Letters still typed after a stop, slow app, three runs | 9, 10, 10 | 0, 0, 0 |
| Letters landing in another window that took the focus, three runs | 0, 2, 0 | 0, 0, 0 |
| Opening Notepad; Paint | 1.4 s; 1.7 to 3.5 s | 0.9 s; 1.1 to 1.4 s |
| 108 letters in a fresh Notepad; Calculator; two slow-starting test apps | None wrong | None wrong |
| 2,550 letters in Notepad, three runs | 1, 0, 0 wrong | 0, 1, 2 wrong |

She now waits until an app can really take keys, checks before every letter that you haven't stopped her and that the window
is still the right one, and reads the text back. Long text in Notepad isn't better than before: a few letters in thousands
can still be wrong. The garbled typing from the pass below didn't happen again even with the old code, so these runs don't
prove that part of the fix. The timings are from test runs with Calculator and an approval server. Then live in Lumi
herself: asked to save an empty Paint picture, she put up her question, and it was gone within a second of Ctrl+Alt+M and of
Escape twice, with nothing saved.

**Escape twice had never worked.** The live check found it: the key listener turned Escape into a raw key code and compared it
with the named key, so it never matched, from the day it was added (20 December). It does now, her own Escape presses in an app
don't count, and a test runs the listener's own code.

Not tried: Codex or Claude choosing the steps, a spoken stop, a real game.

### Where 24 tests went

The suite went from 4,478 passing tests to 4,454. **83 were removed and 59 were added.** The 83 all tested the job tracker, which was
removed on request (commit `d746a68`): 40 in `test_job_apply.py`, 37 in `test_job_tracker.py`, 4 name checks of its files, and one
case each in the desktop pet and approval tests. The 59 new ones: 24 for talking over her, 18 for the sisters' talk, 13 for made-up
and repeated answers, 2 for the director, one for the Island and one for PC control. The same 4 optional tests are skipped in both. No other
test disappeared, none stopped being found, and the removed files tested nothing else.

This pass: **4,636 passed, 4 skipped, 0 failed**.

## Live validation, 25 December 2026

A later pass on an RTX 2080 Ti with `qwen3:8b`. "Before" is 1.10.1 as released, "after" is the fixed code. The tables
under it for 1.10.0 and 1.10.1 are the earlier results.

### What was run

- Two 30-minute sibling talks with `scripts/duo_eval.py --minutes 30`, one on each version: real engine and model,
  stand-in voice, host and screen events.
- Voice scripts using synthetic Windows voices through the real microphone path, recogniser, echo guard and interrupt.
  Nothing was played aloud and nobody listened.
- The wake-up ending, looked at frame by frame at 0.075, 0.033 and 0.017 s steps on desktop and phone, plus the
  60-second loop, eight kinds of start, and drawing time in a software-drawn test browser.
- The Island, rebuilt and used live.
- Steam, YouTube and Twitch read with the owner's real sign-ins, read only.
- Codex and Claude conversation sync, live.

### Sibling talk, 30 minutes each

| What | Before | After |
|---|---|---|
| Lines said | 45 | 171 |
| Longest silence | 203.1 s | 12.2 s |
| Time from line to line, median | 11.5 s | 10.3 s |
| Time from line to line, 90th percentile | 171.7 s | 15.4 s |
| Gaps over 60 s | 7 | 0 |
| Exact repeats | 0 | 0 |
| Lines making an earlier point again (same checker on both) | 6 of 45 (13%) | 10 of 171 (6%) |
| Made-up claims about the other sister | 2 | 0 |
| Lines sharing five words in a row with an earlier one | 2 of 45 | 27 of 171 (16%, same as the 1.9 hour) |
| Model calls | 84 | 411 |

The silences came from nine drafts sent back in a row ending a talk for good, while an unanswered event (a song) kept
forcing the same reaction. Now there is a 20 s break with a new subject, and the event is let go. Repeats still get
through: "The lights stay on even when the place is empty, like it's waiting for someone..." came twice, two lines apart,
reworded at the end. The check asks for a new line once or twice, not forever.

A second reader (another AI, going line by line) was stricter: about 22 of the 171 lines go over an idea from the last 20,
about 30 don't make sense, and about 22 mention something that never happened, mostly small jokes about a shared past.
It also found the two too alike: both like to start with "You're the one who...". Of nine things the host said, four were
clearly answered within two lines and one partly (before: five and one). The app answers you through the chat instead, which this script doesn't use.
A four-minute talk on the final code, with the test suite running beside it, had one 49 s pause: nine rejected drafts and then the
20 s break. The old code would have ended the talk there.

### Voice, synthetic voices

| Situation | Result |
|---|---|
| Her echo alone, no or moderate echo | Keeps talking |
| "Yeah" over her | Keeps talking |
| "Wait, stop" | Cut after 0.74 s without echo, 2.1 s with |
| A whole sentence over her | Cut after about 1.5 to 1.75 s; it arrives without her words 1.6 to 1.9 s after you finish |
| A question while she's quiet | Arrives 1.3 to 2.1 s after you finish |
| "Wait, stop" with very loud echo | Still missed |

All six situations were right with no echo and with moderate echo. Before this pass, words said over her on speakers
were dropped as her own voice, and her echo alone could stop her. A thought spoken in two halves can still arrive as two
messages. Stopping a reply now ends the whole reply and any follow-on line in Duo.

### Wake-up ending, Island and accounts

| What | Result |
|---|---|
| Lumi's tablet | Stays with them from the moment it's thrown clear of her fall, using existing art. A snap in its tilt as it lands was found and fixed |
| Eight kinds of start | All reached the app |
| Drawing time, median, before and after | 27.8 to 28.3 ms and 28.2 to 28.5 ms |
| Drawing time, 90th to 95th percentile | 39.5 ms both (the test browser is slower than the app) |
| Island Claude tab | The installed Island showed an error (a name clash in `modules/island_bridge.py`); fixed |
| Island, seen working | Resting strip, hover, opening, collapsing; Home, Chat, Tasks, Media, Hub, Calendar, Pipeline, Settings; Alt+Space voice, mic button, thinking and speaking, Ctrl+Alt+M, Ctrl+Alt+S, desktop pet, Lumi/Duo/Lux |
| Steam, YouTube, Twitch | Library, subscriptions, new videos, follows and who is live were read. YouTube's feed address failed and the page fallback worked |
| Codex sync | Stream, Stop, send next, Steer, reopening, the same message ID twice, second writer refused |
| Claude sync | An open session followed live (0.08 s); writing refused |

### Still to be filled in

- Made-up facts about your own life ("what did I have for lunch?"): the first sentence is now compared with everything
  she was given (`modules/reply_check.made_up`) and asked again once. Real model, 72 answers to
  six such questions: 16 made something up, all 16 were caught and none made up a new detail on the second try. Some then say
  "you didn't buy anything" instead of "I don't know". An answer with only a word or two of detail can slip through
- PC control, live: asked in the Island's chat, she opened Notepad, but the text came out garbled ("Beach eeeeeeeee"), and she
  gave up. Cause: letters were sent faster than an app that just opened can read them. In a freshly opened Notepad the old
  code garbled 3 of 3 runs; the fixed typing was right in 8 of 8. Asked again after the fix, she wrote the
  whole five-item list correctly and asked before saving over the file; the test was stopped there
- Agent controls, live in the Island: a background lookup was started, paused (it stayed paused), resumed and finished with an
  answer from a page it opened; a second was cancelled mid-search. Take over and approval cards weren't tried
- Final full test suite: 4,454 passed, 4 skipped, 0 failed. (Fewer than 4,478 because the job tracker and its tests were removed.)
- Ordinary graded conversations, two rounds: 63 of 78 before this pass, 62 of 78 after, with the same first-word time (0.37 and
  0.36 s). No real change

### Not possible

- A person listening with real speakers and a real microphone.
- Opening the signed-in web pages themselves.
- Claude writing: Lumi's own Claude conversation wasn't tested, because the `claude` command was signed out.
- Real phones.

## How it was checked for 1.10.1

- The full test suite, plus the new tests in `tests/test_reply_check.py` and `tests/test_duo.py`.
- A crawl of 24 pages at 1440x900, 820x1180 and 390x844 in a dark and a light theme: overflow, names and labels, target
  size, headings, contrast, broken pictures, page errors. It used a preview server with sample data, not a live Lumi.
- The real chat model (`qwen3:8b`) on a conversation modelled on one that went wrong, before and after; the chat part of
  `scripts/perf_talk.py`; and two three-minute sibling talks with `scripts/duo_eval.py`.
- The wake-up screen drawn at 38 exact moments on desktop and 26 each at phone and landscape sizes, and started in eight
  situations in a real browser.

## Measured results, 1.10.0 and 1.10.1

| What | 1.10.0 | 1.10.1 |
|---|---|---|
| Full test suite | 4,438 passed, 4 skipped | 4,478 passed, 4 skipped, 0 failed |
| Replies repeating an old answer or going back to a closed subject, 24 real-model replies | 9 | 0 |
| Ordinary graded conversations (`perf_talk`, one run) | 34 of 39 | 33 of 39 (within run-to-run noise) |
| Exact repeats in two three-minute sibling talks, 32 lines | not run | 0 |
| Pause between the sisters, middle value | not run | 1.0 to 1.1 s |
| Pages with a main heading, of 24 | 0 | 24 |
| Sideways overflow or broken pictures in the crawl | 0 | 0 |
| Wake-up screen pictures kept in memory after it closes | about 34 MB | freed (by code; memory not measured) |
| Slowest single frame of the wake-up screen on the test PC | not run | 15 ms |

The eight wake-up starts all reached the app: normal, reduced motion, pictures missing, Skip, a click during the ending,
Lumi not answering for six seconds, phone and landscape.

## By area

| Area | Before | Now | Assessment |
|---|---|---|---|
| Conversation | Same answer to several questions; closed subjects came back | Both checked in code; a made-up fact about your life is asked again once | Good (measured) for repeats and closed subjects. Repeats in other words still pass. Invented facts about your day: caught in the test, 16 of 16. Something you never told her: she says she doesn't remember |
| Lumi and Lux as people | Distinct voices and prompts | Unchanged | Good (judged). Both lean on teasing |
| Sibling talk | Could return to the subject just finished; spoke during shutdown; went silent for minutes | Fixed, including the long silences | Fair (measured over 30 minutes and in 36 graded talks). About one line in four still has something wrong; the final pass didn't change that |
| Talk to each other switch | New | Twenty fast flips leave nothing running; two tabs and a reload agree | Good (measured) |
| Voice | Words over her on speakers were dropped; her echo alone could stop her | Both fixed; Stop ends the whole reply | Good with synthetic voices and up to moderate echo. "Wait" and "stop" under loud echo: 75 of 80 in a simulated room. No person listened |
| Wake-up screen | Sound; Lumi's tablet left view after the fall | Frees its pictures; plain error text; the tablet stays in view | Good (measured and judged) |
| Seasonal looks | Christmas finished, eleven others planned | Unchanged | Partial: only Christmas shows; no seasonal wake-up screen |
| Pages, phone, light themes | No headings, unnamed fields, small buttons, two weak status colours | Fixed | Good (measured in one browser engine) |
| Watch, Steam, Holodex, alerts | Each broadcast announced once; quiet after a restart | Steam, YouTube and Twitch read live | Good for those reads. Their signed-in web pages weren't opened; Holodex and alerts rest on tests and code review |
| Claude and Codex, PC control, agents | Tests and approval rules | Codex sync and Claude following run live | Codex sync good (live). Claude writing not tested. PC control wrote the list correctly after a typing fix (live). Agent start, pause, resume and cancel good (live) |
| Island | An outdated tab name; an error on the Claude tab | Renamed Office; error fixed; rebuilt | Good (seen working live) |
| Security and privacy | Host-only routes, approvals, no secrets in the repository | Unchanged | Good (route list and secret scan read again). No outside review |

## Still open

- Finished art for the other seasonal looks, and a seasonal wake-up screen.
- Lines between the sisters that repeat an idea, answer beside the point or make no sense: about one in four. A larger model
  is the likeliest fix.
- A thought spoken in two halves arriving as two messages, and "wait" or "stop" with real speakers and a real room.
- A listening test by a person with real speakers and a microphone.
- The signed-in web pages, and Claude writing from Lumi's own conversation.
- Checks on a real iPhone (safe areas, on-screen keyboard) and with a real screen reader.
- A few wrong letters in very long typed text, taking over an agent's browser, and answering an approval card.
- `web/art/launch-minecraft.webp`, `launch-office.webp` and `tile-minecraft.webp` aren't used by any page. They're kept
  because no other copy was found.
- The Island keeps its own version number (1.3.0).
