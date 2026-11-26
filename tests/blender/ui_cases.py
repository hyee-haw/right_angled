import math
from unittest.mock import patch

import bpy

import right_angled as addon


MATERIAL_NAME = "Right-Angled UI Test"
SOCKET_MOVEMENTS = {"source": (45.0, -35.0), "target": (-55.0, 40.0)}


def setup_spacing_case(tree: bpy.types.NodeTree, case: str) -> bpy.types.Node:
    horizontal = case.startswith("horizontal")

    def add_node(
        name: str, kind: str, along: float, across: float, width: float = 140
    ) -> bpy.types.Node:
        node = tree.nodes.new(kind)
        node.name = name
        node.location = (along, across) if horizontal else (across, along)
        if kind != "NodeReroute":
            node.width = width
        return node

    active = add_node("active", "ShaderNodeValue", 0, 0)
    add_node("unselected", "ShaderNodeValue", 800, -800)
    if case.endswith("_groups"):
        add_node("same", "ShaderNodeValue", 0.2, 200)
        add_node("near_negative_small", "ShaderNodeValue", -300, -200, 100)
        add_node("near_negative_large", "ShaderNodeMath", -300.2, -400, 220)
        add_node("far_negative", "ShaderNodeValue", -600, -600)
        add_node("near_positive_small", "ShaderNodeValue", 300, 400, 100)
        add_node("near_positive_large", "ShaderNodeMath", 300.2, 600, 220)
        add_node("far_positive", "ShaderNodeValue", 600, 800)
    elif case.endswith("_reroutes"):
        add_node("near_negative", "NodeReroute", -300, -200)
        add_node("far_negative", "ShaderNodeValue", -600, -400)
        add_node("near_positive", "ShaderNodeValue", 300, 200)
        add_node("far_positive", "NodeReroute", 600, 400)
    elif case.endswith("_frames"):
        add_node("other", "ShaderNodeValue", -400, 300)
        frame = add_node("frame", "NodeFrame", 400, -300)
        inner = tree.nodes.new("NodeFrame")
        inner.name = "inner"
        inner.parent = frame
        inner.location = (30, -40)
        child = tree.nodes.new("ShaderNodeValue")
        child.name = "child"
        child.parent = inner
        child.location = (30, -40)
    elif case.endswith("_active_in_frame"):
        frame = add_node("frame", "NodeFrame", 0, 0)
        active.parent = frame
        active.location = (30, -40)
        add_node("other", "ShaderNodeValue", 700 if horizontal else -700, 300)
    else:
        raise ValueError(f"Unknown spacing test case: {case}")
    return active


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
        "right_angle_reroute_chain",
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
        if case == "right_angle_reroute_chain":
            second = tree.nodes.new("NodeReroute")
            second.name = "reroute_second"
            second.location = (20, -400)
            tree.links.new(reroute.outputs[0], second.inputs[0])
            tree.links.new(second.outputs[0], target.inputs[0])
        else:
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
        "horizontal_spacing_groups",
        "vertical_spacing_groups",
        "horizontal_spacing_reroutes",
        "vertical_spacing_reroutes",
        "horizontal_spacing_frames",
        "vertical_spacing_frames",
        "horizontal_spacing_active_in_frame",
        "vertical_spacing_active_in_frame",
    }:
        active = setup_spacing_case(tree, case)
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
    result: dict[str, object] = {"case": case}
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
        elif case == "right_angle_reroute_chain":
            selected = {node.name for node in nodes if node.select}
            assert selected == {
                "source", "reroute", "reroute_second", "target"
            }
            before = {
                node.name: node.location.copy() for node in nodes
            }
            status = bpy.ops.node.rightangled_rightangle_connection()
            assert status == {"FINISHED"}, status
            assert {node.name for node in nodes if node.select} == selected
            assert nodes.active == nodes["source"]
            assert nodes["source"].location == before["source"]
            assert nodes["unselected"].location == before["unselected"]
            assert nodes["reroute_second"].location != before["reroute_second"]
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
        elif case in {
            "horizontal_spacing_groups",
            "vertical_spacing_groups",
            "horizontal_spacing_reroutes",
            "vertical_spacing_reroutes",
            "horizontal_spacing_frames",
            "vertical_spacing_frames",
        }:
            snapshot = run_spacing_case(tree, preferences, case)
            if case.endswith("_frames"):
                result["spacing_snapshot"] = snapshot
        elif case in {
            "horizontal_spacing_active_in_frame",
            "vertical_spacing_active_in_frame",
        }:
            run_spacing_active_in_frame(tree, preferences, case)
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
    return result


