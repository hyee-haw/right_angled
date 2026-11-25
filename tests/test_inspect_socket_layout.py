import contextlib
import io
import sys
import unittest
from unittest.mock import patch

from tools import inspect_socket_layout as inspector


MIXINS = "class NonCopyable {}; class NonMovable {};"
USTRING = "class UString { void *value; };"


def source(
    tag: str,
    *,
    short_label: bool = True,
    ustring: bool = False,
    extra_runtime: str = "",
) -> inspector.Source:
    label = "char short_label[64];" if short_label else ""
    identifier = "UString identifier;" if ustring else ""
    dna = f"""
        struct bNodeStack {{
            float vec[4];
            float min, max;
            void *data;
            short a, b, c, d, e, f;
            char padding[4];
        }};
        struct bNodeSocket {{
            void *a, *b, *c;
            char identifier[64];
            char name[64];
            void *storage;
            short type, flag, limit, in_out;
            void *typeinfo;
            char idname[64];
            void *default_value;
            int stack_index;
            char display_shape, attribute_domain;
            char padding[2];
            char label[64];
            {label}
            char description[64];
            void *attribute_name;
            int own_index, to_index;
            void *link;
            bNodeStack ns;
            bNodeSocketRuntime *runtime;
        }};
    """
    runtime = f"""
        class bNodeSocketRuntime : NonCopyable, NonMovable {{
        public:
            void *declaration;
            {identifier}
            uint32_t changed_flag;
            short total_inputs;
            nodes::StructureType inferred_structure_type;
            {extra_runtime}
            float2 location;
        }};
    """
    files = {
        inspector.DNA: dna,
        inspector.RUNTIME: runtime,
        inspector.INTERFACE: "enum class StructureType : int8_t { A };",
        inspector.MIXINS: MIXINS,
        inspector.USTRING: USTRING if ustring else None,
        inspector.VECTOR: "float2",
    }
    return inspector.Source(tag, files)


class SocketLayoutTests(unittest.TestCase):
    def setUp(self) -> None:
        known = {}
        for text, name in (
            (MIXINS, "NonCopyable"),
            (MIXINS, "NonMovable"),
            (USTRING, "UString"),
        ):
            definition, _, _ = inspector.definition(text, name)
            known[name] = {inspector.fingerprint(definition)}
        self.known_patch = patch.object(inspector, "KNOWN_CLASSES", known)
        self.known_patch.start()
        self.addCleanup(self.known_patch.stop)

    def test_estimates_field_removal_and_runtime_field_addition(self) -> None:
        old = inspector.inspect(source("v5.0.0"))
        middle = inspector.inspect(source("v5.1.0", short_label=False))
        new = inspector.inspect(
            source("v5.2.0", short_label=False, ustring=True)
        )
        self.assertEqual(
            (old.runtime_offset, old.location_other, old.location_windows),
            (520, 16, 24),
        )
        self.assertEqual(
            (
                middle.runtime_offset,
                middle.location_other,
                middle.location_windows,
            ),
            (456, 16, 24),
        )
        self.assertEqual(
            (new.runtime_offset, new.location_other, new.location_windows),
            (456, 24, 32),
        )

    def test_alignment_of_added_field_is_included(self) -> None:
        result = inspector.inspect(
            source("v5.2.0", extra_runtime="double additional;")
        )
        self.assertEqual(result.location_other, 24)
        self.assertEqual(result.location_windows, 32)

    def test_changed_enum_underlying_type_changes_layout(self) -> None:
        old = source("v5.2.0")
        dna = old.files[inspector.DNA]
        assert dna is not None
        dna = dna.replace(
            "short type, flag, limit, in_out;",
            "eNodeSocketFlag type; short flag, limit, in_out;",
        )
        old.files[inspector.DNA] = "enum eNodeSocketFlag : short { A };" + dna
        new = source("v5.3.0")
        new.files[inspector.DNA] = "enum eNodeSocketFlag : int { A };" + dna
        self.assertEqual(inspector.inspect(old).runtime_offset, 520)
        self.assertEqual(inspector.inspect(new).runtime_offset, 528)

    def test_unknown_type_and_conditional_are_not_guessed(self) -> None:
        for addition in (
            "Mystery value;",
            "#if SOME_OPTION\nint value;\n#endif",
        ):
            with self.subTest(addition=addition):
                with self.assertRaises(inspector.AnalysisError):
                    inspector.inspect(
                        source("v5.3.0", extra_runtime=addition)
                    )

    def test_changed_dependency_has_unknown_size(self) -> None:
        modified = source("v5.3.0", ustring=True)
        modified.files[inspector.USTRING] = "class UString { int value; };"
        with self.assertRaisesRegex(
            inspector.AnalysisError, "Unrecognized definition of UString"
        ):
            inspector.inspect(modified)

    def test_changed_runtime_pointer_is_rejected(self) -> None:
        modified = source("v5.3.0")
        dna = modified.files[inspector.DNA]
        assert dna is not None
        modified.files[inspector.DNA] = dna.replace(
            "bNodeSocketRuntime *runtime;", "bNodeSocketRuntime **runtime;"
        )
        with self.assertRaisesRegex(
            inspector.AnalysisError, "Unrecognized socket runtime pointer"
        ):
            inspector.inspect(modified)

    def test_unknown_type_still_reports_source_diff(self) -> None:
        old = source("v5.2.0")
        new = source("v5.3.0", extra_runtime="Mystery value;")
        output = io.StringIO()
        with (
            patch.object(inspector, "fetch_source", side_effect=[old, new]),
            patch.object(
                sys,
                "argv",
                ["inspect", "--base", old.tag, "--target", new.tag],
            ),
            contextlib.redirect_stdout(output),
        ):
            status = inspector.main()
        self.assertEqual(status, 1)
        self.assertIn(
            "estimate unavailable: Unknown field type", output.getvalue()
        )
        self.assertIn("+            Mystery value;", output.getvalue())


if __name__ == "__main__":
    unittest.main()
