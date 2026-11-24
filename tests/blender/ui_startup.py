import addon_utils
import bpy
import os
import sys


sys.path.insert(0, os.environ["RIGHT_ANGLED_TEST_ADDON_PARENT"])
sys.path.insert(0, os.environ["RIGHT_ANGLED_TEST_MCP_ADDON_PARENT"])

if addon_utils.enable("right_angled", default_set=True) is None:
    raise RuntimeError("Could not enable Right-Angled")
if addon_utils.enable("blender_mcp_addon", default_set=True) is None:
    raise RuntimeError("Could not enable the Blender MCP add-on")

preferences = bpy.context.preferences.addons["blender_mcp_addon"].preferences
preferences.host = "127.0.0.1"
preferences.port = int(os.environ["RIGHT_ANGLED_TEST_PORT"])
preferences.use_autostart = False

if bpy.ops.blmcp.server_start() != {"FINISHED"}:
    raise RuntimeError("Could not start the Blender MCP bridge")

bpy.app.driver_namespace["right_angled_ui_test_token"] = os.environ[
    "RIGHT_ANGLED_TEST_TOKEN"
]
