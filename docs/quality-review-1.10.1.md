# Quality review, v1.10.1

What was checked for 1.10.1, what it showed, and what is still open. **Measured** means a script or test gave the result.
**Judged** means someone looked and formed an opinion. No area is scored 10/10: a perfect score would need testing that
wasn't done, such as real phones, real screen readers and other people using it.

## How it was checked

- The full test suite, plus the new tests in `tests/test_reply_check.py` and `tests/test_duo.py`.
- A crawl of 24 pages at 1440x900, 820x1180 and 390x844 in a dark and a light theme: overflow, names and labels, target
  size, headings, contrast, broken pictures, page errors. It used a preview server with sample data, not a live Lumi.
- The real chat model (`qwen3:8b`) on a conversation modelled on one that went wrong, before and after; the chat part of
  `scripts/perf_talk.py`; and two three-minute sibling talks with `scripts/duo_eval.py`.
- The wake-up screen drawn at 38 exact moments on desktop and 26 each at phone and landscape sizes, and started in eight
  situations in a real browser.

## Measured results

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
| Conversation | Same answer to several questions; closed subjects came back | Both checked in code before anything is shown | Good (measured). Repeats in other words still pass; the model still invents small facts |
| Lumi and Lux as people | Distinct voices and prompts | Unchanged | Good (judged). Both lean on teasing |
| Sibling talk | Could return to the subject just finished; spoke during shutdown | Fixed | Good (measured on two short talks) |
| Talk to each other switch | New | Twenty fast flips leave nothing running; two tabs and a reload agree | Good (measured) |
| Voice | Interrupting, mic, wake word and duplex tests | One fix where early drafts are finished | Good in tests. No listening test this time |
| Wake-up screen | Sound | Frees its pictures; plain error text | Good (measured and judged). Lumi's tablet isn't in view after the fall |
| Seasonal looks | Christmas finished, eleven others planned | Unchanged | Partial: only Christmas shows; no seasonal wake-up screen |
| Pages, phone, light themes | No headings, unnamed fields, small buttons, two weak status colours | Fixed | Good (measured in one browser engine) |
| Watch, Steam, Holodex, alerts | Each broadcast announced once; quiet after a restart | Unchanged | Good in tests and code review. Real accounts not used |
| Claude and Codex, PC control, agents | Tests and approval rules | Unchanged | Good in tests. Not driven live this time |
| Island | An outdated tab name | Renamed Office | Not rebuilt or looked at for this review |
| Security and privacy | Host-only routes, approvals, no secrets in the repository | Unchanged | Good (route list and secret scan read again). No outside review |

## Still open

- Finished art for the other seasonal looks, and a seasonal wake-up screen.
- A picture of Lumi holding her tablet during the wake-up ending.
- Lines that repeat an idea in new words.
- Checks on a real iPhone (safe areas, on-screen keyboard) and with a real screen reader.
- `web/art/launch-minecraft.webp`, `launch-office.webp` and `tile-minecraft.webp` aren't used by any page. They're kept
  because no other copy was found.
- The Island keeps its own version number (1.3.0).
