"""Build, relocate, run GUI and CLI smoke tests, then emit a portable ZIP. Native runners only."""

import argparse
import hashlib
import json
import os
import platform
import plistlib
import re
import shutil
import subprocess as sp
import sys
import tempfile
import zipfile
from pathlib import Path

from check_brand import validate as validate_brand
from release import ARCHIVES, TITLES

P = argparse.ArgumentParser()
P.add_argument("sku", choices=["client", "generator", "full"])
P.add_argument("--client", type=Path)
P.add_argument("--generator", type=Path)
P.add_argument("--out", type=Path, default=Path("dist"))
P.add_argument("--version", required=True)
P.add_argument("--client-sha", required=True)
P.add_argument("--generator-sha")
a = P.parse_args()
sku = a.sku
mac = sys.platform == "darwin"
win = sys.platform == "win32"
assert (mac and platform.machine() == "arm64") or (
    win and platform.machine().lower() == "amd64"
), "Use a native Apple Silicon or Windows x64 runner"
tag = a.version
title = TITLES[sku]
refs = {"client": a.client_sha, "generator": a.generator_sha}
deps = (
    ["client"]
    if sku == "client"
    else ["generator"]
    if sku == "generator"
    else ["generator", "client"]
)
for k in deps:
    root = getattr(a, k).resolve()
    assert (
        sp.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
        ).strip()
        == refs[k]
    ), f"unexpected {k} SHA"
a.out = a.out.resolve()
a.out.mkdir(parents=True, exist_ok=True)
base = Path(tempfile.mkdtemp(prefix="mcp-desktop-"))
pkg = base / (title + ".app" if mac else title)
data = pkg / "Contents/Resources" if mac else pkg
exedir = pkg / "Contents/MacOS" if mac else pkg
exedir.mkdir(parents=True, exist_ok=True)
data.mkdir(parents=True, exist_ok=True)
tool = shutil.which("uv")
assert tool


def run(cmd, **kw):
    print("+", *[str(x) for x in cmd], flush=True)
    return sp.run([str(x) for x in cmd], check=True, **kw)


