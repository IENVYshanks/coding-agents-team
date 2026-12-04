from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from coding_team.doctor import run_doctor


class DoctorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.config = Path(self.temporary.name) / "team.toml"
        self.config.write_text(
            '[execution]\ndeveloper_command = ["python", "adapter.py", "--model", '
            '"ollama/qwen3:4b-instruct"]\n',
            encoding="utf-8",
        )

    @staticmethod
    def _which(name: str) -> str:
        return f"/tools/{name}"

    @staticmethod
    def _successful_runner(
        command: tuple[str, ...], **_: object
    ) -> subprocess.CompletedProcess[str]:
        if command[-1] == "list":
            output = "NAME ID SIZE\nqwen3:4b-instruct abc 2.5GB\n"
        else:
            output = "version 1.0\n"
        return subprocess.CompletedProcess(command, 0, output, "")

    def test_all_checks_pass_for_installed_local_stack(self) -> None:
        result = run_doctor(
            self.config, runner=self._successful_runner, which=self._which
        )

        self.assertTrue(result["ok"])
        self.assertEqual(
            [check["name"] for check in result["checks"]],
            ["configuration", "opencode", "ollama", "model"],
        )

    def test_missing_configured_model_fails(self) -> None:
        def runner(
            command: tuple[str, ...], **_: object
        ) -> subprocess.CompletedProcess[str]:
            output = "NAME ID SIZE\nother:latest abc 1GB\n" if command[-1] == "list" else "1.0"
            return subprocess.CompletedProcess(command, 0, output, "")

        result = run_doctor(self.config, runner=runner, which=self._which)

        self.assertFalse(result["ok"])
        model_check = result["checks"][-1]
        self.assertEqual(model_check["name"], "model")
        self.assertFalse(model_check["ok"])

    def test_invalid_configuration_fails_without_running_tools(self) -> None:
        self.config.write_text("invalid = [", encoding="utf-8")

        result = run_doctor(
            self.config,
            runner=self._successful_runner,
            which=lambda _name: None,
        )

        self.assertFalse(result["ok"])
        self.assertFalse(result["checks"][0]["ok"])


if __name__ == "__main__":
    unittest.main()
