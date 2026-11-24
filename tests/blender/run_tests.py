import argparse
from pathlib import Path
import sys
import unittest

import bpy


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT.parent))

import right_angled as addon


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

    def test_reroute_has_no_layout_dimensions(self) -> None:
        reroute = self.node_tree.nodes.new("NodeReroute")

        self.assertEqual(addon.get_node_width(reroute), 0.0)
        self.assertEqual(addon.get_node_height(reroute), 0.0)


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
