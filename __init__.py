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

import ctypes
import os
import platform
from typing import TYPE_CHECKING

import bpy
import bpy.utils.previews
import mathutils

if TYPE_CHECKING:
    import bpy.stub_internal.rna_enums as rna_enums

# Constants
REFRESH_INTERVAL: float = 0.10  # Panel Refresh interval in seconds
NDIGITS: int = 1  # Number of decimal digits for float values

# Global variables
addon_keymaps: list[tuple[bpy.types.KeyMap, bpy.types.KeyMapItem]] = []
classes: tuple[
    type[
        bpy.types.Operator
        | bpy.types.Panel
        | bpy.types.Menu
        | bpy.types.AddonPreferences
    ],
    ...,
] = ()

# For panel refresh
is_refreshing: bool = False
is_refreshed: bool = False

# For icons
dir_addon: str = ""
dir_icons: str = ""
list_icon_files: list[str] = []
custom_icons: bpy.utils.previews.ImagePreviewCollection | None = None


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Defines


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Similar to bpy.context.preferences.view.ui_scale, but this value is
# using the actual DPI used for scaling in the UI.
# Maybe, system.dpi = INT(72 * bpy.context.preferences.view.ui_scale)
def ui_scale() -> float:
    """Returns the UI scale factor based on the system DPI."""
    return bpy.context.preferences.system.dpi / 72.0


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Defines to get the Dimensions of a node in the Node Editor space,
# considering the UI scale.
# Width, Height, Leftmost-X, Rightmost-X, Top-Y, Bottom-Y


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
def get_node_width(node: bpy.types.Node | None) -> float:
    """Returns the width of a node."""
    if node is None:
        return 0.0

    if node.bl_idname == "NodeReroute":
        return 0.0

    return (node.dimensions / ui_scale()).x


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
def get_node_height(node: bpy.types.Node | None) -> float:
    """Returns the height of a node."""
    if node is None:
        return 0.0

    if node.bl_idname == "NodeReroute":
        return 0.0

    return (node.dimensions / ui_scale()).y


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
def get_node_leftmost_x(node: bpy.types.Node | None) -> float:
    """Returns the leftmost X coordinate of a node."""
    if node is None:
        return 0.0

    leftmost_x = node.location_absolute.x

    return leftmost_x


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
def get_node_rightmost_x(node: bpy.types.Node | None) -> float:
    """Returns the rightmost X coordinate of a node."""
    if node is None:
        return 0.0

    leftmost_x = node.location_absolute.x
    node_width = get_node_width(node)

    return leftmost_x + node_width


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
def get_node_top_y(node: bpy.types.Node | None) -> float:
    """Returns the top Y coordinate of a node."""
    if node is None:
        return 0.0

    top_y = node.location_absolute.y

    return top_y


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
def get_node_bottom_y(node: bpy.types.Node | None) -> float:
    """Returns the bottom Y coordinate of a node."""
    if node is None:
        return 0.0

    top_y = node.location_absolute.y
    node_height = get_node_height(node)

    return top_y - node_height


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Returns the location of a socket in the node editor space.
# This method referred to the add-on by W_Cloud "Node Align"
# https://extensions.blender.org/add-ons/node-align/
def get_socket_location(socket: bpy.types.NodeSocket) -> mathutils.Vector:
    """Returns the location of a socket in the node editor space."""

    try:
        # DNA_node_types.h - bNodeSocket - runtime
        runtime_offset = 520

        if bpy.app.version >= (5, 1, 0):
            runtime_offset = 456

        # BKE_node_runtime.hh - bNodeSocketRuntime - location
        location_offset = 16

        if bpy.app.version >= (5, 2, 0):
            location_offset = 32 - 8

        if platform.system() == "Windows":  # Offset on Windows
            location_offset += 8

        runtime_address = socket.as_pointer() + runtime_offset
        runtime_address = ctypes.c_void_p.from_address(runtime_address).value

        if runtime_address is None:
            raise Exception("Failed to get runtime address.")

        location_address = runtime_address + location_offset
        sequence = (ctypes.c_float * 2).from_address(location_address)
        location = mathutils.Vector((sequence[0], sequence[1]))

        return location / ui_scale()

    except Exception as e:
        raise Exception("Get socket location error: " + str(e))


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Defines to checks if a node is not to be touched
def is_node_not_to_touch(
    node: bpy.types.Node, active_node: bpy.types.Node
) -> bool:
    """Checks if a node must not be touched."""

    def is_descendant_of(
        descendant: bpy.types.Node, ancestor: bpy.types.Node
    ) -> bool:
        """
        Recursively checks if the node is a descendant of the ancestor.
        """
        if descendant == ancestor:
            return True
        elif descendant.parent is not None:
            return is_descendant_of(descendant.parent, ancestor)
        else:
            return False

    return (
        node == active_node
        or is_descendant_of(node, active_node)
        or node.bl_idname == "NodeFrame"
    )


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Defines to get the children list of frame nodes in a node tree
def get_dict_list_children(
    node_tree: bpy.types.NodeTree,
) -> dict[bpy.types.Node, list[bpy.types.Node]]:
    """Get a dictionary mapping each frame node to its child nodes."""

    # Iterate through all nodes in the node tree
    dict_children = {}
    for node in node_tree.nodes:
        if node.parent is None:
            continue

        if node.bl_idname == "NodeFrame":
            if node not in dict_children:
                dict_children[node] = []

        if node.parent.bl_idname == "NodeFrame":
            if node.parent not in dict_children:
                dict_children[node.parent] = []

            dict_children[node.parent].append(node)

    # Return the dictionary mapping frame nodes to their child nodes
    return dict_children


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
def move_framenode(
    framenode: bpy.types.Node,
    node_tree: bpy.types.NodeTree,
    delta_location: mathutils.Vector,
) -> None:

    if framenode.bl_idname != "NodeFrame":
        return

    dict_list_children = get_dict_list_children(node_tree)
    list_children = dict_list_children.get(framenode, [])

    for child in list_children:
        if child.bl_idname == "NodeFrame":
            move_framenode(child, node_tree, delta_location)

        child.location_absolute += delta_location

    framenode.location_absolute += delta_location


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Addon Preference


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Preferences for Right-Angled Node Connection
class RightAngledPreferences(bpy.types.AddonPreferences):
    """Preferences for Right-Angled Node Connection."""

    bl_idname = f"{(__package__ or '')}"

    space: bpy.props.FloatProperty(
        name="Space Length",
        description="Space length between nodes",
        default=22.0,
        min=10.0,
        max=240.0,
    )
    width: bpy.props.FloatProperty(
        name="Node Width",
        description="Width of each node",
        default=140.0,
        min=70.0,
        max=420.0,
    )
    enable_sidebar: bpy.props.BoolProperty(
        name="Enable Sidebar",
        description="Enable the sidebar for Right-Angled Node Connection.",
        default=True,
    )

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout

        layout.label(text="Size Settings:")
        row = layout.row()
        row.alignment = "LEFT"
        row.prop(self, "width")
        row.prop(self, "space")

        layout.label(text="Quick Access Settings:")

        window_manager = context.window_manager
        keyconfig = window_manager.keyconfigs.addon
        if keyconfig is None:
            return

        keymap = keyconfig.keymaps.get("Node Editor")
        if keymap is None:
            return

        popup_idname = NODE_MT_rightangled_main_popup.bl_idname
        for keymap_item in keymap.keymap_items:
            if keymap_item.idname != "wm.call_menu":
                continue
            if keymap_item.properties.name != popup_idname:
                continue

            row = layout.row()
            row.alignment = "LEFT"
            row.context_pointer_set("Keymap", keymap)
            row.prop(keymap_item, "active", text="Enable")
            row.prop(keymap_item, "map_type", text="")
            row.prop(keymap_item, "type", text="", full_event=True)

        layout.label(text="Sidebar Settings:")
        row = layout.row()
        row.alignment = "LEFT"
        row.prop(self, "enable_sidebar", text="Enable")


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Operators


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
    ) -> RightAngledPreferences:
        """Returns the preferences for this Addon."""

        return bpy.context.preferences.addons[__package__].preferences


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
class NODE_OT_rightangled_right_angle_connection(ChangeNodePositionOperator):
    """
    Recursively adjust the position of connected nodes to create
    right-angled connections.
    """

    bl_idname = "node.rightangled_right_angle_connection"
    bl_label = "Right-Angle Connection"

    def execute(
        self, context: bpy.types.Context
    ) -> set["rna_enums.OperatorReturnItems"]:

        active_node = getattr(context, "active_node", None)
        selected_nodes = getattr(context, "selected_nodes", [])

        list_selected_nodes = list(selected_nodes).copy()

        if active_node is None or active_node not in selected_nodes:
            return {"CANCELLED"}

        self.rightangle_connection(context, active_node)

        # Horizontalize selected reroute nodes after adjusting
        selected_nodes = getattr(context, "selected_nodes", [])
        if selected_nodes is not None and len(selected_nodes) > 0:
            bpy.ops.node.rightangled_horizontalize_reroutes()

        # rightangle_connection may deselect nodes, so we reselect them
        for node in list_selected_nodes:
            node.select = True

        return {"FINISHED"}

    def rightangle_connection(
        self,
        context: bpy.types.Context,
        this_node: bpy.types.Node,
        origin_offset: mathutils.Vector = mathutils.Vector((0.0, 0.0)),
    ) -> None:
        """
        Recursively adjust the position of connected nodes to create
        right-angled connections.
        """

        # Deselect this node to avoid infinite recursion
        if this_node.select is False:
            return

        this_node.select = False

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

            if not that_node.select:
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
        node_width = self.get_preferences(context).width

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

        space = self.get_preferences(context).space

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

        space = self.get_preferences(context).space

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


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Draw Information Panel for Active Node
class DrawInformation:
    """Class for drawing information about the active node."""

    @staticmethod
    def draw(context: bpy.types.Context, layout: bpy.types.UILayout) -> None:
        active_node = context.active_node

        # Panel Layout
        if active_node is not None:
            node_name = active_node.name

            layout.label(text=node_name, icon="NODE")
            layout.label(text="Location:")

            nodetype = active_node.bl_idname
            shrink = getattr(active_node, "shrink", False)

            is_not_active_width = nodetype == "NodeReroute" or (
                nodetype == "NodeFrame" and shrink is True
            )
            is_not_active_height = not (
                nodetype == "NodeFrame" and shrink is not True
            )

            column = layout.column(align=True)

            column.prop(active_node, "process_x", text="X")
            column.prop(active_node, "process_y", text="Y")

            layout.label(text="Dimensions:")

            column = layout.column()
            if is_not_active_width:
                column.active = False
            column.prop(active_node, "process_width", text="Width")

            column = layout.column()
            if is_not_active_height:
                column.active = False
            column.prop(active_node, "process_height", text="Height")

            column = layout.column()
            if nodetype != "NodeFrame":
                column.active = False
            column.prop(active_node, "process_shrink", text="Shrink")

            layout.separator()

        else:
            layout.label(text="No active node found.", icon="NODE")


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Displays information about the active node in a popup dialog
class NODE_OT_rightangled_show_active_info(BaseOperator):
    """Displays information about the active node."""

    bl_idname = "node.rightangled_show_active_info"
    bl_label = "Active Node Info"

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        """Poll method to check if the operator can be executed."""
        return not (
            getattr(context, "active_node", None) is None
            or len(getattr(context, "selected_nodes", [])) < 1
        )

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout

        if layout is None:
            return

        DrawInformation.draw(context, layout)

    def execute(
        self, context: bpy.types.Context
    ) -> set["rna_enums.OperatorReturnItems"]:
        # Display the popup with the active node information
        return context.window_manager.invoke_popup(self)


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Refreshes the active node information timer
class NODE_OT_rightangled_refresh_timer(BaseOperator):
    """Refreshes the active node information timer."""

    bl_idname = "node.rightangled_refresh_timer"
    bl_label = "Refresh Active Node Info"

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        """Poll method to check if the operator can be executed."""
        return True

    def execute(
        self, context: bpy.types.Context
    ) -> set["rna_enums.OperatorReturnItems"]:

        global is_refreshed
        global is_refreshing

        # Set the timer flags
        is_refreshed = True
        is_refreshing = True

        if bpy.app.timers.is_registered(force_redraw_node_editor_timer):
            bpy.app.timers.unregister(force_redraw_node_editor_timer)

        bpy.app.timers.register(
            force_redraw_node_editor_timer,
            first_interval=REFRESH_INTERVAL * 10,
            persistent=True,
        )

        return {"FINISHED"}


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Menu


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Align Submenu
class NODE_MT_rightangled_align_menu(bpy.types.Menu):
    """Align Submenu for Right-Angled Node Connection."""

    bl_label = "Align"
    bl_idname = "NODE_MT_rightangled_align_menu"

    def draw(self, context: bpy.types.Context | None) -> None:
        global custom_icons
        layout = self.layout

        if custom_icons is None or layout is None:
            return

        if custom_icons.get("align_top") is not None:
            layout.operator(
                "node.rightangled_align_top",
                text="Top",
                icon_value=custom_icons["align_top"].icon_id,
            )
        layout.separator()

        if custom_icons.get("align_left") is not None:
            layout.operator(
                "node.rightangled_align_left",
                text="Left",
                icon_value=custom_icons["align_left"].icon_id,
            )
        if custom_icons.get("align_center") is not None:
            layout.operator(
                "node.rightangled_align_center",
                text="Center",
                icon_value=custom_icons["align_center"].icon_id,
            )
        if custom_icons.get("align_right") is not None:
            layout.operator(
                "node.rightangled_align_right",
                text="Right",
                icon_value=custom_icons["align_right"].icon_id,
            )
        layout.separator()

        if custom_icons.get("align_bottom") is not None:
            layout.operator(
                "node.rightangled_align_bottom",
                text="Bottom",
                icon_value=custom_icons["align_bottom"].icon_id,
            )


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Adjust the Spaces Submenu
class NODE_MT_rightangled_space_menu(bpy.types.Menu):
    """Spaces Submenu for Right-Angled Node Connection."""

    bl_label = "Spaces"
    bl_idname = "NODE_MT_rightangled_space_menu"

    def draw(self, context: bpy.types.Context | None) -> None:
        global custom_icons
        layout = self.layout

        if custom_icons is None or layout is None:
            return

        if custom_icons.get("space_horizontal") is not None:
            layout.operator(
                "node.rightangled_space_horizontal",
                text="Horizontal",
                icon_value=custom_icons["space_horizontal"].icon_id,
            )
        if custom_icons.get("space_vertical") is not None:
            layout.operator(
                "node.rightangled_space_vertical",
                text="Vertical",
                icon_value=custom_icons["space_vertical"].icon_id,
            )


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Main Popup Menu for Right-Angled Node Connection
class NODE_MT_rightangled_main_popup(bpy.types.Menu):
    """Main Popup Menu for Right-Angled Node Connection."""

    bl_label = "Right-Angled Node Connection"
    bl_idname = "NODE_MT_rightangled_main_popup"

    def draw(self, context: bpy.types.Context | None) -> None:
        global custom_icons
        layout = self.layout

        if custom_icons is None or layout is None:
            return

        if custom_icons.get("information") is not None:
            layout.operator(
                "node.rightangled_show_active_info",
                text="Information (Active Node)",
                icon_value=custom_icons["information"].icon_id,
            )
        layout.separator()

        if custom_icons.get("rightangled") is not None:
            layout.operator(
                "node.rightangled_right_angle_connection",
                text="Right-Angle Connection",
                icon_value=custom_icons["rightangled"].icon_id,
            )
        if custom_icons.get("horizontalize") is not None:
            layout.operator(
                "node.rightangled_horizontalize_reroutes",
                text="Horizontalize Reroutes",
                icon_value=custom_icons["horizontalize"].icon_id,
            )
        if custom_icons.get("node_width") is not None:
            layout.operator(
                "node.rightangled_set_node_width",
                text="Width (Set Uniform Node Width)",
                icon_value=custom_icons["node_width"].icon_id,
            )
        layout.separator()

        layout.menu("NODE_MT_rightangled_align_menu", text="Align")
        layout.menu("NODE_MT_rightangled_space_menu", text="Spacing")


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Sidebar Panel


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Sidebar Panel for Right-Angled Node Connection
class NODE_PT_rightangled_sidebar(bpy.types.Panel):
    """Sidebar Panel for Right-Angled Node Connection."""

    bl_label = "Right-Angled Node Connection"
    bl_idname = "NODE_PT_rightangled_sidebar"
    bl_space_type = "NODE_EDITOR"
    bl_region_type = "UI"
    bl_category = "Right-Angled"

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        """Poll method to check if the panel can be displayed."""
        addon = context.preferences.addons[__package__]
        if addon is None:
            return False

        preferences = addon.preferences
        return preferences.enable_sidebar

    def draw(self, context: bpy.types.Context) -> None:
        global custom_icons

        if custom_icons is None:
            return

        addon = context.preferences.addons[__package__]
        if addon is None:
            return
        preferences = addon.preferences

        # Start the refresh process if it is not already refreshing
        global is_refreshed
        global is_refreshing

        is_refreshed = True

        if not is_refreshing:
            is_refreshing = True

            if bpy.app.timers.is_registered(force_redraw_node_editor_timer):
                bpy.app.timers.unregister(force_redraw_node_editor_timer)

            bpy.app.timers.register(
                force_redraw_node_editor_timer,
                first_interval=REFRESH_INTERVAL * 10,
                persistent=True,
            )

        # Panel Layout
        layout = self.layout
        if layout is None:
            return

        layout.label(text="Active Node Information:")

        active_node = context.active_node

        box = layout.box()
        DrawInformation.draw(context, box)

        if active_node is not None:
            box.operator(
                "node.rightangled_refresh_timer",
                text="Refresh Information",
                icon="FILE_REFRESH",
            )
            box.separator()

        layout.separator()

        if custom_icons.get("rightangled") is not None:
            layout.operator(
                "node.rightangled_right_angle_connection",
                text="Right-Angle Connection",
                icon_value=custom_icons["rightangled"].icon_id,
            )

        if custom_icons.get("horizontalize") is not None:
            layout.operator(
                "node.rightangled_horizontalize_reroutes",
                text="Horizontalize Reroutes",
                icon_value=custom_icons["horizontalize"].icon_id,
            )

        layout.separator()

        if custom_icons.get("node_width") is not None:
            layout.operator(
                "node.rightangled_set_node_width",
                text="Set Uniform Node Width",
                icon_value=custom_icons["node_width"].icon_id,
            )
        layout.prop(preferences, "width")

        layout.separator()

        layout.label(text="Align Selected Nodes:")

        if custom_icons.get("align_top") is not None:
            layout.operator(
                "node.rightangled_align_top",
                text="Top",
                icon_value=custom_icons["align_top"].icon_id,
            )
        row = layout.row()

        if custom_icons.get("align_left") is not None:
            row.operator(
                "node.rightangled_align_left",
                text="Left",
                icon_value=custom_icons["align_left"].icon_id,
            )
        if custom_icons.get("align_center") is not None:
            row.operator(
                "node.rightangled_align_center",
                text="Center",
                icon_value=custom_icons["align_center"].icon_id,
            )
        if custom_icons.get("align_right") is not None:
            row.operator(
                "node.rightangled_align_right",
                text="Right",
                icon_value=custom_icons["align_right"].icon_id,
            )

        if custom_icons.get("align_bottom") is not None:
            layout.operator(
                "node.rightangled_align_bottom",
                text="Bottom",
                icon_value=custom_icons["align_bottom"].icon_id,
            )
        layout.separator()

        layout.label(text="Set Consistent Spacing:")

        if custom_icons.get("space_horizontal") is not None:
            layout.operator(
                "node.rightangled_space_horizontal",
                text="Horizontal Space",
                icon_value=custom_icons["space_horizontal"].icon_id,
            )
        if custom_icons.get("space_vertical") is not None:
            layout.operator(
                "node.rightangled_space_vertical",
                text="Vertical Space",
                icon_value=custom_icons["space_vertical"].icon_id,
            )
        layout.prop(preferences, "space")

        window_manager = context.window_manager
        keyconfig = window_manager.keyconfigs.addon
        if keyconfig is None:
            return

        keymap = keyconfig.keymaps.get("Node Editor")
        if keymap is None:
            return

        popup_idname = NODE_MT_rightangled_main_popup.bl_idname
        for keymap_item in keymap.keymap_items:
            if keymap_item.idname != "wm.call_menu":
                continue
            if keymap_item.properties.name != popup_idname:
                continue
            if keymap_item.active is False:
                continue

            layout.separator()
            layout.label(text="Quick Access:")

            row = layout.row()
            row.context_pointer_set("Keymap", keymap)
            row.prop(keymap_item, "map_type", text="")
            row.prop(keymap_item, "type", text="", full_event=True)


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Handlers for the process_xxxx properties of a node


