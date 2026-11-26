import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch


path = Path(__file__).parent / "blender" / "run_ui_tests.py"
spec = importlib.util.spec_from_file_location("ui_test_runner", path)
assert spec is not None and spec.loader is not None
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class UIRunnerTests(unittest.TestCase):
    def run_with_process(self, launch, *args: str) -> None:
        with (
            patch.object(
                sys, "argv", ["runner", "--blender", sys.executable, *args]
            ),
            patch.object(runner.subprocess, "Popen", side_effect=launch),
            contextlib.redirect_stderr(io.StringIO()),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            runner.main()

    def test_rejects_missing_result_after_clean_exit(self) -> None:
        process = Mock()
        process.wait.return_value = 0
        process.poll.return_value = 0
        with self.assertRaisesRegex(RuntimeError, "without a test result"):
            self.run_with_process(Mock(return_value=process))

    def test_rejects_incomplete_case_results(self) -> None:
        process = Mock()
        process.wait.return_value = 0
        process.poll.return_value = 0

        def launch(*_, **kwargs):
            result_path = Path(kwargs["env"]["RIGHT_ANGLED_TEST_RESULT"])
            result_path.write_text(
                json.dumps(
                    {"status": "ok", "version": "4.4", "passed": []}
                ),
                encoding="utf-8",
            )
            return process

        with self.assertRaisesRegex(RuntimeError, "Incomplete Blender UI"):
            self.run_with_process(launch)

    def test_reports_blender_test_failure(self) -> None:
        process = Mock()
        process.wait.return_value = 0
        process.poll.return_value = 0

        def launch(*_, **kwargs):
            result_path = Path(kwargs["env"]["RIGHT_ANGLED_TEST_RESULT"])
            result_path.write_text(
                json.dumps({"status": "error", "error": "Test failure"}),
                encoding="utf-8",
            )
            return process

        with self.assertRaisesRegex(RuntimeError, "Test failure"):
            self.run_with_process(launch)

    def test_timeout_terminates_blender_and_preserves_cause(self) -> None:
        process = Mock()
        error = subprocess.TimeoutExpired("blender", 300)
        process.wait.side_effect = [error, 0]
        process.poll.return_value = None

        with self.assertRaisesRegex(TimeoutError, "timed out") as raised:
            self.run_with_process(Mock(return_value=process))

        self.assertIs(raised.exception.__cause__, error)
        process.terminate.assert_called_once_with()

    def test_ui_scale_must_be_applied_and_reported(self) -> None:
        process = Mock()
        process.wait.return_value = 0
        process.poll.return_value = 0

        def launch(*_, **kwargs):
            env = kwargs["env"]
            self.assertEqual(env["RIGHT_ANGLED_TEST_UI_SCALE"], "1.25")
            Path(env["RIGHT_ANGLED_TEST_RESULT"]).write_text(
                json.dumps(
                    {
                        "status": "ok",
                        "version": "4.4",
                        "passed": list(runner.CASES),
                        "ui_scale": 1.0,
                        "effective_ui_scale": 1.0,
                    }
                ),
                encoding="utf-8",
            )
            return process

        with self.assertRaisesRegex(RuntimeError, "Invalid UI scale"):
            self.run_with_process(launch, "--ui-scale", "1.25")

    def test_rejects_nonfinite_ui_scale_without_starting_blender(self) -> None:
        launch = Mock()
        with self.assertRaises(SystemExit) as raised:
            self.run_with_process(launch, "--ui-scale", "nan")
        self.assertEqual(raised.exception.code, 2)
        launch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
