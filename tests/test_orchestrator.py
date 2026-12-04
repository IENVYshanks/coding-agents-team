from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from coding_team.agents import Planner, ScopeReviewer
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


class CodingTeamTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.developer = RecordingDeveloper()
        self.tester = RecordingTester()
        self.store = SQLiteTaskStore(Path(self.temporary_directory.name) / "state.db")
        self.addCleanup(self.store.close)
        self.team = Orchestrator(
            store=self.store,
            planner=Planner(),
            developer=self.developer,
            tester=self.tester,
            reviewer=ScopeReviewer(),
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
        self.assertTrue(completed.review_result["approved"])
        self.assertEqual(self.developer.calls, 1)
        self.assertEqual(self.tester.calls, 1)
        self.assertEqual(
            [event["state"] for event in self.store.events(task.id)],
            [
                "awaiting_approval",
                "approved",
                "implementing",
                "testing",
                "reviewing",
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
            reviewer=ScopeReviewer(),
        )
        task = self.team.propose("Add a feature", ("src/feature.py",))
        self.team.approve(task.id, "Project owner")

        completed = self.team.execute(task.id)

        self.assertEqual(completed.status, TaskStatus.FAILED)
        self.assertFalse(completed.review_result["approved"])


if __name__ == "__main__":
    unittest.main()
