"""Milestone 4: migrate legacy state into per-persona files (data/tasks/persona_state/<id>.json).

    python scripts/migrate_persona_state.py                  dry run (default): writes nothing
    python scripts/migrate_persona_state.py --apply          write the files (.bak backups)
    python scripts/migrate_persona_state.py --rollback lux   restore <id>.json from its .bak
    python scripts/migrate_persona_state.py --rollback all
    add --json for machine-readable output

Exit codes: 0 success, 1 error, 2 bad arguments.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse would print usage and exit(2); keep that, via an exception
        raise ValueError(message)


def _parser() -> argparse.ArgumentParser:
    p = _Parser(description="Migrate persona state to per-persona files.")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--apply", action="store_true", help="write the files (default is a dry run)")
    g.add_argument("--rollback", metavar="ID|all", help="restore backups for a persona or all")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    return p


def _print_report(report: dict, applied: bool) -> None:
    print("APPLIED" if applied else "DRY RUN (nothing written)")
    for pid, row in report.items():
        print(f"{pid}: {row['action']}")
        print(f"  path: {row['path']}")
        for c in row.get("changes") or []:
            print(f"  change: {c}")
        leg = row.get("legacy") or {}
        if leg:
            print(f"  legacy: {json.dumps(leg, ensure_ascii=False, sort_keys=True)}")


def main(argv=None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except SystemExit as exc:  # --help
        return 0 if not exc.code else 2

    from modules import persona_registry, persona_state

    try:
        if args.rollback is not None:
            target = args.rollback.strip().lower()
            known = list(persona_registry.ids())
            if target == "all":
                pids = known
            elif target in known:
                pids = [target]
            else:
                print(f"error: unknown persona {args.rollback!r} (known: {', '.join(known)}, all)",
                      file=sys.stderr)
                return 2
            result = {pid: ("restored" if persona_state.rollback(pid) else "no backup")
                      for pid in pids}
            if args.json:
                print(json.dumps({"mode": "rollback", "results": result}, indent=2))
            else:
                for pid, status in result.items():
                    print(f"{pid}: {status}")
            return 0
        report = persona_state.migrate(dry_run=not args.apply)
        if args.json:
            print(json.dumps({"mode": "apply" if args.apply else "dry-run", "report": report},
                             indent=2, ensure_ascii=False))
        else:
            _print_report(report, args.apply)
        return 0
    except Exception as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
