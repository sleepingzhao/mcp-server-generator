"""Native desktop host for packaged projects. No JS-to-Python API is exposed."""

import hmac
import http.cookiejar
import json
import logging
import os
import secrets
import sys
import threading
import time
import traceback
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

import webview
from flask import abort, redirect, request
from werkzeug.serving import make_server

BASE = Path(__file__).resolve().parent
SKU = (BASE / "variant.txt").read_text().strip()
TITLE = json.loads((BASE / "BUILD-INFO.json").read_text(encoding="utf-8"))["display_name"]
ICON = BASE / ("AppIcon.icns" if sys.platform == "darwin" else "AppIcon.ico")
TEST = "--desktop-smoke" in sys.argv[1:]
OUT = Path(sys.argv[sys.argv.index("--desktop-smoke") + 1]) if TEST else None
home = Path.home()
if TEST:
    data = OUT.parent / "mock-data"
else:
    appdata = (
        (home / "Library/Application Support")
        if sys.platform == "darwin"
        else Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local"))
    )
    data = appdata / "MCP Desktop" / SKU
data.mkdir(parents=True, exist_ok=True, mode=0o700)
# Only log actionable startup errors, not HTTP traffic, credentials, or bootstrap URLs.
logging.getLogger("werkzeug").setLevel(logging.ERROR)
if SKU == "client":
    from mcp_client_kit.web_server import app
else:
    from mcp_server_generator.app import app
app.config.update(
    DATABASE=data / "projects.sqlite3",
    CLIENT_DATA_DIR=data / "client",
    CASE_DB=data / "cases.sqlite3",
)
token = secrets.token_urlsafe(32)
cookie = "MCPDesktop_" + secrets.token_hex(8)
session = secrets.token_urlsafe(32)
bootstrap = "/_desktop/" + token
server = make_server("127.0.0.1", 0, app, threaded=True)
origin = f"http://127.0.0.1:{server.server_port}"


@app.before_request
def desktop_boundary():
    if request.host != origin.split("//", 1)[1]:
        abort(403)
    if request.method == "GET" and hmac.compare_digest(
        request.path.encode(), bootstrap.encode()
    ):
        r = redirect("/")
        r.set_cookie(cookie, session, httponly=True, samesite="Strict", path="/")
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["Cache-Control"] = "no-store"
        return r
    if not hmac.compare_digest(
        request.cookies.get(cookie, "").encode(), session.encode()
    ):
        abort(403)


@app.after_request
def desktop_headers(r):
    r.headers["Referrer-Policy"] = "no-referrer"
    return r


def test_api():
    from importlib import util
    from importlib.metadata import version

    assert (util.find_spec("mcp_client_kit") is not None) == (SKU != "generator")
    assert (util.find_spec("mcp_server_generator") is not None) == (SKU != "client")
    for name in (
        ["mcp-client-kit"]
        if SKU == "client"
        else ["mcp-server-generator"]
        if SKU == "generator"
        else ["mcp-server-generator", "mcp-client-kit"]
    ):
        assert (
            version(name)
            == json.loads((BASE / "BUILD-INFO.json").read_text(encoding="utf-8"))[
                "version"
            ]
        )
    op = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def fetch(path, payload=None):
        req = Request(
            origin + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Content-Type": "application/json"} if payload is not None else {},
        )
        with op.open(req, timeout=60) as res:
            return res.read()

    try:
        fetch("/")
        raise AssertionError("uncredentialed request unexpectedly admitted")
    except HTTPError as e:
        assert e.code == 403
    assert b"<html" in fetch(bootstrap)
    assert fetch("/static/shell.css")
    if SKU == "client":
        assert json.loads(fetch("/api/status"))["connected"] is False
    else:
        assert json.loads(fetch("/api/integration"))["available"] == (SKU == "full")
        spec = {
            "name": "DeskTest",
            "tools": [{"name": "greet", "config": {"response": "hello desktop"}}],
        }
        assert "server.py" in json.loads(fetch("/api/preview", spec))["files"]
        assert fetch("/api/download", spec).startswith(b"PK")
        if SKU == "full":
            assert b"MCP Client" in fetch("/client/")
            assert fetch("/client/static/client.css")
            try:
                assert json.loads(fetch("/api/runtime", spec))["ok"]
                tools = json.loads(fetch("/api/tools", {}))["tools"]
                assert any(t["name"] == "greet" for t in tools)
                result = json.loads(
                    fetch("/api/call", {"name": "greet", "arguments": {}})
                )
                assert "hello desktop" in str(result)
            finally:
                fetch("/api/runtime", {"stop": True})


def start():
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    webview.settings["ALLOW_DOWNLOADS"] = True
    window = webview.create_window(
        TITLE, origin + bootstrap, width=1160, height=800, min_size=(760, 480)
    )
    result = {}

    def test_window():
        if not TEST:
            return
        try:
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                try:
                    title = window.evaluate_js("document.title")
                    heading = window.evaluate_js(
                        "document.querySelector('h1')?.textContent"
                    )
                except Exception:
                    title = heading = None
                if title == heading == TITLE and window.evaluate_js(
                    "document.querySelector('.desktop-logo')?.naturalWidth > 0"
                ):
                    break
                time.sleep(0.15)
            else:
                raise RuntimeError("native WebView failed to render packaged UI")
            test_api()
            result.update(
                ok=True,
                title=title,
                heading=heading,
                sku=SKU,
                engine=("WKWebView" if sys.platform == "darwin" else "Edge WebView2"),
            )
        except Exception:
            result.update(ok=False, error=traceback.format_exc())
        finally:
            OUT.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            window.destroy()

    try:
        # System engine only. Do not silently fall back to legacy Internet Explorer.
        webview.start(
            test_window if TEST else None,
            gui="cocoa" if sys.platform == "darwin" else "edgechromium",
            icon=str(ICON),
            private_mode=True,
            debug=False,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
    if TEST and not result.get("ok"):
        raise RuntimeError("Native smoke test failed: " + str(result))


if __name__ == "__main__":
    try:
        start()
    except Exception:
        log = data / "startup-error.txt"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        if OUT and not OUT.exists():
            OUT.write_text(
                json.dumps({"ok": False, "error": traceback.format_exc()}),
                encoding="utf-8",
            )
        raise
