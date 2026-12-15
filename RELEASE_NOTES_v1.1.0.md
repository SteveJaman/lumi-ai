# Lumi 1.1.0

Lumi and Lux get more separate from each other: Lux has her own memory search and her own
VTube Studio avatar, the two remember what happened between them, and each keeps a small state
of how she feels about her sister. Voice also stops cutting her off when you pause mid-sentence.

## Voice

- **Split speech no longer interrupts her.** If you pause mid-thought and keep going within
  **2.5 s** (`LUMI_CONTINUATION_S`), the rest joins the same turn instead of starting a new one.
  She finishes the line she is on and yields.
- **Trailing-off phrases are held.** A final that ends in "and...", "so...", "um" or a comma
  waits **1.5 s** (`LUMI_HOLD_REPLY_S`), restarted by each continuation, before she answers, so no
  model call is made on half a thought.
- **Only strong words interrupt inside the window:** "wait", "stop", "hold on", "hang on",
  "actually", "excuse me", "shut up", "enough". Backchannels like "yeah" and "mm-hm" are ignored.
- **`[Turn]` log lines** show the timing of each step (`LUMI_TURN_LOG=0` turns them off).

## Lux's memory

- **Lux has her own memory index.** Her facts get a hybrid index (`lux_memory`, vectors plus
  keyword search) like Lumi's, and recall enforces ownership: she never searches her sister's
  memories.

## Two avatars

- **Lux's own VTube Studio avatar.** Run a second VTube Studio, load Lux's model, and set its
  API port to **8002** (Lumi's stays on **8001**). The first start asks you to allow
  "Lux VTS Plugin"; her token is kept in `data/vts_lux_token.txt`.
- Each line moves the avatar of whoever says it. If Lux's instance isn't running, Lumi logs
  that once and Lux's lines move Lumi's model as before.
- `vts_lux_status` reports Lux's connection; `vts_status` stays Lumi's. `LUMI_VTS_LUX=0` turns
  Lux's controller off. Lite Mode starts neither.
- Lumi re-learns the model when it changes, and asks for a new token when the saved one is refused.
- Lux's red tint no longer applies to the VTube Studio model.

## Persona registry and relational memory

- **One table of personas** (`modules/persona_registry.py`): id, display name, history speaker
  (`shadow` is kept for Lux), aliases, memory collection and index, avatar, prompt file and
  voice. Memory and Duo's name matching read from it.
- **The sisters remember each other.** Running gags, grudges, promises and arguments are stored in
  their own collection (`relational_memories`): the shared story plus each sister's own version.
  A sister reads only her own version, never her sister's. The background reflection writes them
  after a stretch where both talked, in the third person; copied or "I ..." lines are dropped
  (logged in `data/tasks/discarded_memories.jsonl`). Past 200 entries the weakest are pruned.
  Lumi reads them only while Lux is part of the conversation.

## Curiosity owners

- Curiosity notes now have an owner. Existing notes belong to Lumi, and each sister surfaces
  only her own.

## Autonomy

- **State files.** Each sister keeps `data/tasks/persona_state/<id>.json`: goals, mood, last
  topic, and how she feels about her sister (trust, annoyance, jealousy, each 0 to 1) with an
  intent for her next turn: provoke, comfort or ignore. Written atomically with a `.bak` first.
- **Theory of mind without model calls.** Each Duo line nudges the listener's numbers (a snipe
  raises annoyance, praise raises trust, you praising her sister raises jealousy). The intent tilts
  her next turn and adds one line to her prompt.
- **Live events.** Game and chat events reach her filtered through her own mood.
- **`## Prosody`** in `LUX.md` sets the pause before her lines and how often she grunts a short
  reaction. It is a setting, not personality, and the Personas page keeps it when you save.
- **`scripts/migrate_persona_state.py`** shows what it would create from older data (dry run).
  `--apply` writes the files and `--rollback lux` (or `all`) restores the backups.
- `LUMI_TOM=0` turns all of this off.

## Breaking changes

None to the SDK protocol, the Event API or existing data files. New files and one new collection
(`relational_memories`) are created on first use.

## Known limitations

- Lux's avatar needs a second VTube Studio instance; with only one, her lines move Lumi's model.
- One test fails on Windows only: `test_agent_tools.py::test_safe_path_rejects_absolute_outside_root`.

Tests: 2644 passed (that Windows failure deselected).

## Upgrading

Installed copies update themselves when the `v1.1.0` tag is pushed.

- **One avatar:** nothing to do.
- **Two avatars:** start a second VTube Studio with Lux's model, turn on its API on port
  **8002**, and allow "Lux VTS Plugin" when it asks.
- To seed persona state from older data, run `scripts/migrate_persona_state.py` (dry run), then
  again with `--apply`.
