# Interactive Blender UI tests

These tests run separately from `tests\blender\run_tests.py`. They launch
an interactive Blender with factory startup and isolated user directories,
then use Blender Lab's MCP server and add-on to execute test code in the
Node Editor. They do not open or save a user `.blend` file.

## Prerequisites

- The latest installed Blender, version 5.1 or newer, and a working desktop.
- `uv`, Git, and a checkout of this repository named `right_angled`.
- A separate checkout of the
  [official Blender Lab MCP repository](https://projects.blender.org/lab/blender_mcp).
  The tests were verified with commit
  `dbbf836ad4b1025f14a2b3b504c43903f39e0b04`.

For example, in PowerShell, clone the MCP repository outside this repository:

```powershell
git clone https://projects.blender.org/lab/blender_mcp.git C:\Tools\blender_mcp
git -C C:\Tools\blender_mcp checkout --detach dbbf836ad4b1025f14a2b3b504c43903f39e0b04
uv sync
```

## Run

From the `right_angled` repository, adjust the paths to match the local
Blender installation and MCP checkout:

```powershell
uv run --with C:\Tools\blender_mcp\mcp python tests\blender\run_ui_tests.py --blender "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --mcp-source C:\Tools\blender_mcp
```

The command installs the MCP server and its dependencies in a temporary `uv`
environment. It starts a dedicated Blender window and a local-only bridge,
waits for the Node Editor to render, and reports each case as `PASS`. Failure
produces a traceback and a nonzero exit code. The runner closes its own Blender
process and removes its temporary user directories when it exits. Do not
interact with the test window while it runs.

The cases check right-angle connections through a reroute, preservation of
selection during traversal and after injected failures, postprocessing of
unvisited nodes, alignment of a selected frame and child, horizontal and
vertical spacing, uniform node width, and error reporting without node changes
when preferences are unavailable. The socket alignment check allows a
two-unit tolerance for Blender's UI layout rounding.
They also check icon availability, the add-on shortcut, sidebar visibility
preferences, and the refresh timer's shared state.

The tests call Blender operators with a Node Editor context; they do not
simulate mouse clicks, menu navigation, or keyboard shortcuts, or compare
screenshots. The Undo test explicitly pushes checkpoints before and after the
operation; it does not verify automatic Undo entries from user interaction.
They do not cover every node configuration or UI scale. Continue manual checks
for those cases and use the background tests for older supported Blender
versions.
