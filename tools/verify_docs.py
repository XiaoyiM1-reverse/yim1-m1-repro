#!/usr/bin/env python3
"""Check local Markdown links in the repository's registered documents."""
from __future__ import annotations

from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

from build_doc_tree import ROOT, read_manifest


FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
INLINE_CODE = re.compile(r"(`+)[^`]*\1")


def markdown_targets(text: str):
    lines = []
    fence_char = None
    fence_size = 0
    for line in text.splitlines():
        fence = FENCE.match(line)
        if fence:
            marker = fence.group(1)
            if fence_char is None:
                fence_char, fence_size = marker[0], len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_size:
                fence_char, fence_size = None, 0
            lines.append("")
        elif fence_char is None and not line.startswith(("    ", "\t")):
            lines.append(line)
        else:
            lines.append("")

    source = INLINE_CODE.sub("", "\n".join(lines))
    links = []
    cursor = 0

    while True:
        marker = source.find("](", cursor)
        if marker < 0:
            return links
        cursor = marker + 2
        if marker > 0 and source[marker - 1] == "\\":
            continue

        if cursor < len(source) and source[cursor] == "<":
            end = source.find(">", cursor + 1)
            if end < 0:
                continue
            target = source[cursor + 1:end]
            cursor = end + 1
        else:
            target_start = cursor
            depth = 0
            escaped = False
            while cursor < len(source):
                char = source[cursor]
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == "(":
                    depth += 1
                elif char == ")":
                    if depth == 0:
                        break
                    depth -= 1
                elif char.isspace() and depth == 0:
                    break
                cursor += 1
            target = source[target_start:cursor].replace("\\(", "(").replace("\\)", ")")

        if target:
            links.append(target)


def check_links(document_paths: list[str]) -> list[str]:
    problems = []
    for relative_path in document_paths:
        if not relative_path.endswith(".md"):
            continue
        document = ROOT / Path(relative_path)
        for target in markdown_targets(document.read_text(encoding="utf-8")):
            parsed = urlsplit(target)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            decoded_path = unquote(parsed.path)
            resolved = (document.parent / decoded_path).resolve()
            if not resolved.is_relative_to(ROOT):
                problems.append(f"{relative_path}: link leaves repository: {target}")
            elif not resolved.exists():
                problems.append(f"{relative_path}: missing local link target: {target}")
    return problems


def main() -> int:
    try:
        entries = read_manifest()
        document_paths = [path for _, path in entries]
        problems = check_links(document_paths)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"文档检查错误：{error}", file=sys.stderr)
        return 1

    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print(f"文档清单覆盖 {len(document_paths)} 个文件，本地链接目标均存在")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
