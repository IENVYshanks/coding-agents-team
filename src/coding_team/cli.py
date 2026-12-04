from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agents import DryRunDeveloper, Planner, ScopeReviewer
from .orchestrator import JsonTaskStore, Orchestrator


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="coding-team")
    parser.add_argument("--state-dir", type=Path, default=Path(".coding-team/tasks"))
    commands = parser.add_subparsers(dest="command", required=True)

    plan = commands.add_parser("plan", help="create a plan and request approval")
    plan.add_argument("--objective", required=True)
    plan.add_argument("--files", nargs="+", required=True)

    approve = commands.add_parser("approve", help="approve an exact plan")
    approve.add_argument("task_id")
    approve.add_argument("--by", required=True)

    run = commands.add_parser("run", help="run an approved task")
    run.add_argument("task_id")

    status = commands.add_parser("status", help="show a task")
    status.add_argument("task_id")
    return parser


def _orchestrator(state_dir: Path) -> Orchestrator:
    return Orchestrator(
        store=JsonTaskStore(state_dir),
        planner=Planner(),
        developer=DryRunDeveloper(),
        reviewer=ScopeReviewer(),
    )


def main(argv: list[str] | None = None) -> int:
    arguments = _build_parser().parse_args(argv)
    team = _orchestrator(arguments.state_dir)
    try:
        if arguments.command == "plan":
            task = team.propose(arguments.objective, tuple(arguments.files))
        elif arguments.command == "approve":
            task = team.approve(arguments.task_id, arguments.by)
        elif arguments.command == "run":
            task = team.execute(arguments.task_id)
        else:
            task = team._store.load(arguments.task_id)
        print(json.dumps(task.to_dict(), indent=2))
        return 0
    except (KeyError, OSError, PermissionError, RuntimeError, ValueError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

