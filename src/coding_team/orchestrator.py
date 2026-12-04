from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

from .agents import DeveloperAgent, Planner, ReviewerAgent
from .models import CodingTask, Plan, TaskStatus


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _hash_plan(plan: Plan) -> str:
    canonical = json.dumps(plan.to_dict(), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class JsonTaskStore:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def save(self, task: CodingTask) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        destination = self._directory / f"{task.id}.json"
        temporary = destination.with_suffix(".tmp")
        temporary.write_text(json.dumps(task.to_dict(), indent=2), encoding="utf-8")
        os.replace(temporary, destination)

    def load(self, task_id: str) -> CodingTask:
        if not task_id or any(character not in "0123456789abcdef-" for character in task_id):
            raise ValueError("invalid task id")
        path = self._directory / f"{task_id}.json"
        if not path.is_file():
            raise KeyError(f"task not found: {task_id}")
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError("invalid task record")
        return CodingTask.from_dict(value)


class Orchestrator:
    def __init__(
        self,
        store: JsonTaskStore,
        planner: Planner,
        developer: DeveloperAgent,
        reviewer: ReviewerAgent,
    ) -> None:
        self._store = store
        self._planner = planner
        self._developer = developer
        self._reviewer = reviewer

    def propose(self, objective: str, files: tuple[str, ...]) -> CodingTask:
        plan = self._planner.create_plan(objective, files)
        created_at = _now()
        task = CodingTask(
            id=str(uuid.uuid4()),
            plan=plan,
            plan_hash=_hash_plan(plan),
            status=TaskStatus.AWAITING_APPROVAL,
            created_at=created_at,
            history=[{"at": created_at, "state": TaskStatus.AWAITING_APPROVAL.value}],
        )
        self._store.save(task)
        return task

    def approve(self, task_id: str, approver: str) -> CodingTask:
        task = self._store.load(task_id)
        if task.status is not TaskStatus.AWAITING_APPROVAL:
            raise RuntimeError("only a task awaiting approval can be approved")
        if not approver.strip():
            raise ValueError("approver must not be empty")
        task.status = TaskStatus.APPROVED
        task.approved_by = approver.strip()
        task.approved_at = _now()
        task.approved_plan_hash = task.plan_hash
        task.history.append({"at": task.approved_at, "state": TaskStatus.APPROVED.value})
        self._store.save(task)
        return task

    def execute(self, task_id: str) -> CodingTask:
        task = self._store.load(task_id)
        if task.status is not TaskStatus.APPROVED:
            raise PermissionError("task requires explicit user approval before implementation")
        if task.approved_plan_hash != task.plan_hash or _hash_plan(task.plan) != task.plan_hash:
            raise PermissionError("the approved plan has changed and requires new approval")

        task.status = TaskStatus.IMPLEMENTING
        task.history.append({"at": _now(), "state": TaskStatus.IMPLEMENTING.value})
        self._store.save(task)
        try:
            task.developer_result = self._developer.implement(task.plan)
            task.status = TaskStatus.REVIEWING
            task.history.append({"at": _now(), "state": TaskStatus.REVIEWING.value})
            self._store.save(task)

            task.review_result = self._reviewer.review(task.plan, task.developer_result)
            task.status = (
                TaskStatus.COMPLETED
                if task.review_result.get("approved") is True
                else TaskStatus.FAILED
            )
        except Exception:
            task.status = TaskStatus.FAILED
            task.history.append({"at": _now(), "state": TaskStatus.FAILED.value})
            self._store.save(task)
            raise

        task.history.append({"at": _now(), "state": task.status.value})
        self._store.save(task)
        return task

