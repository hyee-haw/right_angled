# Copyright (C) 2026 Hyee Haw
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://gnu.org>.

from dataclasses import dataclass
from typing import TYPE_CHECKING

import bpy
import gpu
import mathutils
from gpu_extras.batch import batch_for_shader

from .link_intersection import _link_endpoints, crossed_links
from .operators import NDIGITS, replace_link_source

if TYPE_CHECKING:
    import bpy.stub_internal.rna_enums as rna_enums


@dataclass
class _Connection:
    link: bpy.types.NodeLink
    source: bpy.types.NodeSocket
    target: bpy.types.NodeSocket
    source_node: bpy.types.Node
    target_node: bpy.types.Node
    start: mathutils.Vector
    end: mathutils.Vector
    sort_id: int


def _reroute(node: bpy.types.Node) -> bool:
    return node.bl_idname == "NodeReroute"


def _straight(start: mathutils.Vector, end: mathutils.Vector) -> bool:
    return (
        round(start.x - end.x, NDIGITS) == 0
        or round(start.y - end.y, NDIGITS) == 0
    )


def _absolute_x(node: bpy.types.Node, x: float) -> None:
    node.location.x += x - node.location_absolute.x


def _new_reroute(
    tree: bpy.types.NodeTree,
    created: list[bpy.types.Node],
    x: float,
    y: float,
) -> bpy.types.Node:
    node = tree.nodes.new("NodeReroute")
    created.append(node)
    node.location = (x, y)
    node.select = False
    return node


def _new_link(
    tree: bpy.types.NodeTree,
    source: bpy.types.NodeSocket,
    target: bpy.types.NodeSocket,
) -> None:
    if tree.links.new(source, target, verify_limits=False) is None:
        raise RuntimeError("Could not create a reroute connection")


def _current_link(connection: _Connection) -> bpy.types.NodeLink:
    links = connection.target.links
    if links is None:
        raise RuntimeError("The target socket links are unavailable")
    candidates = [
        link
        for link in links
        if not connection.target.is_multi_input
        or link.multi_input_sort_id == connection.sort_id
    ]
    if len(candidates) != 1:
        raise RuntimeError("Could not identify the original connection")
    return candidates[0]


def _chain_order(
    connections: list[_Connection],
) -> list[_Connection]:
    edges = [
        item
        for item in connections
        if _reroute(item.source_node) and _reroute(item.target_node)
    ]
    ordered = []
    remaining = list(edges)
    while remaining:
        targets = {item.target_node for item in remaining}
        ready = [item for item in remaining if item.source_node not in targets]
        if not ready:
            raise ValueError("Selected reroute connections contain a cycle")
        ordered.extend(ready)
        remaining = [item for item in remaining if item not in ready]
    return ordered


