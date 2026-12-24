"""Optional local MCP Client package and temporary project runtime."""

import asyncio
import importlib.util
import os
import re
import sys
import tempfile
from pathlib import Path

from flask import request

if __package__:
    from .generator import generate_project, validate_spec
else:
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


def load_client():
    """Prefer the paired source checkout for development. No sys.path changes."""
    if (CLIENT / "integration.py").is_file():
        spec = importlib.util.spec_from_file_location(
            "_local_mcp_client",
            CLIENT / "__init__.py",
            submodule_search_locations=[str(CLIENT)],
        )
        package = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = package
        spec.loader.exec_module(package)
        return importlib.import_module(spec.name + ".integration")
    if importlib.util.find_spec("mcp_client_kit") is not None:
        return importlib.import_module("mcp_client_kit.integration")
    return None


def install(app):
    client = load_client()

    @app.get("/api/integration")
    def availability():
        return {"ok": True, "available": client is not None}

    if client is None:
        return
    manager = client.mount(app)
    run_async = client.run_async
    McpServerConfig = client.McpServerConfig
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

    @app.post("/api/runtime")
    def runtime():
        data = request.get_json()
        if data.get("stop") is True:
            run_async(change())
            return {"ok": True}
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
        for key in re.findall(
            r"^([A-Za-z_]\w*)=", project.files[".env.example"], re.MULTILINE
        ):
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
            for tool in spec["tools"]:
                if tool["handler"] == "proxy":
                    cfg = tool["config"]
                    targets.append(
                        (
                            tool["name"],
                            cfg["source"],
                            cfg["upstream"],
                            cfg["transport"],
                            target_url(cfg["url"]),
                        )
                    )
                if tool["handler"] == "sql":
                    cfg = tool["config"]
                    targets.append(
                        (
                            tool["name"],
                            cfg["engine"],
                            cfg["source"],
                            env.get("MCP_VALUE_" + cfg["source"]),
                            cfg["sql"],
                        )
                    )
            run_async(
                change(project, env, [spec["name"], spec["package"], profile, targets])
            )
        except Exception as e:
            raise ValueError(f"启动失败 {e}") from e
        return {"ok": True}