def get_node_process_x(self) -> float:
    """Get Handler for the process_x property of a node."""
    return self.location_absolute.x


def set_node_process_x(self, value: float) -> None:
    """Set Handler for the process_x property of a node."""
    diff_x = value - self.location_absolute.x
    self.location.x += diff_x


def get_node_process_y(self) -> float:
    """Get Handler for the process_y property of a node."""
    return self.location_absolute.y


def set_node_process_y(self, value: float) -> None:
    """Set Handler for the process_y property of a node."""
    diff_y = value - self.location_absolute.y
    self.location.y += diff_y


def get_node_process_width(self) -> float:
    """Get Handler for the process_width property of a node."""
    if self.bl_idname == "NodeReroute":
        return 0.0

    return self.width


def set_node_process_width(self, value: float) -> None:
    """Set Handler for the process_width property of a node."""
    if self.bl_idname != "NodeReroute":
        self.width = value


def get_node_process_height(self) -> float:
    """Get Handler for the process_height property of a node."""
    if self.bl_idname == "NodeReroute":
        return 0.0

    return (self.dimensions / ui_scale()).y


def set_node_process_height(self, value: float) -> None:
    """Set Handler for the process_height property of a node."""
    if self.bl_idname != "NodeReroute":
        self.height = value


def get_node_process_shrink(self) -> bool:
    """Get Handler for the process_shrink property of a node."""
    if self.bl_idname != "NodeFrame":
        return False

    return getattr(self, "shrink", False)


