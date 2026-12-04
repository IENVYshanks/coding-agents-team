from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime

from .agents import (
    DeveloperAgent,
    DocumentationAgent,
    Planner,
    ReviewerAgent,
    SecurityAgent,
    TesterAgent,
)
from .models import CodingTask, Plan, TaskStatus
from .store import TaskStore


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _hash_plan(plan: Plan) -> str:
    canonical = json.dumps(plan.to_dict(), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class Orchestrator:
    def __init__(
        self,
        store: TaskStore,
        planner: Planner,
        developer: DeveloperAgent,
        tester: TesterAgent,
        security: SecurityAgent,
        reviewer: ReviewerAgent,
        documentation: DocumentationAgent,
    ) -> None:
        self._store = store
        self._planner = planner
        self._developer = developer
        self._tester = tester
        self._security = security
        self._reviewer = reviewer
        self._documentation = documentation

    def get(self, task_id: str) -> CodingTask:
        return self._store.load(task_id)

    def _transition(self, task: CodingTask, status: TaskStatus) -> None:
        occurred_at = _now()
        task.status = status
        task.history.append({"at": occurred_at, "state": status.value})
        self._store.save(task)
        self._store.append_event(task.id, occurred_at, status.value)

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
        self._store.append_event(task.id, created_at, TaskStatus.AWAITING_APPROVAL.value)
        return task

    def approve(self, task_id: str, approver: str) -> CodingTask:
        task = self._store.load(task_id)
        if task.status is not TaskStatus.AWAITING_APPROVAL:
            raise RuntimeError("only a task awaiting approval can be approved")
        if not approver.strip():
            raise ValueError("approver must not be empty")
        task.approved_by = approver.strip()
        task.approved_at = _now()
        task.approved_plan_hash = task.plan_hash
        self._transition(task, TaskStatus.APPROVED)
        return task

    def execute(self, task_id: str) -> CodingTask:
        task = self._store.load(task_id)
        if task.status is not TaskStatus.APPROVED:
            raise PermissionError("task requires explicit user approval before implementation")
        if task.approved_plan_hash != task.plan_hash or _hash_plan(task.plan) != task.plan_hash:
            raise PermissionError("the approved plan has changed and requires new approval")

        self._transition(task, TaskStatus.IMPLEMENTING)
        try:
            task.developer_result = self._developer.implement(task.plan)
            self._transition(task, TaskStatus.TESTING)
            task.test_result = self._tester.test(task.plan)
            self._transition(task, TaskStatus.SECURITY_REVIEWING)
            task.security_result = self._security.inspect(
                task.plan, task.developer_result, task.test_result
            )
            if task.security_result.get("approved") is not True:
                self._transition(task, TaskStatus.FAILED)
                return task
            self._transition(task, TaskStatus.REVIEWING)
            task.review_result = self._reviewer.review(
                task.plan, task.developer_result, task.test_result
            )
            if task.review_result.get("approved") is not True:
                self._transition(task, TaskStatus.FAILED)
                return task
            self._transition(task, TaskStatus.DOCUMENTING)
            task.documentation_result = self._documentation.document(
                task.plan,
                task.developer_result,
                task.test_result,
                task.security_result,
                task.review_result,
            )
            final_status = TaskStatus.COMPLETED
        except Exception as error:
            task.error = str(error)
            self._transition(task, TaskStatus.FAILED)
            raise

        self._transition(task, final_status)
        return task

