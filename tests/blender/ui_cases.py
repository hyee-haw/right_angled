import math
from collections.abc import Callable
from typing import Literal, cast
from unittest.mock import patch

import bpy
import mathutils

import right_angled as addon
from right_angled import curve_to_line
from right_angled.link_intersection import crossed_links
from right_angled.operators import replace_link_source


MATERIAL_NAME = "Right-Angled UI Test"
GEOMETRY_NAME = "Right-Angled UI Geometry Test"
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
    area.ui_type = (
        "GeometryNodeTree" if case in {
            "curve_hit_multi_input", "curve_convert_multi",
            "right_angle_multi_input",
        }
        else "ShaderNodeTree"
    )

    obj = bpy.data.objects.get("Cube")
    if obj is None:
        raise RuntimeError("Factory startup cube is missing")
    bpy.context.view_layer.objects.active = obj
    if case in {
        "curve_hit_multi_input", "curve_convert_multi",
        "right_angle_multi_input",
    }:
        tree = bpy.data.node_groups.get(GEOMETRY_NAME)
        if tree is None:
            tree = bpy.data.node_groups.new(GEOMETRY_NAME, "GeometryNodeTree")
            assert tree is not None
            interface = tree.interface
            assert interface is not None
            new_socket = cast(Callable[..., object], interface.new_socket)
            new_socket(
                name="Geometry",
                in_out="OUTPUT",
                socket_type="NodeSocketGeometry",
            )
        modifier = obj.modifiers.get(GEOMETRY_NAME)
        if modifier is None:
            modifier = obj.modifiers.new(GEOMETRY_NAME, "NODES")
        modifier.node_group = tree
    else:
        material = bpy.data.materials.get(MATERIAL_NAME)
        if material is None:
            material = bpy.data.materials.new(MATERIAL_NAME)
            obj.data.materials.clear()
            obj.data.materials.append(material)
        material.use_nodes = True
        tree = material.node_tree
    if tree is None:
        raise RuntimeError("Test node tree is unavailable")
    tree.nodes.clear()

    if case in {
        "curve_hit_multi_input", "curve_convert_multi",
        "right_angle_multi_input",
    }:
        tree.nodes.new("NodeGroupOutput")
        target = tree.nodes.new("GeometryNodeJoinGeometry")
        target.name = "join"
        target.location = (300, -100)
        for index in range(3):
            source = tree.nodes.new("GeometryNodeMeshCube")
            source.name = f"source{index}"
            source.location = (-300, 100 - 200 * index)
            tree.links.new(source.outputs[0], target.inputs[0])
        active = target
    elif case in {
        "right_angle_group", "right_angle_group_active",
        "right_angle_group_active_frame", "right_angle_group_partial",
        "right_angle_group_inner", "right_angle_group_pair",
        "right_angle_group_reroute",
        "right_angle_group_undo",
    }:
        is_reroute = case == "right_angle_group_reroute"
        source = tree.nodes.new(
            "NodeReroute" if is_reroute else "ShaderNodeValue"
        )
        source.name = "source"
        source.location = (50, 100) if is_reroute else (-300, 100)
        frame = tree.nodes.new("NodeFrame")
        frame.name = "frame"
        frame.location = (100, -100)
        inner = tree.nodes.new("NodeFrame")
        inner.name = "inner"
        inner.parent = frame
        inner.location = (20, -40)
        inside = tree.nodes.new(
            "NodeReroute" if is_reroute else "ShaderNodeMath"
        )
        inside.name = "inside"
        inside.parent = inner
        inside.location = (30, -200)
        buddy = tree.nodes.new("ShaderNodeValue")
        buddy.name = "buddy"
        buddy.parent = frame
        buddy.location = (-100, -100)
        unselected = tree.nodes.new("ShaderNodeMath")
        unselected.name = "unselected"
        unselected.location = (600, -400)
        tree.links.new(source.outputs[0], inside.inputs[0])
        tree.links.new(inside.outputs[0], unselected.inputs[0])
        if case == "right_angle_group_partial":
            tree.links.new(source.outputs[0], inside.inputs[1])
        elif not is_reroute:
            tree.links.new(buddy.outputs[0], inside.inputs[1])
        if case == "right_angle_group_pair":
            source_frame = tree.nodes.new("NodeFrame")
            source_frame.name = "source_frame"
            source_frame.location = (-400, 200)
            source.parent = source_frame
            source.location = (100, -100)
            active = source_frame
        elif case == "right_angle_group_active":
            active = inside
        elif case == "right_angle_group_active_frame":
            active = frame
        else:
            active = source
    elif case == "right_angle_conflict":
        source = tree.nodes.new("ShaderNodeValue")
        source.name = "source"
        source.location = (-300, 100)
        active = tree.nodes.new("ShaderNodeMath")
        active.name = "active"
        active.location = (300, -100)
        tree.links.new(source.outputs[0], active.inputs[0])
        tree.links.new(source.outputs[0], active.inputs[1])
    elif case == "right_angle_branch_cycle":
        source = tree.nodes.new("ShaderNodeCombineXYZ")
        source.name = "source"
        source.location = (-600, -120)
        root = tree.nodes.new("NodeReroute")
        root.name = "root"
        root.location = (-350, -150)
        left = tree.nodes.new("NodeReroute")
        left.name = "left"
        left.location = (-350, -250)
        upper_left = tree.nodes.new("NodeReroute")
        upper_left.name = "upper_left"
        upper_left.location = (-350, 50)
        first = tree.nodes.new("NodeReroute")
        first.name = "first"
        first.location = (200, -250)
        second = tree.nodes.new("NodeReroute")
        second.name = "second"
        second.location = (200, -50)
        upper = tree.nodes.new("ShaderNodeSeparateXYZ")
        upper.name = "upper"
        upper.location = (0, 220)
        lower = tree.nodes.new("ShaderNodeSeparateXYZ")
        lower.name = "lower"
        lower.location = (0, -250)
        active = tree.nodes.new("ShaderNodeMath")
        active.name = "active"
        active.location = (400, 80)
        for from_node, to_node, input_index in (
            (source, root, 0),
            (upper_left, upper, 0),
            (left, lower, 0),
            (lower, first, 0),
            (upper, active, 0),
            (second, active, 1),
            (root, upper_left, 0),
            (root, left, 0),
            (first, second, 0),
        ):
            tree.links.new(from_node.outputs[0], to_node.inputs[input_index])
    elif case in {
        "curve_hit_detection", "curve_convert_single", "curve_convert_group",
    } or case.startswith("curve_modal_") or case == "curve_modifier_preview":
        source = tree.nodes.new("ShaderNodeValue")
        source.name = "source"
        source.location = (-300, 100)
        first = tree.nodes.new("ShaderNodeMath")
        first.name = "first"
        first.location = (300, -100)
        second = tree.nodes.new("ShaderNodeMath")
        second.name = "second"
        second.location = (300, -350)
        tree.links.new(source.outputs[0], first.inputs[0])
        if case in {"curve_hit_detection", "curve_convert_group"}:
            tree.links.new(source.outputs[0], second.inputs[0])
        active = source
    elif case == "curve_convert_chain":
        chain = []
        for name, location in (
            ("first", (0, 0)),
            ("second", (100, -100)),
            ("third", (100, -200)),
        ):
            node = tree.nodes.new("NodeReroute")
            node.name = name
            node.location = location
            chain.append(node)
        tree.links.new(chain[0].outputs[0], chain[1].inputs[0])
        tree.links.new(chain[1].outputs[0], chain[2].inputs[0])
        active = chain[0]
    elif case == "curve_convert_shared_reroute":
        source = tree.nodes.new("ShaderNodeValue")
        source.name = "source"
        source.location = (-300, 100)
        target = tree.nodes.new("ShaderNodeMath")
        target.name = "target"
        target.location = (300, -100)
        first = tree.nodes.new("NodeReroute")
        first.name = "first"
        first.location = (200, -250)
        second = tree.nodes.new("NodeReroute")
        second.name = "second"
        second.location = (200, -400)
        unselected = tree.nodes.new("ShaderNodeMath")
        unselected.name = "unselected"
        unselected.location = (500, -500)
        tree.links.new(source.outputs[0], target.inputs[0])
        tree.links.new(source.outputs[0], first.inputs[0])
        tree.links.new(first.outputs[0], second.inputs[0])
        tree.links.new(first.outputs[0], unselected.inputs[0])
        active = source
    elif case in {
        "right_angle",
        "right_angle_frame",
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
        if case == "right_angle_frame":
            frame = tree.nodes.new("NodeFrame")
            frame.name = "frame"
            frame.location = (-400, 200)
            source.parent = frame
            source.location = (100, -100)
            target.parent = frame
            target.location = (700, -400)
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
            selected_reroute = tree.nodes.new("NodeReroute")
            selected_reroute.name = "selected_reroute"
            selected_reroute.location = (200, -700)
            tree.links.new(
                disconnected.outputs[0], selected_reroute.inputs[0]
            )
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
    if case == "right_angle_frame":
        tree.nodes["frame"].select = False
    if case.startswith("right_angle_group"):
        tree.nodes["buddy"].select = False
        tree.nodes["inside"].select = case == "right_angle_group_active"
        if case == "right_angle_group_inner":
            tree.nodes["frame"].select = False
        if case == "right_angle_group_pair":
            tree.nodes["source"].select = False
    tree.nodes.active = active

    region = next(region for region in area.regions if region.type == "WINDOW")
    with bpy.context.temp_override(
        window=window, area=area, region=region
    ):
        if case not in {
            "curve_hit_multi_input", "curve_convert_multi",
            "right_angle_multi_input",
        }:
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
    if area.ui_type == "GeometryNodeTree":
        tree = bpy.data.node_groups[GEOMETRY_NAME]
    else:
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


def check_curve_hit_detection(
    region: bpy.types.Region, tree: bpy.types.NodeTree
) -> None:
    preferences = bpy.context.preferences.view
    smooth_view = preferences.smooth_view
    try:
        preferences.smooth_view = 0
        bpy.ops.node.view_all()
    finally:
        preferences.smooth_view = smooth_view
    theme = bpy.context.preferences.themes[0].node_editor
    old_curving = theme.noodle_curving
    scale = addon.ui_scale()
    paths: list[tuple[tuple[float, float], tuple[float, float]]] = [
        ((-50, 200), (-50, -600)),
        ((-250, -50), (400, -50)),
        ((-250, -250), (400, -250)),
        ((-600, 400), (-500, 300)),
    ]
    if tree.bl_idname == "GeometryNodeTree":
        position = addon.get_socket_location(tree.nodes["join"].inputs[0])
        for offset in (-5.0, 0.0, 5.0):
            paths.append(
                (
                    (position.x - 5, position.y + offset - 2),
                    (position.x - 5, position.y + offset + 2),
                )
            )
    try:
        for curving in (0, 5, 10):
            theme.noodle_curving = curving
            for path in paths:
                region_path = [
                    cast(
                        tuple[int, int],
                        region.view2d.view_to_region(
                            x * scale, y * scale, clip=False
                        ),
                    )
                    for x, y in path
                ]
                predicted = {
                    link.as_pointer()
                    for link in crossed_links(
                        bpy.context, region, tree, region_path
                    )
                }
                original_nodes = set(tree.nodes)
                original = {
                    link.as_pointer(): (link, link.from_socket)
                    for link in tree.links
                }
                add_reroute = cast(
                    Callable[..., set[str]], bpy.ops.node.add_reroute
                )
                status = add_reroute(
                    "EXEC_DEFAULT",
                    path=[
                        {"name": str(index), "time": float(index), "loc": loc}
                        for index, loc in enumerate(region_path)
                    ],
                )
                assert status == {"FINISHED"}, status
                actual = {
                    pointer
                    for pointer, (link, source) in original.items()
                    if link.from_socket != source
                }
                assert actual == predicted, (
                    curving, path, predicted, actual
                )
                if curving == 5 and path in paths[4:]:
                    assert len(actual) == 1, (path, actual)
                for pointer in actual:
                    link, source = original[pointer]
                    assert source is not None
                    replace_link_source(tree, link, source)
                for node in set(tree.nodes) - original_nodes:
                    tree.nodes.remove(node)
    finally:
        theme.noodle_curving = old_curving


def check_curve_conversion(case: str, tree: bpy.types.NodeTree) -> None:
    selected = {node: node.select for node in tree.nodes}
    active = tree.nodes.active
    before_nodes = set(tree.nodes)
    if case == "curve_convert_chain":
        assert curve_to_line.convert_links(tree, list(tree.links))
        assert tree.nodes["first"].location_absolute.x == 0
        assert tree.nodes["second"].location_absolute.x == 0
        assert tree.nodes["third"].location_absolute.x == 0
        assert set(tree.nodes) == before_nodes
    elif case == "curve_convert_shared_reroute":
        untouched = next(
            link for link in tree.links
            if link.to_node is not None and link.to_node.name == "unselected"
        )
        untouched_pointer = untouched.as_pointer()
        links = [link for link in tree.links if link != untouched]
        source_pos = addon.get_socket_location(tree.nodes["source"].outputs[0])
        target_pos = addon.get_socket_location(tree.nodes["target"].inputs[0])
        shared_x = min(
            (source_pos.x + target_pos.x) / 2,
            tree.nodes["first"].location_absolute.x,
        )
        assert curve_to_line.convert_links(tree, links)
        assert len(set(tree.nodes) - before_nodes) == 2
        assert abs(tree.nodes["first"].location_absolute.x - shared_x) < 0.01
        assert abs(tree.nodes["second"].location_absolute.x - shared_x) < 0.01
        assert untouched.as_pointer() == untouched_pointer
        assert untouched.from_node == tree.nodes["first"]
    elif case == "curve_convert_multi":
        target = tree.nodes["join"].inputs[0]
        links = target.links
        assert links is not None
        chosen = next(link for link in links if link.multi_input_sort_id == 1)
        chosen.is_muted = True
        other_links = [
            (link.as_pointer(), link.multi_input_sort_id)
            for link in links if link != chosen
        ]
        assert curve_to_line.convert_links(tree, [chosen])
        links = target.links
        assert links is not None
        replacement = next(
            link for link in links if link.multi_input_sort_id == 1
        )
        assert replacement.is_muted
        assert sorted(
            (link.as_pointer(), link.multi_input_sort_id)
            for link in links if link != replacement
        ) == sorted(other_links)
        assert len(set(tree.nodes) - before_nodes) == 2
    else:
        links = list(tree.links)
        endpoints = [
            curve_to_line._link_endpoints(link) for link in links
        ]
        if case == "curve_convert_single":
            with patch.object(
                curve_to_line,
                "_link_endpoints",
                return_value=(
                    mathutils.Vector((0, 0)),
                    mathutils.Vector((100, 0)),
                ),
            ):
                assert not curve_to_line.convert_links(tree, links)
            assert links[0].as_pointer() == next(iter(tree.links)).as_pointer()
            assert set(tree.nodes) == before_nodes
        else:
            with patch.object(
                curve_to_line,
                "_link_endpoints",
                return_value=(
                    mathutils.Vector((0, 0)),
                    mathutils.Vector((100, 0)),
                ),
            ):
                assert not curve_to_line.convert_links(tree, links)
            assert set(tree.nodes) == before_nodes
            original_new_link = curve_to_line._new_link
            calls = 0

            def failing_new_link(*args):
                nonlocal calls
                calls += 1
                if calls == 3:
                    raise RuntimeError("Injected link creation failure")
                return original_new_link(*args)

            original_pairs = {
                (link.from_socket, link.to_socket) for link in links
            }
            with patch.object(
                curve_to_line, "_new_link", side_effect=failing_new_link
            ):
                try:
                    curve_to_line.convert_links(tree, links)
                except RuntimeError as error:
                    assert str(error) == "Injected link creation failure"
                else:
                    raise AssertionError("Expected link creation failure")
            assert set(tree.nodes) == before_nodes
            assert {
                (link.from_socket, link.to_socket) for link in tree.links
            } == original_pairs
            links = list(tree.links)
        assert curve_to_line.convert_links(tree, links)
        new_nodes = set(tree.nodes) - before_nodes
        assert len(new_nodes) == len(links) + 1
        expected_x = min((start.x + end.x) / 2 for start, end in endpoints)
        source_links = tree.nodes["source"].outputs[0].links
        assert source_links is not None and len(source_links) == 1
        shared = source_links[0].to_node
        assert shared is not None
        assert abs(shared.location_absolute.x - expected_x) < 0.01
        for _, end in endpoints:
            assert any(
                abs(node.location_absolute.x - expected_x) < 0.01
                and abs(node.location_absolute.y - end.y) < 0.01
                for node in new_nodes
            )
        assert abs(shared.location_absolute.y - endpoints[0][0].y) < 0.01
    assert tree.nodes.active == active
    assert all(node.select == value for node, value in selected.items())


def prepare_curve_modal(
    case: str, region: bpy.types.Region, tree: bpy.types.NodeTree
) -> dict:
    preferences = bpy.context.preferences.view
    smooth_view = preferences.smooth_view
    try:
        preferences.smooth_view = 0
        bpy.ops.node.view_all()
    finally:
        preferences.smooth_view = smooth_view
    link = next(iter(tree.links))
    start, end = curve_to_line._link_endpoints(link)
    scale = addon.ui_scale()
    x = (start.x + end.x) / 2 * scale
    bounds = (max(start.y, end.y) + 60, min(start.y, end.y) - 60)
    path = []
    for y in bounds:
        point = cast(
            tuple[int, int],
            region.view2d.view_to_region(x, y * scale, clip=False),
        )
        local_x = min(max(point[0], 1), region.width - 2)
        local_y = min(max(point[1], 1), region.height - 2)
        path.append((local_x + region.x, local_y + region.y))
    assert all(
        region.x <= x < region.x + region.width
        and region.y <= y < region.y + region.height
        for x, y in path
    ), path
    local_path = [(x - region.x, y - region.y) for x, y in path]
    assert len(crossed_links(bpy.context, region, tree, local_path)) == 1, (
        path, local_path
    )
    if case == "curve_modal_miss":
        for x, y in (
            (10, 10), (region.width - 30, 10),
            (10, region.height - 30),
            (region.width - 30, region.height - 30),
        ):
            local_path = [(x, y), (x + 10, y + 10)]
            if not crossed_links(bpy.context, region, tree, local_path):
                path = [(x + region.x, y + region.y)
                        for x, y in local_path]
                break
        else:
            raise RuntimeError("Could not find a path away from links")
    if case != "curve_modal_direct":
        if case == "curve_modal_undo":
            assert bpy.ops.ed.undo_push(message="Before Curve to Lines") == {
                "FINISHED"
            }
        status = bpy.ops.node.rightangled_curve_to_line(
            "INVOKE_DEFAULT", case == "curve_modal_undo", wait_for_drag=True
        )
        assert status == {"RUNNING_MODAL"}, status
        assert curve_to_line.is_curve_mode_enabled(bpy.context.area)
        if case == "curve_modal_toggle":
            status = bpy.ops.node.rightangled_curve_to_line(
                "INVOKE_DEFAULT", wait_for_drag=True
            )
            assert status == {"CANCELLED"}, status
            assert not curve_to_line.is_curve_mode_enabled(bpy.context.area)
        elif case == "curve_modal_unregister":
            addon.ui.ensure_modifier_watchers()
            assert addon.ui.NODE_OT_rightangled_watch_modifiers.sessions
            addon.unregister()
            assert not curve_to_line.NODE_OT_rightangled_curve_to_line.sessions
            assert not addon.ui.NODE_OT_rightangled_watch_modifiers.sessions
            addon.register()
    snapshot = {
        "path": path,
        "node_count": len(tree.nodes),
        "selection": {node.name: node.select for node in tree.nodes},
        "active": tree.nodes.active.name if tree.nodes.active else None,
    }
    if case == "curve_modal_area":
        area = bpy.context.area
        assert area is not None
        addon.ui.ensure_modifier_watchers()
        snapshot["area_pointer"] = area.as_pointer()
        area.type = "VIEW_3D"
    return snapshot


def prepare_modifier_preview(tree: bpy.types.NodeTree) -> dict:
    window, area, region, _ = get_context()
    with bpy.context.temp_override(window=window, area=area, region=region):
        addon.ui.is_refreshed = True
        assert (
            addon.ui.force_redraw_node_editor_timer()
            == addon.ui.REFRESH_INTERVAL
        )
    watchers = addon.ui.NODE_OT_rightangled_watch_modifiers.sessions
    assert area.as_pointer() in watchers
    shortcut = next(
        item for _, item in addon.addon_keymaps
        if item.idname == "node.rightangled_curve_to_line"
    )
    return {
        "shortcut": shortcut,
        "node_count": len(tree.nodes),
        "selection": {node.name: node.select for node in tree.nodes},
    }


def step_modifier_preview(stage: int, snapshot: dict) -> bool:
    window, area, region, tree = get_context()
    shortcut = snapshot["shortcut"]
    x = region.x + region.width // 2
    y = region.y + region.height // 2
    if stage == 0:
        assert not addon.ui.curve_button_pressed(area)
        event = ("LEFT_CTRL", "PRESS", True, False, False)
    elif stage == 1:
        assert not addon.ui.curve_button_pressed(area)
        event = ("LEFT_SHIFT", "PRESS", True, True, False)
    elif stage == 2:
        assert not addon.ui.curve_button_pressed(area)
        event = ("LEFT_ALT", "PRESS", True, True, True)
    elif stage == 3:
        assert addon.ui.curve_button_pressed(area)
        with bpy.context.temp_override(
            window=window, area=area, region=region
        ):
            status = bpy.ops.node.rightangled_curve_to_line("INVOKE_DEFAULT")
        assert status == {"RUNNING_MODAL"}
        event = ("LEFT_ALT", "RELEASE", True, True, False)
    elif stage == 4:
        assert not addon.ui.curve_button_pressed(area)
        curve_to_line.cancel_curve_modes()
        with bpy.context.temp_override(
            window=window, area=area, region=region
        ):
            status = bpy.ops.node.rightangled_curve_to_line(
                "INVOKE_DEFAULT", wait_for_drag=True
            )
        assert status == {"RUNNING_MODAL"}
        assert addon.ui.curve_button_pressed(area)
        shortcut.shift = False
        shortcut.alt = False
        event = ("LEFT_SHIFT", "RELEASE", True, False, False)
    elif stage == 5:
        assert addon.ui.curve_button_pressed(area)
        curve_to_line.cancel_curve_modes()
        assert addon.ui.curve_button_pressed(area)
        shortcut.active = False
        return False
    elif stage == 6:
        assert not addon.ui.curve_button_pressed(area)
        shortcut.active = True
        shortcut.shift = True
        shortcut.alt = True
        event = ("LEFT_CTRL", "RELEASE", False, False, False)
    else:
        assert not addon.ui.curve_button_pressed(area)
        assert len(tree.nodes) == snapshot["node_count"]
        assert {
            name: tree.nodes[name].select for name in snapshot["selection"]
        } == snapshot["selection"]
        addon.ui.stop_modifier_watchers()
        assert not addon.ui.NODE_OT_rightangled_watch_modifiers.sessions
        return True
    event_type, value, ctrl, shift, alt = event
    window.event_simulate(
        type=event_type, value=value, x=x, y=y,
        ctrl=ctrl, shift=shift, alt=alt,
    )
    return False


def send_curve_mouse(
    case: str, phase: str, snapshot: dict
) -> None:
    window, area, region, _ = get_context()
    if case == "curve_modal_direct" and phase == "move":
        with bpy.context.temp_override(
            window=window, area=area, region=region
        ):
            status = bpy.ops.node.rightangled_curve_to_line("INVOKE_DEFAULT")
        assert status == {"RUNNING_MODAL"}, status
    start, end = snapshot["path"]
    point = end if phase in {"move", "release"} else start
    events: dict[
        str,
        tuple[
            Literal["MOUSEMOVE", "RIGHTMOUSE", "ESC"],
            Literal["NOTHING", "PRESS", "RELEASE"],
        ],
    ] = {
        "start": ("MOUSEMOVE", "NOTHING"),
        "press": ("RIGHTMOUSE", "PRESS"),
        "move": ("MOUSEMOVE", "NOTHING"),
        "release": ("RIGHTMOUSE", "RELEASE"),
    }
    event_type, value = events[phase]
    if case == "curve_modal_cancel" and phase == "press":
        event_type, value = "ESC", "PRESS"
    modifiers = case == "curve_modal_direct"
    window.event_simulate(
        type=event_type,
        value=value,
        x=point[0],
        y=point[1],
        shift=modifiers,
        ctrl=modifiers,
        alt=modifiers,
    )


def check_curve_modal(case: str, snapshot: dict) -> bool:
    window, area, region, tree = get_context()
    if curve_to_line.is_curve_mode_enabled(area):
        return False
    expected_new = 2 if case in {
        "curve_modal_button", "curve_modal_direct", "curve_modal_undo"
    } else 0
    assert len(tree.nodes) == snapshot["node_count"] + expected_new
    assert {
        name: tree.nodes[name].select for name in snapshot["selection"]
    } == snapshot["selection"]
    active = tree.nodes.active.name if tree.nodes.active else None
    assert active == snapshot["active"]
    if case == "curve_modal_undo":
        with bpy.context.temp_override(
            window=window, area=area, region=region
        ):
            assert bpy.ops.ed.undo() == {"FINISHED"}
        restored = bpy.data.materials[MATERIAL_NAME].node_tree
        assert restored is not None
        assert len(restored.nodes) == snapshot["node_count"]
        assert {
            name: restored.nodes[name].select
            for name in snapshot["selection"]
        } == snapshot["selection"]
    return True


def check_curve_area(snapshot: dict) -> bool:
    if curve_to_line.NODE_OT_rightangled_curve_to_line.sessions:
        return False
    if addon.ui.NODE_OT_rightangled_watch_modifiers.sessions:
        return False
    window = bpy.context.window
    area = next(
        item for item in window.screen.areas
        if item.as_pointer() == snapshot["area_pointer"]
    )
    tree = bpy.data.materials[MATERIAL_NAME].node_tree
    assert tree is not None
    assert len(tree.nodes) == snapshot["node_count"]
    area.type = "NODE_EDITOR"
    area.ui_type = "ShaderNodeTree"
    return True


def run(case: str) -> dict:
    window, area, region, tree = get_context()
    nodes = tree.nodes
    preferences = bpy.context.preferences.addons["right_angled"].preferences
    result: dict[str, object] = {"case": case}
    with bpy.context.temp_override(window=window, area=area, region=region):
        if case in {"curve_hit_detection", "curve_hit_multi_input"}:
            check_curve_hit_detection(region, tree)
        elif case.startswith("curve_convert_"):
            check_curve_conversion(case, tree)
        elif case.startswith("curve_modal_"):
            result["modal_snapshot"] = prepare_curve_modal(case, region, tree)
        elif case == "curve_modifier_preview":
            result["modal_snapshot"] = prepare_modifier_preview(tree)
        elif case in {"right_angle", "right_angle_frame"}:
            selected_nodes = bpy.context.selected_nodes
            assert selected_nodes is not None
            selected = {node.name for node in selected_nodes}
            expected = {"source", "reroute", "target"}
            assert selected == expected, selected
            initial_active = nodes["source"].location_absolute.copy()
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
            result["active_absolute"] = (initial_active.x, initial_active.y)
        elif case == "right_angle_group_undo":
            positions = {node.name: node.location.copy() for node in nodes}
            selected = {node.name for node in nodes if node.select}
            assert nodes.active is not None
            active_name = nodes.active.name
            assert bpy.ops.ed.undo_push(message="Before group alignment") == {
                "FINISHED"
            }
            assert bpy.ops.node.rightangled_rightangle_connection() == {
                "FINISHED"
            }
            assert bpy.ops.ed.undo_push(message="After group alignment") == {
                "FINISHED"
            }
            assert bpy.ops.ed.undo() == {"FINISHED"}
            restored_tree = bpy.data.materials[MATERIAL_NAME].node_tree
            assert restored_tree is not None
            restored = restored_tree.nodes
            assert {node.name for node in restored if node.select} == selected
            assert restored.active is not None
            assert restored.active.name == active_name
            for name, position in positions.items():
                assert (restored[name].location - position).length < 0.01
        elif case.startswith("right_angle_group"):
            result["frame_snapshot"] = run_frame_group(case, tree)
        elif case == "right_angle_multi_input":
            positions = {node.name: node.location.copy() for node in nodes}
            status = bpy.ops.node.rightangled_rightangle_connection()
            assert status == {"FINISHED"}, status
            assert nodes.active == nodes["join"]
            for node in nodes:
                assert node.location == positions[node.name]
        elif case == "right_angle_conflict":
            positions = {node.name: node.location.copy() for node in nodes}
            selected = {node.name for node in nodes if node.select}
            try:
                status = bpy.ops.node.rightangled_rightangle_connection()
            except RuntimeError as exc:
                assert "Cannot align" in str(exc), str(exc)
            else:
                assert status == {"CANCELLED"}, status
            assert {node.name for node in nodes if node.select} == selected
            assert nodes.active == nodes["active"]
            for node in nodes:
                assert node.location == positions[node.name]
        elif case == "right_angle_branch_cycle":
            assert len(tree.links) == 9, len(tree.links)
            before = nodes["active"].location.copy()
            selected = {node.name for node in nodes if node.select}
            status = bpy.ops.node.rightangled_rightangle_connection()
            assert status == {"FINISHED"}, status
            assert nodes["active"].location == before
            assert nodes.active == nodes["active"]
            assert {node.name for node in nodes if node.select} == selected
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
            selected_reroute = nodes["selected_reroute"]
            original_selected_y = selected_reroute.location_absolute.y
            expected_y = addon.get_socket_location(
                nodes["disconnected"].outputs[0]
            ).y
            status = bpy.ops.node.rightangled_rightangle_connection()
            assert status == {"FINISHED"}, status
            assert {node.name for node in nodes if node.select} == selected
            assert nodes.active == nodes["source"]
            assert not reroute.select
            assert math.isclose(original_y, reroute.location_absolute.y)
            assert not math.isclose(
                original_selected_y, selected_reroute.location_absolute.y
            )
            assert math.isclose(
                selected_reroute.location_absolute.y, expected_y, abs_tol=2.0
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
            positions = {node.name: node.location.copy() for node in nodes}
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
                original = addon.operators.get_socket_location

                def fail_postprocess(socket):
                    if socket.node == nodes["disconnected"]:
                        raise RuntimeError("Injected postprocess failure")
                    return original(socket)

                failure = patch.object(
                    addon.operators,
                    "get_socket_location",
                    side_effect=fail_postprocess,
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
            for node in nodes:
                assert node.location == positions[node.name]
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
            curve_shortcut = next(
                item for _, item in addon.addon_keymaps
                if item.idname == "node.rightangled_curve_to_line"
            )
            assert curve_shortcut.type == "RIGHTMOUSE"
            assert curve_shortcut.value == "PRESS"
            assert curve_shortcut.key_modifier == "NONE"
            assert (
                curve_shortcut.shift
                and curve_shortcut.ctrl
                and curve_shortcut.alt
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


def run_frame_group(case: str, tree: bpy.types.NodeTree) -> dict:
    nodes = tree.nodes
    active = nodes.active
    assert active is not None
    selected = {node.name for node in nodes if node.select}
    positions = {
        node.name: (node.location_absolute.x, node.location_absolute.y)
        for node in nodes
    }
    source = nodes["source"]
    inside = nodes["inside"]
    input_index = 0
    if case == "right_angle_group_partial":
        source_y = addon.get_socket_location(source.outputs[0]).y
        input_index = min(
            (0, 1),
            key=lambda index: abs(
                source_y - addon.get_socket_location(inside.inputs[index]).y
            ),
        )
    links = {link.as_pointer() for link in tree.links}
    status = bpy.ops.node.rightangled_rightangle_connection()
    assert status == {"FINISHED"}, status
    assert nodes.active == active
    assert {node.name for node in nodes if node.select} == selected
    assert {link.as_pointer() for link in tree.links} == links
    return {
        "positions": positions,
        "selected": selected,
        "active": active.name,
        "input_index": input_index,
    }


def check_frame_group(case: str, snapshot: dict) -> dict:
    _, _, _, tree = get_context()
    nodes = tree.nodes
    before = snapshot["positions"]
    errors = []

    def movement(name: str) -> mathutils.Vector:
        return nodes[name].location_absolute - mathutils.Vector(before[name])

    if {node.name for node in nodes if node.select} != snapshot["selected"]:
        errors.append("selection changed")
    if nodes.active is None or nodes.active.name != snapshot["active"]:
        errors.append("active node changed")
    if movement(snapshot["active"]).length > 2.0:
        errors.append("active node moved")
    if movement("unselected").length > 2.0:
        errors.append("unselected external node moved")
    inside_move = movement("inside")
    buddy_move = movement("buddy")
    if case == "right_angle_group_inner":
        if buddy_move.length > 2.0:
            errors.append("unselected sibling moved")
    elif (inside_move - buddy_move).length > 2.0:
        errors.append("frame children moved by different amounts")
    if case in {"right_angle_group_active", "right_angle_group_active_frame"}:
        if inside_move.length > 2.0:
            errors.append("active frame moved")
    elif inside_move.length < 2.0:
        errors.append("selected frame did not move")

    source = nodes["source"]
    inside = nodes["inside"]
    if case == "right_angle_group_reroute":
        if abs(source.location_absolute.x - inside.location_absolute.x) > 2.0:
            errors.append(
                f"reroute positions: {tuple(source.location_absolute[:])}, "
                f"{tuple(inside.location_absolute[:])}"
            )
        if abs(inside_move.x) < 2.0 or abs(inside_move.y) > 2.0:
            errors.append(f"frame movement: {tuple(inside_move[:])}")
    else:
        source_y = addon.get_socket_location(source.outputs[0]).y
        index = snapshot["input_index"]
        inside_y = addon.get_socket_location(inside.inputs[index]).y
        if abs(source_y - inside_y) > 3.0:
            errors.append("selected connection is not horizontal")
        if case == "right_angle_group_partial":
            other_y = addon.get_socket_location(inside.inputs[1 - index]).y
            if abs(source_y - other_y) <= 3.0:
                errors.append("conflicting connection unexpectedly aligned")
    return {"aligned": not errors, "errors": errors}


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


def right_angle_branch_alignment() -> dict:
    _, _, _, tree = get_context()
    errors = []
    for link in tree.links:
        start_node = link.from_node
        end_node = link.to_node
        start_socket = link.from_socket
        end_socket = link.to_socket
        assert start_node is not None and end_node is not None
        assert start_socket is not None and end_socket is not None
        start = (
            start_node.location_absolute
            if start_node.bl_idname == "NodeReroute"
            else addon.get_socket_location(start_socket)
        )
        end = (
            end_node.location_absolute
            if end_node.bl_idname == "NodeReroute"
            else addon.get_socket_location(end_socket)
        )
        dx, dy = abs(start.x - end.x), abs(start.y - end.y)
        reroutes = (
            start_node.bl_idname == "NodeReroute"
            and end_node.bl_idname == "NodeReroute"
        )
        if dy > 3.0 and (not reroutes or dx > 3.0):
            errors.append((start_node.name, end_node.name, dx, dy))
    return {"aligned": not errors, "errors": errors}


def check_active_absolute(expected: tuple[float, float]) -> None:
    _, _, _, tree = get_context()
    active = tree.nodes.active
    assert active is not None
    assert (active.location_absolute - mathutils.Vector(expected)).length < 2.0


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
