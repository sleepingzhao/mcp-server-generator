import json
import runpy
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from mcp.server.mcpserver.exceptions import ToolError

from app import app
from generator import generate_project, validate_spec
from importers import parse
from response_rules import parse_path
from runtime import CLIENT

URL = "${ENV:API_BASE}/orders"
TOOL = {
    "name": "orders",
    "handler": "http",
    "config": {"url": URL, "headers": {"X-Key": "${ENV:KEY}"}},
}
BASE = {"name": "Demo", "tools": [TOOL]}


class Productivity(unittest.TestCase):
    def test_incremental(self):
        current = deepcopy(BASE)
        current["tools"] += [
            {"name": "local"},
            {"name": "same"},
            {"name": "conflict"},
        ]
        incoming = deepcopy(BASE)
        incoming["tools"][0]["description"] = "new"
        incoming["tools"][0]["config"]["headers"] = {}
        incoming["tools"] += [
            {"name": "added"},
            {"name": "same"},
            dict(TOOL, name="conflict"),
        ]
        data = (
            app.test_client()
            .post(
                "/api/import", json={"text": json.dumps(incoming), "current": current}
            )
            .json
        )
        self.assertEqual(
            [t["kind"] for t in data["plan"]],
            ["change", "add", "same", "replace", "local"],
        )
        self.assertEqual(data["plan"][0]["fields"], ["description", "config.headers"])
        self.assertNotIn("X-Key", str(data["plan"]))
        self.assertNotIn("local", str(data["spec"]))

    def test_openapi_variable_base(self):
        spec, _ = parse(
            json.dumps({"openapi": "3.1.0", "paths": {"/items": {"get": {}}}}),
            "${ENV:API_BASE}",
        )
        self.assertEqual(spec["tools"][0]["config"]["url"], "${ENV:API_BASE}/items")

    def test_invalid_options(self):
        for key, value in [
            ("response_limit", -1),
            ("response_limit", "1.5"),
            ("response_fields", [1]),
            ("response_path", "$.data[*]"),
            ("response_path", "$.x()"),
            ("response_path", "$[-1]"),
            ("response_path", "$" + ".x" * 65),
        ]:
            config = {**TOOL["config"], key: value}
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_spec(dict(BASE, tools=[dict(TOOL, config=config)]))

    def test_export_rules(self):
        config = dict(
            TOOL["config"],
            response_path='$.data["order.items"]',
            response_fields="id, ok",
            response_limit="1",
        )
        files = generate_project(dict(BASE, tools=[dict(TOOL, config=config)])).files
        self.assertEqual(files[".env.example"], "API_BASE=\nKEY=\n")
        spec, _ = parse(files["server-spec.json"])
        self.assertEqual(spec["tools"][0]["config"]["response_fields"], ["id", "ok"])
        with tempfile.TemporaryDirectory() as root:
            module = Path(root) / "server.py"
            module.write_text(files["server.py"], encoding="utf-8")
            ns = runpy.run_path(
                str(module),
                init_globals={
                    "_runtime_env": {"API_BASE": "https://example.org", "KEY": "dummy"}
                },
            )
        with patch("urllib.request.urlopen") as http:
            reply = http.return_value.__enter__.return_value
            reply.status = 200
            reply.read.return_value = b'{"order.items":[{"id":0,"ok":false,"private":"skip"},{"id":2,"ok":true}]}'
            self.assertEqual(ns["tool_0_orders"](), [{"id": 0, "ok": False}])
        pick = ns["_select_response"]
        payload = {"status": 200, "data": [{"key-x": None}]}
        self.assertIs(pick(payload, {}), payload)
        self.assertIsNone(
            pick(payload, {"response_keys": parse_path('$.data[0]["key-x"]')})
        )
        for bad in (
            {"response_keys": ["none"]},
            {"response_fields": ["absent"]},
            {"response_limit": 1},
        ):
            with self.assertRaisesRegex(ToolError, r"\[RESPONSE\]"):
                pick(payload, bad)

    @unittest.skipUnless(
        (CLIENT / "connections.py").exists(), "requires sibling client"
    )
    def test_temporary_env(self):
        c = app.test_client()
        self.addCleanup(c.post, "/api/runtime", json={"stop": True})
        spec = {
            "name": "Demo",
            "tools": [
                {"name": "info", "config": {"response": {"region": "${ENV:REGION}"}}}
            ],
        }
        with patch.dict("os.environ", MCP_TEST_REGION="fallback", REGION="host"):
            for supplied, expected in [
                ({}, "fallback"),
                ({"REGION": "override"}, "override"),
            ]:
                start = c.post(
                    "/api/runtime?env=TEST", json=dict(spec, runtimeValues=supplied)
                )
                self.assertTrue(start.json["ok"], start.json)
                call = c.post("/api/call", json={"name": "info"})
                self.assertIn(expected, str(call.json))
                self.assertNotIn(expected, str(c.get("/api/trace").json))
                self.assertNotIn(
                    expected,
                    str(
                        c.post(
                            "/api/preview", json=dict(spec, runtimeValues=supplied)
                        ).json
                    ),
                )
