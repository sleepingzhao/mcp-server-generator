"""从接口描述或项目规格生成 MCP 服务，无需启动 Web 进程。"""

import argparse
import json
import sys
from pathlib import Path


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument(
        "input",
        nargs="?",
        help="规格、OpenAPI、Postman、cURL 文件，或 - 从标准输入读取",
    )
    p.add_argument("--base", default="", help="OpenAPI 的绝对基地址")
    p.add_argument("--tool", action="append", help="只保留指定工具，可重复")
    action = p.add_mutually_exclusive_group()
    action.add_argument(
        "-o", "--output", type=Path, help="新的输出目录，默认使用项目名"
    )
    action.add_argument(
        "--check", action="store_true", help="仅检查并列出工具，不写文件"
    )
    action.add_argument(
        "--spec", action="store_true", help="将规范化的 server-spec.json 输出到 stdout"
    )
    action.add_argument(
        "--example", action="store_true", help="输出可直接使用的示例 JSON"
    )
    p.add_argument("--json", action="store_true", help="机器可读的校验或生成结果")
    args = p.parse_args(argv)
    if args.example:
        if args.input or args.tool or args.base or args.json:
            p.error("--example 应单独使用")
    elif not args.input:
        p.error("请指定输入文件或 -，使用 --example 查看样例")
    if args.spec and args.json:
        p.error("--spec 已输出 JSON，请去掉 --json")
    return args


def prepare(args):
    if __package__:
        from .generator import generate_project
        from .importers import parse
    else:
        from generator import generate_project
        from importers import parse

    limit = 4 * 1024 * 1024
    if args.input == "-":
        raw = sys.stdin.buffer.read(limit + 1)
    else:
        with Path(args.input).open("rb") as source:
            raw = source.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("输入超过 4 MiB")
    spec, warnings = parse(raw.decode("utf-8-sig"), args.base)
    if args.tool:
        wanted = set(args.tool)
        missing = wanted.difference(t["name"] for t in spec["tools"])
        if missing:
            raise ValueError("工具不存在：" + ", ".join(sorted(missing)))
        spec["tools"] = [t for t in spec["tools"] if t["name"] in wanted]
    project = generate_project(spec)
    compile(project.files["server.py"], "server.py", "exec")
    return project, dict(
        ok=True,
        slug=project.slug,
        transport=spec["transport"],
        tools=[t["name"] for t in spec["tools"]],
        warnings=warnings,
    )


def write_project(project, root):
    try:
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
    except FileExistsError:
        raise ValueError(f"输出目录已存在，请使用新路径：{root}") from None
    for name, source in project.files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8", newline="\n") as out:
            out.write(source)


def main(argv=None):
    if argv is None and hasattr(sys.stdout, "reconfigure") and not sys.stdout.isatty():
        # Keep piped output UTF-8 even on systems with a different console code page.
        sys.stdout.reconfigure(encoding="utf-8")
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = arguments(argv)
        if args.example:
            print(
                Path(__file__)
                .with_name("examples")
                .joinpath("hello.json")
                .read_text(encoding="utf-8"),
                end="",
            )
            return 0
        project, report = prepare(args)
        if not args.json:
            for warning in report["warnings"]:
                print(warning, file=sys.stderr)
        if args.spec:
            print(project.files["server-spec.json"], end="")
            return 0
        if not args.check:
            root = args.output or Path(project.slug)
            write_project(project, root)
            report.update(output=str(root.resolve()), files=list(project.files))
        if args.json:
            print(json.dumps(report, ensure_ascii=False))
        elif args.check:
            print("校验通过 · " + ", ".join(report["tools"]))
        else:
            print(root)
        return 0
    except (
        ValueError,
        TypeError,
        OverflowError,
        RecursionError,
        OSError,
        SyntaxError,
    ) as exc:
        if "--json" in argv:
            print(json.dumps(dict(ok=False, error=str(exc)), ensure_ascii=False))
        else:
            print(f"错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
