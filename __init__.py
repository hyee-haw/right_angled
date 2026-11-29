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

import os

import bpy
import bpy.utils.previews

from . import curve_to_line, ui
from .curve_to_line import NODE_OT_rightangled_curve_to_line
from .node_geometry import (
    get_dict_list_children as get_dict_list_children,
    get_node_bottom_y as get_node_bottom_y,
    get_node_height as get_node_height,
    get_node_leftmost_x as get_node_leftmost_x,
    get_node_rightmost_x as get_node_rightmost_x,
    get_node_top_y as get_node_top_y,
    get_node_width as get_node_width,
    get_socket_location as get_socket_location,
    ui_scale,
)
from .operators import (
    AlignNodePositionOperator as AlignNodePositionOperator,
    BaseOperator as BaseOperator,
    ChangeNodePositionOperator as ChangeNodePositionOperator,
    NODE_OT_rightangled_align_bottom,
    NODE_OT_rightangled_align_center,
    NODE_OT_rightangled_align_left,
    NODE_OT_rightangled_align_right,
    NODE_OT_rightangled_align_top,
    NODE_OT_rightangled_horizontalize_reroutes,
    NODE_OT_rightangled_rightangle_connection,
    NODE_OT_rightangled_set_node_width,
    NODE_OT_rightangled_space_horizontal,
    NODE_OT_rightangled_space_vertical,
)
from .ui import (
    NODE_MT_rightangled_align_menu,
    NODE_MT_rightangled_main_popup,
    NODE_MT_rightangled_space_menu,
    NODE_OT_rightangled_refresh_timer,
    NODE_OT_rightangled_show_active_info,
    NODE_OT_rightangled_watch_modifiers,
    NODE_PT_rightangled_sidebar,
    RightAngledPreferences,
    force_redraw_node_editor_timer,
)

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

# For icons
dir_addon: str = ""
dir_icons: str = ""
list_icon_files: list[str] = []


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
# Global Variables for Addon Paths and Icon Files

dir_addon = os.path.dirname(__file__)
dir_icons = os.path.join(dir_addon, "icons")

list_icon_files = [
    "rightangled",
    "curve_to_lines",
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
    NODE_OT_rightangled_rightangle_connection,
    NODE_OT_rightangled_horizontalize_reroutes,
    NODE_OT_rightangled_set_node_width,
    NODE_OT_rightangled_align_left,
    NODE_OT_rightangled_align_center,
    NODE_OT_rightangled_align_right,
    NODE_OT_rightangled_align_top,
    NODE_OT_rightangled_align_bottom,
    NODE_OT_rightangled_space_horizontal,
    NODE_OT_rightangled_space_vertical,
    NODE_OT_rightangled_curve_to_line,
    NODE_OT_rightangled_watch_modifiers,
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
    global list_icon_files

    ui.custom_icons = bpy.utils.previews.new()

    if ui.custom_icons is not None:
        for icon_name in list_icon_files:
            icon_path = os.path.join(dir_icons, icon_name + ".svg")
            ui.custom_icons.load(icon_name, icon_path, "IMAGE")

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
        curve_keymap_item = keymap.keymap_items.new(
            idname="node.rightangled_curve_to_line",
            type="RIGHTMOUSE",
            value="PRESS",
            shift=True,
            ctrl=True,
            alt=True,
        )
        addon_keymaps.append((keymap, curve_keymap_item))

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
    curve_to_line.cancel_curve_modes()
    ui.stop_modifier_watchers()

    # Stop the refresh process if it is still running
    ui.is_refreshed = True
    ui.is_refreshing = False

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
    if ui.custom_icons is not None:
        bpy.utils.previews.remove(ui.custom_icons)
        ui.custom_icons = None
