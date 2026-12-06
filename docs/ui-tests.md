# Interactive Blender UI tests

These tests run separately from `tests\blender\run_tests.py`. They launch
an interactive Blender with factory startup and isolated user directories,
then execute test code in the Node Editor using Blender timers. They do not
open or save a user `.blend` file.

## Prerequisites

- Blender 4.4 or newer and a working desktop.
- Python 3.13 or newer and a checkout named `right_angled`.

## Run

From the `right_angled` repository, adjust the path to match the local
Blender installation:

```powershell
python tests\blender\run_ui_tests.py --blender "C:\Program Files\Blender Foundation\Blender 4.4\blender.exe"
```

To test a different Blender UI scale in the isolated session:

```powershell
python tests\blender\run_ui_tests.py --blender "C:\Program Files\Blender Foundation\Blender 4.4\blender.exe" --ui-scale 1.25
```

The runner reports the requested Blender UI scale and effective DPI scale;
the latter also depends on the system display settings.

The runner starts a dedicated Blender window, waits for the Node Editor to
render, and reports each case as `PASS`. Failure produces a traceback and a
nonzero exit code. The runner closes its own Blender process and removes its
temporary user and recovery files when it exits. Do not interact with the test
window while it runs.

The cases check right-angle connections through linked reroutes, a branching
cycle, conflicting constraints, multi-input connections, and nodes in a
frame. Selected-frame cases check nested groups, unselected children,
active nodes and Frames, partial alignment, horizontal Reroute alignment,
and Undo. They check selection after injected failures and postprocessing of
unvisited nodes without moving unselected reroutes. They also check alignment
of a selected frame and child, horizontal and
vertical spacing, uniform node width, and error reporting without node changes
when preferences are unavailable. Spacing cases cover rounded coordinate
groups with differing dimensions, reroutes, and selected nested frames with
children, on both axes. They check the active node, selection, unselected nodes,
and the unaffected axis. When the active node is inside a selected frame, they
also check its movement with the frame and the existing ordering of placement.
The nested frame cases check positions after redraw, allowing two units for
frame bounds and child-local layout adjustments.
They compare input and output socket
coordinates with the nodes' edges and bounds, then verify that both sockets
follow their nodes after movement and redraw. Socket position and alignment
checks allow a two-unit tolerance for Blender's UI layout rounding.
The branching cycle uses a three-unit tolerance: in Blender 5.3, the
Separate XYZ input's measured offset changed by 2.4 units after movement.
They also check icon availability, the add-on shortcut, sidebar visibility
preferences, and the refresh timer's shared state.

Curve to Lines tests compare crossing results with Blender's Reroute operator
for several curve settings, including individual multi-input links. They test
conversion, rollback, chained Reroutes, selection, and multi-input ordering.
The runner enables Blender's event simulation to exercise modal dragging,
cancellation, no-hit gestures, add-on cleanup, and a one-step Undo. The modal
operator is invoked directly in these tests: actual shortcut dispatch, sidebar
button clicks, menu navigation, and screenshots are not tested.
Modifier-preview tests exercise key press and release events, changed and
disabled shortcuts, manual button mode, and cleanup when an area is changed.

The older right-angle Undo test explicitly pushes checkpoints before and after
the operation; it does not verify automatic Undo entries from user interaction.
They do not cover every node configuration or UI scale. Continue manual checks
for those cases and use the background tests for older supported Blender
versions.
