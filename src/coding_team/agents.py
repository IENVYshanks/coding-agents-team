from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from .models import Plan


class DeveloperAgent(Protocol):
    def implement(self, plan: Plan) -> dict[str, Any]: ...


class TesterAgent(Protocol):
    def test(self, plan: Plan) -> dict[str, Any]: ...


class SecurityAgent(Protocol):
    def inspect(
        self,
        plan: Plan,
        developer_result: dict[str, Any],
        test_result: dict[str, Any],
    ) -> dict[str, Any]: ...


class ReviewerAgent(Protocol):
    def review(
        self,
        plan: Plan,
        developer_result: dict[str, Any],
        test_result: dict[str, Any],
    ) -> dict[str, Any]: ...


class DocumentationAgent(Protocol):
    def document(
        self,
        plan: Plan,
        developer_result: dict[str, Any],
        test_result: dict[str, Any],
        security_result: dict[str, Any],
        review_result: dict[str, Any],
    ) -> dict[str, Any]: ...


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
class PassingTester:
    """Explicit test double used only for dry runs and unit tests."""

    def test(self, plan: Plan) -> dict[str, Any]:
        del plan
        return {"passed": True, "commands": [], "status": "dry_run"}


@dataclass(frozen=True, slots=True)
class PolicySecurityReviewer:
    """Fails closed when validation fails or changed files exceed the plan."""

    def inspect(
        self,
        plan: Plan,
        developer_result: dict[str, Any],
        test_result: dict[str, Any],
    ) -> dict[str, Any]:
        approved = set(plan.files)
        changed = {str(path) for path in developer_result.get("changed_files", [])}
        unexpected = sorted(changed - approved)
        findings = [f"Unexpected changed file: {path}" for path in unexpected]
        if test_result.get("passed") is not True:
            findings.append("Validation did not pass.")
        return {
            "approved": not findings,
            "findings": findings,
            "summary": "Security review passed." if not findings else "Security review failed.",
        }


@dataclass(frozen=True, slots=True)
class ScopeReviewer:
    """Checks approved file scope and requires successful validation."""

    def review(
        self,
        plan: Plan,
        developer_result: dict[str, Any],
        test_result: dict[str, Any],
    ) -> dict[str, Any]:
        approved = set(plan.files)
        changed = {str(path) for path in developer_result.get("changed_files", [])}
        unexpected = sorted(changed - approved)
        tests_passed = test_result.get("passed") is True
        review_passed = not unexpected and tests_passed
        return {
            "approved": review_passed,
            "unexpected_files": unexpected,
            "tests_passed": tests_passed,
            "summary": "Review passed." if review_passed else "Review failed.",
        }


@dataclass(frozen=True, slots=True)
class DocumentationReporter:
    """Creates a structured handoff without changing repository files."""

    def document(
        self,
        plan: Plan,
        developer_result: dict[str, Any],
        test_result: dict[str, Any],
        security_result: dict[str, Any],
        review_result: dict[str, Any],
    ) -> dict[str, Any]:
        del developer_result
        return {
            "status": "documented",
            "objective": plan.objective,
            "changed_files": list(plan.files),
            "validation_passed": test_result.get("passed") is True,
            "security_approved": security_result.get("approved") is True,
            "review_approved": review_result.get("approved") is True,
        }

