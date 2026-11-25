"""Compare Blender source and estimate 64-bit socket offsets."""

import argparse
from dataclasses import dataclass
import difflib
import hashlib
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


ROOT = "https://raw.githubusercontent.com/blender/blender"
DNA = "source/blender/makesdna/DNA_node_types.h"
RUNTIME = "source/blender/blenkernel/BKE_node_runtime.hh"
INTERFACE = "source/blender/makesdna/DNA_node_tree_interface_types.h"
MIXINS = "source/blender/blenlib/BLI_utility_mixins.hh"
USTRING = "source/blender/blenlib/BLI_ustring.hh"
VECTOR = "source/blender/blenlib/BLI_math_vector_types.hh"
FILES = (DNA, RUNTIME, INTERFACE, MIXINS, USTRING, VECTOR)

# Fingerprints cover complete definitions, including methods.
# These known versions use empty bases and an eight-byte UString.
KNOWN_CLASSES = {
    "NonCopyable": {
        "ec3abdeffdc00d1d07a305688de13b5e4cbd8c154a2f3b8545c3738a28c92234",
    },
    "NonMovable": {
        "2abdcbb72a14b531eeaed6f73f750f9cbcdd7f278578e4ee7a868adce03e86bb",
    },
    "UString": {
        "964447a502fa8e78c7be1715301db51d61a211234cdc4d8e195a7d875296b13b",
        "f5125a11eac47406c6f23bd476c0e080dbfe07ba7d2a749d15ff8011057f6811",
    },
}

