import asyncio
import json
import os
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import AsyncMock, patch

from mcp.types import CallToolResult, Tool
from mcp.server.mcpserver.exceptions import ToolError
from app import app
from generator import SpecError, generate_project
from proxy_tools import discover

SCHEMA = {
    "type": "object",
    "properties": {"order-id": {"type": "integer"}},
    "required": ["order-id"],
    "additionalProperties": False,
}


def proxy(source="orders", **opts):
    cfg = dict(
        source=source,
        transport="streamable_http",
        url="https://example.org/mcp",
        upstream="lookup",
        input_schema=SCHEMA,
    )
    cfg.update(opts)
    return dict(name=source + "_lookup", handler="proxy", config=cfg)


def server(*tools, env=None):
    files = generate_project({"name": "Sample", "tools": list(tools)}).files
    scope = {"__name__": "sample", "_runtime_env": env or {}}
    exec(files["server.py"], scope)
    return scope, files


class Aggregation(TestCase):
    def test_alias_routing_no_implicit_tools(self):
        scope, files = server(
            proxy(),
            proxy("ship", transport="sse", url="${ENV:SHIP}", token="${ENV:TOKEN}"),
            dict(name="local", handler="static", config=dict(response="ok")),
            env=dict(SHIP="https://example.org/sse", TOKEN="temp-only"),
        )
        self.assertNotIn("temp-only", "".join(files.values()))
        self.assertEqual(files[".env.example"], "SHIP=\nTOKEN=\n")
        self.assertEqual(
            generate_project(json.loads(files["server-spec.json"])).files["server.py"],
            files["server.py"],
        )
        m = scope["mcp"]
        result = CallToolResult(content=[], structured_content={"receipt": 54})
        session = AsyncMock()
        session.call_tool.return_value = result

        @asynccontextmanager
        async def connect(url, transport, token, timeout):
            self.assertEqual(
                (url, transport, token), ("https://example.org/sse", "sse", "temp-only")
            )
            yield session

        scope["upstream_session"] = connect

        async def check():
            items = {t.name: t for t in await m.list_tools()}
            self.assertEqual(set(items), {"local", "ship_lookup", "orders_lookup"})
            self.assertEqual(items["ship_lookup"].input_schema, SCHEMA)
            self.assertEqual(
                items["ship_lookup"].meta["mcp-generator.dev/origin"]["tool"], "lookup"
            )
            args = {"order-id": 12}
            self.assertIs(await m.call_tool("ship_lookup", args), result)
            with self.assertRaisesRegex(ToolError, "PARAM"):
                await m.call_tool("ship_lookup", {"order-id": "wrong"})
            with self.assertRaises(ToolError):
                await m.call_tool("lookup", args)
            context = SimpleNamespace(
                request_context=SimpleNamespace(meta={"mcp-generator.dev/hops": 4})
            )
            with self.assertRaisesRegex(ToolError, "循环"):
                await m.call_tool("ship_lookup", args, context)
            session.call_tool.assert_awaited_once_with(
                "lookup", args, meta={"mcp-generator.dev/hops": 1}
            )

        asyncio.run(check())

    def test_missing_variable_and_timeout(self):
        scope, _ = server(proxy(token="${ENV:TOKEN}"))
        with self.assertRaisesRegex(ToolError, "ENV"):
            asyncio.run(scope["mcp"].call_tool("orders_lookup", {"order-id": 2}))
        scope["_runtime_env"]["TOKEN"] = "private-value"

        @asynccontextmanager
        async def connect(*args):
            session = AsyncMock()
            session.call_tool.side_effect = TimeoutError("private-value")
            yield session

        scope["upstream_session"] = connect
        with self.assertRaisesRegex(ToolError, "超时") as err:
            asyncio.run(scope["mcp"].call_tool("orders_lookup", {"order-id": 2}))
        self.assertNotIn("private-value", str(err.exception))

    def test_bad_spec(self):
        for opts in [
            dict(transport="stdio"),
            dict(token="secret"),
            dict(url="https://user:pass@example.org/mcp"),
            dict(url="http://localhost/mcp?secret=test"),
            dict(timeout=0),
            dict(input_schema={"$ref": "https://example.org/remote"}),
        ]:
            with self.subTest(opts=opts), self.assertRaises(SpecError):
                server(proxy(**opts))
        other = proxy(url="https://other.example/mcp")
        other["name"] = "different"
        with self.assertRaisesRegex(SpecError, "同名上游"):
            server(proxy(), other)

    def test_discovery_profile(self):
        client = app.test_client()
        cfg = dict(
            profile="TEST",
            source="shop",
            url="${ENV:URL}",
            token="${ENV:AUTH}",
            values=dict(URL="https://example.org/mcp"),
        )
        with (
            patch.dict(os.environ, {"MCP_TEST_AUTH": "temp-only"}),
            patch("proxy_tools.discover", new_callable=AsyncMock) as read,
        ):
            read.return_value = ([dict(upstream="lookup", input_schema=SCHEMA)], False)
            response = client.post("/api/proxy/discover", json=cfg)
            self.assertTrue(response.json["ok"])
            self.assertNotIn("temp-only", response.text)
            read.assert_awaited_once_with(
                "https://example.org/mcp", "streamable_http", "temp-only", 15
            )
            read.side_effect = RuntimeError("temp-only")
            response = client.post("/api/proxy/discover", json=cfg)
            self.assertEqual(response.status_code, 400)
            self.assertNotIn("temp-only", response.text)

    def test_catalog_pages(self):
        session = AsyncMock()

        def page(name, cursor):
            return SimpleNamespace(
                tools=[Tool(name=name, input_schema=SCHEMA)], next_cursor=cursor
            )

        session.list_tools.side_effect = [
            page("first", "second-page"),
            page("second", None),
        ]

        @asynccontextmanager
        async def connect(*args):
            yield session

        with patch("proxy_tools.upstream_session", connect):
            rows, truncated = asyncio.run(
                discover("https://example.org/mcp", "streamable_http", "", 10)
            )
        self.assertEqual([r["upstream"] for r in rows], ["first", "second"])
        self.assertFalse(truncated)
        self.assertEqual(
            session.list_tools.call_args.kwargs["params"].cursor, "second-page"
        )
        session.call_tool.assert_not_awaited()
