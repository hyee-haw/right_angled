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

from typing import TYPE_CHECKING

import bpy
import mathutils

from .node_geometry import (
    get_node_bottom_y,
    get_node_height,
    get_node_leftmost_x,
    get_node_rightmost_x,
    get_node_top_y,
    get_node_width,
    get_socket_location,
)
from .preferences import get_addon_preferences
from .right_angle_solver import (
    AlignmentConflict,
    AlignmentSearchLimit,
    Edge,
    SearchBudget,
    solve,
)

if TYPE_CHECKING:
    import bpy.stub_internal.rna_enums as rna_enums
    from .ui import RightAngledPreferences

NDIGITS: int = 0


def replace_link_source(
    tree: bpy.types.NodeTree,
    link: bpy.types.NodeLink,
    source: bpy.types.NodeSocket,
) -> bpy.types.NodeLink:
    """Replace an output, preserving the input order and mute state."""
    if link.id_data != tree or source.id_data != tree or not source.is_output:
        raise ValueError("The link and output must belong to the node tree")

    old_source = link.from_socket
    target = link.to_socket
    if old_source is None or target is None:
        raise ValueError("The link must have both endpoints")
    if source == old_source:
        return link

    muted = link.is_muted
    displaced = None
    if target.is_multi_input:
        socket_links = target.links
        if socket_links is None:
            raise RuntimeError("Multi-input links are unavailable")
        connected = list(socket_links)
        ids = sorted(item.multi_input_sort_id for item in connected)
        if ids != list(range(len(connected))):
            raise ValueError("Multi-input link order is not normalized")
        displaced = max(connected, key=lambda item: item.multi_input_sort_id)
        if displaced == link:
            displaced = None
        else:
            link.swap_multi_input_sort_id(displaced)

    tree.links.remove(link)
    try:
        replacement = tree.links.new(source, target, verify_limits=False)
        if replacement is None:
            raise RuntimeError("Could not create the replacement link")
    except Exception:
        restored = tree.links.new(old_source, target, verify_limits=False)
        if restored is None:
            raise RuntimeError("Could not restore the original link")
        restored.is_muted = muted
        if displaced is not None:
            restored.swap_multi_input_sort_id(displaced)
        raise

    replacement.is_muted = muted
    if displaced is not None:
        replacement.swap_multi_input_sort_id(displaced)
    return replacement


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Base Operator for Right-Angled Node Connection
class BaseOperator(bpy.types.Operator):
    """Base Operator for Right-Angled Node Connection."""

    bl_idname = "node.rightangled_base_operator"
    bl_label = "Base Operator"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        """Poll method to check if the operator can be executed."""

        active_node = getattr(context, "active_node", None)
        if active_node is None:
            return False

        return not (
            active_node.select is False
            or len(getattr(context, "selected_nodes", [])) < 2
        )

    def get_preferences(
        self, context: bpy.types.Context
    ) -> "RightAngledPreferences | None":
        """Returns the preferences for this Addon."""

        preferences = get_addon_preferences(context)
        if preferences is None:
            self.report({"ERROR"}, "Right-Angled preferences are unavailable")
        return preferences


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Operator for changing the position of connected nodes
class ChangeNodePositionOperator(BaseOperator):
    """Base operator for changing the position of connected nodes"""

    bl_idname = "node.rightangled_position_operator"
    bl_label = "Change Node Position"

    @staticmethod
    def set_node_position_socket_origin(
        move_node: bpy.types.Node,
        move_socket: bpy.types.NodeSocket,
        origin_node: bpy.types.Node,
        origin_socket: bpy.types.NodeSocket,
        origin_offset: mathutils.Vector = mathutils.Vector((0.0, 0.0)),
    ) -> mathutils.Vector:
        """
        Adjusts the position of a node based on the socket locations.
        """
        if move_node.bl_idname == "NodeReroute":
            move_location = move_node.location_absolute
        else:
            move_location = get_socket_location(move_socket)

        if origin_node.bl_idname == "NodeReroute":
            origin_location = origin_node.location_absolute
        else:
            origin_location = get_socket_location(origin_socket)
            origin_location += origin_offset
            # get_socket_location() value is not refreshed before
            # display update.

        location_diff = origin_location - move_location

        if origin_node.bl_idname == "NodeReroute":
            compare_diff = location_diff - origin_offset
        else:
            compare_diff = location_diff

        if (
            abs(compare_diff.x) < abs(compare_diff.y)
            and move_node.bl_idname == "NodeReroute"
            and origin_node.bl_idname == "NodeReroute"
        ):
            move_node.location_absolute.x += location_diff.x

            return mathutils.Vector((location_diff.x, 0.0))

        else:
            move_node.location_absolute.y += location_diff.y

            return mathutils.Vector((0.0, location_diff.y))

    @staticmethod
    def listup_connected_nodes(
        list_sockets: list[bpy.types.NodeSocket],
    ) -> list[
        tuple[bpy.types.NodeSocket, bpy.types.Node, bpy.types.NodeSocket]
    ]:
        """
        List up all connected nodes for the given sockets.

        Returns a list of tuples containing:
        (this_socket, that_node, that_socket)
        """
        connected_nodes = []

        for this_socket in list_sockets:
            if not this_socket.is_linked:
                continue

            if this_socket.links is None:
                continue

            for link in this_socket.links:
                if link.to_socket != this_socket:
                    that_socket = link.to_socket
                    that_node = link.to_node
                else:
                    that_socket = link.from_socket
                    that_node = link.from_node

                if that_node is None or that_socket is None:
                    continue

                connected_nodes.append((this_socket, that_node, that_socket))

        return connected_nodes


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Adjust connected nodes to create right-angled connections.
class NODE_OT_rightangled_rightangle_connection(ChangeNodePositionOperator):
    """Align selected connections relative to the active node."""

    bl_idname = "node.rightangled_rightangle_connection"
    bl_label = "Right-Angle Connection"

    def execute(
        self, context: bpy.types.Context
    ) -> set["rna_enums.OperatorReturnItems"]:

        active_node = getattr(context, "active_node", None)
        selected_nodes = getattr(context, "selected_nodes", [])

        if active_node is None or active_node.select is False:
            return {"CANCELLED"}

        node_tree = active_node.id_data
        if not isinstance(node_tree, bpy.types.NodeTree):
            raise RuntimeError("The active node has no node tree")

        selected_list = list(selected_nodes)
        selected_set = set(selected_list)
        selection = [(node, node.select) for node in node_tree.nodes]
        original_active = node_tree.nodes.active

        try:
            try:
                offsets, skipped_multi, omitted = self.plan_alignment(
                    node_tree, active_node, selected_list, selected_set
                )
            except (AlignmentConflict, AlignmentSearchLimit) as exc:
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}

            original_positions = {
                node: node.location.copy()
                for node, offset in offsets.items()
                if offset.length_squared > 0.0
            }
            try:
                for node, position in original_positions.items():
                    node.location = position + offsets[node]
            except Exception:
                for node, position in original_positions.items():
                    node.location = position
                raise
            if skipped_multi:
                self.report(
                    {"WARNING"},
                    "Multi-input connections were not aligned",
                )
            if omitted:
                details = ", ".join(omitted[:3])
                if len(omitted) > 3:
                    details += f" and {len(omitted) - 3} more"
                self.report(
                    {"WARNING"},
                    f"Could not align {len(omitted)} connection(s): {details}",
                )
        finally:
            for node, was_selected in selection:
                if node.select != was_selected:
                    node.select = was_selected
            if node_tree.nodes.active != original_active:
                node_tree.nodes.active = original_active

        return {"FINISHED"}

    def plan_alignment(
        self,
        node_tree: bpy.types.NodeTree,
        active_node: bpy.types.Node,
        selected_list: list[bpy.types.Node],
        selected_nodes: set[bpy.types.Node],
    ) -> tuple[dict[bpy.types.Node, mathutils.Vector], bool, list[str]]:
        """Calculate all movements without modifying the node tree."""
        owners: dict[bpy.types.Node, bpy.types.Node] = {}
        for node in node_tree.nodes:
            owner = node if node in selected_nodes else None
            parent = node.parent
            while parent is not None:
                if (
                    parent in selected_nodes
                    and parent.bl_idname == "NodeFrame"
                ):
                    owner = parent
                parent = parent.parent
            if owner is not None:
                owners[node] = owner

        units = list(dict.fromkeys(owners[node] for node in selected_list))
        links = []
        for link in node_tree.links:
            first, second = link.from_node, link.to_node
            source, target = link.from_socket, link.to_socket
            if (
                first is None
                or second is None
                or source is None
                or target is None
            ):
                raise RuntimeError("Node link has an incomplete endpoint")
            first_owner = owners.get(first)
            second_owner = owners.get(second)
            if (
                first_owner is not None
                and second_owner is not None
                and first_owner != second_owner
            ):
                links.append(
                    (first, second, source, target, first_owner, second_owner)
                )
        adjacency: dict[bpy.types.Node, list[bpy.types.Node]] = {
            node: [] for node in units
        }
        for _, _, _, _, first, second in links:
            adjacency[first].append(second)
            adjacency[second].append(first)
        active_unit = owners[active_node]
        visited = {active_unit}
        stack = [active_unit]
        while stack:
            node = stack.pop()
            for other in adjacency[node]:
                if other not in visited:
                    visited.add(other)
                    stack.append(other)

        nodes = [node for node in units if node in visited]
        indices = {node: index for index, node in enumerate(nodes)}
        reroutes = {
            indices[node] for node in nodes if node.bl_idname == "NodeReroute"
        }
        frames = {
            indices[node] for node in nodes if node.bl_idname == "NodeFrame"
        }
        edges: list[Edge] = []
        descriptions = []
        skipped_multi = False
        for (
            from_node,
            to_node,
            from_socket,
            to_socket,
            from_owner,
            to_owner,
        ) in links:
            if from_owner not in visited:
                continue
            if from_socket.is_multi_input or to_socket.is_multi_input:
                skipped_multi = True
                continue
            start = (
                from_node.location_absolute
                if from_node.bl_idname == "NodeReroute"
                else get_socket_location(from_socket)
            )
            end = (
                to_node.location_absolute
                if to_node.bl_idname == "NodeReroute"
                else get_socket_location(to_socket)
            )
            first = indices[from_owner]
            second = indices[to_owner]
            edges.append(
                (
                    first,
                    second,
                    (start.x, start.y),
                    (end.x, end.y),
                    from_node.bl_idname == "NodeReroute"
                    and to_node.bl_idname == "NodeReroute",
                )
            )
            descriptions.append(
                f"{from_node.name}.{from_socket.name} -> "
                f"{to_node.name}.{to_socket.name}"
            )

        budget = SearchBudget()
        try:
            movements = solve(
                len(nodes), indices[active_unit], reroutes, edges,
                frames=frames, budget=budget,
            )
            omitted: list[str] = []
        except AlignmentConflict:
            if not frames:
                raise
            accepted: list[Edge] = []
            omitted = []
            movements = [(0.0, 0.0)] * len(nodes)

            def initial_gap(index: int) -> float:
                _, _, start, end, both_reroutes = edges[index]
                dx = abs(start[0] - end[0])
                dy = abs(start[1] - end[1])
                return min(dx, dy) if both_reroutes else dy

            for index in sorted(range(len(edges)), key=initial_gap):
                candidate = [*accepted, edges[index]]
                try:
                    movements = solve(
                        len(nodes), indices[active_unit], reroutes, candidate,
                        frames=frames, budget=budget,
                    )
                except AlignmentConflict:
                    omitted.append(descriptions[index])
                else:
                    accepted = candidate

        offsets = {
            node: mathutils.Vector(movement)
            for node, movement in zip(nodes, movements, strict=True)
        }

        for unit in units:
            if unit in visited or unit.bl_idname == "NodeReroute":
                continue
            members = (
                [node for node in node_tree.nodes if owners.get(node) == unit]
                if unit.bl_idname == "NodeFrame"
                else [unit]
            )
            for node in members:
                if node.bl_idname in {"NodeFrame", "NodeReroute"}:
                    continue
                sockets = list(node.outputs) + list(node.inputs)
                for this_socket, other, _ in self.listup_connected_nodes(
                    sockets
                ):
                    if (
                        owners.get(other) != other
                        or other.bl_idname != "NodeReroute"
                    ):
                        continue
                    if this_socket.is_multi_input:
                        skipped_multi = True
                        continue
                    y = get_socket_location(this_socket).y
                    offsets[other] = mathutils.Vector(
                        (0.0, y - other.location_absolute.y)
                    )
        return offsets, skipped_multi, omitted


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Operator to horizontalize selected reroute nodes in the node editor.
class NODE_OT_rightangled_horizontalize_reroutes(ChangeNodePositionOperator):
    """
    Operator to horizontalize reroute nodes in the node editor.
    """

    bl_idname = "node.rightangled_horizontalize_reroutes"
    bl_label = "Horizontalize Reroutes"

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        """Poll method to check if the operator can be executed."""
        return len(getattr(context, "selected_nodes", [])) > 0

    def execute(
        self, context: bpy.types.Context
    ) -> set["rna_enums.OperatorReturnItems"]:

        self.horizontalize_reroutes(context)

        return {"FINISHED"}

    def horizontalize_reroutes(
        self,
        context: bpy.types.Context,
    ) -> None:

        selected_nodes = getattr(context, "selected_nodes", [])
        if selected_nodes is None or len(selected_nodes) == 0:
            return

        for this_node in selected_nodes:
            if this_node.bl_idname == "NodeReroute":
                continue

            sockets = list(this_node.outputs) + list(this_node.inputs)
            reroute_connections = []

            connected_nodes = self.listup_connected_nodes(sockets)

            for this_socket, that_node, that_socket in connected_nodes:
                connected = (this_socket, that_node, that_socket)

                if that_node.bl_idname == "NodeReroute":
                    reroute_connections.append(connected)

            for this_socket, that_node, that_socket in reroute_connections:
                # If this socket is a multi-input socket, skip adjusting
                # the position of that node
                if this_socket.is_multi_input:
                    continue

                self.set_node_position_socket_origin(
                    that_node,
                    that_socket,
                    this_node,
                    this_socket,
                )


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Sets the width of the selected nodes.
class NODE_OT_rightangled_set_node_width(BaseOperator):
    """Sets the width of the selected nodes."""

    bl_idname = "node.rightangled_set_node_width"
    bl_label = "Set Node Width"

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        """Poll method to check if the operator can be executed."""
        return len(getattr(context, "selected_nodes", [])) > 0

    def execute(
        self, context: bpy.types.Context
    ) -> set["rna_enums.OperatorReturnItems"]:
        """Set the width of the selected nodes."""
        preferences = self.get_preferences(context)
        if preferences is None:
            return {"CANCELLED"}
        node_width = preferences.width

        if context.selected_nodes is None:
            return {"FINISHED"}

        for node in context.selected_nodes:
            nodetype = node.bl_idname
            if nodetype == "NodeReroute" or nodetype == "NodeFrame":
                continue

            node.width = node_width

        return {"FINISHED"}


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Operator for aligning selected nodes relative to the active node
class AlignNodePositionOperator(BaseOperator):
    """Aligns selected nodes relative to the active node."""

    bl_idname = "node.rightangled_align_operator"
    bl_label = "Align Nodes"

    def align_node(
        self, node: bpy.types.Node, target_node: bpy.types.Node
    ) -> None:

        delta_location = target_node.location_absolute.copy()
        delta_location -= node.location_absolute

        node.location += delta_location

    def separate_framenodes(
        self,
        list_nodes: list[bpy.types.Node],
    ) -> tuple[list[bpy.types.Node], list[bpy.types.Node]]:
        """Separates frame nodes."""

        def get_ancestor_frames(node: bpy.types.Node) -> list[bpy.types.Node]:
            """Returns a list of ancestor frames of the node."""
            current = node
            ancestors = []
            while current.parent is not None:
                current = current.parent
                if current.bl_idname == "NodeFrame":
                    ancestors.append(current)
            return ancestors

        list_frame_nodes = []
        list_non_frame_nodes = []

        for node in list_nodes:
            ancestors = get_ancestor_frames(node)

            # Skip if node is inside any of the selected frames
            if any(ancestor in list_nodes for ancestor in ancestors):
                continue

            if node.bl_idname == "NodeFrame":
                list_frame_nodes.append(node)
            else:
                list_non_frame_nodes.append(node)

        return list_frame_nodes, list_non_frame_nodes

    def execute(
        self, context: bpy.types.Context
    ) -> set["rna_enums.OperatorReturnItems"]:
        """Align selected nodes to the left of the active node."""

        active_node = getattr(context, "active_node", None)
        selected_nodes = list(getattr(context, "selected_nodes", []))

        if active_node is None or len(selected_nodes) == 0:
            return {"CANCELLED"}

        frame_nodes, non_frame_nodes = self.separate_framenodes(selected_nodes)

        target_nodes = frame_nodes + non_frame_nodes

        for node in target_nodes:
            self.align_node(node, active_node)

        return {"FINISHED"}


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Align Selected Nodes to the Left
class NODE_OT_rightangled_align_left(AlignNodePositionOperator):
    """Aligns selected nodes to the left of the active node."""

    bl_idname = "node.rightangled_align_left"
    bl_label = "Align Left"

    def align_node(
        self, node: bpy.types.Node, target_node: bpy.types.Node
    ) -> None:

        delta_x = target_node.location_absolute.x - node.location_absolute.x
        delta_location = mathutils.Vector((delta_x, 0))

        node.location += delta_location


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Align Selected Nodes to the Horizontal Center of the Active Node
class NODE_OT_rightangled_align_center(AlignNodePositionOperator):
    """
    Aligns selected nodes to the horizontal center of
    the active node.
    """

    bl_idname = "node.rightangled_align_center"
    bl_label = "Align Center"

    def align_node(
        self, node: bpy.types.Node, target_node: bpy.types.Node
    ) -> None:

        delta_x = (
            target_node.location_absolute.x
            + get_node_width(target_node) / 2.0
            - (node.location_absolute.x + get_node_width(node) / 2.0)
        )
        delta_location = mathutils.Vector((delta_x, 0))

        node.location += delta_location


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Align Selected Nodes to the Right of the Active Node
class NODE_OT_rightangled_align_right(AlignNodePositionOperator):
    """Aligns selected nodes to the right of the active node."""

    bl_idname = "node.rightangled_align_right"
    bl_label = "Align Right"

    def align_node(
        self, node: bpy.types.Node, target_node: bpy.types.Node
    ) -> None:

        delta_x = (
            target_node.location_absolute.x
            + get_node_width(target_node)
            - (node.location_absolute.x + get_node_width(node))
        )
        delta_location = mathutils.Vector((delta_x, 0))

        node.location += delta_location


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Align Selected Nodes to the Top of the Active Node
class NODE_OT_rightangled_align_top(AlignNodePositionOperator):
    """Aligns selected nodes to the top of the active node."""

    bl_idname = "node.rightangled_align_top"
    bl_label = "Align Top"

    def align_node(
        self, node: bpy.types.Node, target_node: bpy.types.Node
    ) -> None:

        delta_y = target_node.location_absolute.y - node.location_absolute.y
        delta_location = mathutils.Vector((0, delta_y))

        node.location += delta_location


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Align Selected Nodes to the Bottom of the Active Node
class NODE_OT_rightangled_align_bottom(AlignNodePositionOperator):
    """Aligns selected nodes to the bottom of the active node."""

    bl_idname = "node.rightangled_align_bottom"
    bl_label = "Align Bottom"

    def align_node(
        self, node: bpy.types.Node, target_node: bpy.types.Node
    ) -> None:

        delta_y = (
            target_node.location_absolute.y
            - get_node_height(target_node)
            - (node.location_absolute.y - get_node_height(node))
        )
        delta_location = mathutils.Vector((0, delta_y))

        node.location += delta_location


