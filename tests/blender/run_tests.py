import argparse
import ctypes
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import Mock, call, patch

import bpy
import mathutils


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT.parent))

import right_angled as addon
from right_angled.operators import replace_link_source
from right_angled.right_angle_solver import (
    AlignmentConflict,
    AlignmentSearchLimit,
    solve,
)
from right_angled.socket_location import _socket_offsets


class PreferencesTests(unittest.TestCase):
    def make_context(self, preferences: object | None) -> Mock:
        context = Mock()
        if preferences is None:
            context.preferences.addons = {}
        else:
            entry = Mock()
            entry.preferences = preferences
            context.preferences.addons = {addon.__name__: entry}
        return context

    def test_modifier_preview_clears_on_focus_loss(self) -> None:
        watcher = Mock()
        watcher.held = False
        watcher.focused = True
        item = Mock(
            idname="node.rightangled_curve_to_line",
            active=True,
            type="RIGHTMOUSE",
            key_modifier="NONE",
            shift=True,
            ctrl=True,
            alt=True,
            oskey=False,
        )
        item.any = False
        keymaps = watcher.window_manager.keyconfigs.addon.keymaps
        keymap = keymaps.get.return_value
        keymap.keymap_items = [item]
        event = Mock(
            type="MOUSEMOVE", shift=True, ctrl=True, alt=True, oskey=False
        )
        update = addon.ui.NODE_OT_rightangled_watch_modifiers.update

        update(watcher, event)
        self.assertTrue(watcher.held)
        event.type = "WINDOW_DEACTIVATE"
        update(watcher, event)
        self.assertFalse(watcher.held)
        event.type = "TIMER"
        update(watcher, event)
        self.assertFalse(watcher.held)
        event.type = "MOUSEMOVE"
        update(watcher, event)
        self.assertTrue(watcher.held)

    def test_shortcut_rows_have_matching_alignment(self) -> None:
        preferences = Mock()
        size_row, quick_row, curve_row, sidebar_row = (
            Mock() for _ in range(4)
        )
        preferences.layout.row.side_effect = [
            size_row, quick_row, curve_row, sidebar_row
        ]
        popup = Mock(idname="wm.call_menu")
        popup.properties.name = addon.NODE_MT_rightangled_main_popup.bl_idname
        curve = Mock(idname="node.rightangled_curve_to_line")
        context = Mock()
        keymaps = context.window_manager.keyconfigs.addon.keymaps
        keymap = keymaps.get.return_value
        keymap.keymap_items = [popup, curve]

        addon.RightAngledPreferences.draw(preferences, context)

        quick_row.prop.assert_any_call(popup, "active", text="Enable")
        curve_row.prop.assert_any_call(curve, "active", text="Enable")
        self.assertEqual(quick_row.alignment, "LEFT")
        self.assertEqual(curve_row.alignment, quick_row.alignment)

    def test_operator_reads_the_supplied_context(self) -> None:
        preferences = Mock(spec=addon.RightAngledPreferences)
        context = self.make_context(preferences)
        operator = Mock(spec=addon.BaseOperator)
        operator.report = Mock()

        result = addon.BaseOperator.get_preferences(operator, context)

        self.assertIs(result, preferences)
        operator.report.assert_not_called()

    def test_missing_preferences_cancel_affected_operators(self) -> None:
        tree = bpy.data.node_groups.new("Preferences Test", "ShaderNodeTree")
        assert tree is not None
        self.addCleanup(bpy.data.node_groups.remove, tree)
        active = tree.nodes.new("ShaderNodeValue")
        other = tree.nodes.new("ShaderNodeValue")
        original_positions = [node.location.copy() for node in tree.nodes]
        original_widths = [node.width for node in tree.nodes]

        for preferences in (None, object()):
            context = self.make_context(preferences)
            context.active_node = active
            context.selected_nodes = [active, other]
            for operator_type in (
                addon.NODE_OT_rightangled_set_node_width,
                addon.NODE_OT_rightangled_space_horizontal,
                addon.NODE_OT_rightangled_space_vertical,
            ):
                with self.subTest(
                    preferences=preferences, operator=operator_type.__name__
                ):
                    operator = Mock(spec=operator_type)
                    operator.report = Mock()
                    operator.get_preferences.side_effect = (
                        lambda ctx: addon.BaseOperator.get_preferences(
                            operator, ctx
                        )
                    )

                    status = operator_type.execute(operator, context)

                    self.assertEqual(status, {"CANCELLED"})
                    operator.report.assert_called_once_with(
                        {"ERROR"}, "Right-Angled preferences are unavailable"
                    )
                    self.assertEqual(
                        [node.location for node in tree.nodes],
                        original_positions,
                    )
                    self.assertEqual(
                        [node.width for node in tree.nodes], original_widths
                    )

    def test_sidebar_context_and_missing_preferences(self) -> None:
        preferences = Mock(spec=addon.RightAngledPreferences)
        context = self.make_context(preferences)
        for enabled in (True, False):
            preferences.enable_sidebar = enabled
            self.assertEqual(
                addon.NODE_PT_rightangled_sidebar.poll(context), enabled
            )

        for invalid in (None, object()):
            with self.subTest(preferences=invalid):
                context = self.make_context(invalid)
                self.assertFalse(addon.NODE_PT_rightangled_sidebar.poll(context))
                panel = Mock(spec=addon.NODE_PT_rightangled_sidebar)
                with patch.object(addon.ui, "custom_icons", Mock()):
                    addon.NODE_PT_rightangled_sidebar.draw(panel, context)
                self.assertEqual(panel.mock_calls, [])


