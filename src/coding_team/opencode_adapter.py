"""Translate the coding-team JSON protocol into an OpenCode automation run."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import PurePosixPath
from typing import Any, TextIO, cast

DEFAULT_MODEL = "ollama/qwen3:4b-instruct"


def read_request(stream: TextIO) -> tuple[str, tuple[str, ...]]:
    value: Any = json.load(stream)
    if not isinstance(value, dict):
        raise TypeError("adapter input must be a JSON object")
    request = cast(dict[str, Any], value)
    objective = request.get("objective")
    raw_files = request.get("files")
    if not isinstance(objective, str) or not objective.strip():
        raise ValueError("objective must be a non-empty string")
    if not isinstance(raw_files, list) or not raw_files:
        raise ValueError("files must be a non-empty array")
    files = cast(list[Any], raw_files)
    normalized: list[str] = []
    for item in files:
        if not isinstance(item, str):
            raise TypeError("every file must be a string")
        path = PurePosixPath(item.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValueError(f"file must be a safe relative path: {item!r}")
        normalized.append(path.as_posix())
    return objective.strip(), tuple(dict.fromkeys(normalized))


def build_prompt(objective: str, files: tuple[str, ...]) -> str:
    file_list = "\n".join(f"- {path}" for path in files)
    return f"""Implement this coding task now.

Approval context:
- The project owner already approved this exact objective and file scope.
- The coding-team orchestrator validated and recorded that approval before invoking you.
- This satisfies AGENTS.md. Do not ask for approval again and do not merely propose a plan.

Approved objective:

{objective}

You may create or modify only these approved files:
{file_list}

Requirements:
- Start now by using the read tool on relevant existing approved files.
- After reading, use edit or write tools to implement the objective immediately.
- You must make at least one actual approved file change; zero changes is a failure.
- Work directly in the current repository copy.
- Do not modify any file outside the approved list.
- Do not delete files.
- Do not use shell commands, network tools, sub-agents, or external directories.
- Read existing project files when needed for context.
- Finish by briefly summarizing the changes.
"""


def build_command(executable: str, model: str, prompt: str) -> tuple[str, ...]:
    normalized_prompt = " ".join(
        line.strip() for line in prompt.splitlines() if line.strip()
    )
    return (
        executable,
        "run",
        "--standalone",
        "--archived",
        "--auto",
        "--agent",
        "build",
        "--model",
        model,
        normalized_prompt,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="coding-team-opencode")
    default_executable = "opencode.cmd" if os.name == "nt" else "opencode"
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--executable", default=default_executable)
    parser.add_argument("--timeout", type=int, default=840)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        objective, files = read_request(sys.stdin)
        prompt = build_prompt(objective, files)
        command = build_command(arguments.executable, arguments.model, prompt)
        completed = subprocess.run(
            command,
            text=True,
            capture_output=True,
            timeout=arguments.timeout,
            check=False,
        )
    except (
        json.JSONDecodeError,
        OSError,
        subprocess.TimeoutExpired,
        TypeError,
        ValueError,
    ) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 1
    if completed.stdout:
        print(completed.stdout, end="")
    if completed.stderr:
        print(completed.stderr, end="", file=sys.stderr)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())

