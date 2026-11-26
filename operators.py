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

if TYPE_CHECKING:
    import bpy.stub_internal.rna_enums as rna_enums
    from .ui import RightAngledPreferences

NDIGITS: int = 0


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

        if (  # If both nodes are Reroute nodes, adjustable vertically
            abs(compare_diff.x) < abs(compare_diff.y)
            and move_node.bl_idname == "NodeReroute"
            and origin_node.bl_idname == "NodeReroute"
        ):
            move_node.location_absolute.x += location_diff.x

            return mathutils.Vector((location_diff.x, 0.0))

        else:  # adjust horizontally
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
        list_connected = []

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

                list_connected.append((this_socket, that_node, that_socket))

        return list_connected


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Recursively adjust the position of connected nodes to create
# right-angled connections
class NODE_OT_rightangled_rightangle_connection(ChangeNodePositionOperator):
    """
    Recursively adjust the position of connected nodes to create
    right-angled connections.
    """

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
        visited: set[bpy.types.Node] = set()
        selection = [(node, node.select) for node in node_tree.nodes]
        original_active = node_tree.nodes.active

        try:
            self.rightangle_connection(
                context, active_node, selected_set, visited
            )

            # Previously, only unvisited nodes remained selected here.
            remaining = [node for node in selected_list if node not in visited]
            if remaining:
                with context.temp_override(selected_nodes=remaining):
                    bpy.ops.node.rightangled_horizontalize_reroutes()
        finally:
            for node, was_selected in selection:
                if node.select != was_selected:
                    node.select = was_selected
            if node_tree.nodes.active != original_active:
                node_tree.nodes.active = original_active

        return {"FINISHED"}

    def rightangle_connection(
        self,
        context: bpy.types.Context,
        this_node: bpy.types.Node,
        selected_nodes: set[bpy.types.Node],
        visited: set[bpy.types.Node],
        origin_offset: mathutils.Vector = mathutils.Vector((0.0, 0.0)),
    ) -> None:
        """
        Recursively adjust the position of connected nodes to create
        right-angled connections.
        """

        if this_node not in selected_nodes or this_node in visited:
            return

        visited.add(this_node)

        # Determine if this node is aligned vertically
        if (
            this_node.bl_idname == "NodeReroute"
            and round(origin_offset.y, NDIGITS) == 0.0
        ):
            is_aligned_vertical = False
        else:
            is_aligned_vertical = True

        list_sockets = list(this_node.outputs) + list(this_node.inputs)
        list_normal = []
        list_reroute = []

        list_connected = self.listup_connected_nodes(list_sockets)

        # Separate connected nodes into regular and reroute nodes
        for this_socket, that_node, that_socket in list_connected:
            connected = (this_socket, that_node, that_socket)

            if that_node.bl_idname == "NodeReroute":
                list_reroute.append(connected)
            else:
                list_normal.append(connected)

        # Giving priority to reroute nodes, regular nodes later.
        list_connected = list_reroute + list_normal

        # Iterate over all connected nodes
        for this_socket, that_node, that_socket in list_connected:
            if that_socket.is_multi_input:
                is_aligned_vertical = True

            # If not is_aligned, this_node should be "NodeReroute".
            # So, adjust the self position of this_node if that_node
            # is not "NodeReroute".
            if (
                not is_aligned_vertical
                and that_node.bl_idname != "NodeReroute"
            ):
                self.set_node_position_socket_origin(
                    this_node,
                    this_socket,
                    that_node,
                    that_socket,
                    origin_offset=mathutils.Vector((0.0, 0.0)),
                )
                is_aligned_vertical = True

            if that_node not in selected_nodes or that_node in visited:
                continue

            that_offset = mathutils.Vector((0.0, 0.0))

            # If this socket is a multi-input socket, skip adjusting
            # the position of that node
            if (
                not this_socket.is_multi_input
                and not that_socket.is_multi_input
            ):
                # Move that_node relative to this_socket
                that_offset = self.set_node_position_socket_origin(
                    that_node,
                    that_socket,
                    this_node,
                    this_socket,
                    origin_offset=origin_offset,
                )

            # Apply the right-angle connection recursively
            self.rightangle_connection(
                context,
                that_node,
                selected_nodes,
                visited,
                origin_offset=that_offset,
            )
        return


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

            list_sockets = list(this_node.outputs) + list(this_node.inputs)
            list_reroute = []

            list_connected = self.listup_connected_nodes(list_sockets)

            # Select reroute nodes only from the connected nodes
            for this_socket, that_node, that_socket in list_connected:
                connected = (this_socket, that_node, that_socket)

                if that_node.bl_idname == "NodeReroute":
                    list_reroute.append(connected)

            # Iterate over all connected reroute nodes
            for this_socket, that_node, that_socket in list_reroute:
                # If this socket is a multi-input socket, skip adjusting
                # the position of that node
                if this_socket.is_multi_input:
                    continue

                # Move that_node (Reroute node) relative to this_socket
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

        def get_ancestor_frammes(node: bpy.types.Node) -> list[bpy.types.Node]:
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
            ancestors = get_ancestor_frammes(node)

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


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Adjust the Spaces between Selected Nodes Horizontally
class NODE_OT_rightangled_space_horizontal(AlignNodePositionOperator):
    """Adjust the Spaces between selected nodes horizontally."""

    bl_idname = "node.rightangled_space_horizontal"
    bl_label = "Spaces Horizontally"

    def execute(
        self, context: bpy.types.Context
    ) -> set["rna_enums.OperatorReturnItems"]:
        if context.active_node is None or context.selected_nodes is None:
            return {"CANCELLED"}

        preferences = self.get_preferences(context)
        if preferences is None:
            return {"CANCELLED"}
        space = preferences.space

        active_node = getattr(context, "active_node", None)
        selected_nodes = list(getattr(context, "selected_nodes", []))

        if active_node is None or len(selected_nodes) == 0:
            return {"CANCELLED"}

        frame_nodes, non_frame_nodes = self.separate_framenodes(selected_nodes)
        target_nodes = frame_nodes + non_frame_nodes

        # Sort selected nodes based on their X location
        dict_nodes_left = {}
        dict_nodes_right = {}
        list_nodes_same = []
        x_center = round(active_node.location_absolute.x, NDIGITS)
        for node in target_nodes:
            x_location = round(node.location_absolute.x, NDIGITS)

            if x_location < x_center:
                list_nodes = dict_nodes_left.get(x_location)

                if list_nodes is None:
                    dict_nodes_left[x_location] = [node]
                else:
                    list_nodes.append(node)
            elif x_location > x_center:
                list_nodes = dict_nodes_right.get(x_location)

                if list_nodes is None:
                    dict_nodes_right[x_location] = [node]
                else:
                    list_nodes.append(node)
            else:
                list_nodes_same.append(node)

        # Calculate the Node's new X location with the specified
        # Space length (horizontally)
        base_x = get_node_leftmost_x(active_node)
        for node in list_nodes_same:
            node.location_absolute.x = base_x

        base_x = get_node_leftmost_x(active_node)
        for before_x in sorted(dict_nodes_left.keys(), reverse=True):
            leftmost_x = base_x

            for node in dict_nodes_left[before_x]:
                node_width = get_node_width(node)
                after_x = base_x - space - node_width
                delta_x = after_x - node.location_absolute.x
                node.location.x += delta_x

                if after_x < leftmost_x:
                    leftmost_x = after_x

            base_x = leftmost_x  # Update base_x

        base_x = get_node_rightmost_x(active_node)
        for before_x in sorted(dict_nodes_right.keys()):
            rightmost_x = base_x

            for node in dict_nodes_right[before_x]:
                node_width = get_node_width(node)
                after_x = base_x + space
                delta_x = after_x - node.location_absolute.x
                node.location.x += delta_x

                if after_x + node_width > rightmost_x:
                    rightmost_x = after_x + node_width

            base_x = rightmost_x  # Update base_x

        return {"FINISHED"}


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Adjust the Spaces between Selected Nodes Vertically
class NODE_OT_rightangled_space_vertical(AlignNodePositionOperator):
    """Adjust the Spaces between Selected Nodes Vertically."""

    bl_idname = "node.rightangled_space_vertical"
    bl_label = "Spaces Vertically"

    def execute(
        self, context: bpy.types.Context
    ) -> set["rna_enums.OperatorReturnItems"]:

        if context.active_node is None or context.selected_nodes is None:
            return {"CANCELLED"}

        preferences = self.get_preferences(context)
        if preferences is None:
            return {"CANCELLED"}
        space = preferences.space

        active_node = getattr(context, "active_node", None)
        selected_nodes = list(getattr(context, "selected_nodes", []))

        if active_node is None or len(selected_nodes) == 0:
            return {"CANCELLED"}

        frame_nodes, non_frame_nodes = self.separate_framenodes(selected_nodes)
        target_nodes = frame_nodes + non_frame_nodes

        # Sort selected nodes based on their Y location
        dict_nodes_top = {}
        dict_nodes_bottom = {}
        list_nodes_same = []
        y_center = round(active_node.location_absolute.y, NDIGITS)
        for node in target_nodes:
            y_location = round(node.location_absolute.y, NDIGITS)

            if y_location < y_center:
                list_nodes = dict_nodes_bottom.get(y_location)

                if list_nodes is None:
                    dict_nodes_bottom[y_location] = [node]
                else:
                    list_nodes.append(node)

            elif y_location > y_center:
                list_nodes = dict_nodes_top.get(y_location)

                if list_nodes is None:
                    dict_nodes_top[y_location] = [node]
                else:
                    list_nodes.append(node)

            else:
                list_nodes_same.append(node)

        # Calculate the Node's new Y location with the specified
        # Space length (vertically)
        base_y = get_node_top_y(active_node)
        for node in list_nodes_same:
            node.location_absolute.y = base_y

        base_y = get_node_bottom_y(active_node)
        for before_y in sorted(dict_nodes_bottom.keys(), reverse=True):
            bottom_y = base_y

            for node in dict_nodes_bottom[before_y]:
                node_height = get_node_height(node)
                after_y = base_y - space
                delta_y = after_y - node.location_absolute.y
                node.location.y += delta_y

                if after_y - node_height < bottom_y:
                    bottom_y = after_y - node_height

            base_y = bottom_y  # Update base_y

        base_y = get_node_top_y(active_node)
        for before_y in sorted(dict_nodes_top.keys()):
            top_y = base_y + space

            for node in dict_nodes_top[before_y]:
                node_height = get_node_height(node)
                after_y = base_y + space + node_height
                delta_y = after_y - node.location_absolute.y
                node.location.y += delta_y

                if after_y > top_y:
                    top_y = after_y

            base_y = top_y  # Update base_y

        return {"FINISHED"}
