# Natural presence: how 1.10.5 fits together

What 1.10.5 changes in how Lumi and Lux notice, decide, sound and look. Nothing here is a new framework: each step already had an
owner, and this release fills the gaps between them. How well it works: [natural-presence-evaluation.md](natural-presence-evaluation.md).

## One path from something happening to somebody hearing it

| Step | Who owns it | New in 1.10.5 |
|---|---|---|
| Notice | `perception.py` (events), `mic_input.py` (you), `discordClient.py` (others) | `signals.human_speaking` works: the mic and the voice channel set it. Each message says who sent it and where |
| Understand | `duo._notice`, `conversation.py`, `company.aimed` | Whether a friend's line is meant for her, for the room or for somebody else |
| Remember | `memory.py`, `inner_life.py`, `gameroom/store.py` | Nothing a guest says is ever learned as yours. Lessons counted from finished matches |
| Decide | `director.py` | `settled`: a subject two short yeses have closed. No wandering off while your story is going |
| Feel | `Scene.gentle`, `persona_state.py`, the cue in her line | `duo._taken`: how the listener takes her sister's line |
| Speak | `tts.py` | `delivery.py`: the mood as tempo and loudness, Lux's own pace. `company.may_hear`: what may go to a channel |
| Look | `vtubeStudio.compute_frame`, `vts_motion.GazeController` | `listening` and `sister` looks, the same in VTube Studio and the web faces |

No state is kept twice. The new modules hold almost none: the mood of the present reply (`delivery`), sentences cleared for a
channel (`company`), and one file, `data/tasks/people.json`, with names of people met on Discord.

## Other people: one door

Before 1.10.5 a message from anybody on Discord went down the same path as yours: memories, documents, chat history, commands, agent
mode and the screen look were all in reach, and a private reply could be spoken into a channel with friends in it.

Now `Prompter.run` looks at who wrote the entry before anything else runs. A guest's message goes to `_guest_turn`: one model
call without tools, from her character card, the rules for company and what was said in that channel. It has no way back to the
normal path. Your own message goes there too when others are listening. On the way out only sentences registered for the channel
(`company.say_there`) are sent to it, so a new feature that speaks is private until somebody decides otherwise.

If the owner isn't known, everybody is a guest. A guest is never recognised by name or voice, only by the account that spoke.

## The mood in the voice

`delivery.shape_for` reads the cue the model already writes at the start of a line. A mood lasts for the rest of that reply at
half strength, and ends with your next message or another cue. `Shaper` is a WSOLA time stretch that works on sound as it arrives:
it moves 20 ms windows closer together or further apart and picks the join that fits, so her pitch stays. It costs about 5 ms for
two seconds of speech and needs the first 48 ms of sound before it can begin, which arrive long before she starts to play. Any clip that isn't 16-bit mono comes back untouched.

## What stayed out

- **No model for turn-taking.** `director.bid` and `quiet_bid` still decide by rules; nothing measured asked for more.
- **No constant screen watching.** Screen awareness is still off until you switch it on, with the same list of allowed apps.
- **No new games, models, services or training.** Gemma 4 12B still talks.
- **Raspberry Pi and Lite Mode.** Without numpy the voice plays as it comes; the listener's judgement needs the talk model and is
  skipped for any other.