def set_node_process_shrink(self, value: bool) -> None:
    """Set Handler for the process_shrink property of a node."""
    if self.bl_idname == "NodeFrame":
        setattr(self, "shrink", value)


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Setup for Display Refreshing in the Node Editor Sidebar Panel

is_refreshed = False  # Indicate if the display has been refreshed


def force_redraw_node_editor_timer() -> float | None:
    """Force redraw of the Node Editor area."""
    global is_refreshed
    global is_refreshing

    if not is_refreshed:
        is_refreshing = False

        return None  # Stop the timer

    is_refreshed = False  # Reset the flag for the next refresh

    # Refresh all Node Editor areas to update the display
    # If Refreshed, the flag is_refreshed will be set to True
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "NODE_EDITOR":
                area.tag_redraw()

    return REFRESH_INTERVAL


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Global Variables for Addon Paths and Icon Files

dir_addon = os.path.dirname(__file__)
dir_icons = os.path.join(dir_addon, "icons")

list_icon_files = [
    "rightangled",
    "horizontalize",
    "node_width",
    "align_top",
    "align_left",
    "align_center",
    "align_right",
    "align_bottom",
    "space_horizontal",
    "space_vertical",
    "information",
]


# noqa: E501 ------2---------3---------4---------5---------6---------7-]------]8
# Register and Unregister Functions

