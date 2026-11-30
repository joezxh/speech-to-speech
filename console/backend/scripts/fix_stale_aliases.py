"""Auto-fix stale alias usages detected by detect_stale_aliases.py.

For each stale Name usage at (file, line), replace that identifier on that
line with the new module name, but only when the new name is imported in the
same file.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from detect_stale_aliases import BACKEND, OLD_TO_NEW


def main() -> None:
    fixed_lines = 0
    for root in (BACKEND / "app", BACKEND / "tests"):
        for path in root.rglob("*.py"):
            text = path.read_text(encoding="utf-8", errors="replace")
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            imported: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    for a in node.names:
                        imported.add(a.asname or a.name)
                elif isinstance(node, ast.Import):
                    for a in node.names:
                        imported.add(a.asname or a.name.split(".")[0])
            stale: set[tuple[int, str, str]] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                    new = OLD_TO_NEW.get(node.id)
                    if new and node.id not in imported and new in imported:
                        stale.add((node.lineno, node.id, new))
            if not stale:
                continue
            lines = text.splitlines(keepends=True)
            for lineno, old, new in stale:
                idx = lineno - 1
                lines[idx] = re.sub(rf"\b{re.escape(old)}\b", new, lines[idx])
                fixed_lines += 1
            path.write_text("".join(lines), encoding="utf-8")
            print(f"fixed {len(stale)} in {path.relative_to(BACKEND)}")
    print(f"TOTAL {fixed_lines} usages fixed")


if __name__ == "__main__":
    main()
