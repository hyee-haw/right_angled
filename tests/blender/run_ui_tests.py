import argparse
import asyncio
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


ROOT = Path(__file__).resolve().parents[2]
CASES = (
    "right_angle",
    "right_angle_remaining",
    "right_angle_selection_stable",
    "right_angle_exception",
    "right_angle_postprocess_exception",
    "right_angle_undo",
    "frame_alignment",
    "horizontal_spacing",
    "vertical_spacing",
    "width",
    "missing_preferences",
    "ui_resources",
)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def execute(session: ClientSession, code: str) -> dict:
    response = await asyncio.wait_for(
        session.call_tool("execute_blender_code", {"code": code}),
        timeout=30,
    )
    if response.isError or response.structuredContent is None:
        raise RuntimeError(f"MCP tool failed: {response}")
    payload = response.structuredContent
    if payload.get("status") != "ok":
        raise RuntimeError(f"Blender execution failed: {payload}")
    result = payload.get("result")
    if not isinstance(result, dict):
        raise RuntimeError(f"Unexpected Blender response: {payload}")
    return result


async def run_tests(port: int, token: str, process: subprocess.Popen) -> None:
    deadline = time.monotonic() + 60
    while True:
        if process.poll() is not None:
            raise RuntimeError(
                f"Blender exited with code {process.returncode}"
            )
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                break
        except OSError:
            if time.monotonic() >= deadline:
                raise TimeoutError("Blender MCP bridge did not start")
            await asyncio.sleep(0.25)

    env = os.environ.copy()
    env["BLENDER_MCP_HOST"] = "127.0.0.1"
    env["BLENDER_MCP_PORT"] = str(port)
    server = StdioServerParameters(
        command=sys.executable, args=["-m", "blmcp"], env=env
    )
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            identity = await execute(
                session,
                "import bpy\n"
                "result = {'token': bpy.app.driver_namespace.get("
                "'right_angled_ui_test_token'), "
                "'version': bpy.app.version_string, "
                "'background': bpy.app.background}",
            )
            if identity.get("token") != token or identity.get("background"):
                raise RuntimeError(
                    "Connected to an unexpected Blender session"
                )
            print(f"Blender {identity['version']} (interactive)", flush=True)

            path = str(ROOT / "tests" / "blender" / "ui_cases.py")

            async def call(function: str, argument: str = "") -> dict:
                return await execute(
                    session,
                    f"import runpy\n"
                    f"result = runpy.run_path({path!r})"
                    f"[{function!r}]({argument})",
                )

            for case in CASES:
                await call("setup", repr(case))
                deadline = time.monotonic() + 15
                while not (await call("ready"))["ready"]:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(
                            f"Node layout was not ready: {case}"
                        )
                    await asyncio.sleep(0.2)
                await call("run", repr(case))
                if case == "right_angle":
                    deadline = time.monotonic() + 15
                    while True:
                        alignment = await call("right_angle_alignment")
                        if alignment["aligned"]:
                            break
                        if time.monotonic() >= deadline:
                            raise AssertionError(
                                f"Socket alignment failed: {alignment}"
                            )
                        await asyncio.sleep(0.2)
                print(f"PASS {case}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--blender", type=Path, required=True)
    parser.add_argument("--mcp-source", type=Path, required=True)
    args = parser.parse_args()
    blender = args.blender.resolve(strict=True)
    mcp_addon = args.mcp_source.resolve(strict=True) / "addon"
    if not (mcp_addon / "blender_mcp_addon" / "__init__.py").is_file():
        parser.error("--mcp-source must be the Blender Lab MCP repository")

    port = free_port()
    token = secrets.token_hex(16)
    env = os.environ.copy()
    env["RIGHT_ANGLED_TEST_ADDON_PARENT"] = str(ROOT.parent)
    env["RIGHT_ANGLED_TEST_MCP_ADDON_PARENT"] = str(mcp_addon)
    env["RIGHT_ANGLED_TEST_PORT"] = str(port)
    env["RIGHT_ANGLED_TEST_TOKEN"] = token
    env.pop("PYTHONOPTIMIZE", None)
    with tempfile.TemporaryDirectory(prefix="right-angled-ui-") as directory:
        for variable in (
            "BLENDER_USER_RESOURCES",
            "BLENDER_USER_CONFIG",
            "BLENDER_USER_SCRIPTS",
            "BLENDER_USER_DATAFILES",
            "BLENDER_USER_EXTENSIONS",
        ):
            path = Path(directory) / variable
            path.mkdir()
            env[variable] = str(path)
        log_path = Path(directory) / "blender.log"
        with log_path.open("w+", encoding="utf-8") as log:
            process = subprocess.Popen(
                [
                    str(blender),
                    "--factory-startup",
                    "--online-mode",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(ROOT / "tests" / "blender" / "ui_startup.py"),
                ],
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                asyncio.run(run_tests(port, token, process))
            except Exception:
                log.flush()
                log.seek(0)
                print(log.read(), file=sys.stderr)
                raise
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=15)


if __name__ == "__main__":
    main()
