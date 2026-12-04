from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from .models import Plan

_IGNORED_DIRECTORIES = {".git", ".coding-team", ".venv", "__pycache__"}
_ALLOWED_ENVIRONMENT = {
    "PATH",
    "PATHEXT",
    "PYTHONPATH",
    "SYSTEMROOT",
    "WINDIR",
    "TEMP",
    "TMP",
}


@dataclass(frozen=True, slots=True)
class CommandResult:
    command: tuple[str, ...]
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "command": list(self.command),
            "exit_code": self.exit_code,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "duration_seconds": round(self.duration_seconds, 3),
        }


class CommandExecutor:
    """Runs argv directly with an allowlisted environment and bounded output."""

    def __init__(self, workspace: Path, timeout_seconds: int = 900) -> None:
        self.workspace = workspace.resolve()
        self.timeout_seconds = timeout_seconds

    def run(self, command: tuple[str, ...], stdin: str | None = None) -> CommandResult:
        if not command or not command[0].strip():
            raise ValueError("command must not be empty")
        environment = {
            key: value
            for key, value in os.environ.items()
            if key.upper() in _ALLOWED_ENVIRONMENT
        }
        source_path = str(self.workspace / "src")
        existing_python_path = environment.get("PYTHONPATH")
        environment["PYTHONPATH"] = (
            source_path
            if not existing_python_path
            else source_path + os.pathsep + existing_python_path
        )
        started = time.monotonic()
        try:
            completed = subprocess.run(
                command,
                cwd=self.workspace,
                env=environment,
                input=stdin,
                text=True,
                capture_output=True,
                timeout=self.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise RuntimeError(
                f"command timed out after {self.timeout_seconds} seconds: {command[0]}"
            ) from error
        return CommandResult(
            command=command,
            exit_code=completed.returncode,
            stdout=completed.stdout[-65_536:],
            stderr=completed.stderr[-65_536:],
            duration_seconds=time.monotonic() - started,
        )


def _safe_relative_path(value: str) -> PurePosixPath:
    normalized = value.replace("\\", "/")
    path = PurePosixPath(normalized)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise ValueError(f"file must be a relative path inside the workspace: {value!r}")
    if path.parts[0] in _IGNORED_DIRECTORIES:
        raise ValueError(f"file is in a protected directory: {value!r}")
    return path


def _digest(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65_536), b""):
            digest.update(block)
    return digest.hexdigest()


def _snapshot(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if any(part in _IGNORED_DIRECTORIES for part in relative.parts):
            continue
        digest = _digest(path)
        if digest is not None:
            result[relative.as_posix()] = digest
    return result


def _copy_workspace(source: Path, destination: Path) -> None:
    shutil.copytree(
        source,
        destination,
        ignore=shutil.ignore_patterns(*_IGNORED_DIRECTORIES, "*.pyc"),
    )


class StagedCommandDeveloper:
    """Stages a coding command in a temporary copy and applies approved files.

    This is an approval and change-staging boundary, not an OS security sandbox.
    The command can still access host resources. Production deployments must run
    it in a container or microVM with explicit filesystem and network policies.
    """

    def __init__(self, workspace: Path, command: tuple[str, ...], timeout_seconds: int) -> None:
        self._workspace = workspace.resolve()
        self._command = command
        self._timeout_seconds = timeout_seconds

    def implement(self, plan: Plan) -> dict[str, Any]:
        approved_paths = {_safe_relative_path(value).as_posix() for value in plan.files}
        original_hashes = {
            path: _digest(self._workspace / Path(path)) for path in approved_paths
        }
        with tempfile.TemporaryDirectory(prefix="coding-team-") as temporary:
            sandbox = Path(temporary) / "workspace"
            _copy_workspace(self._workspace, sandbox)
            before = _snapshot(sandbox)
            executor = CommandExecutor(sandbox, self._timeout_seconds)
            payload = json.dumps({"objective": plan.objective, "files": list(plan.files)})
            command_result = executor.run(self._command, stdin=payload)
            if command_result.exit_code != 0:
                raise RuntimeError(
                    f"developer command failed with exit code {command_result.exit_code}: "
                    f"{command_result.stderr.strip()}"
                )
            after = _snapshot(sandbox)
            changed = sorted(
                path for path in set(before) | set(after) if before.get(path) != after.get(path)
            )
            if not changed:
                details = "\n".join(
                    value.strip()
                    for value in (command_result.stdout, command_result.stderr)
                    if value.strip()
                )
                message = "developer command completed without changing any files"
                if details:
                    message += f":\n{details}"
                raise RuntimeError(message)
            unexpected = sorted(set(changed) - approved_paths)
            if unexpected:
                raise PermissionError(
                    f"developer changed files outside the approved scope: {unexpected}"
                )
            deleted = sorted(path for path in changed if path not in after)
            if deleted:
                raise PermissionError(
                    f"file deletion is not supported by this execution phase: {deleted}"
                )
            for relative in changed:
                live_path = self._workspace / Path(relative)
                if _digest(live_path) != original_hashes[relative]:
                    raise RuntimeError(f"approved file changed concurrently: {relative}")
            for relative in changed:
                source = sandbox / Path(relative)
                if source.is_symlink():
                    raise PermissionError(f"symbolic-link output is not allowed: {relative}")
                destination = self._workspace / Path(relative)
                if destination.is_symlink() or any(
                    parent.is_symlink()
                    for parent in destination.parents
                    if parent != self._workspace
                ):
                    raise PermissionError(f"symbolic-link target is not allowed: {relative}")
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
        return {
            "status": "implemented",
            "changed_files": changed,
            "command": command_result.to_dict(),
        }


class CommandTester:
    def __init__(
        self,
        workspace: Path,
        commands: tuple[tuple[str, ...], ...],
        timeout_seconds: int,
    ) -> None:
        self._executor = CommandExecutor(workspace, timeout_seconds)
        self._commands = commands

    def test(self, plan: Plan) -> dict[str, Any]:
        del plan
        results: list[dict[str, Any]] = []
        for command in self._commands:
            result = self._executor.run(command)
            results.append(result.to_dict())
            if result.exit_code != 0:
                return {"passed": False, "commands": results}
        return {"passed": True, "commands": results}

