# Avatar toggles and mood attitude

Two layers on top of the VTube Studio motion engine (`modules/vts_motion.py`, `modules/vtubeStudio.py`).

## Accessory toggles (`modules/vts_toggle_manager.py`)

A toggle is a friendly name for a VTube Studio hotkey that switches part of the model on or off
(hat, jacket, a frog hat you add later). VTS hotkeys only flip, so Lumi tracks each one's state and
fires the hotkey only when the state must change; the new state is recorded only if firing worked.

- Built-in: hat, jacket, bag, skirt, ponytail_l, ponytail_r, controller, heart_eyes, spiral_eyes, darkened.
- Your own: `LUMI.md` → `## VTube Studio Toggles`, list items only:
  `- frog_hat: ToggleFrogHat @ ctrl+shift+1`. `not Hotkey` means the hotkey hides the item.
  The `@` key combo is the one bound to the hotkey in VTS: Lumi fires outfit hotkeys by keyboard
  (`USE_KEYBOARD_HOTKEYS_ONLY`), because `HotkeyTriggerRequest` does nothing for ToggleExpression
  hotkeys on some models. A hotkey the connected model doesn't list and no combo can reach is refused.
  Toggle names are read once at start-up: restart Lumi after editing the section.
- Chat: the model calls `vtube_set_expression(name, enabled)` (its name list comes from the
  config). `vts_toggle_accessory(toggle_name, state)` is accepted as an alias; leave `state` out
  to flip. It is not offered as a second tool, so the local model sees one way to do it.

## Mood attitude (`modules/vts_personality_animator.py`)

Lumi's persistent mood (`modules/mood_engine.py`) shows in how she holds her face. With no strong
feeling she is **bratty**: a small head tilt, one brow up, a little smirk, bright eyes. Stronger
moods take over: smug (tilt, side-eye, one brow up, smirk), annoyed (a pout: head turned away,
side-eye, brows slightly in, mouth down a touch), sleepy (heavy lids, drooping head), curious
(opposite tilt, brows up). A feeling shows only at 35% strength or more, and annoyance needs 55+
(or a streak of 3 barge-ins). The mood is read about once a second; offsets ease in and out over
about a second.

"Mischief flicks" keep her lively. Each snaps in within about 0.1 s and fades over 1.5 s:
- **smirk:** a sharp tilt, narrowed eyes and a smirk.
- **tease:** brows up, wide eyes, a grin, chin up.
- **hmph:** head turned away, eyes shut, a little pout.

Bratty flicks come every 5–12 s, in a random direction and of any of the three kinds. Smug
flicks (smirk only) and annoyed flicks (hmph only) come every 8–20 s.

The mood itself cools off between events, not only when the next one arrives. Annoyance gets
back to normal within about half an hour, the barge-in streak ends after two quiet minutes,
and the other feelings take hours. So a few barge-ins (the mic hearing you talk over her) no
longer leave her scowling.

`compute_frame` adds the offsets to head, brows, lids, smile and gaze. While Lumi speaks or an
emotion tag plays, the attitude drops to 40% so the sentence's emotion reads first. The side-eye
applies only in idle/attentive gaze, never when she looks at the camera for an approval, reads
or thinks. The web Stage uses the same `compute_frame`, so it gets the attitude too.