def run_spacing_active_in_frame(
    tree: bpy.types.NodeTree, preferences, case: str
) -> None:
    nodes = tree.nodes
    active = nodes["active"]
    frame = nodes["frame"]
    other = nodes["other"]
    horizontal = case.startswith("horizontal")
    axis = 0 if horizontal else 1
    before = {node.name: node.location_absolute.copy() for node in nodes}
    active_local = active.location.copy()
    selected = {node.name for node in nodes if node.select}
    sizes = {
        node.name: node.dimensions[axis] / addon.ui_scale() for node in nodes
    }

    def check(actual: float, expected: float) -> None:
        assert math.isclose(actual, expected, abs_tol=0.01), (actual, expected)

    assert sizes["active"] > 0 and sizes["frame"] > 0
    if horizontal:
        assert before["frame"].x < before["active"].x < before["other"].x
    else:
        assert before["other"].y < before["active"].y < before["frame"].y
    preferences.space = 75
    operator = (
        bpy.ops.node.rightangled_space_horizontal
        if horizontal
        else bpy.ops.node.rightangled_space_vertical
    )
    assert operator() == {"FINISHED"}
    assert nodes.active == active
    assert {node.name for node in nodes if node.select} == selected
    assert (active.location - active_local).length < 0.01
    frame_delta = frame.location_absolute - before["frame"]
    active_delta = active.location_absolute - before["active"]
    assert abs(frame_delta[axis]) > 0.01
    assert (active_delta - frame_delta).length < 0.01
    assert (
        nodes["unselected"].location_absolute - before["unselected"]
    ).length < 0.01
    for node in nodes:
        check(node.location_absolute[1 - axis], before[node.name][1 - axis])
    if horizontal:
        check(
            frame.location_absolute.x + sizes["frame"],
            before["active"].x - 75,
        )
        check(
            other.location_absolute.x,
            active.location_absolute.x + sizes["active"] + 75,
        )
    else:
        check(
            other.location_absolute.y,
            before["active"].y - sizes["active"] - 75,
        )
        check(
            frame.location_absolute.y - sizes["frame"],
            before["active"].y + 75,
        )


