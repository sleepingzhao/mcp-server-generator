import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from app import app, read_project
from cli import main


class GeneratorCLI(unittest.TestCase):
    def invoke(self, *args, text="", code=0):
        output = io.StringIO()
        stream = io.TextIOWrapper(io.BytesIO(text.encode()))
        with patch("sys.stdin", stream), redirect_stdout(output):
            self.assertEqual(main(list(args)), code, output.getvalue())
        return json.loads(output.getvalue())

    def test_check_and_select(self):
        spec = self.invoke("--example")
        spec["tools"].append({"name": "second"})
        raw = json.dumps(spec)
        result = self.invoke("-", "--tool", "second", "--check", "--json", text=raw)
        self.assertEqual(result["tools"], ["second"])
        self.assertNotIn("output", result)
        self.assertFalse(
            self.invoke(
                "-", "--tool", "missing", "--check", "--json", text=raw, code=2
            )["ok"]
        )

    def test_project_round_trip_and_no_overwrite(self):
        spec = self.invoke("--example")
        spec["tools"][0]["config"]["response"]["epsilon"] = 1e-7
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "output"
            result = self.invoke("-", "-o", str(root), "--json", text=json.dumps(spec))
            self.assertIn("server-spec.json", result["files"])
            expected = read_project(root)
            self.assertEqual(
                expected, self.invoke(str(root / "server-spec.json"), "--spec")
            )
            self.assertIsInstance(
                expected["tools"][0]["config"]["response"]["epsilon"], float
            )
            self.assertFalse(
                self.invoke(
                    "-", "-o", str(root), "--json", text=json.dumps(spec), code=2
                )["ok"]
            )
            self.assertEqual(read_project(root), expected)

    def test_openapi(self):
        path = Path(__file__).resolve().parents[1] / "examples/orders.yaml"
        self.assertEqual(
            self.invoke(str(path), "--check", "--json")["tools"], ["quote_order"]
        )

    def test_validation_failure_no_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "invalid"
            result = self.invoke(
                "-",
                "-o",
                str(root),
                "--json",
                text='{"name":"oops","tools":[]}',
                code=2,
            )
            self.assertFalse(result["ok"])
            self.assertFalse(root.exists())
            self.assertFalse(self.invoke("--json", code=2)["ok"])

    def test_web_snapshot_escaped(self):
        spec = self.invoke("--example")
        spec["description"] = '"><script>alert(1)</script>'
        with patch.dict(app.config, STARTUP_SPEC=spec):
            r = app.test_client().get("/")
            self.assertNotIn(b"<script>alert(1)", r.data)
            self.assertIn(b"data-project=", r.data)
            self.assertIn("no-store", r.headers["Cache-Control"])
