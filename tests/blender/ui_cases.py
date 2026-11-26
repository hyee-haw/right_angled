import math
from unittest.mock import patch

import bpy

import right_angled as addon


MATERIAL_NAME = "Right-Angled UI Test"
SOCKET_MOVEMENTS = {"source": (45.0, -35.0), "target": (-55.0, 40.0)}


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

    if case in {
        "right_angle",
        "socket_location",
        "right_angle_remaining",
        "right_angle_selection_stable",
        "right_angle_exception",
        "right_angle_postprocess_exception",
        "right_angle_undo",
    }:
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
        if case in {
            "right_angle_remaining",
            "right_angle_postprocess_exception",
        }:
            disconnected = tree.nodes.new("ShaderNodeValue")
            disconnected.name = "disconnected"
            disconnected.location = (-300, -450)
            extra_reroute = tree.nodes.new("NodeReroute")
            extra_reroute.name = "unselected_reroute"
            extra_reroute.location = (100, -600)
            tree.links.new(disconnected.outputs[0], extra_reroute.inputs[0])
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
        "missing_preferences",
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
        node.select = node.name not in {"unselected", "unselected_reroute"}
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
        elif case == "socket_location":
            initial = socket_geometry()
            for name, measurement in initial.items():
                assert measurement["valid"], (name, measurement)
            for name, (dx, dy) in SOCKET_MOVEMENTS.items():
                nodes[name].location.x += dx
                nodes[name].location.y += dy
            area.tag_redraw()
            return {"case": case, "initial": initial}
        elif case == "right_angle_remaining":
            selected = {node.name for node in nodes if node.select}
            reroute = nodes["unselected_reroute"]
            original_y = reroute.location_absolute.y
            expected_y = addon.get_socket_location(
                nodes["disconnected"].outputs[0]
            ).y
            operator = addon.NODE_OT_rightangled_horizontalize_reroutes
            original = operator.horizontalize_reroutes
            postprocess_selections = []

            def horizontalize(instance, context):
                postprocess_selections.append(
                    [node.name for node in context.selected_nodes]
                )
                assert {node.name for node in nodes if node.select} == selected
                return original(instance, context)

            with patch.object(
                operator, "horizontalize_reroutes", horizontalize
            ):
                status = bpy.ops.node.rightangled_rightangle_connection()
            assert status == {"FINISHED"}, status
            assert postprocess_selections == [["disconnected"]]
            assert {node.name for node in nodes if node.select} == selected
            assert nodes.active == nodes["source"]
            assert not reroute.select
            assert not math.isclose(original_y, reroute.location_absolute.y)
            assert math.isclose(
                reroute.location_absolute.y, expected_y, abs_tol=2.0
            )
        elif case == "right_angle_selection_stable":
            selected = {node.name for node in nodes if node.select}
            original = addon.operators.get_socket_location
            calls = []

            def read_socket(socket):
                calls.append(socket.name)
                assert {node.name for node in nodes if node.select} == selected
                assert nodes.active == nodes["source"]
                return original(socket)

            with patch.object(
                addon.operators, "get_socket_location", side_effect=read_socket
            ):
                status = bpy.ops.node.rightangled_rightangle_connection()
            assert status == {"FINISHED"}, status
            assert calls
            assert {node.name for node in nodes if node.select} == selected
            assert nodes.active == nodes["source"]
        elif case in {
            "right_angle_exception",
            "right_angle_postprocess_exception",
        }:
            selected = {node.name for node in nodes if node.select}
            active = nodes.active
            if case == "right_angle_exception":

                def fail_read(_):
                    nodes["unselected"].select = True
                    nodes.active = nodes["unselected"]
                    raise RuntimeError("Injected socket location failure")

                failure = patch.object(
                    addon.operators,
                    "get_socket_location",
                    side_effect=fail_read,
                )
                expected_error = "Injected socket location failure"
            else:
                failure = patch.object(
                    addon.NODE_OT_rightangled_horizontalize_reroutes,
                    "horizontalize_reroutes",
                    side_effect=RuntimeError("Injected postprocess failure"),
                )
                expected_error = "Injected postprocess failure"

            with failure:
                try:
                    bpy.ops.node.rightangled_rightangle_connection()
                except RuntimeError as exc:
                    assert expected_error in str(exc), str(exc)
                else:
                    raise AssertionError("Expected the operator to fail")
            assert {node.name for node in nodes if node.select} == selected
            assert nodes.active == active
        elif case == "right_angle_undo":
            positions = {node.name: node.location.copy() for node in nodes}
            selected = {node.name for node in nodes if node.select}
            assert nodes.active is not None
            active_name = nodes.active.name
            assert bpy.ops.ed.undo_push(message="Before right angle") == {
                "FINISHED"
            }
            assert bpy.ops.node.rightangled_rightangle_connection() == {
                "FINISHED"
            }
            assert nodes["target"].location != positions["target"]
            assert bpy.ops.ed.undo_push(message="After right angle") == {
                "FINISHED"
            }
            status = bpy.ops.ed.undo()
            assert status == {"FINISHED"}, status
            restored_tree = bpy.data.materials[MATERIAL_NAME].node_tree
            assert restored_tree is not None
            restored = restored_tree.nodes
            assert {node.name for node in restored if node.select} == selected
            assert restored.active is not None
            assert restored.active.name == active_name
            for name, position in positions.items():
                assert (restored[name].location - position).length < 0.01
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
        elif case == "missing_preferences":
            positions = {node.name: node.location.copy() for node in nodes}
            widths = {node.name: node.width for node in nodes}
            with patch.object(
                addon.operators, "get_addon_preferences", return_value=None
            ):
                for operator in (
                    bpy.ops.node.rightangled_set_node_width,
                    bpy.ops.node.rightangled_space_horizontal,
                    bpy.ops.node.rightangled_space_vertical,
                ):
                    try:
                        operator()
                    except RuntimeError as exc:
                        assert (
                            "Right-Angled preferences are unavailable"
                            in str(exc)
                        ), str(exc)
                    else:
                        raise AssertionError("Expected an operator error")
                    for node in nodes:
                        assert node.location == positions[node.name]
                        assert node.width == widths[node.name]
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


