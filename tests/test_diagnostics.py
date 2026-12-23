import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from generator import generate_project
from mcp.server.mcpserver.exceptions import ToolError


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.config = dict(method="GET", url="https://example.org/{id}")
        project = generate_project(
            dict(
                name="Demo",
                tools=[dict(name="lookup", handler="http", config=self.config)],
            )
        )
        ns = {"__name__": "test"}
        exec(compile(project.files["server.py"], "server.py", "exec"), ns)
        self.call = ns["_http_call"]
        self.validate = ns["_validate_param"]

    def test_missing_variables_prevent_http(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch("urllib.request.urlopen") as send,
        ):
            with self.assertRaisesRegex(ToolError, r"^\[PLACEHOLDER\] id$"):
                self.call(self.config, {})
            self.config["headers"] = {"Authorization": "Bearer ${ENV:ACCESS_KEY}"}
            with self.assertRaisesRegex(ToolError, r"^\[ENV\] ACCESS_KEY$"):
                self.call(self.config, {"id": 42})
            send.assert_not_called()

    def test_upstream_does_not_expose_secrets(self):
        cases = [
            (
                HTTPError("https://example.org/private", 401, "secret", {}, None),
                r"^\[HTTP\] 401 GET$",
            ),
            (URLError("secret"), r"^\[NETWORK\] 上游服务无法连接$"),
            (TimeoutError("secret"), r"^\[NETWORK\] 请求超时$"),
        ]
        for cause, message in cases:
            with (
                patch("urllib.request.urlopen", side_effect=cause),
                self.assertRaisesRegex(ToolError, message),
            ):
                self.call(self.config, {"id": "private"})

    def test_parameter_reports_path_only(self):
        with self.assertRaisesRegex(ToolError, r"^\[PARAM\] data\[0\]$"):
            self.validate(
                "data", ["private"], {"type": "array", "items": {"type": "integer"}}
            )
