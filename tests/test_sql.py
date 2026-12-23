import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app import app
from generator import SpecError, generate_project, validate_spec
from sql_runtime import SQLFailure, query_rows
from sql_tools import compile_select


def project(**config):
    options = dict(
        source="ORDERS_DB",
        engine="sqlite",
        sql="SELECT id, phone FROM orders WHERE status = :status ORDER BY id",
        limit=1,
        mask="phone",
    )
    options.update(config)
    return dict(
        name="Orders",
        package="orders",
        tools=[
            dict(
                name="find_orders",
                handler="sql",
                params=[dict(name="status", type="string", required=True)],
                config=options,
            )
        ],
    )


class TestSQL(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = str(Path(tmp.name) / "订单 #1.db")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TABLE orders(id INTEGER,status TEXT,phone TEXT)")
            db.executemany(
                "INSERT INTO orders VALUES(?,?,?)",
                [(1, "paid", "private"), (2, "paid", "private")],
            )

    def test_generated_sqlite(self):
        files = generate_project(project(address=self.db)).files
        self.assertNotIn(self.db, "".join(files.values()))
        self.assertEqual(files[".env.example"], "ORDERS_DB=\n")
        self.assertNotIn("psycopg", files["requirements.txt"])
        self.assertNotIn("PyMySQL", files["pyproject.toml"])
        self.assertEqual(
            generate_project(json.loads(files["server-spec.json"])).files["server.py"],
            files["server.py"],
        )
        scope = {"__name__": "example", "_runtime_env": {"ORDERS_DB": self.db}}
        exec(files["server.py"], scope)
        call = scope["tool_0_find_orders"]
        self.assertEqual(
            call("paid"),
            dict(
                columns=["id", "phone"], rows=[dict(id=1, phone="***")], truncated=True
            ),
        )
        empty = call("paid' OR 1=1 --")
        self.assertEqual(empty, dict(columns=["id", "phone"], rows=[], truncated=False))

    def test_drivers_and_placeholders(self):
        for engine, driver in [("postgresql", "psycopg"), ("mysql", "PyMySQL")]:
            files = generate_project(project(engine=engine)).files
            for path in ("requirements.txt", "pyproject.toml"):
                self.assertIn(driver, files[path])
                self.assertNotIn("sqlglot", files[path])
            query, names = compile_select(
                dict(
                    source="DB",
                    engine=engine,
                    sql="SELECT ':skip', :n, :n WHERE 'paid' LIKE 'p%' -- :skip",
                )
            )
            self.assertEqual(names, ["n"])
            self.assertEqual(
                query, "SELECT ':skip', %(n)s, %(n)s WHERE 'paid' LIKE 'p%%' -- :skip"
            )

    def test_guardrails(self):
        for sql in (
            "DELETE FROM orders",
            "SELECT 1; DELETE FROM orders",
            "WITH q AS (DELETE FROM orders RETURNING id) SELECT * FROM q",
            "SELECT * INTO backup FROM orders",
            "SELECT * FROM orders FOR UPDATE",
            "SELECT ?",
            "SELECT ${ENV:TOKEN}",
            "SELECT 1 /*! INTO tmp */",
        ):
            with self.subTest(sql=sql), self.assertRaises(ValueError):
                compile_select(dict(engine="postgresql", source="DB", sql=sql))
        for change in (
            dict(source="PATH"),
            dict(timeout=31),
            dict(limit=0),
            dict(sql="SELECT :other"),
        ):
            with self.subTest(change=change), self.assertRaises(SpecError):
                validate_spec(project(**change))
        spec = project()
        second = project(engine="mysql")["tools"][0]
        second["name"] = "other"
        spec["tools"].append(second)
        with self.assertRaises(SpecError):
            validate_spec(spec)

    def test_reject_source_reuse_in_response(self):
        spec = project()
        spec["tools"].append(
            dict(name="echo", handler="static", config={"response": "${ENV:ORDERS_DB}"})
        )
        with self.assertRaisesRegex(SpecError, "独立的数据源"):
            generate_project(spec)

    def test_readonly_and_result_limits(self):
        for sql, mask, hint in [
            ("DELETE FROM orders", [], "只读"),
            ("SELECT id, id FROM orders", [], "重名"),
            ("SELECT phone AS mobile FROM orders", ["phone"], "脱敏"),
            ("SELECT printf('%1100000s','x') FROM orders", [], "2 MiB"),
        ]:
            with self.subTest(sql=sql), self.assertRaisesRegex(SQLFailure, hint):
                query_rows("sqlite", self.db, sql, {}, 10, 5, mask)
        result = query_rows("sqlite", self.db, "SELECT id FROM orders", {}, 2, 5, [])
        self.assertFalse(result["truncated"])
        self.assertEqual(len(result["rows"]), 2)

    def test_catalog_scoped_to_environment(self):
        client = app.test_client()
        with patch.dict(os.environ, {"MCP_TEST_ORDERS_DB": self.db}, clear=True):
            config = dict(profile="TEST", source="ORDERS_DB", engine="sqlite")
            res = client.post("/api/sql/schema", json=config)
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json["tables"]["orders"][0], ["id", "INTEGER"])
            self.assertNotIn("private", res.text)
            self.assertNotIn(self.db, res.text)
            self.assertEqual(
                client.post(
                    "/api/sql/schema", json=dict(config, profile="DEV")
                ).status_code,
                400,
            )
            bad = client.post(
                "/api/sql/schema",
                json=dict(config, value="/missing/secret-password.db"),
            )
            self.assertEqual(bad.status_code, 400)
            self.assertNotIn("secret-password", bad.text)
            res = client.post(
                "/api/sql/params",
                json=dict(
                    config,
                    sql="WITH q AS (SELECT :id AS id) SELECT * FROM q WHERE id > :n",
                ),
            )
            self.assertEqual(res.json["names"], ["id", "n"])
