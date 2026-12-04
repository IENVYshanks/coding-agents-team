from __future__ import annotations

import os
import shutil
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypedDict, cast

Runner = Callable[..., subprocess.CompletedProcess[str]]
Which = Callable[[str], str | None]


class CheckResult(TypedDict):
    name: str
    ok: bool
    detail: str


class DoctorResult(TypedDict):
    ok: bool
    checks: list[CheckResult]


def _command_result(
    command: tuple[str, ...], runner: Runner
) -> tuple[bool, str]:
    try:
        completed = runner(
            command,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)
    output = (completed.stdout or completed.stderr).strip()
    return completed.returncode == 0, output


def _configured_model(path: Path) -> str:
    with path.open("rb") as stream:
        value: dict[str, Any] = tomllib.load(stream)
    raw_execution = value.get("execution")
    if not isinstance(raw_execution, dict):
        raise TypeError("[execution] configuration must be a table")
    execution = cast(dict[str, Any], raw_execution)
    raw_command = execution.get("developer_command")
    if not isinstance(raw_command, list):
        raise TypeError("execution.developer_command must be an array of strings")
    command_parts = cast(list[Any], raw_command)
    if not all(isinstance(part, str) for part in command_parts):
        raise TypeError("execution.developer_command must be an array of strings")
    command = [str(part) for part in command_parts]
    try:
        model_index = command.index("--model") + 1
        model = command[model_index]
    except (IndexError, ValueError) as error:
        raise ValueError("developer command must specify --model") from error
    if not model.startswith("ollama/") or len(model) == len("ollama/"):
        raise ValueError("configured model must use the ollama/<model> format")
    return model.removeprefix("ollama/")


def run_doctor(
    config_path: Path,
    *,
    runner: Runner = subprocess.run,
    which: Which = shutil.which,
) -> DoctorResult:
    """Run read-only local dependency checks and return JSON-compatible data."""
    checks: list[CheckResult] = []
    model: str | None = None
    try:
        model = _configured_model(config_path)
        checks.append({"name": "configuration", "ok": True, "detail": str(config_path)})
    except (OSError, tomllib.TOMLDecodeError, TypeError, ValueError) as error:
        checks.append({"name": "configuration", "ok": False, "detail": str(error)})

    opencode_name = "opencode.cmd" if os.name == "nt" else "opencode"
    opencode = which(opencode_name)
    if opencode is None:
        checks.append({"name": "opencode", "ok": False, "detail": "executable not found"})
    else:
        ok, detail = _command_result((opencode, "--version"), runner)
        checks.append({"name": "opencode", "ok": ok, "detail": detail})

    ollama = which("ollama")
    installed_models: set[str] = set()
    if ollama is None:
        checks.append({"name": "ollama", "ok": False, "detail": "executable not found"})
    else:
        version_ok, version = _command_result((ollama, "--version"), runner)
        list_ok, listing = _command_result((ollama, "list"), runner)
        if list_ok:
            installed_models = {
                line.split()[0].casefold()
                for line in listing.splitlines()[1:]
                if line.split()
            }
        detail = version
        if not list_ok:
            detail = f"{detail}; service unavailable: {listing}".strip("; ")
        checks.append({"name": "ollama", "ok": version_ok and list_ok, "detail": detail})

    model_ok = model is not None and model.casefold() in installed_models
    checks.append(
        {
            "name": "model",
            "ok": model_ok,
            "detail": (
                model
                if model_ok and model is not None
                else f"not installed: {model or 'unknown'}"
            ),
        }
    )
    return {"ok": all(bool(check["ok"]) for check in checks), "checks": checks}
