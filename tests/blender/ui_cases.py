import math

import bpy

import right_angled as addon


MATERIAL_NAME = "Right-Angled UI Test"


def setup(case: str) -> dict:
    if bpy.app.background:
        raise RuntimeError("UI tests require an interactive Blender session")

    window = bpy.context.window
    area = max(window.screen.areas, key=lambda item: item.width * item.height)
    area.type = "NODE_EDITOR"
    area.ui_type = "ShaderNodeTree"

    obj = bpy.data.objects.get("Cube")
    if obj is None:
        raise RuntimeError("Factory startup cube is missing")
    bpy.context.view_layer.objects.active = obj
    material = bpy.data.materials.get(MATERIAL_NAME)
    if material is None:
        material = bpy.data.materials.new(MATERIAL_NAME)
        obj.data.materials.clear()
        obj.data.materials.append(material)
    material.use_nodes = True
    tree = material.node_tree
    if tree is None:
        raise RuntimeError("Test material has no node tree")
    tree.nodes.clear()

    if case == "right_angle":
        source = tree.nodes.new("ShaderNodeValue")
        source.name = "source"
        source.location = (-300, 100)
        reroute = tree.nodes.new("NodeReroute")
        reroute.name = "reroute"
        reroute.location = (0, -100)
        target = tree.nodes.new("ShaderNodeMath")
        target.name = "target"
        target.location = (300, -200)
        tree.links.new(source.outputs[0], reroute.inputs[0])
        tree.links.new(reroute.outputs[0], target.inputs[0])
        unselected = tree.nodes.new("ShaderNodeMath")
        unselected.name = "unselected"
        unselected.location = (100, -350)
        tree.links.new(source.outputs[0], unselected.inputs[0])
        active = source
    elif case == "frame_alignment":
        active = tree.nodes.new("ShaderNodeValue")
        active.name = "active"
        active.location = (-300, 100)
        frame = tree.nodes.new("NodeFrame")
        frame.name = "frame"
        frame.location = (100, -100)
        child = tree.nodes.new("ShaderNodeValue")
        child.name = "child"
        child.parent = frame
        child.location = (30, -40)
    elif case in {
        "horizontal_spacing",
        "vertical_spacing",
        "width",
        "ui_resources",
    }:
        for name, location in (
            ("first", (-300, 300)),
            ("active", (0, 0)),
            ("last", (300, -300)),
        ):
            node = tree.nodes.new("ShaderNodeValue")
            node.name = name
            node.location = location
        active = tree.nodes["active"]
        if case == "width":
            reroute = tree.nodes.new("NodeReroute")
            reroute.name = "reroute"
            reroute.location = (150, 150)
    else:
        raise ValueError(f"Unknown UI test case: {case}")

    for node in tree.nodes:
        node.select = node.name != "unselected"
    tree.nodes.active = active

    region = next(region for region in area.regions if region.type == "WINDOW")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.node.view_all()
    area.tag_redraw()
    return {"case": case}


def get_context() -> tuple[
    bpy.types.Window, bpy.types.Area, bpy.types.Region, bpy.types.NodeTree
]:
    window = bpy.context.window
    area = next(
        area for area in window.screen.areas if area.type == "NODE_EDITOR"
    )
    region = next(region for region in area.regions if region.type == "WINDOW")
    tree = bpy.data.materials[MATERIAL_NAME].node_tree
    if tree is None:
        raise RuntimeError("Test material has no node tree")
    return window, area, region, tree


def ready() -> dict:
    _, area, _, tree = get_context()
    space = area.spaces.active
    if space is None:
        raise RuntimeError("Node Editor space is missing")
    return {
        "ready": space.edit_tree == tree
        and all(
            node.dimensions.x > 0 and node.dimensions.y > 0
            for node in tree.nodes
            if node.bl_idname not in {"NodeFrame", "NodeReroute"}
        )
    }


