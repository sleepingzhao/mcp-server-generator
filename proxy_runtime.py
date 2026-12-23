"""Transport shared by discovery and the self-contained exported server."""

from contextlib import AsyncExitStack, asynccontextmanager
from urllib.parse import urlsplit

import httpx2 as httpx
from mcp import ClientSession
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamable_http_client


def check_endpoint(url):
    try:
        target = urlsplit(url)
        if (
            target.scheme in ("http", "https")
            and target.hostname
            and target.username is None
            and not target.query
            and not target.fragment
            and (target.port is None or target.port > 0)
            and not any(c.isspace() for c in url)
            and "\\" not in url
        ):
            return
    except (ValueError, TypeError):
        pass
    raise ValueError(
        "请使用 HTTP 或 HTTPS 地址，凭据请通过环境变量传入，地址中不能包含查询参数"
    )


def _client(**kwargs):
    return httpx.AsyncClient(**kwargs, follow_redirects=False, trust_env=False)


@asynccontextmanager
async def upstream_session(url, transport, token, timeout):
    check_endpoint(url)
    headers = {"Authorization": "Bearer " + token} if token else {}
    async with AsyncExitStack() as stack:
        if transport == "sse":
            channel = sse_client(
                url,
                headers=headers,
                timeout=timeout,
                sse_read_timeout=timeout,
                httpx_client_factory=_client,
            )
        else:
            http = await stack.enter_async_context(
                _client(headers=headers, timeout=timeout)
            )
            channel = streamable_http_client(url, http_client=http)
        read, write, *_ = await stack.enter_async_context(channel)
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        yield session


def upstream_error(exc):
    # Avoid forwarding request details, token-bearing headers or transport traces.
    for error in getattr(exc, "exceptions", []):
        detail = upstream_error(error)
        if detail:
            return detail
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "上游超时，请先确认是否已执行，避免重复提交"
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return (
            f"上游 HTTP {status}，请检查凭据和访问权限"
            if status in (401, 403)
            else f"上游 HTTP {status}，请检查地址和传输方式"
        )
    if isinstance(exc, httpx.ConnectError):
        return "无法连接上游，请检查服务状态和地址"
    return None
