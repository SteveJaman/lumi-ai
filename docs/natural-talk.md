# Talking without turns

Lumi and Lux used to wait until nothing was playing, pause a second or two, then speak. People don't: the usual gap is about
0.2 s and they often start over each other's last word ([Moshi paper](https://arxiv.org/html/2410.00037v1), section on turn-taking).
How Neuro-sama does it isn't published, so this follows what is known about people, not her code.

## Between the sisters

- **Early starts.** Her line goes to the voice while her sister's last sentence is still sounding. `RoomState.beat` picks when
  she starts, from half a second before the end to a short breath after it; sooner when she badly wants the line or it's heated,
  0.7 to 1.6 s for a new subject or after something painful. The end of the first line plays on under the second (`tts._Tail`).
- **Talking over each other.** A cut-in no longer waits for the end of a sentence: the one speaking trails off within 0.45 s
  (`CUT_TAIL_S`) and the chat keeps the words that came out, ending in "—" (`heard.cut_short`). Never when something hurts.
- **Sounds.** A laugh, a groan or an "mm" over a long enough line comes more often, and not over its first word.
- You talking stops both of them.
- Only on this PC's speakers with the streamed Fish Audio voice. In a Discord call it's one voice at a time, as before.
  `LUMI_OVERLAP=0` brings that back everywhere.

What limits it: the next line is written while the present one plays, which takes about 2.5 s. After a line of three words there
is still a short wait.

## Between you and them

- **The model stays ready.** After ten quiet minutes the talk model left the graphics card, and your next sentence waited 12 s or
  more for it. While the mic is on and you're at the PC it stays (`Governor.stay_ready`, about 8 GB of graphics memory). Not when
  muted, in a game, or when another big model is in use. `LUMI_STAY_READY=0` turns it off.
- **Nothing you say is thrown away.** The speech library drops sound when 3 s of it is waiting. One busy part of Lumi was enough
  to get there, because Python gave each part 5 ms at a time: measured, the queue reached 102 pieces with one busy part and 0 at
  0.5 ms. It is 1 ms with Windows' fine timer since v1.10.8 (`modules/thread_timing.py`): 0.5 made waiting parts spin
  ([performance.md](performance.md)). 19 s may wait now.
- **Better hearing**: `base.en` when it's already here ([voice.md](voice.md)). A question ends your turn after 0.6 s; the other
  waits are unchanged, since shorter ones cut people off mid-thought.

## Added in 1.10.5

- **Finished is finished.** After two short agreeing lines in a row ("It's a solid name." "Hard to beat.") they change the subject,
  or wait for you if it was yours (`director.settled`). While your story is still going, neither starts on something else.
- **Laughs that fit.** A sound over the other one's line used to follow an exclamation mark. Now the talk model says in one letter
  whether the line is a joke, a dig, serious or plain (about 0.2 s, `duo._taken`).
- **They know you're talking.** The flag that keeps them quiet while you speak was read in seven places and set in none. The mic and
  the Discord voice channel set it now.
- **Mood in the sound.** The voice answers sound cues such as [laughing] and [sighing] but hardly the moods, so a mood is put in on this PC:
  at most 7% slower or quicker without changing her pitch, and a few decibels (`modules/delivery.py`). Lux's quicker `pace` in
  `LUX.md` works for the first time, too. `LUMI_DELIVERY=0` turns it off.
- **Eyes.** They look at you, tilt their heads and nod now and then while you talk, and glance at the sister who is talking. Lumi is taken to
  stand on the left; `LUMI_SISTER_SIDE=swap` if it's the other way round.

## Tried and left out

- Free-form voice cues ("[soft and gentle]", "[dry, deadpan]"): never read aloud, but over 30 clips the pace and pitch changed no
  more than between two takes of the same line.
- Her own pace per sister: the free Fish Audio voice refuses any speed but normal.
