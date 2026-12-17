"""Import a spec or API description into a fresh directory."""

import argparse
from pathlib import Path

from generator import generate_project
from importers import parse


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--base", default="")
    p.add_argument("-o", "--output", type=Path)
    args = p.parse_args()
    try:
        spec, warnings = parse(args.input.read_text(encoding="utf-8"), args.base)
        project = generate_project(spec)
        root = args.output or Path(project.slug)
        root.mkdir(parents=True, exist_ok=False)
        for name, source in project.files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(source, encoding="utf-8")
        print(*warnings, root, sep="\n")
    except (ValueError, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
