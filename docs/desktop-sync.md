# Claude and Codex conversations, live

The **Claude** and **Codex** tabs of the Code page list the conversations on this PC and follow them as they happen.
A conversation keeps its own ID in Lumi, in the desktop app and in a terminal: nothing is copied or forked.

Code: `modules/desk_sync.py` (the service), `modules/desk_providers.py` (how it talks to each app),
`web/sync_page.js` + `web/sync_page.css` (one page for both), rows on Home in `web/home_summary.js`.

## What the labels mean

| Label | Meaning |
|---|---|
| Live | Lumi gets every change and your messages go into this conversation |
| Watching | Lumi shows it as it changes and can't write in it now |
| Continue here | Nobody is using it; press the button and Lumi writes in it from then on |
| Reconnecting | This page lost Lumi. It shows the last update time and keeps your draft |

## Who writes

One writer at a time.

- **Lumi runs it.** The answer streams in. *Stop*, *Send next* and (Codex) *Steer now* work. Codex is always read only;
  Claude edits only in Lumi's folder and only while Edit is on. Lumi lets go of it 20 seconds after the last answer.
- **ChatGPT has it open (Codex).** Your message joins that conversation's own queue and ChatGPT answers it **with the
  permissions set there**, which can be wider than read only. Stop and steer it there. A queue you paused by stopping
  an answer waits until you press Resume in ChatGPT.
- **Claude has it open.** Claude offers no way for another program to write into an open session, so Lumi only watches.
  Answer it there, or close it there and press *Continue here*. On a phone, `/remote-control` in that session is
  Claude's own way in. Its link gives access to the session: keep it to yourself. Lumi never reads or stores it.

Lumi starts out writing only in her own folder. Other projects are *Watching* until you turn them on (their button, or
Details to turn them off again). The Island, `!claude`, the quick chat and replies from Claude Code notifications take
the same lock, so two of Lumi's windows can't write into one conversation at once.

## If something goes wrong

Each message gets an ID in the browser, which the provider stores with it. Sending the same one twice does nothing.
If Lumi stops before she knows whether a message arrived, she looks for that ID in the conversation (and in
ChatGPT's queue) and only then offers *Try again*. The text waits in your browser. `data/tasks/desk_sync.json` holds
IDs, states and your project choices, never what was said. Reasoning is never shown, and keys and tokens in messages
are hidden.

## What was tested

Windows 11, ChatGPT app 26.1218 (Codex CLI 0.180.0-alpha.5.1), Claude app 19.56994 (Claude Code 2.1.355; the CLI Lumi uses
is 2.1.302), with throwaway conversations on 2026-12-24.

| | Codex | Claude |
|---|---|---|
| Open in the desktop app: read it live | Tested | Tested |
| Open in the desktop app: write from Lumi | Tested, through ChatGPT's queue | Not supported by Claude |
| Lumi's own conversation: stream, stop, send next | Tested | Built; needs `claude auth login` to test |
| Steer an answer | Tested | Not offered |
| Same conversation, Lumi then desktop | Tested | Not tested |
| Same conversation, desktop then Lumi alone | Not tested: ChatGPT kept hold of its threads while running; the queue covers it | Not tested |
| A second writer is refused | Tested, by Codex itself | Lumi's own check, tested with stand-ins |
| Lost answer, Lumi restarted | Tested | Tested with stand-ins |
| Ordinary chats (not Codex or Claude Code) | Not on this PC, not supported | Not on this PC, not supported |
| Approvals asked in the desktop app | Answer them there | Answer them there |

Run again on 2026-12-25 for 1.10.1: Codex stream, Stop, send next, Steer, picking the conversation up again and the same
message ID twice all worked, and a second writer was refused. An open Claude session was followed live (a change showed
0.08 s after it was written) and Lumi couldn't write into it. A Claude conversation of Lumi's own still isn't tested: the
`claude` command is signed out on this PC, and Lumi says so.

Sleep and wake of the PC were not tested; the page reconnects when it hears nothing for 35 seconds.

## Phone

These pages are for the PC running Lumi. They fit a phone-sized window, but `/api/sync/*` isn't on the list a paired
phone may use, and nothing here opens a port. From a phone, use the ChatGPT and Claude apps.

### If it is ever opened to a paired phone (design only, nothing of it exists)

1. Off by default; turned on on the PC, over the existing private address with HTTPS, never a public listener.
2. Pairing: a code shown on the PC, good once and for two minutes, exchanged for a key that stays on that phone.
   Lumi stores only its hash, the phone's name and when it was last used.
3. Each phone sees only the conversations you pick for it, read only. Sending is a second permission per conversation.
   Approvals stay on the PC.
4. The PC lists paired phones with *Disconnect*, which ends open streams at once. Keys expire after 30 days unused.
5. The same checks as here (login, origin, CSRF, one writer, message IDs), plus a rate limit and a log of who sent
   what kind of request, without its text.

## Turn it off

`LUMI_DESK_SYNC=0` in `.env`, then restart Lumi: the tabs show the quick chat as before. *Quick chat* under the list opens
it any time, with every slash command and saved session. To go back completely, revert the commit; the only new file
is `data/tasks/desk_sync.json`, which can be deleted. Conversations stay with Claude and Codex either way.