class SocketOffsetTests(unittest.TestCase):
    def test_ui_socket_movement_rejects_stale_or_invalid_values(self) -> None:
        path = REPOSITORY_ROOT / "tests" / "blender" / "ui_cases.py"
        cases = runpy.run_path(str(path))
        check = cases["socket_movement"]
        initial = {
            "source": {"position": (100.0, 100.0)},
            "target": {"position": (300.0, 300.0)},
        }
        current = {
            "source": {"position": (145.0, 65.0), "valid": True},
            "target": {"position": (245.0, 340.0), "valid": True},
        }
        with patch.dict(
            check.__globals__, {"socket_geometry": Mock(return_value=current)}
        ):
            self.assertTrue(check(initial)["aligned"])
            current["source"]["position"] = initial["source"]["position"]
            self.assertFalse(check(initial)["aligned"])
            current["source"]["position"] = (145.0, 65.0)
            current["target"]["valid"] = False
            self.assertFalse(check(initial)["aligned"])

    def test_existing_version_and_platform_boundaries(self) -> None:
        cases = (
            ((4, 1, 0), (520, 16, 24)),
            ((4, 2, 0), (520, 16, 24)),
            ((5, 0, 99), (520, 16, 24)),
            ((5, 1, 0), (456, 16, 24)),
            ((5, 1, 99), (456, 16, 24)),
            ((5, 2, 0), (456, 24, 32)),
            ((5, 3, 0), (456, 24, 32)),
            ((6, 0, 0), (456, 24, 32)),
        )
        for version, (runtime, other, windows) in cases:
            for system, location in (
                ("Windows", windows),
                ("Linux", other),
                ("Darwin", other),
                ("Other", other),
            ):
                with self.subTest(version=version, system=system):
                    self.assertEqual(
                        _socket_offsets(version, system), (runtime, location)
                    )

    def test_reads_runtime_location_and_applies_ui_scale(self) -> None:
        socket_memory = ctypes.create_string_buffer(32)
        runtime_memory = ctypes.create_string_buffer(32)
        runtime_pointer = ctypes.c_void_p.from_buffer(socket_memory, 8)
        runtime_pointer.value = ctypes.addressof(runtime_memory)
        location = (ctypes.c_float * 2).from_buffer(runtime_memory, 16)
        location[:] = (120.0, -40.0)
        socket = Mock(spec=bpy.types.NodeSocket)
        socket.as_pointer.return_value = ctypes.addressof(socket_memory)

        with (
            patch(
                "right_angled.socket_location._socket_offsets",
                return_value=(8, 16),
            ),
            patch("right_angled.node_geometry.ui_scale", return_value=2.0),
        ):
            result = addon.get_socket_location(socket)
            self.assertEqual((result.x, result.y), (60.0, -20.0))

            runtime_pointer.value = None
            with self.assertRaisesRegex(
                Exception, "Get socket location error: Failed to get"
            ):
                addon.get_socket_location(socket)

    def test_location_error_retains_original_cause(self) -> None:
        original_error = ValueError("Invalid address")
        socket = Mock(spec=bpy.types.NodeSocket)
        with patch(
            "right_angled.node_geometry.read_socket_location",
            side_effect=original_error,
        ):
            with self.assertRaisesRegex(
                Exception, "Get socket location error: Invalid address"
            ) as raised:
                addon.get_socket_location(socket)
        self.assertIs(type(raised.exception), Exception)
        self.assertIs(raised.exception.__cause__, original_error)