def run_spacing_case(tree: bpy.types.NodeTree, preferences, case: str) -> dict:
    nodes = tree.nodes
    horizontal = case.startswith("horizontal")
    axis = 0 if horizontal else 1
    other_axis = 1 - axis
    before = {node.name: node.location_absolute.copy() for node in nodes}
    local_before = {node.name: node.location.copy() for node in nodes}
    selected = {node.name for node in nodes if node.select}
    active = nodes.active
    assert active is not None
    assert active == nodes["active"]
    sizes = {
        node.name: (
            0.0
            if node.bl_idname == "NodeReroute"
            else node.dimensions[axis] / addon.ui_scale()
        )
        for node in nodes
    }
    if case.endswith("_groups"):
        for first, second in (
            ("active", "same"),
            ("near_negative_small", "near_negative_large"),
            ("near_positive_small", "near_positive_large"),
        ):
            assert abs(before[first][axis] - before[second][axis]) > 0.1
            assert round(before[first][axis]) == round(before[second][axis])

    def position(name: str) -> float:
        return nodes[name].location_absolute[axis]

    def lower(name: str) -> float:
        return position(name) if horizontal else position(name) - sizes[name]

    def upper(name: str) -> float:
        return position(name) + sizes[name] if horizontal else position(name)

    def check(actual: float, expected: float) -> None:
        assert math.isclose(actual, expected, abs_tol=0.01), (actual, expected)

    preferences.space = 75
    operator = (
        bpy.ops.node.rightangled_space_horizontal
        if horizontal
        else bpy.ops.node.rightangled_space_vertical
    )
    status = operator()
    assert status == {"FINISHED"}, status
    assert nodes.active == active
    assert {node.name for node in nodes if node.select} == selected
    for node in nodes:
        check(
            node.location_absolute[other_axis], before[node.name][other_axis]
        )
    assert (nodes["active"].location_absolute - before["active"]).length < 0.01
    assert (
        nodes["unselected"].location_absolute - before["unselected"]
    ).length < 0.01

    if case.endswith("_groups"):
        check(position("same"), position("active"))
        for name in ("near_negative_small", "near_negative_large"):
            check(upper(name), lower("active") - 75)
        for name in ("near_positive_small", "near_positive_large"):
            check(lower(name), upper("active") + 75)
        check(
            upper("far_negative"),
            min(lower("near_negative_small"), lower("near_negative_large"))
            - 75,
        )
        check(
            lower("far_positive"),
            max(upper("near_positive_small"), upper("near_positive_large"))
            + 75,
        )
        assert not math.isclose(
            sizes["near_negative_small"], sizes["near_negative_large"],
            abs_tol=0.01,
        )
        assert not math.isclose(
            sizes["near_positive_small"], sizes["near_positive_large"],
            abs_tol=0.01,
        )
    elif case.endswith("_reroutes"):
        check(upper("near_negative"), lower("active") - 75)
        check(upper("far_negative"), lower("near_negative") - 75)
        check(lower("near_positive"), upper("active") + 75)
        check(lower("far_positive"), upper("near_positive") + 75)
    elif case.endswith("_frames"):
        assert before["other"][axis] < before["active"][axis]
        assert before["frame"][axis] > before["active"][axis]
        assert sizes["frame"] > 0
        check(upper("other"), lower("active") - 75)
        check(lower("frame"), upper("active") + 75)
        delta = nodes["frame"].location_absolute - before["frame"]
        assert abs(delta[axis]) > 0.01
        for name in ("inner", "child"):
            assert (nodes[name].location - local_before[name]).length < 0.01
            movement = nodes[name].location_absolute - before[name]
            assert (movement - delta).length < 0.01, (name, movement, delta)
    return {
        "positions": {
            node.name: node.location_absolute.copy() for node in nodes
        },
        "local_positions": {
            node.name: node.location.copy() for node in nodes
        },
        "selected": selected,
        "active": active.name,
    }


def check_spacing_redraw(snapshot: dict) -> None:
    _, _, _, tree = get_context()
    nodes = tree.nodes
    assert nodes.active is not None
    assert nodes.active.name == snapshot["active"]
    assert {node.name for node in nodes if node.select} == snapshot["selected"]
    changes = {
        node.name: {
            "absolute": tuple(
                node.location_absolute - snapshot["positions"][node.name]
            ),
            "local": tuple(
                node.location - snapshot["local_positions"][node.name]
            ),
        }
        for node in nodes
    }
    for name, change in changes.items():
        # Redraw can adjust frame bounds and child-local coordinates.
        absolute_tolerance = 2.0 if name in {"frame", "inner"} else 0.01
        local_tolerance = (
            2.0 if name in {"frame", "inner", "child"} else 0.01
        )
        assert math.hypot(*change["absolute"]) < absolute_tolerance, changes
        assert math.hypot(*change["local"]) < local_tolerance, changes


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


def reroute_chain_alignment() -> dict:
    _, _, _, tree = get_context()
    nodes = tree.nodes
    source_y = addon.get_socket_location(nodes["source"].outputs[0]).y
    target_y = addon.get_socket_location(nodes["target"].inputs[0]).y
    first = nodes["reroute"].location_absolute
    second = nodes["reroute_second"].location_absolute
    return {
        "aligned": math.isclose(source_y, first.y, abs_tol=2.0)
        and math.isclose(first.x, second.x, abs_tol=2.0)
        and math.isclose(target_y, second.y, abs_tol=2.0),
        "source_y": source_y,
        "first": (first.x, first.y),
        "second": (second.x, second.y),
        "target_y": target_y,
    }
