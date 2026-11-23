# Right-Angled Node Connection

## Commands

- Sync the Python environment: `uv sync`
- Lint the project: `uv run ruff check .`
- Lint only the add-on module: `uv run ruff check __init__.py`
- Build the extension package (requires Blender 4.2+ on `PATH`):
  `blender --command extension build --source-dir . --output-dir dist`

There is no automated test suite or single-test runner. To check one behavior,
open a Blender Node Editor, create a small node setup for that operation, and
invoke it from the search menu (F3). For right-angle connection, include a
connected reroute and verify the original node selection is restored. For
alignment or spacing, include a frame or reroute to check special-node handling.

## Architecture

- This Blender 4.2+ extension is implemented in the root-level `__init__.py`,
  which defines Blender's `register()` and `unregister()` entry points.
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
  order, and release preview icons.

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
