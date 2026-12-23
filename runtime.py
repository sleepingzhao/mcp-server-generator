"""Optional integration with a sibling mcp-client checkout."""

import asyncio
import os
import re
import sys
import tempfile
from pathlib import Path

from flask import request, send_from_directory

from generator import generate_project, validate_spec

CLIENT = Path(__file__).resolve().parent.parent / "mcp-client"
LIMITS = """
import sys, runpy, os
if sys.platform.startswith("linux"):
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(60,60))
    resource.setrlimit(resource.RLIMIT_AS,(536870912,536870912))
values = {k.removeprefix("MCP_VALUE_"):v for k,v in os.environ.items() if k.startswith("MCP_VALUE_")}
runpy.run_path(sys.argv[1],run_name="__main__",init_globals={"_runtime_env":values})
"""


def install(app):
    if not (CLIENT / "connections.py").is_file():
        return
    sys.path.append(str(CLIENT))
    from connections import api, manager, run_async
    from mcp_client import McpServerConfig

    app.register_blueprint(api)
    lock = asyncio.Lock()
    active = {}

    async def stop():
        timer = active.pop("timer", None)
        if timer:
            timer.cancel()
        await manager.disconnect("default")
        tmp = active.pop("tmp", None)
        if tmp:
            tmp.cleanup()

    async def change(project=None, env=None, identity=None):
        async with lock:
            await stop()
            if not project:
                return
            tmp = active["tmp"] = tempfile.TemporaryDirectory()
            path = Path(tmp.name) / "server.py"
            try:
                path.write_text(project.files["server.py"], encoding="utf-8")
                cfg = McpServerConfig(
                    command=sys.executable,
                    args=["-I", "-c", LIMITS, str(path)],
                    env=env,
                )
                await manager.connect("default", cfg, identity)

                async def expire():
                    async with lock:
                        if active.get("tmp") is tmp:
                            await stop()

                active["timer"] = asyncio.get_running_loop().call_later(
                    900, lambda: asyncio.create_task(expire())
                )
            except BaseException:
                await stop()
                raise

    @app.get("/debug")
    def debugger():
        return send_from_directory(CLIENT / "static", "index.html")

    @app.get("/static/client.css")
    def client_css():
        return send_from_directory(CLIENT / "static", "client.css")

    @app.get("/static/workbench.js")
    def workbench():
        return send_from_directory(CLIENT / "static", "workbench.js")

    @app.get("/static/debug.js")
    def script():
        return send_from_directory(CLIENT / "static", "debug.js")

    @app.post("/api/runtime")
    def runtime():
        data = request.get_json()
        if data.get("stop") is True:
            run_async(change())
            return dict(ok=True)
        spec = validate_spec(data)
        spec["transport"] = "stdio"
        spec["tools"] = [t for t in spec["tools"] if t["handler"] != "command"]
        if not spec["tools"]:
            raise ValueError("在线调试不运行本地命令")
        profile = request.args.get("env", "DEV")
        if profile not in ("DEV", "TEST", "PROD"):
            raise ValueError("环境无效")
        project = generate_project(spec)
        supplied = data.get("runtimeValues", {})
        if not isinstance(supplied, dict) or not all(
            isinstance(v, str) and len(v) <= 16384 and "\x00" not in v
            for v in supplied.values()
        ):
            raise ValueError("调试变量需要字符串，单项最多 16384 字符")
        env = {}
        for key in re.findall(r"^([A-Za-z_]\w*)=", project.files[".env.example"], re.M):
            if key.startswith(("LD_", "PYTHON", "DYLD_")) or key in ("PATH", "HOME"):
                raise ValueError("环境变量名受限")
            source = "MCP_" + profile + "_" + key
            # Never use user-provided names as interpreter or loader settings.
            value = supplied.get(key) or os.environ.get(source)
            if value:
                env["MCP_VALUE_" + key] = value

        def target_url(url):
            return re.sub(
                r"\$\{ENV:([A-Za-z_]\w*)\}",
                lambda m: env.get("MCP_VALUE_" + m[1], m[0]),
                url,
            )

        try:
            targets = sorted(
                (t["name"], t["config"].get("method"), target_url(t["config"]["url"]))
                for t in spec["tools"]
                if t["handler"] == "http"
            )
            run_async(
                change(project, env, [spec["name"], spec["package"], profile, targets])
            )
        except Exception as e:
            raise ValueError(f"启动失败 {e}") from e
        return dict(ok=True)