_COMMENTS = re.compile(
    r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|/\*[\s\S]*?\*/|//[^\n]*"""
)
_TOKENS = re.compile(r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|[{}]""")


class AnalysisError(Exception):
    """The source cannot be interpreted safely by the layout model."""


@dataclass(frozen=True)
class Field:
    type_name: str
    name: str
    pointer_depth: int = 0
    count: int = 1


@dataclass(frozen=True)
class Source:
    tag: str
    files: dict[str, str | None]


def fetch_source(tag: str) -> Source:
    tag_pattern = r"v[0-9]+\.[0-9]+\.[0-9]+(?:[-.][A-Za-z0-9.-]+)?"
    if not re.fullmatch(tag_pattern, tag):
        raise AnalysisError(f"Invalid release tag: {tag!r}")

    files: dict[str, str | None] = {}
    for path in FILES:
        url = f"{ROOT}/{tag}/{path}"
        try:
            with urlopen(url, timeout=30) as response:
                files[path] = response.read().decode("utf-8")
        except HTTPError as exc:
            if path == USTRING and exc.code == 404:
                files[path] = None
            else:
                raise AnalysisError(f"Cannot fetch {url}: {exc}") from exc
        except (URLError, OSError, UnicodeError) as exc:
            raise AnalysisError(f"Cannot fetch {url}: {exc}") from exc
    return Source(tag, files)


def strip_comments(text: str) -> str:
    return _COMMENTS.sub(
        lambda match: match.group(1) if match.group(1) else " ", text
    )


def definition(text: str, name: str) -> tuple[str, str, str]:
    """Return a type's complete definition, inheritance, and body."""
    clean = strip_comments(text)
    pattern = (
        rf"\b(?:struct|class)\s+{re.escape(name)}\s*"
        r"(?P<bases>:[^;{}]*)?\{"
    )
    matches = list(re.finditer(pattern, clean))
    if len(matches) != 1:
        raise AnalysisError(f"Expected one definition of {name}")
    match = matches[0]
    depth = 1
    for token in _TOKENS.finditer(clean, match.end()):
        if token.group() == "{":
            depth += 1
        elif token.group() == "}":
            depth -= 1
            if depth == 0:
                return (
                    clean[match.start() : token.end()],
                    match.group("bases") or "",
                    clean[match.end() : token.start()],
                )
    raise AnalysisError(f"Unclosed definition of {name}")


def fingerprint(text: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", "", text).encode()).hexdigest()


def require_known_class(text: str | None, name: str) -> None:
    if text is None:
        raise AnalysisError(f"Missing definition of {name}")
    whole, _, _ = definition(text, name)
    if fingerprint(whole) not in KNOWN_CLASSES[name]:
        raise AnalysisError(f"Unrecognized definition of {name}")


def statements(body: str) -> list[str]:
    if re.search(r"^\s*#", body, re.MULTILINE):
        raise AnalysisError("Preprocessor directive in inspected fields")
    body = re.sub(r"\b(?:public|private|protected)\s*:", "", body)
    result: list[str] = []
    start = 0
    depth = 0
    tokens = re.compile(r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|[{};]""")
    for token in tokens.finditer(body):
        value = token.group()
        if value == "{":
            depth += 1
        elif value == "}":
            depth -= 1
            if depth < 0:
                raise AnalysisError("Unexpected closing brace in fields")
        elif value == ";" and depth == 0:
            result.append(body[start : token.start()].strip())
            start = token.end()
    if depth or body[start:].strip():
        raise AnalysisError("Incomplete field declaration")
    return result


def fields(body: str, target: str | None = None) -> list[Field]:
    result: list[Field] = []
    for statement in statements(body):
        statement = re.sub(r"\bDNA_DEPRECATED\b", "", statement).strip()
        match = re.fullmatch(
            r"(?:(?:const|struct)\s+)*"
            r"(?P<type>[A-Za-z_]\w*(?:::\w+)*)\s+(?P<decl>.+)",
            statement,
            re.DOTALL,
        )
        if not match:
            raise AnalysisError(f"Unsupported field declaration: {statement}")
        type_name = match.group("type")
        for item in match.group("decl").split(","):
            item = item.split("=", 1)[0].strip()
            declarator = re.fullmatch(
                r"(?P<pointer>\*+)?\s*(?P<name>[A-Za-z_]\w*)\s*"
                r"(?:\[\s*(?P<count>[0-9]+)\s*\])?",
                item,
            )
            if not declarator:
                raise AnalysisError(f"Unsupported declarator: {item}")
            field = Field(
                type_name,
                declarator.group("name"),
                len(declarator.group("pointer") or ""),
                int(declarator.group("count") or "1"),
            )
            if field.count == 0:
                raise AnalysisError(f"Zero-length array: {field.name}")
            result.append(field)
            if field.name == target:
                return result
    if target is not None:
        raise AnalysisError(f"Field {target} not found")
    return result


def fields_through(body: str, target: str) -> list[Field]:
    # Ignore methods and fields after the field whose offset is needed.
    pattern = rf"\b{re.escape(target)}\s*(?:=\s*[^;]*)?;"
    match = re.search(pattern, body)
    if not match:
        raise AnalysisError(f"Field {target} not found")
    return fields(body[: match.end()], target)


def enum_type(text: str, name: str) -> str:
    pattern = (
        rf"\benum\s+(?:class\s+)?{re.escape(name)}\s*:\s*"
        r"(?P<type>[A-Za-z_]\w*)\s*\{"
    )
    matches = list(re.finditer(pattern, strip_comments(text)))
    if len(matches) != 1:
        raise AnalysisError(f"Unknown underlying type for enum {name}")
    return matches[0].group("type")


def enum_definition(text: str, name: str) -> str | None:
    clean = strip_comments(text)
    pattern = (
        rf"\benum\s+(?:class\s+)?{re.escape(name)}\s*"
        r"(?::\s*[A-Za-z_]\w*)?\s*\{[^{}]*\}"
    )
    matches = list(re.finditer(pattern, clean))
    if len(matches) > 1:
        raise AnalysisError(f"Multiple definitions of enum {name}")
    return matches[0].group() if matches else None


def size_align(
    field: Field, source: Source, stack: tuple[int, int]
) -> tuple[int, int]:
    if field.pointer_depth:
        return 8 * field.count, 8
    primitive = {
        "bool": (1, 1),
        "char": (1, 1),
        "int8_t": (1, 1),
        "uint8_t": (1, 1),
        "short": (2, 2),
        "int16_t": (2, 2),
        "uint16_t": (2, 2),
        "int": (4, 4),
        "int32_t": (4, 4),
        "uint32_t": (4, 4),
        "float": (4, 4),
        "int64_t": (8, 8),
        "uint64_t": (8, 8),
        "double": (8, 8),
        "bNodeStack": stack,
        "float2": (8, 4),
    }
    if field.type_name == "UString":
        require_known_class(source.files[USTRING], "UString")
        size, align = 8, 8
    elif field.type_name == "nodes::StructureType":
        interface = source.files[INTERFACE]
        if interface is None:
            raise AnalysisError("Missing socket structure type definition")
        underlying = enum_type(interface, "StructureType")
        size, align = size_align(Field(underlying, field.name), source, stack)
    elif field.type_name.startswith("eNode"):
        dna = source.files[DNA]
        if dna is None:
            raise AnalysisError("Missing socket enum definitions")
        underlying = enum_type(dna, field.type_name)
        size, align = size_align(Field(underlying, field.name), source, stack)
    elif field.type_name in primitive:
        size, align = primitive[field.type_name]
    else:
        raise AnalysisError(f"Unknown field type: {field.type_name}")
    return size * field.count, align


def align_up(offset: int, alignment: int) -> int:
    return (offset + alignment - 1) // alignment * alignment


def layout(
    entries: list[Field],
    source: Source,
    stack: tuple[int, int] = (0, 1),
    start: int = 0,
) -> tuple[dict[str, int], int, int]:
    offset = start
    maximum_alignment = 1
    offsets: dict[str, int] = {}
    for field in entries:
        size, alignment = size_align(field, source, stack)
        offset = align_up(offset, alignment)
        if field.name in offsets:
            raise AnalysisError(f"Duplicate field: {field.name}")
        offsets[field.name] = offset
        offset += size
        maximum_alignment = max(maximum_alignment, alignment)
    return offsets, align_up(offset, maximum_alignment), maximum_alignment


@dataclass(frozen=True)
class Result:
    runtime_offset: int
    location_other: int
    location_windows: int


def inspect(source: Source) -> Result:
    dna = source.files[DNA]
    runtime = source.files[RUNTIME]
    mixins = source.files[MIXINS]
    if dna is None or runtime is None or mixins is None:
        raise AnalysisError("A required source file is missing")
    for path in (DNA, RUNTIME):
        contents = source.files[path]
        if contents is not None and re.search(
            r"^\s*#\s*pragma\s+pack\b", contents, re.MULTILINE
        ):
            raise AnalysisError(f"Packing directive in {path}")

    _, stack_bases, stack_body = definition(dna, "bNodeStack")
    _, socket_bases, socket_body = definition(dna, "bNodeSocket")
    _, bases, runtime_body = definition(
        runtime, "bNodeSocketRuntime"
    )
    if stack_bases or socket_bases:
        raise AnalysisError("Unexpected inheritance in DNA structures")
    if re.sub(r"\s+", "", bases) != ":NonCopyable,NonMovable":
        raise AnalysisError(f"Unrecognized runtime base classes: {bases}")
    require_known_class(mixins, "NonCopyable")
    require_known_class(mixins, "NonMovable")

    stack_fields = fields(stack_body)
    socket_fields = fields_through(socket_body, "runtime")
    runtime_fields = fields_through(runtime_body, "location")
    runtime_field = socket_fields[-1]
    if (
        runtime_field.pointer_depth != 1
        or runtime_field.count != 1
        or runtime_field.type_name
        not in {
            "bNodeSocketRuntimeHandle",
            "bNodeSocketRuntime",
            "bke::bNodeSocketRuntime",
        }
    ):
        raise AnalysisError("Unrecognized socket runtime pointer")
    if runtime_fields[-1] != Field("float2", "location"):
        raise AnalysisError("Runtime location is not a float2")

    _, stack_size, stack_align = layout(stack_fields, source)
    stack = (stack_size, stack_align)
    socket_offsets, _, _ = layout(socket_fields, source, stack)
    other_offsets, _, _ = layout(runtime_fields, source, stack)
    # Model two non-overlapping empty bases in the existing MSVC layout.
    windows_offsets, _, _ = layout(runtime_fields, source, stack, start=2)
    return Result(
        socket_offsets["runtime"],
        other_offsets["location"],
        windows_offsets["location"],
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Base tag, e.g. v5.2.0")
    parser.add_argument("--target", required=True, help="Target release tag")
    args = parser.parse_args()
    try:
        base = fetch_source(args.base)
        target = fetch_source(args.target)
        print("Source file status (may include unrelated changes):")
        for path in FILES:
            if base.files[path] is None and target.files[path] is None:
                status = "absent in both"
            elif base.files[path] != target.files[path]:
                status = "changed"
            else:
                status = "unchanged"
            print(f"  {status}: {path}")
        results: list[Result | None] = []
        for source in (base, target):
            try:
                result = inspect(source)
            except AnalysisError as exc:
                print(f"\n{source.tag}: estimate unavailable: {exc}")
                results.append(None)
                continue
            results.append(result)
            print(f"\n{source.tag}: estimated 64-bit offsets (bytes)")
            print(f"  runtime: {result.runtime_offset}")
            print(f"  location, non-Windows: {result.location_other}")
            print(f"  location, Windows: {result.location_windows}")
        old, new = results
        if old is not None and new is not None:
            print("\nEstimated changes (target minus base):")
            print(f"  runtime: {new.runtime_offset - old.runtime_offset:+d}")
            print(
                f"  location, non-Windows: "
                f"{new.location_other - old.location_other:+d}"
            )
            print(
                f"  location, Windows: "
                f"{new.location_windows - old.location_windows:+d}"
            )
        for path, name, is_enum in (
            (DNA, "bNodeStack", False),
            (DNA, "bNodeSocket", False),
            (RUNTIME, "bNodeSocketRuntime", False),
            (MIXINS, "NonCopyable", False),
            (MIXINS, "NonMovable", False),
            (USTRING, "UString", False),
            (DNA, "eNodeStack_Datatype", True),
            (DNA, "eNodeSocketDatatype", True),
            (DNA, "eNodeSocketFlag", True),
            (DNA, "eNodeSocketInOut", True),
            (DNA, "eNodeSocketDisplayShape", True),
            (INTERFACE, "StructureType", True),
        ):
            excerpts = []
            for source in (base, target):
                text = source.files[path]
                if text is None:
                    excerpts.append("<file not present>")
                    continue
                try:
                    if is_enum:
                        excerpt = enum_definition(text, name)
                        if excerpt is None:
                            excerpt = "<definition not present>"
                    else:
                        excerpt, _, _ = definition(text, name)
                    excerpts.append(excerpt)
                except AnalysisError as exc:
                    print(f"\n{source.tag}: cannot compare {name}: {exc}")
                    excerpts.append(None)
            if None in excerpts:
                continue
            old_excerpt, new_excerpt = excerpts
            assert old_excerpt is not None and new_excerpt is not None
            diff = list(
                difflib.unified_diff(
                    old_excerpt.splitlines(),
                    new_excerpt.splitlines(),
                    fromfile=f"{base.tag} {name}",
                    tofile=f"{target.tag} {name}",
                    lineterm="",
                )
            )
            if diff:
                print("\n" + "\n".join(diff))
        print(
            "\nEstimates only; inspect changed files and validate actual "
            "Blender builds. Unlisted dependencies are not compared."
        )
        return 0 if all(result is not None for result in results) else 1
    except AnalysisError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
