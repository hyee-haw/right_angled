# Right-Angled Node Connection

## Commands

- Sync the Python environment: `uv sync`
- Lint the project: `uv run ruff check .`
- Lint only the add-on module: `uv run ruff check __init__.py`
- Run Blender tests:
  `blender --background --factory-startup --python-exit-code 1 --python tests\blender\run_tests.py`
- Run one Blender test:
  `blender --background --factory-startup --python-exit-code 1 --python tests\blender\run_tests.py -- --test NodeTreeTests.test_connected_nodes_are_found_from_each_endpoint`
- Run interactive Blender UI tests through Blender Lab MCP: see
  `docs/ui-tests.md` for prerequisites and the command.
- Build the extension package (requires Blender 4.2+ on `PATH`):
  `blender --command extension build --source-dir . --output-dir dist`

The Blender test runner uses the standard library `unittest` and must run with
Blender's Python. It covers node-tree helpers and registration lifecycle.
The separate MCP UI tests cover right-angle connections with a reroute and
selection restoration, frame alignment, spacing, and node width on the latest
Blender. They exercise operators in a real Node Editor, not mouse or keyboard
input. Other layouts, UI scales, and supported Blender versions still require
additional validation.

## Architecture

- This Blender 4.2+ extension uses root-level modules: `__init__.py` defines
  `register()` and `unregister()`, `node_geometry.py` contains geometry helpers,
  `operators.py` contains node operations, and `ui.py` contains preferences,
  menus, the sidebar, and shared UI state.
- `blender_manifest.toml` is the source of truth for extension metadata and
  packaging. Its build exclusions omit development resources such as `.github/`,
  `local/`, and `package/`.
- Operators share behavior through `BaseOperator`,
  `ChangeNodePositionOperator`, and `AlignNodePositionOperator`. They operate
  on the active and selected nodes in the Node Editor; menus and the sidebar
  dispatch them by `bl_idname`.
- `register()` loads SVG preview icons, registers Blender classes, installs
  the configurable Node Editor shortcut (default Shift+Ctrl+A), and adds
  temporary properties to `bpy.types.Node`. Keep `unregister()` as the inverse:
  stop timers, remove properties and keymaps, unregister classes in reverse
  order, and release preview icons. UI icon and timer state belongs to `ui.py`;
  access it through that module so all consumers see the current values.

## Project Conventions

- Use `node.location_absolute` for absolute coordinates. Node dimensions and
  socket locations require conversion using `ui_scale()`.
- Reroute nodes have no width or height. Alignment and spacing first separate
  selected frames from other nodes and omit descendants of selected frames so
  nodes inside a selected frame are not moved twice.
- `get_socket_location()` reads Blender runtime memory with `ctypes`; offsets
  depend on Blender version and platform. Preserve its version/platform
  branches and validate changes in Blender, especially on Windows.
- Right-angle traversal temporarily deselects nodes to prevent recursive
  loops, then restores the original selection. Preserve this lifecycle when
  changing connection traversal.
- Add Blender classes to `classes` in registration dependency order. Keep
  `list_icon_files` synchronized with the SVG names in `icons/`.
- Python requires 3.13+. Ruff enforces 79-character code lines and
  72-character comment/docstring lines; `.format()` calls are permitted.
