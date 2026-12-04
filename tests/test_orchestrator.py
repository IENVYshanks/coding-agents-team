from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from coding_team.agents import (
    DocumentationReporter,
    Planner,
    PolicySecurityReviewer,
    ScopeReviewer,
)
from coding_team.models import Plan, TaskStatus
from coding_team.orchestrator import Orchestrator
from coding_team.store import SQLiteTaskStore


class RecordingDeveloper:
    def __init__(self) -> None:
        self.calls = 0

    def implement(self, plan: Plan) -> dict[str, Any]:
        self.calls += 1
        return {"changed_files": list(plan.files), "status": "implemented"}


class RecordingTester:
    def __init__(self, passed: bool = True) -> None:
        self.calls = 0
        self.passed = passed

    def test(self, plan: Plan) -> dict[str, Any]:
        del plan
        self.calls += 1
        return {"passed": self.passed, "commands": []}


class RecordingDocumentation:
    def __init__(self) -> None:
        self.calls = 0

    def document(
        self,
        plan: Plan,
        developer_result: dict[str, Any],
        test_result: dict[str, Any],
        security_result: dict[str, Any],
        review_result: dict[str, Any],
    ) -> dict[str, Any]:
        self.calls += 1
        return DocumentationReporter().document(
            plan,
            developer_result,
            test_result,
            security_result,
            review_result,
        )


class RejectingSecurity(PolicySecurityReviewer):
    def inspect(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return {"approved": False, "findings": ["blocked"], "summary": "failed"}


class CodingTeamTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.developer = RecordingDeveloper()
        self.tester = RecordingTester()
        self.documentation = RecordingDocumentation()
        self.store = SQLiteTaskStore(Path(self.temporary_directory.name) / "state.db")
        self.addCleanup(self.store.close)
        self.team = Orchestrator(
            store=self.store,
            planner=Planner(),
            developer=self.developer,
            tester=self.tester,
            security=PolicySecurityReviewer(),
            reviewer=ScopeReviewer(),
            documentation=self.documentation,
        )

    def test_unapproved_task_cannot_execute(self) -> None:
        task = self.team.propose("Add a feature", ("src/feature.py",))

        with self.assertRaises(PermissionError):
            self.team.execute(task.id)

        self.assertEqual(self.developer.calls, 0)
        self.assertEqual(self.store.load(task.id).status, TaskStatus.AWAITING_APPROVAL)

    def test_approved_task_completes_review(self) -> None:
        task = self.team.propose(
            "Add a feature", ("src/feature.py", "tests/test_feature.py")
        )
        approved = self.team.approve(task.id, "Project owner")

        completed = self.team.execute(task.id)

        self.assertEqual(approved.approved_plan_hash, task.plan_hash)
        self.assertEqual(completed.status, TaskStatus.COMPLETED)
        review_result = completed.review_result
        assert review_result is not None
        self.assertTrue(review_result["approved"])
        self.assertEqual(self.developer.calls, 1)
        self.assertEqual(self.tester.calls, 1)
        self.assertEqual(self.documentation.calls, 1)
        documentation_result = completed.documentation_result
        assert documentation_result is not None
        self.assertEqual(documentation_result["status"], "documented")
        self.assertEqual(
            [event["state"] for event in self.store.events(task.id)],
            [
                "awaiting_approval",
                "approved",
                "implementing",
                "testing",
                "security_reviewing",
                "reviewing",
                "documenting",
                "completed",
            ],
        )

    def test_modified_plan_invalidates_approval(self) -> None:
        task = self.team.propose("Add a feature", ("src/feature.py",))
        approved = self.team.approve(task.id, "Project owner")
        approved.plan = Plan("Changed objective", approved.plan.steps, approved.plan.files)
        self.store.save(approved)

        with self.assertRaises(PermissionError):
            self.team.execute(task.id)

        self.assertEqual(self.developer.calls, 0)

    def test_failed_tests_prevent_completion(self) -> None:
        self.team = Orchestrator(
            store=self.store,
            planner=Planner(),
            developer=self.developer,
            tester=RecordingTester(passed=False),
            security=PolicySecurityReviewer(),
            reviewer=ScopeReviewer(),
            documentation=self.documentation,
        )
        task = self.team.propose("Add a feature", ("src/feature.py",))
        self.team.approve(task.id, "Project owner")

        completed = self.team.execute(task.id)

        self.assertEqual(completed.status, TaskStatus.FAILED)
        security_result = completed.security_result
        assert security_result is not None
        self.assertFalse(security_result["approved"])
        self.assertIsNone(completed.review_result)
        self.assertEqual(self.documentation.calls, 0)

    def test_security_rejection_prevents_review_and_documentation(self) -> None:
        self.team = Orchestrator(
            store=self.store,
            planner=Planner(),
            developer=self.developer,
            tester=self.tester,
            security=RejectingSecurity(),
            reviewer=ScopeReviewer(),
            documentation=self.documentation,
        )
        task = self.team.propose("Add a feature", ("src/feature.py",))
        self.team.approve(task.id, "Project owner")

        completed = self.team.execute(task.id)

        self.assertEqual(completed.status, TaskStatus.FAILED)
        security_result = completed.security_result
        assert security_result is not None
        self.assertEqual(security_result["findings"], ["blocked"])
        self.assertIsNone(completed.review_result)
        self.assertEqual(self.documentation.calls, 0)


if __name__ == "__main__":
    unittest.main()
