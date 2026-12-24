"""Local append-only project snapshots, keyed by project name and revision."""

import json
import sqlite3
from contextlib import closing

from flask import Blueprint, current_app, request

if __package__:
    from .validator import validate_spec
else:
    from validator import validate_spec

api = Blueprint("projects", __name__)


@api.route("/api/projects", methods=["POST", "GET", "DELETE"])
def projects():
    name = request.args.get("name", "").strip()
    with closing(sqlite3.connect(current_app.config["DATABASE"])) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS versions(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, spec TEXT NOT NULL,
          created TEXT DEFAULT CURRENT_TIMESTAMP)""")
        if request.method == "GET":
            if not name:
                rows = db.execute(
                    "SELECT name FROM versions GROUP BY name ORDER BY max(id) DESC"
                )
                return dict(ok=True, names=[r[0] for r in rows])
            if "version" in request.args:
                row = db.execute(
                    "SELECT spec FROM versions WHERE name=? AND id=?",
                    (name, request.args["version"]),
                ).fetchone()
                if not row:
                    return dict(ok=False, error="版本不存在"), 404
                return dict(ok=True, spec=json.loads(row[0]))
            rows = db.execute(
                "SELECT id,created FROM versions WHERE name=? ORDER BY id DESC", (name,)
            )
            return dict(ok=True, versions=list(rows))
        if not 1 <= len(name) <= 128:
            raise ValueError("请输入项目名，最多 128 字符")
        if request.method == "DELETE":
            db.execute("DELETE FROM versions WHERE name=?", (name,))
            return dict(ok=True)
        spec = validate_spec(request.get_json())
        cur = db.execute(
            "INSERT INTO versions(name,spec) VALUES (?,?)",
            (name, json.dumps(spec, ensure_ascii=False)),
        )
        return dict(ok=True, version=cur.lastrowid)