classes = (
    RightAngledPreferences,
    NODE_OT_rightangled_right_angle_connection,
    NODE_OT_rightangled_horizontalize_reroutes,
    NODE_OT_rightangled_set_node_width,
    NODE_OT_rightangled_align_left,
    NODE_OT_rightangled_align_center,
    NODE_OT_rightangled_align_right,
    NODE_OT_rightangled_align_top,
    NODE_OT_rightangled_align_bottom,
    NODE_OT_rightangled_space_horizontal,
    NODE_OT_rightangled_space_vertical,
    NODE_OT_rightangled_show_active_info,
    NODE_OT_rightangled_refresh_timer,
    NODE_MT_rightangled_align_menu,
    NODE_MT_rightangled_space_menu,
    NODE_MT_rightangled_main_popup,
    NODE_PT_rightangled_sidebar,
)


def register() -> None:
    # Load custom icons data
    global dir_addon
    global dir_icons
    global custom_icons
    global list_icon_files

    custom_icons = bpy.utils.previews.new()

    if custom_icons is not None:
        for icon_name in list_icon_files:
            icon_path = os.path.join(dir_icons, icon_name + ".svg")
            custom_icons.load(icon_name, icon_path, "IMAGE")

    # Class registration
    for cls in classes:
        bpy.utils.register_class(cls)

    # Shortcut registration
    global addon_keymaps
    window_manager = bpy.context.window_manager
    keyconfig = window_manager.keyconfigs.addon
    if keyconfig:
        keymap = keyconfig.keymaps.new(
            name="Node Editor", space_type="NODE_EDITOR"
        )
        keymap_item = keymap.keymap_items.new(  # Shift + Ctrl + A
            idname="wm.call_menu", type="A", value="PRESS", shift=1, ctrl=1
        )
        popup_idname = NODE_MT_rightangled_main_popup.bl_idname
        keymap_item.properties.name = popup_idname
        addon_keymaps.append((keymap, keymap_item))

    # Extend the custom property to all node classes (bpy.types.Node)
    bpy.types.Node.process_x = bpy.props.FloatProperty(
        name="X location",
        description="X location of the node",
        precision=3,
        get=get_node_process_x,
        set=set_node_process_x,
    )
    bpy.types.Node.process_y = bpy.props.FloatProperty(
        name="Y location",
        description="Y location of the node",
        precision=3,
        get=get_node_process_y,
        set=set_node_process_y,
    )
    bpy.types.Node.process_width = bpy.props.FloatProperty(
        name="Node Width",
        description="Width of the node",
        precision=3,
        get=get_node_process_width,
        set=set_node_process_width,
    )
    bpy.types.Node.process_height = bpy.props.FloatProperty(
        name="Node Height",
        description="Height of the node",
        precision=3,
        get=get_node_process_height,
        set=set_node_process_height,
    )
    bpy.types.Node.process_shrink = bpy.props.BoolProperty(
        name="Shrink",
        description="Shrink the frame node",
        get=get_node_process_shrink,
        set=set_node_process_shrink,
    )


