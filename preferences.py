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

from typing import TYPE_CHECKING

import bpy

if TYPE_CHECKING:
    from .ui import RightAngledPreferences


def get_addon_preferences(
    context: bpy.types.Context,
) -> "RightAngledPreferences | None":
    """Get this add-on's preferences from the given context."""
    addon = context.preferences.addons.get(__package__)
    if addon is None:
        return None

    from .ui import RightAngledPreferences

    preferences = addon.preferences
    if not isinstance(preferences, RightAngledPreferences):
        return None
    return preferences
