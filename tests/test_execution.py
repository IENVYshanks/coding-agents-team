from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from coding_team.execution import CommandExecutor, StagedCommandDeveloper
from coding_team.models import Plan


class ExecutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.workspace = Path(self.temporary.name)

    def test_developer_applies_only_approved_change(self) -> None:
        target = self.workspace / "approved.txt"
        target.write_text("before", encoding="utf-8")
        command = (
            sys.executable,
            "-c",
            "from pathlib import Path; Path('approved.txt').write_text('after')",
        )
        developer = StagedCommandDeveloper(self.workspace, command, 10)

        result = developer.implement(Plan("change file", ("change it",), ("approved.txt",)))

        self.assertEqual(target.read_text(encoding="utf-8"), "after")
        self.assertEqual(result["changed_files"], ["approved.txt"])

    def test_out_of_scope_change_is_not_applied(self) -> None:
        approved = self.workspace / "approved.txt"
        approved.write_text("before", encoding="utf-8")
        command = (
            sys.executable,
            "-c",
            "from pathlib import Path; Path('unexpected.txt').write_text('no')",
        )
        developer = StagedCommandDeveloper(self.workspace, command, 10)

        with self.assertRaises(PermissionError):
            developer.implement(Plan("change file", ("change it",), ("approved.txt",)))

        self.assertFalse((self.workspace / "unexpected.txt").exists())
        self.assertEqual(approved.read_text(encoding="utf-8"), "before")

    def test_command_timeout_fails_closed(self) -> None:
        executor = CommandExecutor(self.workspace, timeout_seconds=1)
        command = (sys.executable, "-c", "import time; time.sleep(5)")

        with self.assertRaises(RuntimeError):
            executor.run(command)


if __name__ == "__main__":
    unittest.main()

