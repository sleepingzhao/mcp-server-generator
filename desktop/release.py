"""Resolve immutable desktop inputs and publish only a complete release."""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

CLIENT = "sleepingzhao/mcp-client"
GENERATOR = "sleepingzhao/mcp-server-generator"
PRODUCTS = {CLIENT: ["client"], GENERATOR: ["generator", "full"]}
TITLES = {
    "client": "MCP Client",
    "generator": "MCP Studio",
    "full": "MCP Studio",
}
ARCHIVES = {"client": "MCP-Client", "generator": "MCP-Studio", "full": "MCP-Studio-Full"}
PLATFORMS = ("windows-x64", "macos-arm64")


def output(*args):
    return subprocess.check_output(args, text=True, encoding="utf-8").strip()


def version_for(version, tag):
    if not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", version, re.ASCII):
        raise ValueError(f"Expected X.Y.Z in pyproject.toml, got {version}")
    if tag and tag != f"v{version}":
        raise ValueError(f"{tag} does not match project version {version}")
    return version


def resolve(repo, ref):
    # The commits endpoint peels annotated tags as well as lightweight ones.
    ref = "heads/main" if ref == "main" else f"tags/{ref}"
    sha = output("gh", "api", f"repos/{repo}/commits/refs/{ref}", "--jq", ".sha")
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError(f"Cannot resolve {repo} {ref}")
    return sha


def plan(repo, source, tag):
    import tomllib

    project = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    version = version_for(project["version"], tag)
    sha = output("git", "-C", str(source), "rev-parse", "HEAD")
    if tag and resolve(repo, tag) != sha:
        raise ValueError("Tag moved since checkout")
    client = sha
    if repo == GENERATOR:
        client = resolve(CLIENT, tag or "main")
        metadata = output(
            "gh",
            "api",
            f"repos/{CLIENT}/contents/pyproject.toml?ref={client}",
            "-H",
            "Accept: application/vnd.github.raw+json",
        )
        if tomllib.loads(metadata)["project"]["version"] != version:
            raise ValueError(f"Full requires Client {version} at {client}")
    return dict(
        version=version,
        products=json.dumps(PRODUCTS[repo]),
        source=sha,
        client=client,
    )


def verify(folder, products, version):
    zips = [
        f"{ARCHIVES[p]}-{version}-{os_name}.zip"
        for p in products
        for os_name in PLATFORMS
    ]
    names = zips + [z + ".sha256" for z in zips]
    if set(names) != {p.name for p in folder.iterdir()}:
        raise ValueError(f"Expected exactly {names}")
    for name in zips:
        with (folder / name).open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if (folder / (name + ".sha256")).read_text().strip() != f"{digest}  {name}":
            raise ValueError(f"Checksum mismatch for {name}")
    return [folder / name for name in names]


def publish(repo, tag, source, client, folder):
    version = version_for(tag.removeprefix("v"), tag)
    files = verify(folder, PRODUCTS[repo], version)
    if resolve(repo, tag) != source or resolve(CLIENT, tag) != client:
        raise ValueError("Tag changed during build")
    notes = (
        "MCP Client 独立桌面版。"
        if repo == CLIENT
        else "MCP Studio 独立版只提供生成器；Full 包另含同版本 MCP Client。两版应用均显示为 MCP Studio，使用同一图标；需要两版并存请解压到不同目录，不要覆盖。"
    )
    notes += (
        "macOS Apple Silicon 请选择 macos-arm64，Windows 64 位请选择 windows-x64。"
        "解压后打开 .app 或 .exe，无需安装 Python。Windows 需要 WebView2 Evergreen Runtime。"
        "含 CLI 和 SHA-256 校验文件。未使用开发者证书签名或 Apple 公证。"
    )
    # No --clobber. On retry compare all existing assets before filling gaps.
    view = subprocess.run(
        ["gh", "release", "view", tag, "-R", repo, "--json", "assets"],
        capture_output=True,
        text=True,
    )
    if view.returncode:
        subprocess.run(
            [
                "gh",
                "release",
                "create",
                tag,
                "-R",
                repo,
                "--verify-tag",
                "--title",
                tag + " · Desktop",
                "--notes",
                notes,
                *files,
            ],
            check=True,
        )
        return
    import filecmp
    import tempfile

    existing = {asset["name"] for asset in json.loads(view.stdout)["assets"]}
    missing = []
    with tempfile.TemporaryDirectory() as temp:
        for path in files:
            if path.name not in existing:
                missing.append(path)
                continue
            subprocess.run(
                [
                    "gh",
                    "release",
                    "download",
                    tag,
                    "-R",
                    repo,
                    "-p",
                    path.name,
                    "-D",
                    temp,
                ],
                check=True,
            )
            if not filecmp.cmp(path, Path(temp) / path.name, shallow=False):
                raise ValueError(f"Refusing to overwrite {path.name}")
    if missing:
        subprocess.run(
            ["gh", "release", "upload", tag, "-R", repo, *missing], check=True
        )


if __name__ == "__main__":
    repo = os.environ["GITHUB_REPOSITORY"]
    tag = (
        os.environ["GITHUB_REF_NAME"] if os.environ["GITHUB_REF_TYPE"] == "tag" else ""
    )
    if sys.argv[1] == "plan":
        values = plan(repo, Path("source"), tag)
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
            for key, value in values.items():
                print(f"{key}={value}", file=stream)
    elif sys.argv[1] == "verify":
        for path in verify(
            Path("verified"), PRODUCTS[repo], version_for(sys.argv[2], "")
        ):
            print(f"Verified {path.name}")
    elif sys.argv[1] == "publish" and tag and os.environ["GITHUB_EVENT_NAME"] == "push":
        publish(
            repo,
            tag,
            os.environ["SOURCE_SHA"],
            os.environ["CLIENT_SHA"],
            Path("verified"),
        )
    else:
        sys.exit("Expected plan, verify or a tag push for publish")
