"""Generate runnable Python MCP server projects from a declarative specification."""

from __future__ import annotations

import json
import keyword
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, ValidationError

if __package__:
    from .nested import normalize
    from .response_rules import response_options
    from .polling import polling_options
    from .proxy_tools import proxy_options
    from .sql_tools import sql_options
else:
    from nested import normalize
    from response_rules import response_options
    from polling import polling_options
    from proxy_tools import proxy_options
    from sql_tools import sql_options


class Settings(BaseModel):
    port: int = Field(default=8000, ge=1, le=65535)
    host: str = Field(default="127.0.0.1", min_length=1)


IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
TOOL_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
TYPE_MAP = {
    "string": "str",
    "integer": "int",
    "number": "float",
    "boolean": "bool",
    "array": "list[Any]",
    "object": "dict[str, Any]",
}


class SpecError(ValueError):
    """Raised when a project specification is invalid."""


@dataclass(frozen=True)
class GeneratedProject:
    slug: str
    files: dict[str, str]


def _identifier(value: Any, label: str) -> str:
    value = str(value or "").strip()
    if not IDENTIFIER.fullmatch(value) or keyword.iskeyword(value):
        raise SpecError(f"{label} 必须是合法的 Python 标识符")
    return value


def _json_object(value: Any, label: str) -> dict[str, Any]:
    if value in (None, ""):
        return {}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise SpecError(f"{label} 不是合法 JSON: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise SpecError(f"{label} 必须是 JSON 对象")
    return value


def _json_array(value: Any, label: str) -> list[Any]:
    if value in (None, ""):
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise SpecError(f"{label} 不是合法 JSON: {exc.msg}") from exc
    if not isinstance(value, list):
        raise SpecError(f"{label} 必须是 JSON 数组")
    return value


def validate_spec(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise SpecError("请求必须是 JSON 对象")
    try:
        settings = Settings.model_validate(raw)
    except ValidationError as e:
        raise SpecError("Host 或端口无效") from e
    name = str(raw.get("name") or "").strip()
    if not name or len(name) > 80:
        raise SpecError("项目名称不能为空且不能超过 80 字符")
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "mcp-server"
    package = _identifier(raw.get("package") or slug.replace("-", "_"), "包名")
    transport = raw.get("transport", "stdio")
    if transport not in ("stdio", "streamable-http"):
        raise SpecError("transport 仅支持 stdio 或 streamable-http")
    tools = raw.get("tools")
    if not isinstance(tools, list) or not tools:
        raise SpecError("至少需要定义一个 Tool")
    if len(tools) > 500:
        raise SpecError("单个项目最多支持 500 个 Tools")
    sources = {}
    upstreams = {}
    seen_tools, clean_tools = set(), []
    for index, tool in enumerate(tools, 1):
        if not isinstance(tool, dict):
            raise SpecError(f"Tool #{index} 格式错误")
        tool_name = str(tool.get("name") or "").strip()
        if not TOOL_NAME.fullmatch(tool_name):
            raise SpecError(f"Tool #{index} 名称只能包含字母、数字、点、短横线和下划线")
        if tool_name in seen_tools:
            raise SpecError(f"Tool 名称重复: {tool_name}")
        seen_tools.add(tool_name)
        function_name = _identifier(
            tool_name.replace("-", "_").replace(".", "_"), f"Tool {tool_name} 函数名"
        )
        handler = tool.get("handler", "static")
        if handler not in ("static", "http", "command", "sql", "proxy"):
            raise SpecError(f"Tool {tool_name} 的处理器类型无效")
        params = tool.get("params") or []
        if not isinstance(params, list):
            raise SpecError(f"Tool {tool_name} 的参数必须是数组")
        seen_params, clean_params = set(), []
        for p in params:
            if not isinstance(p, dict):
                raise SpecError(f"Tool {tool_name} 存在无效参数")
            p_name = _identifier(p.get("name"), f"Tool {tool_name} 参数名")
            if p_name in seen_params:
                raise SpecError(f"Tool {tool_name} 参数重复: {p_name}")
            seen_params.add(p_name)
            p_type = p.get("type", "string")
            if p_type not in TYPE_MAP:
                raise SpecError(f"参数 {p_name} 类型无效")
            required = bool(p.get("required", True))
            enum = p.get("enum", [])
            if not isinstance(enum, list) or not all(
                type(x) in (int, str, bool) for x in enum
            ):
                raise SpecError("enum 需要字符串、整数或布尔值数组")
            if p_name.startswith("_") or p_name in (
                "model_config",
                "model_dump",
                "model_validate",
            ):
                raise SpecError(f"参数 {p_name} 为保留名")
            extra = {}
            if p.get("schema") is not None:
                schema = normalize(p["schema"])
                if schema.get("type") != p_type or p_type not in ("object", "array"):
                    raise SpecError(f"参数 {p_name} 类型与嵌套模型不一致")
                extra["schema"] = schema
            clean_params.append(
                {
                    "name": p_name,
                    "type": p_type,
                    "description": str(p.get("description") or ""),
                    "required": required,
                    "enum": enum,
                    **extra,
                }
            )
        config = tool.get("config") or {}
        if not isinstance(config, dict):
            raise SpecError(f"Tool {tool_name} 配置格式错误")
        if handler == "http":
            method, url = (
                str(config.get("method") or "GET").upper(),
                str(config.get("url") or "").strip(),
            )
            if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
                raise SpecError(f"Tool {tool_name} HTTP 方法无效")
            check_url = re.sub(
                r"^\$\{ENV:[A-Za-z_]\w*\}(?=/|$)", "https://variable.invalid", url
            )
            if (
                not check_url.startswith(("http://", "https://"))
                or not urlsplit(check_url).hostname
                or urlsplit(check_url).username is not None
            ):
                raise SpecError(f"Tool {tool_name} 需要有效的 HTTP URL")
            params_mode = str(config.get("params_mode") or "auto")
            if params_mode not in ("auto", "query", "body", "none"):
                raise SpecError("HTTP 参数放置方式无效")
            response_mode = str(config.get("response_mode") or "auto")
            if response_mode not in ("auto", "json", "text"):
                raise SpecError("HTTP 响应模式无效")
            timeout = int(config.get("timeout") or 30)
            if not 1 <= timeout <= 300:
                raise SpecError("HTTP 超时必须在 1 到 300 秒之间")
            try:
                polling = polling_options(config.get("polling"))
            except ValueError as exc:
                raise SpecError(f"Tool {tool_name} · {exc}") from exc
            if polling and (method == "DELETE" or response_mode == "text"):
                raise SpecError("异步任务不支持 DELETE 提交或纯文本响应")
            config = {
                "polling": polling,
                "method": method,
                "url": url,
                "headers": _json_object(config.get("headers"), "Headers"),
                "query": _json_object(config.get("query"), "Query"),
                "body": _json_object(config.get("body"), "Body"),
                "params_mode": params_mode,
                "response_mode": response_mode,
                **response_options(config),
                "timeout": timeout,
            }
        elif handler == "proxy":
            if clean_params:
                raise SpecError("代理参数由上游 Schema 定义")
            try:
                config = proxy_options(config)
            except ValueError as exc:
                raise SpecError(f"Tool {tool_name} · {exc}") from exc
            target = tuple(config[k] for k in ("transport", "url", "token"))
            if upstreams.setdefault(config["source"], target) != target:
                raise SpecError("同名上游服务必须使用相同的地址、协议和凭据变量")
        elif handler == "sql":
            try:
                config = sql_options(config, clean_params)
            except ValueError as exc:
                raise SpecError(f"Tool {tool_name} · {exc}") from exc
            if (
                sources.setdefault(config["source"], config["engine"])
                != config["engine"]
            ):
                raise SpecError("同名数据源必须使用相同的数据库类型")
        elif handler == "command":
            executable = str(config.get("executable") or "").strip()
            if not executable:
                raise SpecError(f"Tool {tool_name} 缺少可执行命令")
            args = _json_array(config.get("args"), "命令参数")
            if not all(isinstance(x, str) for x in args):
                raise SpecError("命令参数必须全部是字符串")
            timeout = int(config.get("timeout") or 30)
            if not 1 <= timeout <= 600:
                raise SpecError("命令超时必须在 1 到 600 秒之间")
            env = _json_object(config.get("env"), "命令环境变量")
            if not all(
                isinstance(k, str) and isinstance(v, str) for k, v in env.items()
            ):
                raise SpecError("命令环境变量的键和值必须是字符串")
            allowed_exit_codes = _json_array(
                config.get("allowed_exit_codes", [0]), "允许的退出码"
            )
            if not allowed_exit_codes or not all(
                isinstance(x, int) for x in allowed_exit_codes
            ):
                raise SpecError("允许的退出码必须是非空整数数组")
            config = {
                "executable": executable,
                "args": args,
                "timeout": timeout,
                "cwd": str(config.get("cwd") or "").strip(),
                "env": env,
                "stdin": str(config.get("stdin") or ""),
                "allowed_exit_codes": allowed_exit_codes,
            }
        else:
            config = {"response": config.get("response", {"ok": True})}
        clean_tools.append(
            {
                "name": tool_name,
                "function_name": function_name,
                "description": str(tool.get("description") or ""),
                "handler": handler,
                "params": sorted(clean_params, key=lambda p: not p["required"]),
                "responses": tool.get("responses", {}),
                "config": config,
            }
        )
    if sources:
        for tool in clean_tools:
            if tool["handler"] == "sql":
                continue
            refs = re.findall(r"\$\{ENV:([A-Za-z_]\w*)\}", json.dumps(tool["config"]))
            if sources.keys() & set(refs):
                raise SpecError(
                    "请使用独立的数据源变量，避免在其他处理器中暴露连接地址"
                )
    return {
        "name": name,
        "slug": slug,
        "package": package,
        "description": str(raw.get("description") or "Generated MCP server"),
        "transport": transport,
        **settings.model_dump(),
        "tools": clean_tools,
    }
