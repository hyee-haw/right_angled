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

import bpy
import mathutils

from .socket_location import read_socket_location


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
        return read_socket_location(socket) / ui_scale()

    except Exception as e:
        raise Exception("Get socket location error: " + str(e)) from e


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
