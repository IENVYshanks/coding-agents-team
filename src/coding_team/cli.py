from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path
from typing import Any, cast

from .agents import (
    DocumentationReporter,
    DryRunDeveloper,
    PassingTester,
    Planner,
    PolicySecurityReviewer,
    ScopeReviewer,
)
from .doctor import run_doctor
from .execution import CommandTester, StagedCommandDeveloper
from .orchestrator import Orchestrator
from .store import SQLiteTaskStore


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="coding-team")
    parser.add_argument("--state-db", type=Path, default=Path(".coding-team/state.db"))
    parser.add_argument("--config", type=Path, default=Path("config/team.toml"))
    commands = parser.add_subparsers(dest="command", required=True)

    plan = commands.add_parser("plan", help="create a plan and request approval")
    plan.add_argument("--objective", required=True)
    plan.add_argument("--files", nargs="+", required=True)

    approve = commands.add_parser("approve", help="approve an exact plan")
    approve.add_argument("task_id")
    approve.add_argument("--by", required=True)

    run = commands.add_parser("run", help="run an approved task")
    run.add_argument("task_id")
    run.add_argument(
        "--dry-run",
        action="store_true",
        help="prove the workflow without executing configured commands",
    )

    status = commands.add_parser("status", help="show a task")
    status.add_argument("task_id")
    commands.add_parser("doctor", help="check local tools, service, model, and config")
    return parser


def _execution_config(path: Path) -> tuple[tuple[str, ...], tuple[tuple[str, ...], ...], int]:
    with path.open("rb") as stream:
        value: dict[str, Any] = tomllib.load(stream)
    raw_execution = value.get("execution", {})
    if not isinstance(raw_execution, dict):
        raise TypeError("[execution] configuration must be a table")
    execution = cast(dict[str, Any], raw_execution)
    developer = tuple(str(part) for part in execution.get("developer_command", []))
    tests = tuple(
        tuple(str(part) for part in command)
        for command in execution.get("test_commands", [])
    )
    timeout = int(execution.get("timeout_seconds", 900))
    if not 1 <= timeout <= 86_400:
        raise ValueError("timeout_seconds must be between 1 and 86400")
    return developer, tests, timeout


def _orchestrator(state_db: Path, config: Path, real_execution: bool) -> Orchestrator:
    if real_execution:
        developer_command, test_commands, timeout = _execution_config(config)
        if not developer_command:
            raise ValueError("configure execution.developer_command or use run --dry-run")
        if not test_commands:
            raise ValueError("configure at least one execution.test_commands entry")
        developer = StagedCommandDeveloper(Path.cwd(), developer_command, timeout)
        tester = CommandTester(Path.cwd(), test_commands, timeout)
    else:
        developer = DryRunDeveloper()
        tester = PassingTester()
    return Orchestrator(
        store=SQLiteTaskStore(state_db),
        planner=Planner(),
        developer=developer,
        tester=tester,
        security=PolicySecurityReviewer(),
        reviewer=ScopeReviewer(),
        documentation=DocumentationReporter(),
    )


def main(argv: list[str] | None = None) -> int:
    arguments = _build_parser().parse_args(argv)
    try:
        if arguments.command == "doctor":
            result = run_doctor(arguments.config)
            print(json.dumps(result, indent=2))
            return 0 if result["ok"] else 1
        real_execution = arguments.command == "run" and not getattr(arguments, "dry_run", False)
        team = _orchestrator(arguments.state_db, arguments.config, real_execution)
        if arguments.command == "plan":
            task = team.propose(arguments.objective, tuple(arguments.files))
        elif arguments.command == "approve":
            task = team.approve(arguments.task_id, arguments.by)
        elif arguments.command == "run":
            task = team.execute(arguments.task_id)
        else:
            task = team.get(arguments.task_id)
        print(json.dumps(task.to_dict(), indent=2))
        return 0
    except (KeyError, OSError, PermissionError, RuntimeError, TypeError, ValueError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

