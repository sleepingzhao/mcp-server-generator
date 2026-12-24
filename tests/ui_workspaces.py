"""Opt-in browser regression checks. See README for Playwright setup."""

import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from app import app


class Workspaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        config = patch.dict(app.config, DATABASE=root / "test.db", CLIENT_DATA_DIR=root)
        config.start()
        cls.addClassCleanup(config.stop)
        server = make_server("127.0.0.1", 0, app, threaded=True)
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.origin = f"http://127.0.0.1:{server.server_port}"
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page(base_url=self.origin)
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(5000)

    def test_import_and_variables(self):
        p = self.page
        p.goto("/")
        p.click("#importBtn")
        p.mouse.click(15, 150)
        expect(p.locator("#importer")).to_be_hidden()
        p.click("#importBtn")
        p.set_input_files(
            "#file",
            {
                "name": "demo.txt",
                "mimeType": "text/plain",
                "buffer": b"curl https://example.com/",
            },
        )
        expect(p.locator("#fileName")).to_have_text("demo.txt")
        p.mouse.click(15, 150)
        expect(p.locator("#importer")).to_be_visible()
        p.click("#removeFile")
        expect(p.locator("#source")).to_have_value("")
        p.keyboard.press("Escape")
        p.fill(".template textarea", '{"a":"${ENV:URL}","b":"${ENV:TOKEN}"}')
        p.click("#envBtn")
        p.click('[data-env="TEST"]')
        url = p.locator("#env-var-URL")
        token = p.locator("#env-var-TOKEN")
        expect(p.get_by_role("button", name="显示 URL")).to_be_disabled()
        url.fill("https://example.com")
        token.fill("example-only")
        p.get_by_role("button", name="显示 URL").click()
        expect(url).to_have_attribute("type", "text")
        expect(token).to_have_attribute("type", "password")
        p.click('[data-env="DEV"]')
        expect(url).to_have_value("")
        p.click('[data-env="TEST"]')
        expect(url).to_have_value("https://example.com")
        expect(url).to_have_attribute("type", "password")
        p.get_by_role("button", name="显示 URL").click()
        p.mouse.click(15, 150)
        p.click("#envBtn")
        expect(url).to_have_attribute("type", "password")

    def test_client_empty_state_and_headers(self):
        p = self.page
        p.goto("/client/")
        p.click("#btnTheme")
        p.reload()
        expect(p.locator(".welcome")).to_be_visible()
        expect(p.locator("#disconnect")).to_be_hidden()
        p.get_by_text("协议日志", exact=True).first.click()
        expect(p.locator("#rows")).to_contain_text("暂无协议日志")
        log = p.locator("#rows pre").element_handle()
        p.get_by_role("button", name="刷新", exact=True).click()
        self.assertTrue(log.evaluate("el => el.isConnected"))
        p.mouse.click(15, 150)
        p.click(".welcome .primary")
        p.select_option("#mode", "http")
        p.click("#httpFields summary")
        p.fill("#headers", "Authorization: Bearer ${ENV:TOKEN}")
        token = p.locator("#header-var-TOKEN")
        token.fill("example-only")
        p.get_by_role("button", name="显示 TOKEN").click()
        expect(token).to_have_attribute("type", "text")
        p.evaluate("window.dispatchEvent(new Event('blur'))")
        expect(token).to_have_attribute("type", "password")
        p.mouse.click(15, 150)
        expect(p.locator("#connection")).to_be_visible()

    def test_records_csv_and_filter(self):
        import csv

        p = self.page
        p.goto("/client/")
        p.evaluate("""() => {
          const root=document.createElement("section");
          document.body.replaceChildren(root);
          const viewer=createViewer(root,document.createElement("button"),{name:"orders"});
          const items=Array.from({length:32},(_,i)=>({id:i, city:i===0?"上海":"杭州",name:"=demo"}));
          viewer.show({result:{structuredContent:{status:200,data:{items}}}});
        }""")
        p.get_by_role("button", name="表格").click()
        expect(p.locator("tbody tr")).to_have_count(25)
        p.get_by_role("button", name="下一页").click()
        expect(p.locator("tbody tr")).to_have_count(7)
        search = p.get_by_placeholder("搜索字段或值")
        search.fill("杭州")
        expect(p.locator(".tableSummary")).to_contain_text("31 / 32 行")
        with p.expect_download() as pending:
            p.get_by_role("button", name="导出 CSV").click()
        with pending.value.path().open(encoding="utf-8-sig", newline="") as file:
            data = list(csv.DictReader(file))
        self.assertEqual(len(data), 31)
        self.assertTrue(
            all(r["city"] == "杭州" and r["name"] == "'=demo" for r in data)
        )
        search.fill("找不到的内容")
        expect(p.get_by_role("button", name="导出 CSV")).to_be_disabled()

    def test_database_config(self):
        import sqlite3
        from contextlib import closing

        p = self.page
        p.goto("/")
        p.click("#addToolBtn")
        p.fill("#tn", "find_order")
        p.select_option("#handler", "sql")
        p.click("#toolForm .primary")
        p.click("#dbSetup")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "demo.db"
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE orders(id INTEGER)")
            p.fill("#dbName", "orders_db")
            p.fill("#dbValue", str(path))
            p.click("#dbCheck")
            expect(p.locator("#catalog")).to_contain_text("orders")
            p.click("#dbApply")
            p.fill("#cfg-sql", "SELECT id FROM orders WHERE id = :id")
            p.click("#syncParams")
            expect(p.locator("#params")).to_contain_text("integer")
            self.assertNotIn(str(path), p.evaluate("JSON.stringify(specification())"))
            p.click("#envBtn")
            expect(p.locator("#env-var-ORDERS_DB")).to_have_value(str(path))
            p.click("[data-env=TEST]")
            expect(p.locator("#env-var-ORDERS_DB")).to_have_value("")

    def test_upstream_selection(self):
        p = self.page
        p.goto("/")

        def respond(route):
            self.assertEqual(
                route.request.post_data_json["values"], {"ORDERS_KEY": "demo-only"}
            )
            route.fulfill(
                json=dict(
                    ok=True,
                    tools=[
                        dict(
                            upstream="lookup",
                            description="查询订单",
                            input_schema={
                                "type": "object",
                                "properties": {"id": {"type": "integer"}},
                            },
                        ),
                        dict(upstream="refund", description="退款", input_schema={}),
                    ],
                )
            )

        p.route("**/api/proxy/discover", respond)
        p.click("#proxyBtn")
        p.fill("#upSource", "orders")
        p.fill("#upURL", "https://example.org/mcp")
        p.click("#upAdvanced summary")
        p.fill("#upToken", "ORDERS_KEY")
        p.fill("#upValueInput", "demo-only")
        p.click("#upDiscover")
        expect(p.locator("#upList label")).to_have_count(2)
        expect(p.locator("#upApply")).to_be_disabled()
        p.locator("#upList label").first.click()
        alias = p.get_by_label("lookup 对外工具名")
        alias.fill("greet")
        expect(p.locator("#upApply")).to_be_disabled()
        alias.fill("orders_lookup")
        p.click("#upApply")
        expect(p.locator("#toolName")).to_have_text("orders_lookup")
        expect(p.locator("#params")).to_contain_text("integer")
        expect(p.locator("#addParamBtn")).to_be_hidden()
        saved = p.evaluate("JSON.stringify(specification())")
        self.assertIn("${ENV:ORDERS_KEY}", saved)
        self.assertNotIn("demo-only", saved)
        self.assertNotIn("refund", saved)
        p.click("#cfg-proxy")
        p.click("#upDiscover")
        expect(p.locator("#upList input[type=checkbox]").first).to_be_checked()

    def test_background_after_refresh(self):
        import sys

        p = self.page
        p.goto("/client/")
        p.locator(".welcome .primary").click()
        p.fill("#serverKey", "bg-demo")
        p.fill("#command", sys.executable)
        fixture = (
            Path(__file__).resolve().parents[2] / "mcp-client" / "tests" / "fixture.py"
        )
        p.fill("#args", str(fixture) + "\nbg-demo")
        p.click("#btnConnect")
        try:
            expect(p.locator("#title")).to_have_text("echo")
            p.get_by_role("button", name="后台执行", exact=True).click()
            expect(p.locator("#jobPanel")).to_contain_text("已完成")
            p.reload()
            expect(p.locator("#jobsBadge")).to_be_visible()
            p.click("#jobsBtn")
            p.get_by_role("button", name="查看结果").click()
            expect(p.locator("#result")).to_contain_text("bg-demo")
            p.click("#jobsBtn")
            p.click("#clearJobs")
            expect(p.locator("#jobList")).to_be_empty()
        finally:
            p.request.post(self.origin + "/client/api/disconnect?server=bg-demo")

    def test_cli_guides_and_download(self):
        p = self.page
        p.context.grant_permissions(["clipboard-read", "clipboard-write"])
        for path, command in [("/client/", "mcp-client-cli"), ("/", "mcp-generate")]:
            p.goto(path)
            p.click('[data-dialog="cliGuide"]')
            expect(p.locator(".cliLines code")).to_have_count(3)
            p.locator(".cliLines button").last.click()
            expect(p.locator("#cliGuide .tiny")).to_contain_text("已复制")
            text = p.evaluate("navigator.clipboard.readText()")
            self.assertNotIn("\n", text)
            self.assertEqual(text, p.locator(".cliLines code").last.inner_text())
            self.assertIn(command, p.locator(".cliLines code").nth(1).inner_text())
            p.keyboard.press("Escape")
        p.click("#previewBtn")
        with p.expect_download() as dl:
            p.click("#downloadSpec")
        self.assertEqual(dl.value.suggested_filename, "server-spec.json")
        from app import read_project

        self.assertEqual(read_project(dl.value.path())["tools"][0]["name"], "greet")
