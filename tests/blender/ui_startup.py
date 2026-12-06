import json
import math
import os
from pathlib import Path
import runpy
import sys
import time
import traceback
from typing import TypedDict

import addon_utils
import bpy


if bpy.app.background:
    raise RuntimeError("UI tests require an interactive Blender session")

sys.path.insert(0, os.environ["RIGHT_ANGLED_TEST_ADDON_PARENT"])
if addon_utils.enable("right_angled", default_set=True) is None:
    raise RuntimeError("Could not enable Right-Angled")

requested_scale = os.environ.get("RIGHT_ANGLED_TEST_UI_SCALE")
if requested_scale is not None:
    bpy.context.preferences.view.ui_scale = float(requested_scale)

class TestState(TypedDict):
    phase: str
    index: int
    passed: list[str]


cases = runpy.run_path(str(Path(__file__).with_name("ui_cases.py")))
case_names: list[str] = json.loads(os.environ["RIGHT_ANGLED_TEST_CASES"])
result_path = Path(os.environ["RIGHT_ANGLED_TEST_RESULT"])
state: TestState = {"phase": "prepare", "index": 0, "passed": []}
deadline = time.monotonic() + 60
last_measurement: dict | None = None
socket_initial: dict | None = None
spacing_snapshot: dict | None = None
modal_snapshot: dict | None = None
active_absolute: tuple[float, float] | None = None
frame_snapshot: dict | None = None


def finish(status: str, error: str | None = None) -> None:
    result_path.write_text(
        json.dumps(
            {
                "status": status,
                "version": bpy.app.version_string,
                "passed": state["passed"],
                "error": error,
                "ui_scale": bpy.context.preferences.view.ui_scale,
                "effective_ui_scale": bpy.context.preferences.system.dpi
                / 72.0,
            }
        ),
        encoding="utf-8",
    )
    bpy.ops.wm.quit_blender()