def socket_geometry() -> dict:
    _, _, _, tree = get_context()
    measurements = {}
    for name in SOCKET_MOVEMENTS:
        node = tree.nodes[name]
        socket = node.outputs[0] if name == "source" else node.inputs[0]
        position = addon.get_socket_location(socket)
        node_location = node.location_absolute
        dimensions = node.dimensions / addon.ui_scale()
        edge_x = node_location.x
        if name == "source":
            edge_x += dimensions.x
        bottom_y = node_location.y - dimensions.y
        valid = (
            math.isfinite(position.x)
            and math.isfinite(position.y)
            and math.isclose(position.x, edge_x, abs_tol=2.0)
            and bottom_y - 2.0 <= position.y <= node_location.y + 2.0
        )
        measurements[name] = {
            "position": (position.x, position.y),
            "edge_x": edge_x,
            "bottom_y": bottom_y,
            "top_y": node_location.y,
            "valid": valid,
        }
    return measurements


def socket_movement(initial: dict) -> dict:
    current = socket_geometry()
    movements = {}
    aligned = True
    for name, expected in SOCKET_MOVEMENTS.items():
        before = initial[name]["position"]
        after = current[name]["position"]
        delta = (after[0] - before[0], after[1] - before[1])
        movements[name] = {"expected": expected, "actual": delta}
        aligned = (
            aligned
            and current[name]["valid"]
            and math.isclose(delta[0], expected[0], abs_tol=2.0)
            and math.isclose(delta[1], expected[1], abs_tol=2.0)
        )
    return {"aligned": aligned, "geometry": current, "movements": movements}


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
