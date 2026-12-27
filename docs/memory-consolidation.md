# Memory consolidation (the sleep cycle)

Lumi and Lux turn the day's short-term memories into a diary entry and a few durable facts. No new model is used: it is one short call on the same Researcher-tier model the memory reflection uses (keep_alive 30 s).

## When it runs

- Once a day, at or after `LUMI_CONSOLIDATION_HOUR` (default 3).
- Only when you have had no keyboard or mouse input for `LUMI_CONSOLIDATION_IDLE_MIN` minutes (default 30).
- Never in Gaming Mode, and never while she is thinking or talking.
- If the hour was missed (the PC was off or you were up), it runs later the same day, once.
- A failed run retries after an hour, at most 3 times a day.
- State is in `data/tasks/consolidation_state.json`. The work runs in a worker thread.

## What it does

For each sister, it reads the last `LUMI_CONSOLIDATION_WINDOW_H` hours (default 24): her short-term memories, the relational memories she is in, and the chat lines she was part of (Duo lines too). Lux never reads what was only said to Lumi.

One model call returns JSON: a first-person diary entry and up to `LUMI_CONSOLIDATION_MAX_FACTS` facts, each with `text`, `confidence`, `scope` (`private` or `shared`) and `source_ids`.

- The diary is saved in her own collection as `type: diary`.
- A fact is dropped if it fails the reflection filters (`_is_poisoned_fact`, `_self_echo`), has confidence under 0.6, or nearly duplicates a fact she already has (semantic, manual or core, or a shared fact).
- Private facts are saved as `type: semantic`, with `source_ids` as a comma-joined string.
- An answer nothing can be made of writes nothing and shows a failed card.

## No night lost, none twice (1.10.5)

- **A broken answer** is asked for again with more room, then once more as plain text without the JSON form. If an answer stopped halfway, its
  whole sentences and whole facts are kept, but only when no try came back complete. Refusals, placeholders and answers going round in
  circles are never an entry.
- **Saved means read back.** The entry is noted in `data/tasks/consolidation_unsaved.json` first, written in one go, read back and only then
  counted. After a crash or a locked database it goes in at the next run.
- **One entry a night.** Its id comes from the sister and the date, so a second run replaces the first, and a rescued entry
  never replaces a complete one. Two runs at once wait for each other.
- **A night that fails anyway** is covered by the next one that works, up to seven days back.

## Shared facts

Shared facts are never written automatically. They wait in `data/tasks/consolidation_pending.json`. The first time you are back at the PC (input idle under a minute, she is not busy), each one is asked through `add_shared_fact`, which raises the usual shared-memory approval card. Denied or no answer: logged, not written. With `LUMI_SHARED_MEMORY_APPROVAL=0` shared candidates are skipped (`skipped_gate_off`), never written.

## Pruning

Only `short-term` rows are pruned. A row goes if it is older than `LUMI_CONSOLIDATION_PRUNE_DAYS` and its strength (importance x recency, the same formula and half-life as recall) is under `LUMI_CONSOLIDATION_PRUNE_FLOOR`. Past `LUMI_CONSOLIDATION_EPISODIC_CAP` rows per sister, the weakest go first.

The job's first scheduled night only previews pruning: the card ends with "first night: nothing pruned, N would go" and the log line has `prune_preview: true`. From the next run on it prunes. `!consolidate` (not dry) prunes at once, because you asked for it.

Never pruned: core, manual, diary and semantic rows, library chunks, importance 0.8 or more, anything inside the window, and the sources of tonight's facts.

## Dry run

- `python -m modules.memory_consolidation --dry-run [--persona lumi|lux]` (stop Lumi first; it opens her memory)
- `!consolidate dry [lumi|lux]` in chat (host only). `!consolidate` without `dry` runs it for real now.

A dry run makes the model call and reports what would change. It writes no memory, prunes nothing and queues nothing. It leaves one log line with `dry_run: true`. The first real run should be a dry run.

## Where to look

- Chat card "Sleep cycle": running with the step, then "Diary saved · 3 facts kept · 1 waiting for your OK · 4 pruned". A failure shows the error on the card. "Read the diary entry" opens the text.
- Memory page: the filter "Diary (both sisters)" lists diary entries with a persona label. Lux's rows are read only. Diary rows are not used for recall in chat.
- `data/tasks/memory_consolidation.jsonl`: one line per run with counts, a decision per fact and pruned ids (the older half is dropped past 512 KB).
- `data/logs/memory_consolidation.log`: errors.

## Switches

See [configuration.md](configuration.md#v13-memory-consolidation). `LUMI_MEMORY_CONSOLIDATION=0` turns it all off.
