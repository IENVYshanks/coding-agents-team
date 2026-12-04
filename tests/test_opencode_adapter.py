from __future__ import annotations

import io
import unittest

from coding_team.opencode_adapter import build_command, build_prompt, read_request


class OpenCodeAdapterTests(unittest.TestCase):
    def test_request_and_prompt_preserve_approved_scope(self) -> None:
        objective, files = read_request(
            io.StringIO(
                '{"objective":"Add health check","files":["src/health.py",'
                '"tests/test_health.py"]}'
            )
        )

        prompt = build_prompt(objective, files)

        self.assertIn("Add health check", prompt)
        self.assertIn("- src/health.py", prompt)
        self.assertIn("- tests/test_health.py", prompt)
        self.assertIn("only these approved files", prompt)

    def test_request_rejects_parent_traversal(self) -> None:
        with self.assertRaises(ValueError):
            read_request(io.StringIO('{"objective":"bad","files":["../secret"]}'))

    def test_command_uses_noninteractive_local_model(self) -> None:
        command = build_command("opencode.cmd", "ollama/qwen2.5-coder:7b", "prompt")

        self.assertEqual(command[0:2], ("opencode.cmd", "run"))
        self.assertIn("--standalone", command)
        self.assertIn("--auto", command)
        self.assertIn("ollama/qwen2.5-coder:7b", command)


if __name__ == "__main__":
    unittest.main()

