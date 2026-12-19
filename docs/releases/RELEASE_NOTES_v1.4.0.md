# Lumi v1.4.0

Codex joins Claude on the dashboard, the website is redesigned, and the fixes from the v1.3.0
audit are in.

## New

- **Codex page.** Chat with OpenAI's Codex from Lumi's web app on your ChatGPT plan (Plus, Pro
  and so on), not an API key. It uses the Codex CLI you already signed in to. The page shows
  your plan's 5-hour and weekly usage, the context used, and your Codex threads, and you can
  continue a thread from Lumi's folder. Pick the model and reasoning effort, or type `/help`
  for the commands. Codex is read-only here (Windows runs it in a read-only sandbox), so make
  edits in the Codex app. Host only; an API-key sign-in is refused.
- **AI assistants section.** Claude and Codex sit together under their own label in the
  sidebar. A saved sidebar that already has Claude gets Codex added right after it, once.

## Changed

- The quick dock no longer has an Ask Claude panel. Ctrl+Shift+K now opens the Claude page.
- The website is redesigned: real screenshots in a tabbed tour, Lumi and Lux side by side
  with a Duo demo, a diagram of what runs locally, a three-step install per system, a
  roadmap and an FAQ. Its sections alternate between Lumi's mint and Lux's crimson.
- Starting or answering a call from the phone now needs `LUMI_CALL_REMOTE_START=1`, because
  it opens the PC's mic. The phone can still end, mute and follow a call.

## Fixed

- Wake word: unarmed speech no longer cuts her off, and a custom phrase like "hey flux" no
  longer arms Lux.
- Call mode: her own echo can't hang up a call.
- Replies keep `arr[0]`, `list[str]` and markdown link text; only invented tags such as
  `[glancing]` are stripped.
- Memory consolidation: a retry redoes only the sister that failed, and a queued shared fact
  waits for an approval window instead of being dropped.
- Co-op Minecraft, the live browser, the web chat layout and the Island: the smaller fixes
  are listed in the [changelog](../../CHANGELOG.md).
- VTube Studio: her idle squint is fixed.

Full list: [CHANGELOG.md](../../CHANGELOG.md).
