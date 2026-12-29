# Changelog

All notable changes to Lumi. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and versions follow [Semantic Versioning](https://semver.org/). Each version links to its full
release notes; module and setting names are the ones in [CLAUDE.md](CLAUDE.md) and [docs/](docs/README.md).

## [Unreleased]

### Added
- Turn timing goes on to her first sound: end of your sentence, transcript, memories, first word, first piece to the voice, first audio, and how long
  a stop takes. Times only, in `data/tasks/latency.jsonl`; `python -m modules.latency_probe` sums them up.
- `LUMI_MIC_DEVICE` picks the microphone by number or part of its name. Without it she uses the system's default one.

### Changed
- She answers sooner. Your sentence is written out while she waits to see whether you're done (0.60 s to 0.03 s after that wait), and her first words
  go to the voice after 0.26 s instead of 0.52 to 0.73 ([voice.md](docs/voice.md)).
- With the lighter model, whoever you talk to one-to-one says more: a story when you ask for one, a real answer to a question, more than two words
  to news. How Lumi and Lux talk with each other is unchanged.
- Lumi and Lux talk with a lighter model, `gemma4:e4b-it-qat`: 4.3 GB on the graphics card instead of 8, and a first word in 0.16 s instead of 0.5.
  It is blunter than `gemma4:12b-it-qat`. Get it with `ollama pull gemma4:e4b-it-qat`; until then the 12B answers if you have it. How to keep the 12B:
  [performance.md](docs/performance.md).

### Fixed
- Now and then she started without a microphone, because Windows refused a temporary file for a moment. She tries again.
- Closed by force, she left two speech helpers running with 275 MB each. They end with her now.
- What a `!` command answers in the chat no longer picks up what other parts of her print meanwhile.
- Every message waited 0.3 s for a Minecraft body that wasn't running, and 0.2 s more for the small sorting model when it wasn't loaded: giving up
  on it also stopped it from loading, so it never came back.
- The end of a talk never reached her memory if you closed Lumi within a few minutes: at the next start it counted as read.
- A fact told twice was saved twice, and one that changed (a new home, a new job, "I quit") stayed as true as the new one. Now the old one is kept,
  marked as replaced and no longer used in chat.
- The wake-up screen waited until you pressed Skip when the microphone or the voice wasn't set up.
- When Lumi stopped, the web app kept saying "Lumi is here" with green lights. Now it says she isn't answering, and Ollama's light is kept current.
- Her avatar stood still for a whole session when VTube Studio took the sign-in but refused what came after, or was opened after Lumi.
- Joining your Discord voice channel at start-up is tried again when Discord times out.
- Signing a session out in Settings also closes the connection it had open, which still carried her voice and the chat. Another website can no longer
  sign you out.
- What you say into the microphone was written word for word to the diagnostics log (`data/logs/events.log`). Now only the number of words is.
- Lumi no longer freezes for seconds or uses several processor cores while she waits. Her waiting parts spun instead of sleeping, and every memory
  search loaded a text model again. Searching her memories is about 13 times faster ([performance.md](docs/performance.md)).
- More sums are worked out before she answers ("what do I pay in total?", "what is the fourth number?").
- "Asked about updates" and other notes about the chat itself are no longer saved as memories about you.
- Lumi and Lux answered after half a minute or more while a full-screen game was open. Every switch between the game and another window
  unloaded the model they talk with and loaded it again. During a talk it now stays, and it is only split with the processor when it
  doesn't fit beside the game ([performance.md](docs/performance.md)).
- When the model they talk with took just over 20 seconds to load, it was thrown away and loaded a second time.
- They read the whole talk again for most lines. New memories, what they can see and finished subjects now go below the talk, so only the
  newest lines are read.

## [1.10.8] - 2026-12-28

[Release notes](docs/releases/RELEASE_NOTES_v1.10.8.md)

### Added
- Search in Settings. Type a setting's name or an everyday word for it ("dark mode", "password"), and it opens the right section or page and marks the setting. It also finds switches on Characters, Connections, Models and Activities, and small typos are fine.

## [1.10.7] - 2026-12-28

[Release notes](docs/releases/RELEASE_NOTES_v1.10.7.md)

### Added
- YouTube: the live chat beside a stream, comments beside a finished video, Like and Dislike with counts (dislikes estimated by Return YouTube Dislike),
  speed, the description and a line to move through a video or back through a live stream. Likes and comments need one more yes at Google.
- Twitch: chat with 7TV, BetterTTV and FrankerFaceZ emotes, writing in it, and clips. Writing and clips need one more yes at Twitch.
- Both: who is watching now and how long a stream has been live ([home-channels.md](docs/home-channels.md)).

### Changed
- Every theme but Lumi has a new look: its own colours, type, corners, borders, background, tint on the page art and one small signature. All of
  them share one layout, so switching never moves a button. Settings > Appearance shows a picture of each, Lumi first
  ([themes](web/themes/README.md)).
- Every theme is light or dark with the button at the bottom of the menu. Each starts the way it was made (Café light, Midnight dark) and remembers your choice.
- Every theme has its own small animation on the page banners: aurora, an ink line, a falling star, fairy lights, stage lights, a slash of light,
  a scan line, petals, steam, a pixel bird, mist. They stop when Windows asks for less motion.
- For you, YouTube, Twitch and Holodex scroll as one page instead of only the cards under a fixed top. A playing video scrolls along and goes
  on in the corner once it is out of sight.

- Art belongs to the main tabs: Activities and Studio each have their own banner, and single activities (Minecraft, Karaoke, Voices) are rows with an
  icon, their state and one button instead of scenes. The chat's side panel lists them as icons too. "More activities" is gone; those pages are in Apps.
- New art: sharper banners and portraits of both sisters, a scene of the two of them for each theme on Home in Duo, and painted skies behind seven
  themes. Lumi alone and Lux alone have their own picture in each theme too. On a phone every main tab shows its picture first and the words under it. On wide windows nobody loses her chin.
- The Lumi theme is brighter: its painted sky shows through behind the pages and the chat. Lumi alone and Lux alone are on the same rooftop as the two of them.
- For you, YouTube, Twitch and Holodex have their tabs in the same place, in the middle at the top, and cards that read like YouTube's: its typeface,
  a larger title, the channel on its own line, then the details.

### Fixed
- Twitch chat stays on the newest message while emotes load.
- Home's greeting could not be read over the Christmas scene in the light themes.
- The corner player on a phone: the notices button no longer covers Close, and the platform's name no longer covers the title.

## [1.10.6] - 2026-12-28

[Release notes](docs/releases/RELEASE_NOTES_v1.10.6.md), [quality review](docs/quality-review-1.10.6.md)

### Added
- Live subtitles in eight languages, translated into any of them, on the processor, with automatic language detection, six modes and settings
  for languages, size, place and sound source ([subtitle-architecture.md](docs/subtitle-architecture.md)). Needs a download of up to 2.4 GB, once, from the page.
- Watch: a For you page for every platform, and YouTube, Twitch and Holodex pages that hold only their own ([home-channels.md](docs/home-channels.md)).
- Theater, cinema, mini and full screen for the player with one control bar and keys; a chat you can resize or open in its own window.
- Watch together: Lumi, Lux or both watch with you (`modules/watch_together.py`), off by default.
- A switch for the wake-up screen in Settings, Appearance.

### Changed
- Subtitles no longer use the graphics card or `qwen3:8b` by default. Whisper large-v3-turbo stays as an option, **Hear more exactly**. New dependency: `sherpa-onnx`.

### Removed
- Home's **Usual art** button. A season put aside with it shows as off in Settings, Appearance, and can be ticked again.

### Fixed
- A page opened while the app was still starting could stay behind and push the player into the corner.
- The Island's task menus: readable in every theme, and no longer taller than the panel.
- The draft written while you talk used the old chat model, which pushed the talk model off the graphics card: an answer to a longer
  sentence could take 40 seconds. It now uses the model that answers (`Prompter.draft_request`), and there is none in Duo.
- The talk model is no longer unloaded while you speak, and comes back at once when it had to make room.
- Sums said in passing ("okay, well, what's five plus five?") go to the calculator.

## [1.10.5] - 2026-12-27

[Release notes](docs/releases/RELEASE_NOTES_v1.10.5.md), [quality review](docs/quality-review-1.10.5.md)

### Security
- A signed-in phone could read and delete memories over the live connection; e-mail and stream text could start tools or become a memory;
  agent mode answered into a shared Discord channel; unapproved plugins heard everything ([security.md](docs/security.md)).

### Added
- Guests on Discord: who said what, who is meant, `!who`, nothing private (`modules/company.py`, [discord-voice.md](docs/discord-voice.md)).
- Subtitles on or off under the video player, for English streams too, and a larger view.
- Duets, harmony and separate parts for songs ([karaoke.md](docs/karaoke.md)).
- Moods in the voice as tempo and loudness (`LUMI_DELIVERY=0` turns them off).
- Notes from past matches for a sister who plays by herself (`modules/gameroom/lessons.py`).
- One Patch notes page on the website, built from `docs/releases/` by `scripts/build_patch_notes.py`, instead of a dev log beside the
  release notes. Old dev log links are forwarded.
- Lumi and Lux start over each other's last words and can talk over each other mid-sentence ([natural-talk.md](docs/natural-talk.md)).
  `LUMI_OVERLAP=0` brings one voice at a time back.
- The model she talks with stays loaded while the mic is on and you're at the PC (`LUMI_STAY_READY=0` turns it off).
- The floating Lumi and Lux show a listening face while you talk.

### Changed
- Your finished sentence is written down by `base.en` when it's already on the PC. A question ends your turn after 0.6 s.
- After two quiet minutes the avatar dozes off gradually. The late-night yawn is gone.
- The Island's Claude tab is now Assistants, with Claude and Codex.

### Fixed
- Speech was thrown away while another part of Lumi was busy.
- Opinions of Lumi and Lux were saved as facts about you; new facts need your own words.
- The nightly diary was lost when the model's answer broke off ([memory-consolidation.md](docs/memory-consolidation.md)).
- What you said more than 150 messages ago is found again (`conversation.all_yours`), and a stuck check is given up after 30 seconds.

## [1.10.4] - 2026-12-26

[Release notes](docs/releases/RELEASE_NOTES_v1.10.4.md)

### Added
- A game brain in ten games (`Game.pro`, `Game.glance`, the Game Room's `skill` setting): a program plays from her seat's view while she
  talks, always shown and counted apart ([game-room.md](docs/game-room.md)). Chess uses Stockfish when it's there.
- 151 more practised drawings for Wonky Lines (`_drawing_more.py`) and a compiled search for Ultimate Tic-Tac-Toe (`_ultimate_fast.py`).

### Changed
- A match fills the window as one panel; Activities shows the games first and Minecraft has its own screen.
- A sister's remark no longer holds up the next move.

### Fixed
- Wonky Lines and screen awareness sent pictures in a shape the Ollama client drops, so the model never saw them.
- The resource governor makes room when the graphics card is overfull, and a stuck model load is given up.

## [1.10.3] - 2026-12-26

[Release notes](docs/releases/RELEASE_NOTES_v1.10.3.md)

### Added

- **The Game Room** (`modules/gameroom/`, `web/gameroom/`): twelve games with Lumi, Lux, computer opponents and invited guests, on
  the Activities page. Lumi and Lux choose their own moves from what their seat can see; an engine's advice is a choice you make
  per match and is always shown. Game Night, records, achievements, spoken commands, saved matches. What they start by themselves
  is off until you allow it ([game-room.md](docs/game-room.md)).
- **Their own memory** (`modules/inner_life.py`, `web/own_page.js`): opinions, plans, running jokes and interests of Lumi and Lux, kept
  apart from facts about you, on the Characters page ([living-personalities.md](docs/living-personalities.md)).
- Curiosity and screen awareness, both off by default. `LUMI_STT_MODEL` picks the speech recognition model.
- Separate switches for talking to each other and for starting to talk to you.

### Changed
- They read up to 120 lines of a conversation (40 before), from a start that stays put, so an answer isn't slower.
- Lines are shorter and looser (`conversation.QUICK`, `ONE`), with fewer voice tags.
- How serious something is gets a rating from the model with your previous message beside it (`conversation.CARE`).
- The README is a third as long. Its troubleshooting table and command list moved to `docs/`.

## [1.10.2] - 2026-12-25

### Added
- Hard questions (sums, dates, riddles, what a line of code prints) are recognised in code and worked out quietly before she
  answers (`conversation.work_out`, `router.to_work_out`). Most of them used to be answered off the cuff.
- A look-up before every answer about the past: what you ask, what you take for granted, similar names, one sister's claims
  about you, and what the two of them did (`conversation.look_up`, or `conversation.recall_note` without a call beside a game).
- Good night gets a goodbye and nothing new, a made-up game stays a game, and a sister no longer answers a line meant for you
  (`director.LEAVING`, `director.PLAY`, `conversation.TO_THEM`).
- `scripts/chat_compare.py`, the same questions asked of two versions.

### Changed
- Lumi and Lux talk with `gemma4:12b-it-qat`, in chat, research, Duo and hard questions. Until it's downloaded, the 1.10.1
  models answer with the 1.10.1 prompt.
- A much shorter prompt with the conversation as real turns, for models that can hold a conversation
  (`modules/conversation.py`). `LUMI_TALK_STYLE=classic` brings the old one back.
- After something painful or an honest complaint there are no new subjects or game news until you move on; each sister says one
  thing, then listens.
- When two memories disagree, she gets both with their age, and the newer one counts.
- The model used when nothing else is set is `qwen3:8b`.

### Removed
- The job tracker: its page, job search, mail tracking, resume and cover letter kits, the application form filler, and their
  tools and Island popups. Your saved resume and applications stay in `data/tasks/jobs/` until you delete them.

### Fixed
- Lux's prompt had part of Lumi's description in it when she had the chat.
- A right answer that repeated what you had just said was taken for made up, and then denied.
- One sister's words could count as something you had said.

## [1.10.1] - 2026-12-24

### Added
- **Talk to each other**, a switch in the chat when Lumi and Lux are both there (or `!duo off` / `!duo on`). Off stops them at
  once and they only answer you until you switch it back on; it's remembered.

### Changed
- "Let them talk" is now called **Pick a topic**.
- The chat's sticker picker has two groups, **Lumi** and **Lux**, with every picture once.

### Removed
- Lux's five stickers in her old design (cold, frustrated, lost, scarf, shocked). Old messages that used one show the closest
  current picture.
- `web/design-tokens.css`, which nothing used.

### Fixed
- PC control typed garbled text into an app it had just opened ("Beach eeeeee"): letters now go in as real keys, with a short
  gap.
- Lumi and Lux giving the same answer word for word to a different question. A repeat is caught before it is shown or spoken
  and asked for once more, and the model no longer reads her own repeats back (`modules/reply_check.py`).
- A subject you asked them to drop ("forget about the cake") coming back. It stays closed, for both, until you mention it.
- Idle remarks: the same line could come every 15 minutes while you were away. She doesn't say one twice, and stops after two
  without an answer.
- Every streamed reply was saved to the chat archive twice, once half-written. New replies are saved once; old half copies are
  hidden when you load older messages (nothing is deleted).
- The sisters starting a new line while Lumi shuts down.
- Changing the subject to the one they had just finished, and a stray ":" at the start of a line.
- "Stop talking to each other", "can you two be quiet" and similar now count as asking for quiet.
- A talk going silent for minutes, or ending early, after many rejected lines in a row or an event she had nothing to say
  about. It now takes a short break and picks another subject.
- Fewer earlier points made again in new words, and fewer claims that her sister said or did something nobody said
  (`modules/duo.py`).
- Made-up answers to questions about your own life are often caught and asked for once more (`modules/reply_check.py`). Asked
  about something you never told her, she says so; a made-up shared past is left out of answers to you.
- What you say holds the floor for the sisters' next four lines, and an old joke comes back only where it fits. Real memories,
  stories, jokes and unsupported claims are told apart (`modules/provenance.py`).
- An answer of hers could come back word for word when it opened with a short sentence, or on the second try.
- "Wait" and "stop" get through loud speakers: her playback is subtracted from the mic first (`LUMI_ECHO_CANCEL=0` off).
- Pressing Escape twice never stopped PC control: the key listener didn't recognise Escape.
- An approval card stayed up after PC control was stopped. A stop now withdraws it everywhere, beats a yes, and is checked
  before every letter. Typing waits until an app is ready and is read back.
- On speakers, words you said over her were dropped as her own voice, and her echo could stop her.
- Stopping a reply now ends all of it, including any follow-up Duo line.
- A stressed word between asterisks is no longer cut from a Duo line.
- The Island's Claude tab showed an error instead of an answer.
- The wake-up ending keeps Lumi's tablet in view the whole way.
- The wake-up screen lets go of its pictures once the app is open, and says in plain words when Lumi doesn't answer.
- Accessibility: every page has a heading, every field and icon button a name; status colours are readable in light themes;
  small buttons are at least 40 px tall on phones and links 24 px with a mouse; the memory search and the job form fit a phone.
- The Island's agent tab is called **Office**, like the page.

Notes: [RELEASE_NOTES_v1.10.1.md](docs/releases/RELEASE_NOTES_v1.10.1.md)

## [1.10.0] - 2026-12-24

### Added
- **Snowy Christmas**, a theme for the web app and Island: snow falls over a pine forest and rests on every card. Light mode is
  a winter morning, dark mode is Christmas Eve; the light/dark button switches. Settings, Appearance has **Falling snow** to
  stop it, and it holds still when your system asks for less motion.
- **YouTube and Twitch pages** (Apps, or Browse on Home): your subscriptions, playlists, who's live, search, categories,
  past broadcasts and clips, with the player on top and Twitch's own chat beside it. It keeps playing in the corner while
  you use the rest of Lumi. Save, play next, pin, mute and group are Lumi's own lists on this PC.
- **Live Claude and Codex conversations** on the Code page and Home: the ones from the desktop apps and Lumi's own, under
  the same ID, as they happen. Codex messages work even while ChatGPT has the conversation open; a session open in Claude can
  be watched. Projects other than Lumi's are watch-only until you turn them on. `LUMI_DESK_SYNC=0` brings the quick chat
  pages back (`docs/desktop-sync.md`).
- **Discover on YouTube and Twitch.** YouTube: new videos from channels yours recommend and you don't follow, what's popular
  by topic and country, topics you add, "More like this", and filters for search. Twitch: live channels you don't follow in
  the categories yours stream, the day's clips, pinned categories, and live channels, clips and past broadcasts by category,
  with language and tags. **Surprise me** picks something. YouTube searches went from 20 to 90 a day.
- **Steam's store has a front page** in Lumi: featured games with screenshots, special offers, games like the ones you play,
  categories, and whole lists and search results with filters.
- **Holodex has a page** beside YouTube and Twitch instead of a card at the bottom of Home, and **Live now** is one row, on
  Home and those pages, of everyone you follow who is live on any of the three. Scroll it sideways or use its arrows.
- **For you** on Home replaces New videos: your channels' newest and suggestions, with **Refresh** for others.
- YouTube and Twitch sign-ins and "Open on" links open in your own Firefox, where you're already signed in, whichever
  browser shows Lumi. `LUMI_LINKS_FIREFOX=0` turns it off.
- Steam deals, new releases and your price watch on Home, and store filters for discount, price and genre.
- **Seasonal looks**, starting with Christmas (December 15 to 26): winter art for Lumi and Lux on Home, in small faces and the
  empty chat, on top of any theme, light or dark. **Usual art** on Home puts it aside; Settings,
  Appearance has the dates, your own pick, a preview and the off switch. It works offline and is kept per browser. Lumi or
  Lux may mention the holiday once (`docs/seasonal-experiences.md`).
- **A new wake-up screen.** Lux chases Lumi for her tablet along the bay while Lumi starts. When everything is up, or
  you press Skip, they drop off the bottom, grab the edge of your screen, heave themselves up
  together, press against the glass until it breaks, and pop out in front of the app; the pieces fall away. A second press goes straight in. There is no
  Enter button any more, and anything that failed to start is said in a notice. With reduced motion it is one still picture.
- PC control starts when you ask: say or type "open Notepad and write a packing list" to Lumi on this PC and she does it,
  then tells you how it went. Turn it off with **Start when I ask** on the PC control page. She still asks before anything
  that sends, saves or deletes, and what she never touches is the same.

### Changed
- **Home is a personal hub.** What needs your answer comes first, then agent progress and notifications, recent chats and
  today's schedule, your YouTube, Twitch and Holodex feeds, and Steam. A percentage shows only when the task gives one
  or its plan has a known number of steps. The daily brief, classes, recent runs and connections are one click below.
  Same layout in every theme; on a phone, the art, greeting and recent chats.
- One **Characters** page for Lumi, Lux and your own characters, in place of Personas, Profiles and Voice library. Old
  links and pins open the right tab.
- **Steam, YouTube and Twitch on Home.** Your last played games with Play buttons (the full Steam page opens from
  there; it left Apps and Activities), plus who's live and what's new from everyone you follow on YouTube and Twitch, once you
  sign in there (read only), with an alert when someone goes live. Without signing in you can add channels by hand.
  Videos and streams play on the page. Switch it off under Connections (`docs/home-channels.md`).
- Every page has a **Home** back button at its top left, the chat too.
- The Lumi logo and name at the top of the sidebar open **Home**, and Lumi starts there. A page you open from Settings
  keeps Settings highlighted instead of Apps.
- `!pc <task>` starts the task instead of filling in the form.

### Removed
- Robinhood: its page, stock research ("Help me choose"), the trading scanner and their tools. Your saved sign-in and logs
  stay in `data/` until you delete them.

### Fixed
- YouTube go-live alerts: the check failed every time.

Notes: [RELEASE_NOTES_v1.10.0.md](docs/releases/RELEASE_NOTES_v1.10.0.md)

## [1.9.1] - 2026-12-23

### Fixed
- 1.9.0 stopped with an error on start: it had lost the module behind Ctrl+Shift+Space, which is back. A new test looks
  for names nothing defines in every file.
- The background screen watcher no longer fails when it checks what it saw for secrets.

Notes: [RELEASE_NOTES_v1.9.1.md](docs/releases/RELEASE_NOTES_v1.9.1.md)

## [1.9.0] - 2026-12-23

### Added
- Lumi and Lux decide for themselves when to speak. After every line both of them, and silence, bid for the next moment
  (`modules/director.py`), so there is no fixed order. Each prepares her answer while the other is speaking, can cut in or
  make a sound over the top, and drops what she prepared when you speak or something happens.
- They share what they notice on your screen, in games and in music (`modules/perception.py`), and react to it differently.
- Long talks: `!duo 30m <topic>` or the new Duo menu above the chat, up to 3 hours. Join and leave without them starting
  over, and set how often they start by themselves.
- A **Code** page in place of the Claude and Codex pages, with Lumi's agents, your uncommitted changes, reviews by Claude or
  Codex, and a terminal that shows you a card before each command.
- Switches for the apps not everyone uses, on Connections. One that isn't set up stays hidden, with its tools.
- The Tasks page also lists runs you started in agent mode, with Pause, Cancel and Steer.
- `scripts/duo_eval.py` runs and measures a test talk.
- An illustrated office on the Office page and in the Island: Lumi or Lux at the lead desk (both in Duo) and helper
  robots for the other agents, with poses that follow what they're really doing. The pixel office is one click away and
  is used if the new art can't load. `scripts/build_office_art.py` rebuilds the art.
- The office follows your agent teams. Every team chat has its own room, seated with the agents that project uses (your
  own too). Lumi puts a card per step on the whiteboard, an agent takes its card to its desk, finished work is handed to
  whoever needs it next (back to the Coder when the Checker finds something), an agent that needs your OK raises its
  hand with Approve and Decline, and the answer waits on Lumi's desk with a button to the chat. Room cards show every
  project at once; looking into one doesn't switch your chat. Click an agent for its task, time and result. One team
  works at a time; the others say Next, Paused or Waiting, and why.
- Fog, a tenth theme: a quiet, misty morning in soft grey-blue. Written by Lumi's own agent team.

### Changed
- Every web search, encyclopedia, weather and news lookup goes through `modules/retrieval.py`: a second source when one
  fails, one cache, and the source named. Weather with no place named uses your city from Settings, not a fixed one.
- Duo talks on `qwen3:8b` (the `Duo` role in `LUMI.md`).
- An agent team runs up to two looking-up steps at once when neither needs the other.
- The office respects reduced motion, and approval cards always stay whole and in view.

### Removed
- Placing Robinhood orders. The page is read only: portfolio, scanner and research stay.
- Seven modules nothing used any more, and 22 unused functions ([the list](docs/history/v1.9.md)).

### Fixed
- The agent team stops going in circles: its agents use the model's whole window instead of half of it, get a file again
  when they ask for it, and have the files of a folder you name in front of them.
- "Don't search the web" no longer adds a web research step, and a reviewer of your own that finds nothing wrong no longer
  sends the Coder to fix it.
- Cancel run works while an approval card is waiting (the card goes away) and in the middle of a thought.
- While a team works, or you type in a team chat, Lumi doesn't load other models beside the team's, which made it several
  times slower.
- The notices button no longer covers Send when a long message meets the team's panel on a narrow window.

Notes: [RELEASE_NOTES_v1.9.0.md](docs/releases/RELEASE_NOTES_v1.9.0.md)

## [1.8.0] - 2026-12-23

### Added
- Lumi can code: in agent mode she reads long files in parts, changes one passage at a time (`edit_file`), makes new
  files and runs the tests, in her own `modules/` and `web/` too. Every change to her own code asks first and the card
  shows the diff. An edit that can't apply or would break a Python file is turned down before you're asked. The approval
  gate, the money and PC-control code, secrets, state, hooks, the SDK and the installer stay locked.
- The agent team works on files: every agent that looks things up can read Lumi's folder, and the Coder (and your own
  agents, if you tick it) can make and change files and run commands. Each change and command shows its card first, with
  the diff; one you said no to isn't asked again. Plain background tasks stay read only.
- `scripts/perf_code.py` grades her on real edit jobs.
- See what the agent team thinks: while it works, the panel in the chat shows each agent's thoughts as they are written
  and what it searched and read in between, and the finished answer keeps them folded above it. On this PC only, never
  on the phone. Thinking level low turns it off and is faster.

### Changed
- Lumi can run any program in agent mode, with pipes and chains, instead of a fixed list. Anything outside the old list
  runs in PowerShell and always shows its card, even in YOLO mode.
- Coding turns use `qwen3.5:9b` with a 16K window (was `qwen2.5-coder:14b` at 4K).
- The Island's Quick Claude tab is now Claude: a Claude / Codex switch in the same tab, with the Claude-only controls
  (Code/Chat, Edit, model, claude.ai) hidden while Codex is chosen.

### Fixed
- A path such as `web/themes/index.json` was opened as a web page and refused as "a private network"; she is now told it
  is a file and to read it.
- The agent team no longer goes round in circles or makes results up: a search repeated in other words is refused, a step
  that says it couldn't do its job counts as failed, a Coder that stops with nothing changed is sent back once, what the
  Checker finds goes back to the Coder once, and the list of changed files under the answer comes from what was really
  written. A request about her own project goes straight to the Coder,
  who starts from the folders and examples already there; the web is only used for it when you ask. A JSON file with a mistake in it is caught, like Python.
- `read_file` could hand back another folder's file of the same name when the one asked for didn't exist, so she "read"
  files that were never made. It now says the file isn't there.
- An approval card for a command shows the command itself, whole, line by line. A hidden carriage return can no longer
  start a second command without a card in YOLO mode or under an approved plan, `dir env:` asks first, and a command
  too long to show in full is refused.
- What the agent team was thinking stays on this PC: task updates sent to every signed-in device now carry only the
  task's number and status. Pause, Resume and Cancel in the team panel work, and thoughts fill in again after the page
  reconnects.
- `.env`, `data/API/`, `data/memories/`, saved token files and her browser profiles can't be read, searched or changed
  with her file tools any more, so a web page can't talk an agent into fetching a key. A command that names one asks.
- "Compare Node.js and Deno" or "a list of web/mobile developers" is no longer taken for a change to Lumi's files, a
  search for another city, date or folder isn't refused as a repeat, and "I couldn't find X, but…" isn't a failed step.
- The files a request names, with one whole example folder, stay in front of the team for the entire job, and a new folder
  is compared with the ones beside it for missing files and settings.
- When the team's Checker reported problems, its step counted as failed; it now counts as done.
- On a Mac or Linux PC without PowerShell, commands outside the everyday list run in the system's own shell.

Notes: [RELEASE_NOTES_v1.8.0.md](docs/releases/RELEASE_NOTES_v1.8.0.md)

## [1.7.0] - 2026-12-22

### Changed
- In a long chat her first word comes in about half a second instead of nearly three, and her model gets ready while you
  are still talking or typing (`docs/performance.md`).
- In a game, or in Gaming Mode, a reply shares its work between graphics card and processor: about a quarter of the
  stutters while a game is busy. With no busy game, replies in Gaming Mode are about half as fast.
- Memory work in the background no longer holds up a reply.
- Lumi starts faster and uses less: about 1.0 GB of memory at idle instead of 2.5 GB, and the desktop pet no longer
  keeps the graphics card busy (`docs/performance.md`).
- When a full-screen game is in front, or you've been away for 15 minutes, her idle models leave the graphics card by
  themselves (`LUMI_GOVERNOR=0` turns this off).

### Added
- The website answers whether Lumi slows down games.
- `!perf` shows the CPU, memory and models Lumi is using right now.
- `scripts/perf_bench.py` measures idle cost, start-up, models, graded questions, conversations, tool jobs and
  pictures, and a game's frame times while a model works.

### Fixed
- She no longer makes up answers as readily when you ask about your own life and she wasn't told.
- Hard questions could come back as just "...", because thinking used up the reply limit.

Notes: [RELEASE_NOTES_v1.7.0.md](docs/releases/RELEASE_NOTES_v1.7.0.md)

## [1.6.0] - 2026-12-22

### Changed
- New sidebar: your chats and projects, with Search chats, **Apps** and **Settings** on top. Every page is one
  click away in the Apps panel, where the pin keeps one in the sidebar.
- The floating Quick tools button is gone. Screenshots, Files, Clipboard and Connections are in Apps.
- The website shows PC control and Steam, and its app pictures were retaken with the new sidebar.

### Added
- PC control: press Ctrl+Alt+C in any app and type or say what Lumi should do; she clicks and types in your apps
  while you watch. Correct her, stop her or take over at any time. Lumi's own model, Codex or Claude decides the steps (`docs/pc-control.md`).
- Steam: every game you've played with hours, achievements, news and your screenshots, plus the store with trailers,
  reviews and a price watch, on a new Steam page and with `!steam`. Play, install and uninstall from there; buying
  stays in Steam (`docs/steam.md`).
- Robinhood orders: preview and place a stock order from the Robinhood page. Off by default, capped per order,
  and sent only by your own click; Lumi and Lux can't place one (`docs/robinhood.md`).
- Help me choose, on the Robinhood page: Lumi's own model, Claude or Codex reads real prices and news and explains
  up to three choices, plus waiting, in plain words. Picking one previews the order; you place it.
- Live English subtitles for Japanese streams, all local: Watch with subtitles on the Holodex card, or
  Subtitles for any sound on this PC (`docs/activity-feed.md`).
- Clicking by sight (`LUMI_VISION_ACTOR=1`) uses the small Reflex model when it is in Ollama: about twice as fast, and it
  says when something isn't on the screen instead of clicking anyway (`docs/vision-click.md`).

### Fixed
- A see-through game overlay or the empty desktop no longer counts as a fullscreen app.
- Push to talk: the switch in Settings, Hotkeys now controls the mic (it only listens while the keys are held),
  letting go of a function key ends the hold, and changing another shortcut no longer turns it off.
- On a phone the ☰ menu opened as a sliver behind the page.
- Holodex: clicks were lost when the card redrew under the pointer; adding or removing a group did nothing
  once a group list was saved; refresh on a group returned an old copy; a failed group never retried.

Notes: [RELEASE_NOTES_v1.6.0.md](docs/releases/RELEASE_NOTES_v1.6.0.md)

## [1.5.0] - 2026-12-21

### Added
- Chats, group chats and projects with their own instructions and agent team; they replace the channels.
- Instant control: clear video and page commands run in Firefox without a model (`docs/instant-control.md`).
- Settings, Hotkeys: rebind Lumi's shortcuts from the web app, live. Push to talk (Ctrl+Alt+P), stop and
  mute (Ctrl+Alt+M), swap Lux (Ctrl+Alt+S).
- A mic button (web and Island) and a sound mixer for Lumi, Lux, songs and other apps.
- Voices per character on the Voice page, and Import my voices from your Fish Audio account.
- Risk tiers, an undo journal (`!undo`) and a kill switch for agent actions; approvals from Discord buttons.
- Off by default: triggers (`LUMI_TRIGGERS`), vision clicking (`LUMI_VISION_ACTOR`), the desktop overlay
  (`LUMI_DESKTOP_OVERLAY`).
- Lumi can search, open, read, scroll and go back in your own Firefox through the new Firefox add-on,
  with clicks and typing needing your yes each time (`docs/firefox-browser.md`).
- Ears and a wing that move, for avatars that have them: they follow her mood, trail head turns and
  flick or flutter now and then. VTube Studio gets three inputs (`LumiEarLeft`, `LumiEarRight`,
  `LumiWing`; map them to your model once), the web avatar uses `ParamEarL`, `ParamEarR` and `ParamWing`.
- **Lumi and Lux for VTube Studio.** Both Alt Rig models can be downloaded from the website's new models
  page, which also has the emote and sticker gallery (`scripts/build_model_packs.py`).

### Changed
- The web app is redesigned: six main pages, a compact sidebar, and nine themes on one shared layout.
  The Island is simpler too, and there is no Agent mode button.
- The Hotkeys and Instant control settings are redesigned: a keyboard that shows Lumi's keys, shortcuts you
  change by clicking and pressing, clashes explained where they happen, Undo, and changes that save at once.
- A new, simpler website. Lumi and Lux are live in the hero (they follow the cursor, talk and react
  to clicks), an animated player shows what they do, and the models page lets you try their
  expressions. Phones, data savers and reduced motion get still pictures. The browser demo uses the new Lumi.
  Each sister has her own full-body scene, Duo has its own section, and real app screens show calls,
  approvals, the live browser and the diaries.
- The Island, the desktop app and the Windows installer show Lumi and Lux's new portraits and icon, and
  every README and docs screenshot was retaken with the new models.
- Curious and thinking are regular emotes for both sisters, drawn as matching pairs: ten each, with no separate section.
- Project Lumi has a new icon, a mint halo over an ice-blue crystal: on the website, the web app, its Home Screen
  icon and the Discord server icon file.
- Release notes live in `docs/releases/`.

### Fixed
- The mic shortcut works with any key combination; before, only `\` was understood by its listener.
- Settings on a phone: the sections are one row you swipe, and no longer cover the page.
- The Live2D avatar on the web (Stage, the VTube Studio fallback, calls and the OBS overlay) moves again:
  the Live2D plugin had no clock, so the model was drawn but stayed frozen. Each scene now drives its models.
- The call panel's frame no longer covers the status text when a full-body avatar is showing.

Notes: [RELEASE_NOTES_v1.5.0.md](docs/releases/RELEASE_NOTES_v1.5.0.md)

## [1.4.0] - 2026-12-18

### Added
- Codex page (`modules/codex_chat.py`, `web/codex_page.js`): chat with Codex on your ChatGPT plan
  through the signed-in Codex CLI (no API key; an API-key sign-in is refused), with plan usage,
  context, models and reasoning effort, sessions, and your Codex threads (continue one from Lumi's
  folder). Read-only; host only.
- The sidebar groups Claude and Codex under an "AI assistants" label; a saved sidebar with Claude
  gets Codex added after it once.

### Changed
- The quick dock's Ask Claude panel is removed; Ctrl+Shift+K opens the Claude page.
- The website (`site/`) is redesigned: a forest and mint look, real screenshots of the app in a
  tabbed tour, Lumi and Lux side by side with a Duo demo, a diagram of what runs locally and what is
  optional, a three-step install per system, a roadmap, an FAQ, and `robots.txt`, `sitemap.xml`,
  a social preview image and structured data. The demo, install scripts and downloads are unchanged.
- Website polish: sections alternate between Lumi's mint and Lux's crimson, screenshots are shown
  whole and open full size in a viewer, a larger hero Lumi and Download button, bigger and lighter
  small text, trait chips on the character cards, avatars in the Duo preview, a clearer local and
  optional services diagram, and a footer with link columns.
- Starting or answering a call from the phone now needs `LUMI_CALL_REMOTE_START=1`: it opens the
  PC's mic. The phone can still end, mute and follow a call.

### Fixed
- Wake word: unarmed speech no longer cuts her off while she talks (`mic_input._on_chunk`, and a
  final that would interrupt); a custom phrase like "hey flux" no longer arms Lux.
- Call mode: her own echo can't end a call by sounding like "hang up" (echo is checked first).
- Replies keep `arr[0]`, `list[str]` and markdown link text: only word-only, invented tags such
  as `[glancing]` are stripped (`emotion_tags.TAG_SHAPED`).
- Memory consolidation: a retry redoes only the sister that failed, so a diary isn't written
  twice; a queued shared fact waits while no approval window is open instead of being dropped.
- Co-op: a card button pressed before any game status no longer leaves co-op unable to send
  orders; `!coop online` isn't read as `!coop on`; status lines run on one worker, in order.
- Live browser: a bad click or scroll value from Take over is refused (400), not a 500.
- Web: the VTube Studio fallback panel takes its own row on screens under 900px instead of
  covering messages and card buttons; the Quick tools button sits above Send in the chat; the
  minimised call pill moved to the bottom centre (hidden in the chat, where the Call chip shows
  the call); running chat cards update their clock in place, so a click is never lost; the call
  screen's timer runs only during a call; the live browser card's inputs follow the light theme.
- Island: your own personas show with their name and colour (bubbles and typing); memory,
  website and form approvals say what they are, and a form submit is marked "check carefully".
- VTube Studio: the idle squint is fixed.
- Tests: the consolidation dry-run CLI test pins its clock, so it passes on any day.

Notes: [RELEASE_NOTES_v1.4.0.md](docs/releases/RELEASE_NOTES_v1.4.0.md)

## [1.3.0] - 2026-12-17

### Added
- Memory consolidation (`modules/memory_consolidation.py`, `!consolidate [dry]`,
  `python -m modules.memory_consolidation --dry-run`): nightly per-sister diary (`type: diary`)
  and lasting facts (`type: semantic`) from the last day's short-term memories, relational
  memories and room lines (`chat_archive.since`), one Researcher-tier call (keep_alive 30 s);
  shared candidates queued in `data/tasks/consolidation_pending.json` and asked through
  `add_shared_fact` when you're back; pruning of faded `short-term` rows (the first scheduled
  night only previews); `consolidation` chat card; Memory page Diary filter
  (`/api/memories?type=&persona=`); log `data/tasks/memory_consolidation.jsonl`.
- Wake word (`modules/wake_word.py`, `web/wake.js`): transcript and openWakeWord engines,
  arm window, phrase stripping, echo-safe, no barge-in from the wake word; `/api/status`
  `wake`, `wake_state` push, `/api/wake`; extra `wake`; `docs/voice.md`.
- Call mode (`modules/call_mode.py`, `web/call.js`, `web/call.css`, `!call`): call session
  with timer, mute, captions and speaker, hang-up flushes TTS, max length, opt-in idle ring;
  `GET/POST /api/call`, `call_*` socket events; `CallAdapter` / `LocalAdapter` seam.
- Live browser card (`modules/live_browser.py`, `web/live_browser_card.js`): `browser` chat
  card with live frames from the existing screencast, Take over / Hand back / Close, domain
  policy `data/tasks/browser_domains.json`, approval for unlisted domains and form submits,
  password fields refused, session timeout.
- OBS overlays (`modules/overlays.py`, `web/overlay/`): `/overlay/avatar`,
  `/overlay/captions`, `/overlay/now-playing`, `/overlay` socket namespace, loopback only,
  optional `LUMI_OVERLAY_TOKEN`; `docs/obs-overlay.md`.

### Changed
- `recall_memory` skips diary rows; the wake word does not gate the mic during a call.
- `MicInput` gate hooks (wake word, call mute, spoken "hang up"); TTS reports line start and
  end for the captions overlay; `live2d-stage.js` takes `base`, `frameEvent` and `passive`.
- Island 1.3.0.

Notes: [RELEASE_NOTES_v1.3.0.md](docs/releases/RELEASE_NOTES_v1.3.0.md)

## [1.2.0] - 2026-12-17

### Added
- Stateful chat cards (`modules/chat_cards.py`, `web/chat_cards.js`): approval, agent task,
  timer, image and co-op cards after their message; `cards_join` / `chat_card` /
  `card_action`, `GET /api/cards`, `/api/cards/image/<id>`; `data/tasks/chat_cards.json`.
  `LUMI_CHAT_CARDS`.
- Shared-memory approval (`modules/shared_memory_gate.py`): `save_relation` and
  `add_shared_fact` ask through a `share_memory` card (never always-allowed);
  `data/tasks/shared_memory_decisions.jsonl`. `LUMI_SHARED_MEMORY_APPROVAL`,
  `LUMI_SHARED_MEMORY_APPROVAL_TIMEOUT_S`.
- Soul container: `persona_registry.persona_transform(persona_id, stage, payload)` with
  `pre_prompt` / `post_response` chains, `register_transform`, a 50 ms budget, no model calls;
  `modules/emotion_tags.py`; `other()` / `duo_key()`.
- Co-op Minecraft (`modules/coop.py`, `!coop`): her own goal from game events, orders through
  `GameManager.send_directive`, progress card. `LUMI_COOP`.
- Speaking profile in `VtubeStudio.compute_frame` (VTS and web): eased sway and eye contact,
  per-avatar Follow speech. `LUMI_SPEAKING_PROFILE`, `LUMI_FOLLOW_SPEECH`.

### Changed
- Avatar touch: one gate per avatar (`avatar_touch.gate_for`) shared by her VTS and web faces,
  one reaction per `LUMI_TOUCH_COOLDOWN_S` (20 s), nothing while a reply plays.
- History eviction by whole turns (`signals.split_turns`): window, cap, hard cap, summary and
  boot load cut between turns; limits unchanged (30 / 50 / 200).
- Duo and the chat reply cleanup go through the persona hook; outputs unchanged (snapshot test).
- Island 1.2.0.

### Fixed
- `agent_tools._safe_path` refuses absolute paths outside the workspace on every OS
  (drive-relative `C:foo` and UNC included).

Notes: [RELEASE_NOTES_v1.2.0.md](docs/releases/RELEASE_NOTES_v1.2.0.md)

## [1.1.2] - 2026-12-15

### Added
- Two-slot web fallback avatar: Lux's own Live2D model shows beside Lumi's in the chat while
  her VTube Studio (port 8002) is down and she's in the chat (Duo or Lux). Model folder in
  `data/avatars/live2d_lux.json`; routes `/api/avatar/live2d/lux/{status,file/...}`.
- `/api/status`: `chat_mode` and `vts_lux` (`state`, `detail`, `connected`).
- `StageMotion(persona=...)` and the `avatar_frame_lux` socket event; `avatar_stage_on/off`,
  `avatar_touch` and `avatar_reaction` carry `who` (absent means Lumi, so old clients still work).

### Changed
- Each web avatar's mouth moves only on her own lines (`signals.speaking_as`); Lumi's still
  moves for Lux while Lux has no face on screen.
- `web/live2d-stage.js` draws every model of a panel on one shared canvas (`mount(host, {scene})`),
  which resizes with its element, not only with the window.

### Fixed
- A second Live2D canvas drew nothing: `pixi-live2d-display` keeps one global shader set tied
  to the first WebGL context.

Notes: [RELEASE_NOTES_v1.1.2.md](docs/releases/RELEASE_NOTES_v1.1.2.md)

## [1.1.1] - 2026-12-15

### Fixed
- Duo: Lumi's speculative draft was claimed before name routing, so a message naming Lux got
  Lumi's reply. `prompter._claim_speculative` drops it when Lux or both are named.
- Speculative drafts that are empty, errored, unbuilt or echo the system prompt are rejected
  (`speculative.unusable`, `echoes_prompt`).
- `duplex.trails_off` no longer holds a final ending in `?`/`!`, or a period on
  that/I/we/you/they (`ENDS_A_SENTENCE`).
- Web typing bubble names whoever is writing (`/api/status` `thinking_speaker`).
- Relational recall reads entries directly when Chroma's vector index lags a fresh write.

Notes: [RELEASE_NOTES_v1.1.1.md](docs/releases/RELEASE_NOTES_v1.1.1.md)

## [1.1.0] - 2026-12-15

### Added
- Split speech: continuation window (`CONTINUATION_S`, 2.5 s) and trail-off hold
  (`HOLD_REPLY_S`, 1.5 s); only strong words barge in; `[Turn]` timing log.
- Lux's own `HybridIndex` (`lux_memory`) with ownership checks on recall.
- Second VTube Studio controller for Lux (port 8002, `vts_lux_status`, `LUMI_VTS_LUX`).
- Persona registry (`modules/persona_registry.py`) and relational memory
  (`relational_memories`, per-sister views).
- Autonomy layer, no model calls: persona state files, theory of mind, `LiveEvent`,
  `## Prosody` (`LUMI_TOM`); `scripts/migrate_persona_state.py`.

### Changed
- Curiosity notes have an owner; each sister surfaces only her own.

Notes: [RELEASE_NOTES_v1.1.0.md](docs/releases/RELEASE_NOTES_v1.1.0.md)

## [1.0.1] - 2026-12-14

### Security
- Minecraft bot control API (127.0.0.1:5058) requires `X-Lumi-Token` (`MC_API_TOKEN`).

### Added
- Chat archive in SQLite with "Load older messages"; socket push instead of history polling.
- Web avatar while VTube Studio is down; Lite Mode for small GPUs and Raspberry Pi.
- `actions/force` in the SDK; `pip install ./sdk`.

### Fixed
- Discord voice survives DAVE resets and reconnects; barge-in ignores coughs; memory
  reflection drops her own words.

Notes: [RELEASE_NOTES_v1.0.1.md](docs/releases/RELEASE_NOTES_v1.0.1.md)

## [1.0.0] - 2026-12-14

First complete release: Lumi and Lux together (profiles, Duo routing, separate memories),
custom personas, voice and loop fixes, and a phone-ready web app.

Notes: [RELEASE_NOTES_v1.0.md](docs/releases/RELEASE_NOTES_v1.0.md)

[1.1.2]: https://github.com/SteveJaman/lumi-ai/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/SteveJaman/lumi-ai/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/SteveJaman/lumi-ai/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/SteveJaman/lumi-ai/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/SteveJaman/lumi-ai/releases/tag/v1.0.0