# UV pins the SHA-256 of the official python-build-standalone archives in its release.
pver = "3.12.16"
managed = base / "downloads"
run(
    [
        tool,
        "python",
        "install",
        "--install-dir",
        managed,
        "--no-bin",
        "--no-registry",
        pver,
    ]
)
candidates = [
    p
    for p in managed.iterdir()
    if p.is_dir() and p.name.startswith("cpython-" + pver + "-") and not p.is_symlink()
]
assert len(candidates) == 1, candidates
rt = data / "runtime"
shutil.copytree(candidates[0], rt, symlinks=mac)
pyrel = Path("bin/python3.12") if mac else Path("python.exe")
py = rt / pyrel
assert py.is_file(), list(rt.glob("*"))
run(
    [
        py,
        "-I",
        "-c",
        "import pathlib,sys; assert pathlib.Path(sys.prefix).resolve()==pathlib.Path(sys.argv[1]).resolve(),(sys.prefix,sys.argv[1])",
        rt,
    ]
)
run(
    [
        tool,
        "pip",
        "install",
        "--python",
        py,
        "--break-system-packages",
        "--link-mode",
        "copy",
        "--index-url",
        "https://pypi.org/simple",
        "mcp==2.4.1",
        "pywebview==6.2.1",
        *[getattr(a, k).resolve() for k in deps],
    ]
)
site = Path(
    sp.check_output(
        [str(py), "-I", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
        text=True,
    ).strip()
)
script = Path(__file__).resolve().parent / "host.py"
shutil.copy2(script, data / "host.py")
(data / "variant.txt").write_text(sku)
brand_root = script.parent / "brand"
art = "client" if sku == "client" else "studio"
suffix = ".icns" if mac else ".ico"
icon_file = data / ("AppIcon" + suffix)
shutil.copy2(brand_root / (art + suffix), icon_file)
# Brand the staged desktop pages only. Browser/CLI installs keep their original API and UI.
for product in deps:
    is_client = product == "client"
    static = site / ("mcp_client_kit" if is_client else "mcp_server_generator") / "static"
    page = static / "index.html"
    markup = page.read_text(encoding="utf-8")
    old = "MCP Client" if is_client else "MCP Generator"
    new = "MCP Client" if is_client else "MCP Studio"
    for element in ("title", "h1"):
        anchor = f"<{element}>{old}</{element}>"
        assert markup.count(anchor) == 1, anchor
        markup = markup.replace(anchor, f"<{element}>{new}</{element}>")
    rel = "static/desktop-icon.svg" if is_client else "/static/desktop-icon.svg"
    src = "client" if is_client else "studio"
    shutil.copy2(brand_root / (src + ".svg"), static / "desktop-icon.svg")
    markup, count = re.subn(
        r'<span class="mark" data-i="(?:terminal|cube)"></span>',
        f'<img class="desktop-logo" width="34" height="34" src="{rel}" alt="">',
        markup, count=1,
    )
    assert count == 1
    markup = markup.replace("</head>", f'<link rel="icon" type="image/svg+xml" href="{rel}"></head>', 1)
    page.write_text(markup, encoding="utf-8")
# Keep runnable examples, generator templates and runtime .py source. Remove legacy demo videos
# (latest remains offline, old-version buttons hidden rather than made into broken controls).
if "generator" in deps:
    st = site / "mcp_server_generator/static"
    page = st / "index.html"
    body = page.read_text(encoding="utf-8")
    current = st / re.search(r'src="/static/(demo-[^/"]+\.mp4)"', body).group(1)
    assert current.is_file()
    for path in st.glob("demo-*.mp4"):
        if path != current:
            path.unlink()
    marker = "</head>"
    assert marker in body
    body = body.replace(
        marker,
        "<style>#replay button[id$=Demo]:not(#latestDemo){display:none}</style>"
        + marker,
        1,
    )
    page.write_text(body, encoding="utf-8")
# Preserve runtime/licenses/notices and libraries, drop dev and installer files from our staging copy.
stdlib = Path(
    sp.check_output(
        [str(py), "-I", "-c", "import sysconfig; print(sysconfig.get_path('stdlib'))"],
        text=True,
    ).strip()
)


def remove(p):
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.is_dir():
        shutil.rmtree(p)


for p in [
    rt / "include",
    rt / "Include",
    rt / "Scripts",
    rt / "share/man",
    stdlib / "test",
    stdlib / "idlelib",
    stdlib / "ensurepip",
    stdlib / "tkinter",
    *(rt / "lib").glob("libpython*.a"),
    *stdlib.glob("config-*/libpython*.a"),
]:
    remove(p)
for pat in [
    "pip",
    "pip-*.dist-info",
    "setuptools",
    "setuptools-*.dist-info",
    "_distutils_hack",
    "distutils-precedence.pth",
]:
    for p in site.glob(pat):
        remove(p)
for p in list(rt.rglob("__pycache__")):
    remove(p)
for p in site.glob("*.dist-info/direct_url.json"):
    remove(p)  # avoid leaking ephemeral build paths
for p in rt.rglob("*.pdb"):
    remove(p)
# Verify the package still imports wheel deps and does not seek the build machine's Python.
run([py, "-I", "-B", "-c", "import flask,webview,mcp; print(mcp.__file__)"])
manifest = json.loads(
    sp.check_output(
        [
            str(py),
            "-I",
            "-B",
            "-c",
            "import importlib.metadata as m,json;print(json.dumps(sorted((d.metadata['Name'], d.version) for d in m.distributions())))",
        ],
        text=True,
    )
)
(data / "BUILD-INFO.json").write_text(
    json.dumps(
        {
            "version": tag,
            "product": sku,
            "display_name": title,
            "os": platform.system(),
            "arch": platform.machine(),
            "python": pver,
            "uv": "0.13.15",
            "sources": {k: refs[k] for k in deps},
            "distributions": manifest,
        },
        indent=2,
    ),
    encoding="utf-8",
)
cli = {
    "client": {"mcp-client-cli": "mcp_client_kit.cli"},
    "generator": {"mcp-generate": "mcp_server_generator.cli"},
    "full": {
        "mcp-generate": "mcp_server_generator.cli",
        "mcp-client-cli": "mcp_client_kit.cli",
    },
}[sku]
if mac:
    info = {
        "CFBundleExecutable": title,
        "CFBundleIdentifier": "com.github.sleepingzhao.mcpdesktop." + sku,
        "CFBundleName": title,
        "CFBundleDisplayName": title,
        "CFBundleIconFile": "AppIcon.icns",
        "CFBundleShortVersionString": tag,
        "CFBundleVersion": tag,
        "CFBundlePackageType": "APPL",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "13.0",
        "CFBundleDevelopmentRegion": "en",
    }
    with (pkg / "Contents/Info.plist").open("wb") as f:
        plistlib.dump(info, f)
    for name, mod in {title: None, **cli}.items():
        p = exedir / name
        p.write_text(
            '#!/bin/sh\nHERE="$(CDPATH= cd -- "$(dirname -- "$0")/../Resources" && pwd)" || exit 1\nexec "$HERE/runtime/bin/python3.12" -I -B '
            + (("-m " + mod) if mod else '"$HERE/host.py"')
            + ' "$@"\n',
            encoding="utf-8",
        )
        p.chmod(0o755)
else:
    csc = (
        Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    )
    assert csc.is_file(), "Windows .NET Framework compiler required for build"
    for name, mod in {title: None, **cli}.items():
        # Native Windows entry point; CRT-compatible escaping (including paths with spaces).
        cs = base / "Launcher.cs"
        cs.write_text(
            r"""using System; using System.Diagnostics; using System.IO; using System.Text; using System.Windows.Forms;
class Launcher {
 static string Q(string s){var b=new StringBuilder("\""); int n=0;
 foreach(char ch in s){if(ch=='\\'){n++;continue;}if(ch=='"'){b.Append('\\',2*n+1);b.Append(ch);}else{b.Append('\\',n);b.Append(ch);}n=0;}
 b.Append('\\',2*n);b.Append('"');return b.ToString();}
 [STAThread] static int Main(string[] args){try{string d=AppDomain.CurrentDomain.BaseDirectory;
 string lead=LEAD; foreach(string x in args)lead+=" "+Q(x);
 var p=new ProcessStartInfo(Path.Combine(d,@"runtime\python.exe"),lead);p.UseShellExecute=false;p.CreateNoWindow=HIDE;
 using(var child=Process.Start(p)){child.WaitForExit();int rc=child.ExitCode;if(HIDE && rc!=0 && args.Length==0)MessageBox.Show("Startup failed. See the app's startup-error.txt in LocalAppData / MCP Desktop.","MCP Desktop");return rc;}}
 catch(Exception ex){if(HIDE)MessageBox.Show(ex.Message,"MCP Desktop");else Console.Error.WriteLine(ex.Message);return 1;}}}""".replace(
                "LEAD",
                ('" -I -B -m ' + mod + '"')
                if mod
                else '"-I -B "+Q(Path.Combine(d,"host.py"))',
            ).replace("HIDE", "false" if mod else "true"),
            encoding="utf-8",
        )
        run(
            [
                csc,
                "/nologo",
                "/optimize+",
                "/platform:x64",
                *(["/win32icon:" + str(icon_file)] if mod is None else []),
                "/reference:System.Windows.Forms.dll",
                "/target:" + ("exe" if mod else "winexe"),
                "/out:" + str(exedir / (name + ".exe")),
                cs,
            ]
        )
guide = f"""{title} {tag} | {"macOS Apple Silicon" if mac else "Windows x64"}
Edition: {sku}. The standalone and Full Studio downloads share the same app name and icon; extract into separate folders to keep both. Data directories and bundle identifiers remain edition-specific.
Open {"the .app in Finder" if mac else title + ".exe after Extract All"}. No pip or Python installation needed.
The UI uses the operating system's {"WKWebView" if mac else "Microsoft Edge WebView2 Evergreen Runtime (install from Microsoft if absent)"}, not bundled Chromium.
Portable app, not a system-wide install. Close its window to quit both UI and its private loopback listener.
Local state: {"~/Library/Application Support" if mac else "%LOCALAPPDATA%"}/MCP Desktop/{sku}/. It may contain credentials you supply. Delete this folder separately only if you do not want to keep your data. Uninstall: remove the extracted product.
Bundled CLI: {", ".join(cli)} in {"Contents/MacOS inside the app" if mac else "the same folder as the desktop launcher"}. Add this directory to PATH only if desired. Relative paths resolve from your shell's current directory.
This release uses no developer signing identity/notarization certificate. System policy may warn; do not disable security protections. Compare the SHA-256 checksum with the release.
The app itself runs offline; remote targets need network access. Start only trusted servers. External tools, database servers, Node and programs invoked by your own MCP specs are not included.
Generator variants include the current demo video. Historical demos remain in the tagged source, not the binary distribution. Third-party license notices stay with their packages under runtime/.
"""
(data / "README-desktop.txt").write_text(guide, encoding="utf-8")
osname = "macos-arm64" if mac else "windows-x64"
out = a.out / f"{ARCHIVES[sku]}-{tag}-{osname}.zip"
if mac:
    run(["codesign", "--force", "--deep", "--sign", "-", "--timestamp=none", pkg])
    run(["codesign", "--verify", "--deep", "--strict", pkg])
    run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", pkg, out])
else:
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(pkg.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(pkg.parent))
validate_brand(out, sku, title, mac)
# Execute the *unpacked download* in a different directory with spaces, with no project or system Python on sys.path.
test = base / "fresh unpack location"
test.mkdir()
if mac:
    run(["ditto", "-x", "-k", out, test])
else:
    with zipfile.ZipFile(out) as z:
        z.extractall(test)
folder = test / pkg.name
exe = folder / "Contents/MacOS" if mac else folder
ext = "" if mac else ".exe"
# New pristine working directory, no project checkouts. Drop inherited import overrides.
cwd = base / "user working directory"
cwd.mkdir()
env = {
    k: v
    for k, v in os.environ.items()
    if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")
}
for name in cli:
    run([exe / (name + ext), "--help"], cwd=cwd, env=env, timeout=90)
if "generator" in deps:
    sample = sp.check_output(
        [str(exe / ("mcp-generate" + ext)), "--example"], cwd=cwd, env=env
    )
    f = cwd / "demo spec.json"
    f.write_bytes(sample)
    run(
        [exe / ("mcp-generate" + ext), f, "-o", cwd / "generated demo", "--json"],
        cwd=cwd,
        env=env,
    )
    assert (cwd / "generated demo/server.py").is_file()
if "client" in deps:
    rr = folder / "Contents/Resources/runtime" if mac else folder / "runtime"
    p2 = rr / pyrel
    fixture = getattr(a, "client").resolve() / "tests/fixture.py"
    result = json.loads(
        sp.check_output(
            [
                str(exe / ("mcp-client-cli" + ext)),
                "--call",
                "echo",
                "--args-json",
                '{"n":1}',
                "--json",
                "--command",
                str(p2),
                "--",
                str(fixture),
                "demo",
            ],
            cwd=cwd,
            env=env,
            timeout=90,
        )
    )
    assert result["ok"], result
report = cwd / "native smoke.json"
run([exe / (title + ext), "--desktop-smoke", report], cwd=cwd, env=env, timeout=140)
result = json.loads(report.read_text(encoding="utf-8"))
assert result.get("ok"), result
size = out.stat().st_size
sha = hashlib.sha256(out.read_bytes()).hexdigest()
(out.with_suffix(".zip.sha256")).write_text(f"{sha}  {out.name}\n")
print(
    json.dumps(
        {
            "asset": out.name,
            "bytes": size,
            "MiB": round(size / 1048576, 2),
            "sha256": sha,
            "real_ui": result,
            "cli": list(cli),
        },
        ensure_ascii=False,
    ),
    flush=True,
)
with open(
    os.environ.get("GITHUB_STEP_SUMMARY", str(base / "summary")), "a", encoding="utf-8"
) as h:
    h.write(
        f"\n- {out.name}: {size / 1048576:.2f} MiB; native {result['engine']} DOM, standalone isolation, JSON API, bundled CLI passed. SHA-256: {sha}\n"
    )
