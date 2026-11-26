import argparse
import ctypes
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import Mock, patch

import bpy
import mathutils


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT.parent))

import right_angled as addon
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

    def traversal_harness(self) -> tuple[Mock, list[str]]:
        operator = addon.NODE_OT_rightangled_rightangle_connection
        harness = Mock(spec=operator)
        harness.listup_connected_nodes.side_effect = (
            addon.ChangeNodePositionOperator.listup_connected_nodes
        )
        harness.set_node_position_socket_origin.return_value = (
            mathutils.Vector((0.0, 0.0))
        )
        visited: list[str] = []

        def traverse(context, node, *args, **kwargs):
            visited.append(node.name)
            return operator.rightangle_connection(
                harness, context, node, *args, **kwargs
            )

        harness.rightangle_connection.side_effect = traverse
        return harness, visited

    def test_traversal_prioritizes_reroutes_and_handles_cycle(self) -> None:
        source = self.node_tree.nodes.new("ShaderNodeMath")
        source.name = "source"
        reroute = self.node_tree.nodes.new("NodeReroute")
        reroute.name = "reroute"
        target = self.node_tree.nodes.new("ShaderNodeMath")
        target.name = "target"
        unselected = self.node_tree.nodes.new("ShaderNodeMath")
        unselected.name = "unselected"
        for node in self.node_tree.nodes:
            node.select = node != unselected

        self.node_tree.links.new(source.outputs[0], target.inputs[0])
        self.node_tree.links.new(source.outputs[0], reroute.inputs[0])
        self.node_tree.links.new(reroute.outputs[0], unselected.inputs[0])
        self.node_tree.links.new(reroute.outputs[0], target.inputs[1])
        self.node_tree.links.new(target.outputs[0], source.inputs[0])

        harness, visited = self.traversal_harness()
        selected = {node for node in self.node_tree.nodes if node.select}
        harness.rightangle_connection(bpy.context, source, selected, set())
        self.assertEqual(
            {node for node in self.node_tree.nodes if node.select}, selected
        )

        moves = [
            (call.args[0].name, call.args[2].name)
            for call in harness.set_node_position_socket_origin.call_args_list
        ]
        self.assertEqual(visited, ["source", "reroute", "target"])
        self.assertEqual(
            moves,
            [
                ("reroute", "source"),
                ("reroute", "unselected"),
                ("target", "reroute"),
            ],
        )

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

        harness, visited = self.traversal_harness()
        selected = {node for node in tree.nodes if node.select}
        harness.rightangle_connection(bpy.context, first, selected, set())

        self.assertEqual(visited, ["first", "join", "second"])
        self.assertEqual(
            {node for node in tree.nodes if node.select}, selected
        )
        harness.set_node_position_socket_origin.assert_not_called()


class AddonRegistrationTests(unittest.TestCase):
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
