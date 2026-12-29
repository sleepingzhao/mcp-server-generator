import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desktop import release


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for platform in release.PLATFORMS:
            name = f"MCP-Client-7.0.1-{platform}.zip"
            (self.root / name).write_bytes(b"test")
            digest = hashlib.sha256(b"test").hexdigest()
            (self.root / (name + ".sha256")).write_text(f"{digest}  {name}\n")

    def test_studio_editions_have_one_app_name_and_distinct_downloads(self):
        self.assertEqual(release.TITLES["generator"], "MCP Studio")
        self.assertEqual(release.TITLES["full"], "MCP Studio")
        self.assertEqual(release.ARCHIVES["generator"], "MCP-Studio")
        self.assertEqual(release.ARCHIVES["full"], "MCP-Studio-Full")
        self.assertEqual(len(set(release.ARCHIVES.values())), 3)

    def test_version(self):
        for version, tag in [
            ("7.0.1", "v7.0.2"),
            ("7.0", ""),
            ("7.0.1-rc", ""),
            ("7.0.1", "7.0.1"),
        ]:
            with self.assertRaises(ValueError):
                release.version_for(version, tag)
        self.assertEqual(release.version_for("7.0.1", ""), "7.0.1")

    @unittest.skipIf(sys.version_info < (3, 11), "plan uses runner Python 3.11+")
    @patch("desktop.release.output")
    def test_full_pairs_matching_tags(self, output):
        metadata = '[project]\nversion = "7.0.1"'
        (self.root / "pyproject.toml").write_text(metadata)
        source, client = "a" * 40, "b" * 40
        output.side_effect = [source, source, client, metadata]
        plan = release.plan(release.GENERATOR, self.root, "v7.0.1")
        self.assertEqual(plan["client"], client)
        self.assertIn(
            "repos/sleepingzhao/mcp-client/commits/refs/tags/v7.0.1",
            output.call_args_list[2].args,
        )
        output.side_effect = [source, client, metadata.replace("7.0.1", "7.0.2")]
        with self.assertRaises(ValueError):
            release.plan(release.GENERATOR, self.root, "")

    @unittest.skipIf(sys.version_info < (3, 11), "publish uses runner Python 3.11+")
    def test_corrupt_or_incomplete(self):
        files = release.verify(self.root, ["client"], "7.0.1")
        self.assertEqual(len(files), 4)
        files[0].write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "Checksum"):
            release.verify(self.root, ["client"], "7.0.1")
        files[0].unlink()
        with self.assertRaisesRegex(ValueError, "Expected exactly"):
            release.verify(self.root, ["client"], "7.0.1")

    @unittest.skipIf(sys.version_info < (3, 11), "publish uses runner Python 3.11+")
    @patch("desktop.release.resolve", return_value="a")
    @patch("desktop.release.subprocess.run")
    def test_refuse_moved_tags_and_changed_assets(self, run, resolve):
        with self.assertRaisesRegex(ValueError, "Tag changed"):
            release.publish(release.CLIENT, "v7.0.1", "b", "a", self.root)
        run.assert_not_called()
        name = "MCP-Client-7.0.1-windows-x64.zip"

        def fake(args, **kwargs):
            if args[2] == "view":
                return type(
                    "View",
                    (),
                    {"returncode": 0, "stdout": '{"assets":[{"name":"' + name + '"}]}'},
                )
            self.assertEqual(args[2], "download")
            (Path(args[-1]) / name).write_bytes(b"different")

        run.side_effect = fake
        with self.assertRaisesRegex(ValueError, "Refusing"):
            release.publish(release.CLIENT, "v7.0.1", "a", "a", self.root)

    @unittest.skipIf(sys.version_info < (3, 11), "publish uses runner Python 3.11+")
    @patch("desktop.release.resolve", return_value="a")
    @patch("desktop.release.subprocess.run")
    def test_create_or_fill_missing_assets(self, run, resolve):
        args = release.CLIENT, "v7.0.1", "a", "a", self.root
        run.return_value.returncode = 1
        release.publish(*args)
        create = run.call_args.args[0]
        self.assertEqual(create[:4], ["gh", "release", "create", "v7.0.1"])
        self.assertIn("--verify-tag", create)
        self.assertEqual(set(create[-4:]), set(self.root.iterdir()))

        run.return_value.returncode = 0
        run.return_value.stdout = '{"assets":[]}'
        release.publish(*args)
        upload = run.call_args.args[0]
        self.assertEqual(upload[:4], ["gh", "release", "upload", "v7.0.1"])
        self.assertNotIn("--clobber", upload)
        self.assertEqual(set(upload[-4:]), set(self.root.iterdir()))