def convert_links(
    tree: bpy.types.NodeTree, links: list[bpy.types.NodeLink]
) -> bool:
    """Turn selected connections into orthogonal segments."""
    connections = []
    for link in links:
        source, target = link.from_socket, link.to_socket
        source_node, target_node = link.from_node, link.to_node
        if (
            link.id_data != tree
            or source is None
            or target is None
            or source_node is None
            or target_node is None
        ):
            raise ValueError("A selected link has invalid endpoints")
        start, end = _link_endpoints(link)
        connections.append(
            _Connection(
                link, source, target, source_node, target_node,
                start, end, link.multi_input_sort_id,
            )
        )

    chain = _chain_order(connections)
    if all(_straight(item.start, item.end) for item in connections):
        return False
    for item in connections:
        if item.target.is_multi_input:
            connected = item.target.links
            if connected is None:
                raise RuntimeError("Multi-input links are unavailable")
            ids = sorted(link.multi_input_sort_id for link in connected)
            if ids != list(range(len(ids))):
                raise ValueError("Multi-input link order is not normalized")

    groups: dict[bpy.types.NodeSocket, list[_Connection]] = {}
    for item in connections:
        if not _reroute(item.source_node):
            groups.setdefault(item.source, []).append(item)

    created: list[bpy.types.Node] = []
    selection = [(node, node.select) for node in tree.nodes]
    active = tree.nodes.active
    positions = {
        node: node.location.copy() for node in tree.nodes if _reroute(node)
    }
    changed = False
    try:
        for source, group in groups.items():
            if all(_straight(item.start, item.end) for item in group):
                continue
            shared_x = min(
                item.end.x if _reroute(item.target_node)
                else (item.start.x + item.end.x) / 2
                for item in group
            )
            shared = _new_reroute(
                tree, created, shared_x, group[0].start.y
            )
            _new_link(tree, source, shared.inputs[0])
            changed = True
            for item in group:
                target_pos = item.end.copy()
                if _reroute(item.target_node):
                    if not _straight(shared.location, target_pos):
                        _absolute_x(item.target_node, shared_x)
                elif not _straight(shared.location, target_pos):
                    second = _new_reroute(
                        tree, created, shared_x, target_pos.y
                    )
                    _new_link(tree, shared.outputs[0], second.inputs[0])
                    item.link = replace_link_source(
                        tree, item.link, second.outputs[0]
                    )
                    continue
                item.link = replace_link_source(
                    tree, item.link, shared.outputs[0]
                )

        for item in chain:
            start = item.source_node.location_absolute
            end = item.target_node.location_absolute
            if not _straight(start, end):
                _absolute_x(item.target_node, start.x)
                changed = True

        for item in connections:
            if not _reroute(item.source_node) or _reroute(item.target_node):
                continue
            start = item.source_node.location_absolute
            if _straight(start, item.end):
                continue
            node = _new_reroute(tree, created, start.x, item.end.y)
            _new_link(tree, item.source, node.inputs[0])
            item.link = replace_link_source(tree, item.link, node.outputs[0])
            changed = True
    except Exception:
        for item in connections:
            current = _current_link(item)
            if current.from_socket != item.source:
                replace_link_source(tree, current, item.source)
        for node in reversed(created):
            tree.nodes.remove(node)
        for node, position in positions.items():
            node.location = position
        raise
    finally:
        for node, selected in selection:
            node.select = selected
        tree.nodes.active = active
    return changed


def _draw_path(operator: "NODE_OT_rightangled_curve_to_line") -> None:
    area = bpy.context.area
    if (
        area is None
        or area.as_pointer() != operator.area_pointer
        or len(operator.path) < 2
    ):
        return
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    batch = batch_for_shader(shader, "LINE_STRIP", {"pos": operator.path})
    gpu.state.blend_set("ALPHA")
    gpu.state.line_width_set(2.0)
    shader.bind()
    shader.uniform_float("color", (0.25, 0.75, 1.0, 0.9))
    batch.draw(shader)
    gpu.state.line_width_set(1.0)
    gpu.state.blend_set("NONE")


