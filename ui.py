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
import bpy.utils.previews

from .operators import BaseOperator

if TYPE_CHECKING:
    import bpy.stub_internal.rna_enums as rna_enums

REFRESH_INTERVAL: float = 0.10
is_refreshing: bool = False
is_refreshed: bool = False
custom_icons: bpy.utils.previews.ImagePreviewCollection | None = None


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
                "node.rightangled_rightangle_connection",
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
                "node.rightangled_rightangle_connection",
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
# Setup for Display Refreshing in the Node Editor Sidebar Panel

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