def unregister() -> None:
    # Stop the refresh process if it is still running
    global is_refreshed
    global is_refreshing
    is_refreshed = True
    is_refreshing = False

    # Unregister the timer if it is registered
    if bpy.app.timers.is_registered(force_redraw_node_editor_timer):
        bpy.app.timers.unregister(force_redraw_node_editor_timer)

    # Delete the custom node properties when unregistering
    if hasattr(bpy.types.Node, "process_shrink"):
        del bpy.types.Node.process_shrink
    if hasattr(bpy.types.Node, "process_height"):
        del bpy.types.Node.process_height
    if hasattr(bpy.types.Node, "process_width"):
        del bpy.types.Node.process_width
    if hasattr(bpy.types.Node, "process_y"):
        del bpy.types.Node.process_y
    if hasattr(bpy.types.Node, "process_x"):
        del bpy.types.Node.process_x

    # Delete the keymaps when unregistering
    global addon_keymaps
    for keymap, keymap_item in addon_keymaps:
        keymap.keymap_items.remove(keymap_item)

    addon_keymaps.clear()

    # Delete the classes when unregistering
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

    # Delete the custom icons when unregistering
    global custom_icons
    if custom_icons is not None:
        bpy.utils.previews.remove(custom_icons)
        custom_icons = None