def run(case: str) -> dict:
    window, area, region, tree = get_context()
    nodes = tree.nodes
    preferences = bpy.context.preferences.addons["right_angled"].preferences
    with bpy.context.temp_override(window=window, area=area, region=region):
        if case == "right_angle":
            selected_nodes = bpy.context.selected_nodes
            assert selected_nodes is not None
            selected = {node.name for node in selected_nodes}
            assert selected == {"source", "reroute", "target"}, selected
            before = nodes["target"].location.copy()
            unselected_before = nodes["unselected"].location.copy()
            status = bpy.ops.node.rightangled_rightangle_connection()
            assert status == {"FINISHED"}, status
            selected_nodes = bpy.context.selected_nodes
            assert selected_nodes is not None
            assert {node.name for node in selected_nodes} == selected
            assert nodes.active == nodes["source"]
            assert nodes["target"].location != before
            assert nodes["unselected"].location == unselected_before
        elif case == "frame_alignment":
            child_location = nodes["child"].location.copy()
            status = bpy.ops.node.rightangled_align_left()
            assert status == {"FINISHED"}, status
            assert math.isclose(
                nodes["frame"].location_absolute.x,
                nodes["active"].location_absolute.x,
                abs_tol=0.01,
            )
            assert (nodes["child"].location - child_location).length < 0.01, (
                child_location, nodes["child"].location
            )
        elif case == "horizontal_spacing":
            preferences.space = 75
            status = bpy.ops.node.rightangled_space_horizontal()
            assert status == {"FINISHED"}, status
            first, active, last = (
                nodes["first"], nodes["active"], nodes["last"]
            )
            assert math.isclose(
                addon.get_node_leftmost_x(active)
                - addon.get_node_rightmost_x(first),
                75,
                abs_tol=0.01,
            )
            assert math.isclose(
                addon.get_node_leftmost_x(last)
                - addon.get_node_rightmost_x(active),
                75,
                abs_tol=0.01,
            )
        elif case == "vertical_spacing":
            preferences.space = 75
            status = bpy.ops.node.rightangled_space_vertical()
            assert status == {"FINISHED"}, status
            first, active, last = (
                nodes["first"], nodes["active"], nodes["last"]
            )
            assert math.isclose(
                addon.get_node_bottom_y(first) - addon.get_node_top_y(active),
                75,
                abs_tol=0.01,
            )
            assert math.isclose(
                addon.get_node_bottom_y(active) - addon.get_node_top_y(last),
                75,
                abs_tol=0.01,
            )
        elif case == "width":
            preferences.width = 200
            reroute_width = nodes["reroute"].width
            status = bpy.ops.node.rightangled_set_node_width()
            assert status == {"FINISHED"}, status
            assert all(
                math.isclose(node.width, 200, abs_tol=0.01)
                for node in nodes
                if node.bl_idname != "NodeReroute"
            )
            assert nodes["reroute"].width == reroute_width
        elif case == "ui_resources":
            icons = addon.ui.custom_icons
            assert icons is not None
            assert all(
                icons.get(name) is not None for name in addon.list_icon_files
            )
            assert any(
                item.idname == "wm.call_menu"
                and item.properties is not None
                and item.properties.name
                == addon.NODE_MT_rightangled_main_popup.bl_idname
                for _, item in addon.addon_keymaps
            )
            preferences.enable_sidebar = True
            assert addon.NODE_PT_rightangled_sidebar.poll(bpy.context)
            preferences.enable_sidebar = False
            assert not addon.NODE_PT_rightangled_sidebar.poll(bpy.context)
            preferences.enable_sidebar = True
            assert bpy.ops.node.rightangled_refresh_timer() == {"FINISHED"}
            assert addon.ui.is_refreshing
            assert bpy.app.timers.is_registered(
                addon.ui.force_redraw_node_editor_timer
            )
        else:
            raise ValueError(f"Unknown UI test case: {case}")
    area.tag_redraw()
    return {"case": case}


def right_angle_alignment() -> dict:
    _, _, _, tree = get_context()
    source = tree.nodes["source"]
    reroute = tree.nodes["reroute"]
    target = tree.nodes["target"]
    source_y = addon.get_socket_location(source.outputs[0]).y
    target_y = addon.get_socket_location(target.inputs[0]).y
    reroute_y = reroute.location_absolute.y
    return {
        "aligned": math.isclose(source_y, reroute_y, abs_tol=2.0)
        and math.isclose(target_y, reroute_y, abs_tol=2.0),
        "source_y": source_y,
        "reroute_y": reroute_y,
        "target_y": target_y,
    }
