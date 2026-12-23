import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch
from generator import SpecError, generate_project
from mcp.server.mcpserver.exceptions import ToolError


def project(**overrides):
    opts = {
        "poll_path": "/jobs/{task_id}",
        "progress_path": "$.progress",
        "cancel_path": "/jobs/{task_id}",
    }
    opts.update(overrides)
    config = dict(
        method="POST",
        url="https://shop.example/reports",
        response_path="$.data.items",
        polling=opts,
    )
    params = [dict(name="mcp_context", type="integer")]
    return generate_project(
        dict(
            name="Report",
            tools=[dict(name="reports", handler="http", config=config, params=params)],
        )
    )


class Polling(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.files = project().files
        self.scope = {"__name__": "test"}
        exec(self.files["server.py"], self.scope)
        self.call = self.scope["tool_0_reports"]
        self.ctx = AsyncMock()

    async def test_metadata_and_roundtrip(self):
        tool = (await self.scope["mcp"].list_tools())[0]
        self.assertEqual(set(tool.input_schema["properties"]), {"mcp_context"})
        self.assertTrue(tool.meta["mcp-generator.dev/background"])
        self.assertEqual(
            self.files["server.py"],
            generate_project(json.loads(self.files["server-spec.json"])).files[
                "server.py"
            ],
        )

    async def test_submit_once_and_track(self):
        request = AsyncMock(
            side_effect=[
                (202, dict(task_id="a/b ?")),
                (200, dict(status="running", progress=42)),
                (200, dict(status="DONE", items=[1, 2])),
            ]
        )
        self.scope["_task_request"] = request
        with patch("anyio.sleep", new_callable=AsyncMock):
            self.assertEqual(await self.call(self.ctx, 7), [1, 2])
        self.ctx.report_progress.assert_awaited_once_with(42, 100, "业务端处理中")
        self.assertEqual(
            [c.args[1] for c in request.await_args_list], ["POST", "GET", "GET"]
        )
        self.assertEqual(
            request.await_args_list[1].args[2], "https://shop.example/jobs/a%2Fb%20%3F"
        )
        self.assertEqual(
            json.loads(request.await_args_list[0].args[3]), {"mcp_context": 7}
        )

    async def test_cancel(self):
        started = asyncio.Event()
        methods = []

        async def send(client, method, url, data=None):
            methods.append(method)
            if method == "POST":
                return 202, dict(task_id=0)
            if method == "GET":
                started.set()
                await asyncio.Event().wait()

        self.scope["_task_request"] = send
        task = asyncio.create_task(self.call(self.ctx, 1))
        await asyncio.wait_for(started.wait(), 3)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(methods, ["POST", "GET", "DELETE"])

    async def test_failure_and_timeout(self):
        for response, expected, methods in [
            (
                (200, dict(status="failed", password="private")),
                "业务端",
                ["POST", "GET"],
            ),
            ((200, {}), "状态路径", ["POST", "GET"]),
            (TimeoutError("private"), "超时", ["POST", "GET", "DELETE"]),
        ]:
            request = AsyncMock(
                side_effect=[(202, dict(task_id="safe")), response, None]
            )
            self.scope["_task_request"] = request
            with self.assertRaisesRegex(ToolError, expected) as raised:
                await self.call(self.ctx, 1)
            self.assertNotIn("private", str(raised.exception))
            self.assertEqual([c.args[1] for c in request.await_args_list], methods)

    def test_invalid_options(self):
        for opts in [
            dict(interval=0),
            dict(deadline=3601),
            dict(success="failed"),
            dict(status_path="status"),
            dict(poll_path="/jobs"),
            dict(poll_path="//bad/{task_id}"),
            dict(cancel_path="https://example.org/{task_id}"),
        ]:
            with self.subTest(opts=opts), self.assertRaises(SpecError):
                project(**opts)
