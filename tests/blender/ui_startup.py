import json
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


def finish(status: str, error: str | None = None) -> None:
    result_path.write_text(
        json.dumps(
            {
                "status": status,
                "version": bpy.app.version_string,
                "passed": state["passed"],
                "error": error,
            }
        ),
        encoding="utf-8",
    )
    bpy.ops.wm.quit_blender()


def step() -> float | None:
    global deadline
    global last_measurement
    global socket_initial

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
        if not cases["ready"]()["ready"]:
            return 0.2
        if state["phase"] == "run":
            result = cases["run"](case)
            if case == "right_angle":
                state["phase"] = "alignment"
                deadline = time.monotonic() + 15
                return 0.2
            if case == "socket_location":
                socket_initial = result["initial"]
                state["phase"] = "socket_movement"
                deadline = time.monotonic() + 15
                return 0.2
        elif state["phase"] == "alignment":
            measurement = cases["right_angle_alignment"]()
            last_measurement = measurement
            if not measurement["aligned"]:
                return 0.2
        elif state["phase"] == "socket_movement":
            if socket_initial is None:
                raise RuntimeError("Initial socket measurements are missing")
            measurement = cases["socket_movement"](socket_initial)
            last_measurement = measurement
            if not measurement["aligned"]:
                return 0.2
        else:
            raise RuntimeError(f"Unknown UI test phase: {state['phase']}")

        state["passed"].append(case)
        state["index"] += 1
        last_measurement = None
        socket_initial = None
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
