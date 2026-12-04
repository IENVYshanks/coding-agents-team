from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any, cast


def _empty_history() -> list[dict[str, str]]:
    return []


class TaskStatus(StrEnum):
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    IMPLEMENTING = "implementing"
    TESTING = "testing"
    SECURITY_REVIEWING = "security_reviewing"
    REVIEWING = "reviewing"
    DOCUMENTING = "documenting"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class Plan:
    objective: str
    steps: tuple[str, ...]
    files: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "objective": self.objective,
            "steps": list(self.steps),
            "files": list(self.files),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Plan:
        return cls(
            objective=str(value["objective"]),
            steps=tuple(str(item) for item in value["steps"]),
            files=tuple(str(item) for item in value["files"]),
        )


@dataclass(slots=True)
class CodingTask:
    id: str
    plan: Plan
    plan_hash: str
    status: TaskStatus
    created_at: str
    approved_by: str | None = None
    approved_at: str | None = None
    approved_plan_hash: str | None = None
    developer_result: dict[str, Any] | None = None
    test_result: dict[str, Any] | None = None
    security_result: dict[str, Any] | None = None
    review_result: dict[str, Any] | None = None
    documentation_result: dict[str, Any] | None = None
    error: str | None = None
    history: list[dict[str, str]] = field(default_factory=_empty_history)

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["plan"] = self.plan.to_dict()
        value["status"] = self.status.value
        return value

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> CodingTask:
        return cls(
            id=str(value["id"]),
            plan=Plan.from_dict(value["plan"]),
            plan_hash=str(value["plan_hash"]),
            status=TaskStatus(value["status"]),
            created_at=str(value["created_at"]),
            approved_by=value.get("approved_by"),
            approved_at=value.get("approved_at"),
            approved_plan_hash=value.get("approved_plan_hash"),
            developer_result=value.get("developer_result"),
            test_result=value.get("test_result"),
            security_result=value.get("security_result"),
            review_result=value.get("review_result"),
            documentation_result=value.get("documentation_result"),
            error=value.get("error"),
            history=cast(list[dict[str, str]], value.get("history", [])),
        )

