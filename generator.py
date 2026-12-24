import json
import re
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

if __package__:
    from .response_rules import parse_path
    from .sql_tools import DRIVERS, compile_select
    from .validator import TYPE_MAP, GeneratedProject, validate_spec
    from .validator import SpecError as SpecError
else:
    from response_rules import parse_path
    from sql_tools import DRIVERS, compile_select
    from validator import TYPE_MAP, GeneratedProject, validate_spec
    from validator import SpecError as SpecError

templates = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    undefined=StrictUndefined,
)
HANDLERS = {
    "static": "_static_call",
    "http": "_http_call",
    "command": "_command_call",
    "sql": "_sql_call",
}


def _function(tool: dict[str, Any], index: int) -> str:
    signature = []
    checks = []
    for p in tool["params"]:
        hint = TYPE_MAP[p["type"]]
        if p["enum"]:
            hint = f"Literal[{', '.join(repr(x) for x in p['enum'])}]"
        if p.get("schema"):
            schema = {**p["schema"], "description": p["description"]}
            hint = f"Annotated[{hint}, Field(json_schema_extra={schema!r})]"
            checks.append(
                f"    _validate_param({p['name']!r}, {p['name']}, {schema!r})"
            )
        elif p["description"]:
            hint = f"Annotated[{hint}, Field(description={p['description']!r})]"
        signature.append(
            f"{p['name']}: {hint}"
            if p["required"]
            else f"{p['name']}: {hint} | None = None"
        )
    args_dict = ", ".join(f'"{p["name"]}": {p["name"]}' for p in tool["params"])
    doc = tool["description"].replace('"""', "") or f"Execute {tool['name']}."
    polling = tool["handler"] == "http" and tool["config"].get("polling")
    meta = ', meta={"mcp-generator.dev/background": True}' if polling else ""
    if polling:
        context_name = "mcp_context"
        while any(p["name"] == context_name for p in tool["params"]):
            context_name += "_"
        signature.insert(0, f"{context_name}: Context")
    lines = [
        f"@mcp.tool(name={tool['name']!r}{meta})",
        f"{'async ' if polling else ''}def tool_{index}_{tool['function_name']}({', '.join(signature)}) -> Any:",
        f"    {doc!r}",
        *checks,
        f"    values = {{{args_dict}}}",
    ]
    call = HANDLERS[tool["handler"]]
    config = tool["config"]
    if tool["handler"] == "http":
        config = {**config, "response_keys": parse_path(config["response_path"])}
    if polling:
        options = dict(polling)
        for key in ("id_path", "status_path", "progress_path"):
            options[key] = parse_path(options[key]) if options[key] else None
        config["polling"] = options
        lines.append(f"    return await _poll_call({config!r}, values, {context_name})")
        return "\n".join(lines)
    if tool["handler"] == "sql":
        statement, _ = compile_select(config)
        config = {
            **config,
            "sql": statement,
            "address": "${ENV:" + config["source"] + "}",
        }
    lines.append(f"    return {call}({config!r}, values)")
    return "\n".join(lines)


def _server_source(spec: dict[str, Any]) -> str:
    functions = "\n\n\n".join(
        _function(t, i) for i, t in enumerate(spec["tools"]) if t["handler"] != "proxy"
    )
    routes = {
        t["name"]: dict(t["config"], description=t["description"])
        for t in spec["tools"]
        if t["handler"] == "proxy"
    }
    return templates.get_template("server.py.j2").render(
        http=spec["transport"] == "streamable-http",
        polling=any(
            t["handler"] == "http" and t["config"].get("polling") for t in spec["tools"]
        ),
        routes=repr(routes) if routes else "",
        proxy_source=Path(__file__)
        .with_name("proxy_runtime.py")
        .read_text(encoding="utf-8")
        if routes
        else "",
        sql_source=Path(__file__)
        .with_name("sql_runtime.py")
        .read_text(encoding="utf-8")
        if any(t["handler"] == "sql" for t in spec["tools"])
        else "",
        functions=functions,
        name=repr(spec["name"]),
        host=repr(spec["host"]),
        port=spec["port"],
        transport=repr(spec["transport"]),
    )