class NodeTreeTests(unittest.TestCase):
    node_tree: bpy.types.NodeTree

    def setUp(self) -> None:
        node_tree = bpy.data.node_groups.new(
            "Right-Angled Test", "ShaderNodeTree"
        )
        assert node_tree is not None
        self.node_tree = node_tree

    def tearDown(self) -> None:
        bpy.data.node_groups.remove(self.node_tree)

    def test_connected_nodes_are_found_from_each_endpoint(self) -> None:
        source = self.node_tree.nodes.new("ShaderNodeValue")
        target = self.node_tree.nodes.new("ShaderNodeMath")
        output_socket = source.outputs[0]
        input_socket = target.inputs[0]
        self.node_tree.links.new(output_socket, input_socket)

        from_output = addon.ChangeNodePositionOperator.listup_connected_nodes(
            [output_socket]
        )
        from_input = addon.ChangeNodePositionOperator.listup_connected_nodes(
            [input_socket]
        )

        self.assertEqual(
            from_output, [(output_socket, target, input_socket)]
        )
        self.assertEqual(
            from_input, [(input_socket, source, output_socket)]
        )

    def test_frame_children_include_nested_frames(self) -> None:
        outer_frame = self.node_tree.nodes.new("NodeFrame")
        inner_frame = self.node_tree.nodes.new("NodeFrame")
        inner_frame.parent = outer_frame
        child = self.node_tree.nodes.new("ShaderNodeValue")
        child.parent = inner_frame

        children = addon.get_dict_list_children(self.node_tree)

        self.assertEqual(children[outer_frame], [inner_frame])
        self.assertEqual(children[inner_frame], [child])

    def test_geometry_helpers_accept_none(self) -> None:
        for helper in (
            addon.get_node_width,
            addon.get_node_height,
            addon.get_node_leftmost_x,
            addon.get_node_rightmost_x,
            addon.get_node_top_y,
            addon.get_node_bottom_y,
        ):
            with self.subTest(helper=helper.__name__):
                self.assertEqual(helper(None), 0.0)

    def test_reroute_has_no_layout_dimensions(self) -> None:
        reroute = self.node_tree.nodes.new("NodeReroute")
        reroute.location = (123, -45)

        self.assertEqual(addon.get_node_width(reroute), 0.0)
        self.assertEqual(addon.get_node_height(reroute), 0.0)
        self.assertEqual(addon.get_node_leftmost_x(reroute), 123.0)
        self.assertEqual(addon.get_node_rightmost_x(reroute), 123.0)
        self.assertEqual(addon.get_node_top_y(reroute), -45.0)
        self.assertEqual(addon.get_node_bottom_y(reroute), -45.0)

    def test_alignment_and_spacing_cancel_without_nodes(self) -> None:
        node = self.node_tree.nodes.new("ShaderNodeValue")
        preferences = Mock(spec=addon.RightAngledPreferences)
        preferences.space = 75.0
        for operator_type in (
            addon.AlignNodePositionOperator,
            addon.NODE_OT_rightangled_space_horizontal,
            addon.NODE_OT_rightangled_space_vertical,
        ):
            for active, selected in ((None, [node]), (node, [])):
                with self.subTest(
                    operator=operator_type.__name__, active=active
                ):
                    context = Mock()
                    context.active_node = active
                    context.selected_nodes = selected
                    operator = Mock(spec=operator_type)
                    operator.get_preferences.return_value = preferences

                    status = operator_type.execute(operator, context)

                    self.assertEqual(status, {"CANCELLED"})
                    operator.separate_framenodes.assert_not_called()
                    operator.align_node.assert_not_called()
                    if active is None:
                        operator.get_preferences.assert_not_called()

        for operator_type in (
            addon.NODE_OT_rightangled_space_horizontal,
            addon.NODE_OT_rightangled_space_vertical,
        ):
            with self.subTest(operator=operator_type.__name__, selected=None):
                context = Mock()
                context.active_node = node
                context.selected_nodes = None
                operator = Mock(spec=operator_type)

                status = operator_type.execute(operator, context)

                self.assertEqual(status, {"CANCELLED"})
                operator.get_preferences.assert_not_called()
                operator.separate_framenodes.assert_not_called()

    def test_multi_input_traverses_without_adjusting_connected_nodes(
        self,
    ) -> None:
        tree = bpy.data.node_groups.new("Multi-input Test", "GeometryNodeTree")
        assert tree is not None
        self.addCleanup(bpy.data.node_groups.remove, tree)
        first = tree.nodes.new("GeometryNodeMeshCube")
        first.name = "first"
        second = tree.nodes.new("GeometryNodeMeshCube")
        second.name = "second"
        join = tree.nodes.new("GeometryNodeJoinGeometry")
        join.name = "join"
        for node in tree.nodes:
            node.select = True
        tree.links.new(first.outputs["Mesh"], join.inputs["Geometry"])
        tree.links.new(second.outputs["Mesh"], join.inputs["Geometry"])

        operator = addon.NODE_OT_rightangled_rightangle_connection
        harness = Mock(spec=operator)
        selected = {node for node in tree.nodes if node.select}
        offsets, skipped, omitted = operator.plan_alignment(
            harness, tree, first, list(tree.nodes), selected
        )

        self.assertTrue(skipped)
        self.assertFalse(omitted)
        self.assertEqual(set(offsets), selected)
        self.assertTrue(all(offset.length == 0 for offset in offsets.values()))
        self.assertEqual(
            {node for node in tree.nodes if node.select}, selected
        )

    def test_selected_frame_moves_unselected_children_together(self) -> None:
        source = self.node_tree.nodes.new("ShaderNodeValue")
        frame = self.node_tree.nodes.new("NodeFrame")
        child = self.node_tree.nodes.new("ShaderNodeMath")
        child.parent = frame
        self.node_tree.links.new(source.outputs[0], child.inputs[0])
        selected = {source, frame}
        operator = addon.NODE_OT_rightangled_rightangle_connection
        harness = Mock(spec=operator)
        harness.listup_connected_nodes.side_effect = (
            addon.ChangeNodePositionOperator.listup_connected_nodes
        )

        def socket_location(socket):
            y = 0.0 if socket.node == source else 20.0
            return mathutils.Vector((0.0, y))

        with patch(
            "right_angled.operators.get_socket_location",
            side_effect=socket_location,
        ):
            result = operator.plan_alignment(
                harness, self.node_tree, source, [source, frame], selected
            )
        offsets, skipped = result[:2]
        self.assertFalse(skipped)
        self.assertNotIn(child, offsets)
        self.assertEqual(offsets[frame], mathutils.Vector((0.0, -20.0)))

    def test_active_child_fixes_outer_selected_frame(self) -> None:
        outer = self.node_tree.nodes.new("NodeFrame")
        inner = self.node_tree.nodes.new("NodeFrame")
        inner.parent = outer
        child = self.node_tree.nodes.new("ShaderNodeValue")
        child.parent = inner
        target = self.node_tree.nodes.new("ShaderNodeMath")
        self.node_tree.links.new(child.outputs[0], target.inputs[0])
        selected = {outer, inner, child, target}
        operator = addon.NODE_OT_rightangled_rightangle_connection
        harness = Mock(spec=operator)
        harness.listup_connected_nodes.side_effect = (
            addon.ChangeNodePositionOperator.listup_connected_nodes
        )

        def socket_location(socket):
            y = 0.0 if socket.node == child else 20.0
            return mathutils.Vector((0.0, y))

        with patch(
            "right_angled.operators.get_socket_location",
            side_effect=socket_location,
        ):
            offsets, skipped, omitted = operator.plan_alignment(
                harness, self.node_tree, child, list(selected), selected
            )
        self.assertFalse(skipped)
        self.assertFalse(omitted)
        self.assertEqual(offsets[outer], mathutils.Vector((0.0, 0.0)))
        self.assertNotIn(inner, offsets)
        self.assertNotIn(child, offsets)
        self.assertEqual(offsets[target], mathutils.Vector((0.0, -20.0)))

    def test_frame_conflict_prefers_nearest_connection(self) -> None:
        source = self.node_tree.nodes.new("ShaderNodeValue")
        frame = self.node_tree.nodes.new("NodeFrame")
        child = self.node_tree.nodes.new("ShaderNodeMath")
        child.parent = frame
        self.node_tree.links.new(source.outputs[0], child.inputs[0])
        self.node_tree.links.new(source.outputs[0], child.inputs[1])
        selected = {source, frame}
        operator = addon.NODE_OT_rightangled_rightangle_connection
        harness = Mock(spec=operator)
        harness.listup_connected_nodes.side_effect = (
            addon.ChangeNodePositionOperator.listup_connected_nodes
        )

        def socket_location(socket):
            if socket.node == source:
                return mathutils.Vector((0.0, 0.0))
            y = 100.0 if socket == child.inputs[0] else 10.0
            return mathutils.Vector((0.0, y))

        with patch(
            "right_angled.operators.get_socket_location",
            side_effect=socket_location,
        ):
            offsets, skipped, omitted = operator.plan_alignment(
                harness, self.node_tree, source, [source, frame], selected
            )
        self.assertFalse(skipped)
        self.assertEqual(len(omitted), 1)
        self.assertEqual(offsets[frame], mathutils.Vector((0.0, -10.0)))

    def test_frame_can_move_horizontally_for_reroute_link(self) -> None:
        source = self.node_tree.nodes.new("NodeReroute")
        source.location = (0, 0)
        frame = self.node_tree.nodes.new("NodeFrame")
        child = self.node_tree.nodes.new("NodeReroute")
        child.parent = frame
        child.location = (10, 100)
        self.node_tree.links.new(source.outputs[0], child.inputs[0])
        selected = {source, frame}
        operator = addon.NODE_OT_rightangled_rightangle_connection
        harness = Mock(spec=operator)
        harness.listup_connected_nodes.side_effect = (
            addon.ChangeNodePositionOperator.listup_connected_nodes
        )
        offsets, skipped, omitted = operator.plan_alignment(
            harness, self.node_tree, source, [source, frame], selected
        )
        self.assertFalse(skipped)
        self.assertFalse(omitted)
        self.assertAlmostEqual(offsets[frame].x, -10.0)
        self.assertAlmostEqual(offsets[frame].y, 0.0)

    def test_unrelated_frame_does_not_enable_partial_alignment(self) -> None:
        source = self.node_tree.nodes.new("ShaderNodeValue")
        target = self.node_tree.nodes.new("ShaderNodeMath")
        frame = self.node_tree.nodes.new("NodeFrame")
        self.node_tree.links.new(source.outputs[0], target.inputs[0])
        self.node_tree.links.new(source.outputs[0], target.inputs[1])
        selected = {source, target, frame}
        operator = addon.NODE_OT_rightangled_rightangle_connection
        harness = Mock(spec=operator)
        harness.listup_connected_nodes.side_effect = (
            addon.ChangeNodePositionOperator.listup_connected_nodes
        )

        def socket_location(socket):
            y = 10.0 if socket == target.inputs[1] else 0.0
            return mathutils.Vector((0.0, y))

        with patch(
            "right_angled.operators.get_socket_location",
            side_effect=socket_location,
        ):
            with self.assertRaises(AlignmentConflict):
                operator.plan_alignment(
                    harness, self.node_tree, source, list(selected), selected
                )

    def test_connections_between_selected_frames_align_groups(self) -> None:
        first_frame = self.node_tree.nodes.new("NodeFrame")
        second_frame = self.node_tree.nodes.new("NodeFrame")
        source = self.node_tree.nodes.new("ShaderNodeValue")
        source.parent = first_frame
        target = self.node_tree.nodes.new("ShaderNodeMath")
        target.parent = second_frame
        self.node_tree.links.new(source.outputs[0], target.inputs[0])
        selected = {first_frame, second_frame}
        operator = addon.NODE_OT_rightangled_rightangle_connection
        harness = Mock(spec=operator)
        harness.listup_connected_nodes.side_effect = (
            addon.ChangeNodePositionOperator.listup_connected_nodes
        )

        def socket_location(socket):
            y = 0.0 if socket.node == source else 20.0
            return mathutils.Vector((0.0, y))

        with patch(
            "right_angled.operators.get_socket_location",
            side_effect=socket_location,
        ):
            offsets, skipped, omitted = operator.plan_alignment(
                harness,
                self.node_tree,
                first_frame,
                [first_frame, second_frame],
                selected,
            )
        self.assertFalse(skipped)
        self.assertFalse(omitted)
        self.assertEqual(offsets[first_frame], mathutils.Vector((0.0, 0.0)))
        self.assertEqual(offsets[second_frame], mathutils.Vector((0.0, -20.0)))
        self.assertNotIn(source, offsets)
        self.assertNotIn(target, offsets)

    def test_grouped_multi_input_is_skipped(self) -> None:
        tree = bpy.data.node_groups.new("Grouped Multi", "GeometryNodeTree")
        assert tree is not None
        self.addCleanup(bpy.data.node_groups.remove, tree)
        source = tree.nodes.new("GeometryNodeMeshCube")
        frame = tree.nodes.new("NodeFrame")
        child = tree.nodes.new("GeometryNodeJoinGeometry")
        child.parent = frame
        tree.links.new(source.outputs["Mesh"], child.inputs["Geometry"])
        operator = addon.NODE_OT_rightangled_rightangle_connection
        harness = Mock(spec=operator)
        harness.listup_connected_nodes.side_effect = (
            addon.ChangeNodePositionOperator.listup_connected_nodes
        )
        selected = {source, frame}
        offsets, skipped, omitted = operator.plan_alignment(
            harness, tree, source, [source, frame], selected
        )
        self.assertTrue(skipped)
        self.assertFalse(omitted)
        self.assertEqual(set(offsets), selected)
        self.assertTrue(all(offset.length == 0 for offset in offsets.values()))

    def test_disconnected_postprocess_does_not_move_grouped_reroute(
        self,
    ) -> None:
        active = self.node_tree.nodes.new("ShaderNodeValue")
        source = self.node_tree.nodes.new("ShaderNodeValue")
        frame = self.node_tree.nodes.new("NodeFrame")
        child = self.node_tree.nodes.new("NodeReroute")
        child.parent = frame
        self.node_tree.links.new(source.outputs[0], child.inputs[0])
        selected = {active, source, frame}
        operator = addon.NODE_OT_rightangled_rightangle_connection
        harness = Mock(spec=operator)
        harness.listup_connected_nodes.side_effect = (
            addon.ChangeNodePositionOperator.listup_connected_nodes
        )
        offsets, skipped, omitted = operator.plan_alignment(
            harness, self.node_tree, active, list(selected), selected
        )
        self.assertNotIn(child, offsets)
        self.assertFalse(skipped)
        self.assertFalse(omitted)

    def test_partial_frame_alignment_warns_about_omitted_links(self) -> None:
        active = self.node_tree.nodes.new("ShaderNodeValue")
        active.select = True
        self.node_tree.nodes.active = active
        context = Mock()
        context.active_node = active
        context.selected_nodes = [active]
        operator_type = addon.NODE_OT_rightangled_rightangle_connection
        operator = Mock(spec=operator_type)
        operator.report = Mock()
        operator.plan_alignment.return_value = (
            {}, False, ["source -> target"]
        )
        self.assertEqual(
            operator_type.execute(operator, context), {"FINISHED"}
        )
        operator.report.assert_called_once_with(
            {"WARNING"},
            "Could not align 1 connection(s): source -> target",
        )

    def test_frame_search_limit_cancels_without_moving(self) -> None:
        source = self.node_tree.nodes.new("ShaderNodeValue")
        frame = self.node_tree.nodes.new("NodeFrame")
        child = self.node_tree.nodes.new("ShaderNodeMath")
        child.parent = frame
        self.node_tree.links.new(source.outputs[0], child.inputs[0])
        self.node_tree.links.new(source.outputs[0], child.inputs[1])
        for node in self.node_tree.nodes:
            node.select = node in {source, frame}
        self.node_tree.nodes.active = source
        positions = {
            node: node.location.copy() for node in self.node_tree.nodes
        }
        context = Mock()
        context.active_node = source
        context.selected_nodes = [source, frame]
        operator_type = addon.NODE_OT_rightangled_rightangle_connection
        operator = Mock(spec=operator_type)
        operator.report = Mock()
        operator.listup_connected_nodes.side_effect = (
            addon.ChangeNodePositionOperator.listup_connected_nodes
        )
        operator.plan_alignment.side_effect = lambda *args: (
            operator_type.plan_alignment(operator, *args)
        )

        def socket_location(socket):
            y = 10.0 if socket == child.inputs[1] else 0.0
            return mathutils.Vector((0.0, y))

        with (
            patch("right_angled.right_angle_solver.SEARCH_LIMIT", 2),
            patch(
                "right_angled.operators.get_socket_location",
                side_effect=socket_location,
            ),
        ):
            self.assertEqual(
                operator_type.execute(operator, context), {"CANCELLED"}
            )
        operator.report.assert_called_once_with(
            {"ERROR"}, "Right-angle search limit reached"
        )
        for node, position in positions.items():
            self.assertEqual(node.location, position)
        self.assertEqual(self.node_tree.nodes.active, source)
        self.assertEqual(
            {node for node in self.node_tree.nodes if node.select},
            {source, frame},
        )

    def test_solver_finds_alternate_reroute_orientation(self) -> None:
        edges = [
            (0, 1, (0.0, 0.0), (0.0, 0.0), False),
            (1, 2, (0.0, 0.0), (0.0, 0.0), True),
            (2, 0, (0.0, 0.0), (0.0, 10.0), False),
        ]
        offsets = solve(3, 0, {1, 2}, edges)
        self.assertEqual(offsets[0], (0.0, 0.0))
        self.assertAlmostEqual(offsets[1][0], offsets[2][0])
        self.assertAlmostEqual(offsets[1][1], 0.0)
        self.assertAlmostEqual(offsets[2][1], 10.0)

    def test_solver_rejects_conflicting_socket_heights(self) -> None:
        edges = [
            (0, 1, (0.0, 0.0), (0.0, 0.0), False),
            (0, 1, (0.0, 0.0), (0.0, 10.0), False),
        ]
        with self.assertRaises(AlignmentConflict):
            solve(2, 0, set(), edges)

    def test_solver_prefers_the_smaller_total_movement(self) -> None:
        edges = [(1, 2, (0.0, 0.0), (100.0, 10.0), True)]
        offsets = solve(3, 0, {1, 2}, edges)
        self.assertEqual(offsets[0], (0.0, 0.0))
        self.assertEqual(offsets[1], (0.0, 5.0))
        self.assertEqual(offsets[2], (0.0, -5.0))

    def test_search_limit_is_not_reported_as_a_conflict(self) -> None:
        edges = [(1, 2, (0.0, 0.0), (10.0, 10.0), True)]
        with patch("right_angled.right_angle_solver.SEARCH_LIMIT", 1):
            with self.assertRaises(AlignmentSearchLimit):
                solve(3, 0, {1, 2}, edges)

    def test_multi_input_reports_warning(self) -> None:
        active = self.node_tree.nodes.new("ShaderNodeValue")
        active.select = True
        self.node_tree.nodes.active = active
        context = Mock()
        context.active_node = active
        context.selected_nodes = [active]
        operator_type = addon.NODE_OT_rightangled_rightangle_connection
        operator = Mock(spec=operator_type)
        operator.report = Mock()
        operator.plan_alignment.return_value = ({}, True, [])
        self.assertEqual(
            operator_type.execute(operator, context), {"FINISHED"}
        )
        operator.report.assert_called_once_with(
            {"WARNING"}, "Multi-input connections were not aligned"
        )

    def test_failed_movement_restores_earlier_movements(self) -> None:
        class FakeNode:
            def __init__(self, fail: bool) -> None:
                self._location = mathutils.Vector((10.0, 20.0))
                self.fail = fail

            @property
            def location(self) -> mathutils.Vector:
                return self._location

            @location.setter
            def location(self, value: mathutils.Vector) -> None:
                if self.fail:
                    self.fail = False
                    raise RuntimeError("Injected movement failure")
                self._location = value

        active = self.node_tree.nodes.new("ShaderNodeValue")
        active.select = True
        self.node_tree.nodes.active = active
        context = Mock()
        context.active_node = active
        context.selected_nodes = [active]
        first, second = FakeNode(False), FakeNode(True)
        operator_type = addon.NODE_OT_rightangled_rightangle_connection
        operator = Mock(spec=operator_type)
        operator.plan_alignment.return_value = (
            {
                first: mathutils.Vector((0.0, 5.0)),
                second: mathutils.Vector((0.0, 5.0)),
            },
            False,
            [],
        )
        with self.assertRaisesRegex(RuntimeError, "Injected movement failure"):
            operator_type.execute(operator, context)
        self.assertEqual(first.location, mathutils.Vector((10.0, 20.0)))
        self.assertEqual(second.location, mathutils.Vector((10.0, 20.0)))

    def test_replace_link_source_preserves_multi_input_order(self) -> None:
        tree = bpy.data.node_groups.new("Multi-input Test", "GeometryNodeTree")
        assert tree is not None
        self.addCleanup(bpy.data.node_groups.remove, tree)
        join = tree.nodes.new("GeometryNodeJoinGeometry")
        sources = [tree.nodes.new("GeometryNodeMeshCube") for _ in range(4)]
        target = join.inputs["Geometry"]
        links: list[bpy.types.NodeLink] = []
        for node in sources[:3]:
            link = tree.links.new(node.outputs["Mesh"], target)
            assert link is not None
            links.append(link)
        links[1].is_muted = True
        old_ids = {link.from_node: link.multi_input_sort_id for link in links}
        unselected_pointers = (links[0].as_pointer(), links[2].as_pointer())

        replacement = replace_link_source(
            tree, links[1], sources[3].outputs[0]
        )

        self.assertTrue(replacement.is_muted)
        self.assertEqual(replacement.multi_input_sort_id, old_ids[sources[1]])
        self.assertEqual(links[0].multi_input_sort_id, old_ids[sources[0]])
        self.assertEqual(links[2].multi_input_sort_id, old_ids[sources[2]])
        self.assertEqual(
            (links[0].as_pointer(), links[2].as_pointer()),
            unselected_pointers,
        )
        self.assertIs(
            replace_link_source(tree, replacement, sources[3].outputs[0]),
            replacement,
        )
        highest = replace_link_source(tree, links[2], sources[1].outputs[0])
        self.assertEqual(highest.multi_input_sort_id, old_ids[sources[2]])
        self.assertEqual(replacement.multi_input_sort_id, old_ids[sources[1]])

    def test_replace_link_source_rejects_non_normalized_order(self) -> None:
        tree = bpy.data.node_groups.new("Multi-input Test", "GeometryNodeTree")
        assert tree is not None
        self.addCleanup(bpy.data.node_groups.remove, tree)
        join = tree.nodes.new("GeometryNodeJoinGeometry")
        sources = [tree.nodes.new("GeometryNodeMeshCube") for _ in range(4)]
        target = join.inputs["Geometry"]
        links: list[bpy.types.NodeLink] = []
        for node in sources[:3]:
            link = tree.links.new(node.outputs["Mesh"], target)
            assert link is not None
            links.append(link)
        tree.links.remove(links[1])
        tree.links.new(sources[1].outputs["Mesh"], target)
        assert target.links is not None
        before = [
            (item.as_pointer(), item.multi_input_sort_id)
            for item in target.links
        ]

        with self.assertRaisesRegex(ValueError, "not normalized"):
            replace_link_source(tree, links[0], sources[3].outputs[0])

        with patch.object(
            addon.curve_to_line,
            "_link_endpoints",
            return_value=(
                mathutils.Vector((0, 0)),
                mathutils.Vector((100, 0)),
            ),
        ):
            self.assertFalse(
                addon.curve_to_line.convert_links(tree, [links[0]])
            )

        self.assertEqual(
            [
                (item.as_pointer(), item.multi_input_sort_id)
                for item in target.links
            ],
            before,
        )


