"""Integration checks for both the sibling checkout and the installed wheel."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from generator import generate_project


def project(name):
    return {
        "name": name,
        "tools": [{"name": name, "config": {"response": name + " ok"}}],
    }


@unittest.skipUnless("mcp_client" in app.extensions, "requires MCP Client")
class ClientWorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        config = patch.dict(
            app.config,
            CLIENT_DATA_DIR=self.root / "client",
            CASE_DB=self.root / "preview.sqlite3",
        )
        config.start()
        self.addCleanup(config.stop)
        self.c = app.test_client()

    def test_workspace_routes(self):
        self.assertTrue(self.c.get("/api/integration").json["available"])
        self.assertEqual(self.c.get("/debug").location, "/client/debug")
        for path in ("/client/", "/client/debug", "/client/static/debug.js"):
            with self.c.get(path) as response:
                self.assertEqual(response.status_code, 200)
        self.assertEqual(self.c.post("/api/connect", json={}).status_code, 404)
        hostile = self.c.post(
            "/client/api/connect", json={}, headers={"Origin": "https://other.invalid"}
        )
        self.assertEqual(hostile.status_code, 403)

    def test_profiles_have_private_storage(self):
        data = {
            "name": "test",
            "config": {"command": "example", "header_values": {"K": "tmp"}},
        }
        self.assertTrue(self.c.post("/client/api/profiles", json=data).json["ok"])
        profiles = self.c.get("/client/api/profiles")
        self.assertEqual(profiles.headers["Cache-Control"], "no-store")
        self.assertEqual(profiles.json["profiles"], {"test": {"command": "example"}})
        self.assertTrue((self.root / "client/saved_config.json").is_file())
        self.assertFalse(self.c.get("/client/api/status").json["connected"])

    def test_same_name_and_preview_shutdown(self):
        path = self.root / "server.py"
        path.write_text(
            generate_project(project("outside")).files["server.py"], encoding="utf-8"
        )
        self.addCleanup(self.c.post, "/client/api/disconnect")
        self.addCleanup(self.c.post, "/api/runtime", json={"stop": True})
        connected = self.c.post(
            "/client/api/connect", json={"command": sys.executable, "args": [str(path)]}
        )
        self.assertTrue(connected.json["ok"], connected.json)
        self.assertTrue(self.c.post("/api/runtime", json=project("inside")).json["ok"])
        for prefix, tool in (("", "inside"), ("/client", "outside")):
            tools = self.c.post(prefix + "/api/tools").json["tools"]
            self.assertEqual([t["name"] for t in tools], [tool])
            self.assertEqual(self.c.get(prefix + "/api/cases").json["cases"], [])
        self.assertTrue((self.root / "preview.sqlite3").is_file())
        self.assertTrue((self.root / "client/test-cases.sqlite3").is_file())
        self.c.post("/api/runtime", json={"stop": True})
        self.assertFalse(self.c.get("/api/status").json["connected"])
        call = self.c.post("/client/api/call", json={"name": "outside"}).json
        self.assertIn("outside ok", str(call["result"]))
