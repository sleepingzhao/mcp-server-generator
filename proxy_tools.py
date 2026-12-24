"""Discover a trusted MCP upstream and pin the definitions selected for export."""

import asyncio
import json
import os
import re

import anyio
from flask import Blueprint, request
from jsonschema import Draft202012Validator, SchemaError
from mcp.types import PaginatedRequestParams

if __package__:
    from .proxy_runtime import check_endpoint, upstream_error, upstream_session
else:
    from proxy_runtime import check_endpoint, upstream_error, upstream_session

api = Blueprint("proxy", __name__)
VARIABLE = re.compile(r"\$\{ENV:([A-Za-z_][A-Za-z0-9_]*)\}")


def connection_options(data):
    source = data.get("source")
    if not isinstance(source, str) or not re.fullmatch(
        r"[A-Za-z][A-Za-z0-9_-]{0,31}", source
    ):
        raise ValueError("服务别名以英文字母开头，可含数字、下划线和短横线，最多 32 位")
    transport = data.get("transport", "streamable_http")
    if transport not in ("streamable_http", "sse"):
        raise ValueError("请选择 Streamable HTTP 或 SSE")
    url = data.get("url")
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError("请填写服务地址")
    if not VARIABLE.fullmatch(url):
        check_endpoint(url)
        if "{" in url or "}" in url:
            raise ValueError("地址可使用单独的环境变量")
    token = data.get("token", "")
    if not isinstance(token, str) or (token and not VARIABLE.fullmatch(token)):
        raise ValueError("Bearer Token 仅支持环境变量引用")
    timeout = str(data.get("timeout", 15))
    if not re.fullmatch(r"[0-9]{1,2}", timeout) or not 1 <= int(timeout) <= 60:
        raise ValueError("代理超时应为 1–60 秒")
    return dict(
        source=source, transport=transport, url=url, token=token, timeout=int(timeout)
    )


def check_schema(schema):
    if not isinstance(schema, dict) or len(json.dumps(schema)) > 262144:
        raise ValueError("单个工具的 Schema 格式不正确或超过 256 KiB")
    pending = [schema]
    while pending:
        obj = pending.pop()
        if isinstance(obj, dict):
            for key in ("$ref", "$dynamicRef", "$recursiveRef"):
                if isinstance(obj.get(key), str) and not obj[key].startswith("#"):
                    raise ValueError("工具 Schema 仅支持本地引用")
            pending.extend(obj.values())
        elif isinstance(obj, list):
            pending.extend(obj)
    try:
        Draft202012Validator.check_schema(schema)
    except (SchemaError, RecursionError):
        raise ValueError("工具 Schema 无效") from None
    return schema


def proxy_options(data):
    config = connection_options(data)
    name = data.get("upstream")
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", name):
        raise ValueError("上游工具名无效")
    output = data.get("output_schema")
    return dict(
        config,
        upstream=name,
        input_schema=check_schema(data.get("input_schema")),
        output_schema=check_schema(output) if output is not None else None,
    )


async def discover(url, transport, token, timeout):
    result = []
    seen = set()
    cursors = set()
    with anyio.fail_after(timeout):
        async with upstream_session(url, transport, token, timeout) as session:
            params = None
            for _ in range(50):
                page = await session.list_tools(params=params)
                for tool in page.tools:
                    if tool.name in seen:
                        continue
                    seen.add(tool.name)
                    result.append(
                        dict(
                            upstream=tool.name,
                            description=tool.description or "",
                            input_schema=tool.input_schema,
                            output_schema=tool.output_schema,
                        )
                    )
                    if len(result) > 500:
                        return result[:500], True
                if not page.next_cursor:
                    return result, False
                if page.next_cursor in cursors:
                    return result, True
                cursors.add(page.next_cursor)
                params = PaginatedRequestParams(cursor=page.next_cursor)
    return result, True


@api.post("/api/proxy/discover")
def catalog():
    data = request.get_json()
    if not isinstance(data, dict):
        raise ValueError("需要上游服务配置")
    config = connection_options(data)
    profile = data.get("profile")
    values = data.get("values", {})
    if profile not in ("DEV", "TEST", "PROD") or not isinstance(values, dict):
        raise ValueError("请选择调试环境")

    def resolve(text):
        match = VARIABLE.fullmatch(text)
        if not match:
            return text
        key = match[1]
        value = values.get(key) or os.environ.get(f"MCP_{profile}_{key}")
        if not isinstance(value, str) or not value or len(value) > 16384:
            raise ValueError("请填写当前环境变量 " + key)
        return value

    url, token = resolve(config["url"]), resolve(config["token"])
    check_endpoint(url)
    try:
        tools, truncated = asyncio.run(
            discover(url, config["transport"], token, config["timeout"])
        )
    except Exception as exc:
        raise ValueError(
            upstream_error(exc) or "无法读取上游工具，请检查地址、传输方式和访问权限"
        ) from None
    for tool in tools:
        try:
            proxy_options({**config, **tool})
        except ValueError as exc:
            tool["error"] = str(exc)
    return dict(ok=True, tools=tools, truncated=truncated)