class NODE_OT_rightangled_curve_to_line(bpy.types.Operator):
    """Convert node links crossed by a right-mouse drag."""

    bl_idname = "node.rightangled_curve_to_line"
    bl_label = "Curve to Lines"
    bl_options = {"UNDO"}  # noqa: RUF012

    wait_for_drag: bpy.props.BoolProperty(default=False, options={"SKIP_SAVE"})
    sessions: dict[int, "NODE_OT_rightangled_curve_to_line"] = {}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        area = context.area
        space = context.space_data
        return (
            area is not None
            and area.type == "NODE_EDITOR"
            and isinstance(space, bpy.types.SpaceNodeEditor)
            and space.edit_tree is not None
            and space.edit_tree.is_editable
        )

    def _area(self) -> bpy.types.Area | None:
        for window in self.window_manager.windows:
            if window.as_pointer() != self.window_pointer:
                continue
            for area in window.screen.areas:
                if area.as_pointer() == self.area_pointer:
                    return area
        return None

    def _stop(self) -> None:
        if self.draw_handler is not None:
            bpy.types.SpaceNodeEditor.draw_handler_remove(
                self.draw_handler, "WINDOW"
            )
            self.draw_handler = None
        if self.timer is not None:
            self.window_manager.event_timer_remove(self.timer)
            self.timer = None
        if self.sessions.get(self.area_pointer) is self:
            del self.sessions[self.area_pointer]
        area = self._area()
        if area is not None:
            area.tag_redraw()

    def invoke(
        self, context: bpy.types.Context, event: bpy.types.Event
    ) -> set["rna_enums.OperatorReturnItems"]:
        from . import ui

        area = context.area
        window = context.window
        space = context.space_data
        if (
            area is None
            or window is None
            or not isinstance(space, bpy.types.SpaceNodeEditor)
            or space.edit_tree is None
        ):
            return {"CANCELLED"}

        area_pointer = area.as_pointer()
        existing = self.sessions.get(area_pointer)
        if existing is not None:
            existing._stop()
            return {"CANCELLED"}

        self.area_pointer = area_pointer
        ui.update_curve_modifiers(area_pointer, event)
        self.window_pointer = window.as_pointer()
        self.tree_pointer = space.edit_tree.as_pointer()
        self.window_manager = context.window_manager
        self.draw_handler = None
        self.path: list[tuple[float, float]] = []
        self.dragging = not self.wait_for_drag
        self.timer = self.window_manager.event_timer_add(0.25, window=window)
        self.sessions[area_pointer] = self
        if self.dragging:
            region = next(
                (item for item in area.regions if item.type == "WINDOW"), None
            )
            if region is None:
                self._stop()
                self.report({"ERROR"}, "Node Editor window is unavailable")
                return {"CANCELLED"}
            self.path = [(event.mouse_x - region.x, event.mouse_y - region.y)]
            if event.value == "CLICK_DRAG":
                self.path.insert(
                    0,
                    (
                        event.mouse_prev_press_x - region.x,
                        event.mouse_prev_press_y - region.y,
                    ),
                )
            self.draw_handler = bpy.types.SpaceNodeEditor.draw_handler_add(
                _draw_path, (self,), "WINDOW", "POST_PIXEL"
            )
        self.window_manager.modal_handler_add(self)
        area.tag_redraw()
        return {"RUNNING_MODAL"}

    def modal(
        self, context: bpy.types.Context, event: bpy.types.Event
    ) -> set["rna_enums.OperatorReturnItems"]:
        from . import ui

        ui.update_curve_modifiers(self.area_pointer, event)
        area = self._area()
        if (
            self.sessions.get(self.area_pointer) is not self
            or area is None
            or area.type != "NODE_EDITOR"
            or not isinstance(area.spaces.active, bpy.types.SpaceNodeEditor)
            or area.spaces.active.edit_tree is None
            or area.spaces.active.edit_tree.as_pointer() != self.tree_pointer
        ):
            self._stop()
            return {"CANCELLED"}
        region = next(
            (item for item in area.regions if item.type == "WINDOW"), None
        )
        if region is None:
            self._stop()
            return {"CANCELLED"}
        if event.type == "ESC" and event.value == "PRESS":
            self._stop()
            return {"CANCELLED"}

        position = (event.mouse_x - region.x, event.mouse_y - region.y)
        if not self.dragging:
            inside = (
                0 <= position[0] < region.width
                and 0 <= position[1] < region.height
            )
            if (
                event.type == "RIGHTMOUSE"
                and event.value == "PRESS"
                and inside
            ):
                self.dragging = True
                self.path = [position]
                self.draw_handler = bpy.types.SpaceNodeEditor.draw_handler_add(
                    _draw_path, (self,), "WINDOW", "POST_PIXEL"
                )
                return {"RUNNING_MODAL"}
            return {"PASS_THROUGH"}

        if event.type == "MOUSEMOVE":
            if len(self.path) < 256 and position != self.path[-1]:
                self.path.append(position)
                area.tag_redraw()
            return {"RUNNING_MODAL"}
        if event.type == "RIGHTMOUSE" and event.value == "RELEASE":
            if len(self.path) < 256 and position != self.path[-1]:
                self.path.append(position)
            tree = area.spaces.active.edit_tree
            window = next(
                item for item in self.window_manager.windows
                if item.as_pointer() == self.window_pointer
            )
            try:
                with context.temp_override(window=window, area=area,
                                           region=region):
                    links = crossed_links(context, region, tree, self.path)
                    changed = convert_links(tree, links)
            except Exception as error:
                self.report({"ERROR"}, f"Curve to Lines failed: {error}")
                return {"CANCELLED"}
            finally:
                self._stop()
            return {"FINISHED"} if changed else {"CANCELLED"}
        return {"RUNNING_MODAL"}

    def cancel(self, context: bpy.types.Context) -> None:
        self._stop()


def is_curve_mode_enabled(area: bpy.types.Area | None) -> bool:
    return (
        area is not None
        and area.as_pointer() in NODE_OT_rightangled_curve_to_line.sessions
    )


def cancel_curve_modes() -> None:
    for session in list(NODE_OT_rightangled_curve_to_line.sessions.values()):
        session._stop()
