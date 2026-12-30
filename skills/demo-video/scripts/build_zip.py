#!/usr/bin/env python3
"""Build a self-contained Skill ZIP without following symlinks."""

from __future__ import annotations

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def included(package_root: Path):
    yield "SKILL.md"
    for subdir in ("references", "templates"):
        root = package_root / subdir
        if not root.exists():
            continue
        for file in sorted(root.rglob("*")):
            if file.is_file() and file.name != ".DS_Store":
                yield str(file.relative_to(package_root))
    for file in sorted((package_root / "scripts").glob("*.py")):
        if file.name != "build_zip.py":
            yield str(file.relative_to(package_root))


def build(package_root: Path, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for relative in included(package_root):
            source = package_root / relative
            if not source.is_file() or source.is_symlink():
                raise RuntimeError(f"missing or unsafe Skill file: {relative}")
            archive.write(source, relative)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build distributable demo-video Skill ZIP.")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    build(Path(__file__).resolve().parents[1], args.output)
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
