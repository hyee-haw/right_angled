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

import ctypes
import platform

import bpy
import mathutils


# Existing offsets, not a guarantee of ABI compatibility. See
# docs/socket-location.md for sources and verification status.
# Values are: runtime, location (non-Windows), location (Windows).
_SOCKET_OFFSETS = {
    "before_5_1": (520, 16, 24),
    "5_1": (456, 16, 24),
    "5_2_and_later": (456, 24, 32),
}


def _socket_offsets(
    version: tuple[int, int, int], system: str
) -> tuple[int, int]:
    if version >= (5, 2, 0):
        layout = _SOCKET_OFFSETS["5_2_and_later"]
    elif version >= (5, 1, 0):
        layout = _SOCKET_OFFSETS["5_1"]
    else:
        layout = _SOCKET_OFFSETS["before_5_1"]

    runtime, location_other, location_windows = layout
    location = location_windows if system == "Windows" else location_other
    return runtime, location


def read_socket_location(socket: bpy.types.NodeSocket) -> mathutils.Vector:
    """Read the UI-scaled location from Blender's runtime memory."""
    runtime_offset, location_offset = _socket_offsets(
        bpy.app.version, platform.system()
    )
    runtime_address = socket.as_pointer() + runtime_offset
    runtime_address = ctypes.c_void_p.from_address(runtime_address).value

    if runtime_address is None:
        raise Exception("Failed to get runtime address.")

    location_address = runtime_address + location_offset
    sequence = (ctypes.c_float * 2).from_address(location_address)
    return mathutils.Vector((sequence[0], sequence[1]))
