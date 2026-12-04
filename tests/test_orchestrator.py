from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from coding_team.agents import Planner, ScopeReviewer
from coding_team.models import Plan, TaskStatus
from coding_team.orchestrator import JsonTaskStore, Orchestrator


class RecordingDeveloper:
    def __init__(self) -> None:
        self.calls = 0

    def implement(self, plan: Plan) -> dict[str, Any]:
        self.calls += 1
        return {"changed_files": list(plan.files), "status": "implemented"}


class CodingTeamTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.developer = RecordingDeveloper()
        self.store = JsonTaskStore(Path(self.temporary_directory.name))
        self.team = Orchestrator(
            store=self.store,
            planner=Planner(),
            developer=self.developer,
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

    def test_modified_plan_invalidates_approval(self) -> None:
        task = self.team.propose("Add a feature", ("src/feature.py",))
        approved = self.team.approve(task.id, "Project owner")
        approved.plan = Plan("Changed objective", approved.plan.steps, approved.plan.files)
        self.store.save(approved)

        with self.assertRaises(PermissionError):
            self.team.execute(task.id)

        self.assertEqual(self.developer.calls, 0)


if __name__ == "__main__":
    unittest.main()
