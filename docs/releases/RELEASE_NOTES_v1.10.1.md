# Lumi v1.10.1

A quality update. Lumi and Lux listen better, and the app is easier to use on a phone, with a screen reader and in light themes.

## Lumi and Lux

- **No more stuck answers.** Lumi could give one answer, word for word, to several different questions. She's now stopped
  before a repeat is shown or spoken, and answers again.
- **"Forget about it" works.** A subject you ask them to drop stays dropped, for both, until you mention it again or the chat has long moved on.
- **Talk to each other** is a switch in the chat. Off stops them at once and they only answer you. It's remembered, and
  `!duo off` and `!duo on` do the same. "Can you two be quiet" is understood too.
- **Fewer idle remarks.** She doesn't say the same one twice, and stops after two you didn't answer.
- When a subject runs out they pick a different one, not the one they just finished.
- **A talk no longer goes silent for minutes** or ends early when she has nothing to add. They move on to something else.
- Fewer earlier points made again in new words, and fewer claims that the other one said or did something nobody said.
- Asked about your own day, a made-up answer is often caught and asked for again. Asked about something you never told her,
  she says she doesn't remember. Stories and jokes are left alone.
- What you say keeps the floor for a few lines, and an old joke comes back only where it fits.
- **Talking over her on speakers works better.** What you say is kept without her words, and a short "wait" or
  "stop" gets through louder speakers.
- Stopping a reply ends all of it, including a follow-up from the other sister.

## The app

- Every page has a heading, and every field and icon button has a name for screen readers.
- Buttons are bigger on phones. The memory search and the job form fit the screen.
- Status colours are readable in light themes.
- The wake-up screen says in plain words when Lumi doesn't answer, and frees its pictures (about 34 MB) once the app is open.
- The Island's agent tab is called **Office**, like the page.
- The chat's sticker picker has two groups, **Lumi** and **Lux**.

## Fixed

- The Island's Claude tab showed an error instead of an answer.
- PC control typed garbled text into an app it had just opened, such as Notepad. She waits until the app is ready
  and reads the text back.
- Stopping PC control takes its approval card away at once, and nothing more is typed.
- Pressing Escape twice stops PC control. It never had, although she told you to use it.
- The wake-up ending keeps Lumi's tablet in view the whole way.
- A stressed word written between asterisks could be cut from a line.
- Streamed replies were saved to the chat archive twice, once half-written. Old half copies are hidden, not deleted.
- The sisters could start a new line while Lumi was shutting down.

## Removed

- Lux's five stickers in her old design, and one stylesheet nothing used.

## Known limitations

- Repeats and invented details are fewer, not gone. A small local model can still say a point again in other words or make
  up small details.
- On loud speakers a short "wait" can still be missed now and then, and her own voice can still stop her. This was tested
  in a simulated room only. Headphones avoid it. A thought said in two halves can still arrive as two messages.
- Christmas is the only finished seasonal look. The others are planned dates without art, so they don't show. The wake-up
  screen has no seasonal version.
- More: [known limitations](../known-limitations.md).

## How it was checked

Results, method and what wasn't tested: [quality review](../quality-review-1.10.1.md).
