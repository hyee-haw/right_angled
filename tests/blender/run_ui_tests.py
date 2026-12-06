import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
CASES = (
    "right_angle",
    "right_angle_reroute_chain",
    "right_angle_frame",
    "right_angle_group",
    "right_angle_group_active",
    "right_angle_group_active_frame",
    "right_angle_group_inner",
    "right_angle_group_pair",
    "right_angle_group_partial",
    "right_angle_group_reroute",
    "right_angle_group_undo",
    "right_angle_branch_cycle",
    "right_angle_conflict",
    "right_angle_multi_input",
    "socket_location",
    "right_angle_remaining",
    "right_angle_selection_stable",
    "right_angle_exception",
    "right_angle_postprocess_exception",
    "right_angle_undo",
    "curve_hit_detection",
    "curve_hit_multi_input",
    "curve_convert_single",
    "curve_convert_group",
    "curve_convert_chain",
    "curve_convert_multi",
    "curve_convert_shared_reroute",
    "curve_modifier_preview",
    "curve_modal_button",
    "curve_modal_direct",
    "curve_modal_toggle",
    "curve_modal_cancel",
    "curve_modal_miss",
    "curve_modal_unregister",
    "curve_modal_undo",
    "curve_modal_area",
    "frame_alignment",
    "horizontal_spacing",
    "vertical_spacing",
    "horizontal_spacing_groups",
    "vertical_spacing_groups",
    "horizontal_spacing_reroutes",
    "vertical_spacing_reroutes",
    "horizontal_spacing_frames",
    "vertical_spacing_frames",
    "horizontal_spacing_active_in_frame",
    "vertical_spacing_active_in_frame",
    "width",
    "missing_preferences",
    "ui_resources",
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--blender", type=Path, required=True)
    parser.add_argument("--ui-scale", type=float)
    args = parser.parse_args()
    if args.ui_scale is not None and (
        not math.isfinite(args.ui_scale) or args.ui_scale <= 0
    ):
        parser.error("--ui-scale must be a positive finite number")
    blender = args.blender.resolve(strict=True)

    env = os.environ.copy()
    env["RIGHT_ANGLED_TEST_ADDON_PARENT"] = str(ROOT.parent)
    env["RIGHT_ANGLED_TEST_CASES"] = json.dumps(CASES)
    if args.ui_scale is not None:
        env["RIGHT_ANGLED_TEST_UI_SCALE"] = str(args.ui_scale)
    else:
        env.pop("RIGHT_ANGLED_TEST_UI_SCALE", None)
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
                    "--enable-event-simulate",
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
                if args.ui_scale is not None:
                    scale = result.get("ui_scale")
                    effective = result.get("effective_ui_scale")
                    if (
                        not isinstance(scale, (int, float))
                        or not math.isclose(scale, args.ui_scale, abs_tol=0.01)
                        or not isinstance(effective, (int, float))
                        or not math.isfinite(effective)
                        or effective <= 0
                    ):
                        raise RuntimeError(
                            f"Invalid UI scale result: {result}"
                        )
                    print(f"UI scale {scale}; effective DPI scale {effective}")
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
