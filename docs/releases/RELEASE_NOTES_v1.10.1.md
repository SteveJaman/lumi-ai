# Lumi 1.10.1
December 25, 2026

This update fixes long conversations between Lumi and Lux, makes talking over them more reliable and improves the app on phones and with screen readers. It was released together with 1.10.2.

## Conversations
- **Talk to each other** is a new switch in the chat. When it's off, they only answer you. `!duo off` and `!duo on` do the same.
- Long talks no longer go silent for minutes or end early. In a half-hour test the longest pause fell from over three minutes to 12 seconds.
- A subject you ask them to drop stays dropped.
- What you say stays the subject for a few lines.
- Lumi no longer repeats an idle remark, and stops after two that you didn't answer.

## Voice
- Talking over her on speakers works better: your words are kept and hers are removed.
- A short "wait" or "stop" gets through louder speakers.
- Stopping a reply also stops the other sister's follow-up.

## Web app
- Every page, field and icon button has a name for screen readers.
- Buttons are larger on phones, and the memory search fits the screen.
- Status colours are readable in light themes.
- The wake-up screen says so when Lumi doesn't answer.
- The sticker picker has separate groups for Lumi and Lux.
- The Island's agent tab is now called **Office**.

## Bug fixes
- Lumi could give one answer, word for word, to several different questions.
- Made-up answers about your own life are caught more often.
- The Island's Claude tab showed an error instead of an answer.
- PC control typed garbled text into apps it had just opened.
- Stopping PC control now removes its approval card at once, and pressing Escape twice works.
- Words between asterisks could be cut from a line.
- Streamed replies were saved to the chat archive twice.
- The sisters could start a new line while Lumi was shutting down.

## Known issues
- On loud speakers a short "wait" can still be missed. Headphones avoid this.
- [All known limitations](../known-limitations.md) and [test results](../quality-review-1.10.1.md)
