# Lumi v1.1.1

A patch for v1.1.0's Duo and voice turns.

## Fixes

- **In Duo, the sister you name answers.** Lumi starts drafting a reply while you're
  still talking. That draft was used before Duo checked who you were talking to, so
  "Lux, what's the code I gave you?" could get Lumi's answer. Now a message that names
  Lux (or both of them) drops Lumi's draft, and the normal Duo routing picks who answers.
- **She no longer speaks her own instructions.** An empty or broken draft could make her
  read a line of her system prompt aloud. Drafts that are empty, failed, or repeat her
  instructions are now thrown away (`[Speculative] dropped: ...` in the log) and the
  turn is answered normally.
- **No pause after a finished question.** A sentence ending in "?" or "!", or with a
  period on "that", "I", "we", "you" or "they" ("...the code I gave you."), no longer
  waits 1.5 s for more. A real trailing phrase ("and then I went to the...", "um")
  still does.
- **The web chat shows who is writing.** The typing bubble shows Lux's name, avatar and
  colour on her turns instead of always "Lumi" (`/api/status` has `thinking_speaker`).
- **Relational memories after a fresh write.** If Chroma's search isn't ready right
  after a relation is saved, she reads them directly instead of recalling nothing.

## Upgrading

Nothing to do. Installed copies update on their own when idle.

Tests: 2673 passed (the known Windows-only `test_safe_path_rejects_absolute_outside_root`
deselected).
