import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
CASES = (
    "right_angle",
    "socket_location",
    "right_angle_remaining",
    "right_angle_selection_stable",
    "right_angle_exception",
    "right_angle_postprocess_exception",
    "right_angle_undo",
    "frame_alignment",
    "horizontal_spacing",
    "vertical_spacing",
    "width",
    "missing_preferences",
    "ui_resources",
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--blender", type=Path, required=True)
    args = parser.parse_args()
    blender = args.blender.resolve(strict=True)

    env = os.environ.copy()
    env["RIGHT_ANGLED_TEST_ADDON_PARENT"] = str(ROOT.parent)
    env["RIGHT_ANGLED_TEST_CASES"] = json.dumps(CASES)
    env.pop("PYTHONOPTIMIZE", None)
    with tempfile.TemporaryDirectory(prefix="right-angled-ui-") as directory:
        root = Path(directory)
        for variable in (
            "BLENDER_USER_RESOURCES",
            "BLENDER_USER_CONFIG",
            "BLENDER_USER_SCRIPTS",
            "BLENDER_USER_DATAFILES",
            "BLENDER_USER_EXTENSIONS",
            "TEMP",
            "TMP",
            "TMPDIR",
        ):
            path = root / variable
            path.mkdir()
            env[variable] = str(path)
        result_path = root / "result.json"
        env["RIGHT_ANGLED_TEST_RESULT"] = str(result_path)
        log_path = root / "blender.log"
        with log_path.open("w+", encoding="utf-8") as log:
            process = subprocess.Popen(
                [
                    str(blender),
                    "--factory-startup",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(ROOT / "tests" / "blender" / "ui_startup.py"),
                ],
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                try:
                    returncode = process.wait(timeout=300)
                except subprocess.TimeoutExpired as exc:
                    raise TimeoutError("Blender UI tests timed out") from exc
                if returncode != 0:
                    raise RuntimeError(
                        f"Blender exited with code {returncode}"
                    )
                if not result_path.is_file():
                    raise RuntimeError("Blender exited without a test result")
                result = json.loads(result_path.read_text(encoding="utf-8"))
                if not isinstance(result, dict):
                    raise RuntimeError(f"Invalid Blender UI result: {result}")
                if result.get("status") != "ok":
                    raise RuntimeError(
                        f"Blender UI test failed: {result.get('error')}"
                    )
                if result.get("passed") != list(CASES):
                    raise RuntimeError(
                        f"Incomplete Blender UI tests: {result}"
                    )
                version = result.get("version")
                if not isinstance(version, str) or not version:
                    raise RuntimeError(f"Missing Blender version: {result}")
                print(f"Blender {version} (interactive)")
                for case in result["passed"]:
                    print(f"PASS {case}")
            except Exception:
                log.flush()
                log.seek(0)
                print(log.read(), file=sys.stderr)
                raise
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=15)


if __name__ == "__main__":
    main()