def step() -> float | None:
    global deadline
    global last_measurement
    global socket_initial
    global spacing_snapshot
    global modal_snapshot
    global active_absolute
    global frame_snapshot

    try:
        if time.monotonic() > deadline:
            case = case_names[state["index"]]
            raise TimeoutError(
                f"UI test timed out: {case}, phase {state['phase']}, "
                f"measurement {last_measurement}"
            )
        if state["phase"] == "prepare":
            window = bpy.context.window
            if window is None:
                return 0.2
            if requested_scale is not None and not math.isclose(
                bpy.context.preferences.view.ui_scale,
                float(requested_scale),
                abs_tol=0.01,
            ):
                raise RuntimeError("Blender did not apply the requested scale")
            area = max(
                window.screen.areas, key=lambda item: item.width * item.height
            )
            area.type = "NODE_EDITOR"
            area.ui_type = "ShaderNodeTree"
            area.tag_redraw()
            state["phase"] = "setup"
            deadline = time.monotonic() + 15
            return 0.5

        case = case_names[state["index"]]
        if state["phase"] == "setup":
            cases["setup"](case)
            state["phase"] = "run"
            deadline = time.monotonic() + 15
            return 0.2
        if state["phase"].startswith("modal_"):
            if modal_snapshot is None:
                raise RuntimeError("Modal test state is missing")
            phase = state["phase"].removeprefix("modal_")
            if phase == "area_check":
                if not cases["check_curve_area"](modal_snapshot):
                    return 0.2
                state["phase"] = "modal_check"
            elif phase == "check":
                if not cases["check_curve_modal"](case, modal_snapshot):
                    return 0.2
            else:
                cases["send_curve_mouse"](case, phase, modal_snapshot)
                state["phase"] = {
                    "start": "modal_press",
                    "press": "modal_move",
                    "move": "modal_release",
                    "release": "modal_check",
                }[phase]
                if (
                    phase == "start"
                    and case in {
                        "curve_modal_toggle", "curve_modal_unregister"
                    }
                ) or (phase == "press" and case == "curve_modal_cancel"):
                    state["phase"] = "modal_check"
                return 0.2
        elif state["phase"].startswith("modifier_"):
            if modal_snapshot is None:
                raise RuntimeError("Modifier test state is missing")
            stage = int(state["phase"].removeprefix("modifier_"))
            if not cases["step_modifier_preview"](stage, modal_snapshot):
                state["phase"] = f"modifier_{stage + 1}"
                return 0.2
        elif not cases["ready"]()["ready"]:
            return 0.2
        if state["phase"] == "run":
            result = cases["run"](case)
            if case == "curve_modifier_preview":
                modal_snapshot = result["modal_snapshot"]
                state["phase"] = "modifier_0"
                deadline = time.monotonic() + 15
                return 0.2
            if case.startswith("curve_modal_"):
                modal_snapshot = result["modal_snapshot"]
                state["phase"] = (
                    "modal_area_check" if case == "curve_modal_area"
                    else "modal_start"
                )
                deadline = time.monotonic() + 15
                return 0.2
            if case in {
                "right_angle", "right_angle_reroute_chain",
                "right_angle_branch_cycle", "right_angle_frame",
            }:
                active_absolute = result.get("active_absolute")
                state["phase"] = "alignment"
                deadline = time.monotonic() + 15
                return 0.2
            if (
                case.startswith("right_angle_group")
                and case != "right_angle_group_undo"
            ):
                frame_snapshot = result["frame_snapshot"]
                state["phase"] = "frame_group"
                deadline = time.monotonic() + 15
                return 0.2
            if case == "socket_location":
                socket_initial = result["initial"]
                state["phase"] = "socket_movement"
                deadline = time.monotonic() + 15
                return 0.2
            if case in {
                "horizontal_spacing_frames",
                "vertical_spacing_frames",
            }:
                spacing_snapshot = result["spacing_snapshot"]
                state["phase"] = "spacing_redraw"
                deadline = time.monotonic() + 15
                return 0.2
        elif state["phase"] == "modal_check":
            pass
        elif state["phase"].startswith("modifier_"):
            pass
        elif state["phase"] == "alignment":
            check = {
                "right_angle": "right_angle_alignment",
                "right_angle_frame": "right_angle_alignment",
                "right_angle_reroute_chain": "reroute_chain_alignment",
                "right_angle_branch_cycle": "right_angle_branch_alignment",
            }[case]
            measurement = cases[check]()
            last_measurement = measurement
            if not measurement["aligned"]:
                return 0.2
            if case == "right_angle_frame":
                assert active_absolute is not None
                cases["check_active_absolute"](active_absolute)
        elif state["phase"] == "socket_movement":
            if socket_initial is None:
                raise RuntimeError("Initial socket measurements are missing")
            measurement = cases["socket_movement"](socket_initial)
            last_measurement = measurement
            if not measurement["aligned"]:
                return 0.2
        elif state["phase"] == "frame_group":
            if frame_snapshot is None:
                raise RuntimeError("Frame group snapshot is missing")
            measurement = cases["check_frame_group"](case, frame_snapshot)
            last_measurement = measurement
            if not measurement["aligned"]:
                return 0.2
        elif state["phase"] == "spacing_redraw":
            if spacing_snapshot is None:
                raise RuntimeError("Spacing snapshot is missing")
            cases["check_spacing_redraw"](spacing_snapshot)
        else:
            raise RuntimeError(f"Unknown UI test phase: {state['phase']}")

        state["passed"].append(case)
        state["index"] += 1
        last_measurement = None
        socket_initial = None
        spacing_snapshot = None
        modal_snapshot = None
        if state["index"] == len(case_names):
            finish("ok")
            return None
        state["phase"] = "setup"
        deadline = time.monotonic() + 15
        return 0.2
    except Exception:
        error = traceback.format_exc()
        print(error, file=sys.stderr)
        finish("error", error)
        return None


bpy.app.timers.register(step, first_interval=0.5)
