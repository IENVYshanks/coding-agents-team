"""Translate the coding-team JSON protocol into an OpenCode automation run."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import PurePosixPath
from typing import Any, TextIO

DEFAULT_MODEL = "ollama/qwen2.5-coder:7b"


def read_request(stream: TextIO) -> tuple[str, tuple[str, ...]]:
    value: Any = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError("adapter input must be a JSON object")
    objective = value.get("objective")
    files = value.get("files")
    if not isinstance(objective, str) or not objective.strip():
        raise ValueError("objective must be a non-empty string")
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty array")
    normalized: list[str] = []
    for item in files:
        if not isinstance(item, str):
            raise ValueError("every file must be a string")
        path = PurePosixPath(item.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValueError(f"file must be a safe relative path: {item!r}")
        normalized.append(path.as_posix())
    return objective.strip(), tuple(dict.fromkeys(normalized))


def build_prompt(objective: str, files: tuple[str, ...]) -> str:
    file_list = "\n".join(f"- {path}" for path in files)
    return f"""Implement this approved coding task:

{objective}

You may create or modify only these approved files:
{file_list}

Requirements:
- Work directly in the current repository copy.
- Do not modify any file outside the approved list.
- Do not delete files.
- Do not use shell commands, network tools, sub-agents, or external directories.
- Read existing project files when needed for context.
- Finish by briefly summarizing the changes. Do not merely propose a plan.
"""


def build_command(executable: str, model: str, prompt: str) -> tuple[str, ...]:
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
        prompt,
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
    except (json.JSONDecodeError, OSError, subprocess.TimeoutExpired, ValueError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 1
    if completed.stdout:
        print(completed.stdout, end="")
    if completed.stderr:
        print(completed.stderr, end="", file=sys.stderr)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())

