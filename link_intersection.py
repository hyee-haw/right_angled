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

from collections.abc import Sequence
import math
from typing import cast

import bpy
import mathutils
from mathutils.geometry import interpolate_bezier

from .node_geometry import get_socket_location, ui_scale


def _link_endpoints(
    link: bpy.types.NodeLink,
) -> tuple[mathutils.Vector, mathutils.Vector]:
    source = link.from_socket
    target = link.to_socket
    target_node = link.to_node
    if source is None or target is None or target_node is None:
        raise ValueError("A node link is missing an endpoint")

    start = get_socket_location(source)
    end = get_socket_location(target)
    if target.is_multi_input and not target_node.hide:
        links = target.links
        if links is None:
            raise RuntimeError("Multi-input links are unavailable")
        count = max(1, len(links))
        scale = ui_scale()
        pixel_size = bpy.context.preferences.system.pixel_size
        # Blender spaces multi-input links by a quarter widget unit.
        widget = math.floor(18.0 * scale + 0.5) + 2.0 * pixel_size
        gap = widget * 0.25 / scale
        end.y += (link.multi_input_sort_id - (count - 1) / 2) * gap
    return start, end


def _curve_points(
    start: mathutils.Vector, end: mathutils.Vector, curving: int
) -> list[mathutils.Vector]:
    if curving == 0:
        return [start, end]

    dx = abs(end.x - start.x)
    dy = abs(end.y - start.y)
    slope = dy / dx if dx else 0.0
    factor = min(1.0, slope * (4.5 - 0.25 * curving))
    offset = curving * 0.1 * dx * factor
    first = start + mathutils.Vector((offset, 0.0))
    second = end - mathutils.Vector((offset, 0.0))
    return interpolate_bezier(start, first, second, end, 13)


def _segments_intersect(
    a: mathutils.Vector,
    b: mathutils.Vector,
    c: mathutils.Vector,
    d: mathutils.Vector,
) -> bool:
    ab = b - a
    cd = d - c
    cross = ab.x * cd.y - ab.y * cd.x
    if cross == 0.0:
        return False
    delta = c - a
    t = (delta.x * cd.y - delta.y * cd.x) / cross
    u = (delta.x * ab.y - delta.y * ab.x) / cross
    return 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0


def _is_dimmed(
    start: mathutils.Vector,
    end: mathutils.Vector,
    bottom_left: mathutils.Vector,
    top_right: mathutils.Vector,
) -> bool:
    width = top_right.x - bottom_left.x
    if width <= 0:
        raise ValueError("The node editor viewport has no width")

    def distance(point: mathutils.Vector) -> float:
        return max(
            bottom_left.x - point.x,
            point.x - top_right.x,
            bottom_left.y - point.y,
            point.y - top_right.y,
            0.0,
        )

    return min(distance(start), distance(end)) > width * 0.05


def crossed_links(
    context: bpy.types.Context,
    region: bpy.types.Region,
    tree: bpy.types.NodeTree,
    path: Sequence[tuple[float, float]],
) -> list[bpy.types.NodeLink]:
    """Find visible node links crossed by a region-coordinate path."""
    if len(path) < 2:
        return []

    scale = ui_scale()
    view = region.view2d

    def to_view(x: float, y: float) -> mathutils.Vector:
        position = cast(tuple[float, float], view.region_to_view(x, y))
        return mathutils.Vector((position[0], position[1])) / scale

    points = [to_view(x, y) for x, y in path[:256]]
    bottom_left = to_view(0, 0)
    top_right = to_view(region.width, region.height)
    curving = context.preferences.themes[0].node_editor.noodle_curving
    result = []
    for link in tree.links:
        if link.is_hidden:
            continue
        start, end = _link_endpoints(link)
        target = link.to_socket
        if target is None:
            raise ValueError("A node link is missing its input socket")
        center = get_socket_location(target) if target.is_multi_input else end
        if _is_dimmed(start, center, bottom_left, top_right):
            continue
        curve = _curve_points(start, end, curving)
        if any(
            _segments_intersect(a, b, c, d)
            for a, b in zip(points, points[1:])
            for c, d in zip(curve, curve[1:])
        ):
            result.append(link)
    return result
