import unittest
from pathlib import Path
from generator import generate_project
from importers import parse
from nested import normalize
from app import app
from runtime import CLIENT

DOC = (Path(__file__).resolve().parents[1] / "examples/orders.yaml").read_text()


class NestedTests(unittest.TestCase):
    def test_roundtrip(self):
        spec, warnings = parse(DOC)
        self.assertFalse(warnings)
        files = generate_project(spec).files
        result, _ = parse(files["server-spec.json"])
        self.assertEqual(result, spec)
        params = result["tools"][0]["params"]
        self.assertEqual([p["name"] for p in params], ["items", "delivery"])
        line = params[0]["schema"]["items"]
        self.assertEqual(line["properties"]["sku"]["enum"], ["COFFEE", "TEA"])
        self.assertEqual(line["properties"]["quantity"]["minimum"], 1)
        compile(files["server.py"], "server.py", "exec")

    def test_cycle(self):
        with self.assertRaisesRegex(ValueError, "递归"):
            parse(
                DOC.replace(
                    "type: integer, minimum: 1", "$ref: '#/components/schemas/Line'"
                )
            )

    def test_conflict(self):
        with self.assertRaisesRegex(ValueError, "冲突"):
            normalize(
                {
                    "allOf": [
                        {"properties": {"x": {"type": t}}}
                        for t in ("string", "integer")
                    ]
                }
            )

    def test_no_remote_refs(self):
        with self.assertRaises(ValueError):
            normalize({"type": "array", "items": {"$ref": "https://example.org"}})

    @unittest.skipUnless(
        (CLIENT / "connections.py").exists(), "sibling client required"
    )
    def test_runtime(self):
        spec, _ = parse(DOC)
        c = app.test_client()
        self.addCleanup(c.post, "/api/runtime", json={"stop": True})
        self.assertTrue(c.post("/api/runtime", json=spec).json["ok"])
        params = c.post("/api/tools").json["tools"][0]["input_schema"]["properties"]
        self.assertEqual(params["items"]["items"]["required"], ["sku", "quantity"])
        source = generate_project(spec).files["server.py"]
        runtime = {"__name__": "test"}
        exec(compile(source, "server.py", "exec"), runtime)
        with self.assertRaisesRegex(ValueError, r"items\[0\].quantity"):
            runtime["_check"]("items", [dict(sku="TEA", quantity=0)], params["items"])