class AddonRegistrationTests(unittest.TestCase):
    def test_sidebar_curve_shortcut(self) -> None:
        addon.register()
        self.addCleanup(addon.unregister)
        icons = addon.ui.custom_icons
        assert icons is not None
        icon = icons.get("curve_to_lines")
        assert icon is not None

        context = Mock()
        context.area = None
        context.active_node = None
        keymaps = context.window_manager.keyconfigs.addon.keymaps
        keymap = keymaps.get.return_value
        curve = Mock(idname="node.rightangled_curve_to_line")
        other = Mock(idname="node.some_other_operator", active=True)
        keymap.keymap_items = [other, curve]
        preferences = Mock()
        with (
            patch.object(
                addon.ui, "get_addon_preferences", return_value=preferences
            ),
            patch.object(addon.ui, "is_refreshing", True),
            patch.object(addon.ui, "is_refreshed", False),
        ):
            for active in (True, False):
                with self.subTest(active=active):
                    curve.active = active
                    panel = Mock()
                    shortcut_row = Mock()
                    align_row = Mock()
                    panel.layout.row.side_effect = (
                        [shortcut_row, align_row] if active else [align_row]
                    )
                    addon.NODE_PT_rightangled_sidebar.draw(panel, context)
                    if active:
                        panel.layout.assert_has_calls([
                            call.operator(
                                "node.rightangled_curve_to_line",
                                text="Curve to Lines",
                                icon_value=icon.icon_id,
                                depress=False,
                            ),
                            call.row(),
                            call.separator(),
                        ])
                        set_context = shortcut_row.context_pointer_set
                        set_context.assert_called_once_with("Keymap", keymap)
                        shortcut_row.prop.assert_has_calls([
                            call(curve, "map_type", text=""),
                            call(curve, "type", text="", full_event=True),
                        ])
                    else:
                        shortcut_row.prop.assert_not_called()
                    panel.layout.prop.assert_any_call(preferences, "width")

    def test_curve_to_lines_sidebar_button_uses_custom_icon(self) -> None:
        addon.register()
        self.addCleanup(addon.unregister)
        icons = addon.ui.custom_icons
        assert icons is not None
        icon = icons.get("curve_to_lines")
        self.assertIsNotNone(icon)
        assert icon is not None

        panel = Mock()
        context = Mock()
        context.area = None
        context.active_node = None
        context.window_manager.keyconfigs.addon = None
        with (
            patch.object(
                addon.ui, "get_addon_preferences", return_value=Mock()
            ),
            patch.object(addon.ui, "is_refreshing", True),
            patch.object(addon.ui, "is_refreshed", False),
            patch.object(addon.ui, "curve_button_pressed") as mode_enabled,
        ):
            for enabled in (False, True):
                with self.subTest(enabled=enabled):
                    mode_enabled.return_value = enabled
                    panel.layout.reset_mock()
                    addon.NODE_PT_rightangled_sidebar.draw(panel, context)
                    panel.layout.operator.assert_any_call(
                        "node.rightangled_curve_to_line",
                        text="Curve to Lines",
                        icon_value=icon.icon_id,
                        depress=enabled,
                    )
                    self.assertTrue(
                        panel.layout.operator.return_value.wait_for_drag
                    )

    def test_register_unregister_round_trip(self) -> None:
        addon.register()

        try:
            for property_name in (
                "process_x",
                "process_y",
                "process_width",
                "process_height",
                "process_shrink",
            ):
                with self.subTest(property_name=property_name):
                    self.assertTrue(
                        hasattr(bpy.types.Node, property_name)
                    )

            self.assertIsNotNone(addon.ui.custom_icons)
            bpy.app.timers.register(
                addon.force_redraw_node_editor_timer,
                first_interval=60.0,
            )
        finally:
            addon.unregister()

        for property_name in (
            "process_x",
            "process_y",
            "process_width",
            "process_height",
            "process_shrink",
        ):
            with self.subTest(property_name=property_name):
                self.assertFalse(hasattr(bpy.types.Node, property_name))

        self.assertEqual(addon.addon_keymaps, [])
        self.assertIsNone(addon.ui.custom_icons)
        self.assertFalse(
            bpy.app.timers.is_registered(
                addon.force_redraw_node_editor_timer
            )
        )

        addon.register()
        try:
            self.assertIsNotNone(addon.ui.custom_icons)
            self.assertTrue(hasattr(bpy.types.Node, "process_x"))
        finally:
            addon.unregister()
        self.assertIsNone(addon.ui.custom_icons)


def get_script_arguments() -> list[str]:
    if "--" not in sys.argv:
        return []

    separator_index = sys.argv.index("--")
    return sys.argv[separator_index + 1 :]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--test",
        help="Run one unittest by class and method name",
    )
    arguments = parser.parse_args(get_script_arguments())

    loader = unittest.defaultTestLoader
    if arguments.test:
        suite = loader.loadTestsFromName(
            arguments.test, module=sys.modules[__name__]
        )
    else:
        suite = loader.loadTestsFromModule(sys.modules[__name__])

    result = unittest.TextTestRunner(verbosity=2).run(suite)

    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
