import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from app import app
from generator import generate_project
from importers import parse
from runtime import CLIENT

DOC = """
openapi: 3.1.0
info: {title: Example}
servers: [{url: 'https://example.org/api'}]
components:
  schemas:
    User:
      type: object
      required: [age]
      properties:
        age: {type: integer}
        tags: {type: array}
paths:
  /users/{user-id}:
    parameters:
      - {in: path, name: user-id, schema: {type: string}}
    post:
      operationId: setUser
      parameters:
        - {in: query, name: sort, schema: {type: string, enum: [desc, asc]}}
        - {in: header, name: X-Mode, schema: {type: string}}
      requestBody:
        content:
          application/json:
            schema: {$ref: '#/components/schemas/User'}
"""


class Workflow(unittest.TestCase):
    def setUp(self):
        self.c = app.test_client()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(app.config.update, DATABASE=app.config["DATABASE"])
        app.config["DATABASE"] = str(Path(temp.name) / "db")

    def test_import_roundtrip(self):
        spec, warnings = parse(DOC)
        self.assertFalse(warnings)
        t = spec["tools"][0]
        self.assertEqual(t["config"]["headers"], {"X-Mode": "{X_Mode}"})
        self.assertEqual(t["config"]["url"], "https://example.org/api/users/{user_id}")
        self.assertEqual(
            [p["name"] for p in t["params"] if p["required"]], ["user_id", "age"]
        )
        self.assertEqual(t["params"][2]["enum"], ["desc", "asc"])
        files = generate_project(spec).files
        self.assertEqual(parse(files["server-spec.json"])[0], spec)
        archive = self.c.post("/api/download", json=spec)
        with zipfile.ZipFile(io.BytesIO(archive.data)) as z:
            self.assertIn("example/tests/test_server.py", z.namelist())

    def test_other_imports(self):
        s, _ = parse(
            'curl -H "Authorization: Bearer private-value" https://example.org?a=2'
        )
        self.assertNotIn("private-value", str(s))
        self.assertIn("${ENV:AUTHORIZATION}", str(s))
        s, _ = parse(
            json.dumps(
                {
                    "swagger": "2.0",
                    "host": "example.org",
                    "paths": {"/test": {"get": {}}},
                }
            )
        )
        self.assertEqual(s["tools"][0]["config"]["url"], "https://example.org/test")
        s, _ = parse(
            json.dumps(
                {
                    "item": [
                        {
                            "name": "Test",
                            "request": {"method": "GET", "url": "https://example.org"},
                        }
                    ]
                }
            )
        )
        self.assertEqual(s["tools"][0]["name"], "Test")

    def test_reject(self):
        for text in [
            DOC.replace("#/components", "https://example.org/components"),
            "curl -X",
            "[]",
            "invalid",
        ]:
            self.assertEqual(
                self.c.post("/api/import", json={"text": text}).status_code, 400
            )
        self.assertEqual(
            self.c.post("/api/preview", json=dict(name="a", port=-1)).status_code, 400
        )

    def test_versions(self):
        s, _ = parse(DOC)
        url = "/api/projects?name=demo"
        first = self.c.post(url, json=s).json["version"]
        self.c.post(url, json={**s, "name": "v2"})
        self.assertEqual(len(self.c.get(url).json["versions"]), 2)
        self.assertEqual(
            self.c.get(url + "&version=" + str(first)).json["spec"]["name"], "Example"
        )
        self.c.delete(url)
        self.assertFalse(self.c.get(url).json["versions"])

    @unittest.skipUnless(
        (CLIENT / "connections.py").exists(), "sibling mcp-client needed"
    )
    def test_debug(self):
        s = dict(
            name="demo",
            description='"""\nraise Exception()\n"""',
            tools=[
                dict(
                    name="hi",
                    params=[dict(name="n", description="用户")],
                    config=dict(response={"text": "Hi {n}"}),
                ),
                dict(name="cmd", handler="command", config=dict(executable="echo")),
            ],
        )
        self.addCleanup(self.c.post, "/api/runtime", json=dict(stop=True))
        self.assertTrue(self.c.post("/api/runtime", json=s).json["ok"])
        tools = self.c.post("/api/tools").json["tools"]
        self.assertEqual([t["name"] for t in tools], ["hi"])
        self.assertEqual(
            tools[0]["input_schema"]["properties"]["n"]["description"], "用户"
        )
        result = self.c.post(
            "/api/call", json=dict(name="hi", arguments={"n": "Alice"})
        ).json
        self.assertIn("Hi Alice", str(result))
        self.c.post("/api/runtime", json=dict(stop=True))
        self.assertFalse(self.c.get("/api/status").json["connected"])
