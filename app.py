"""Local web UI for MCP Server Generator."""

from __future__ import annotations

import argparse
import html
import io
import json
import os
import zipfile
from pathlib import Path

from flask import Flask, jsonify, request, send_file, send_from_directory

if __package__:
    from .generator import SpecError, generate_project
    from .importers import parse
    from .projects import api
    from .proxy_tools import api as proxy_api
    from .runtime import install
    from .sql_tools import api as sql_api
    from .sync_plan import plan_sync
else:
    from generator import SpecError, generate_project
    from importers import parse
    from projects import api
    from proxy_tools import api as proxy_api
    from runtime import install
    from sql_tools import api as sql_api
    from sync_plan import plan_sync

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=os.path.join(BASE_DIR, "static"))
app.json.sort_keys = False

app.config.update(
    MAX_CONTENT_LENGTH=4 * 1024 * 1024,
    DATABASE=os.path.join(BASE_DIR, "projects.sqlite3"),
)
app.register_blueprint(api)
app.register_blueprint(sql_api)
app.register_blueprint(proxy_api)
install(app)


@app.errorhandler(TypeError)
@app.errorhandler(ValueError)
def invalid(exc):
    return jsonify(ok=False, error=str(exc)), 400


@app.post("/api/import")
def import_spec():
    data = request.get_json()
    if not isinstance(data, dict) or not isinstance(data.get("text"), str):
        raise ValueError("需要导入文本")
    spec, warnings = parse(data["text"], data.get("base", ""))
    result = dict(ok=True, spec=spec, warnings=warnings)
    if "current" in data:
        if not isinstance(data["current"], dict):
            raise ValueError("当前项目格式错误")
        result["plan"] = plan_sync(data["current"], spec)
    return result


@app.after_request
def prevent_cache(response):
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    return response


@app.before_request
def csrf_protect():
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("Origin")
        if origin and origin not in (
            f"http://{request.host}",
            f"https://{request.host}",
        ):
            return jsonify({"ok": False, "error": "跨站请求被拒绝"}), 403
    return None


@app.get("/")
def index():
    if "STARTUP_SPEC" in app.config:
        # Only the local CLI can choose a file. Never accept paths from requests.
        page = (Path(app.static_folder) / "index.html").read_text(encoding="utf-8")
        spec = html.escape(json.dumps(app.config["STARTUP_SPEC"]))
        return page.replace("<body>", f'<body data-project="{spec}">', 1), {
            "Cache-Control": "no-store"
        }
    return send_from_directory(app.static_folder, "index.html")


@app.get("/favicon.ico")
def favicon():
    return ("", 204)


@app.post("/api/preview")
def preview():
    try:
        project = generate_project(request.get_json(force=True))
        return jsonify({"ok": True, "slug": project.slug, "files": project.files})
    except (SpecError, TypeError, ValueError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.post("/api/download")
def download():
    try:
        project = generate_project(request.get_json(force=True))
    except (SpecError, TypeError, ValueError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in project.files.items():
            archive.writestr(f"{project.slug}/{name}", content)
    output.seek(0)
    return send_file(
        output,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"{project.slug}.zip",
    )


def read_project(path):
    if path.is_dir():
        path = path / "server-spec.json"
    with path.open("rb") as source:
        raw = source.read(app.config["MAX_CONTENT_LENGTH"] + 1)
    if len(raw) > app.config["MAX_CONTENT_LENGTH"]:
        raise ValueError("规格超过 4 MiB")
    spec = json.loads(raw.decode("utf-8-sig"))
    return json.loads(generate_project(spec).files["server-spec.json"])


def main():
    parser = argparse.ArgumentParser(description="MCP Server Generator")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5050)
    parser.add_argument(
        "--project", type=Path, help="从生成目录或 server-spec.json 打开项目快照"
    )
    args = parser.parse_args()
    if args.project:
        if args.host not in ("127.0.0.1", "localhost", "::1"):
            parser.error("预载本地项目时仅允许环回地址")
        try:
            app.config["STARTUP_SPEC"] = read_project(args.project)
        except (OSError, ValueError, TypeError, RecursionError, OverflowError) as exc:
            parser.error(str(exc))
    if __package__:
        data = Path.home() / ".mcp-server-generator"
        data.mkdir(mode=0o700, exist_ok=True)
        app.config.update(
            DATABASE=data / "projects.sqlite3", CLIENT_DATA_DIR=data / "client"
        )
    print(f"MCP Server Generator: http://{args.host}:{args.port}")
    app.run(host=args.host, port=args.port, threaded=True)


if __name__ == "__main__":
    main()