def _space_selected_nodes(
    operator: AlignNodePositionOperator,
    context: bpy.types.Context,
    *,
    horizontal: bool,
) -> set["rna_enums.OperatorReturnItems"]:
    if context.active_node is None or context.selected_nodes is None:
        return {"CANCELLED"}

    preferences = operator.get_preferences(context)
    if preferences is None:
        return {"CANCELLED"}
    space = preferences.space

    active_node = getattr(context, "active_node", None)
    selected_nodes = list(getattr(context, "selected_nodes", []))
    if active_node is None or len(selected_nodes) == 0:
        return {"CANCELLED"}

    frame_nodes, non_frame_nodes = operator.separate_framenodes(selected_nodes)
    # Node locations are the left edge in X and the top edge in Y.
    axis = 0 if horizontal else 1
    get_size = get_node_width if horizontal else get_node_height
    negative: dict[float, list[bpy.types.Node]] = {}
    positive: dict[float, list[bpy.types.Node]] = {}
    same = []
    center = round(active_node.location_absolute[axis], NDIGITS)
    for node in frame_nodes + non_frame_nodes:
        location = round(node.location_absolute[axis], NDIGITS)
        if location < center:
            negative.setdefault(location, []).append(node)
        elif location > center:
            positive.setdefault(location, []).append(node)
        else:
            same.append(node)

    base = (
        get_node_leftmost_x(active_node)
        if horizontal
        else get_node_top_y(active_node)
    )
    for node in same:
        node.location_absolute[axis] = base

    base = (
        get_node_leftmost_x(active_node)
        if horizontal
        else get_node_bottom_y(active_node)
    )
    for location in sorted(negative, reverse=True):
        outer_edge = base
        for node in negative[location]:
            size = get_size(node)
            after = base - space - (size if horizontal else 0)
            node.location[axis] += after - node.location_absolute[axis]
            edge = after if horizontal else after - size
            if edge < outer_edge:
                outer_edge = edge
        base = outer_edge

    # Moving a selected frame may also move the active node.
    base = (
        get_node_rightmost_x(active_node)
        if horizontal
        else get_node_top_y(active_node)
    )
    for location in sorted(positive):
        outer_edge = base if horizontal else base + space
        for node in positive[location]:
            size = get_size(node)
            after = base + space + (0 if horizontal else size)
            node.location[axis] += after - node.location_absolute[axis]
            edge = after + size if horizontal else after
            if edge > outer_edge:
                outer_edge = edge
        base = outer_edge

    return {"FINISHED"}


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Adjust the Spaces between Selected Nodes Horizontally
class NODE_OT_rightangled_space_horizontal(AlignNodePositionOperator):
    """Adjust the Spaces between selected nodes horizontally."""

    bl_idname = "node.rightangled_space_horizontal"
    bl_label = "Spaces Horizontally"

    def execute(
        self, context: bpy.types.Context
    ) -> set["rna_enums.OperatorReturnItems"]:
        return _space_selected_nodes(self, context, horizontal=True)


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Adjust the Spaces between Selected Nodes Vertically
class NODE_OT_rightangled_space_vertical(AlignNodePositionOperator):
    """Adjust the Spaces between Selected Nodes Vertically."""

    bl_idname = "node.rightangled_space_vertical"
    bl_label = "Spaces Vertically"

    def execute(
        self, context: bpy.types.Context
    ) -> set["rna_enums.OperatorReturnItems"]:
        return _space_selected_nodes(self, context, horizontal=False)