def generate_project(raw: Any) -> GeneratedProject:
    spec = validate_spec(raw)
    source = _server_source(spec)
    config = {
        "mcpServers": {spec["slug"]: {"command": "python", "args": ["server.py"]}}
    }
    if spec["transport"] != "stdio":
        config["mcpServers"][spec["slug"]] = {
            "url": f"http://{spec['host']}:{spec['port']}/mcp",
            "transport": "streamable_http",
        }
    run_hint = (
        "python server.py"
        if spec["transport"] == "stdio"
        else f"python server.py  # endpoint: http://{spec['host']}:{spec['port']}/mcp"
    )
    readme = (
        f"""# {spec["name"]}

{spec["description"]}

由 MCP Server Generator 生成，包含 {len(spec["tools"])} 个工具。

## 运行

需要 Python 3.10+：

    python -m venv .venv
    # macOS / Linux
    source .venv/bin/activate
    # Windows PowerShell 请改用 .\\.venv\\Scripts\\Activate.ps1
    python -m pip install -r requirements.txt
    {run_hint}

## 接入客户端

stdio 模式可将 mcp-config.json 中的 command 和 server.py 改为虚拟环境 Python 与服务脚本的绝对路径。HTTP 模式请先启动服务，再使用配置中的地址。

## 继续编辑

安装 MCP Server Generator 后，在本目录运行 `mcp-generator-web --project .` 查看规格快照。也可以在生成器里导入 `server-spec.json`。修改后从「预览 → 下载规格」保存新规格，再运行 `mcp-generate server-spec.json -o ../next-build` 生成到新目录。手动修改的 Python 代码不会反写到规格。

## Tools

"""
        + "\n".join(
            f"- {t['name']}：{t['description'] or '无描述'}" for t in spec["tools"]
        )
        + "\n"
    )
    public_spec = json.loads(json.dumps(spec))
    for tool in public_spec["tools"]:
        tool.pop("function_name", None)
    drivers = {
        DRIVERS[t["config"]["engine"]] for t in spec["tools"] if t["handler"] == "sql"
    }
    packages = ["mcp>=2.3,<3", "jsonschema>=4.20,<5", *sorted(drivers - {""})]
    if any(t["handler"] == "proxy" for t in spec["tools"]):
        readme += """
## MCP 聚合

仅公开已选择的工具。服务启动和列工具无需连接上游，每次执行只连接对应的 HTTP 或 SSE 服务，不自动重试。请使用可信上游，并在进程环境设置 .env.example 中的变量。上游变更后需重新读取并导出。工具参数和结果会在本服务与上游之间传输。
"""
    if any(t["config"].get("polling") for t in spec["tools"]):
        readme += """
## HTTP 异步任务

提交一次后按任务 ID 查询，成功时返回最后一次响应处理结果。请让客户端为长调用预留足够的等待时间。取消或超时时，如已获得 ID 且配置了取消路径，会尝试发送一次 DELETE。远程执行状态需向业务端确认，避免重复提交。
"""
    if drivers:
        readme += """
## 数据库查询

使用只读账号，运行前设置 .env.example 列出的环境变量。SQLite 填现有文件的绝对路径，容器内请挂载只读文件。网络数据库填 postgresql://user:password@host:5432/db 或 mysql://user:password@host:3306/db，账号和密码中的特殊字符需 URL 编码。仅连接可信数据库，只运行已审查的查询。结果 rows 已按工具配置脱敏，truncated 表示达到返回上限且还有更多行。
"""
    files = {
        "server.py": source,
        "requirements.txt": "\n".join(packages) + "\n",
        "README.md": readme,
        "mcp-config.json": json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        "server-spec.json": json.dumps(public_spec, ensure_ascii=False, indent=2)
        + "\n",
        ".gitignore": ".venv/\n__pycache__/\n*.py[cod]\n.env\n",
    }
    compose = {"build": ".", "stdin_open": True}
    if spec["transport"] == "streamable-http":
        port = spec["port"]
        compose = {
            "build": ".",
            "ports": [f"127.0.0.1:{port}:{port}"],
            "environment": {"MCP_BIND_HOST": "0.0.0.0"},
        }
    import yaml

    files["docker-compose.yml"] = yaml.safe_dump({"services": {"server": compose}})
    files[".dockerignore"] = (
        "*\n!server.py\n!requirements.txt\n!wheels/\n!wheels/*.whl\n"
    )
    keys = sorted(set(re.findall(r"\$\{ENV:([A-Za-z_]\w*)\}", source)))
    files[".env.example"] = "".join(k + "=\n" for k in keys)
    files["pyproject.toml"] = (
        f'[project]\nname = "{spec["slug"]}"\nversion = "0.1.0"\nrequires-python = ">=3.10"\ndependencies = {json.dumps(packages)}\n'
    )
    files["Dockerfile"] = (
        'FROM python:3.12-slim\nWORKDIR /app\nCOPY requirements.txt .\nRUN --mount=type=bind,target=/build if [ -d /build/wheels ]; then pip install --no-cache-dir --no-index --find-links=/build/wheels -r requirements.txt; else pip install --no-cache-dir -r requirements.txt; fi\nCOPY --chown=65534:65534 server.py .\nUSER 65534\nCMD ["python","server.py"]\n'
    )
    expected = sorted(t["name"] for t in spec["tools"])
    files["tests/test_server.py"] = (
        "import unittest, asyncio, server\nclass Smoke(unittest.TestCase):\n    def test_tools(self):\n        self.assertEqual({t.name for t in asyncio.run(server.mcp.list_tools())},"
        + f"set({expected!r})"
        + ")\n"
    )
    files["README.md"] += (
        "\n运行前请将 .env.example 中的变量设置到进程环境。用 python -m unittest discover -s tests 测试。\n"
    )
    files["README.md"] += (
        "\nHTTP 工具默认返回 status 和 data。字段路径从此对象开始，先提取路径，再限制数组条数并筛选字段。\n"
    )
    return GeneratedProject(spec["slug"], files)
