#!/usr/bin/env python3
"""Generate docs/TREE.md from the single inventory in docs/tree.txt."""
from __future__ import annotations

import argparse
from pathlib import Path, PurePosixPath
import subprocess
import sys
from urllib.parse import quote


ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "docs" / "tree.txt"
OUTPUT = ROOT / "docs" / "TREE.md"


def tracked_documents() -> set[str]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    paths = result.stdout.decode("utf-8").split("\0")
    documents = {path for path in paths if path.endswith(".md") or path == "教程.html"}
    documents.add(OUTPUT.relative_to(ROOT).as_posix())
    return documents


def read_manifest() -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    seen: set[str] = set()

    for line_number, line in enumerate(MANIFEST.read_text(encoding="utf-8").splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 2 or not all(fields):
            raise ValueError(f"{MANIFEST.relative_to(ROOT)}:{line_number}: expected group and path separated by a tab")

        group, path = fields
        relative_path = PurePosixPath(path)
        if relative_path.is_absolute() or ".." in relative_path.parts or "\\" in path:
            raise ValueError(f"{MANIFEST.relative_to(ROOT)}:{line_number}: path must stay inside the repository")
        if path in seen:
            raise ValueError(f"{MANIFEST.relative_to(ROOT)}:{line_number}: duplicate path {path}")
        if path != OUTPUT.relative_to(ROOT).as_posix() and not (ROOT / Path(*relative_path.parts)).is_file():
            raise ValueError(f"{MANIFEST.relative_to(ROOT)}:{line_number}: missing document {path}")

        seen.add(path)
        entries.append((group, path))

    expected = tracked_documents()
    missing = sorted(expected - seen)
    extra = sorted(seen - expected)
    if missing or extra:
        problems = []
        if missing:
            problems.append("unlisted documents: " + ", ".join(missing))
        if extra:
            problems.append("manifest entries outside the document inventory: " + ", ".join(extra))
        raise ValueError("; ".join(problems))

    return entries


def render(entries: list[tuple[str, str]]) -> str:
    lines = [
        "# 文档树",
        "",
        "> 本页自动生成，唯一清单是 [tree.txt](tree.txt)。项目入口见 [current-project-guide.md](current-project-guide.md)。",
        "",
    ]
    active_group = None

    for group, path in entries:
        if group != active_group:
            if active_group is not None:
                lines.append("")
            lines.extend([f"## {group}", "", "| 文档 | 路径 |", "|---|---|"])
            active_group = group
        url = quote("../" + path, safe="/.-_~")
        lines.append(f"| [`{path}`]({url}) | `{path}` |")

    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if docs/TREE.md is out of date")
    args = parser.parse_args()

    try:
        content = render(read_manifest())
    except (OSError, UnicodeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"文档清单错误：{error}", file=sys.stderr)
        return 1

    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != content:
            print("docs/TREE.md 与 docs/tree.txt 不一致，请运行 python tools/build_doc_tree.py", file=sys.stderr)
            return 1
        print("文档清单和生成树一致")
        return 0

    OUTPUT.write_text(content, encoding="utf-8", newline="\n")
    print(f"已生成 {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
