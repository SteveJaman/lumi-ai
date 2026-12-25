# Quality review, v1.10.1

What was checked for 1.10.1, what it showed, and what is still open. **Measured** means a script or test gave the result.
**Judged** means someone looked and formed an opinion. No area is scored 10/10: a perfect score would need testing that
wasn't done, such as real phones, real screen readers and other people using it.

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
| Conversation | Same answer to several questions; closed subjects came back | Both checked in code; a made-up fact about your life is asked again once | Good (measured) for repeats and closed subjects. Repeats in other words still pass. Invented facts about your day: caught in the test, 16 of 16 |
| Lumi and Lux as people | Distinct voices and prompts | Unchanged | Good (judged). Both lean on teasing |
| Sibling talk | Could return to the subject just finished; spoke during shutdown; went silent for minutes | Fixed, including the long silences | Fair to good (measured over 30 minutes). Reused wording and a near repeat remain |
| Talk to each other switch | New | Twenty fast flips leave nothing running; two tabs and a reload agree | Good (measured) |
| Voice | Words over her on speakers were dropped; her echo alone could stop her | Both fixed; Stop ends the whole reply | Good with synthetic voices and up to moderate echo. Very loud echo still misses "wait, stop". No person listened |
| Wake-up screen | Sound; Lumi's tablet left view after the fall | Frees its pictures; plain error text; the tablet stays in view | Good (measured and judged) |
| Seasonal looks | Christmas finished, eleven others planned | Unchanged | Partial: only Christmas shows; no seasonal wake-up screen |
| Pages, phone, light themes | No headings, unnamed fields, small buttons, two weak status colours | Fixed | Good (measured in one browser engine) |
| Watch, Steam, Holodex, alerts | Each broadcast announced once; quiet after a restart | Steam, YouTube and Twitch read live | Good for those reads. Their signed-in web pages weren't opened; Holodex and alerts rest on tests and code review |
| Claude and Codex, PC control, agents | Tests and approval rules | Codex sync and Claude following run live | Codex sync good (live). Claude writing not tested. PC control wrote the list correctly after a typing fix (live). Agent start, pause, resume and cancel good (live) |
| Island | An outdated tab name; an error on the Claude tab | Renamed Office; error fixed; rebuilt | Good (seen working live) |
| Security and privacy | Host-only routes, approvals, no secrets in the repository | Unchanged | Good (route list and secret scan read again). No outside review |

## Still open

- Finished art for the other seasonal looks, and a seasonal wake-up screen.
- Lines that repeat an idea or reuse wording, between the sisters too.
- "Wait, stop" over very loud echo, and a thought spoken in two halves arriving as two messages.
- A listening test by a person with real speakers and a microphone.
- The signed-in web pages, and Claude writing from Lumi's own conversation.
- Checks on a real iPhone (safe areas, on-screen keyboard) and with a real screen reader.
- PC control in apps other than Notepad, taking over an agent's browser, and answering an approval card.
- `web/art/launch-minecraft.webp`, `launch-office.webp` and `tile-minecraft.webp` aren't used by any page. They're kept
  because no other copy was found.
- The Island keeps its own version number (1.3.0).
