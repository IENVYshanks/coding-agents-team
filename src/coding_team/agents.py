from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from .models import Plan


class DeveloperAgent(Protocol):
    def implement(self, plan: Plan) -> dict[str, Any]: ...


class ReviewerAgent(Protocol):
    def review(self, plan: Plan, result: dict[str, Any]) -> dict[str, Any]: ...


@dataclass(frozen=True, slots=True)
class Planner:
    """Creates a bounded plan from a user objective and explicit file scope."""

    def create_plan(self, objective: str, files: tuple[str, ...]) -> Plan:
        clean_objective = objective.strip()
        clean_files = tuple(dict.fromkeys(path.strip() for path in files if path.strip()))
        if not clean_objective:
            raise ValueError("objective must not be empty")
        if not clean_files:
            raise ValueError("at least one file must be listed")
        return Plan(
            objective=clean_objective,
            files=clean_files,
            steps=(
                "Inspect the approved file scope.",
                "Implement the objective without expanding the approved scope.",
                "Validate the result and report the changed files.",
            ),
        )


@dataclass(frozen=True, slots=True)
class DryRunDeveloper:
    """Safe starter adapter that proves orchestration without editing files."""

    def implement(self, plan: Plan) -> dict[str, Any]:
        return {
            "status": "dry_run_complete",
            "summary": f"Prepared implementation for: {plan.objective}",
            "changed_files": list(plan.files),
            "note": "Replace DryRunDeveloper with a sandboxed coding-agent adapter.",
        }


@dataclass(frozen=True, slots=True)
class ScopeReviewer:
    """Checks that the developer reports only files approved by the user."""

    def review(self, plan: Plan, result: dict[str, Any]) -> dict[str, Any]:
        approved = set(plan.files)
        changed = {str(path) for path in result.get("changed_files", [])}
        unexpected = sorted(changed - approved)
        return {
            "approved": not unexpected,
            "unexpected_files": unexpected,
            "summary": "Scope review passed." if not unexpected else "Scope review failed.",
        }

